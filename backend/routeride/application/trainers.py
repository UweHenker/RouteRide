"""Explicit discovery and short-lived opaque device selections; no background scan."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from uuid import uuid4

from routeride.adapters.bleak_transport import (
    BleakCheckTransport,
    BleakGearTransport,
    BleakReadTransport,
    BleakSimulationTransport,
)
from routeride.adapters.ftms_trainer import FTMSTrainer
from routeride.adapters.ftms_transport import FTMS_SERVICE, GattTransport
from routeride.adapters.telemetry_trainer import DemoGattTransport, TelemetryTrainer
from routeride.application.clock import RealtimeClock
from routeride.application.trainer_check import CHECK_DURATION_S, check_trainer
from routeride.application.training import TrainingEngine
from routeride.diagnostic_trace import bluetooth_failure_details, trace_event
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
                 transport_factory: Callable[[], GattTransport] = BleakReadTransport,
                 gear_factory: Callable[[], GattTransport] = BleakGearTransport,
                 simulation_factory: Callable[[], GattTransport] = BleakSimulationTransport,
                 check_factory: Callable[[], GattTransport] = BleakCheckTransport,
                 check_duration_s: float = CHECK_DURATION_S,
                 ) -> None:
        self.bluetooth_enabled = bluetooth_enabled
        self._factory = transport_factory
        self._simulation_factory = simulation_factory
        self._gear_factory = gear_factory
        self._check_factory = check_factory
        self._check_duration_s = check_duration_s
        self.last_check: dict | None = None
        self._selections: dict[str, Selection] = {}
        self._names: dict[str, str] = {}
        self._lock = asyncio.Lock()

    async def scan(self, mode: str) -> list[dict[str, str]]:
        trace_event("trainer_scan", mode=mode)
        # ble_test is a synthetic read-only Bluetooth trainer for automated tests; no OS access.
        if mode not in {"ble", "ble_test", "ble_simulation", "ble_gear", "ble_check"} or (
            mode != "ble_test" and not self.bluetooth_enabled
        ):
            raise TrainerSelectionError("Bluetooth ist nicht aktiviert. MockTrainer verwenden.")
        if self._lock.locked():
            raise TrainerSelectionError("Eine Trainersuche läuft bereits.")
        async with self._lock:
            # Each scan replaces old selections. Never persist addresses or auto-reconnect.
            self._selections.clear()
            self._names.clear()
            if mode == "ble_test":
                transport = DemoGattTransport()
            elif mode == "ble_gear":
                transport = self._gear_factory()
            elif mode == "ble_simulation":
                transport = self._simulation_factory()
            elif mode == "ble_check":
                transport = self._check_factory()
            else:
                transport = self._factory()
            try:
                async with asyncio.timeout(10):
                    devices = await transport.discover()
            except Exception as error:
                trace_event("trainer_scan_failed", mode=mode, **bluetooth_failure_details(error))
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
                name = ("Bluetooth-Testtrainer (simuliert)" if mode == "ble_test"
                        else device.name[:100])
                self._names[token] = name
                results.append({"id": token, "name": name, "kind": mode})
            trace_event("trainer_scan_finished", mode=mode, found=len(results))
            return results

    def _take(self, token: str) -> Selection:
        selection = self._selections.pop(token, None)
        if selection is None or selection.expires_s < time.monotonic():
            trace_event("trainer_selection_expired")
            raise TrainerSelectionError(
                "Trainerauswahl abgelaufen. Bitte erneut suchen und wählen."
            )
        return selection

    async def check(self, token: str) -> dict:
        """Read-only trainer check. Accepts only check or simulated read-only selections."""
        selection = self._take(token)
        self._selections.clear()
        if selection.kind not in {"ble_check", "ble_test"}:
            raise TrainerSelectionError("Für „Trainer prüfen“ bitte dort erneut suchen.")
        name = self._names.pop(token, "Trainer")
        result = await check_trainer(selection.transport, selection.device_id, name,
                                     duration_s=self._check_duration_s)
        # The diagnostics report keeps no device name or address.
        self.last_check = {key: value for key, value in result.items() if key != "name"}
        return result

    def engine(self, token: str, segment: SegmentProfile, name: str) -> TrainingEngine:
        selection = self._take(token)
        if selection.kind == "ble_check":
            raise TrainerSelectionError("Diese Auswahl dient nur „Trainer prüfen“.")
        # One selected transport per session; no global active hardware connection.
        self._selections.clear()
        trace_event("trainer_preparation", mode=selection.kind)
        simulation = selection.kind in {"ble_simulation", "ble_gear"}
        trainer = (
            # Allow the Windows link timeout plus four bounded FTMS reads/subscriptions.
            FTMSTrainer(selection.transport, connection_timeout_s=44, defer_control=True,
                        power_mode=selection.kind == "ble_gear")
            if simulation else TelemetryTrainer(selection.transport)
        )
        return TrainingEngine(
            segment, name, trainer, RealtimeClock(),
            device_id=selection.device_id, trainer_type=selection.kind,
            telemetry_only=not simulation, command_timeout_s=20, prepare_timeout_s=49,
        )
