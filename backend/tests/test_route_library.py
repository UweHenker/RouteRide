import asyncio
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from test_training_engine import ManualClock, pulse

from routeride.adapters.mock_trainer import MockTrainer
from routeride.api.routes import import_with_profile
from routeride.application.library import RouteLibrary
from routeride.application.training import SessionManager, TrainingEngine
from routeride.domain.library import (
    LibrarySchemaError,
    LibraryUnavailable,
    RouteMetadata,
    RouteNotFound,
)
from routeride.main import create_app
from routeride.persistence.route_library import (
    V1_SCHEMA,
    SQLiteRouteRepository,
    default_library_path,
)

GPX = (
    Path(__file__).resolve().parents[2] / "fixtures/gpx/synthetic-original-ride.gpx"
).read_bytes()
HEADERS = {"content-type": "application/gpx+xml"}


def metadata(payload: bytes = GPX) -> RouteMetadata:
    preview = import_with_profile(payload)
    return RouteMetadata(
        preview.name,
        preview.track_count,
        preview.segment_count,
        preview.point_count,
        preview.profile.distance_m,
        preview.profile.ascent_m,
        preview.profile.ascent_complete,
    )


def seed_v1(path: Path) -> str:
    route_id = str(uuid4())
    with sqlite3.connect(path) as db:
        db.execute(V1_SCHEMA)
        values = {
            **asdict(metadata()),
            "id": route_id,
            "created_at": "2026-11-26T12:00:00+00:00",
            "source_hash": sha256(GPX).hexdigest(),
            "gpx": GPX,
        }
        db.execute(
            "INSERT INTO routes ("
            + ",".join(values)
            + ") VALUES ("
            + ",".join(":" + k for k in values)
            + ")",
            values,
        )
        db.execute("PRAGMA user_version = 1")
    return route_id


def test_upgrade_preserves_original_bytes_id_and_creation_time(tmp_path: Path) -> None:
    path = tmp_path / "routes.sqlite3"
    route_id = seed_v1(path)
    repo = SQLiteRouteRepository(path)
    record = repo.get(route_id)
    assert record.payload == GPX
    assert record.summary.created_at == "2026-11-26T12:00:00+00:00"
    assert record.summary.byte_size == len(GPX)
    assert record.summary.distance_m == metadata().distance_m
    assert SQLiteRouteRepository(path).get(route_id) == record
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 4


def test_failed_migration_rolls_back_all_changes(tmp_path: Path) -> None:
    path = tmp_path / "routes.sqlite3"
    route_id = seed_v1(path)
    with sqlite3.connect(path) as db:
        # Force the final migration step to fail after ALTER and UPDATE have run.
        db.execute("CREATE INDEX routes_created ON routes(name)")
    with pytest.raises(LibraryUnavailable):
        SQLiteRouteRepository(path)
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
        assert "byte_size" not in {r[1] for r in db.execute("PRAGMA table_info(routes)")}
        assert db.execute("SELECT gpx FROM routes WHERE id=?", (route_id,)).fetchone()[0] == GPX


def test_future_schema_is_never_reset(tmp_path: Path) -> None:
    path = tmp_path / "routes.sqlite3"
    route_id = seed_v1(path)
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA user_version = 99")
    with pytest.raises(LibrarySchemaError):
        SQLiteRouteRepository(path)
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 99
        assert db.execute("SELECT id FROM routes").fetchone()[0] == route_id


def test_concurrent_duplicate_saves_are_idempotent_and_delete_is_specific(tmp_path: Path) -> None:
    path = tmp_path / "routes.sqlite3"
    repos = [SQLiteRouteRepository(path) for _ in range(4)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda r: r.save(GPX, metadata()), repos))
    assert len({row.id for row, _ in results}) == 1
    assert sum(created for _, created in results) == 1
    other, _ = repos[0].save(GPX + b"\n", metadata())
    first, more = repos[0].list(1, 0)
    second, no_more = repos[0].list(1, 1)
    assert more and not no_more and first[0].id != second[0].id
    repos[0].delete(results[0][0].id)
    assert repos[0].get(other.id).payload == GPX + b"\n"
    with pytest.raises(RouteNotFound):
        repos[0].delete(results[0][0].id)


def save(client: TestClient, payload: bytes = GPX):
    return client.post("/api/v1/routes/saved", content=payload, headers=HEADERS)


def test_saved_route_survives_new_app_and_trains_without_upload(tmp_path: Path) -> None:
    path = tmp_path / "library/routes.sqlite3"
    with TestClient(create_app(library_path=path)) as client:
        assert client.post("/api/v1/routes", content=GPX, headers=HEADERS).json()["stored"] is False
        assert client.get("/api/v1/routes").json()["routes"] == []
        saved = save(client)
        assert saved.status_code == 201
        route = saved.json()["route"]
        assert save(client).json() == {"route": route, "created": False}
        assert save(client).status_code == 200
        preview = client.get("/api/v1/routes/" + route["id"]).json()
    with TestClient(create_app(library_path=path)) as client:
        assert client.get("/api/v1/routes").json()["routes"] == [route]
        assert client.get("/api/v1/sessions/current").json() is None
        assert client.get("/api/v1/routes/" + route["id"]).json() == preview
        prepared = client.post("/api/v1/sessions/from-route", json={"route_id": route["id"]})
        assert prepared.status_code == 201
        state = prepared.json()
        assert state["state"] == "ready" and state["route_id"] == route["id"]
        assert state["original"]["status"] == "available"
        assert state["original"]["distance_m"] == 0
        assert client.get(f"/api/v1/sessions/{state['id']}/profile").status_code == 200


def test_active_saved_route_cannot_be_deleted_and_other_routes_can(tmp_path: Path) -> None:
    clock = ManualClock()
    path = tmp_path / "routes.sqlite3"

    def factory(segment, name):
        # A separate write must succeed: no SQLite transaction spans trainer setup.
        repo = SQLiteRouteRepository(path)
        repo.save(GPX + b"\n", metadata())
        return TrainingEngine(segment, name, MockTrainer(clock=clock), clock)

    with TestClient(create_app(SessionManager(factory), library_path=path)) as client:
        route_id = save(client).json()["route"]["id"]
        sid = client.post("/api/v1/sessions/from-route", json={"route_id": route_id}).json()["id"]
        url = "/api/v1/routes/" + route_id
        assert client.delete(url).status_code == 409
        client.portal.call(pulse, clock)
        action = f"/api/v1/sessions/{sid}/actions"
        assert client.post(action, json={"action": "start"}).json()["state"] == "running"
        client.portal.call(pulse, clock)
        running = client.get("/api/v1/sessions/current").json()
        assert running["distance_m"] > 0 and running["original"]["distance_m"] > 0
        assert client.delete(url).status_code == 409
        client.post(action, json={"action": "pause"})
        assert client.delete(url).status_code == 409
        other = next(
            r for r in client.get("/api/v1/routes").json()["routes"] if r["id"] != route_id
        )
        assert client.delete("/api/v1/routes/" + other["id"]).status_code == 204
        assert (
            client.post("/api/v1/sessions/from-route", json={"route_id": route_id}).status_code
            == 409
        )
        assert client.get("/api/v1/sessions/current").json()["id"] == sid
        client.post(action, json={"action": "stop"})
        assert client.delete(url).status_code == 204
        assert client.get(url).status_code == 404
        assert client.delete(url).status_code == 404
        assert (
            client.post("/api/v1/sessions/from-route", json={"route_id": route_id}).status_code
            == 404
        )


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1"])
def test_page_bounds(query: str) -> None:
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/routes?" + query).status_code == 422


@pytest.mark.parametrize(
    "selection",
    [
        {"route_id": "../secret"},
        {"route_id": str(uuid4()), "track_index": -1},
        {"route_id": str(uuid4()), "extra": "no"},
    ],
)
def test_invalid_saved_selection(selection: dict) -> None:
    with TestClient(create_app()) as client:
        assert client.post("/api/v1/sessions/from-route", json=selection).status_code == 422
        assert client.get("/api/v1/sessions/current").json() is None


def test_invalid_upload_and_corrupt_storage_never_start_training(tmp_path: Path) -> None:
    path = tmp_path / "private-path.sqlite3"
    with TestClient(create_app(library_path=path)) as client:
        assert save(client, b"<invalid").status_code == 422
        assert save(client, b"<!DOCTYPE gpx>" + GPX).status_code == 422
        assert client.get("/api/v1/routes").json()["routes"] == []
        route_id = save(client).json()["route"]["id"]
        assert (
            client.post(
                "/api/v1/sessions/from-route", json={"route_id": route_id, "segment_index": 99}
            ).status_code
            == 422
        )
        with sqlite3.connect(path) as db:
            db.execute("UPDATE routes SET gpx = ?", (b"<corrupt>",))
        for response in [
            client.get("/api/v1/routes/" + route_id),
            client.post("/api/v1/sessions/from-route", json={"route_id": route_id}),
        ]:
            assert response.status_code == 409
            assert response.json()["detail"]["code"] == "saved_route_corrupt"
            assert "private-path" not in response.text and "<corrupt>" not in response.text
        assert client.get("/api/v1/sessions/current").json() is None
        assert client.delete("/api/v1/routes/" + route_id).status_code == 204
        with sqlite3.connect(path) as db:
            db.execute("DROP TABLE routes")
        unavailable = client.get("/api/v1/routes")
        assert unavailable.status_code == 503 and "private-path" not in unavailable.text


def test_delete_waits_for_saved_route_preparation(tmp_path: Path) -> None:
    async def scenario() -> None:
        repo = SQLiteRouteRepository(tmp_path / "routes.sqlite3")
        saved, _ = repo.save(GPX, metadata())
        library = RouteLibrary(repo)
        sessions = SessionManager()
        async with library.for_training(saved.id):
            task = asyncio.create_task(library.delete(saved.id, sessions))
            await asyncio.sleep(0)
            assert not task.done()
            assert repo.get(saved.id).payload == GPX
        await task
        with pytest.raises(RouteNotFound):
            repo.get(saved.id)

    asyncio.run(scenario())


@pytest.mark.parametrize(("platform", "variable", "expected"), [
    ("win32", "LOCALAPPDATA", "RouteRide/routes.sqlite3"),
    ("linux", "XDG_DATA_HOME", "routeride/routes.sqlite3"),
])
def test_the_data_folder_keeps_its_former_name_so_freirad_finds_the_rides(
    monkeypatch, tmp_path, platform, variable, expected
):
    # #274: the product is called FreiRad; another folder would hide library, history and settings.
    monkeypatch.delenv("ROUTERIDE_DATA_DIR", raising=False)
    monkeypatch.setattr("sys.platform", platform)
    monkeypatch.setenv(variable, str(tmp_path))
    assert default_library_path() == tmp_path / expected
