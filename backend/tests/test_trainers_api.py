import asyncio
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_access import ORIGIN, lan_app, login
from test_sessions_api import action, prepare

from routeride.adapters.commissioning_trainer import DemoCommissioningTransport
from routeride.adapters.ftms_transport import FakeGattTransport
from routeride.application.trainers import TrainerDiscovery
from routeride.main import create_app

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures/gpx/synthetic-training.gpx"


def scan(client):
    result = client.post("/api/v1/trainers/scan", json={"mode": "ble_test"})
    assert result.status_code == 200
    return result.json()["devices"][0]["id"]


def test_default_has_no_os_access_and_explicit_fake_source_works_through_history():
    def forbidden():
        raise AssertionError("OS Bluetooth must not be touched")
    discovery = TrainerDiscovery(transport_factory=forbidden)
    with TestClient(create_app(trainer_discovery=discovery)) as client:
        assert client.get("/api/v1/trainers").json() == {"bluetooth_enabled": False}
        assert client.get("/api/v1/sessions/current").json() is None
        assert client.post("/api/v1/trainers/scan", json={"mode": "ble"}).status_code == 409
        assert client.post("/api/v1/trainers/scan", json={"mode": "other"}).status_code == 422
        first = scan(client)
        selected = scan(client)
        assert prepare(client, trainer_id=first).status_code == 409
        assert prepare(client, trainer_id=selected).json()["trainer_type"] == "ble_test"
        state = client.get("/api/v1/sessions/current").json()
        for _ in range(50):
            if state["telemetry_ready"]:
                break
            state = client.get("/api/v1/sessions/current").json()
        assert state["power_w"] == 150 and state["cadence_rpm"] == 80
        assert state["trainer_speed_mps"] == 5
        assert state["applied_grade_pct"] is None
        assert client.post("/api/v1/trainers/scan", json={"mode": "ble_test"}).status_code == 409
        sid = state["id"]
        assert action(client, sid, "start").json()["state"] == "running"
        assert action(client, sid, "pause").json()["stop_confirmed"] is None
        assert action(client, sid, "resume").json()["state"] == "running"
        assert client.put(f"/api/v1/sessions/{sid}/load-mode",
                          json={"mode": "mock_gear"}).status_code == 409
        stopped = action(client, sid, "stop").json()
        assert stopped["state"] == "finished" and stopped["stop_confirmed"] is None
        client.portal.call(client.app.state.history.flush)
        rows = client.get("/api/v1/history").json()["sessions"]
        assert rows[0]["trainer_type"] == "ble_test"
        csv = client.get(f"/api/v1/history/{sid}/csv")
        assert csv.status_code == 200 and "ble_test" in csv.text
        assert prepare(client, trainer_id=selected).status_code == 409  # consumed token
        assert prepare(client).json()["trainer_type"] == "mock"  # default unchanged
    assert discovery._selections == {}


def test_saved_route_can_select_the_same_telemetry_path():
    with TestClient(create_app()) as client:
        token = scan(client)
        saved = client.post("/api/v1/routes/saved", content=FIXTURE.read_bytes(),
                            headers={"content-type": "application/gpx+xml"}).json()
        selected = client.post("/api/v1/sessions/from-route", json={
            "route_id": saved["route"]["id"], "trainer_id": token,
        })
        assert selected.status_code == 201
        assert selected.json()["trainer_type"] == "ble_test"
        sid = selected.json()["id"]
        assert action(client, sid, "stop").status_code == 200
        assert client.app.state.training_sessions.current._reader is None


def test_empty_enabled_scan_and_controller_permissions():
    class EmptyTransport:
        async def discover(self):
            return ()
    with TestClient(create_app(trainer_discovery=TrainerDiscovery(
        bluetooth_enabled=True, transport_factory=EmptyTransport
    ))) as client:
        assert client.post("/api/v1/trainers/scan", json={"mode": "ble"}).json() == {
            "devices": []
        }
    with TestClient(lan_app(), base_url=ORIGIN) as client:
        assert client.get("/api/v1/trainers").status_code == 401
        headers, _ = login(client)
        assert client.get("/api/v1/trainers", headers=headers).status_code == 200
        assert client.post("/api/v1/trainers/scan", json={"mode": "ble_test"},
                           headers=headers).status_code == 409
        client.post("/api/v1/access/control", headers=headers)
        assert client.post("/api/v1/trainers/scan", json={"mode": "ble_test"},
                           headers=headers).status_code == 200
        bad = {k: v for k, v in headers.items() if k != "x-routeride-csrf"}
        assert client.post("/api/v1/trainers/scan", json={"mode": "ble_test"},
                           headers=bad).status_code == 403


def test_two_scans_and_preparation_are_serialized():
    async def scenario():
        discovery = TrainerDiscovery()
        await discovery._lock.acquire()
        try:
            try:
                await discovery.scan("ble_test")
                raise AssertionError("Concurrent scan was accepted")
            except ValueError as error:
                assert "läuft bereits" in str(error)
        finally:
            discovery._lock.release()
    asyncio.run(scenario())


def test_bluetooth_gear_changes_and_ride_do_not_write_to_trainer():
    transport = DemoCommissioningTransport()
    discovery = TrainerDiscovery(bluetooth_enabled=True, transport_factory=lambda: transport)
    with TestClient(create_app(trainer_discovery=discovery)) as client:
        devices = client.post("/api/v1/trainers/scan", json={"mode": "ble"}).json()["devices"]
        state = prepare(client, trainer_id=devices[0]["id"]).json()
        assert state["trainer_type"] == "ble"
        sid = state["id"]
        for _ in range(50):
            state = client.get("/api/v1/sessions/current").json()
            if state["telemetry_ready"]:
                break
        assert state["telemetry_ready"]
        assert action(client, sid, "start").json()["state"] == "running"
        shifted = client.post(f"/api/v1/sessions/{sid}/gear", json={"direction": 1})
        assert shifted.status_code == 200
        assert shifted.json()["gear"]["number"] == state["gear"]["number"] + 1
        assert shifted.json()["applied_grade_pct"] is None
        assert shifted.json()["gear"]["load_effective"] is False
        assert action(client, sid, "pause").json()["state"] == "paused"
        assert action(client, sid, "stop").json()["state"] == "finished"
        assert transport.sent_commands == []



@pytest.mark.parametrize("direction", [1, -1])
def test_experimental_route_grade_is_signed_and_stops(direction):
    transport = FakeGattTransport()
    discovery = TrainerDiscovery(
        bluetooth_enabled=True, simulation_factory=lambda: transport
    )

    async def pedalling():
        transport.emit_data(bytes.fromhex("44 02 08 07 a0 00 96 00 78"))

    async def coasting():
        # Distinct sensor ticks even on Windows clocks with coarse monotonic resolution.
        await asyncio.sleep(0.02)
        transport.emit_data(bytes.fromhex("44 02 08 07 00 00 00 00 78"))

    gpx = f"""<gpx version="1.1" creator="test" xmlns="http://www.topografix.com/GPX/1/1">
      <trk><trkseg><trkpt lat="50" lon="11"><ele>100</ele></trkpt>
      <trkpt lat="50.001" lon="11"><ele>{100 + 8 * direction}</ele></trkpt></trkseg></trk></gpx>"""
    with TestClient(create_app(trainer_discovery=discovery)) as client:
        devices = client.post(
            "/api/v1/trainers/scan", json={"mode": "ble_simulation"}
        ).json()["devices"]
        response = client.post(
            "/api/v1/sessions",
            params={"track_index": 0, "segment_index": 0, "trainer_id": devices[0]["id"]},
            content=gpx,
            headers={"content-type": "application/gpx+xml"},
        )
        assert response.status_code == 201
        state = response.json()
        assert state["trainer_type"] == "ble_simulation" and state["state"] == "ready"
        assert transport.sent_commands == []
        sid = state["id"]
        assert action(client, sid, "start").status_code == 409
        client.portal.call(pedalling)
        for _ in range(50):
            if client.get("/api/v1/sessions/current").json()["telemetry_ready"]:
                break
        assert action(client, sid, "start").json()["state"] == "running"
        assert [p[0] for p in transport.sent_commands] == [0x00, 0x07, 0x11]
        assert transport.sent_commands[-1][3:5] == b"\x00\x00"
        time.sleep(0.1)
        client.portal.call(pedalling)
        for _ in range(50):
            applied = client.get("/api/v1/sessions/current").json()["applied_grade_pct"]
            if applied:
                break
        assert 0 < direction * applied <= 3
        grade = int.from_bytes(transport.sent_commands[-1][3:5], "little", signed=True)
        assert 0 < direction * grade <= 300

        client.portal.call(coasting)
        for _ in range(50):
            stopped = client.get("/api/v1/sessions/current").json()
            if stopped["reason"] == "coasting":
                break
        assert stopped["state"] == "running" and stopped["reason"] == "coasting", stopped
        assert stopped["cadence_rpm"] == 0 and stopped["telemetry_ready"]
        assert transport.sent_commands[-1][0] == 0x11
        paused = action(client, sid, "pause").json()
        assert paused["state"] == "paused" and paused["stop_confirmed"] is True
        assert transport.sent_commands[-1] == b"\x08\x01"
        assert action(client, sid, "resume").status_code == 200
        assert action(client, sid, "stop").json()["state"] == "finished"
        assert not transport.connected
