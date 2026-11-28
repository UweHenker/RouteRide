"""Bounded streaming FIT Activity/Course import into the existing route model."""

import io
import struct
from datetime import UTC, datetime
from math import isfinite

import fitdecode

from routeride.adapters.gpx_import import MAX_GPX_BYTES, MAX_POINTS, GPXImportError
from routeride.domain.routes import (
    ImportedRoute,
    ImportWarning,
    RoutePoint,
    RouteSegment,
    RouteTrack,
)

MAX_FIT_FRAMES = 400_000
SEMICIRCLES_PER_DEGREE = 2**31 / 180


def _native(message: fitdecode.FitDataMessage, name: str):
    fields = [
        f
        for f in message.fields
        if f.field_def is not None and not f.field_def.is_dev and f.name == name
    ]
    # fitdecode expands compressed timestamps and native altitude components.
    # Explicit native values take precedence over derived components.
    if not fields and name in {"timestamp", "enhanced_altitude"}:
        fields = [f for f in message.fields if f.field_def is None and f.name == name]
    if len(fields) > 1:
        raise GPXImportError("invalid_fit", "Die FIT-Datei enthält mehrdeutige Felder.")
    return fields[0].value if fields else None


def _number(value, minimum: float, maximum: float) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (float, int))
        or not isfinite(value)
        or not minimum <= value <= maximum
    ):
        raise GPXImportError("invalid_point", "Die FIT-Datei enthält unplausible Streckenwerte.")
    return float(value)


def parse_fit(payload: bytes, *, max_bytes: int = MAX_GPX_BYTES) -> ImportedRoute:
    if len(payload) > max_bytes:
        raise GPXImportError("file_too_large", "Die FIT-Datei überschreitet das Größenlimit.")
    if (
        len(payload) < 14
        or payload[0] not in {12, 14}
        or payload[8:12] != b".FIT"
        or len(payload) != payload[0] + struct.unpack_from("<I", payload, 4)[0] + 2
    ):
        raise GPXImportError(
            "invalid_fit", "Ungültige FIT-Datei; erwartet wird eine einzelne vollständige Datei."
        )
    segments: list[RouteSegment] = []
    points: list[RoutePoint] = []
    count = gaps = missing_heights = relative_times = 0
    file_type = None
    name = None

    def split() -> None:
        if points:
            segments.append(RouteSegment(tuple(points)))
            points.clear()

    try:
        with fitdecode.FitReader(
            io.BytesIO(payload),
            check_crc=fitdecode.CrcCheck.RAISE,
            error_handling=fitdecode.ErrorHandling.RAISE,
        ) as reader:
            for frame_count, frame in enumerate(reader, 1):
                if frame_count > MAX_FIT_FRAMES:
                    raise GPXImportError("resource_limit", "Die FIT-Struktur ist zu umfangreich.")
                if not isinstance(frame, fitdecode.FitDataMessage):
                    continue
                if frame.name == "file_id":
                    if file_type is not None:
                        raise GPXImportError("invalid_fit", "Mehrere FIT-Dateikennungen gefunden.")
                    file_type = _native(frame, "type")
                    if file_type not in {"activity", "course"}:
                        raise GPXImportError(
                            "unsupported_fit",
                            "Unterstützt werden FIT-Aktivitäten und FIT-Strecken.",
                        )
                elif frame.name == "course":
                    value = _native(frame, "name")
                    if isinstance(value, str) and value.strip():
                        name = value.strip()[:200]
                elif frame.name == "session":
                    split()
                elif frame.name == "event" and _native(frame, "event") == "timer":
                    if _native(frame, "event_type") in {
                        "stop",
                        "stop_all",
                        "stop_disable",
                        "stop_disable_all",
                    }:
                        split()
                elif frame.name == "record":
                    count += 1
                    if count > MAX_POINTS:
                        raise GPXImportError(
                            "resource_limit", "Die FIT-Datei enthält zu viele Punkte."
                        )
                    lat, lon = _native(frame, "position_lat"), _native(frame, "position_long")
                    if lat is None or lon is None:
                        gaps += 1
                        split()
                        continue
                    latitude = _number(lat, -(2**30), 2**30) / SEMICIRCLES_PER_DEGREE
                    longitude = _number(lon, -(2**31), 2**31 - 2) / SEMICIRCLES_PER_DEGREE
                    height = _native(frame, "enhanced_altitude")
                    if height is None:
                        height = _native(frame, "altitude")
                    if height is not None:
                        height = _number(height, -12_000, 10_000)
                    else:
                        missing_heights += 1
                    timestamp = _native(frame, "timestamp")
                    if type(timestamp) is int and 0 <= timestamp < 0x10000000:
                        # FIT system-time counters are not absolute UTC dates.
                        timestamp = None
                        relative_times += 1
                    if timestamp is not None:
                        if not isinstance(timestamp, datetime) or timestamp.tzinfo is None:
                            raise GPXImportError("invalid_time", "Ungültiger FIT-Zeitstempel.")
                        timestamp = timestamp.astimezone(UTC)
                    points.append(RoutePoint(latitude, longitude, height, timestamp))
    except GPXImportError:
        raise
    except (fitdecode.FitError, ValueError, TypeError, KeyError, OverflowError, struct.error) as e:
        raise GPXImportError(
            "invalid_fit", "Die FIT-Datei ist beschädigt oder ihre Prüfsumme ist ungültig."
        ) from e
    split()
    if file_type is None:
        raise GPXImportError("invalid_fit", "Die FIT-Dateikennung fehlt.")
    if not any(len(s.points) >= 2 for s in segments):
        raise GPXImportError(
            "no_fit_route", "Die FIT-Datei enthält kein GPS-Segment mit mindestens zwei Punkten."
        )
    warnings = []
    if relative_times:
        warnings.append(
            ImportWarning(
                "fit_relative_time",
                "Relative FIT-Zeiten sind keine UTC-Zeiten; Originalvergleich nicht verfügbar.",
                relative_times,
            )
        )
    if gaps:
        warnings.append(
            ImportWarning(
                "fit_position_gaps",
                "GPS-Lücken bleiben getrennt; es wird keine Verbindung ergänzt.",
                gaps,
            )
        )
    if missing_heights:
        warnings.append(
            ImportWarning(
                "missing_elevation",
                "Höhen fehlen; sie bleiben unbekannt und werden nicht ergänzt.",
                missing_heights,
            )
        )
    if short := sum(len(s.points) < 2 for s in segments):
        warnings.append(
            ImportWarning(
                "short_segments",
                "Einzelne Segmente bleiben getrennt erhalten.",
                short,
            )
        )
    name = name or ("FIT-Aktivität" if file_type == "activity" else "FIT-Strecke")
    return ImportedRoute(name, (RouteTrack(name, tuple(segments)),), tuple(warnings))
