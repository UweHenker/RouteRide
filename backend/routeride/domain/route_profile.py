"""Segment-safe distance profiles; no I/O, hardware, or framework dependencies."""

from bisect import bisect_right
from dataclasses import dataclass, replace
from math import asin, cos, isfinite, radians, sin, sqrt

from routeride.domain.routes import ImportedRoute, RoutePoint, RouteSegment

EARTH_RADIUS_M = 6_371_008.8
SMOOTHING_WINDOW_M = 50.0
COINCIDENT_DISTANCE_M = 1e-6


@dataclass(frozen=True)
class ProfilePoint:
    distance_m: float
    elevation_m: float | None
    smoothed_elevation_m: float | None
    grade_pct: float | None
    latitude_deg: float
    longitude_deg: float


@dataclass(frozen=True)
class SegmentProfile:
    track_index: int
    segment_index: int
    offset_m: float
    distance_m: float
    points: tuple[ProfilePoint, ...]
    distances_m: tuple[float, ...]


@dataclass(frozen=True)
class RouteProfile:
    distance_m: float
    ascent_m: float | None
    ascent_complete: bool
    duplicate_points: int
    segments: tuple[SegmentProfile, ...]
    smoothing_window_m: float


def distance_m(first: RoutePoint, second: RoutePoint) -> float:
    """Horizontal great-circle distance on a mean-radius sphere (not WGS84)."""
    latitude_delta = radians(second.latitude_deg - first.latitude_deg)
    longitude_delta = radians((second.longitude_deg - first.longitude_deg + 180) % 360 - 180)
    value = sin(latitude_delta / 2) ** 2 + (
        cos(radians(first.latitude_deg))
        * cos(radians(second.latitude_deg))
        * sin(longitude_delta / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * asin(sqrt(min(1.0, max(0.0, value))))


def _canonical_points(segment: RouteSegment) -> tuple[list[RoutePoint], list[float], int]:
    points: list[RoutePoint] = []
    distances: list[float] = []
    duplicates = 0
    for point in segment.points:
        step = distance_m(points[-1], point) if points else 0.0
        if points and step <= COINCIDENT_DISTANCE_M:
            duplicates += 1
            # Conflicting/missing heights at one position have no unique profile value.
            height = point.elevation_m if point.elevation_m == points[-1].elevation_m else None
            points[-1] = replace(point, elevation_m=height)
        else:
            points.append(point)
            distances.append((distances[-1] + step) if distances else 0.0)
    return points, distances, duplicates


def _smooth_run(
    distances: list[float], heights: list[float], window_m: float
) -> list[tuple[float, float | None]]:
    """Integrate piecewise-linear heights, independent of sampling density, O(n log n)."""
    if len(heights) == 1:
        return [(heights[0], None)]
    areas = [0.0]
    for index in range(1, len(heights)):
        areas.append(
            areas[-1]
            + (heights[index - 1] + heights[index]) / 2 * (distances[index] - distances[index - 1])
        )

    def at(position: float) -> tuple[float, float]:
        index = min(bisect_right(distances, position) - 1, len(distances) - 2)
        width = position - distances[index]
        slope = (heights[index + 1] - heights[index]) / (distances[index + 1] - distances[index])
        height = heights[index] + width * slope
        area = areas[index] + heights[index] * width + slope * width * width / 2
        return height, area

    values = []
    for position in distances:
        left = max(distances[0], position - window_m / 2)
        right = min(distances[-1], position + window_m / 2)
        left_height, left_area = at(left)
        right_height, right_area = at(right)
        values.append(
            (
                (right_area - left_area) / (right - left),
                100 * (right_height - left_height) / (right - left),
            )
        )
    return values


def build_profile(route: ImportedRoute, window_m: float = SMOOTHING_WINDOW_M) -> RouteProfile:
    if not isfinite(window_m) or window_m <= 0:
        raise ValueError("Smoothing window must be finite and positive")
    segments = []
    total = 0.0
    ascent = 0.0
    complete = True
    known_edges = 0
    duplicate_count = 0
    for track_index, track in enumerate(route.tracks):
        for segment_index, segment in enumerate(track.segments):
            points, distances, duplicates = _canonical_points(segment)
            duplicate_count += duplicates
            result = [
                ProfilePoint(d, p.elevation_m, None, None, p.latitude_deg, p.longitude_deg)
                for p, d in zip(points, distances, strict=True)
            ]
            start = 0
            while start < len(points):
                if points[start].elevation_m is None:
                    complete = False
                    start += 1
                    continue
                end = start + 1
                while end < len(points) and points[end].elevation_m is not None:
                    end += 1
                heights = [p.elevation_m for p in points[start:end]]
                # The run contains only known heights, checked above.
                known = [h for h in heights if h is not None]
                ascent += sum(max(0.0, b - a) for a, b in zip(known, known[1:], strict=False))
                known_edges += len(known) - 1
                for index, (height, grade) in enumerate(
                    _smooth_run(distances[start:end], known, window_m), start
                ):
                    result[index] = replace(
                        result[index], smoothed_elevation_m=height, grade_pct=grade
                    )
                start = end
            length = distances[-1] if distances else 0.0
            segments.append(
                SegmentProfile(
                    track_index, segment_index, total, length, tuple(result), tuple(distances)
                )
            )
            total += length
    return RouteProfile(
        total,
        ascent if complete or known_edges else None,
        complete,
        duplicate_count,
        tuple(segments),
        window_m,
    )


def interpolate(segment: SegmentProfile, position_m: float) -> ProfilePoint:
    """Interpolate within one explicit segment; never extrapolate or cross a gap."""
    if not isfinite(position_m) or not 0 <= position_m <= segment.distance_m:
        raise ValueError("Position outside segment")
    if not segment.points:
        raise ValueError("Empty segment")
    index = bisect_right(segment.distances_m, position_m) - 1
    left = segment.points[index]
    if left.distance_m == position_m:
        return left
    right = segment.points[index + 1]
    fraction = (position_m - left.distance_m) / (right.distance_m - left.distance_m)

    def blend(first: float | None, second: float | None) -> float | None:
        return None if first is None or second is None else first + fraction * (second - first)

    return ProfilePoint(
        position_m,
        blend(left.elevation_m, right.elevation_m),
        blend(left.smoothed_elevation_m, right.smoothed_elevation_m),
        blend(left.grade_pct, right.grade_pct),
        left.latitude_deg + fraction * (right.latitude_deg - left.latitude_deg),
        (
            left.longitude_deg
            + fraction * ((right.longitude_deg - left.longitude_deg + 180) % 360 - 180)
            + 180
        )
        % 360
        - 180,
    )
