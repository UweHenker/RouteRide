import asyncio
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from test_sessions_api import action, prepare
from test_sessions_api import session_client as session_client
from test_training_engine import pulse

from routeride.api.live import live, local_origin
from routeride.api.sessions import session_profile
from routeride.domain.route_profile import build_profile
from routeride.domain.routes import ImportedRoute, RoutePoint, RouteSegment, RouteTrack
from routeride.main import create_app

ORIGIN = {"origin": "http://127.0.0.1:5173"}


@pytest.fixture(autouse=True)
def quick_frames(monkeypatch):
    monkeypatch.setattr("routeride.api.live.FRAME_INTERVAL_S", 0.01)


def test_live_without_session_is_versioned_and_read_only():
    with TestClient(create_app()) as client:
        with client.websocket_connect("/api/v1/live", headers=ORIGIN) as ws:
            assert ws.receive_json() == {
                "version": 1,
                "type": "session",
                "sequence": 1,
                "session": None,
            }
            assert ws.receive_json()["sequence"] == 2
            ws.send_json({"action": "start"})
            with pytest.raises(WebSocketDisconnect) as error:
                while True:
                    ws.receive_json()
            assert error.value.code == 1008
        assert client.get("/api/v1/sessions/current").json() is None


@pytest.mark.parametrize(
    "origin",
    [
        None,
        "null",
        "https://evil.example",
        "http://localhost.evil",
        "file:///",
        "http://user@localhost",
        "http://localhost/path",
    ],
)
def test_live_rejects_nonlocal_or_missing_browser_origin(origin):
    with TestClient(create_app()) as client:
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(
                "/api/v1/live", headers={"origin": origin} if origin else {}
            ):
                pass


@pytest.mark.parametrize(
    "origin", ["http://localhost:5173", "http://127.0.0.1:15173", "https://[::1]:8000"]
)
def test_local_browser_origins(origin):
    assert local_origin(origin)


def test_two_readers_observe_actions_without_advancing_or_resuming_training(session_client):
    client, clocks, app = session_client
    sid = prepare(client).json()["id"]
    client.portal.call(pulse, clocks[-1])
    with client.websocket_connect("/api/v1/live", headers=ORIGIN) as first:
        with client.websocket_connect("/api/v1/live", headers=ORIGIN) as second:
            assert first.receive_json()["session"]["id"] == sid
            assert second.receive_json()["session"]["distance_m"] == 0
            action(client, sid, "start")
            client.portal.call(pulse, clocks[-1])
            state = client.get("/api/v1/sessions/current").json()
            assert state["distance_m"] > 0
            for ws in (first, second):
                frame = ws.receive_json()
                while frame["session"]["distance_m"] < state["distance_m"]:
                    frame = ws.receive_json()
                assert frame["session"]["distance_m"] == state["distance_m"]
                assert frame["session"]["trainer_speed_mps"] == 5
                assert frame["session"]["elevation_m"] is not None
            action(client, sid, "pause")
    assert app.state.training_sessions.current.snapshot().state == "paused"
    with client.websocket_connect("/api/v1/live", headers=ORIGIN) as reconnect:
        assert reconnect.receive_json()["session"]["state"] == "paused"
    assert client.get("/api/v1/sessions/current").json()["distance_m"] == state["distance_m"]


def test_profile_is_bound_to_session_and_does_not_depend_on_browser_upload(session_client):
    client, _, _ = session_client
    sid = prepare(client).json()["id"]
    result = client.get(f"/api/v1/sessions/{sid}/profile")
    assert result.status_code == 200
    profile = result.json()
    assert len(profile["segments"]) == 1
    assert profile["segments"][0]["offset_m"] == 0
    assert len(profile["segments"][0]["points"]) <= 2000
    assert profile["segments"][0]["points"][0]["distance_m"] == 0
    assert client.get("/api/v1/sessions/missing/profile").status_code == 404
    assert client.get("/api/v1/sessions/current").json()["distance_m"] == 0


def test_slow_client_is_bounded_and_cleans_receive_task(monkeypatch):
    monkeypatch.setattr("routeride.api.live.SEND_TIMEOUT_S", 0.01)

    class SlowSocket:
        headers = ORIGIN
        closed = False
        cancelled = False

        async def accept(self):
            pass

        async def receive(self):
            try:
                await asyncio.Future()
            finally:
                self.cancelled = True

        async def send_json(self, frame):
            await asyncio.Future()

        async def close(self, code):
            self.closed = True

    async def run():
        socket = SlowSocket()
        from types import SimpleNamespace

        socket.app = SimpleNamespace(
            state=SimpleNamespace(training_sessions=SimpleNamespace(current=None))
        )
        await asyncio.wait_for(live(socket), 0.2)
        assert socket.cancelled
        assert socket.closed

    asyncio.run(run())


def test_large_session_profile_preserves_indices_but_uses_local_distance_and_budget():
    points = tuple(RoutePoint(0, i / 100000, 100, None) for i in range(5000))
    route = ImportedRoute("Large", (RouteTrack(None, (RouteSegment(points),)),), ())
    original = replace(
        build_profile(route).segments[0], track_index=2, segment_index=4, offset_m=500
    )
    preview = session_profile(original)
    assert preview.preview_limited
    segment = preview.segments[0]
    assert len(segment.points) == 2000
    assert (segment.track_index, segment.segment_index, segment.offset_m) == (2, 4, 0)
    assert segment.points[-1].distance_m == original.distance_m
    assert original.offset_m == 500


def test_unknown_sensor_speed_and_stale_values_are_not_reported_as_zero():
    from test_training_engine import setup

    from routeride.domain.trainer import TelemetryValues

    async def run():
        engine, _, clock = setup(script=(TelemetryValues(0, None, None),))
        try:
            await engine.prepare()
            await pulse(clock)
            current = engine.snapshot()
            assert current.power_w == 0 and current.telemetry_ready
            assert current.trainer_speed_mps is None and current.cadence_rpm is None
            clock.now += 6  # Age the clock without delivering a new sample.
            stale = engine.snapshot()
            assert stale.power_w is None and stale.trainer_speed_mps is None
            assert not stale.telemetry_ready and stale.sample_age_s == 6
            assert stale.sample_timeout_s == 5
        finally:
            await engine.close()

    asyncio.run(run())


def test_missing_power_does_not_hide_other_fresh_sensor_values():
    from test_training_engine import setup

    from routeride.domain.trainer import TelemetryValues

    async def run():
        engine, _, clock = setup(script=(TelemetryValues(None, 5, 80),))
        try:
            await engine.prepare()
            await pulse(clock)
            snapshot = engine.snapshot()
            assert snapshot.power_w is None and not snapshot.telemetry_ready
            assert snapshot.trainer_speed_mps == 5 and snapshot.cadence_rpm == 80
            await engine.action("stop")
            stopped = engine.snapshot()
            assert stopped.trainer_speed_mps is None and stopped.cadence_rpm is None
        finally:
            await engine.close()

    asyncio.run(run())
