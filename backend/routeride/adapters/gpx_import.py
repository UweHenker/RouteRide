"""Bounded, entity-free GPX 1.1 track import; no filesystem or network access."""

from datetime import UTC, datetime
from io import BytesIO
from math import isfinite
from xml.etree.ElementTree import Element, ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import iterparse

from routeride.domain.routes import (
    ImportedRoute,
    ImportWarning,
    RoutePoint,
    RouteSegment,
    RouteTrack,
)

MAX_GPX_BYTES = 20 * 1024 * 1024
MAX_POINTS = 200_000
MAX_ELEMENTS = 1_000_000
MAX_DEPTH = 64
NS = "{http://www.topografix.com/GPX/1/1}"
ROOT = NS + "gpx"
TRACK = NS + "trk"
SEGMENT = NS + "trkseg"
POINT = NS + "trkpt"


class GPXImportError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _number(text: str | None, field: str) -> float:
    try:
        value = float(text) if text is not None else float("nan")
    except ValueError:
        value = float("nan")
    if not isfinite(value):
        raise GPXImportError("invalid_point", f"{field} fehlt oder ist keine endliche Zahl.")
    return value


def _point(element: Element) -> RoutePoint:
    latitude = _number(element.get("lat"), "Breitengrad")
    longitude = _number(element.get("lon"), "Längengrad")
    if not -90 <= latitude <= 90 or not -180 <= longitude < 180:
        raise GPXImportError("invalid_point", "Koordinaten liegen außerhalb des GPX-Bereichs.")
    elevations = element.findall(NS + "ele")
    times = element.findall(NS + "time")
    if len(elevations) > 1 or len(times) > 1:
        raise GPXImportError("invalid_point", "Höhe oder Zeitstempel ist mehrfach vorhanden.")
    elevation = _number(elevations[0].text, "Höhe") if elevations else None
    if elevation is not None and not -12_000 <= elevation <= 10_000:
        raise GPXImportError("invalid_point", "Höhe liegt außerhalb des Plausibilitätsbereichs.")
    timestamp = None
    if times:
        try:
            text = (times[0].text or "").strip()
            timestamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if timestamp.tzinfo is None:
                raise ValueError("timezone missing")
            timestamp = timestamp.astimezone(UTC)
        except (ValueError, OverflowError) as error:
            raise GPXImportError(
                "invalid_time", "Ein Zeitstempel ist ungültig oder enthält keine Zeitzone."
            ) from error
    return RoutePoint(latitude, longitude, elevation, timestamp)


def parse_gpx(payload: bytes, *, max_bytes: int = MAX_GPX_BYTES) -> ImportedRoute:
    if len(payload) > max_bytes:
        raise GPXImportError("file_too_large", "Die GPX-Datei überschreitet das Größenlimit.")
    if not payload:
        raise GPXImportError("invalid_xml", "Die GPX-Datei ist leer.")
    path: list[str] = []
    tracks: list[RouteTrack] = []
    segments: list[RouteSegment] = []
    points: list[RoutePoint] = []
    track_name: str | None = None
    metadata_name: str | None = None
    point_count = missing_elevations = element_count = 0
    try:
        events = iterparse(
            BytesIO(payload),
            events=("start", "end"),
            forbid_dtd=True,
            forbid_entities=True,
            forbid_external=True,
        )
        for event, element in events:
            if event == "start":
                path.append(element.tag)
                element_count += 1
                if len(path) > MAX_DEPTH or element_count > MAX_ELEMENTS:
                    raise GPXImportError("resource_limit", "Die GPX-Struktur ist zu umfangreich.")
                if len(path) == 1 and (
                    element.tag != ROOT
                    or element.get("version") != "1.1"
                    or element.get("creator") is None
                ):
                    raise GPXImportError(
                        "unsupported_gpx",
                        "Erwartet wird GPX 1.1 mit Namespace und creator-Attribut.",
                    )
                if path == [ROOT, TRACK]:
                    segments = []
                    track_name = None
                elif path == [ROOT, TRACK, SEGMENT]:
                    points = []
                continue

            if path == [ROOT, NS + "metadata", NS + "name"]:
                metadata_name = (element.text or "").strip() or None
            elif path == [ROOT, TRACK, NS + "name"]:
                track_name = (element.text or "").strip() or None
            elif path == [ROOT, TRACK, SEGMENT, POINT]:
                point_count += 1
                if point_count > MAX_POINTS:
                    raise GPXImportError("resource_limit", "Die GPX-Datei enthält zu viele Punkte.")
                point = _point(element)
                points.append(point)
                missing_elevations += point.elevation_m is None
                element.clear()
            elif path == [ROOT, TRACK, SEGMENT]:
                segments.append(RouteSegment(tuple(points)))
                element.clear()
            elif path == [ROOT, TRACK]:
                tracks.append(RouteTrack(track_name, tuple(segments)))
                element.clear()
            elif len(path) == 2:
                element.clear()
            path.pop()
    except DefusedXmlException as error:
        raise GPXImportError(
            "unsafe_xml", "DTD, Entities und externe XML-Referenzen sind nicht erlaubt."
        ) from error
    except GPXImportError:
        raise
    except (ParseError, UnicodeError, LookupError, ValueError) as error:
        raise GPXImportError("invalid_xml", "Die GPX-Datei enthält ungültiges XML.") from error

    if not tracks:
        raise GPXImportError("no_tracks", "Die Datei enthält keine GPX-Tracks.")
    if not any(len(segment.points) >= 2 for track in tracks for segment in track.segments):
        raise GPXImportError(
            "empty_track", "Kein nutzbares Tracksegment mit mindestens zwei Punkten gefunden."
        )
    warnings: list[ImportWarning] = []
    if missing_elevations:
        warnings.append(
            ImportWarning(
                "missing_elevation",
                "Höhen fehlen; sie bleiben unbekannt und werden nicht ergänzt.",
                missing_elevations,
            )
        )
    short_segments = sum(len(segment.points) < 2 for track in tracks for segment in track.segments)
    if short_segments:
        warnings.append(
            ImportWarning(
                "short_segments",
                "Leere/einzelne Segmente bleiben getrennt erhalten.",
                short_segments,
            )
        )
    empty_tracks = sum(not any(segment.points for segment in track.segments) for track in tracks)
    if empty_tracks:
        warnings.append(
            ImportWarning("empty_tracks", "Leere Tracks bleiben erhalten.", empty_tracks)
        )
    name = metadata_name or next((track.name for track in tracks if track.name), "GPX-Strecke")
    return ImportedRoute(name, tuple(tracks), tuple(warnings))
