"""FTMS indoor-bike simulation over an injected GATT transport."""

import asyncio
from collections.abc import AsyncGenerator
from math import isfinite
from time import monotonic

from routeride.adapters.ftms_codec import (
    FTMSProtocolError,
    decode_features,
    decode_indoor_bike_data,
    decode_response,
    encode_simulation,
)
from routeride.adapters.ftms_transport import (
    BIKE_DATA,
    CONTROL_POINT,
    FEATURE,
    FTMS_SERVICE,
    GattTransport,
    normalize_uuid,
)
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


class FTMSTrainer:
    def __init__(
        self, transport: GattTransport, *, command_timeout_s: float = 3.0,
        telemetry_timeout_s: float = 5.0, start_required: bool = True,
        defer_control: bool = False, connection_timeout_s: float | None = None,
    ) -> None:
        if any(not isfinite(v) or v <= 0 for v in (command_timeout_s, telemetry_timeout_s)):
            raise ValueError("Timeouts must be finite and positive")
        if connection_timeout_s is not None and (
            not isfinite(connection_timeout_s) or connection_timeout_s <= 0
        ):
            raise ValueError("Connection timeout must be finite and positive")
        self._connection_timeout_s = connection_timeout_s or command_timeout_s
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
        self._queue: asyncio.Queue[TelemetrySample | TrainerError] = asyncio.Queue(maxsize=1)
        self._stream_owner: object | None = None
        self._last_simulation: SimulationParameters | None = None

    @property
    def last_simulation(self) -> SimulationParameters | None:
        return self._last_simulation

    def _publish(self, item: TelemetrySample | TrainerError) -> None:
        if self._queue.full():
            self._queue.get_nowait()
        self._queue.put_nowait(item)

    def _fault(self, error: TrainerError) -> None:
        self._ready = False
        self._started = False
        self._last_simulation = None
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
        try:
            async with asyncio.timeout(self._command_timeout_s):
                await self._transport.write_control(payload)
                result = await pending
            if result != 1:
                raise FTMSCommandRejected(f"FTMS opcode {payload[0]:02x} rejected: result {result}")
        except asyncio.CancelledError:
            pending.cancel()
            self._fault(TrainerConnectionLost("Command cancelled; acknowledgement is unknown"))
            raise
        except TimeoutError as error:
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
        try:
            result = decode_response(payload, self._expected_opcode)
        except FTMSProtocolError as error:
            self._fault(error)
        else:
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
            self._queue = asyncio.Queue(maxsize=1)
            self._stream_owner = None
            self._control_attempted = False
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
                    if FTMS_SERVICE not in services or any(
                        not props <= chars.get(uuid, frozenset())
                        for uuid, props in required.items()
                    ):
                        raise TrainerConnectionError("Required FTMS GATT profile is missing")
                    features = decode_features(await self._transport.read(FEATURE))
                    if not features.simulation:
                        raise TrainerConnectionError("FTMS simulation feature is not supported")
                    await self._transport.subscribe(
                        CONTROL_POINT, lambda data: self._on_response(generation, data)
                    )
                    await self._transport.subscribe(
                        BIKE_DATA, lambda data: self._on_data(generation, data)
                    )
                    if not self._defer_control:
                        await self._exchange(b"\x00")
                        if self._start_required:
                            await self._exchange(b"\x07")
                self._ready = True
                self._started = self._start_required and not self._defer_control
            except asyncio.CancelledError:
                self._fault(TrainerConnectionLost("Connection cancelled"))
                await self._transport.disconnect()
                raise
            except (TrainerError, TimeoutError, OSError) as error:
                self._fault(TrainerConnectionLost("FTMS connection failed"))
                await self._transport.disconnect()
                if isinstance(error, TrainerError):
                    raise
                raise TrainerConnectionError("FTMS connection/handshake failed") from error

    async def capabilities(self) -> TrainerCapabilities:
        self._require_ready()
        # Application limits, not verified limits of a real trainer.
        limit = EXPERIMENTAL_GRADE_LIMIT_PCT if self._defer_control else 10.0
        return TrainerCapabilities(simulation=True, min_grade_pct=-limit, max_grade_pct=limit)

    async def set_simulation(self, parameters: SimulationParameters) -> None:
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
            self._control_attempted = False
            self._last_simulation = None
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
