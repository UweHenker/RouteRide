import pytest
from fastapi.testclient import TestClient
from test_access import ORIGIN, lan_app, login
from test_sessions_api import action, prepare
from test_sessions_api import session_client as session_client
from test_training_engine import pulse

from routeride.domain.gearbox import DEFAULT_RATIOS


def test_gear_selection_configuration_and_live_reload_contract(session_client) -> None:
    client, clocks, _ = session_client
    first = prepare(client).json()
    sid = first["id"]
    url = f"/api/v1/sessions/{sid}/gear"
    profile = client.get(f"/api/v1/sessions/{sid}/profile").json()
    assert first["gear"]["number"] == 12
    changed = client.post(url, json={"direction": 1}).json()
    assert changed["gear"]["number"] == 13
    assert changed["gear"]["revision"] == 1 and changed["gear"]["input_source"] == "ui"
    assert changed["gear"]["load_effective"] is False
    assert changed["distance_m"] == first["distance_m"] and changed["applied_grade_pct"] is None
    configured = client.put(
        f"/api/v1/sessions/{sid}/gearbox",
        json={
            "ratios": [n / 10 for n in range(1, 25)],
            "start_gear": 24,
        },
    ).json()
    assert configured["gear"]["number"] == 24 and configured["gear"]["ratio"] == 2.4
    assert client.post(url, json={"direction": 1}).json()["gear"] == configured["gear"]
    assert client.get("/api/v1/sessions/current").json()["gear"] == configured["gear"]
    with client.websocket_connect(
        "/api/v1/live", headers={"origin": "http://localhost:5173"}
    ) as ws:
        assert ws.receive_json()["session"]["gear"] == configured["gear"]
    client.portal.call(pulse, clocks[-1])
    assert action(client, sid, "start").json()["state"] == "running"
    assert (
        client.put(
            f"/api/v1/sessions/{sid}/gearbox",
            json={
                "ratios": list(DEFAULT_RATIOS),
                "start_gear": 1,
            },
        ).status_code
        == 409
    )
    client.post(url, json={"number": 3})
    action(client, sid, "pause")
    assert client.post(url, json={"direction": 1}).status_code == 409
    assert action(client, sid, "resume").json()["gear"]["number"] == 3
    action(client, sid, "fault")
    assert client.post(url, json={"direction": -1}).status_code == 409
    assert client.get(f"/api/v1/sessions/{sid}/profile").json() == profile
    assert prepare(client).json()["gear"]["number"] == 12
    assert client.post(url, json={"number": 1}).status_code == 404


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"direction": 0},
        {"direction": True},
        {"number": 1.5},
        {"number": 25},
        {"number": 0},
        {"direction": 1, "number": 12},
        {"number": 12, "source": "click"},
    ],
)
def test_bad_gear_commands_are_safe_and_do_not_change_state(session_client, data) -> None:
    client, _, _ = session_client
    first = prepare(client).json()
    response = client.post(f"/api/v1/sessions/{first['id']}/gear", json=data)
    assert (
        response.status_code == 422 and response.json()["detail"]["code"] == "invalid_session_input"
    )
    assert client.get("/api/v1/sessions/current").json()["gear"] == first["gear"]


@pytest.mark.parametrize(
    "ratios", [[1.0] * 24, [1.0] * 23, [0, *range(1, 24)], [True, *range(1, 24)]]
)
def test_bad_gear_configurations_never_apply(session_client, ratios: list) -> None:
    client, _, _ = session_client
    first = prepare(client).json()
    response = client.put(
        f"/api/v1/sessions/{first['id']}/gearbox", json={"ratios": ratios, "start_gear": 12}
    )
    assert response.status_code == 422
    assert client.get("/api/v1/sessions/current").json()["gear"] == first["gear"]


def test_only_the_current_controller_can_shift_or_configure() -> None:
    with TestClient(lan_app(), base_url=ORIGIN) as client:
        first, _ = login(client)
        second, _ = login(client)
        client.post("/api/v1/access/control", headers=first)
        from test_sessions_api import FIXTURE, HEADERS

        state = client.post(
            "/api/v1/sessions?track_index=0&segment_index=0",
            headers={**HEADERS, **first},
            content=FIXTURE.read_bytes(),
        ).json()
        url = f"/api/v1/sessions/{state['id']}/gear"
        assert client.post(url, json={"direction": 1}, headers=second).status_code == 409
        assert (
            client.put(
                f"/api/v1/sessions/{state['id']}/gearbox",
                headers=second,
                json={"ratios": list(DEFAULT_RATIOS), "start_gear": 3},
            ).status_code
            == 409
        )
        assert client.post(url, json={"direction": 1}, headers=first).json()["gear"]["number"] == 13
        assert client.get("/api/v1/sessions/current", headers=second).json()["gear"]["number"] == 13
