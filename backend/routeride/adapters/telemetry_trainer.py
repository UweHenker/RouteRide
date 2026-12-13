"""Read-only trainer. Never requests control, starts or changes physical load."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import suppress

from routeride.adapters.ftms_codec import decode_features, decode_indoor_bike_data
from routeride.adapters.ftms_transport import (
    BIKE_DATA,
    FEATURE,
    FTMS_SERVICE,
    FakeGattTransport,
    GattTransport,
    Notification,
)
from routeride.application.clock import RealtimeClock
from routeride.domain.trainer import (
    SimulationParameters,
    TelemetrySample,
    TrainerBusy,
    TrainerCapabilities,
    TrainerConnectionError,
    TrainerConnectionLost,
    TrainerDevice,
    TrainerError,
)


class TelemetryTrainer:
    def __init__(self, transport: GattTransport) -> None:
        self.transport = transport
        self._queue: asyncio.Queue[TelemetrySample | TrainerError] = asyncio.Queue(maxsize=1)
        self._generation = 0
        self._consumer = False
        self._clock = RealtimeClock()
        self.reported_features: dict[str, int] | None = None
        self.profile = None

    def _put(self, item: TelemetrySample | TrainerError) -> None:
        if self._queue.full():
            self._queue.get_nowait()
        self._queue.put_nowait(item)

    async def discover(self) -> tuple[TrainerDevice, ...]:
        return tuple(TrainerDevice(d.device_id, d.name) for d in await self.transport.discover()
                     if FTMS_SERVICE in d.services)

    async def connect(self, device_id: str) -> None:
        self.reported_features = None
        self._generation += 1
        generation = self._generation
        self._queue = asyncio.Queue(maxsize=1)

        def lost() -> None:
            if generation == self._generation:
                self._generation += 1
                self._put(TrainerConnectionLost("Trainer disconnected"))

        def received(payload: bytes) -> None:
            if generation != self._generation:
                return
            try:
                values = decode_indoor_bike_data(payload)
            except TrainerError as error:
                self._generation += 1
                self._put(error)
            else:
                self._put(TelemetrySample(self._clock.now_s(), values))

        try:
            # Windows may spend 25 s establishing the link before the two GATT operations.
            async with asyncio.timeout(37):
                profile = await self.transport.connect(device_id)
                self.profile = profile
                if (FTMS_SERVICE not in profile.services
                    or "read" not in profile.characteristics.get(FEATURE, ())
                    or "notify" not in profile.characteristics.get(BIKE_DATA, ())):
                    raise TrainerConnectionError("FTMS telemetry not supported")
                features = decode_features(await self.transport.read(FEATURE))
                self.reported_features = {"machine_bits": features.machine_bits,
                                          "target_bits": features.target_bits}
                self.transport.on_disconnect(lost)
                await self.transport.subscribe(BIKE_DATA, received)
                if not self.transport.connected:
                    raise TrainerConnectionError("Disconnected during preparation")
        except BaseException:
            self._generation += 1
            with suppress(Exception):
                await self.transport.disconnect()
            raise

    async def capabilities(self) -> TrainerCapabilities:
        return TrainerCapabilities(simulation=False, min_grade_pct=0, max_grade_pct=0,
                                   telemetry_only=True)

    async def telemetry(self) -> AsyncGenerator[TelemetrySample, None]:
        if self._consumer:
            raise TrainerBusy("Telemetry already has a consumer")
        self._consumer = True
        try:
            while True:
                item = await self._queue.get()
                if isinstance(item, TrainerError):
                    raise item
                yield item
        finally:
            self._consumer = False

    async def set_simulation(self, parameters: SimulationParameters) -> None:
        raise PermissionError("Physical trainer control is disabled")

    async def stop(self) -> None:
        raise PermissionError("No physical stop is sent in telemetry mode")

    async def disconnect(self) -> None:
        self._generation += 1
        self._put(TrainerConnectionLost("Trainer disconnected"))
        await self.transport.disconnect()


class DemoGattTransport(FakeGattTransport):
    """Explicitly synthetic periodic FTMS frames through the same decoder."""

    def __init__(self) -> None:
        super().__init__()
        self._task: asyncio.Task[None] | None = None

    async def subscribe(self, characteristic: str, callback: Notification) -> None:
        await super().subscribe(characteristic, callback)
        if characteristic == BIKE_DATA:
            self._task = asyncio.create_task(self._produce())

    async def _produce(self) -> None:
        while self.connected:
            self.emit_data(bytes.fromhex("44 02 08 07 a0 00 96 00 78"))
            await asyncio.sleep(1)

    async def disconnect(self) -> None:
        if self._task:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        await super().disconnect()
