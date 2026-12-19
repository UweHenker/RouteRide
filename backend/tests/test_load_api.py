from fastapi.testclient import TestClient
from test_sessions_api import action, prepare
from test_sessions_api import session_client as session_client
from test_training_engine import pulse

from routeride.main import create_app


def test_selected_mode_is_live_and_locked_after_start(session_client) -> None:
    client, clocks, _ = session_client
    sid = prepare(client).json()["id"]
    url = f"/api/v1/sessions/{sid}/load-mode"
    chosen = client.put(url, json={"mode": "mock_gear"})
    assert chosen.status_code == 200
    assert chosen.json()["load"]["mode"] == chosen.json()["gear"]["load_strategy"] == "mock_gear"
    client.portal.call(pulse, clocks[-1])
    action(client, sid, "start")
    client.portal.call(pulse, clocks[-1])
    assert client.put(url, json={"mode": "simulation"}).status_code == 409
    with client.websocket_connect(
        "/api/v1/live", headers={"origin": "http://localhost:5173"}
    ) as ws:
        state = ws.receive_json()["session"]
        assert state["load"]["applied_torque_nm"] > 0 and state["applied_grade_pct"] is None
    action(client, sid, "pause")
    assert client.put(url, json={"mode": "simulation"}).status_code == 409
    assert client.get("/api/v1/sessions/current").json()["load"]["applied_torque_nm"] == 0
    action(client, sid, "stop")
    assert prepare(client).json()["load"]["mode"] == "simulation"
    assert client.put(url, json={"mode": "mock_gear"}).status_code == 404


def test_invalid_mode_is_rejected() -> None:
    with TestClient(create_app()) as client:
        from test_sessions_api import FIXTURE, HEADERS

        state = client.post(
            "/api/v1/sessions?track_index=0&segment_index=0",
            headers=HEADERS,
            content=FIXTURE.read_bytes(),
        ).json()
        url = f"/api/v1/sessions/{state['id']}/load-mode"
        assert client.put(url, json={"mode": "real"}).status_code == 422
        assert client.put(url, json={"mode": "mock_gear"}).status_code == 200
        assert client.get("/api/v1/sessions/current").json()["load"]["mode"] == "mock_gear"
