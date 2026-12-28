"""Explicit discovery and short-lived opaque device selections; no background scan."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from uuid import uuid4

from routeride.adapters.bleak_transport import BleakGearTransport, BleakReadTransport
from routeride.adapters.dircon_transport import DirconTransport
from routeride.adapters.ftms_trainer import FTMSTrainer
from routeride.adapters.ftms_transport import FTMS_SERVICE, FTMSLinkError, GattTransport
from routeride.adapters.telemetry_trainer import DemoGattTransport, TelemetryTrainer
from routeride.application.clock import RealtimeClock
from routeride.application.training import TrainingEngine
from routeride.diagnostic_trace import bluetooth_failure_details, trace_event
from routeride.domain.route_profile import SegmentProfile
from routeride.domain.trainer import GEAR_CONTROL_TYPES


class TrainerSelectionError(ValueError):
    pass


def _wifi_failure(error: Exception) -> str:
    if isinstance(error, FTMSLinkError) and error.reason == "dircon_protocol":
        return "Unter dieser Adresse antwortet ein Gerät, aber kein Trainer mit WLAN-Steuerung."
    if isinstance(error, FTMSLinkError | TimeoutError):
        return (
            "Trainer unter dieser Adresse nicht erreichbar. Prüfe IP-Adresse, WLAN des Trainers "
            "und ob keine andere App ihn belegt."
        )
    return "WLAN-Suche fehlgeschlagen. Prüfe die Netzwerkverbindung dieses PCs."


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
                 wifi_factory: Callable[[str | None], GattTransport] = DirconTransport,
                 ) -> None:
        self.bluetooth_enabled = bluetooth_enabled
        self._factory = transport_factory
        self._gear_factory = gear_factory
        self._wifi_factory = wifi_factory
        self._selections: dict[str, Selection] = {}
        self._names: dict[str, str] = {}
        self._lock = asyncio.Lock()

    async def scan(self, mode: str, *, address: str | None = None) -> list[dict[str, str]]:
        trace_event("trainer_scan", mode=mode)
        # ble_test is a synthetic read-only Bluetooth trainer for automated tests; no OS access.
        # wifi_gear (#256) needs no Bluetooth; it asks the home network after an explicit choice.
        if mode not in {"ble", "ble_test", "ble_gear", "wifi_gear"} or (
            mode in {"ble", "ble_gear"} and not self.bluetooth_enabled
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
            elif mode == "wifi_gear":
                try:
                    transport = self._wifi_factory(address)
                except ValueError:
                    raise TrainerSelectionError(
                        "Bitte eine IP-Adresse aus dem Heimnetz eingeben, z. B. 192.168.1.20."
                    ) from None
            else:
                transport = self._factory()
            try:
                async with asyncio.timeout(10):
                    devices = await transport.discover()
            except Exception as error:
                trace_event("trainer_scan_failed", mode=mode, **bluetooth_failure_details(error))
                if mode == "wifi_gear":
                    raise TrainerSelectionError(_wifi_failure(error)) from None
                raise TrainerSelectionError(
                    "Bluetooth-Suche fehlgeschlagen. "
                    "Installation, Bluetooth und Berechtigung prüfen."
                ) from None
            results = []
            if address is not None and not any(FTMS_SERVICE in d.services for d in devices):
                raise TrainerSelectionError(
                    "Das Gerät unter dieser Adresse bietet keine Trainersteuerung (FTMS) an."
                )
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

    def engine(self, token: str, segment: SegmentProfile, name: str) -> TrainingEngine:
        selection = self._take(token)
        # One selected transport per session; no global active hardware connection.
        self._selections.clear()
        trace_event("trainer_preparation", mode=selection.kind)
        simulation = selection.kind in GEAR_CONTROL_TYPES
        trainer = (
            # Allow the Windows link timeout plus four bounded FTMS reads/subscriptions.
            FTMSTrainer(selection.transport, connection_timeout_s=44, defer_control=True,
                        power_mode=simulation)
            if simulation else TelemetryTrainer(selection.transport)
        )
        return TrainingEngine(
            segment, name, trainer, RealtimeClock(),
            device_id=selection.device_id, trainer_type=selection.kind,
            telemetry_only=not simulation, command_timeout_s=20, prepare_timeout_s=49,
            auto_start=simulation,  # ADR 0038
        )
