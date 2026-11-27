import threading
from uuid import uuid4

from fastapi.testclient import TestClient
from test_access import ORIGIN, lan_app, login
from test_history import flush
from test_sessions_api import action, prepare
from test_sessions_api import session_client as session_client
from test_training_engine import pulse

from routeride.domain.library import LibraryUnavailable
from routeride.main import create_app


def start(client, clocks):
    sid = prepare(client).json()["id"]
    client.portal.call(pulse, clocks[-1])
    action(client, sid, "start")
    return sid


def test_checkpoint_is_idempotent_and_never_changes_training(session_client):
    client, clocks, app = session_client
    sid = prepare(client).json()["id"]
    assert client.post(f"/api/v1/sessions/{sid}/save", json={}).status_code == 409
    client.portal.call(pulse, clocks[-1])
    action(client, sid, "start")
    checkpoint = client.post(f"/api/v1/sessions/{sid}/save", json={})
    assert checkpoint.status_code == 202
    sequence = checkpoint.json()["sequence"]
    assert client.post(f"/api/v1/sessions/{sid}/save", json={}).json() == checkpoint.json()
    flush(client, app)
    status = client.get(f"/api/v1/history/{sid}/checkpoint?sequence={sequence}").json()
    assert status == dict(session_id=sid, sequence=sequence, persisted=True, failed=False)
    assert client.get("/api/v1/sessions/current").json()["state"] == "running"
    assert client.get(f"/api/v1/history/{sid}").json()["session"]["last_sequence"] == sequence
    assert client.get(f"/api/v1/history/{sid}/checkpoint?sequence=100001").status_code == 422
    assert client.post(f"/api/v1/sessions/{uuid4()}/save", json={}).status_code == 404


def test_pending_checkpoint_does_not_block_pause(session_client):
    client, clocks, app = session_client
    repo = app.state.history.repository
    entered, release = threading.Event(), threading.Event()
    write = repo.write

    def slow(record):
        entered.set()
        release.wait(5)
        write(record)

    repo.write = slow
    try:
        sid = start(client, clocks)
        assert entered.wait(1)
        checkpoint = client.post(f"/api/v1/sessions/{sid}/save", json={}).json()
        assert action(client, sid, "pause").json()["state"] == "paused"
        sequence = checkpoint["sequence"]
        assert not client.get(f"/api/v1/history/{sid}/checkpoint?sequence={sequence}").json()[
            "persisted"
        ]
    finally:
        release.set()
        flush(client, app)


def test_checkpoint_failure_is_explicit(session_client):
    client, clocks, app = session_client
    sid = start(client, clocks)
    flush(client, app)

    def fail(record):
        raise LibraryUnavailable("synthetic failure")

    app.state.history.repository.write = fail
    client.portal.call(pulse, clocks[-1])
    flush(client, app)
    assert client.post(f"/api/v1/sessions/{sid}/save", json={}).status_code == 503
    assert client.get(f"/api/v1/history/{sid}/checkpoint?sequence=1").json()["failed"]


def test_exit_stops_and_saves_before_callback_without_real_process_exit(session_client):
    client, clocks, app = session_client
    sid = start(client, clocks)
    client.portal.call(pulse, clocks[-1])
    observed = []

    def stop_server():
        engine = app.state.training_sessions.current
        row = app.state.history.repository.get(sid)
        observed.append((engine.snapshot().state, engine.snapshot().stop_confirmed, row["status"]))

    app.state.shutdown_callback = stop_server
    response = client.post("/api/v1/application/exit", json={"expected_session_id": sid})
    assert response.status_code == 200 and response.json() == {"server_shutdown": True}
    assert observed == [("finished", True, "stopped")]
    assert app.state.training_sessions.current._reader is None
    assert prepare(client).status_code == 409


def test_exit_rejects_replaced_session_and_unconfirmed_stop(session_client):
    client, clocks, app = session_client
    sid = start(client, clocks)
    assert (
        client.post("/api/v1/application/exit", json={"expected_session_id": None}).status_code
        == 409
    )
    assert client.get("/api/v1/sessions/current").json()["state"] == "running"
    action(client, sid, "fault")
    assert (
        client.post("/api/v1/application/exit", json={"expected_session_id": sid}).status_code
        == 409
    )
    assert not app.state.training_sessions._closed


def test_exit_reports_unmanaged_server_and_no_automatic_restart():
    with TestClient(create_app()) as client:
        response = client.post("/api/v1/application/exit", json={"expected_session_id": None})
        assert response.status_code == 200 and response.json() == {"server_shutdown": False}
        assert prepare(client).status_code == 409


def test_exit_does_not_report_success_when_recording_failed(session_client):
    client, clocks, app = session_client
    sid = start(client, clocks)
    flush(client, app)

    def fail(record):
        raise LibraryUnavailable("synthetic failure")

    app.state.history.repository.write = fail
    response = client.post("/api/v1/application/exit", json={"expected_session_id": sid})
    assert response.status_code == 503
    assert not app.state.training_sessions._closed


def test_lan_readers_cannot_save_or_exit():
    with TestClient(lan_app(), base_url=ORIGIN) as client:
        reader, _ = login(client)
        assert (
            client.post(f"/api/v1/sessions/{uuid4()}/save", json={}, headers=reader).status_code
            == 409
        )
        assert (
            client.post(
                "/api/v1/application/exit", json={"expected_session_id": None}, headers=reader
            ).status_code
            == 409
        )
