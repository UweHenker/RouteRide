"""Continue a route at the end position of an earlier ride (ADR 0046), independent of I/O.

The rest of the route becomes its own training segment: position 0 is the resume point, so the
ridden distance, the training time and the averages of the new ride start at zero, while
heights, grades and coordinates are those of the original route at the same place.
"""

from bisect import bisect_left
from collections.abc import Mapping
from dataclasses import dataclass, replace
from math import isfinite
from typing import Any

from routeride.domain.original_ride import OriginalRide
from routeride.domain.route_profile import ProfilePoint, SegmentProfile, interpolate

# A rest shorter than this is no ride; the previous ride counts as finished.
MIN_REMAINING_M = 10.0
# History statuses after which the rider stopped before the goal.
RESUMABLE_STATUSES = frozenset({"stopped", "fault", "interrupted", "recording_error"})


def validate_start(segment: SegmentProfile, start_m: float) -> None:
    if not isfinite(start_m) or start_m < 0:
        raise ValueError("Start position must be finite and nonnegative")
    if segment.distance_m - start_m < MIN_REMAINING_M:
        raise ValueError("Start position leaves no trainable rest of the route")


def trim_segment(segment: SegmentProfile, start_m: float) -> SegmentProfile:
    """The segment from start_m to its end, re-based so the start lies at 0 m."""
    validate_start(segment, start_m)
    if start_m == 0:
        return segment
    first = interpolate(segment, start_m)
    # Points strictly after the start; an existing point at start_m is the interpolated one.
    index = bisect_left(segment.distances_m, start_m)
    if index < len(segment.points) and segment.points[index].distance_m == start_m:
        index += 1
    points: list[ProfilePoint] = [replace(first, distance_m=0.0)]
    points.extend(
        replace(point, distance_m=point.distance_m - start_m) for point in segment.points[index:]
    )
    distances = tuple(point.distance_m for point in points)
    return SegmentProfile(
        segment.track_index,
        segment.segment_index,
        segment.offset_m + start_m,
        segment.distance_m - start_m,
        tuple(points),
        distances,
    )


def trim_original(reference: OriginalRide, start_m: float) -> OriginalRide:
    """The original ride from the moment it passed start_m; its clock restarts there."""
    if not isfinite(start_m) or start_m < 0:
        raise ValueError("Start position must be finite and nonnegative")
    if reference.status != "available" or start_m == 0:
        return reference
    distances = reference.distances_m
    if start_m >= distances[-1]:
        return OriginalRide("missing_time")
    # The last recorded moment at or before start_m (a stop there ends before leaving it).
    index = bisect_left(distances, start_m)
    if distances[index] > start_m:
        index -= 1
    while index + 1 < len(distances) and distances[index + 1] <= start_m:
        index += 1
    left_m, right_m = distances[index], distances[index + 1]
    left_s, right_s = reference.times_s[index], reference.times_s[index + 1]
    fraction = (start_m - left_m) / (right_m - left_m) if right_m > left_m else 0.0
    start_s = left_s + fraction * (right_s - left_s)
    times = [0.0]
    trimmed = [0.0]
    for time_s, distance in zip(
        reference.times_s[index + 1 :], distances[index + 1 :], strict=True
    ):
        if time_s - start_s <= times[-1]:
            continue
        times.append(time_s - start_s)
        trimmed.append(max(0.0, distance - start_m))
    if len(times) < 2:
        return OriginalRide("missing_time")
    return OriginalRide("available", tuple(times), tuple(trimmed))


@dataclass(frozen=True)
class ResumePoint:
    """Where the last ride ended, as a position on the whole route segment."""

    history_id: str
    route_id: str
    route_name: str
    track_index: int
    segment_index: int
    position_m: float
    route_length_m: float

    @property
    def remaining_m(self) -> float:
        return self.route_length_m - self.position_m


def resume_point(summary: Mapping[str, Any]) -> ResumePoint | None:
    """The resume point of one history summary, or None if it cannot be continued."""
    route_id = summary.get("route_id")
    if route_id is None or summary.get("status") not in RESUMABLE_STATUSES:
        return None
    offset = float(summary.get("start_offset_m") or 0.0)
    ridden = float(summary["distance_m"])
    length = float(summary["length_m"])
    if not all(isfinite(v) and v >= 0 for v in (offset, ridden, length)):
        return None
    position = offset + min(ridden, length)
    route_length = offset + length
    if route_length - position < MIN_REMAINING_M:
        return None
    return ResumePoint(
        str(summary["id"]),
        str(route_id),
        str(summary["route_name"]),
        int(summary["track_index"]),
        int(summary["segment_index"]),
        position,
        route_length,
    )
