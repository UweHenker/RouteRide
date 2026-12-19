from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_ftms_gears import PowerTransport
from test_training import segment
from test_training_engine import ManualClock, pulse

from routeride.adapters.ftms_trainer import FTMSTrainer
from routeride.adapters.ftms_transport import FakeGattTransport
from routeride.adapters.mock_trainer import MockTrainer
from routeride.adapters.telemetry_trainer import DemoGattTransport, TelemetryTrainer
from routeride.application.clock import RealtimeClock
from routeride.application.training import SessionManager, TrainingEngine
from routeride.main import create_app

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures/gpx/synthetic-track.gpx"
HEADERS = {"content-type": "application/gpx+xml"}


# Real-time wait for the next mock sample with a manual clock (see session_client).
MANUAL_CLOCK_TELEMETRY_WAIT_S = 60.0

@pytest.fixture
def session_client():
    clocks = []

    def factory(segment, name):
        clock = ManualClock()
        clocks.append(clock)
        # The manual clock only moves on pulse(); a slow CI runner must not count as a lost
        # link between two pulses (Windows CI on 19 Dec 2026). Staleness stays at 5 s.
        return TrainingEngine(segment, name, MockTrainer(clock=clock), clock,
                              telemetry_wait_s=MANUAL_CLOCK_TELEMETRY_WAIT_S)

    app = create_app(SessionManager(factory))
    with TestClient(app) as client:
        yield client, clocks, app
    assert app.state.training_sessions.current is None or (
        app.state.training_sessions.current._reader is None
    )


def prepare(client, **indices):
    return client.post(
        "/api/v1/sessions",
        params={"track_index": 0, "segment_index": 0, **indices},
        content=FIXTURE.read_bytes(),
        headers=HEADERS,
    )


def action(client, session_id, name):
    return client.post(f"/api/v1/sessions/{session_id}/actions", json={"action": name})


@pytest.mark.parametrize("source", ["mock", "ble", "ble_test", "ble_gear"])
def test_simulated_disconnect_is_allowed_only_for_mock(source):
    def factory(profile, name):
        clock = RealtimeClock()
        telemetry_only = source in {"ble", "ble_test"}
        device = "fake:ftms"
        if source == "mock":
            return TrainingEngine(profile, name, MockTrainer(clock=clock), clock)
        if telemetry_only:
            trainer = TelemetryTrainer(DemoGattTransport())
        else:
            power = source == "ble_gear"
            transport = PowerTransport() if power else FakeGattTransport()
            trainer = FTMSTrainer(transport, power_mode=power, defer_control=True)
        return TrainingEngine(profile, name, trainer, clock, device_id=device,
                              trainer_type=source, telemetry_only=telemetry_only)

    app = create_app(SessionManager(factory))
    with TestClient(app) as client:
        before = client.portal.call(app.state.training_sessions.create, segment(), "Review")
        assert before.state == "ready"
        reply = action(client, before.id, "fault")
        if source == "mock":
            assert reply.json()["state"] == "fault"
            assert reply.json()["reason"] == "connection_lost"
        else:
            assert reply.status_code == 409
            after = client.get("/api/v1/sessions/current").json()
            assert (after["id"], after["state"], after["reason"]) == (before.id, "ready", "ready")
            assert action(client, before.id, "stop").json()["state"] == "finished"


def test_session_lifecycle_has_no_pause_progress_and_read_requests_do_not_tick(session_client):
    client, clocks, _ = session_client
    assert client.get("/api/v1/sessions/current").json() is None
    created = prepare(client)
    assert created.status_code == 201
    state = created.json()
    assert state["state"] == "ready"
    assert state["stored"] is False and state["trainer_type"] == "mock"
    sid = state["id"]
    assert action(client, sid, "start").status_code == 409
    client.portal.call(pulse, clocks[-1])
    assert action(client, sid, "start").json()["state"] == "running"
    client.portal.call(pulse, clocks[-1])
    running = client.get(f"/api/v1/sessions/{sid}").json()
    assert running["distance_m"] > 0
    assert running["speed_mps"] != 5  # Wheel telemetry must not drive route progress.
    assert prepare(client).status_code == 409
    assert action(client, sid, "pause").json()["state"] == "paused"
    client.portal.call(pulse, clocks[-1], 100)
    paused = client.get("/api/v1/sessions/current").json()
    assert paused["distance_m"] == running["distance_m"]
    assert paused["elapsed_s"] == running["elapsed_s"]
    assert paused["applied_grade_pct"] is None
    for _ in range(5):
        assert client.get("/api/v1/sessions/current").json()["distance_m"] == paused["distance_m"]
    assert action(client, sid, "resume").json()["state"] == "running"
    client.portal.call(pulse, clocks[-1])
    assert action(client, sid, "stop").json()["state"] == "finished"
    replacement = prepare(client)
    assert replacement.status_code == 201
    assert replacement.json()["id"] != sid
    assert client.get(f"/api/v1/sessions/{sid}").status_code == 404


def test_missing_heights_and_segment_indices_do_not_create_session(session_client):
    client, _, _ = session_client
    result = prepare(client, segment_index=1)
    assert result.status_code == 422
    assert result.json()["detail"]["code"] == "segment_not_trainable"
    assert prepare(client, segment_index=100).json()["detail"]["code"] == "invalid_segment"
    assert client.get("/api/v1/sessions/current").json() is None


def test_explicit_segment_selection_and_upload_validation(session_client):
    client, _, _ = session_client
    assert (
        client.post("/api/v1/sessions", content=FIXTURE.read_bytes(), headers=HEADERS).status_code
        == 422
    )
    bad = client.post(
        "/api/v1/sessions?track_index=0&segment_index=0", content=b"<broken", headers=HEADERS
    )
    assert bad.status_code == 422 and bad.json()["detail"]["code"] == "invalid_xml"
    huge = client.post(
        "/api/v1/sessions?track_index=0&segment_index=0",
        content=b"x",
        headers={**HEADERS, "content-length": str(20 * 1024 * 1024 + 1)},
    )
    assert huge.status_code == 413
    unsafe = client.post(
        "/api/v1/sessions?track_index=0&segment_index=0",
        content=b"<!DOCTYPE gpx>" + FIXTURE.read_bytes(),
        headers=HEADERS,
    )
    assert unsafe.status_code == 422


@pytest.mark.parametrize(
    "payload", ['{"action":"unknown"}', '{"action":NaN}', '{"action":"start","extra":1}']
)
def test_invalid_actions_have_safe_errors(session_client, payload):
    client, _, _ = session_client
    sid = prepare(client).json()["id"]
    result = client.post(
        f"/api/v1/sessions/{sid}/actions",
        content=payload,
        headers={"content-type": "application/json"},
    )
    assert result.status_code == 422
    assert result.json()["detail"]["code"] == "invalid_session_input"


def test_fault_is_not_automatically_resumed(session_client):
    client, clocks, _ = session_client
    sid = prepare(client).json()["id"]
    client.portal.call(pulse, clocks[-1])
    action(client, sid, "start")
    lost = action(client, sid, "fault")
    assert lost.json()["state"] == "fault"
    assert lost.json()["stop_confirmed"] is False
    assert action(client, sid, "resume").status_code == 409
    assert client.get("/api/v1/sessions/current").json()["state"] == "fault"
    assert client.get("/api/v1/sessions/unknown").status_code == 404
