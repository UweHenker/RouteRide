import asyncio
import csv
import io

import pytest
from fastapi.testclient import TestClient
from test_access import ORIGIN, lan_app, login
from test_fit import decoded
from test_sessions_api import FIXTURE, HEADERS, action, prepare
from test_sessions_api import session_client as session_client
from test_trainers_api import scan
from test_training_engine import pulse
from test_training_engine import setup as engine_setup

from routeride.adapters.mock_trainer import MOCK_DEVICE, MockTrainer
from routeride.application.training import SessionConflict
from routeride.domain.mock_inputs import MockInputs
from routeride.domain.trainer import TelemetryValues
from routeride.main import create_app


def inputs(client, sid, power=300, cadence=100, **kwargs):
    return client.put(
        f"/api/v1/sessions/{sid}/mock-inputs",
        json={
            "power_w": power,
            "cadence_rpm": cadence,
        },
        **kwargs,
    )


def test_only_next_tick_uses_manual_values_and_zero_power_coasts(session_client):
    client, clocks, app = session_client
    ready = prepare(client).json()
    sid = ready["id"]
    assert ready["mock_inputs"] == {"power_w": 150, "cadence_rpm": 80, "revision": 0}
    changed = inputs(client, sid, 400, 100).json()
    assert changed["mock_inputs"] == {"power_w": 400, "cadence_rpm": 100, "revision": 1}
    assert changed["power_w"] is None and changed["sample_age_s"] is None
    client.portal.call(pulse, clocks[-1])
    measured = client.get("/api/v1/sessions/current").json()
    assert measured["power_w"] == 400 and measured["cadence_rpm"] == 100
    assert measured["trainer_speed_mps"] is None  # No invented wheel speed.
    action(client, sid, "start")
    client.portal.call(pulse, clocks[-1])
    rolling = client.get("/api/v1/sessions/current").json()
    assert rolling["distance_m"] > 0 and rolling["speed_mps"] > 0
    client.portal.call(app.state.history.flush)
    before = client.get(f"/api/v1/history/{sid}").json()["session"]["last_sequence"]
    zero = inputs(client, sid, 0, 0).json()
    assert zero["state"] == "running" and zero["power_w"] == 400
    assert zero["distance_m"] == rolling["distance_m"]
    assert zero["elapsed_s"] == rolling["elapsed_s"]
    assert zero["sample_age_s"] == rolling["sample_age_s"]
    client.portal.call(app.state.history.flush)
    assert client.get(f"/api/v1/history/{sid}").json()["session"]["last_sequence"] == before
    client.portal.call(pulse, clocks[-1])
    coasting = client.get("/api/v1/sessions/current").json()
    assert coasting["state"] == "running" and coasting["power_w"] == 0
    assert coasting["cadence_rpm"] == 0 and coasting["telemetry_ready"]
    assert coasting["speed_mps"] < rolling["speed_mps"]
    assert coasting["distance_m"] >= rolling["distance_m"]
    action(client, sid, "stop")
    client.portal.call(app.state.history.flush)
    rows = list(
        csv.DictReader(
            io.StringIO(client.get(f"/api/v1/history/{sid}/csv").content.decode("utf-8-sig"))
        )
    )
    assert any(r["power_w"] == "0.0" and r["cadence_rpm"] == "0.0" for r in rows)
    records = [
        r for r in decoded(client.get(f"/api/v1/history/{sid}/fit").content) if r.name == "record"
    ]
    assert any(r.get_value("power", fallback=None) == 0 for r in records)


def test_pause_stays_paused_then_resumes_explicitly_and_new_session_resets(session_client):
    client, clocks, _ = session_client
    sid = prepare(client).json()["id"]
    client.portal.call(pulse, clocks[-1])
    action(client, sid, "start")
    client.portal.call(pulse, clocks[-1])
    paused = action(client, sid, "pause").json()
    assert inputs(client, sid, 0, 0).json()["state"] == "paused"
    client.portal.call(pulse, clocks[-1], 20)
    later = client.get("/api/v1/sessions/current").json()
    assert later["power_w"] == 0
    assert later["distance_m"] == paused["distance_m"]
    assert later["elapsed_s"] == paused["elapsed_s"]
    assert later["original"] == paused["original"]
    assert inputs(client, sid, 300, 90).json()["state"] == "paused"
    client.portal.call(pulse, clocks[-1])
    assert action(client, sid, "resume").json()["state"] == "running"
    client.portal.call(pulse, clocks[-1])
    assert client.get("/api/v1/sessions/current").json()["distance_m"] > paused["distance_m"]
    action(client, sid, "stop")
    assert inputs(client, sid).status_code == 409
    fresh = prepare(client).json()
    assert fresh["mock_inputs"] == {"power_w": 150, "cadence_rpm": 80, "revision": 0}
    assert inputs(client, sid).status_code == 404
    action(client, fresh["id"], "fault")
    assert inputs(client, fresh["id"]).status_code == 409


def test_mock_adapter_preserves_scripts_until_explicit_override_and_resets_on_connect():
    async def scenario():
        trainer = MockTrainer(script=(TelemetryValues(100), TelemetryValues(250)))
        await trainer.connect(MOCK_DEVICE.device_id)
        stream = trainer.telemetry()
        assert (await anext(stream)).values.power_w == 100
        assert (await anext(stream)).values.power_w == 250
        trainer.set_inputs(MockInputs(20, 10))
        assert (await anext(stream)).values == TelemetryValues(20, None, 10)
        await stream.aclose()
        await trainer.disconnect()
        await trainer.connect(MOCK_DEVICE.device_id)
        stream = trainer.telemetry()
        assert (await anext(stream)).values.power_w == 100
        await stream.aclose()
        await trainer.disconnect()

    asyncio.run(scenario())


def test_inputs_do_not_refresh_an_aging_sample_and_reject_disconnected_adapter():
    async def scenario():
        engine, trainer, clock = engine_setup()
        try:
            await engine.prepare()
            await pulse(clock)
            clock.now += 2  # Advance age without producing another sample.
            before = engine.snapshot()
            changed = await engine.set_mock_inputs(MockInputs(300, 100))
            assert changed.sample_age_s == before.sample_age_s == 2
            assert changed.power_w == before.power_w == 150
            trainer.simulate_disconnect()
            with pytest.raises(SessionConflict):
                await engine.set_mock_inputs(MockInputs(0, 0))
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_mock_mutation_and_pause_are_serialized_by_the_existing_engine_lock():
    async def scenario():
        engine, _, clock = engine_setup()
        try:
            await engine.prepare()
            await pulse(clock)
            await engine.action("start")
            await engine._lock.acquire()
            values = asyncio.create_task(engine.set_mock_inputs(MockInputs(300, 100)))
            pause = asyncio.create_task(engine.action("pause"))
            await asyncio.sleep(0)
            assert not values.done() and not pause.done()
            engine._lock.release()
            await asyncio.gather(values, pause)
            state = engine.snapshot()
            assert state.state == "paused" and state.mock_inputs.power_w == 300
            assert state.stop_confirmed is True and state.distance_m == 0
        finally:
            if engine._lock.locked():
                engine._lock.release()
            await engine.close()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "power,cadence",
    [
        (-1, 80),
        (1001, 80),
        (150, -1),
        (150, 221),
        (True, 80),
        (150, False),
        (float("nan"), 80),
        (float("inf"), 80),
        ("100", 80),
        (None, 80),
    ],
)
def test_domain_rejects_invalid_mock_values(power, cadence):
    with pytest.raises(ValueError):
        MockInputs(power, cadence)


@pytest.mark.parametrize(
    "payload",
    [
        {"power_w": -1, "cadence_rpm": 80},
        {"power_w": 1001, "cadence_rpm": 80},
        {"power_w": 150, "cadence_rpm": 221},
        {"power_w": True, "cadence_rpm": 80},
        {"power_w": "100", "cadence_rpm": 80},
        {"power_w": 150},
        {"power_w": 150, "cadence_rpm": 80, "extra": 1},
    ],
)
def test_api_rejects_bad_values_without_changing_revision(session_client, payload):
    client, _, _ = session_client
    sid = prepare(client).json()["id"]
    response = client.put(f"/api/v1/sessions/{sid}/mock-inputs", json=payload)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_session_input"
    assert client.get("/api/v1/sessions/current").json()["mock_inputs"]["revision"] == 0


def test_boundaries_and_noop_revision_and_readonly_source_rejection(session_client):
    client, _, _ = session_client
    sid = prepare(client).json()["id"]
    assert inputs(client, sid, 1000, 220).status_code == 200
    assert inputs(client, sid, 1000, 220).json()["mock_inputs"]["revision"] == 1
    assert inputs(client, sid, 0, 0).json()["mock_inputs"]["revision"] == 2
    with TestClient(create_app()) as reader:
        token = scan(reader)
        state = prepare(reader, trainer_id=token).json()
        assert state["trainer_type"] == "ble_test" and state["mock_inputs"] is None
        assert inputs(reader, state["id"]).status_code == 409


def test_only_lan_controller_with_csrf_can_change_mock_inputs():
    with TestClient(lan_app(), base_url=ORIGIN) as client:
        owner, _ = login(client)
        reader, _ = login(client)
        client.post("/api/v1/access/control", headers=owner)
        state = client.post(
            "/api/v1/sessions?track_index=0&segment_index=0",
            content=FIXTURE.read_bytes(),
            headers={**owner, **HEADERS},
        ).json()
        sid = state["id"]
        assert inputs(client, sid, headers=reader).status_code == 409
        no_csrf = {k: v for k, v in owner.items() if k != "x-routeride-csrf"}
        assert inputs(client, sid, headers=no_csrf).status_code == 403
        assert inputs(client, sid, headers=owner).status_code == 200
        assert (
            client.get("/api/v1/sessions/current", headers=reader).json()["mock_inputs"]["power_w"]
            == 300
        )
