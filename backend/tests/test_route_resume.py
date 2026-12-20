"""ADR 0048: continue the last ride at its end position, with ridden values starting at zero."""

from dataclasses import replace
from pathlib import Path

import pytest
from test_history import flush
from test_sessions_api import FIXTURE, HEADERS, action
from test_sessions_api import session_client as session_client
from test_training_engine import pulse

from routeride.adapters.route_import import parse_route
from routeride.domain.library import LibraryUnavailable
from routeride.domain.original_ride import OriginalRide, build_original_ride
from routeride.domain.route_profile import build_profile, interpolate
from routeride.domain.route_resume import (
    MIN_REMAINING_M,
    resume_point,
    trim_original,
    trim_segment,
)

ORIGINAL = Path(__file__).resolve().parents[2] / "fixtures/gpx/synthetic-mock-inputs.gpx"


def route():
    imported = parse_route(ORIGINAL.read_bytes())
    segment = build_profile(imported).segments[0]
    return segment, build_original_ride(imported.tracks[0].segments[0])


def test_trimmed_segment_starts_at_zero_with_the_route_values_of_that_place():
    segment, _ = route()
    start = segment.distance_m * 0.4
    trimmed = trim_segment(segment, start)
    assert trimmed.distance_m == pytest.approx(segment.distance_m - start)
    assert trimmed.points[0].distance_m == 0 and trimmed.distances_m[0] == 0
    assert list(trimmed.distances_m) == sorted(set(trimmed.distances_m))
    assert trimmed.offset_m == pytest.approx(segment.offset_m + start)
    for position in (0.0, trimmed.distance_m / 3, trimmed.distance_m):
        # start + (length - start) can exceed length by one ulp (seen on Windows CI).
        there = interpolate(segment, min(segment.distance_m, start + position))
        here = interpolate(trimmed, position)
        assert here.smoothed_elevation_m == pytest.approx(there.smoothed_elevation_m)
        assert here.grade_pct == pytest.approx(there.grade_pct)
        assert here.latitude_deg == pytest.approx(there.latitude_deg)
        assert here.longitude_deg == pytest.approx(there.longitude_deg)
    assert trim_segment(segment, 0) is segment


def test_start_on_an_existing_point_is_not_duplicated():
    segment, _ = route()
    start = segment.points[1].distance_m
    trimmed = trim_segment(segment, start)
    assert len(trimmed.points) == len(segment.points) - 1


@pytest.mark.parametrize("start", [-1.0, float("nan"), float("inf"), "rest", "beyond"])
def test_start_without_trainable_rest_is_rejected(start):
    segment, _ = route()
    value = {"rest": segment.distance_m - MIN_REMAINING_M / 2, "beyond": segment.distance_m + 1}
    with pytest.raises(ValueError):
        trim_segment(segment, value.get(start, start))


def test_original_clock_restarts_where_the_original_rider_passed_the_start():
    segment, reference = route()
    assert reference.status == "available"
    start = segment.distance_m / 2
    trimmed = trim_original(reference, start)
    assert trimmed.status == "available"
    assert trimmed.times_s[0] == 0 and trimmed.distances_m[0] == 0
    assert trimmed.distances_m[-1] == pytest.approx(reference.distances_m[-1] - start)
    total = reference.times_s[-1]
    for elapsed in (0.0, 10.0, total / 4):
        start_s = total - trimmed.times_s[-1]
        assert trimmed.distance_at(elapsed) == pytest.approx(
            reference.distance_at(start_s + elapsed) - start, abs=1e-6
        )
    assert trim_original(OriginalRide("missing_time"), start).status == "missing_time"
    assert trim_original(reference, reference.distances_m[-1]).status == "missing_time"


def summary(**values):
    return {
        "id": "h1", "route_id": "r1", "route_name": "Runde", "track_index": 0,
        "segment_index": 0, "status": "stopped", "distance_m": 1200.0, "length_m": 5000.0,
        **values,
    }


def test_resume_point_adds_the_start_of_a_continued_ride():
    assert resume_point(summary()).position_m == 1200
    point = resume_point(summary(start_offset_m=800.0, length_m=4200.0))
    assert point.position_m == 2000 and point.route_length_m == 5000
    assert point.remaining_m == 3000


@pytest.mark.parametrize("values", [
    {"status": "completed"}, {"status": "active"}, {"route_id": None},
    {"distance_m": 5000 - MIN_REMAINING_M / 2},
])
def test_nothing_to_continue(values):
    assert resume_point(summary(**values)) is None


def ride(client, clocks, app, payload, seconds=20):
    reply = client.post("/api/v1/sessions/from-route", json=payload)
    assert reply.status_code == 201, reply.text
    sid = reply.json()["id"]
    client.portal.call(pulse, clocks[-1])
    action(client, sid, "start")
    for _ in range(seconds):
        client.portal.call(pulse, clocks[-1])
    state = action(client, sid, "stop").json()
    flush(client, app)
    return reply.json(), state


def test_continue_last_ride_starts_ridden_values_at_zero(session_client):
    client, clocks, app = session_client
    assert client.get("/api/v1/history/resume").json() is None
    saved = client.post(
        "/api/v1/routes/saved", content=ORIGINAL.read_bytes(), headers=HEADERS
    ).json()["route"]
    first_ready, first = ride(client, clocks, app, {"route_id": saved["id"]})
    assert first["distance_m"] > 0
    resume = client.get("/api/v1/history/resume").json()
    assert resume["route_id"] == saved["id"] and resume["history_id"] == first["id"]
    assert resume["position_m"] == pytest.approx(first["distance_m"])
    assert resume["route_length_m"] == pytest.approx(first_ready["length_m"])

    payload = {"route_id": saved["id"], "start_offset_m": resume["position_m"]}
    ready, second = ride(client, clocks, app, payload)
    assert ready["distance_m"] == 0 and ready["elapsed_s"] == 0
    assert ready["start_offset_m"] == pytest.approx(resume["position_m"])
    assert ready["length_m"] == pytest.approx(resume["remaining_m"])
    assert ready["average_speed_mps"] is None and ready["average_power_w"] is None
    assert ready["original"]["distance_m"] == 0
    full = build_profile(parse_route(ORIGINAL.read_bytes())).segments[0]
    expected = interpolate(full, resume["position_m"])
    assert ready["latitude_deg"] == pytest.approx(expected.latitude_deg)
    assert ready["elevation_m"] == pytest.approx(expected.smoothed_elevation_m)
    profile = client.get(f"/api/v1/sessions/{ready['id']}/profile").json()
    assert profile["distance_m"] == pytest.approx(ready["length_m"])
    # The second ride only counts what was ridden since its own start.
    assert 0 < second["distance_m"] < first["distance_m"] * 1.5
    assert second["average_speed_mps"] == pytest.approx(
        second["distance_m"] / second["elapsed_s"]
    )
    history = client.get(f"/api/v1/history/{second['id']}").json()["session"]
    assert history["start_offset_m"] == pytest.approx(resume["position_m"])
    assert history["distance_m"] == pytest.approx(second["distance_m"])
    # Continuing again starts where the continued ride ended on the whole route.
    again = client.get("/api/v1/history/resume").json()
    assert again["position_m"] == pytest.approx(resume["position_m"] + second["distance_m"])
    assert again["route_length_m"] == pytest.approx(resume["route_length_m"])
    # A backup with continued rides stays valid.
    backup = client.post("/api/v1/backups/create", json={"expected_session_id": second["id"]})
    assert backup.status_code == 200, backup.text
    inspected = client.post(
        "/api/v1/backups/inspect", content=backup.content,
        headers={"content-type": "application/octet-stream"},
    )
    assert inspected.status_code == 200, inspected.text


@pytest.mark.parametrize("offset", [-1, 10_000_000, "10"])
def test_invalid_start_positions_never_prepare_a_training(session_client, offset):
    client, _, _ = session_client
    saved = client.post(
        "/api/v1/routes/saved", content=ORIGINAL.read_bytes(), headers=HEADERS
    ).json()["route"]
    reply = client.post(
        "/api/v1/sessions/from-route", json={"route_id": saved["id"], "start_offset_m": offset}
    )
    assert reply.status_code == 422
    assert client.get("/api/v1/sessions/current").json() is None


@pytest.mark.parametrize("length_m", [1000.123456789, 100.07557220955134])
def test_rest_of_route_ends_exactly_on_its_last_point(length_m):
    """The ride never adds start and position again, so no 1-ulp overshoot at the goal."""
    segment, _ = route()
    scale = length_m / segment.distance_m
    points = tuple(replace(p, distance_m=p.distance_m * scale) for p in segment.points)
    points = (*points[:-1], replace(points[-1], distance_m=length_m))
    stretched = replace(segment, distance_m=length_m, points=points,
                        distances_m=tuple(p.distance_m for p in points))
    for percent in range(1, 99):
        start = length_m * percent / 100
        if length_m - start < MIN_REMAINING_M:
            continue
        trimmed = trim_segment(stretched, start)
        assert trimmed.distances_m[-1] == trimmed.distance_m
        assert interpolate(trimmed, trimmed.distance_m).distance_m == trimmed.distance_m


def ride_file(client, clocks, app, seconds=20):
    reply = client.post(
        "/api/v1/sessions", params={"track_index": 0, "segment_index": 0},
        content=ORIGINAL.read_bytes(), headers=HEADERS,
    )
    assert reply.status_code == 201, reply.text
    sid = reply.json()["id"]
    client.portal.call(pulse, clocks[-1])
    action(client, sid, "start")
    for _ in range(seconds):
        client.portal.call(pulse, clocks[-1])
    state = action(client, sid, "stop").json()
    flush(client, app)
    return reply.json(), state


def test_ride_from_a_file_keeps_its_route_and_can_be_continued(session_client):
    client, clocks, app = session_client
    ready, first = ride_file(client, clocks, app)
    routes = client.get("/api/v1/routes").json()["routes"]
    assert [r["id"] for r in routes] == [ready["route_id"]]
    resume = client.get("/api/v1/history/resume").json()
    assert resume["route_id"] == ready["route_id"]
    assert resume["position_m"] == pytest.approx(first["distance_m"])
    # The same file again is no second library entry.
    again, _ = ride_file(client, clocks, app, seconds=2)
    assert again["route_id"] == ready["route_id"]
    assert len(client.get("/api/v1/routes").json()["routes"]) == 1


def test_file_ride_without_library_is_continued_once_its_file_is_saved(
    session_client, monkeypatch
):
    client, clocks, app = session_client

    async def unavailable(*_):
        raise LibraryUnavailable("locked")

    # Like an older ride from a file, or with an unavailable library: no route kept.
    with monkeypatch.context() as patch:
        patch.setattr(app.state.route_library, "save", unavailable)
        ready, first = ride_file(client, clocks, app)
    assert ready["route_id"] is None and first["distance_m"] > 0
    assert client.get("/api/v1/history/resume").json() is None
    other = client.post(
        "/api/v1/routes/saved", content=FIXTURE.read_bytes(), headers=HEADERS
    ).json()["route"]
    assert client.get("/api/v1/history/resume").json() is None
    saved = client.post(
        "/api/v1/routes/saved", content=ORIGINAL.read_bytes(), headers=HEADERS
    ).json()["route"]
    assert saved["id"] != other["id"]
    resume = client.get("/api/v1/history/resume").json()
    assert resume["route_id"] == saved["id"]
    assert resume["position_m"] == pytest.approx(first["distance_m"])
