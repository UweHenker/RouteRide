from fastapi.testclient import TestClient
from test_access import ORIGIN, lan_app, login
from test_sessions_api import action, prepare
from test_sessions_api import session_client as session_client
from test_training_engine import pulse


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


def test_invalid_mode_and_reader_cannot_write() -> None:
    with TestClient(lan_app(), base_url=ORIGIN) as client:
        owner, _ = login(client)
        viewer, _ = login(client)
        client.post("/api/v1/access/control", headers=owner)
        from test_sessions_api import FIXTURE, HEADERS

        state = client.post(
            "/api/v1/sessions?track_index=0&segment_index=0",
            headers={**HEADERS, **owner},
            content=FIXTURE.read_bytes(),
        ).json()
        url = f"/api/v1/sessions/{state['id']}/load-mode"
        assert client.put(url, json={"mode": "mock_gear"}, headers=viewer).status_code == 409
        assert client.put(url, json={"mode": "real"}, headers=owner).status_code == 422
        assert client.put(url, json={"mode": "mock_gear"}, headers=owner).status_code == 200
        assert (
            client.get("/api/v1/sessions/current", headers=viewer).json()["load"]["mode"]
            == "mock_gear"
        )
