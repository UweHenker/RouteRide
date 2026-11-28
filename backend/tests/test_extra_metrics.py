import csv
import io
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from test_fit import archive, decoded
from test_sessions_api import action, prepare
from test_training_engine import ManualClock, pulse

from routeride.adapters.fit_export import encode_activity
from routeride.adapters.ftms_codec import decode_indoor_bike_data
from routeride.adapters.mock_trainer import MockTrainer
from routeride.application.training import SessionManager, TrainingEngine
from routeride.domain.original_power import estimate_original_power
from routeride.domain.original_ride import OriginalRide, build_original_ride
from routeride.domain.physics import DEFAULT_PARAMETERS, GRAVITY_MPS2
from routeride.domain.route_profile import build_profile
from routeride.domain.routes import ImportedRoute, RoutePoint, RouteSegment, RouteTrack
from routeride.domain.trainer import TelemetryValues
from routeride.main import create_app


def reference(*, elevation_step=0, seconds=10, stationary=False, missing_height=False):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    raw = RouteSegment(
        tuple(
            RoutePoint(
                0,
                0 if stationary else i * 0.0005,
                None if missing_height else 100 + i * elevation_step,
                start + timedelta(seconds=i * seconds),
            )
            for i in range(4)
        )
    )
    segment = build_profile(ImportedRoute("synthetic", (RouteTrack(None, (raw,)),), ())).segments[0]
    return build_original_ride(raw), segment


def test_flat_constant_speed_matches_independent_work_balance():
    ride, segment = reference()
    speed = ride.distances_m[-1] / ride.times_s[-1]
    p = DEFAULT_PARAMETERS
    expected = (
        p.total_mass_kg * GRAVITY_MPS2 * p.crr * speed
        + 0.5 * p.air_density_kg_m3 * p.cda_m2 * speed**3
    ) / p.efficiency
    assert estimate_original_power(ride, segment, 15, p) == pytest.approx(expected)
    assert estimate_original_power(ride, segment, 5, replace(p, total_mass_kg=170)) > expected
    assert estimate_original_power(ride, segment, 30, p) == 0
    assert estimate_original_power(ride, segment, 1000, p) == 0


def test_uphill_downhill_stops_gaps_missing_height_and_time():
    flat, profile = reference()
    base = estimate_original_power(flat, profile, 15, DEFAULT_PARAMETERS)
    uphill, profile = reference(elevation_step=5)
    assert estimate_original_power(uphill, profile, 15, DEFAULT_PARAMETERS) > base
    downhill, profile = reference(elevation_step=-5)
    assert estimate_original_power(downhill, profile, 15, DEFAULT_PARAMETERS) == 0
    # A recorded stop keeps position constant within a normal trainable route.
    stop = replace(flat, distances_m=(0, 0, flat.distances_m[2], flat.distances_m[3]))
    _, profile = reference()
    assert estimate_original_power(stop, profile, 2, DEFAULT_PARAMETERS) == 0
    for kwargs in [{"seconds": 60}, {"seconds": 0.1}, {"missing_height": True}]:
        ride, profile = reference(**kwargs)
        assert (
            estimate_original_power(
                ride, profile, 0.2 if kwargs.get("seconds") == 0.1 else 5, DEFAULT_PARAMETERS
            )
            is None
        )
    assert (
        estimate_original_power(OriginalRide("missing_time"), profile, 5, DEFAULT_PARAMETERS)
        is None
    )
    assert (
        estimate_original_power(OriginalRide("invalid_time"), profile, 5, DEFAULT_PARAMETERS)
        is None
    )


@pytest.mark.parametrize("raw,expected", [(0, None), (1, 1), (120, 120), (254, 254), (255, None)])
def test_heart_rate_field_and_unavailable_encodings(raw, expected):
    assert (
        decode_indoor_bike_data(
            bytes.fromhex("44 02 08 07 a0 00 96 00") + bytes([raw])
        ).heart_rate_bpm
        == expected
    )
    assert decode_indoor_bike_data(bytes.fromhex("44 00 08 07 a0 00 96 00")).heart_rate_bpm is None


@pytest.mark.parametrize("value", [0, 255, -1, 120.5, True, float("nan")])
def test_heart_rate_domain_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        TelemetryValues(heart_rate_bpm=value)


def test_heart_rate_live_history_csv_fit_and_old_records_without_it():
    clock = ManualClock()

    def factory(segment, name):
        return TrainingEngine(
            segment,
            name,
            MockTrainer(clock=clock, script=(TelemetryValues(150, 5, 80, 123),)),
            clock,
        )

    app = create_app(SessionManager(factory))
    with TestClient(app) as c:
        sid = prepare(c).json()["id"]
        assert c.get("/api/v1/sessions/current").json()["heart_rate_bpm"] is None
        c.portal.call(pulse, clock)
        current = c.get("/api/v1/sessions/current").json()
        assert current["heart_rate_bpm"] == 123
        action(c, sid, "start")
        c.portal.call(pulse, clock)
        with c.websocket_connect("/api/v1/live", headers={"origin": "http://127.0.0.1"}) as ws:
            assert ws.receive_json()["session"]["heart_rate_bpm"] == 123
        clock.now += 6  # Age without producing another frame.
        assert c.get("/api/v1/sessions/current").json()["heart_rate_bpm"] is None
        action(c, sid, "stop")
        c.portal.call(app.state.history.flush)
        rows = list(
            csv.DictReader(
                io.StringIO(c.get(f"/api/v1/history/{sid}/csv").content.decode("utf-8-sig"))
            )
        )
        assert any(row["heart_rate_bpm"] == "123" for row in rows)
        records = decoded(c.get(f"/api/v1/history/{sid}/fit").content)
        assert any(
            r.get_value("heart_rate", fallback=None) == 123 for r in records if r.name == "record"
        )
    summary, rows = archive()
    records = decoded(encode_activity(summary, rows))
    assert all(
        r.get_value("heart_rate", fallback=None) is None for r in records if r.name == "record"
    )
