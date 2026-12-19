"""RR-13 software acceptance through public APIs and real local persistence.

Only trainer and monotonic clock are substituted. No hardware compatibility claim.
"""

import csv
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_sessions_api import HEADERS, action
from test_training_engine import ManualClock, pulse

from routeride.adapters.mock_trainer import MockTrainer
from routeride.application.training import SessionManager, TrainingEngine
from routeride.domain.trainer import TelemetryValues
from routeride.main import create_app

GPX = Path(__file__).resolve().parents[2] / "fixtures/gpx/synthetic-mvp.gpx"


def saved_session(client):
    imported = client.post("/api/v1/routes", content=GPX.read_bytes(), headers=HEADERS)
    assert imported.status_code == 200
    saved = client.post("/api/v1/routes/saved", content=GPX.read_bytes(), headers=HEADERS)
    assert saved.status_code == 201
    route_id = saved.json()["route"]["id"]
    prepared = client.post("/api/v1/sessions/from-route", json={"route_id": route_id})
    assert prepared.status_code == 201
    return route_id, prepared.json()


def test_complete_gpx_ride_exports_and_survives_application_restart(tmp_path):
    clock = ManualClock()

    def factory(segment, name):
        return TrainingEngine(segment, name, MockTrainer(clock=clock), clock)

    database = tmp_path / "acceptance.sqlite3"
    app = create_app(SessionManager(factory), library_path=database)
    with TestClient(app) as client:
        settings = client.get("/api/v1/settings").json()
        update = dict(
            rider_mass_kg=100.0, bike_mass_kg=13.0, crr=0.005, grade_factor=0.8,
            expected_revision=settings["revision"],
        )
        saved_settings = client.put("/api/v1/settings", json=update)
        assert saved_settings.status_code == 200
        route_id, prepared = saved_session(client)
        sid = prepared["id"]
        assert prepared["settings"] == saved_settings.json()
        assert prepared["trainer_type"] == "mock"
        assert prepared["original"]["status"] == "available"
        assert 100 < prepared["length_m"] < 105
        profile = client.get(f"/api/v1/sessions/{sid}/profile").json()
        route = client.get(f"/api/v1/routes/{route_id}").json()
        assert client.put(
            f"/api/v1/sessions/{sid}/load-mode", json={"mode": "mock_gear"}
        ).status_code == 200
        client.portal.call(pulse, clock)
        assert action(client, sid, "start").json()["state"] == "running"
        client.portal.call(pulse, clock)
        shifted = client.post(f"/api/v1/sessions/{sid}/gear", json={"direction": 1})
        assert shifted.json()["gear"]["number"] == 11
        client.portal.call(pulse, clock)
        paused = action(client, sid, "pause").json()
        assert paused["load"]["applied_torque_nm"] == 0
        client.portal.call(pulse, clock, 20)
        still_paused = client.get("/api/v1/sessions/current").json()
        assert still_paused["elapsed_s"] == paused["elapsed_s"]
        assert still_paused["distance_m"] == paused["distance_m"]
        assert still_paused["original"] == paused["original"]
        assert client.post(
            f"/api/v1/sessions/{sid}/gear", json={"direction": 1}
        ).status_code == 409
        assert client.delete(f"/api/v1/routes/{route_id}").status_code == 409
        assert action(client, sid, "resume").json()["state"] == "running"
        for _ in range(100):
            client.portal.call(pulse, clock)
            final = client.get("/api/v1/sessions/current").json()
            if final["state"] == "finished":
                break
        assert final["state"] == "finished"
        assert final["distance_m"] == final["length_m"] and final["remaining_m"] == 0
        assert final["stop_confirmed"] is True
        assert final["speed_mps"] == 0
        assert client.get(f"/api/v1/sessions/{sid}/profile").json() == profile
        client.portal.call(app.state.history.flush)
        detail = client.get(f"/api/v1/history/{sid}").json()
        assert detail["session"]["status"] == "completed"
        assert detail["session"]["distance_m"] == final["length_m"]
        assert detail["session"]["settings"] == prepared["settings"]
        exported = client.get(f"/api/v1/history/{sid}/csv")
        assert exported.status_code == 200
        rows = list(csv.DictReader(io.StringIO(exported.content.decode("utf-8-sig"))))
        assert len(rows) == detail["session"]["last_sequence"]
        assert [int(row["sequence"]) for row in rows] == list(range(1, len(rows) + 1))
        assert any(row["state"] == "paused" for row in rows)
        assert any(row["gear"] == "11" for row in rows)
        assert float(rows[-1]["distance_m"]) == final["length_m"]
        assert rows[-1]["state"] == "finished"

    # A new application and SQLite connections, after the first lifespan fully closed.
    with TestClient(create_app(library_path=database)) as restarted:
        assert restarted.get("/api/v1/sessions/current").json() is None
        assert restarted.get("/api/v1/settings").json() == saved_settings.json()
        assert restarted.get(f"/api/v1/routes/{route_id}").json() == route
        assert restarted.get(f"/api/v1/history/{sid}").json() == detail
        assert restarted.get(f"/api/v1/history/{sid}/csv").content == exported.content


@pytest.mark.parametrize("failure", ["missing_power", "disconnect"])
def test_interrupted_gpx_ride_never_resumes_and_keeps_archive_on_restart(tmp_path, failure):
    clock = ManualClock()

    def factory(segment, name):
        trainer = MockTrainer(
            clock=clock,
            script=(TelemetryValues(), TelemetryValues(), TelemetryValues(power_w=None)),
            disconnect_after_samples=2 if failure == "disconnect" else None,
        )
        return TrainingEngine(segment, name, trainer, clock)

    database = tmp_path / "interrupted.sqlite3"
    app = create_app(SessionManager(factory), library_path=database)
    with TestClient(app) as client:
        route_id, prepared = saved_session(client)
        sid = prepared["id"]
        client.portal.call(pulse, clock)
        assert action(client, sid, "start").json()["state"] == "running"
        for _ in range(2):
            client.portal.call(pulse, clock)
        failed = client.get("/api/v1/sessions/current").json()
        assert failed["state"] == ("fault" if failure == "disconnect" else "paused")
        assert failed["reason"] == ("telemetry_lost" if failure == "disconnect" else failure)
        assert failed["applied_grade_pct"] is None
        assert failed["stop_confirmed"] is (failure != "disconnect")
        assert failed["distance_m"] < failed["length_m"]
        # Further fresh samples after missing power cannot restart the route.
        for _ in range(4):
            client.portal.call(pulse, clock)
        later = client.get("/api/v1/sessions/current").json()
        assert later["state"] == failed["state"]
        assert later["distance_m"] == failed["distance_m"]
        assert later["elapsed_s"] == failed["elapsed_s"]
        if failure == "missing_power":
            assert later["telemetry_ready"] is True
        else:
            assert action(client, sid, "resume").status_code == 409
        client.portal.call(app.state.history.flush)

    with TestClient(create_app(library_path=database)) as restarted:
        assert restarted.get("/api/v1/sessions/current").json() is None
        assert restarted.get(f"/api/v1/routes/{route_id}").status_code == 200
        detail = restarted.get(f"/api/v1/history/{sid}").json()
        assert detail["session"]["status"] == (
            "fault" if failure == "disconnect" else "interrupted"
        )
        assert detail["session"]["distance_m"] == failed["distance_m"]
        exported = restarted.get(f"/api/v1/history/{sid}/csv")
        assert exported.status_code == 200
        rows = list(csv.DictReader(io.StringIO(exported.content.decode("utf-8-sig"))))
        assert rows and all(row["id"] == sid for row in rows)
        if failure == "missing_power":
            assert any(row["power_w"] == "" and row["state"] == "paused" for row in rows)
