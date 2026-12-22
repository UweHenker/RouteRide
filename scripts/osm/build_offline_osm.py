"""Build the offline OpenStreetMap file for place-name signs and road signposts (#225, ADR 0056).

Input: country extracts (.osm.pbf), e.g. from https://download.geofabrik.de. `osmium` keeps only
named places and roads with destination tags; this script turns them into one SQLite file indexed
by 0.1° cells. The result contains OpenStreetMap data (© OpenStreetMap contributors, ODbL 1.0).

    python scripts/osm/build_offline_osm.py --extract DE=germany-latest.osm.pbf \
        --extract FR=france-latest.osm.pbf --source-date 2026-12-22 --output routeride-osm.sqlite3

Needs osmium-tool (Linux: apt install osmium-tool) and the RouteRide backend on the Python path.
"""

import argparse
import json
import re
import sqlite3
import subprocess
import sys
import tempfile
import zlib
from collections.abc import Iterable, Iterator
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from routeride.domain.offline_osm import (  # noqa: E402
    FORMAT_VERSION,
    PLACE_KINDS,
    SIGNPOST_KEYS,
    OfflineElement,
    convert_feature,
    fill_holes,
)

COUNTRY = re.compile(r"^[A-Z]{2}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE coverage (cell INTEGER NOT NULL, country TEXT NOT NULL, places INTEGER NOT NULL,
                       PRIMARY KEY (cell, country));
-- One compressed JSON list of Overpass elements per kind and 0.1° cell (ADR 0056).
CREATE TABLE cells (kind TEXT NOT NULL, cell INTEGER NOT NULL, body BLOB NOT NULL,
                    PRIMARY KEY (kind, cell)) WITHOUT ROWID;
CREATE TEMP TABLE staging (kind TEXT NOT NULL, cell INTEGER NOT NULL, uid INTEGER NOT NULL,
                           element TEXT NOT NULL, PRIMARY KEY (kind, cell, uid)) WITHOUT ROWID;
"""


def filter_expressions() -> list[str]:
    kinds = ",".join(PLACE_KINDS)
    return [f"n/place={kinds}", f"w/place={kinds}", *(f"w/{key}" for key in SIGNPOST_KEYS)]


def export_features(extract: Path, osmium: str, work: Path) -> Iterator[dict]:
    """Named places and destination roads of one extract as GeoJSON features (via osmium)."""
    filtered = work / (extract.stem + ".filtered.osm.pbf")
    exported = work / (extract.stem + ".geojsonseq")
    subprocess.run([osmium, "tags-filter", str(extract), *filter_expressions(),
                    "-o", str(filtered), "--overwrite"], check=True)
    # Points and lines only: closed place ways come as closed LineStrings; areas would double them.
    subprocess.run([osmium, "export", str(filtered), "-f", "geojsonseq",
                    "--add-unique-id=type_id", "--geometry-types=point,linestring",
                    "-o", str(exported), "--overwrite"], check=True)
    yield from read_geojsonseq(exported)


def read_geojsonseq(path: Path) -> Iterator[dict]:
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            text = line.strip().lstrip("\x1e")
            if text:
                yield json.loads(text)


def write_database(output: Path, countries: Iterable[tuple[str, Iterable[dict]]],
                   source_date: str) -> dict[str, int]:
    """Write the SQLite file; returns counts per kind for the build log."""
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.unlink(missing_ok=True)
    counts = {"places": 0, "signposts": 0, "cells": 0}
    names: list[str] = []
    with closing(sqlite3.connect(temporary)) as db:
        db.executescript(SCHEMA)
        for country, features in countries:
            names.append(country)
            coverage: dict[int, int] = {}
            for feature in features:
                element = convert_feature(feature)
                if element is None or not stage(db, element):
                    continue
                counts[element.kind] += 1
                if element.covers is not None:
                    coverage[element.covers] = coverage.get(element.covers, 0) + 1
            covered = fill_holes(set(coverage))
            db.executemany("INSERT INTO coverage VALUES (?, ?, ?)",
                           [(cell, country, coverage.get(cell, 0)) for cell in sorted(covered)])
            counts["cells"] += len(covered)
        pack_cells(db)
        db.executemany("INSERT INTO meta VALUES (?, ?)", [
            ("format_version", str(FORMAT_VERSION)), ("source_date", source_date),
            ("countries", ",".join(names)),
            ("built_at", datetime.now(UTC).isoformat(timespec="seconds")),
            ("license", "© OpenStreetMap contributors, ODbL 1.0"),
        ])
        db.commit()
        db.execute("VACUUM")
    temporary.replace(output)
    return counts


def stage(db: sqlite3.Connection, element: OfflineElement) -> bool:
    """Keep one element per cell it touches; an object in two extracts (border) counts once."""
    text = json.dumps(element.element, separators=(",", ":"), ensure_ascii=False)
    rows = [(element.kind, cell, element.uid, text) for cell in sorted(element.cells)]
    before = db.total_changes
    db.executemany("INSERT OR IGNORE INTO staging VALUES (?, ?, ?, ?)", rows)
    return db.total_changes > before


def pack_cells(db: sqlite3.Connection) -> None:
    """One compressed list per kind and cell: similar neighbours compress far better together."""
    current: tuple[str, int] | None = None
    items: list[str] = []

    def flush() -> None:
        if current is not None:
            body = zlib.compress(("[" + ",".join(items) + "]").encode("utf-8"), 9)
            db.execute("INSERT INTO cells VALUES (?, ?, ?)", (*current, body))

    # Streamed: the staging table of two countries does not fit comfortably in memory.
    reader = db.cursor()
    for kind, cell, text in reader.execute(
            "SELECT kind, cell, element FROM staging ORDER BY kind, cell, uid"):
        if (kind, cell) != current:
            flush()
            current, items = (kind, cell), []
        items.append(text)
    flush()
    reader.close()
    db.execute("DROP TABLE staging")


def parse_extract(value: str) -> tuple[str, Path]:
    country, _, path = value.partition("=")
    if not COUNTRY.fullmatch(country) or not path:
        raise argparse.ArgumentTypeError(
            "Format: LAND=datei.osm.pbf, z. B. DE=germany-latest.osm.pbf")
    return country, Path(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline-OSM-Daten für RouteRide bauen (ADR 0056)")
    parser.add_argument("--extract", action="append", type=parse_extract, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source-date", required=True, help="Datenstand der Auszüge, JJJJ-MM-TT")
    parser.add_argument("--osmium", default="osmium")
    args = parser.parse_args(argv)
    if not DATE.fullmatch(args.source_date):
        parser.error("--source-date im Format JJJJ-MM-TT angeben.")
    for _, path in args.extract:
        if not path.is_file():
            parser.error(f"Auszug fehlt: {path}")
    with tempfile.TemporaryDirectory(prefix="routeride-osm-") as work:
        extracts = ((country, export_features(path, args.osmium, Path(work)))
                    for country, path in args.extract)
        counts = write_database(args.output, extracts, args.source_date)
    size_mb = args.output.stat().st_size / 1_000_000
    print(f"{args.output}: {counts['places']} Orte, {counts['signposts']} Wegweiser-Straßen, "
          f"{counts['cells']} Zellen, {size_mb:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
