"""Offline OpenStreetMap data for place-name signs and road signposts (#225, ADR 0056).

Pure helpers shared by the build script (scripts/osm/build_offline_osm.py) and the reader in
application/offline_osm.py: the 0.1° grid cells, the file format version and the conversion of
exported OpenStreetMap features into the element form of an Overpass answer, so the frontend reads
offline and online data the same way.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from math import floor
from typing import Any, Literal

# Version of the SQLite layout; the reader refuses other versions instead of guessing.
FORMAT_VERSION = 1
CELL_DEG = 0.1
PLACE_KINDS = ("city", "town", "village", "hamlet")
SIGNPOST_KEYS = ("destination", "destination:forward", "destination:backward")
# Tags a signpost needs (features/signposts.ts); everything else is dropped to keep the file small.
SIGNPOST_TAGS = (
    "highway", *SIGNPOST_KEYS,
    "destination:ref", "destination:ref:forward", "destination:ref:backward", "destination:symbol",
)
# ~1 m, well inside the 15-20 m tolerances of the sign matching; more digits only add size.
COORDINATE_DIGITS = 5
# A way spanning more cells than this is indexed by the cells of its points instead of its bbox.
MAX_BBOX_CELLS = 16
MAX_NAME_LENGTH = 200

ElementKind = Literal["places", "signposts"]


def cell_row(latitude_deg: float) -> int:
    return floor(latitude_deg / CELL_DEG + 1e-9)


def cell_column(longitude_deg: float) -> int:
    return floor(longitude_deg / CELL_DEG + 1e-9)


def cell_id(row: int, column: int) -> int:
    """One integer per 0.1° cell; rows -900..899, columns -1800..1799."""
    return (row + 900) * 3600 + (column + 1800)


def cell_position(cell: int) -> tuple[int, int]:
    return cell // 3600 - 900, cell % 3600 - 1800


def neighbours(cell: int) -> list[int]:
    row, column = cell_position(cell)
    return [cell_id(row + dr, column + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)
            if (dr or dc) and -900 <= row + dr < 900 and -1800 <= column + dc < 1800]


# A cell without a place of its own (forest, lake) still counts as covered when at least this many
# of its eight neighbours are; at a border the cells abroad rarely have that many.
FILL_NEIGHBOURS = 6


def fill_holes(cells: set[int]) -> set[int]:
    """Covered cells plus enclosed cells without places: a forest must not send a route online."""
    candidates = {n for cell in cells for n in neighbours(cell)} - cells
    return cells | {c for c in candidates
                     if sum(n in cells for n in neighbours(c)) >= FILL_NEIGHBOURS}


def point_cell(latitude_deg: float, longitude_deg: float) -> int:
    return cell_id(cell_row(latitude_deg), cell_column(longitude_deg))


def box_cells(south: float, west: float, north: float, east: float) -> set[int]:
    """Cells of a box whose edges lie on the 0.1° grid (the boxes of PlaceArea)."""
    rows = range(round(south / CELL_DEG), round(north / CELL_DEG))
    columns = range(round(west / CELL_DEG), round(east / CELL_DEG))
    return {cell_id(row, column) for row in rows for column in columns}


def geometry_cells(points: list[tuple[float, float]]) -> set[int]:
    rows = [cell_row(lat) for lat, _ in points]
    columns = [cell_column(lon) for _, lon in points]
    span = (max(rows) - min(rows) + 1) * (max(columns) - min(columns) + 1)
    if span <= MAX_BBOX_CELLS:
        return {cell_id(row, column) for row in range(min(rows), max(rows) + 1)
                for column in range(min(columns), max(columns) + 1)}
    return {cell_id(row, column) for row, column in zip(rows, columns, strict=True)}


def element_key(osm_type: str, number: int) -> int:
    """One integer per OpenStreetMap node or way (nodes even, ways odd)."""
    return number * 2 + (1 if osm_type == "way" else 0)


@dataclass(frozen=True)
class OfflineElement:
    kind: ElementKind
    uid: int
    element: dict[str, Any]
    cells: frozenset[int]
    # Place nodes mark a cell as covered by the country's extract.
    covers: int | None = None


def _coordinates(geometry: Mapping[str, Any]) -> list[tuple[float, float]] | None:
    kind, raw = geometry.get("type"), geometry.get("coordinates")
    if kind == "Point" and isinstance(raw, list) and len(raw) == 2:
        raw = [raw]
    elif kind != "LineString" or not isinstance(raw, list):
        return None
    points: list[tuple[float, float]] = []
    for pair in raw:
        if not (isinstance(pair, list) and len(pair) >= 2
                and all(isinstance(v, int | float) for v in pair[:2])):
            return None
        lon, lat = float(pair[0]), float(pair[1])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        points.append((round(lat, COORDINATE_DIGITS), round(lon, COORDINATE_DIGITS)))
    return points or None


def _osm_id(value: object) -> tuple[str, int] | None:
    if not isinstance(value, str) or len(value) < 2 or value[0] not in "nw":
        return None
    try:
        number = int(value[1:])
    except ValueError:
        return None
    return ("node" if value[0] == "n" else "way", number) if number > 0 else None


def convert_feature(feature: Mapping[str, Any]) -> OfflineElement | None:
    """One GeoJSON feature of `osmium export --add-unique-id=type_id` as an Overpass element.

    Place nodes and closed place ways become places; ways with a highway and a destination tag
    become signposts. Anything else (relations, areas, untagged nodes) is skipped.
    """
    parsed = _osm_id(feature.get("id"))
    tags = feature.get("properties")
    geometry = feature.get("geometry")
    if parsed is None or not isinstance(tags, Mapping) or not isinstance(geometry, Mapping):
        return None
    osm_type, number = parsed
    points = _coordinates(geometry)
    if points is None:
        return None
    name = tags.get("name")
    place = tags.get("place")
    if place in PLACE_KINDS and isinstance(name, str) and 0 < len(name.strip()) <= MAX_NAME_LENGTH:
        element_tags = {"place": place, "name": name.strip()}
        if osm_type == "node" and len(points) == 1:
            lat, lon = points[0]
            cell = point_cell(lat, lon)
            return OfflineElement("places", element_key("node", number), {
                "type": "node", "id": number, "lat": lat, "lon": lon, "tags": element_tags,
            }, frozenset({cell}), covers=cell)
        if osm_type == "way" and len(points) >= 4 and points[0] == points[-1]:
            return OfflineElement("places", element_key("way", number), {
                "type": "way", "id": number, "tags": element_tags,
                "geometry": [{"lat": lat, "lon": lon} for lat, lon in points],
            }, frozenset(geometry_cells(points)))
        return None
    if (osm_type == "way" and len(points) >= 2 and isinstance(tags.get("highway"), str)
            and any(isinstance(tags.get(key), str) for key in SIGNPOST_KEYS)):
        kept = {key: tags[key] for key in SIGNPOST_TAGS if isinstance(tags.get(key), str)}
        return OfflineElement("signposts", element_key("way", number), {
            "type": "way", "id": number, "tags": kept,
            "geometry": [{"lat": lat, "lon": lon} for lat, lon in points],
        }, frozenset(geometry_cells(points)))
    return None


def country_area(country: str) -> dict[str, Any]:
    """The `is_in` area of an Overpass place answer: only its country code is read."""
    return {"type": "area", "id": 0, "tags": {"ISO3166-1": country}}


def answer(elements: Iterable[dict[str, Any]], country: str | None) -> dict[str, Any]:
    items = list(elements)
    if country is not None:
        items.append(country_area(country))
    return {"elements": items}
