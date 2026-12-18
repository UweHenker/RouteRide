"""Read-only trainer check (ADR 0021): connect, read, listen, disconnect. Never writes."""

import asyncio
import struct
import time
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any

from routeride.adapters.ftms_codec import (
    FTMSProtocolError,
    decode_features,
    decode_indoor_bike_data,
)
from routeride.adapters.ftms_transport import (
    BIKE_DATA,
    CONTROL_POINT,
    FEATURE,
    FTMS_SERVICE,
    POWER_RANGE,
    GattTransport,
)
from routeride.diagnostic_trace import bluetooth_failure_details, trace_event

CHECK_DURATION_S = 15.0
CONNECT_TIMEOUT_S = 37.0
MAX_SAMPLES = 64

MACHINE_FEATURES = {
    1: "Kadenz", 2: "Distanz", 7: "Widerstandsstufe", 9: "Energie", 10: "Herzfrequenz",
    12: "Fahrzeit", 14: "Leistungsmessung",
}
TARGET_FEATURES = {
    1: "Steigung", 2: "Widerstand", 3: "Zielleistung (ERG)", 13: "Fahrsimulation",
    14: "Radumfang", 15: "Spin-down", 16: "Zielkadenz",
}


class TrainerCheckError(RuntimeError):
    pass


def _named_bits(bits: int, names: dict[int, str]) -> list[str]:
    return [name for bit, name in names.items() if bits & (1 << bit)]


def _sample(elapsed_s: float, payload: bytes) -> dict[str, Any]:
    flags_hex = payload[:2][::-1].hex() if len(payload) >= 2 else None
    entry: dict[str, Any] = {
        "elapsed_s": round(elapsed_s, 2), "flags_hex": flags_hex, "raw_hex": payload.hex(" "),
        "power_w": None, "cadence_rpm": None, "speed_kmh": None, "error": None,
    }
    try:
        values = decode_indoor_bike_data(payload)
    except FTMSProtocolError as error:
        # Shown and reported per frame: the point of the check is to reveal such frames.
        entry["error"] = str(error)
        return entry
    entry["power_w"] = values.power_w
    entry["cadence_rpm"] = values.cadence_rpm
    entry["speed_kmh"] = None if values.speed_mps is None else round(values.speed_mps * 3.6, 2)
    return entry


async def check_trainer(transport: GattTransport, device_id: str, name: str, *,
                        duration_s: float = CHECK_DURATION_S) -> dict[str, Any]:
    """Return capabilities, power range and live frames. No Control Point access at all."""
    started_at = datetime.now(UTC).isoformat()
    samples: list[dict[str, Any]] = []
    dropped_samples = 0
    start = time.monotonic()
    lost = asyncio.Event()

    def received(payload: bytes) -> None:
        nonlocal dropped_samples
        if len(samples) >= MAX_SAMPLES:
            dropped_samples += 1
            return
        samples.append(_sample(time.monotonic() - start, bytes(payload)))

    trace_event("trainer_check_started", duration_s=duration_s)
    try:
        try:
            async with asyncio.timeout(CONNECT_TIMEOUT_S):
                profile = await transport.connect(device_id)
                characteristics = {
                    uuid: sorted(props) for uuid, props in profile.characteristics.items()
                }
                if FTMS_SERVICE not in profile.services:
                    raise TrainerCheckError("Der Trainer meldet keinen FTMS-Dienst.")
                features = decode_features(await transport.read(FEATURE))
                power_range: dict[str, int] | None = None
                power_range_error: str | None = None
                if "read" in profile.characteristics.get(POWER_RANGE, frozenset()):
                    try:
                        raw = await transport.read(POWER_RANGE)
                        if len(raw) != 6:
                            raise TrainerCheckError("Leistungsbereich hat keine 6 Byte.")
                        minimum, maximum, increment = struct.unpack("<hhH", raw)
                        power_range = {"minimum_w": minimum, "maximum_w": maximum,
                                       "increment_w": increment}
                    except (OSError, TrainerCheckError) as error:
                        power_range_error = f"Leistungsbereich nicht lesbar: {error}"
                        trace_event("trainer_check_power_range_failed",
                                    **bluetooth_failure_details(error))
                else:
                    power_range_error = "Der Trainer bietet keinen lesbaren Leistungsbereich."
                transport.on_disconnect(lost.set)
                await transport.subscribe(BIKE_DATA, received)
        except TrainerCheckError:
            raise
        except Exception as error:
            trace_event("trainer_check_failed", **bluetooth_failure_details(error))
            raise TrainerCheckError(
                "Verbindung oder Lesen fehlgeschlagen. Trainer einschalten, andere Apps "
                "schließen und erneut suchen."
            ) from error
        with suppress(TimeoutError):
            async with asyncio.timeout(duration_s):
                await lost.wait()
    finally:
        try:
            await transport.disconnect()
        except Exception as error:
            trace_event("trainer_check_disconnect_failed", **bluetooth_failure_details(error))
    decoded = [s for s in samples if s["error"] is None]
    result = {
        "started_at": started_at,
        "name": name[:100],
        "duration_s": duration_s,
        "connection_lost": lost.is_set(),
        "control_point_present": CONTROL_POINT in profile.characteristics,
        "characteristics": characteristics,
        "features": {
            "machine_bits_hex": f"{features.machine_bits:08x}",
            "target_bits_hex": f"{features.target_bits:08x}",
            "machine": _named_bits(features.machine_bits, MACHINE_FEATURES),
            "target": _named_bits(features.target_bits, TARGET_FEATURES),
        },
        "power_range": power_range,
        "power_range_error": power_range_error,
        "samples": samples,
        "dropped_samples": dropped_samples,
        "decoded_samples": len(decoded),
        "flags_seen": sorted({s["flags_hex"] for s in samples if s["flags_hex"]}),
        "writes_sent": 0,
    }
    trace_event("trainer_check_finished", samples=len(samples), decoded=len(decoded),
                connection_lost=lost.is_set())
    return result
