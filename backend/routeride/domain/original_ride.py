"""Recorded elapsed-time reference, independent of the training clock and UI."""

from bisect import bisect_right
from dataclasses import dataclass
from math import isfinite
from typing import Literal

from routeride.domain.route_profile import (
    COINCIDENT_DISTANCE_M,
    SegmentProfile,
    distance_m,
    interpolate,
)
from routeride.domain.routes import RouteSegment

ReferenceStatus = Literal["available", "missing_time", "invalid_time"]


@dataclass(frozen=True)
class OriginalRide:
    status: ReferenceStatus
    times_s: tuple[float, ...] = ()
    distances_m: tuple[float, ...] = ()

    def distance_at(self, elapsed_s: float) -> float | None:
        if not isfinite(elapsed_s) or elapsed_s < 0:
            raise ValueError("Elapsed time must be finite and nonnegative")
        if self.status != "available":
            return None
        index = bisect_right(self.times_s, elapsed_s) - 1
        if index >= len(self.times_s) - 1:
            return self.distances_m[-1]
        fraction = (elapsed_s - self.times_s[index]) / (
            self.times_s[index + 1] - self.times_s[index]
        )
        return self.distances_m[index] + fraction * (
            self.distances_m[index + 1] - self.distances_m[index]
        )


def build_original_ride(segment: RouteSegment) -> OriginalRide:
    points = segment.points
    if len(points) < 2 or any(p.recorded_at is None for p in points):
        return OriginalRide("missing_time")
    timestamps = [p.recorded_at for p in points]
    if any(t.tzinfo is None or t.utcoffset() is None for t in timestamps):
        return OriginalRide("invalid_time")
    times = tuple((t - timestamps[0]).total_seconds() for t in timestamps)
    if any(right <= left for left, right in zip(times, times[1:], strict=False)):
        return OriginalRide("invalid_time")
    # Match RR-04's coordinate coalescing but keep every timestamp, including stops.
    anchor = points[0]
    distance = 0.0
    distances = [distance]
    for point in points[1:]:
        step = distance_m(anchor, point)
        if step > COINCIDENT_DISTANCE_M:
            distance += step
        anchor = point
        distances.append(distance)
    return OriginalRide("available", times, tuple(distances))


@dataclass(frozen=True)
class OriginalPosition:
    status: ReferenceStatus
    distance_m: float | None = None
    elevation_m: float | None = None
    latitude_deg: float | None = None
    longitude_deg: float | None = None
    duration_s: float | None = None
    finished: bool = False


def original_position(
    reference: OriginalRide,
    segment: SegmentProfile,
    elapsed_s: float,
) -> OriginalPosition:
    distance = reference.distance_at(elapsed_s)
    if distance is None:
        return OriginalPosition(reference.status)
    position = min(segment.distance_m, max(0, distance))
    point = interpolate(segment, position)
    return OriginalPosition(
        "available",
        position,
        point.smoothed_elevation_m,
        point.latitude_deg,
        point.longitude_deg,
        reference.times_s[-1],
        elapsed_s >= reference.times_s[-1],
    )
