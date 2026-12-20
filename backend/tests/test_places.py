"""Place names for the place-name signs over the backend (#194, ADR 0050). No network."""

import asyncio
import json
import urllib.error

import pytest
from fastapi.testclient import TestClient

from routeride.application.places import (
    InvalidPlaceArea,
    PlaceArea,
    PlaceLookup,
    PlaceServiceUnavailable,
    user_agent,
)
from routeride.main import create_app

ANSWER = {"elements": [
    {"type": "node", "lat": 50.1, "lon": 8.2, "tags": {"place": "village", "name": "Musterdorf"}},
    {"type": "area", "tags": {"ISO3166-1": "DE"}},
]}
AREA = PlaceArea.parse("49.9,8.1,50.2,8.4", "50.05,8.25")
PARAMS = {"boxes": "49.9,8.1,50.2,8.4", "centre": "50.05,8.25"}


def test_builds_the_overpass_query_from_coarse_boxes_only():
    query = AREA.query()
    assert 'node["place"~"^(city|town|village|hamlet)$"]["name"](49.9,8.1,50.2,8.4);' in query
    assert 'way["place"~"^(city|town|village|hamlet)$"]["name"](49.9,8.1,50.2,8.4);' in query
    assert "is_in(50.05,8.25)" in query
    assert query.startswith("[out:json][timeout:")


@pytest.mark.parametrize("boxes, centre", [
    ("", "50.05,8.25"),
    ("49.95,8.1,50.2,8.4", "50.05,8.25"),  # finer than the 0.1° grid
    ("50.2,8.1,49.9,8.4", "50.05,8.25"),  # south above north
    ("40.0,8.1,50.2,9.4", "50.05,8.25"),  # far too large an area
    ("49.9,8.1,50.2,8.4);out;(", "50.05,8.25"),  # no query text gets through
    ("49.9,8.1,50.2,8.4", "50.051,8.25"),
    (";".join(["49.9,8.1,50.2,8.4"] * 401), "50.05,8.25"),
])
def test_rejects_anything_but_the_coarse_grid(boxes, centre):
    with pytest.raises(InvalidPlaceArea):
        PlaceArea.parse(boxes, centre)


def test_accepts_a_long_thin_corridor_of_an_east_west_route():
    area = PlaceArea.parse("49.9,6.0,50.2,15.0", "50.05,6.05")
    assert area.boxes == ((49.9, 6.0, 50.2, 15.0),)


def test_falls_back_to_the_next_server_and_keeps_the_answer_on_disk(tmp_path):
    calls: list[str] = []

    def fetch(endpoint: str, query: str) -> bytes:
        calls.append(endpoint)
        if "first" in endpoint:
            raise urllib.error.HTTPError(endpoint, 504, "Gateway Timeout", {}, None)  # type: ignore[arg-type]
        if "second" in endpoint:
            return b'{"elements": [], "remark": "runtime error: Query timed out"}'
        return json.dumps(ANSWER).encode()

    lookup = PlaceLookup(tmp_path / "places", fetch=fetch,
                         endpoints=["https://first/api", "https://second/api", "https://third/api"])
    body = asyncio.run(lookup.lookup(AREA))
    assert json.loads(body)["elements"][0]["tags"]["name"] == "Musterdorf"
    assert calls == ["https://first/api", "https://second/api", "https://third/api"]
    # Offline later: the same route comes from the disk cache, without any request.
    offline = PlaceLookup(tmp_path / "places", fetch=fetch, endpoints=[])
    assert json.loads(asyncio.run(offline.lookup(AREA))) == json.loads(body)
    assert len(calls) == 3


def test_names_every_server_when_none_answers(tmp_path):
    def fetch(endpoint: str, query: str) -> bytes:
        if "slow" in endpoint:
            raise TimeoutError("timed out")
        if "busy" in endpoint:
            raise urllib.error.HTTPError(endpoint, 429, "Too Many Requests", {}, None)  # type: ignore[arg-type]
        return b"<html>"

    lookup = PlaceLookup(tmp_path, fetch=fetch,
                         endpoints=["https://slow/api", "https://busy/api", "https://html/api"])
    with pytest.raises(PlaceServiceUnavailable) as error:
        asyncio.run(lookup.lookup(AREA))
    message = str(error.value)
    assert "slow: Zeitüberschreitung" in message
    assert "busy: HTTP 429" in message
    assert "html: ungültige Antwort" in message
    assert not list(tmp_path.glob("*.json"))


def test_identifies_itself():
    assert user_agent().startswith("RouteRide/")


def test_api_answers_places_and_reports_failures(tmp_path):
    app = create_app(library_path=tmp_path / "routes.sqlite3")
    with TestClient(app) as client:
        failed = client.get("/api/v1/places", params=PARAMS)
        assert failed.status_code == 503
        assert failed.json()["detail"]["code"] == "place_service_unavailable"
        assert "kein Ortsdienst" in failed.json()["detail"]["message"]
        invalid = client.get("/api/v1/places", params={"boxes": "x", "centre": "50.05,8.25"})
        assert invalid.status_code == 422
        app.state.places.fetch = lambda endpoint, query: json.dumps(ANSWER).encode()
        app.state.places._endpoints = ("https://example.invalid/api",)
        ok = client.get("/api/v1/places", params=PARAMS)
        assert ok.status_code == 200
        assert ok.json()["elements"][1]["tags"]["ISO3166-1"] == "DE"
        assert (tmp_path / "places").is_dir()
        trace = app.state.diagnostic_trace.snapshot()["events"]
        events = [e for e in trace if e["event"] == "place_lookup"]
        assert [e["outcome"] for e in events] == ["ok"]
        # The log names server and outcome, never coordinates.
        assert all("50.0" not in json.dumps(e) and "8.1" not in json.dumps(e) for e in events)
