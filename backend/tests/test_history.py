import asyncio
import csv
import io
import json
import sqlite3
from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from test_access import ORIGIN, lan_app, login
from test_sessions_api import action, prepare
from test_sessions_api import session_client as session_client
from test_training_engine import pulse, setup

from routeride.application.history import HistoryService
from routeride.domain.history import HISTORY_QUEUE_SIZE
from routeride.domain.library import LibraryUnavailable
from routeride.main import create_app
from routeride.persistence.history import SQLiteHistoryRepository
from routeride.persistence.route_library import SQLiteRouteRepository
from routeride.persistence.settings import SQLiteSettingsRepository


def flush(client, app):
    client.portal.call(app.state.history.flush)


def finish(client, clocks, app, *, fault=False):
    sid = prepare(client).json()["id"]
    client.portal.call(pulse, clocks[-1])
    action(client, sid, "start")
    client.portal.call(pulse, clocks[-1])
    action(client, sid, "fault" if fault else "stop")
    flush(client, app)
    return sid


def test_archive_records_once_without_any_browser_reads_and_survives_restart(session_client):
    client, clocks, app = session_client
    sid = prepare(client).json()["id"]
    flush(client, app)
    assert client.get("/api/v1/history").json()["sessions"] == []
    client.portal.call(pulse, clocks[-1])
    action(client, sid, "start")
    for _ in range(3):
        client.portal.call(pulse, clocks[-1])
    flush(client, app)
    before = client.get(f"/api/v1/history/{sid}").json()
    assert before["session"]["status"] == "active"
    assert before["session"]["trainer_type"] == "mock"
    assert client.get(f"/api/v1/history/{sid}/csv").status_code == 409
    for _ in range(4):
        client.get("/api/v1/sessions/current")
    flush(client, app)
    assert client.get(f"/api/v1/history/{sid}").json() == before
    action(client, sid, "stop")
    flush(client, app)
    detail = client.get(f"/api/v1/history/{sid}").json()
    assert detail["session"]["status"] == "stopped"
    assert detail["session"]["distance_m"] > 0
    assert detail["session"]["elapsed_s"] == pytest.approx(3)
    assert client.get("/api/v1/sessions/current").json()["recording_status"] == "saved"
    repo = app.state.history.repository
    with TestClient(create_app(library_path=repo.database.path)) as restarted:
        assert restarted.get("/api/v1/sessions/current").json() is None
        assert restarted.get(f"/api/v1/history/{sid}").json() == detail


def test_pause_keeps_active_time_and_csv_preserves_settings_nulls_zero_and_formula_text(
    session_client,
):
    client, clocks, app = session_client
    sid = prepare(client).json()["id"]
    engine = app.state.training_sessions.current
    engine._route_name = ' =SUM(1,2)\n"Tour"'
    client.portal.call(pulse, clocks[-1])
    action(client, sid, "start")
    client.portal.call(pulse, clocks[-1])
    action(client, sid, "pause")
    client.portal.call(pulse, clocks[-1], 10)
    action(client, sid, "resume")
    client.portal.call(pulse, clocks[-1])
    action(client, sid, "stop")
    flush(client, app)
    response = client.get(f"/api/v1/history/{sid}/csv")
    assert response.status_code == 200
    assert response.headers["content-disposition"] == f'attachment; filename="routeride-{sid}.csv"'
    assert response.headers["cache-control"] == "no-store"
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert len(rows) == 7
    assert rows[0]["elapsed_s"] == "0.0" and rows[0]["distance_m"] == "0.0"
    assert rows[0]["route_name"].startswith("' =SUM")
    assert rows[-1]["power_w"] == ""  # Unknown after disconnect is never zero watts.
    paused = [r for r in rows if r["state"] == "paused"]
    assert len(paused) == 2 and all(float(r["elapsed_s"]) == pytest.approx(1) for r in paused)
    assert all(r["recorded_at"].endswith("+00:00") for r in rows)
    assert json.loads(rows[0]["settings_json"])["total_mass_kg"] == 85
    assert len(json.loads(rows[0]["gearbox_json"])["ratios"]) == 30


def test_fault_and_shutdown_are_distinct_and_history_paging_is_bounded(session_client):
    client, clocks, app = session_client
    sid = finish(client, clocks, app, fault=True)
    assert client.get(f"/api/v1/history/{sid}").json()["session"]["status"] == "fault"
    other = finish(client, clocks, app)
    page = client.get("/api/v1/history?limit=1").json()
    assert page["next_offset"] == 1 and page["sessions"][0]["id"] == other
    assert client.get("/api/v1/history?limit=1&offset=1").json()["sessions"][0]["id"] == sid
    assert client.get("/api/v1/history?limit=101").status_code == 422
    assert client.get("/api/v1/history?offset=-1").status_code == 422
    assert client.get(f"/api/v1/history/{uuid4()}").status_code == 404
    assert client.get("/api/v1/history/not-a-uuid/csv").status_code == 422


def test_schema3_upgrade_preserves_routes_settings_and_rollback(tmp_path):
    path = tmp_path / "archive.sqlite3"
    db = SQLiteRouteRepository(path)
    from test_route_library import GPX, metadata

    route, _ = db.save(GPX, metadata())
    settings = SQLiteSettingsRepository(db).get()
    with sqlite3.connect(path) as sql:
        sql.execute("DROP TABLE history_samples")
        sql.execute("DROP TABLE training_history")
        sql.execute("PRAGMA user_version=3")
        sql.execute("CREATE TABLE history_samples (keep TEXT)")
        sql.execute("INSERT INTO history_samples VALUES ('preserve')")
    with pytest.raises(LibraryUnavailable):
        SQLiteRouteRepository(path)
    with sqlite3.connect(path) as sql:
        assert sql.execute("PRAGMA user_version").fetchone()[0] == 3
        assert sql.execute("SELECT keep FROM history_samples").fetchone()[0] == "preserve"
        assert (
            sql.execute("SELECT name FROM sqlite_master WHERE name='training_history'").fetchone()
            is None
        )
        sql.execute("DROP TABLE history_samples")
    migrated = SQLiteRouteRepository(path)
    assert migrated.get(route.id).payload == GPX
    assert SQLiteSettingsRepository(migrated).get() == settings


def test_recovery_and_route_deletion_leave_independent_history(session_client):
    client, clocks, app = session_client
    from test_sessions_api import FIXTURE, HEADERS

    saved = client.post(
        "/api/v1/routes/saved", content=FIXTURE.read_bytes(), headers=HEADERS
    ).json()["route"]
    state = client.post("/api/v1/sessions/from-route", json={"route_id": saved["id"]}).json()
    sid = state["id"]
    client.portal.call(pulse, clocks[-1])
    action(client, sid, "start")
    client.portal.call(pulse, clocks[-1])
    flush(client, app)
    repo = app.state.history.repository
    # Model a crashed prior process: persisted active rows are finalized at next app start.
    repo.recover("unused")
    row = repo.get(sid)
    assert row["status"] == "interrupted" and row["ended_at"] == row["updated_at"]
    action(client, sid, "stop")
    flush(client, app)
    assert client.delete("/api/v1/routes/" + saved["id"]).status_code == 204
    assert repo.get(sid)["route_name"] == state["route_name"]
    assert repo.get(sid)["route_id"] == saved["id"]


def test_shutdown_saves_partial_ride_without_restoring_a_session(session_client):
    client, clocks, app = session_client
    sid = prepare(client).json()["id"]
    client.portal.call(pulse, clocks[-1])
    action(client, sid, "start")
    client.portal.call(pulse, clocks[-1])
    client.portal.call(app.state.training_sessions.close)
    flush(client, app)
    detail = client.get(f"/api/v1/history/{sid}").json()
    assert detail["session"]["status"] == "interrupted"
    assert detail["session"]["reason"] == "shutdown"


def test_only_authenticated_lan_readers_can_read_details_and_csv(session_client):
    client, clocks, app = session_client
    sid = finish(client, clocks, app)
    with TestClient(lan_app(), base_url=ORIGIN) as client:
        assert client.get("/api/v1/history").status_code == 401
        assert client.get(f"/api/v1/history/{sid}/csv").status_code == 401
        reader, _ = login(client)
        assert client.get("/api/v1/history", headers=reader).status_code == 200
        assert client.get(f"/api/v1/history/{sid}", headers=reader).status_code == 200
        assert client.get(f"/api/v1/history/{sid}/csv", headers=reader).status_code == 200
        assert client.get(f"/api/v1/history/{uuid4()}/csv", headers=reader).status_code == 404


def test_history_storage_failure_has_safe_error_response(session_client):
    client, _, app = session_client

    def unavailable(*args):
        raise LibraryUnavailable("private/path")

    app.state.history.repository.list = unavailable
    response = client.get("/api/v1/history")
    assert response.status_code == 503 and "private/path" not in response.text


def test_bounded_recorder_failure_never_blocks_training_and_marks_incomplete(tmp_path, monkeypatch):
    async def scenario():
        repo = SQLiteHistoryRepository(SQLiteRouteRepository(tmp_path / "history.sqlite3"))
        service = HistoryService(repo)
        await service.start()
        recorder = service.recorder()
        engine, trainer, clock = setup()
        engine.configure_history(recorder)
        try:
            await engine.prepare()
            await pulse(clock)
            await engine.action("start")
            await service.flush()
            original = repo.write

            def fail(record):
                raise LibraryUnavailable("synthetic failure")

            repo.write = fail
            await pulse(clock)
            await service.flush()
            assert engine.snapshot().state == "running" and recorder.status == "error"
            assert repo.get(engine.id)["status"] == "recording_error"
            assert service.error
            repo.write = original
            await engine.action("pause")
            assert trainer.last_simulation is None
        finally:
            await engine.close()
            await service.close()

    asyncio.run(scenario())


def test_queue_overflow_is_explicit_and_memory_stays_bounded(tmp_path):
    async def scenario():
        service = HistoryService(
            SQLiteHistoryRepository(SQLiteRouteRepository(tmp_path / "q.sqlite3"))
        )
        recorder = service.recorder()
        engine, _, clock = setup()
        engine.configure_history(recorder)
        try:
            await engine.prepare()
            await pulse(clock)
            await engine.action("start")
            for _ in range(HISTORY_QUEUE_SIZE + 3):
                recorder.capture(engine.snapshot(), "telemetry")
            assert service.queue.qsize() == HISTORY_QUEUE_SIZE
            assert recorder.error and engine.snapshot().recording_status == "error"
            await service.start()
            await service.flush()
            assert service.repository.get(engine.id)["status"] == "recording_error"
        finally:
            await engine.close()
            await service.close()

    asyncio.run(scenario())


def test_sample_limit_and_preview_keep_gaps_and_finite_size(tmp_path, monkeypatch):
    async def scenario():
        repo = SQLiteHistoryRepository(SQLiteRouteRepository(tmp_path / "limits.sqlite3"))
        service = HistoryService(repo)
        await service.start()
        recorder = service.recorder()
        engine, _, clock = setup()
        engine.configure_history(recorder)
        try:
            await engine.prepare()
            await pulse(clock)
            await engine.action("start")
            await service.flush()
            monkeypatch.setattr("routeride.application.history.MAX_HISTORY_SAMPLES", 1)
            await pulse(clock)
            await service.flush()
            assert repo.get(engine.id)["status"] == "recording_error"
            base = recorder.last_record
            data = json.loads(base.sample_json)
            for seq in range(2, 2002):
                payload = {
                    **data,
                    "sequence": seq,
                    "elapsed_s": float(seq),
                    "power_w": None if seq == 120 else 0,
                }
                repo.write(replace(base, sequence=seq, sample_json=json.dumps(payload)))
            preview = repo.preview(engine.id, 2001)
            assert len(preview) <= 1000
            assert any(p["power_w"] is None for p in preview)
            assert any(p["power_w"] == 0 for p in preview)
            assert len(repo.samples(engine.id, 0, 2001)) == 500
        finally:
            await engine.close()
            await service.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("scenario_name", ["completed", "missing_power", "mock_gear"])
def test_recorded_endings_and_unknown_telemetry(tmp_path, scenario_name):
    from test_training import segment

    from routeride.domain.trainer import TelemetryValues

    async def scenario():
        service = HistoryService(
            SQLiteHistoryRepository(SQLiteRouteRepository(tmp_path / "ride.sqlite3"))
        )
        await service.start()
        script = (
            [TelemetryValues(), TelemetryValues(power_w=None)]
            if scenario_name == "missing_power"
            else None
        )
        engine, _, clock = setup(
            route=segment(0.000005) if scenario_name == "completed" else None, script=script
        )
        engine.configure_history(service.recorder())
        try:
            await engine.prepare()
            if scenario_name == "mock_gear":
                await engine.configure_load_mode("mock_gear")
            await pulse(clock)
            await engine.action("start")
            await pulse(clock)
            if scenario_name == "completed":
                await pulse(clock)
                assert engine.snapshot().state == "finished"
            elif scenario_name == "missing_power":
                assert engine.snapshot().state == "paused"
            else:
                await engine.change_gear(direction=1)
                await pulse(clock)
                await engine.action("stop")
            await service.flush()
            summary = service.repository.get(engine.id)
            rows = service.repository.samples(engine.id, 0, summary["last_sequence"])
            if scenario_name == "completed":
                assert summary["status"] == "completed"
            elif scenario_name == "missing_power":
                assert any(r["power_w"] is None and r["state"] == "paused" for r in rows)
                assert summary["distance_m"] == 0
            else:
                assert summary["load_mode"] == "mock_gear"
                assert any(
                    r["gear"] == 11 and r["target_torque_nm"] > 0
                    for r in rows
                    if r["target_torque_nm"] is not None
                )
                original = service.repository.get(engine.id)
                service.repository.write(engine._history.last_record)
                assert service.repository.get(engine.id) == original
                assert len(
                    service.repository.samples(engine.id, 0, summary["last_sequence"])
                ) == len(rows)
        finally:
            await engine.close()
            await service.close()

    asyncio.run(scenario())


def test_slow_storage_does_not_hold_the_engine_lock(tmp_path):
    import threading

    async def scenario():
        repo = SQLiteHistoryRepository(SQLiteRouteRepository(tmp_path / "slow.sqlite3"))
        service = HistoryService(repo)
        await service.start()
        engine, trainer, clock = setup()
        engine.configure_history(service.recorder())
        entered, release = threading.Event(), threading.Event()
        original = repo.write

        def slow(record):
            entered.set()
            if not release.wait(5):
                raise LibraryUnavailable("synthetic wait expired")
            original(record)

        repo.write = slow
        try:
            await engine.prepare()
            await pulse(clock)
            await engine.action("start")
            assert await asyncio.to_thread(entered.wait, 1)
            await asyncio.wait_for(engine.action("pause"), timeout=0.5)
            assert engine.snapshot().state == "paused" and trainer.last_simulation is None
            release.set()
            await service.flush()
            assert service.repository.get(engine.id)["last_sequence"] == 2
        finally:
            release.set()
            await engine.close()
            await service.close()

    asyncio.run(scenario())


def test_reads_after_a_finished_ride_wait_for_queued_history_records(session_client, monkeypatch):
    # A slow disk (Windows CI) must not leave the detail of a just-finished ride at an older,
    # still "active" state while the terminal record is queued: no export buttons appear then.
    import time

    client, clocks, app = session_client
    repo = app.state.history.repository
    original = repo.write

    def slow(record):
        time.sleep(0.05)
        original(record)

    monkeypatch.setattr(repo, "write", slow)
    sid = prepare(client).json()["id"]
    client.portal.call(pulse, clocks[-1])
    action(client, sid, "start")
    for _ in range(5):
        client.portal.call(pulse, clocks[-1])
    action(client, sid, "stop")
    detail = client.get(f"/api/v1/history/{sid}").json()
    assert detail["session"]["status"] == "stopped"
    listed = client.get("/api/v1/history").json()["sessions"]
    assert [row["status"] for row in listed if row["id"] == sid] == ["stopped"]
    assert client.get(f"/api/v1/history/{sid}/csv").status_code == 200
    assert client.get(f"/api/v1/history/{sid}/fit").status_code == 200
