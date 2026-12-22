"""Place names for the place-name signs over the backend (#194, ADR 0050). No network."""

import asyncio
import json
import os
import threading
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
from routeride.diagnostic_trace import DiagnosticTrace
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


OTHER_AREA = PlaceArea.parse("51.9,9.1,52.2,9.4", "52.05,9.25")


def test_cached_route_does_not_wait_for_a_slow_lookup_of_another_route(tmp_path):
    # #210: a slow server for one route must not block a cache hit for another route.
    release = threading.Event()
    calls: list[str] = []

    def fetch(endpoint: str, query: str) -> bytes:
        calls.append(query)
        if "51.9" in query:
            assert release.wait(5)
        return json.dumps(ANSWER).encode()

    lookup = PlaceLookup(tmp_path, fetch=fetch, endpoints=["https://only/api"])

    async def scenario() -> None:
        await lookup.lookup(AREA)  # fills the cache for AREA
        slow = asyncio.create_task(lookup.lookup(OTHER_AREA))
        while len(calls) < 2:
            await asyncio.sleep(0.01)
        cached = await asyncio.wait_for(lookup.lookup(AREA), timeout=1)
        assert json.loads(cached)["elements"][0]["tags"]["name"] == "Musterdorf"
        assert not slow.done()
        release.set()
        await slow

    asyncio.run(scenario())
    assert len(calls) == 2
    assert lookup._locks == {}


def test_parallel_requests_for_the_same_route_ask_the_server_once(tmp_path):
    release = threading.Event()
    calls: list[str] = []

    def fetch(endpoint: str, query: str) -> bytes:
        calls.append(endpoint)
        assert release.wait(5)
        return json.dumps(ANSWER).encode()

    lookup = PlaceLookup(tmp_path, fetch=fetch, endpoints=["https://only/api"])

    async def scenario() -> list[bytes]:
        tasks = [asyncio.create_task(lookup.lookup(AREA)) for _ in range(3)]
        while not calls:
            await asyncio.sleep(0.01)
        release.set()
        return await asyncio.gather(*tasks)

    bodies = asyncio.run(scenario())
    assert calls == ["https://only/api"]
    assert len({body for body in bodies}) == 1
    assert lookup._locks == {}


def test_lock_is_released_after_a_failed_lookup(tmp_path):
    def fetch(endpoint: str, query: str) -> bytes:
        raise TimeoutError("timed out")

    lookup = PlaceLookup(tmp_path, fetch=fetch, endpoints=["https://slow/api"])
    for _ in range(2):
        with pytest.raises(PlaceServiceUnavailable):
            asyncio.run(lookup.lookup(AREA))
    assert lookup._locks == {}


def test_cache_hit_renews_the_modification_time(tmp_path):
    lookup = PlaceLookup(tmp_path, fetch=lambda e, q: json.dumps(ANSWER).encode(),
                         endpoints=["https://only/api"])
    asyncio.run(lookup.lookup(AREA))
    (cached,) = tmp_path.glob("*.json")
    os.utime(cached, (1_000_000, 1_000_000))
    asyncio.run(lookup.lookup(AREA))
    assert cached.stat().st_mtime > 1_000_000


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


def test_default_servers_are_in_the_eu_only(monkeypatch):
    # #210: maps.mail.ru left the default list by user decision.
    from routeride.application.places import DEFAULT_ENDPOINTS, ENDPOINTS_ENV, configured_endpoints

    monkeypatch.delenv(ENDPOINTS_ENV, raising=False)
    assert configured_endpoints() == DEFAULT_ENDPOINTS
    assert not any("mail.ru" in url for url in DEFAULT_ENDPOINTS)
    assert [url.split("/")[2] for url in DEFAULT_ENDPOINTS] == [
        "overpass-api.de", "overpass.private.coffee"]


def test_place_sign_events_go_to_the_log_without_names_or_coordinates(tmp_path):
    """#219: what the frontend did with the place data stands in the log file."""
    app = create_app(library_path=tmp_path / "routes.sqlite3")
    with TestClient(app) as client:
        reports = [
            {"event": "data", "places": 7, "entries": 3, "entries_m": [420, 2310, 5980],
             "country": "DE", "position_m": 0},
            {"event": "shown", "entry_m": 420, "position_m": 431},
            {"event": "missed", "entry_m": 2310, "position_m": 2900, "from_m": 2290,
             "reason": "jump"},
            {"event": "data_failed",
             "message": "Ortsdienst nicht erreichbar (overpass-api.de: HTTP 504)."},
        ]
        for report in reports:
            assert client.post("/api/v1/places/events", json=report).status_code == 204
    events = [e for e in app.state.diagnostic_trace.snapshot()["events"]
              if e["event"].startswith("place_sign_")]
    assert [e["event"] for e in events] == [
        "place_sign_data", "place_sign_shown", "place_sign_missed", "place_sign_data_failed"]
    first = events[0]
    assert (first["places"], first["entries"], first["entries_m"], first["country"]) == (
        7, 3, "420,2310,5980", "DE")
    assert (events[2]["reason"], events[2]["from_m"], events[2]["entry_m"]) == ("jump", 2290, 2310)
    assert "HTTP 504" in events[3]["message"]
    # Absent optional fields are not written as null.
    assert "reason" not in events[1]


@pytest.mark.parametrize("report", [
    {"event": "unknown"},
    {"event": "shown", "entry_m": 420},
    {"event": "missed", "entry_m": 420, "position_m": 500},
    {"event": "missed", "entry_m": 420, "position_m": 500, "reason": "guess"},
    {"event": "data", "places": 1, "entries": 1, "entries_m": [-5]},
    {"event": "data", "places": 1, "entries": 1, "entries_m": list(range(201))},
    {"event": "data", "places": 1, "entries": 1, "entries_m": [1], "country": "Deutschland"},
    {"event": "data_failed", "message": "x" * 301},
    {"event": "shown", "entry_m": 420, "position_m": 431, "latitude_deg": 50.1},
    {"event": "shown", "entry_m": 420, "position_m": 431, "name": "Musterdorf"},
])
def test_place_sign_events_reject_incomplete_or_unknown_reports(tmp_path, report):
    app = create_app(library_path=tmp_path / "routes.sqlite3")
    with TestClient(app) as client:
        assert client.post("/api/v1/places/events", json=report).status_code == 422
    assert not [e for e in app.state.diagnostic_trace.snapshot()["events"]
                if e["event"].startswith("place_sign_")]


SIGNPOST_ANSWER = {"elements": [
    {"type": "way", "id": 1,
     "tags": {"highway": "secondary", "destination:forward": "Mainz;Wiesbaden"},
     "geometry": [{"lat": 50.1, "lon": 8.2}, {"lat": 50.101, "lon": 8.2}]},
]}


def test_signpost_query_asks_for_roads_with_destinations_in_the_same_boxes_only():
    """ADR 0055: road signposts come from destination tags of the way after a junction."""
    query = AREA.signpost_query()
    assert 'way["highway"]["destination"](49.9,8.1,50.2,8.4);' in query
    assert 'way["highway"]["destination:forward"](49.9,8.1,50.2,8.4);' in query
    assert 'way["highway"]["destination:backward"](49.9,8.1,50.2,8.4);' in query
    assert query.endswith("out tags geom;")
    # No place lookup and no country lookup: only the coarse boxes travel.
    assert "place" not in query and "is_in" not in query
    assert AREA.query_for("places") == AREA.query()
    assert AREA.query_for("signposts") == query


def test_signposts_and_places_have_their_own_cache_and_log_kind(tmp_path):
    trace = DiagnosticTrace()
    answers = {"signposts": SIGNPOST_ANSWER, "places": ANSWER}
    asked: list[str] = []

    def fetch(endpoint: str, query: str) -> bytes:
        kind = "signposts" if "destination" in query else "places"
        asked.append(kind)
        return json.dumps(answers[kind]).encode()

    lookup = PlaceLookup(tmp_path / "places", trace=trace, fetch=fetch,
                         endpoints=["https://one/api"])
    signposts = json.loads(asyncio.run(lookup.lookup(AREA, "signposts")))
    places = json.loads(asyncio.run(lookup.lookup(AREA)))
    assert signposts["elements"][0]["tags"]["destination:forward"] == "Mainz;Wiesbaden"
    assert places["elements"][0]["tags"]["name"] == "Musterdorf"
    assert asyncio.run(lookup.lookup(AREA, "signposts")) == json.dumps(
        SIGNPOST_ANSWER, separators=(",", ":")).encode()
    assert asked == ["signposts", "places"]
    assert len(list((tmp_path / "places").glob("*.json"))) == 2
    kinds = [(e["kind"], e["outcome"]) for e in trace.snapshot()["events"]
             if e["event"] == "place_lookup"]
    assert kinds == [("signposts", "ok"), ("places", "ok"), ("signposts", "Zwischenspeicher")]


def test_api_answers_signposts_and_reports_failures(tmp_path):
    app = create_app(library_path=tmp_path / "routes.sqlite3")
    with TestClient(app) as client:
        failed = client.get("/api/v1/signposts", params=PARAMS)
        assert failed.status_code == 503
        assert failed.json()["detail"]["code"] == "place_service_unavailable"
        assert "kein Ortsdienst" in failed.json()["detail"]["message"]
        invalid = client.get("/api/v1/signposts", params={"boxes": "x", "centre": "50.05,8.25"})
        assert invalid.status_code == 422
        app.state.places.fetch = lambda endpoint, query: json.dumps(SIGNPOST_ANSWER).encode()
        app.state.places._endpoints = ("https://example.invalid/api",)
        ok = client.get("/api/v1/signposts", params=PARAMS)
        assert ok.status_code == 200
        assert ok.json()["elements"][0]["tags"]["highway"] == "secondary"


def test_signpost_events_have_their_own_names_without_destinations(tmp_path):
    app = create_app(library_path=tmp_path / "routes.sqlite3")
    with TestClient(app) as client:
        for report in [
            {"event": "data", "kind": "signpost", "places": 12, "entries": 2,
             "entries_m": [880, 4120]},
            {"event": "shown", "kind": "signpost", "entry_m": 880, "position_m": 884},
            {"event": "missed", "kind": "signpost", "entry_m": 4120, "position_m": 4500,
             "from_m": 4100, "reason": "jump"},
        ]:
            assert client.post("/api/v1/places/events", json=report).status_code == 204
        assert client.post("/api/v1/places/events",
                           json={"event": "shown", "kind": "road", "entry_m": 1,
                                 "position_m": 1}).status_code == 422
    events = [e for e in app.state.diagnostic_trace.snapshot()["events"]
              if e["event"].startswith(("signpost_", "place_sign_"))]
    assert [e["event"] for e in events] == ["signpost_data", "signpost_shown", "signpost_missed"]
    assert all("kind" not in e for e in events)
