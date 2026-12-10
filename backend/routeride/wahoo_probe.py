"""Standalone passive FTMS probe. It does not import the RouteRide server."""

import argparse
import asyncio
import json
import os
import platform
import struct
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from routeride.adapters.ftms_codec import decode_features, decode_indoor_bike_data
from routeride.adapters.ftms_transport import (
    BIKE_DATA,
    CONTROL_POINT,
    FEATURE,
    FTMS_SERVICE,
    POWER_RANGE,
)
from routeride.diagnostic_trace import DiagnosticTrace, bluetooth_failure_details
from routeride.domain.trainer import TrainerError

PREFERRED_TRAINER = "KICKR CORE 809F"


async def check(
    scanner: Any, make_client: Any, name: str, trace: DiagnosticTrace, scope: str
) -> str:
    trace.record("scan_started", scope=scope)
    try:
        async with asyncio.timeout(10):
            found = await scanner.discover(timeout=6, return_adv=True, service_uuids=[FTMS_SERVICE])
    except Exception as error:
        trace.record("scan_failed", **bluetooth_failure_details(error))
        return "scan_failed"
    matches = [
        device for device, advertisement in found.values()
        if (advertisement.local_name or device.name or "").casefold() == name.casefold()
    ]
    trace.record("scan_finished", ftms_devices=len(found), matching_devices=len(matches))
    if len(matches) != 1:
        return "trainer_not_unique" if matches else "trainer_not_found"

    client = None
    phase = "connect"
    outcome = "ftms_ready"
    try:
        kwargs = {"services": [FTMS_SERVICE]} if scope == "ftms" else {}
        client = make_client(matches[0], **kwargs)
        trace.record("connect_started", scope=scope)
        async with asyncio.timeout(22):
            await client.connect()
        if not client.is_connected:
            raise RuntimeError("The BLE link is not active")
        trace.record("connect_finished", scope=scope)
        phase = "ftms_profile"
        service = client.services.get_service(FTMS_SERVICE)
        if service is None:
            raise LookupError("FTMS service was not found")
        characteristics = {item.uuid.lower(): item.properties for item in service.characteristics}
        trace.record(
            "ftms_profile", feature_read="read" in characteristics.get(FEATURE, ()),
            power_range_read="read" in characteristics.get(POWER_RANGE, ()),
            bike_data_notify="notify" in characteristics.get(BIKE_DATA, ()),
            control_point_indicate="indicate" in characteristics.get(CONTROL_POINT, ()),
        )
        phase = "feature_read"
        async with asyncio.timeout(4):
            features = decode_features(bytes(await client.read_gatt_char(FEATURE)))
        trace.record(
            "features", machine_bits=features.machine_bits, target_bits=features.target_bits
        )
        if "read" in characteristics.get(POWER_RANGE, ()):
            try:
                async with asyncio.timeout(4):
                    raw = await client.read_gatt_char(POWER_RANGE)
                minimum, maximum, increment = struct.unpack("<hhH", raw)
                trace.record(
                    "power_range", minimum_w=minimum, maximum_w=maximum, increment_w=increment
                )
            except Exception as error:
                trace.record("power_range_failed", **bluetooth_failure_details(error))
        phase = "bike_data"
        first_frame = asyncio.Event()

        def receive(_sender: object, payload: bytearray) -> None:
            if first_frame.is_set():
                return
            try:
                values = decode_indoor_bike_data(bytes(payload))
            except TrainerError as error:
                trace.record("bike_data_invalid", **bluetooth_failure_details(error))
                return
            trace.record("bike_data_received", power_present=values.power_w is not None,
                         cadence_present=values.cadence_rpm is not None)
            first_frame.set()

        async with asyncio.timeout(4):
            await client.start_notify(BIKE_DATA, receive)
        trace.record("bike_data_subscribed")
        try:
            async with asyncio.timeout(7):
                await first_frame.wait()
        except TimeoutError:
            trace.record("bike_data_timeout")
            outcome = "ftms_ready_no_telemetry"
    except Exception as error:
        trace.record("probe_failed", phase=phase, **bluetooth_failure_details(error))
        outcome = phase + "_failed"
    finally:
        if client is not None:
            try:
                async with asyncio.timeout(4):
                    await client.disconnect()
                trace.record("disconnected")
            except Exception as error:
                trace.record("disconnect_failed", **bluetooth_failure_details(error))
                outcome = "disconnect_failed"
    return outcome


async def run_probe(name: str, trace: DiagnosticTrace) -> str:
    from bleak import BleakClient, BleakScanner

    outcome = await check(BleakScanner, BleakClient, name, trace, "ftms")
    trace.record("attempt_finished", scope="ftms", outcome=outcome)
    if outcome in {"connect_failed", "ftms_profile_failed", "feature_read_failed"}:
        outcome = await check(BleakScanner, BleakClient, name, trace, "all_services")
        trace.record("attempt_finished", scope="all_services", outcome=outcome)
    return outcome


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Wahoo-Test für Bluetooth und FTMS ohne Trainerlast"
    )
    parser.add_argument("--name", default=PREFERRED_TRAINER, help="Name des Trainers")
    parser.add_argument("--output", type=Path, help="Pfad für den JSON-Bericht")
    args = parser.parse_args()
    start = datetime.now(UTC)
    data_directory = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir())
    directory = data_directory / "RouteRide" / "Diagnose"
    path = args.output or directory / start.strftime("Wahoo-Bluetooth-Test-%Y%m%d-%H%M%SZ.json")
    trace = DiagnosticTrace()
    print("Schließe RouteRide und andere Trainer-Apps. Bewege die Pedale während des Tests leicht.")
    print("Die Bluetooth-Prüfung kann etwa eine Minute dauern.", flush=True)
    try:
        outcome = asyncio.run(run_probe(args.name, trace))
    except KeyboardInterrupt:
        outcome = "cancelled"
    except Exception as error:
        trace.record("probe_failed", phase="startup", **bluetooth_failure_details(error))
        outcome = "startup_failed"
    path.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "format": "routeride-wahoo-probe", "version": 1, "created_at": start.isoformat(),
        "platform": platform.system(), "os_version": platform.version(),
        "result": outcome, "trace": trace.snapshot(),
    }
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Ergebnis {outcome}\nBericht {path}")
    return 0 if outcome == "ftms_ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
