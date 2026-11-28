import io
import struct
from datetime import UTC, datetime, timedelta
from pathlib import Path

import fitdecode
import pytest
from garmin_fit_sdk import CrcCalculator, Decoder, Encoder, Profile, Stream

from routeride.adapters.fit_export import FITExportError, encode_activity
from routeride.adapters.fit_import import parse_fit
from routeride.adapters.gpx_import import GPXImportError
from routeride.adapters.route_import import parse_route
from routeride.domain.route_profile import build_profile

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures/fit"
START = datetime(2026, 1, 1, 12, tzinfo=UTC)


def decoded(payload):
    # Independent implementation from the SDK encoder, including header/file CRC.
    with fitdecode.FitReader(
        io.BytesIO(payload),
        check_crc=fitdecode.CrcCheck.RAISE,
        error_handling=fitdecode.ErrorHandling.RAISE,
    ) as reader:
        return [frame for frame in reader if isinstance(frame, fitdecode.FitDataMessage)]


def fit_bytes(*, kind="course", records=None, file_id=True):
    encoder = Encoder()
    if file_id:
        encoder.on_mesg(
            Profile["mesg_num"]["FILE_ID"],
            {
                "type": kind,
                "manufacturer": "development",
                "product": 1,
                "time_created": START,
            },
        )
    for record in records or [
        {"timestamp": START, "position_lat": 0, "position_long": 0},
        {"timestamp": START + timedelta(seconds=10), "position_lat": 0, "position_long": 100},
    ]:
        encoder.on_mesg(Profile["mesg_num"]["RECORD"], record)
    return bytes(encoder.close())


def archive():
    rows = []
    for index, (state, wall, active, power) in enumerate(
        [
            ("running", 0, 0, 0),
            ("running", 1, 1, None),
            ("paused", 2, 2, 150),
            ("paused", 12, 2, 150),
            ("running", 12, 2, 150),
            ("running", 13, 3, 150),
            ("finished", 15, 5, None),
        ],
        1,
    ):
        rows.append(
            dict(
                sequence=index,
                state=state,
                recorded_at=(START + timedelta(seconds=wall)).isoformat(),
                elapsed_s=active,
                distance_m=active * 2,
                power_w=power,
                cadence_rpm=80.5,
                virtual_speed_mps=5 if state == "running" else 0,
                elevation_m=100,
                latitude_deg=52.52,
                longitude_deg=13.405 + active / 10000,
            )
        )
    return dict(started_at=START.isoformat(), trainer_type="mock", last_sequence=len(rows)), rows


@pytest.mark.parametrize("kind", ["activity", "course"])
def test_synthetic_references_import_with_crc_and_official_decoder(kind):
    payload = (FIXTURES / f"synthetic-{kind}.fit").read_bytes()
    decoder = Decoder(Stream.from_byte_array(bytearray(payload)))
    assert decoder.check_integrity()
    _, errors = decoder.read()
    assert errors == []
    route = parse_route(payload)
    assert route.point_count == (7 if kind == "activity" else 3)
    assert route.segment_count == (3 if kind == "activity" else 1)
    first = route.tracks[0].segments[0].points[0]
    assert first.latitude_deg == pytest.approx(52.52, abs=1e-7)
    assert first.longitude_deg == pytest.approx(13.405, abs=1e-7)
    assert first.recorded_at == START
    assert first.elevation_m == 100
    if kind == "activity":
        assert route.tracks[0].segments[1].points[0].elevation_m is None
        assert {w.code for w in route.warnings} == {"missing_elevation", "fit_position_gaps"}
        assert build_profile(route).distance_m < 250  # No connection across the GPS gap.
    else:
        assert route.name == "Synthetische FIT-Strecke"


@pytest.mark.parametrize("damage", ["crc", "header", "truncated", "trailing", "chained"])
def test_invalid_or_multiple_fit_files_are_rejected(damage):
    payload = bytearray((FIXTURES / "synthetic-course.fit").read_bytes())
    if damage == "crc":
        payload[-1] ^= 1
    elif damage == "header":
        payload[12] ^= 1
    elif damage == "truncated":
        payload.pop()
    elif damage == "trailing":
        payload += b"trailing"
    else:
        payload += bytes(payload)
    with pytest.raises(GPXImportError, match="FIT") as error:
        parse_fit(bytes(payload))
    assert error.value.code == "invalid_fit"


@pytest.mark.parametrize("case", ["type", "identifier", "no_gps", "coordinate"])
def test_unsupported_or_unusable_fit_has_explicit_error(case):
    kwargs = {}
    expected = "invalid_fit"
    if case == "type":
        kwargs["kind"] = "workout"
        expected = "unsupported_fit"
    elif case == "identifier":
        kwargs["file_id"] = False
    elif case == "no_gps":
        kwargs["records"] = [{"timestamp": START, "power": 150}]
        expected = "no_fit_route"
    else:
        kwargs["records"] = [{"position_lat": 2**30 + 1, "position_long": 0}]
        expected = "invalid_point"
    with pytest.raises(GPXImportError) as error:
        parse_fit(fit_bytes(**kwargs))
    assert error.value.code == expected


def test_missing_heights_and_times_remain_unknown_and_limits_are_enforced(monkeypatch):
    payload = fit_bytes(
        records=[
            {"position_lat": 0, "position_long": 0},
            {"position_lat": 0, "position_long": 100},
        ]
    )
    route = parse_fit(payload)
    assert all(
        p.elevation_m is None and p.recorded_at is None for p in route.tracks[0].segments[0].points
    )
    with pytest.raises(GPXImportError) as error:
        parse_fit(payload, max_bytes=10)
    assert error.value.code == "file_too_large"
    monkeypatch.setattr("routeride.adapters.fit_import.MAX_POINTS", 1)
    with pytest.raises(GPXImportError) as error:
        parse_fit(payload)
    assert error.value.code == "resource_limit"

    monkeypatch.setattr("routeride.adapters.fit_import.MAX_FIT_FRAMES", 1)
    with pytest.raises(GPXImportError) as error:
        parse_fit(payload)
    assert error.value.code == "resource_limit"


def test_big_endian_compressed_timestamps_and_legacy_twelve_byte_header():
    compressed = (FIXTURES / "synthetic-compressed.fit").read_bytes()
    route = parse_fit(compressed)
    points = route.tracks[0].segments[0].points
    assert [p.recorded_at for p in points] == [START + timedelta(seconds=s) for s in [0, 10, 20]]
    assert [p.elevation_m for p in points] == [100, 101, 102]
    assert points[2].longitude_deg == pytest.approx(2000 * 180 / 2**31)
    modern = (FIXTURES / "synthetic-course.fit").read_bytes()
    legacy = bytes([12]) + modern[1:12] + modern[14:-2]
    legacy += struct.pack("<H", CrcCalculator.calculate_crc(legacy, 0, len(legacy)))
    assert parse_fit(legacy) == parse_fit(modern)


def test_relative_fit_system_time_does_not_invent_utc_dates():
    payload = fit_bytes(
        records=[
            {"timestamp": 0, "position_lat": 0, "position_long": 0},
            {"timestamp": 10, "position_lat": 0, "position_long": 1000},
        ]
    )
    route = parse_fit(payload)
    assert all(p.recorded_at is None for p in route.tracks[0].segments[0].points)
    assert any(w.code == "fit_relative_time" and w.count == 2 for w in route.warnings)


def test_export_independent_decoder_checks_activity_totals_pauses_units_nulls_and_gps():
    summary, rows = archive()
    payload = encode_activity(summary, iter(rows))
    messages = decoded(payload)
    kinds = [m.name for m in messages]
    assert kinds.count("record") == len(rows)
    assert all(k in kinds for k in ["file_id", "device_info", "lap", "session", "activity"])
    records = [m for m in messages if m.name == "record"]
    assert records[0].get_value("power") == 0
    assert records[1].get_value("power", fallback=None) is None
    assert records[0].get_value("cadence") == 80
    assert records[0].get_value("fractional_cadence") == 0.5
    assert records[0].get_value("enhanced_speed") == 5
    assert records[0].get_value("enhanced_altitude") == 100
    assert records[0].get_value("position_lat") * 180 / 2**31 == pytest.approx(52.52, abs=1e-7)
    assert records[-1].get_value("timestamp") == START + timedelta(seconds=15)
    session = next(m for m in messages if m.name == "session")
    assert session.get_value("total_timer_time") == 5
    assert session.get_value("total_elapsed_time") == 15
    assert session.get_value("total_distance") == 10
    assert session.get_value("sport") == "cycling"
    assert session.get_value("sub_sport") == "indoor_cycling"
    assert session.get_value("sport_profile_name") == "RouteRide mock"
    events = [m.get_value("event_type") for m in messages if m.name == "event"]
    assert events == ["start", "stop_all", "start", "stop_all"]
    assert parse_fit(payload).point_count == len(rows)


def test_legacy_export_has_no_invented_position_and_omits_missing_sensors():
    summary, rows = archive()
    for row in rows:
        del row["latitude_deg"], row["longitude_deg"]
        row["cadence_rpm"] = row["elevation_m"] = None
    records = [m for m in decoded(encode_activity(summary, rows)) if m.name == "record"]
    assert all(
        not m.has_field("position_lat") and not m.has_field("position_long") for m in records
    )
    assert all(not m.has_field("cadence") and not m.has_field("enhanced_altitude") for m in records)


@pytest.mark.parametrize("case", ["incomplete", "order", "cadence", "altitude", "clock", "time"])
def test_unrepresentable_or_incomplete_export_fails_with_csv_fallback(case):
    summary, rows = archive()
    if case == "incomplete":
        rows.pop()
    elif case == "order":
        rows[0]["sequence"] = 2
    elif case == "cadence":
        rows[0]["cadence_rpm"] = 255
    elif case == "altitude":
        rows[0]["elevation_m"] = -501
    elif case == "clock":
        rows[1]["recorded_at"] = (START - timedelta(seconds=1)).isoformat()
    else:
        summary["started_at"] = "invalid"
    with pytest.raises(FITExportError):
        encode_activity(summary, rows)
