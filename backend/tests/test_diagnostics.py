import json

from fastapi.testclient import TestClient
from test_access import ORIGIN, lan_app
from test_sessions_api import action, prepare
from test_sessions_api import session_client as session_client
from test_training_engine import pulse

from routeride.main import create_app


def test_empty_and_download_are_read_only_and_contain_no_private_data(tmp_path):
    with TestClient(
        create_app(library_path=tmp_path / "routes.db"), base_url="http://localhost"
    ) as c:
        data = c.get("/api/v1/trainers/diagnostics").json()
        assert data["trainer"] is None and not data["bluetooth_enabled"]
        download = c.get("/api/v1/trainers/diagnostics?download=true")
        assert "attachment" in download.headers["content-disposition"]
        assert "no-store" in download.headers["cache-control"]
        assert download.json()["format"] == "routeride-trainer-diagnostics"
        assert c.get("/api/v1/sessions/current").json() is None


def test_mock_diagnosis_next_tick_zero_age_and_fault(session_client):
    c, clocks, _ = session_client
    sid = prepare(c).json()["id"]

    def get():
        return c.get("/api/v1/trainers/diagnostics").json()["trainer"]

    initial = get()
    assert initial["source"] == "mock" and initial["connected"]
    assert initial["power_w"] is None and not initial["fresh"]
    c.put(f"/api/v1/sessions/{sid}/mock-inputs", json={"power_w": 0, "cadence_rpm": 0})
    c.portal.call(pulse, clocks[-1])
    data = get()
    assert data["fresh"] and data["power_w"] == 0 and data["cadence_rpm"] == 0
    assert data["capabilities"]["simulation"] and data["reported_features"] is None
    before = c.get("/api/v1/sessions/current").json()
    assert get() == data
    assert c.get("/api/v1/sessions/current").json() == before
    clocks[-1].now += 2
    assert get()["sample_age_s"] == 2
    action(c, sid, "fault")
    failed = get()
    assert not failed["connected"] and not failed["fresh"] and failed["power_w"] is None
    text = json.dumps(failed)
    for secret in ["route_name", "latitude", "longitude", "device_id", sid, "events"]:
        assert secret not in text


def test_lan_requires_authentication(tmp_path):
    with TestClient(lan_app(), base_url=ORIGIN) as c:
        assert c.get("/api/v1/trainers/diagnostics").status_code == 401


def test_ftms_features_are_cached_without_diagnostic_adapter_calls():
    import asyncio

    from routeride.adapters.ftms_transport import FakeGattTransport
    from routeride.adapters.telemetry_trainer import TelemetryTrainer

    async def scenario():
        transport = FakeGattTransport()
        trainer = TelemetryTrainer(transport)
        await trainer.connect((await trainer.discover())[0].device_id)
        assert trainer.reported_features == {"machine_bits": 0, "target_bits": 8192}
        before = list(transport.sent_commands)
        for _ in range(3):
            assert trainer.reported_features["target_bits"] == 8192
        assert transport.sent_commands == before == []
        await trainer.disconnect()

    asyncio.run(scenario())
