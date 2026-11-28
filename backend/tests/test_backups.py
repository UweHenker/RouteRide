import hashlib
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from test_access import ORIGIN, lan_app, login
from test_sessions_api import FIXTURE, action, prepare
from test_sessions_api import session_client as session_client
from test_training_engine import pulse

from routeride.main import create_app

HEAD = {"content-type": "application/octet-stream"}


def snapshot(c, sid=None):
    return c.post("/api/v1/backups/create", json={"expected_session_id": sid})


def inspect(c, data):
    return c.post("/api/v1/backups/inspect", content=data, headers=HEAD)


def restore(c, data, sid=None, **kwargs):
    params = {"expected_sha256": hashlib.sha256(data).hexdigest(), "confirm": "ERSETZEN"}
    if sid:
        params["expected_session_id"] = sid
    params.update(kwargs)
    return c.post("/api/v1/backups/restore", params=params, content=data, headers=HEAD)


def change(payload, tmp_path, sql):
    path = tmp_path / "modified.sqlite3"
    path.write_bytes(payload)
    with closing(sqlite3.connect(path)) as db:
        db.executescript(sql)
    return path.read_bytes()


def test_roundtrip_library_settings_history_csv_fit_and_recovery(session_client, tmp_path):
    c, clocks, app = session_client
    saved = c.post(
        "/api/v1/routes/saved",
        content=FIXTURE.read_bytes(),
        headers={"content-type": "application/gpx+xml"},
    ).json()["route"]
    sid = prepare(c).json()["id"]
    c.portal.call(pulse, clocks[-1])
    action(c, sid, "start")
    c.portal.call(pulse, clocks[-1], 3)
    action(c, sid, "stop")
    c.portal.call(app.state.history.flush)
    csv = c.get(f"/api/v1/history/{sid}/csv").content
    fit = c.get(f"/api/v1/history/{sid}/fit").content
    backup = snapshot(c, sid)
    assert backup.status_code == 200 and backup.content.startswith(b"SQLite format 3")
    preview = inspect(c, backup.content)
    assert preview.status_code == 200, preview.text
    assert preview.json()["routes"] == 1 and preview.json()["sessions"] == 1
    settings = c.get("/api/v1/settings").json()
    c.put(
        "/api/v1/settings",
        json={
            **{k: settings[k] for k in ["rider_mass_kg", "bike_mass_kg", "crr", "grade_factor"]},
            "rider_mass_kg": 100,
            "expected_revision": settings["revision"],
        },
    )
    c.delete("/api/v1/routes/" + saved["id"])
    result = restore(c, backup.content, sid)
    assert result.status_code == 200, result.text
    assert c.get("/api/v1/sessions/current").json() is None
    assert c.get("/api/v1/routes/" + saved["id"]).status_code == 200
    assert c.get("/api/v1/settings").json()["rider_mass_kg"] == settings["rider_mass_kg"]
    assert c.get("/api/v1/settings").json()["revision"] > settings["revision"]
    assert c.get(f"/api/v1/history/{sid}/csv").content == csv
    assert c.get(f"/api/v1/history/{sid}/fit").content == fit
    recovery = c.post("/api/v1/backups/recovery")
    assert inspect(c, recovery.content).json()["routes"] == 0
    with TestClient(create_app(library_path=app.state.backups.database.path)) as restarted:
        assert restarted.get("/api/v1/sessions/current").json() is None
        assert restarted.get(f"/api/v1/history/{sid}/csv").content == csv


def test_active_flight_confirmation_hash_and_empty_restore(session_client):
    c, clocks, _ = session_client
    empty = snapshot(c).content
    assert inspect(c, empty).json()["sessions"] == 0
    assert restore(c, empty, confirm="").status_code == 422
    assert restore(c, empty, expected_sha256="0" * 64).status_code == 409
    sid = prepare(c).json()["id"]
    for state in ["ready", "running", "paused"]:
        if state == "running":
            c.portal.call(pulse, clocks[-1])
            action(c, sid, "start")
        if state == "paused":
            action(c, sid, "pause")
        assert snapshot(c, sid).status_code == 409
        assert restore(c, empty, sid).status_code == 409
    action(c, sid, "stop")
    assert restore(c, empty).status_code == 409  # Stale expected session.
    assert restore(c, empty, sid).status_code == 200
    assert c.get("/api/v1/history").json()["sessions"] == []


@pytest.mark.parametrize(
    "sql",
    [
        "PRAGMA user_version=99;",
        "CREATE TABLE surprise (x);",
        "CREATE TRIGGER evil AFTER INSERT ON routes BEGIN DELETE FROM routes; END;",
        "DELETE FROM training_settings;",
        "PRAGMA ignore_check_constraints=ON; UPDATE training_settings SET rider_mass_kg=0;",
    ],
)
def test_invalid_or_foreign_schema_keeps_current_data(session_client, tmp_path, sql):
    c, _, _ = session_client
    before = snapshot(c).content
    bad = change(before, tmp_path, sql)
    assert inspect(c, bad).status_code == 422
    assert restore(c, bad).status_code == 422
    assert c.get("/api/v1/settings").json()["rider_mass_kg"] == 75
    assert inspect(c, snapshot(c).content).json()["routes"] == 0


def test_invalid_binary_encoding_and_declared_size(session_client):
    c, _, _ = session_client
    assert inspect(c, b"not a database").status_code == 422
    assert (
        c.post(
            "/api/v1/backups/inspect", content=b"x", headers={**HEAD, "content-encoding": "gzip"}
        ).status_code
        == 415
    )
    assert (
        c.post(
            "/api/v1/backups/inspect",
            content=b"x",
            headers={**HEAD, "content-length": str(257 * 1024 * 1024)},
        ).status_code
        == 413
    )
    assert (
        c.post(
            "/api/v1/backups/inspect", content=b"x", headers={**HEAD, "content-length": "bad"}
        ).status_code
        == 400
    )


def test_lan_backup_requires_controller_and_csrf():
    with TestClient(lan_app(), base_url=ORIGIN) as c:
        assert (
            c.post(
                "/api/v1/backups/create",
                json={"expected_session_id": None},
                headers={"origin": ORIGIN},
            ).status_code
            == 401
        )
        headers, _ = login(c)
        assert (
            c.post(
                "/api/v1/backups/create", json={"expected_session_id": None}, headers=headers
            ).status_code
            == 409
        )
        c.post("/api/v1/access/control", headers=headers)
        assert (
            c.post(
                "/api/v1/backups/create", json={"expected_session_id": None}, headers=headers
            ).status_code
            == 200
        )
        no_csrf = {k: v for k, v in headers.items() if k != "x-routeride-csrf"}
        assert (
            c.post(
                "/api/v1/backups/create", json={"expected_session_id": None}, headers=no_csrf
            ).status_code
            == 403
        )


def test_write_failure_rolls_back_all_tables_and_keeps_recovery(session_client):
    c, _, app = session_client
    backup = snapshot(c).content
    values = c.get("/api/v1/settings").json()
    values = {k: values[k] for k in ["rider_mass_kg", "bike_mass_kg", "crr", "grade_factor"]}
    c.put("/api/v1/settings", json={**values, "rider_mass_kg": 100, "expected_revision": 0})
    with app.state.backups.database.transaction() as db:
        db.execute(
            "CREATE TRIGGER fail_restore BEFORE INSERT ON training_settings "
            "BEGIN SELECT RAISE(ABORT, 'synthetic write failure'); END"
        )
    assert restore(c, backup).status_code == 503
    assert c.get("/api/v1/settings").json()["rider_mass_kg"] == 100
    assert c.post("/api/v1/backups/recovery").content.startswith(b"SQLite format 3")


def test_restore_serializes_pending_settings_and_invalidates_old_revision(
    session_client, monkeypatch
):
    import concurrent.futures
    import threading

    c, _, app = session_client
    backup = snapshot(c).content
    entered, release = threading.Event(), threading.Event()
    original = app.state.backups.restore

    def blocked(*args):
        entered.set()
        assert release.wait(5)
        return original(*args)

    monkeypatch.setattr(app.state.backups, "restore", blocked)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        first = pool.submit(restore, c, backup)
        assert entered.wait(2)
        second = pool.submit(
            c.put,
            "/api/v1/settings",
            json={
                "rider_mass_kg": 120,
                "bike_mass_kg": 10,
                "crr": 0.004,
                "grade_factor": 1,
                "expected_revision": 0,
            },
        )
        try:
            with pytest.raises(concurrent.futures.TimeoutError):
                second.result(timeout=0.1)
        finally:
            release.set()
        assert first.result(timeout=5).status_code == 200
        assert second.result(timeout=5).status_code == 409
    assert c.get("/api/v1/settings").json()["rider_mass_kg"] == 75


def test_corrupt_history_payload_is_rejected_before_mutation(session_client, tmp_path):
    c, clocks, app = session_client
    sid = prepare(c).json()["id"]
    c.portal.call(pulse, clocks[-1])
    action(c, sid, "start")
    c.portal.call(pulse, clocks[-1])
    action(c, sid, "stop")
    c.portal.call(app.state.history.flush)
    backup = snapshot(c, sid).content
    bad = change(backup, tmp_path, "UPDATE history_samples SET payload_json='{}' WHERE sequence=1;")
    assert restore(c, bad, sid).status_code == 422
    assert c.get("/api/v1/history/" + sid).status_code == 200
    incomplete = change(backup, tmp_path, "DELETE FROM history_samples WHERE sequence=1;")
    assert inspect(c, incomplete).status_code == 422


def test_restore_gate_excludes_streaming_readers_and_handles_cancelled_writer():
    import asyncio

    from routeride.api.data_mutations import DataGate

    async def scenario():
        gate = DataGate()
        entered = asyncio.Event()

        async def writer():
            async with gate.hold(exclusive=True):
                entered.set()

        async with gate.hold():
            task = asyncio.create_task(writer())
            await asyncio.sleep(0)
            assert gate.waiting_writers == 1 and not entered.is_set()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert gate.waiting_writers == 0
        async with gate.hold(exclusive=True):
            other = asyncio.create_task(writer())
            await asyncio.sleep(0)
            assert not entered.is_set()
        await other
        assert entered.is_set() and not gate.writer and gate.readers == 0

    asyncio.run(scenario())
