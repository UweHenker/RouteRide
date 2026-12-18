"""FTMS indoor-bike simulation over an injected GATT transport."""

import asyncio
import struct
from collections.abc import AsyncGenerator
from contextlib import suppress
from math import isfinite
from time import monotonic

from routeride.adapters.ftms_codec import (
    FTMSProtocolError,
    decode_features,
    decode_indoor_bike_data,
    decode_response,
    decode_target_power,
    encode_simulation,
    encode_target_power,
    response_matches,
)
from routeride.adapters.ftms_transport import (
    BIKE_DATA,
    CONTROL_POINT,
    FEATURE,
    FTMS_SERVICE,
    POWER_RANGE,
    FTMSLinkError,
    GattTransport,
    normalize_uuid,
)
from routeride.diagnostic_trace import trace_event
from routeride.domain.trainer import (
    SimulationParameters,
    TelemetrySample,
    TrainerBusy,
    TrainerCapabilities,
    TrainerConnectionError,
    TrainerConnectionLost,
    TrainerDevice,
    TrainerError,
    TrainerNotConnected,
)

EXPERIMENTAL_GRADE_LIMIT_PCT = 3.0


class FTMSCommandRejected(TrainerError):
    """The server explicitly rejected a procedure."""


class FTMSTimeout(TrainerError):
    """A write or its indication did not complete in time."""


class FTMSPreparationError(TrainerConnectionError):
    """A stable diagnosis without raw Bluetooth exceptions or device identifiers."""


class FTMSTrainer:
    def __init__(
        self, transport: GattTransport, *, command_timeout_s: float = 3.0,
        telemetry_timeout_s: float = 5.0, start_required: bool = True,
        defer_control: bool = False, connection_timeout_s: float | None = None,
        power_mode: bool = False,
    ) -> None:
        if any(not isfinite(v) or v <= 0 for v in (command_timeout_s, telemetry_timeout_s)):
            raise ValueError("Timeouts must be finite and positive")
        if connection_timeout_s is not None and (
            not isfinite(connection_timeout_s) or connection_timeout_s <= 0
        ):
            raise ValueError("Connection timeout must be finite and positive")
        self._connection_timeout_s = connection_timeout_s or command_timeout_s
        if power_mode and not defer_control:
            raise ValueError("Power control must be deferred until explicit start")
        self._power_mode = power_mode
        self._power_increment_w = 1
        self._max_power_w = 300
        self._last_power_w: int | None = None
        self._last_response = b""
        self.reported_features: dict[str, int] | None = None
        self.power_range: dict[str, int] | None = None
        self._transport = transport
        self._command_timeout_s = command_timeout_s
        self._telemetry_timeout_s = telemetry_timeout_s
        self._start_required = start_required
        self._defer_control = defer_control
        self._control_attempted = False
        self._lock = asyncio.Lock()
        self._ready = False
        self._started = False
        self._generation = 0
        self._pending: asyncio.Future[int] | None = None
        self._expected_opcode = 0
        self._abandoned_opcode: int | None = None
        self._queue: asyncio.Queue[TelemetrySample | TrainerError] = asyncio.Queue(maxsize=1)
        self._stream_owner: object | None = None
        self._last_simulation: SimulationParameters | None = None

    @property
    def last_simulation(self) -> SimulationParameters | None:
        return self._last_simulation

    @property
    def control_attempted(self) -> bool:
        return self._control_attempted

    def _publish(self, item: TelemetrySample | TrainerError) -> None:
        if self._queue.full():
            self._queue.get_nowait()
        self._queue.put_nowait(item)

    def _fault(self, error: TrainerError) -> None:
        self._ready = False
        self._started = False
        self._last_simulation = None
        self._last_power_w = None
        if self._pending is not None and not self._pending.done():
            self._pending.set_exception(error)
        self._publish(error)

    def _require_ready(self) -> None:
        if not self._ready or not self._transport.connected:
            raise TrainerNotConnected("FTMS session requires an explicit successful reconnect")

    async def discover(self) -> tuple[TrainerDevice, ...]:
        try:
            async with asyncio.timeout(self._command_timeout_s):
                devices = await self._transport.discover()
        except (TimeoutError, OSError) as error:
            raise TrainerConnectionError("GATT discovery failed") from error
        return tuple(
            TrainerDevice(item.device_id, item.name) for item in devices
            if FTMS_SERVICE in {normalize_uuid(uuid) for uuid in item.services}
        )

    async def _exchange(self, payload: bytes) -> None:
        pending = asyncio.get_running_loop().create_future()
        self._pending = pending
        self._expected_opcode = payload[0]
        # Raw bytes make every transmitted target independently verifiable in the evidence.
        trace_event("ftms_command", opcode=payload[0], payload_hex=payload.hex(" "),
                    target_power_w=decode_target_power(payload) if payload[0] == 0x05 else None)
        try:
            async with asyncio.timeout(self._command_timeout_s):
                await self._transport.write_control(payload)
                result = await pending
            trace_event("ftms_response", opcode=payload[0], result=result,
                        response_hex=self._last_response.hex(" "))
            if result != 1:
                raise FTMSCommandRejected(f"FTMS opcode {payload[0]:02x} rejected: result {result}")
        except asyncio.CancelledError:
            if self._expected_opcode != 0x08:
                self._abandoned_opcode = self._expected_opcode
            pending.cancel()
            self._fault(TrainerConnectionLost("Command cancelled; acknowledgement is unknown"))
            raise
        except TimeoutError as error:
            if self._expected_opcode != 0x08:
                self._abandoned_opcode = self._expected_opcode
            pending.cancel()
            failure = FTMSTimeout("Control Point command/indication timed out")
            self._fault(failure)
            raise failure from error
        except OSError as error:
            pending.cancel()
            failure = TrainerConnectionLost("GATT write failed")
            self._fault(failure)
            raise failure from error
        except TrainerError as error:
            self._fault(error)
            raise
        finally:
            if pending.done() and not pending.cancelled():
                pending.exception()  # Also consume errors delivered while a write was failing.
            self._pending = None

    def _on_response(self, generation: int, payload: bytes) -> None:
        if generation != self._generation or self._pending is None or self._pending.done():
            return
        if self._expected_opcode == 0x08 and response_matches(payload, self._abandoned_opcode):
            return
        try:
            result = decode_response(payload, self._expected_opcode)
        except FTMSProtocolError as error:
            self._fault(error)
        else:
            self._last_response = bytes(payload)
            self._pending.set_result(result)

    def _on_data(self, generation: int, payload: bytes) -> None:
        if generation != self._generation or not self._ready:
            return
        try:
            values = decode_indoor_bike_data(payload)
        except FTMSProtocolError as error:
            self._fault(error)
        else:
            self._publish(TelemetrySample(monotonic(), values))

    async def connect(self, device_id: str) -> None:
        async with self._lock:
            if self._ready:
                raise TrainerBusy("Disconnect before starting another FTMS connection")
            await self._transport.disconnect()
            self._generation += 1
            generation = self._generation
            self._abandoned_opcode = None
            self._queue = asyncio.Queue(maxsize=1)
            self._stream_owner = None
            self._control_attempted = False
            self._last_power_w = None
            self.power_range = None
            self.reported_features = None
            stage = "ftms_link_failed"
            try:
                async with asyncio.timeout(self._connection_timeout_s):
                    profile = await self._transport.connect(device_id)
                    self._transport.on_disconnect(
                        lambda: self._fault(TrainerConnectionLost("GATT link lost"))
                        if generation == self._generation else None
                    )
                    services = {normalize_uuid(uuid) for uuid in profile.services}
                    chars = {normalize_uuid(uuid): props
                             for uuid, props in profile.characteristics.items()}
                    required = {
                        FEATURE: {"read"}, BIKE_DATA: {"notify"},
                        CONTROL_POINT: {"write", "indicate"},
                    }
                    stage = "ftms_profile_missing"
                    if FTMS_SERVICE not in services or any(
                        not props <= chars.get(uuid, frozenset())
                        for uuid, props in required.items()
                    ):
                        raise TrainerConnectionError("Required FTMS GATT profile is missing")
                    stage = "ftms_feature_read_failed"
                    feature_bytes = await self._transport.read(FEATURE)
                    stage = "ftms_feature_invalid"
                    features = decode_features(feature_bytes)
                    self.reported_features = {
                        "machine_bits": features.machine_bits, "target_bits": features.target_bits,
                    }
                    if self._power_mode:
                        stage = "ftms_target_power_unsupported"
                        if not features.target_bits & (1 << 3):
                            raise TrainerConnectionError("FTMS target power is not supported")
                        stage = "ftms_power_range_unavailable"
                        if "read" not in chars.get(POWER_RANGE, frozenset()):
                            raise TrainerConnectionError("FTMS power range is not readable")
                        power_range = await self._transport.read(POWER_RANGE)
                        if len(power_range) != 6:
                            raise TrainerConnectionError("Invalid supported power range")
                        minimum, maximum, increment = struct.unpack("<hhH", power_range)
                        self.power_range = {
                            "minimum_w": minimum, "maximum_w": maximum, "increment_w": increment,
                        }
                        stage = "ftms_power_range_incompatible"
                        if minimum != 0 or maximum <= 0 or increment <= 0 or increment > 20:
                            raise TrainerConnectionError(
                                "Gear control requires a zero-power target and a step <= 20 W"
                            )
                        self._power_increment_w = increment
                        self._max_power_w = min(300, maximum)
                    elif not features.simulation:
                        stage = "ftms_simulation_unsupported"
                        raise TrainerConnectionError("FTMS simulation feature is not supported")
                    stage = "ftms_control_subscription_failed"
                    await self._transport.subscribe(
                        CONTROL_POINT, lambda data: self._on_response(generation, data)
                    )
                    stage = "ftms_data_subscription_failed"
                    await self._transport.subscribe(
                        BIKE_DATA, lambda data: self._on_data(generation, data)
                    )
                    if not self._transport.connected:
                        stage = "ftms_link_failed"
                        raise TrainerConnectionError("Disconnected during FTMS preparation")
                    if not self._defer_control:
                        await self._exchange(b"\x00")
                        if self._start_required:
                            await self._exchange(b"\x07")
                self._ready = True
                self._started = self._start_required and not self._defer_control
            except asyncio.CancelledError:
                self._fault(TrainerConnectionLost("Connection cancelled"))
                with suppress(Exception):
                    await self._transport.disconnect()
                raise
            except Exception as error:
                self._fault(TrainerConnectionLost("FTMS connection failed"))
                with suppress(Exception):
                    await self._transport.disconnect()
                if isinstance(error, FTMSLinkError):
                    raise
                if self._defer_control:
                    raise FTMSPreparationError(stage) from error
                if isinstance(error, TrainerError):
                    raise
                raise TrainerConnectionError("FTMS connection/handshake failed") from error

    async def capabilities(self) -> TrainerCapabilities:
        self._require_ready()
        # Application limits, not verified limits of a real trainer.
        limit = EXPERIMENTAL_GRADE_LIMIT_PCT if self._defer_control else 10.0
        return TrainerCapabilities(
            simulation=not self._power_mode, min_grade_pct=-limit, max_grade_pct=limit
        )

    async def set_simulation(self, parameters: SimulationParameters) -> None:
        if self._power_mode:
            raise PermissionError("Simulation and gear power are mutually exclusive")
        payload = encode_simulation(parameters)
        limit = EXPERIMENTAL_GRADE_LIMIT_PCT if self._defer_control else 10.0
        if not -limit <= parameters.grade_pct <= limit:
            raise ValueError("grade_pct exceeds simulation limits")
        async with self._lock:
            self._require_ready()
            if self._defer_control and not self._control_attempted:
                self._control_attempted = True
                await self._exchange(b"\x00")
            if self._start_required and not self._started:
                await self._exchange(b"\x07")
                self._started = True
            if (self._defer_control and self._last_simulation is not None
                    and payload == encode_simulation(self._last_simulation)):
                return
            await self._exchange(payload)
            self._last_simulation = parameters


    def quantize_power(self, power_w: float) -> int:
        if not isfinite(power_w) or power_w < 0:
            raise ValueError("Power target must be finite and non-negative")
        bounded = min(self._max_power_w, power_w)
        return int(bounded // self._power_increment_w) * self._power_increment_w

    async def set_target_power(self, power_w: float) -> int:
        if not self._power_mode:
            raise PermissionError("Power mode was not selected")
        target = self.quantize_power(power_w)
        async with self._lock:
            self._require_ready()
            if not self._control_attempted:
                self._control_attempted = True
                await self._exchange(b"\x00")
            # Establish the requested power before enabling or resuming the trainer.
            if self._last_power_w != target:
                await self._exchange(encode_target_power(target))
                self._last_power_w = target
            if not self._started:
                await self._exchange(b"\x07")
                self._started = True
                # ADR 0021: repeat the target once after Start, as in the lab reference
                # sequence (00 -> 07 -> 05), in case the trainer reset it on Start.
                await self._exchange(encode_target_power(target))
        return target

    async def stop(self) -> None:
        async with self._lock:
            if self._defer_control:
                if not self._control_attempted:
                    return
                if not self._transport.connected:
                    raise TrainerNotConnected("FTMS stop could not be sent")
            else:
                self._require_ready()
            await self._exchange(b"\x08\x01")
            self._abandoned_opcode = None
            self._control_attempted = False
            self._last_simulation = None
            self._last_power_w = None
            self._started = False

    async def disconnect(self) -> None:
        async with self._lock:
            self._fault(TrainerConnectionLost("FTMS session disconnected"))
            self._generation += 1
            self._stream_owner = None
            self._control_attempted = False
            await self._transport.disconnect()

    async def telemetry(self) -> AsyncGenerator[TelemetrySample, None]:
        self._require_ready()
        if self._stream_owner is not None:
            raise TrainerBusy("Only one FTMS telemetry consumer is allowed")
        owner = object()
        self._stream_owner = owner
        generation = self._generation
        queue = self._queue
        try:
            while True:
                if generation != self._generation:
                    raise TrainerConnectionLost("Old FTMS telemetry session")
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=self._telemetry_timeout_s)
                except TimeoutError as error:
                    failure = TrainerConnectionLost("FTMS telemetry is stale")
                    self._fault(failure)
                    raise failure from error
                if isinstance(item, TrainerError):
                    raise item
                self._require_ready()
                yield item
        finally:
            if self._stream_owner is owner:
                self._stream_owner = None
