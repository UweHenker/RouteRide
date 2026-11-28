import json
import sqlite3

from fastapi.testclient import TestClient
from test_access import ORIGIN, lan_app, login
from test_fit import FIXTURES, decoded
from test_sessions_api import action
from test_sessions_api import session_client as session_client
from test_training_engine import pulse

from routeride.main import create_app

HEADERS = {"content-type": "application/vnd.ant.fit"}
PAYLOAD = (FIXTURES / "synthetic-course.fit").read_bytes()


def saved(client):
    response = client.post("/api/v1/routes/saved", content=PAYLOAD, headers=HEADERS)
    assert response.status_code == 201
    return response.json()["route"]["id"]


def recorded(session_client):
    client, clocks, app = session_client
    rid = saved(client)
    ready = client.post("/api/v1/sessions/from-route", json={"route_id": rid})
    assert ready.status_code == 201
    sid = ready.json()["id"]
    client.portal.call(pulse, clocks[-1])
    assert action(client, sid, "start").json()["state"] == "running"
    client.portal.call(pulse, clocks[-1])
    client.portal.call(app.state.history.flush)
    assert client.get(f"/api/v1/history/{sid}/fit").status_code == 409
    assert action(client, sid, "pause").json()["state"] == "paused"
    client.portal.call(pulse, clocks[-1], 10)
    assert action(client, sid, "resume").json()["state"] == "running"
    client.portal.call(pulse, clocks[-1])
    assert action(client, sid, "stop").json()["state"] == "finished"
    client.portal.call(app.state.history.flush)
    return rid, sid


def test_fit_import_library_training_export_and_new_app_keep_original_bytes(session_client):
    client, _, app = session_client
    imported = client.post("/api/v1/routes", content=PAYLOAD, headers=HEADERS)
    assert imported.status_code == 200
    assert imported.json()["name"] == "Synthetische FIT-Strecke"
    assert imported.json()["point_count"] == 3
    rid, sid = recorded(session_client)
    source = app.state.route_library.repository.get(rid)
    assert source.payload == PAYLOAD
    assert client.post(
        "/api/v1/routes/saved", content=PAYLOAD, headers=HEADERS
    ).json()["created"] is False
    exported = client.get(f"/api/v1/history/{sid}/fit")
    assert exported.status_code == 200
    assert exported.headers["content-type"] == "application/vnd.ant.fit"
    assert exported.headers["content-disposition"] == f'attachment; filename="routeride-{sid}.fit"'
    assert exported.headers["cache-control"] == "no-store"
    messages = decoded(exported.content)
    records = [m for m in messages if m.name == "record"]
    detail = client.get(f"/api/v1/history/{sid}").json()
    assert len(records) == detail["session"]["last_sequence"]
    assert records[0].has_field("position_lat")
    assert all(p["latitude_deg"] is not None for p in detail["preview"])
    csv = client.get(f"/api/v1/history/{sid}/csv")
    assert "latitude_deg,longitude_deg" in csv.text
    assert client.delete(f"/api/v1/routes/{rid}").status_code == 204
    # Export owns archived coordinates and works even when its source route was deleted.
    assert client.get(f"/api/v1/history/{sid}/fit").content == exported.content
    database = app.state.route_library.repository.path
    client.portal.call(app.state.training_sessions.close)
    with TestClient(create_app(library_path=database)) as restarted:
        assert restarted.get("/api/v1/sessions/current").json() is None
        assert restarted.get(f"/api/v1/history/{sid}/fit").content == exported.content
        assert restarted.get(f"/api/v1/history/{sid}/csv").content == csv.content
    with sqlite3.connect(database) as sql:
        assert sql.execute("PRAGMA user_version").fetchone()[0] == 4


def test_raw_fit_preparation_and_gpsless_or_missing_heights_fail_clearly(session_client):
    client, _, _ = session_client
    created = client.post(
        "/api/v1/sessions?track_index=0&segment_index=0", content=PAYLOAD, headers=HEADERS
    )
    assert created.status_code == 201 and created.json()["original"]["status"] == "available"
    action(client, created.json()["id"], "stop")
    from test_fit import fit_bytes

    for payload, code in [
        (fit_bytes(), "segment_not_trainable"),
        (fit_bytes(records=[{"power": 150}]), "no_fit_route"),
        (PAYLOAD[:-1], "invalid_fit"),
    ]:
        response = client.post(
            "/api/v1/sessions?track_index=0&segment_index=0", content=payload, headers=HEADERS
        )
        assert response.status_code == 422 and response.json()["detail"]["code"] == code


def test_legacy_samples_export_without_position_and_csv_keeps_blank_coordinates(session_client):
    client, _, app = session_client
    _, sid = recorded(session_client)
    database = app.state.route_library.repository.path
    with sqlite3.connect(database) as sql:
        for sequence, raw in sql.execute(
            "SELECT sequence,payload_json FROM history_samples WHERE session_id=?", (sid,)
        ).fetchall():
            data = json.loads(raw)
            data.pop("latitude_deg", None)
            data.pop("longitude_deg", None)
            sql.execute(
                "UPDATE history_samples SET payload_json=? WHERE session_id=? AND sequence=?",
                (json.dumps(data), sid, sequence),
            )
    export = client.get(f"/api/v1/history/{sid}/fit")
    assert export.status_code == 200
    records = [m for m in decoded(export.content) if m.name == "record"]
    assert all(not r.has_field("position_lat") for r in records)
    assert client.get(f"/api/v1/history/{sid}/csv").status_code == 200
    assert client.get(f"/api/v1/history/{sid}").json()["preview"][0]["latitude_deg"] is None


def test_fit_export_auth_readers_errors_and_upload_limits(session_client):
    client, _, _ = session_client
    _, sid = recorded(session_client)
    with TestClient(lan_app(), base_url=ORIGIN) as lan:
        assert lan.get(f"/api/v1/history/{sid}/fit").status_code == 401
        reader, _ = login(lan)
        assert lan.get(f"/api/v1/history/{sid}/fit", headers=reader).status_code == 200
        denied = lan.post("/api/v1/routes", content=PAYLOAD, headers={**reader, **HEADERS})
        assert denied.status_code == 409
    oversized = client.post("/api/v1/routes", content=b"x", headers={
        **HEADERS, "content-length": str(20 * 1024 * 1024 + 1),
    })
    assert oversized.status_code == 413
    assert client.get("/api/v1/history/not-a-uuid/fit").status_code == 422
    assert client.get("/api/v1/history/11111111-1111-4111-8111-111111111111/fit").status_code == 404
