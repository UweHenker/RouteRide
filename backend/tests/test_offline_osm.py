"""Offline OpenStreetMap data for place-name signs and signposts (#225, ADR 0056). No network."""

import asyncio
import importlib.util
import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from routeride.application.offline_osm import OfflineOsm, OfflineOsmUnavailable, open_offline_osm
from routeride.application.places import PlaceArea, PlaceLookup
from routeride.domain.offline_osm import (
    FORMAT_VERSION,
    box_cells,
    cell_position,
    convert_feature,
    fill_holes,
    neighbours,
    point_cell,
)
from routeride.main import create_app

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "build_offline_osm", ROOT / "scripts/osm/build_offline_osm.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

AREA = PlaceArea.parse("50.0,8.2,50.1,8.3", "50.05,8.25")


def feature(uid, geometry, **tags):
    return {"type": "Feature", "id": uid, "geometry": geometry, "properties": tags}


def point(lat, lon):
    return {"type": "Point", "coordinates": [lon, lat]}


def line(*points):
    return {"type": "LineString", "coordinates": [[lon, lat] for lat, lon in points]}


VILLAGE = feature("n1", point(50.05, 8.25), place="village", name="Musterdorf", population="900")
HAMLET = feature("w10", line((50.06, 8.26), (50.06, 8.27), (50.07, 8.27), (50.06, 8.26)),
                 place="hamlet", name="Weiler")
ROAD = feature("w11", line((50.051, 8.251), (50.052, 8.252)), highway="primary",
               **{"destination:forward": "Ostdorf", "destination:ref:forward": "L 3",
                  "surface": "asphalt"})
FRENCH = feature("n2", point(48.85, 2.35), place="city", name="Paris")


def build(tmp_path, countries):
    path = tmp_path / "osm.sqlite3"
    builder.write_database(path, countries, "2026-12-22")
    return path


def test_cells_are_the_grid_of_the_place_boxes():
    assert box_cells(50.0, 8.2, 50.1, 8.3) == {point_cell(50.05, 8.25)}
    assert len(box_cells(49.9, 8.1, 50.2, 8.4)) == 9
    assert point_cell(50.0, 8.2) in box_cells(50.0, 8.2, 50.1, 8.3)
    assert point_cell(-33.95, -70.65) in box_cells(-34.0, -70.7, -33.9, -70.6)
    assert cell_position(point_cell(50.05, 8.25)) == (500, 82)


def test_converts_places_and_destination_roads_like_overpass():
    village = convert_feature(VILLAGE)
    assert village.element == {"type": "node", "id": 1, "lat": 50.05, "lon": 8.25,
                               "tags": {"place": "village", "name": "Musterdorf"}}
    assert village.covers == point_cell(50.05, 8.25)
    hamlet = convert_feature(HAMLET)
    assert hamlet.element["geometry"][0] == hamlet.element["geometry"][-1]
    assert hamlet.covers is None
    road = convert_feature(ROAD)
    assert road.kind == "signposts"
    assert road.element["tags"] == {"highway": "primary", "destination:forward": "Ostdorf",
                                    "destination:ref:forward": "L 3"}


@pytest.mark.parametrize("bad", [
    feature("r5", point(50, 8), place="village", name="Relation"),
    feature("n3", point(50, 8), place="locality", name="Flur"),
    feature("n4", point(50, 8), place="village"),
    feature("w5", line((50, 8), (50.1, 8.1)), place="hamlet", name="Offen"),
    feature("w6", line((50, 8), (50.1, 8.1)), highway="primary"),
    feature("w7", line((50, 8), (50.1, 8.1)), destination="Ohne Straße"),
    feature("n8", point(95, 8), place="village", name="Ungültig"),
    feature("a20", line((50, 8), (50.1, 8.1)), highway="primary", destination="Fläche"),
    {"type": "Feature", "id": "n9"},
])
def test_skips_everything_else(bad):
    assert convert_feature(bad) is None


def test_fills_enclosed_cells_without_places_but_not_the_border():
    centre = point_cell(50.05, 8.25)
    ring = set(neighbours(centre))
    assert centre in fill_holes(ring)
    # A straight border: the cells beyond have only three covered neighbours.
    west = {point_cell(50.05 + 0.1 * r, 8.25) for r in range(-3, 4)}
    assert fill_holes(west) == west


def test_offline_answer_has_the_overpass_form(tmp_path):
    path = build(tmp_path, [("DE", [VILLAGE, HAMLET, ROAD]), ("FR", [FRENCH])])
    offline = OfflineOsm(path)
    assert offline.info.source_date == "2026-12-22" and offline.info.countries == "DE,FR"
    assert offline.covers(AREA)
    assert not offline.covers(PlaceArea.parse("40.0,8.2,40.1,8.3", "40.05,8.25"))
    places = json.loads(offline.answer(AREA, "places"))
    assert {e.get("id") for e in places["elements"] if e["type"] != "area"} == {1, 10}
    assert {"type": "area", "id": 0, "tags": {"ISO3166-1": "DE"}} in places["elements"]
    assert places["routeride_source"]["kind"] == "offline"
    assert "ODbL" in places["routeride_source"]["license"]
    signposts = json.loads(offline.answer(AREA, "signposts"))
    assert [e["id"] for e in signposts["elements"]] == [11]
    paris = PlaceArea.parse("48.8,2.3,48.9,2.4", "48.85,2.35")
    assert json.loads(offline.answer(paris, "places"))["elements"][-1]["tags"]["ISO3166-1"] == "FR"


def test_a_route_partly_outside_is_not_covered(tmp_path):
    offline = OfflineOsm(build(tmp_path, [("DE", [VILLAGE])]))
    assert offline.covers(PlaceArea.parse("50.0,8.2,50.1,8.3", "50.05,8.25"))
    assert not offline.covers(PlaceArea.parse("50.0,8.2,50.1,8.3;50.0,9.2,50.1,9.3", "50.05,8.25"))


def test_refuses_missing_broken_and_other_format_files(tmp_path):
    assert open_offline_osm(None) == (None, None)
    missing, reason = open_offline_osm(tmp_path / "missing.sqlite3")
    assert missing is None and "fehlen" in reason
    broken = tmp_path / "broken.sqlite3"
    broken.write_bytes(b"not a database")
    with pytest.raises(OfflineOsmUnavailable):
        OfflineOsm(broken)
    path = build(tmp_path, [("DE", [VILLAGE])])
    with sqlite3.connect(path) as db:
        db.execute("UPDATE meta SET value = ? WHERE key = 'format_version'",
                   (str(FORMAT_VERSION + 1),))
    with pytest.raises(OfflineOsmUnavailable, match="Format"):
        OfflineOsm(path)


def test_lookup_answers_covered_routes_offline_without_any_request(tmp_path):
    fetch = Mock(side_effect=AssertionError("no request expected"))
    events = []
    trace = Mock(record=lambda event, **details: events.append((event, details)))
    offline = OfflineOsm(build(tmp_path, [("DE", [VILLAGE, ROAD])]))
    lookup = PlaceLookup(tmp_path / "cache", fetch=fetch, endpoints=["https://only/api"],
                         offline=offline, trace=trace)
    body = json.loads(asyncio.run(lookup.lookup(AREA, "signposts")))
    assert body["elements"][0]["tags"]["destination:forward"] == "Ostdorf"
    fetch.assert_not_called()
    assert events[-1][0] == "place_lookup" and events[-1][1]["outcome"] == "offline"
    assert "50.0" not in json.dumps(events)  # no coordinates in the log


def test_lookup_asks_the_servers_outside_the_data_and_after_a_read_error(tmp_path):
    answer = json.dumps({"elements": []}).encode()
    fetch = Mock(return_value=answer)
    offline = OfflineOsm(build(tmp_path, [("DE", [VILLAGE])]))
    events = []
    trace = Mock(record=lambda event, **details: events.append((event, details)))
    lookup = PlaceLookup(tmp_path / "cache", fetch=fetch, endpoints=["https://only/api"],
                         offline=offline, trace=trace)
    outside = PlaceArea.parse("40.0,8.2,40.1,8.3", "40.05,8.25")
    asyncio.run(lookup.lookup(outside))
    assert fetch.call_count == 1
    offline.path.unlink()  # the file vanished after the start
    asyncio.run(lookup.lookup(AREA))
    assert fetch.call_count == 2
    assert ("offline_failed", "OfflineOsmUnavailable") in {
        (d.get("outcome"), d.get("error")) for e, d in events}


def test_app_uses_the_installed_file_and_logs_its_state(tmp_path):
    path = build(tmp_path, [("DE", [VILLAGE, ROAD])])
    app = create_app(library_path=tmp_path / "routes.sqlite3", osm_data=path)
    with TestClient(app) as client:
        response = client.get("/api/v1/signposts", params={"boxes": "50.0,8.2,50.1,8.3",
                                                            "centre": "50.05,8.25"})
        assert response.status_code == 200
        assert response.json()["routeride_source"]["date"] == "2026-12-22"
        events = [e for e in app.state.diagnostic_trace.snapshot()["events"]
                  if e["event"] == "offline_osm"]
        assert events[0]["outcome"] == "loaded" and events[0]["countries"] == "DE"
    missing = create_app(library_path=tmp_path / "routes2.sqlite3",
                         osm_data=tmp_path / "none.sqlite3")
    events = [e for e in missing.state.diagnostic_trace.snapshot()["events"]
              if e["event"] == "offline_osm"]
    assert events[0]["outcome"] == "unavailable"
    assert create_app(library_path=tmp_path / "routes3.sqlite3").state.places.offline is None


def test_build_script_arguments(tmp_path):
    with pytest.raises(SystemExit):
        builder.main(["--extract", "germany.pbf", "--output", str(tmp_path / "x"),
                      "--source-date", "2026-12-22"])
    with pytest.raises(SystemExit):
        builder.main(["--extract", f"DE={tmp_path / 'missing.pbf'}",
                      "--output", str(tmp_path / "x"), "--source-date", "2026-12-22"])
    with pytest.raises(SystemExit):
        builder.main(["--extract", f"DE={tmp_path / 'missing.pbf'}",
                      "--output", str(tmp_path / "x"), "--source-date", "22.12.2026"])


@pytest.mark.skipif(shutil.which("osmium") is None, reason="osmium-tool nicht installiert")
def test_build_script_end_to_end_with_osmium(tmp_path):
    osm = tmp_path / "tiny.osm"
    osm.write_text("""<?xml version='1.0' encoding='UTF-8'?>
<osm version="0.6" generator="test">
  <node id="1" lat="50.05" lon="8.25" version="1">
    <tag k="place" v="village"/><tag k="name" v="Musterdorf"/></node>
  <node id="6" lat="50.051" lon="8.251" version="1"/>
  <node id="7" lat="50.052" lon="8.252" version="1"/>
  <node id="8" lat="50.053" lon="8.253" version="1"><tag k="amenity" v="bench"/></node>
  <way id="11" version="1"><nd ref="6"/><nd ref="7"/>
    <tag k="highway" v="primary"/><tag k="destination" v="Ostdorf"/></way>
  <way id="12" version="1"><nd ref="6"/><nd ref="7"/><tag k="highway" v="residential"/></way>
</osm>""", encoding="utf-8")
    pbf = tmp_path / "tiny.osm.pbf"
    subprocess.run(["osmium", "cat", str(osm), "-o", str(pbf)], check=True)
    output = tmp_path / "routeride-osm.sqlite3"
    assert builder.main(["--extract", f"DE={pbf}", "--output", str(output),
                         "--source-date", "2026-12-22"]) == 0
    offline = OfflineOsm(output)
    assert [e["tags"].get("name") for e in json.loads(offline.answer(AREA, "places"))["elements"]
            if e["type"] == "node"] == ["Musterdorf"]
    assert [e["id"] for e in json.loads(offline.answer(AREA, "signposts"))["elements"]] == [11]


def test_desktop_start_passes_the_installed_file(monkeypatch, tmp_path):
    launcher_spec = importlib.util.spec_from_file_location(
        "desktop_start_osm", ROOT / "scripts/start.py")
    launcher = importlib.util.module_from_spec(launcher_spec)
    launcher_spec.loader.exec_module(launcher)
    for name in ("check_port", "ensure_frontend", "wait_ready"):
        monkeypatch.setattr(launcher, name, Mock())
    process = Mock(**{"wait.return_value": 0, "poll.return_value": 0})
    spawn = Mock(return_value=process)
    monkeypatch.setattr(launcher.subprocess, "Popen", spawn)
    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    assert launcher.main(["--no-browser"]) == 0
    assert "--osm-data" not in spawn.call_args.args[0]
    (tmp_path / "osm").mkdir()
    (tmp_path / "osm/routeride-osm.sqlite3").write_bytes(b"")
    assert launcher.main(["--no-browser"]) == 0
    command = spawn.call_args.args[0]
    assert command[command.index("--osm-data") + 1] == str(tmp_path / "osm/routeride-osm.sqlite3")
    assert sys.executable
