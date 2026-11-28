"""FIT Activity encoding of an immutable archived virtual ride; no trainer I/O."""

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from math import floor, isfinite
from typing import Any

from garmin_fit_sdk import Encoder, Profile

from routeride.domain.history import MAX_HISTORY_SAMPLES

FIT_EPOCH = datetime(1989, 12, 31, tzinfo=UTC)
MAX_FIT_SECONDS = (2**32 - 2) / 1000


class FITExportError(ValueError):
    pass


def _number(value: Any, minimum: float, maximum: float) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not isfinite(value)
        or not minimum <= value <= maximum
    ):
        raise FITExportError(
            "Ein Wert liegt außerhalb des FIT-Bereichs. Bitte den vollständigen CSV-Export nutzen."
        )
    return float(value)


def _date(value: str) -> datetime:
    try:
        date = datetime.fromisoformat(value)
        if date.tzinfo is None:
            raise ValueError
        date = date.astimezone(UTC)
        if not 0 <= (date - FIT_EPOCH).total_seconds() < 2**32 - 1:
            raise ValueError
        return date
    except (ValueError, OverflowError, TypeError) as e:
        raise FITExportError("Die Aufzeichnung enthält keinen gültigen FIT-Zeitstempel.") from e


def encode_activity(summary: dict[str, Any], samples: Iterable[dict[str, Any]]) -> bytes:
    """Second-resolution UTC timeline: active engine time plus recorded pause duration.

    Extra state frames may share a FIT timestamp; their order is preserved. Missing
    values are omitted (FIT invalid), never replaced with sensor zeroes. Coordinates
    are virtual route positions only; legacy archives may have none.
    """
    start = _date(summary["started_at"]).replace(microsecond=0)
    encoder = Encoder()

    def write(name: str, **fields: Any) -> None:
        encoder.on_mesg(Profile["mesg_num"][name], fields)

    write(
        "FILE_ID",
        type="activity",
        manufacturer="development",
        product=1,
        product_name="RouteRide",
        time_created=start,
    )
    write(
        "DEVICE_INFO",
        timestamp=start,
        manufacturer="development",
        product=1,
        product_name="RouteRide virtual ride",
        software_version=0.1,
    )
    write("EVENT", timestamp=start, event="timer", event_type="start", event_group=0)
    pause_start: datetime | None = None
    paused_s = previous_elapsed = previous_distance = 0.0
    previous_wall: datetime | None = None
    timer_running = True
    end = start
    count = 0
    for sample in samples:
        count += 1
        if count > MAX_HISTORY_SAMPLES or sample["sequence"] != count:
            raise FITExportError("Die Aufzeichnung ist unvollständig; bitte CSV verwenden.")
        active = _number(sample["elapsed_s"], previous_elapsed, MAX_FIT_SECONDS)
        distance = _number(sample["distance_m"], previous_distance, (2**32 - 2) / 100)
        wall = _date(sample["recorded_at"])
        if previous_wall is not None and wall < previous_wall:
            raise FITExportError("Die Aufzeichnungsuhr lief rückwärts; bitte CSV verwenden.")
        paused_now = (wall - pause_start).total_seconds() if pause_start else 0.0
        if pause_start and sample["state"] != "paused":
            paused_s += paused_now
            paused_now = 0
            pause_start = None
        duration = _number(active + paused_s + paused_now, 0, MAX_FIT_SECONDS)
        end = start + timedelta(seconds=floor(duration))
        _date(end.isoformat())
        running = sample["state"] == "running"
        if running != timer_running:
            write(
                "EVENT",
                timestamp=end,
                event="timer",
                event_type="start" if running else "stop_all",
                event_group=0,
            )
            timer_running = running
        if sample["state"] == "paused" and pause_start is None:
            pause_start = wall
        record: dict[str, Any] = {"timestamp": end, "distance": distance}
        for source, target, lower, upper in (
            ("elevation_m", "enhanced_altitude", -500, (2**32 - 2) / 5 - 500),
            ("virtual_speed_mps", "enhanced_speed", 0, (2**32 - 2) / 1000),
            ("power_w", "power", 0, 65534),
        ):
            if (value := sample.get(source)) is not None:
                number = _number(value, lower, upper)
                record[target] = round(number) if target == "power" else number
        if (heart_rate := sample.get("heart_rate_bpm")) is not None:
            record["heart_rate"] = round(_number(heart_rate, 1, 254))
        if (cadence := sample.get("cadence_rpm")) is not None:
            cadence = _number(cadence, 0, 254)
            record["cadence"] = floor(cadence)
            record["fractional_cadence"] = floor((cadence % 1) * 128) / 128
        lat, lon = sample.get("latitude_deg"), sample.get("longitude_deg")
        if lat is not None and lon is not None:
            record["position_lat"] = round(_number(lat, -90, 90) * 2**31 / 180)
            record["position_long"] = min(2**31 - 2, round(_number(lon, -180, 180) * 2**31 / 180))
        write("RECORD", **record)
        previous_elapsed, previous_distance, previous_wall = active, distance, wall
    if count != summary["last_sequence"] or not count:
        raise FITExportError("Die Aufzeichnung ist unvollständig; bitte CSV verwenden.")
    if timer_running:
        write("EVENT", timestamp=end, event="timer", event_type="stop_all", event_group=0)
    totals = dict(
        timestamp=end,
        start_time=start,
        total_elapsed_time=duration,
        total_timer_time=previous_elapsed,
        total_distance=previous_distance,
        sport="cycling",
        sub_sport="indoor_cycling",
        event_type="stop",
    )
    write("LAP", message_index=0, event="lap", **totals)
    write(
        "SESSION",
        message_index=0,
        event="session",
        first_lap_index=0,
        num_laps=1,
        sport_profile_name="RouteRide " + summary["trainer_type"],
        **totals,
    )
    write(
        "ACTIVITY",
        timestamp=end,
        total_timer_time=previous_elapsed,
        num_sessions=1,
        type="manual",
        event="activity",
        event_type="stop",
    )
    return bytes(encoder.close())
