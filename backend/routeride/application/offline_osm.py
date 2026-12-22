"""Read the installed offline OpenStreetMap file (#225, ADR 0056).

The MSI ships one SQLite file with named places and roads with destination tags for Germany and
France. A route whose 0.1° cells are all covered is answered from this file, in the element form of
an Overpass answer; nothing leaves the PC. Other routes still ask the public Overpass servers.
"""

import json
import sqlite3
import zlib
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from routeride.domain.offline_osm import FORMAT_VERSION, ElementKind, answer, box_cells, point_cell

if TYPE_CHECKING:
    from routeride.application.places import PlaceArea

# SQLite allows at most 999 variables per statement in older builds.
CHUNK = 500


class OfflineOsmUnavailable(RuntimeError):
    """The file is missing, unreadable or of another format version."""


@dataclass(frozen=True)
class OfflineOsmInfo:
    source_date: str
    countries: str
    license: str


class OfflineOsm:
    def __init__(self, path: Path) -> None:
        self.path = path
        try:
            with closing(self._connect()) as db:
                meta = dict(db.execute("SELECT key, value FROM meta").fetchall())
                covered = db.execute("SELECT cell, country, places FROM coverage").fetchall()
        except sqlite3.Error as error:
            raise OfflineOsmUnavailable(f"Offline-Kartendaten nicht lesbar ({error})") from error
        if meta.get("format_version") != str(FORMAT_VERSION):
            raise OfflineOsmUnavailable(
                f"Offline-Kartendaten haben Format {meta.get('format_version')!r}, "
                f"erwartet {FORMAT_VERSION}.")
        self.info = OfflineOsmInfo(meta.get("source_date", ""), meta.get("countries", ""),
                                   meta.get("license", ""))
        # Per covered cell the country with most places there (for the national sign style).
        self._coverage: dict[int, tuple[str, int]] = {}
        for cell, country, places in covered:
            if cell not in self._coverage or places > self._coverage[cell][1]:
                self._coverage[cell] = (country, places)

    def _connect(self) -> sqlite3.Connection:
        if not self.path.is_file():
            raise OfflineOsmUnavailable(f"Offline-Kartendaten fehlen: {self.path.name}")
        return sqlite3.connect(f"file:{self.path.as_posix()}?mode=ro", uri=True)

    @staticmethod
    def cells(area: "PlaceArea") -> set[int]:
        cells: set[int] = set()
        for box in area.boxes:
            cells |= box_cells(*box)
        return cells

    def covers(self, area: "PlaceArea") -> bool:
        cells = self.cells(area)
        return bool(cells) and all(cell in self._coverage for cell in cells)

    def country(self, area: "PlaceArea") -> str | None:
        found = self._coverage.get(point_cell(*area.centre))
        return found[0] if found else None

    def answer(self, area: "PlaceArea", kind: ElementKind) -> bytes:
        """The elements of `kind` in the area as an Overpass-like JSON answer (blocking: run in a
        thread)."""
        cells = sorted(self.cells(area))
        elements: dict[tuple[str, int], dict[str, Any]] = {}
        with closing(self._connect()) as db:
            for start in range(0, len(cells), CHUNK):
                chunk = cells[start:start + CHUNK]
                marks = ",".join("?" * len(chunk))
                rows = db.execute(
                    f"SELECT body FROM cells WHERE kind = ? AND cell IN ({marks})",
                    (kind, *chunk)).fetchall()
                for (body,) in rows:
                    # A way crossing cells is stored in each of them; it is sent once.
                    for element in json.loads(zlib.decompress(body)):
                        elements.setdefault((element["type"], element["id"]), element)
        country = self.country(area) if kind == "places" else None
        body = answer(elements.values(), country)
        # Read by the frontend for the hint below the profile (source, data date, licence).
        body["routeride_source"] = {"kind": "offline", "date": self.info.source_date,
                                    "license": self.info.license}
        return json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def open_offline_osm(path: Path | None) -> tuple[OfflineOsm | None, str | None]:
    """The offline data at `path`, or None with the reason (no path, missing, unreadable)."""
    if path is None:
        return None, None
    try:
        return OfflineOsm(path), None
    except OfflineOsmUnavailable as error:
        return None, str(error)
