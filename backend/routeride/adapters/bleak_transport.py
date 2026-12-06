"""Optional OS boundary. Read-only FTMS; import/scan only after explicit action."""

import asyncio
from collections.abc import Callable
from typing import Any

from routeride.adapters.ftms_trainer import EXPERIMENTAL_GRADE_LIMIT_PCT
from routeride.adapters.ftms_transport import (
    BIKE_DATA,
    CONTROL_POINT,
    FEATURE,
    FTMS_SERVICE,
    POWER_RANGE,
    Advertisement,
    GattProfile,
    Notification,
    normalize_uuid,
)


class BleakReadTransport:
    readable = frozenset({FEATURE})
    notifiable = frozenset({BIKE_DATA})
    def __init__(self, *, scanner: Any = None, client_factory: Any = None) -> None:
        self._scanner = scanner
        self._client_factory = client_factory
        self._devices: dict[str, Any] = {}
        self._client: Any = None
        self._lost: Callable[[], None] | None = None
        self._generation = 0

    @property
    def connected(self) -> bool:
        return self._client is not None and self._client.is_connected

    def _load(self) -> None:
        if self._scanner is None or self._client_factory is None:
            from bleak import BleakClient, BleakScanner

            self._scanner = BleakScanner
            self._client_factory = BleakClient

    async def discover(self) -> tuple[Advertisement, ...]:
        self._load()
        self._devices.clear()
        async with asyncio.timeout(8):
            found = await self._scanner.discover(
                timeout=5, return_adv=True, service_uuids=[FTMS_SERVICE]
            )
        results = []
        for device, advert in found.values():
            services = frozenset(normalize_uuid(v) for v in advert.service_uuids)
            if FTMS_SERVICE not in services or len(results) >= 64:
                continue
            self._devices[device.address] = device
            results.append(Advertisement(
                device.address, (advert.local_name or device.name or "FTMS-Trainer")[:100], services
            ))
        return tuple(results)

    async def connect(self, device_id: str) -> GattProfile:
        if self._client is not None or device_id not in self._devices:
            raise OSError("Select a device from the latest scan")
        self._load()
        self._generation += 1
        generation = self._generation
        loop = asyncio.get_running_loop()

        def lost(client: Any) -> None:
            def deliver() -> None:
                if generation == self._generation and self._client is client and self._lost:
                    self._lost()
            loop.call_soon_threadsafe(deliver)

        client = self._client_factory(self._devices[device_id], disconnected_callback=lost)
        self._client = client
        try:
            async with asyncio.timeout(12):
                await client.connect()
                if not client.is_connected:
                    raise OSError("Connection not established")
                services = frozenset(normalize_uuid(s.uuid) for s in client.services)
                characteristics = {
                    normalize_uuid(c.uuid): frozenset(c.properties)
                    for s in client.services if normalize_uuid(s.uuid) == FTMS_SERVICE
                    for c in s.characteristics
                }
                return GattProfile(services, characteristics)
        except BaseException:
            await self.disconnect()
            raise

    def on_disconnect(self, callback: Callable[[], None] | None) -> None:
        self._lost = callback

    async def read(self, characteristic: str) -> bytes:
        if not self.connected or characteristic not in self.readable:
            raise OSError("Only FTMS features can be read")
        async with asyncio.timeout(3):
            return bytes(await self._client.read_gatt_char(characteristic))

    async def subscribe(self, characteristic: str, callback: Notification) -> None:
        if not self.connected or characteristic not in self.notifiable:
            raise OSError("Only Indoor Bike Data can be subscribed")
        loop = asyncio.get_running_loop()
        generation = self._generation

        def notified(_sender: Any, payload: bytearray) -> None:
            data = bytes(payload)

            def deliver() -> None:
                if generation == self._generation and self.connected:
                    callback(data)
            loop.call_soon_threadsafe(deliver)

        async with asyncio.timeout(3):
            await self._client.start_notify(characteristic, notified)

    async def write_control(self, payload: bytes) -> None:
        raise PermissionError("Physical trainer control is disabled")

    async def disconnect(self) -> None:
        self._generation += 1
        self._lost = None
        client, self._client = self._client, None
        if client is not None:
            async with asyncio.timeout(3):
                await client.disconnect()


class BleakTestTransport(BleakReadTransport):
    """The commissioning path permits only a separately armed, bounded power test."""

    readable = frozenset({FEATURE, POWER_RANGE})
    notifiable = frozenset({BIKE_DATA, CONTROL_POINT})

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._armed = False

    def arm_test(self, enabled: bool) -> None:
        self._armed = enabled

    async def write_control(self, payload: bytes) -> None:
        power = (len(payload) == 3 and payload[0] == 5
                 and 5 <= int.from_bytes(payload[1:], 'little', signed=True) <= 20)
        if not self._armed or not self.connected or not (
            payload in {b'\x00', b'\x07', b'\x08\x01'} or power
        ):
            raise PermissionError("Only explicitly armed commissioning commands are allowed")
        async with asyncio.timeout(3):
            await self._client.write_gatt_char(CONTROL_POINT, payload, response=True)

    async def disconnect(self) -> None:
        self._armed = False
        await super().disconnect()


class BleakSimulationTransport(BleakReadTransport):
    """Allow only the FTMS procedures used by the experimental grade mode."""

    notifiable = frozenset({BIKE_DATA, CONTROL_POINT})

    async def write_control(self, payload: bytes) -> None:
        grade_command = (
            len(payload) == 7
            and payload[0] == 0x11
            and abs(int.from_bytes(payload[3:5], "little", signed=True))
            <= EXPERIMENTAL_GRADE_LIMIT_PCT * 100
        )
        if not self.connected or not (
            payload in {b"\x00", b"\x07", b"\x08\x01"} or grade_command
        ):
            raise PermissionError("Only bounded FTMS simulation and start/stop are allowed")
        async with asyncio.timeout(3):
            await self._client.write_gatt_char(CONTROL_POINT, payload, response=True)


class BleakGearTransport(BleakReadTransport):
    """FTMS target-power transport used exclusively by the selected gear mode."""

    readable = frozenset({FEATURE, POWER_RANGE})
    notifiable = frozenset({BIKE_DATA, CONTROL_POINT})

    async def write_control(self, payload: bytes) -> None:
        power = (
            len(payload) == 3 and payload[0] == 0x05
            and 0 <= int.from_bytes(payload[1:], "little", signed=True) <= 100
        )
        if not self.connected or not (power or payload in {b"\x00", b"\x07", b"\x08\x01"}):
            raise PermissionError("Only bounded target power and start/stop are allowed")
        async with asyncio.timeout(3):
            await self._client.write_gatt_char(CONTROL_POINT, payload, response=True)
