"""Injectable GATT contract and in-memory fake. No OS Bluetooth implementation."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from routeride.domain.trainer import TrainerConnectionError

FTMS_SERVICE = "00001826-0000-1000-8000-00805f9b34fb"
FEATURE = "00002acc-0000-1000-8000-00805f9b34fb"
BIKE_DATA = "00002ad2-0000-1000-8000-00805f9b34fb"
CONTROL_POINT = "00002ad9-0000-1000-8000-00805f9b34fb"
POWER_RANGE = "00002ad8-0000-1000-8000-00805f9b34fb"
Notification = Callable[[bytes], None]
MAX_CONTROL_POWER_W = 300


def require_bounded_control(payload: bytes, *, connected: bool) -> None:
    """The only commands any real transport may send: request control, start, stop, 0-300 W."""
    power = (
        len(payload) == 3 and payload[0] == 0x05
        and 0 <= int.from_bytes(payload[1:], "little", signed=True) <= MAX_CONTROL_POWER_W
    )
    if not connected or not (power or payload in {b"\x00", b"\x07", b"\x08\x01"}):
        raise PermissionError("Only bounded target power and start/stop are allowed")


class FTMSLinkError(TrainerConnectionError):
    """Public link failure code and optional numeric OS error, without device identifiers."""

    def __init__(self, reason: str, os_error: int | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.os_error = os_error


def normalize_uuid(value: str) -> str:
    value = value.lower()
    if len(value) == 4:
        return f"0000{value}-0000-1000-8000-00805f9b34fb"
    return value


@dataclass(frozen=True)
class Advertisement:
    device_id: str
    name: str
    services: frozenset[str]


@dataclass(frozen=True)
class GattProfile:
    services: frozenset[str]
    characteristics: dict[str, frozenset[str]] = field(default_factory=dict)


class GattTransport(Protocol):
    @property
    def connected(self) -> bool: ...

    async def discover(self) -> tuple[Advertisement, ...]: ...

    async def connect(self, device_id: str) -> GattProfile: ...

    def on_disconnect(self, callback: Callable[[], None] | None) -> None: ...

    async def read(self, characteristic: str) -> bytes: ...

    async def subscribe(self, characteristic: str, callback: Notification) -> None: ...

    async def write_control(self, payload: bytes) -> None: ...

    async def disconnect(self) -> None: ...


class FakeGattTransport:
    """Deterministic fake notifications/ACKs; explicit missing/malformed ACK injection."""

    def __init__(
        self,
        *,
        feature_bytes: bytes = bytes.fromhex("00 00 00 00 00 20 00 00"),
        responses: Sequence[bytes | None] = (),
        profile: GattProfile | None = None,
        advertisements: Sequence[Advertisement] | None = None,
    ) -> None:
        self.feature_bytes = feature_bytes
        self.profile = profile if profile is not None else GattProfile(
            frozenset({FTMS_SERVICE}),
            {FEATURE: frozenset({"read"}), BIKE_DATA: frozenset({"notify"}),
             CONTROL_POINT: frozenset({"write", "indicate"})},
        )
        self.advertisements = tuple(advertisements) if advertisements is not None else (
            Advertisement("fake:ftms", "Fake FTMS bike", frozenset({FTMS_SERVICE})),
        )
        self.responses = list(responses)
        self.sent_commands: list[bytes] = []
        self.subscriptions: dict[str, Notification] = {}
        self.operations: list[str] = []
        self.fail_write = False
        self._connected = False
        self._disconnect_callback: Callable[[], None] | None = None

    @property
    def connected(self) -> bool:
        return self._connected

    async def discover(self) -> tuple[Advertisement, ...]:
        return self.advertisements

    async def connect(self, device_id: str) -> GattProfile:
        if device_id not in {device.device_id for device in self.advertisements}:
            raise OSError("Unknown fake device")
        self._connected = True
        return self.profile

    def on_disconnect(self, callback: Callable[[], None] | None) -> None:
        self._disconnect_callback = callback

    async def read(self, characteristic: str) -> bytes:
        if not self.connected or characteristic != FEATURE:
            raise OSError("Fake characteristic unavailable")
        return self.feature_bytes

    async def subscribe(self, characteristic: str, callback: Notification) -> None:
        if not self.connected:
            raise OSError("Fake link disconnected")
        self.operations.append(f"subscribe:{characteristic}")
        self.subscriptions[characteristic] = callback

    async def write_control(self, payload: bytes) -> None:
        if not self.connected or self.fail_write:
            raise OSError("Fake write failed")
        self.operations.append(f"write:{payload.hex()}")
        self.sent_commands.append(bytes(payload))
        response = self.responses.pop(0) if self.responses else bytes((0x80, payload[0], 1))
        if response is not None:
            self.subscriptions[CONTROL_POINT](response)

    def emit_data(self, payload: bytes) -> None:
        if not self.connected:
            raise OSError("Fake link disconnected")
        self.subscriptions[BIKE_DATA](payload)

    def simulate_disconnect(self) -> None:
        self._connected = False
        if self._disconnect_callback is not None:
            self._disconnect_callback()

    async def disconnect(self) -> None:
        self._connected = False
        self.subscriptions.clear()
        self._disconnect_callback = None
