import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_training_engine import ManualClock, pulse

from routeride.adapters.gpx_import import parse_gpx
from routeride.adapters.mock_trainer import MockTrainer
from routeride.application.training import SessionConflict, SessionManager, TrainingEngine
from routeride.domain.original_ride import OriginalRide, build_original_ride, original_position
from routeride.domain.route_profile import build_profile
from routeride.domain.routes import ImportedRoute, RoutePoint, RouteSegment, RouteTrack
from routeride.main import create_app

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures/gpx/synthetic-original-ride.gpx"


def source():
    imported = parse_gpx(FIXTURE.read_bytes())
    segment = imported.tracks[0].segments[0]
    return segment, build_profile(imported).segments[0]


def test_original_reference_preserves_stops_and_clamps_at_finish():
    raw, segment = source()
    reference = build_original_ride(raw)
    assert reference.status == "available"
    assert len(reference.times_s) == 4 and len(segment.points) == 3
    assert reference.distance_at(0) == 0
    middle = segment.points[1].distance_m
    assert reference.distance_at(2) == pytest.approx(middle / 2)
    assert reference.distance_at(4) == reference.distance_at(5) == reference.distance_at(6)
    assert reference.distance_at(1000) == segment.distance_m
    point = original_position(reference, segment, 8)
    assert point.distance_m == pytest.approx((middle + segment.distance_m) / 2)
    assert point.latitude_deg == pytest.approx(52.520675)
    assert point.duration_s == 10 and not point.finished
    assert original_position(reference, segment, 10).finished


@pytest.mark.parametrize("elapsed", [-1, float("nan"), float("inf")])
def test_invalid_elapsed_is_never_extrapolated(elapsed):
    raw, _ = source()
    with pytest.raises(ValueError):
        build_original_ride(raw).distance_at(elapsed)


@pytest.mark.parametrize("kind", ["missing", "equal", "backwards", "naive"])
def test_bad_original_times_disable_comparison_instead_of_inventing_speed(kind):
    raw, segment = source()
    points = list(raw.points)
    first = points[0].recorded_at
    points[1] = replace(
        points[1],
        recorded_at={
            "missing": None,
            "equal": first,
            "backwards": first - timedelta(seconds=1),
            "naive": first.replace(tzinfo=None),
        }[kind],
    )
    reference = build_original_ride(RouteSegment(tuple(points)))
    expected = "missing_time" if kind == "missing" else "invalid_time"
    assert reference.status == expected
    assert original_position(reference, segment, 5).distance_m is None
    assert original_position(reference, segment, 5).latitude_deg is None


def test_offsets_dateline_and_coincident_coordinate_threshold_match_profile():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    points = (
        RoutePoint(0, 179.9, 100, start),
        RoutePoint(0, 179.9 + 1e-13, 100, start + timedelta(seconds=1)),
        RoutePoint(
            0, -179.9, 100, (start + timedelta(seconds=5)).astimezone(timezone(timedelta(hours=2)))
        ),
    )
    raw = RouteSegment(points)
    segment = build_profile(ImportedRoute("Date", (RouteTrack(None, (raw,)),), ())).segments[0]
    reference = build_original_ride(raw)
    assert reference.distances_m[-1] == segment.distance_m
    assert reference.distance_at(0.5) == 0
    assert original_position(reference, segment, 3).longitude_deg == pytest.approx(-180)


def test_session_pause_resume_and_snapshot_never_use_wall_time_for_blue_point():
    async def run():
        raw, segment = source()
        clock = ManualClock()
        engine = TrainingEngine(segment, "Recorded", MockTrainer(clock=clock), clock)
        engine.configure_original(build_original_ride(raw))
        try:
            await engine.prepare()
            with pytest.raises(SessionConflict):
                engine.configure_original(OriginalRide("missing_time"))
            await pulse(clock)
            await engine.action("start")
            await pulse(clock, 2)
            moving = engine.snapshot()
            assert moving.original.distance_m > moving.distance_m
            assert moving.original.distance_m == pytest.approx(segment.points[1].distance_m / 2)
            await engine.action("pause")
            await pulse(clock, 100)
            assert engine.snapshot().original == moving.original
            await engine.action("resume")
            await pulse(clock)
            assert engine.snapshot().original.distance_m > moving.original.distance_m
            await engine.action("stop")
            stopped = engine.snapshot()
            await pulse(clock, 100)
            assert engine.snapshot().original == stopped.original
        finally:
            await engine.close()

    asyncio.run(run())


def test_api_and_live_stream_share_exact_current_and_original_coordinates():
    clocks = []

    def factory(segment, name):
        clock = ManualClock()
        clocks.append(clock)
        return TrainingEngine(segment, name, MockTrainer(clock=clock), clock)

    with TestClient(create_app(SessionManager(factory))) as client:
        created = client.post(
            "/api/v1/sessions?track_index=0&segment_index=0",
            content=FIXTURE.read_bytes(),
            headers={"content-type": "application/gpx+xml"},
        )
        assert created.status_code == 201
        sid = created.json()["id"]
        client.portal.call(pulse, clocks[0])
        client.post(f"/api/v1/sessions/{sid}/actions", json={"action": "start"})
        client.portal.call(pulse, clocks[0], 2)
        state = client.get("/api/v1/sessions/current").json()
        assert state["original"]["status"] == "available"
        assert state["original"]["latitude_deg"] > state["latitude_deg"]
        with client.websocket_connect(
            "/api/v1/live", headers={"origin": "http://127.0.0.1:5173"}
        ) as ws:
            live = ws.receive_json()["session"]
            assert live["original"] == state["original"]
            assert live["latitude_deg"] == state["latitude_deg"]
        # A page reload/profile read does not advance either position.
        assert client.get(f"/api/v1/sessions/{sid}/profile").status_code == 200
        assert client.get("/api/v1/sessions/current").json()["original"] == state["original"]


def test_comparison_is_local_to_explicitly_selected_segment():
    payload = FIXTURE.read_text(encoding="utf-8")
    segment = payload[payload.index("<trkseg>") : payload.index("</trkseg>") + len("</trkseg>")]
    payload = payload.replace("</trk>", segment.replace('lon="13.4"', 'lon="15.4"') + "</trk>")
    with TestClient(create_app()) as client:
        state = client.post(
            "/api/v1/sessions?track_index=0&segment_index=1",
            content=payload.encode(),
            headers={"content-type": "application/gpx+xml"},
        ).json()
        assert state["segment_index"] == 1
        assert state["original"]["longitude_deg"] == state["longitude_deg"] == 15.4
        assert state["original"]["distance_m"] == 0
