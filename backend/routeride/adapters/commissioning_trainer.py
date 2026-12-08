"""Passive connection and an explicitly armed bounded FTMS power test.

Bluetooth SIG FTMS 1.0.1 Control Point and GATT Specification Supplement:
Supported Power Range = SINT16 min/max W, UINT16 increment W.
No route simulation/Cog release and no control writes during connection.
"""

import asyncio
import struct

from routeride.adapters.ftms_codec import decode_response, response_matches
from routeride.adapters.ftms_transport import CONTROL_POINT, POWER_RANGE, GattTransport
from routeride.adapters.telemetry_trainer import DemoGattTransport, TelemetryTrainer
from routeride.domain.trainer import TrainerError


class CommissioningTrainer(TelemetryTrainer):
    def __init__(self, transport: GattTransport, *, timeout_s: float = 3) -> None:
        super().__init__(transport)
        self.timeout_s = timeout_s
        self.test_target_w: int | None = None
        self.power_range: dict[str, int] | None = None
        self.test_reason = "Noch nicht verbunden."
        self._pending: asyncio.Future[int] | None = None
        self._opcode = 0
        self._abandoned_opcode: int | None = None
        self._armed = False

    async def connect(self, device_id: str) -> None:
        self.test_target_w = None
        self.power_range = None
        self._abandoned_opcode = None
        await super().connect(device_id)
        self.test_reason = "Keine geeignete Leistungssteuerung gemeldet."
        if not (self.reported_features and self.reported_features['target_bits'] & (1 << 3)
                and self.profile and {'write', 'indicate'} <=
                self.profile.characteristics.get(CONTROL_POINT, frozenset())
                and 'read' in self.profile.characteristics.get(POWER_RANGE, frozenset())
                and callable(getattr(self.transport, 'arm_test', None))):
            return
        try:
            async with asyncio.timeout(self.timeout_s):
                raw = await self.transport.read(POWER_RANGE)
                if len(raw) != 6:
                    raise ValueError("Invalid power range")
                minimum, maximum, step = struct.unpack('<hhH', raw)
                if not 0 <= minimum <= maximum <= 32767 or step == 0:
                    raise ValueError("Invalid power limits")
                self.power_range = {'min_w': minimum, 'max_w': maximum, 'step_w': step}
                if minimum > 20:
                    return
                target = minimum + (min(20, maximum) - minimum) // step * step
                if target < 5:
                    return
                generation = self._generation

                def received(payload: bytes) -> None:
                    if generation != self._generation or not self._pending or self._pending.done():
                        return
                    if self._opcode == 0x08 and response_matches(payload, self._abandoned_opcode):
                        return
                    try:
                        result = decode_response(payload, self._opcode)
                    except TrainerError as error:
                        self._pending.set_exception(error)
                    else:
                        self._pending.set_result(result)

                await self.transport.subscribe(CONTROL_POINT, received)
                self.test_target_w = target
                self.test_reason = "Bereit für ausdrücklich bestätigten Ersttest."
        except Exception:
            self.test_reason = "Leistungsbereich/Bestätigungskanal nicht sicher verfügbar."

    async def _exchange(self, payload: bytes) -> None:
        if self._pending is not None:
            raise TrainerError("Another commissioning command is pending")
        pending = asyncio.get_running_loop().create_future()
        self._pending, self._opcode = pending, payload[0]
        try:
            async with asyncio.timeout(self.timeout_s):
                await self.transport.write_control(payload)
                if await pending != 1:
                    raise TrainerError("Trainer hat den Testbefehl abgelehnt.")
        except (asyncio.CancelledError, TimeoutError):
            if self._opcode != 0x08:
                self._abandoned_opcode = self._opcode
            raise
        finally:
            if not pending.done():
                pending.cancel()
            elif not pending.cancelled():
                pending.exception()
            self._pending = None

    async def begin_test(self) -> None:
        if self.test_target_w is None or self._armed:
            raise TrainerError("Leistungstest nicht verfügbar.")
        self.transport.arm_test(True)
        self._armed = True
        await self._exchange(b'\x00')
        await self._exchange(struct.pack('<Bh', 5, self.test_target_w))
        await self._exchange(b'\x07')

    async def end_test(self) -> bool:
        if not self._armed:
            return False
        try:
            await self._exchange(b'\x08\x01')
            return True
        except Exception:
            return False
        finally:
            self.transport.arm_test(False)
            self._armed = False

    async def disconnect(self) -> None:
        if callable(getattr(self.transport, 'arm_test', None)):
            self.transport.arm_test(False)
        self._armed = False
        await super().disconnect()


class DemoCommissioningTransport(DemoGattTransport):
    """Periodic fake frames, range and ACKs; no OS Bluetooth."""

    def __init__(self) -> None:
        super().__init__()
        self.feature_bytes = bytes.fromhex('00 40 00 00 08 20 00 00')
        self.profile.characteristics[POWER_RANGE] = frozenset({'read'})
        self.armed = False

    def arm_test(self, enabled: bool) -> None:
        self.armed = enabled

    async def read(self, characteristic: str) -> bytes:
        if characteristic == POWER_RANGE and self.connected:
            return struct.pack('<hhH', 0, 1000, 1)
        return await super().read(characteristic)

    async def write_control(self, payload: bytes) -> None:
        if not self.armed:
            raise PermissionError("Fake test is not armed")
        await super().write_control(payload)
