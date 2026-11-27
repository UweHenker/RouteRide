import asyncio
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_access import ORIGIN, lan_app, login
from test_route_library import GPX, metadata, seed_v1
from test_sessions_api import prepare
from test_training_engine import pulse, setup

from routeride.domain.library import LibraryUnavailable
from routeride.domain.settings import SettingsConflict, SettingsSnapshot, TrainingSettings
from routeride.main import create_app
from routeride.persistence.route_library import SQLiteRouteRepository
from routeride.persistence.settings import SQLiteSettingsRepository


@pytest.mark.parametrize(
    "change",
    [
        {"rider_mass_kg": 19},
        {"rider_mass_kg": 401},
        {"bike_mass_kg": 0},
        {"crr": -0.01},
        {"crr": 0.021},
        {"grade_factor": -1},
        {"grade_factor": 2.1},
        {"rider_mass_kg": True},
        {"crr": float("nan")},
        {"grade_factor": float("inf")},
    ],
)
def test_domain_bounds(change: dict) -> None:
    with pytest.raises(ValueError):
        TrainingSettings(**change)


def test_defaults_reproduce_existing_physics() -> None:
    from routeride.domain.physics import DEFAULT_PARAMETERS

    assert TrainingSettings().physics() == DEFAULT_PARAMETERS
    assert TrainingSettings(rider_mass_kg=100, bike_mass_kg=15).total_mass_kg == 115


def update(client: TestClient, values: dict | None = None, **kwargs):
    before = client.get("/api/v1/settings", **kwargs).json()
    body = {k: before[k] for k in ("rider_mass_kg", "bike_mass_kg", "crr", "grade_factor")}
    return client.put(
        "/api/v1/settings",
        json={**body, "expected_revision": before["revision"], **(values or {})},
        **kwargs,
    )


def test_settings_and_original_gpx_survive_new_app(tmp_path: Path) -> None:
    path = tmp_path / "routes.sqlite3"
    route_id = seed_v1(path)
    with TestClient(create_app(library_path=path)) as client:
        result = update(
            client, {"rider_mass_kg": 100, "bike_mass_kg": 15, "crr": 0.008, "grade_factor": 0.5}
        )
        assert result.status_code == 200 and result.json()["total_mass_kg"] == 115
        before = result.json()
    with TestClient(create_app(library_path=path)) as client:
        assert client.get("/api/v1/settings").json() == before
        assert SQLiteRouteRepository(path).get(route_id).payload == GPX
        assert client.get("/api/v1/sessions/current").json() is None


def test_v2_to_v3_migration_is_atomic_and_preserves_library(tmp_path: Path) -> None:
    path = tmp_path / "routes.sqlite3"
    repo = SQLiteRouteRepository(path)
    route, _ = repo.save(GPX, metadata())
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE training_settings")
        db.execute("DROP TABLE history_samples")
        db.execute("DROP TABLE training_history")
        db.execute("PRAGMA user_version=2")
        # Existing incompatible table makes migration fail; never overwrite it.
        db.execute("CREATE TABLE training_settings (other TEXT)")
        db.execute("INSERT INTO training_settings VALUES ('preserve')")
    with pytest.raises(LibraryUnavailable):
        SQLiteRouteRepository(path)
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 2
        assert db.execute("SELECT other FROM training_settings").fetchone()[0] == "preserve"
        assert db.execute("SELECT gpx FROM routes WHERE id=?", (route.id,)).fetchone()[0] == GPX
        db.execute("DROP TABLE training_settings")
    migrated = SQLiteSettingsRepository(SQLiteRouteRepository(path)).get()
    assert migrated == SettingsSnapshot()


def test_revision_conflicts_and_invalid_api_values_do_not_change_settings() -> None:
    with TestClient(create_app()) as client:
        saved = update(client, {"rider_mass_kg": 90}).json()
        assert saved["revision"] == 1
        response = update(client, {"expected_revision": 0, "rider_mass_kg": 95})
        assert response.status_code == 409
        for change in [
            {"rider_mass_kg": True},
            {"crr": -1},
            {"bike_mass_kg": "15"},
            {"expected_revision": True},
            {"extra": 1},
        ]:
            assert update(client, change).status_code == 422
        response = client.put(
            "/api/v1/settings",
            content='{"rider_mass_kg":NaN}',
            headers={"content-type": "application/json"},
        )
        assert response.status_code == 422
        assert client.get("/api/v1/settings").json() == saved


def test_session_captures_settings_once_before_preparation() -> None:
    with TestClient(create_app()) as client:
        before = update(client, {"rider_mass_kg": 100}).json()
        state = prepare(client).json()
        assert state["settings"] == before
        after = update(client, {"rider_mass_kg": 80, "grade_factor": 0}).json()
        assert after["revision"] == 2
        assert client.get("/api/v1/sessions/current").json()["settings"] == before
        client.post(f"/api/v1/sessions/{state['id']}/actions", json={"action": "stop"})
        assert prepare(client).json()["settings"] == after


def test_mass_and_rolling_change_physics_factor_changes_only_mock_load() -> None:
    from test_training import segment

    async def ride(settings: SettingsSnapshot):
        engine, trainer, clock = setup(route=segment(height=105))
        engine.configure_settings(settings)
        try:
            await engine.prepare()
            await pulse(clock)
            await engine.action("start")
            for _ in range(3):
                await pulse(clock)
            return engine.snapshot(), trainer.last_simulation
        finally:
            await engine.close()

    standard, command = asyncio.run(ride(SettingsSnapshot()))
    heavier, _ = asyncio.run(ride(SettingsSnapshot(rider_mass_kg=150)))
    rougher, _ = asyncio.run(ride(SettingsSnapshot(crr=0.02)))
    flat_load, modified = asyncio.run(ride(SettingsSnapshot(grade_factor=0)))
    assert heavier.distance_m < standard.distance_m and rougher.distance_m < standard.distance_m
    assert flat_load.distance_m == standard.distance_m and flat_load.speed_mps == standard.speed_mps
    assert flat_load.grade_pct == standard.grade_pct
    assert modified.grade_pct == 0
    assert command.grade_pct > 0
    assert command.rolling_resistance == 0.004


def test_two_concurrent_saves_do_not_overwrite_each_other(tmp_path: Path) -> None:
    database = SQLiteRouteRepository(tmp_path / "routes.sqlite3")
    repository = SQLiteSettingsRepository(database)

    def save(mass: float):
        try:
            return repository.save(TrainingSettings(rider_mass_kg=mass), 0)
        except SettingsConflict:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(save, [90, 100]))
    assert sum(value is not None for value in results) == 1
    assert repository.get() == next(value for value in results if value is not None)


def test_readers_cannot_update_and_session_settings_remain_readable() -> None:
    with TestClient(lan_app(), base_url=ORIGIN) as client:
        controller, _ = login(client)
        reader, _ = login(client)
        client.post("/api/v1/access/control", headers=controller)
        assert update(client, {"rider_mass_kg": 95}, headers=reader).status_code == 409
        saved = update(client, {"rider_mass_kg": 95}, headers=controller)
        assert saved.status_code == 200
        assert client.get("/api/v1/settings", headers=reader).json() == saved.json()


def test_database_failure_uses_safe_settings_error(tmp_path: Path) -> None:
    path = tmp_path / "private-settings.sqlite3"
    with TestClient(create_app(library_path=path)) as client:
        with sqlite3.connect(path) as db:
            db.execute("DROP TABLE training_settings")
        response = client.get("/api/v1/settings")
        assert response.status_code == 503
        assert response.json()["detail"]["code"] == "settings_unavailable"
        assert "private-settings" not in response.text
