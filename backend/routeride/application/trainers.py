"""Explicit discovery and short-lived opaque device selections; no background scan."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from uuid import uuid4

from routeride.adapters.bleak_transport import BleakTestTransport
from routeride.adapters.commissioning_trainer import (
    CommissioningTrainer,
    DemoCommissioningTransport,
)
from routeride.adapters.ftms_transport import FTMS_SERVICE, GattTransport
from routeride.application.clock import RealtimeClock
from routeride.application.training import TrainingEngine
from routeride.domain.route_profile import SegmentProfile


class TrainerSelectionError(ValueError):
    pass


@dataclass(frozen=True)
class Selection:
    transport: GattTransport
    device_id: str
    kind: str
    expires_s: float


class TrainerDiscovery:
    def __init__(self, *, bluetooth_enabled: bool = False,
                 transport_factory: Callable[[], GattTransport] = BleakTestTransport) -> None:
        self.bluetooth_enabled = bluetooth_enabled
        self._factory = transport_factory
        self._selections: dict[str, Selection] = {}
        self._lock = asyncio.Lock()

    async def scan(self, mode: str) -> list[dict[str, str]]:
        if mode not in {"ble", "ble_test"} or (mode == "ble" and not self.bluetooth_enabled):
            raise TrainerSelectionError("Bluetooth ist nicht aktiviert. Testtrainer verwenden.")
        if self._lock.locked():
            raise TrainerSelectionError("Eine Trainersuche läuft bereits.")
        async with self._lock:
            # Each scan replaces old selections. Never persist addresses or auto-reconnect.
            self._selections.clear()
            transport = DemoCommissioningTransport() if mode == "ble_test" else self._factory()
            try:
                async with asyncio.timeout(10):
                    devices = await transport.discover()
            except Exception:
                raise TrainerSelectionError(
                    "Bluetooth-Suche fehlgeschlagen. "
                    "Installation, Bluetooth und Berechtigung prüfen."
                ) from None
            results = []
            for device in devices[:64]:
                if FTMS_SERVICE not in device.services:
                    continue
                token = str(uuid4())
                self._selections[token] = Selection(
                    transport, device.device_id, mode, time.monotonic() + 120
                )
                results.append({"id": token, "name": "Bluetooth-Testtrainer (simuliert)"
                                if mode == "ble_test" else device.name[:100], "kind": mode})
            return results

    def engine(self, token: str, segment: SegmentProfile, name: str) -> TrainingEngine:
        selection = self._selections.pop(token, None)
        if selection is None or selection.expires_s < time.monotonic():
            raise TrainerSelectionError(
                "Trainerauswahl abgelaufen. Bitte erneut suchen und wählen."
            )
        # One selected transport per session; no global active hardware connection.
        self._selections.clear()
        return TrainingEngine(
            segment, name, CommissioningTrainer(selection.transport), RealtimeClock(),
            device_id=selection.device_id, trainer_type=selection.kind,
            telemetry_only=True, command_timeout_s=20,
        )
