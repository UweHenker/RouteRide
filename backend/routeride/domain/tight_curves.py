"""Tight curves of a route segment for the curve zoom of the live map (#259, ADR 0059).

Pure geometry of the complete recorded track, not of the limited map preview. The result only
drives the map view; it never reaches gearbox, physics or trainer load.
"""

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from math import atan2, cos, degrees, radians

from routeride.domain.route_profile import EARTH_RADIUS_M, ProfilePoint, SegmentProfile

# Even spacing makes the result independent of how densely the device recorded.
STEP_M = 5.0
# Moving average of the positions against GPS noise, over this many metres.
SMOOTHING_SPAN_M = 25.0
# A curve is tight when the direction changes by at least TURN_DEG within WINDOW_M (radius up to
# about 38 m).
WINDOW_M = 40.0
TURN_DEG = 60.0
# The curve begins and ends where this part of the direction change has happened.
EDGE_TURN_DEG = 10.0
# Recorded points further apart (e.g. after a lost signal) are joined by a straight line; its
# corners are no curves of the road.
MAX_POINT_GAP_M = 150.0


@dataclass(frozen=True)
class TightCurve:
    """Route distances from the start of the segment."""

    start_m: float
    apex_m: float
    end_m: float


def _positions(segment: SegmentProfile, distances_m: list[float]) -> list[tuple[float, float]]:
    """Local flat x/y coordinates in metres at the given route distances."""
    points = segment.points
    x = [0.0]
    y = [0.0]
    for left, right in zip(points, points[1:], strict=False):
        middle = radians((left.latitude_deg + right.latitude_deg) / 2)
        longitude = (right.longitude_deg - left.longitude_deg + 180) % 360 - 180
        x.append(x[-1] + EARTH_RADIUS_M * radians(longitude) * cos(middle))
        y.append(y[-1] + EARTH_RADIUS_M * radians(right.latitude_deg - left.latitude_deg))
    result = []
    for distance in distances_m:
        index = min(bisect_right(segment.distances_m, distance) - 1, len(points) - 2)
        start = segment.distances_m[index]
        fraction = (distance - start) / (segment.distances_m[index + 1] - start)
        result.append(
            (
                x[index] + fraction * (x[index + 1] - x[index]),
                y[index] + fraction * (y[index + 1] - y[index]),
            )
        )
    return result


def _smoothed(positions: list[tuple[float, float]]) -> list[tuple[float, float]]:
    reach = round(SMOOTHING_SPAN_M / STEP_M) // 2
    result = []
    for index in range(len(positions)):
        # Symmetric window that shrinks at both ends, so start and finish stay in place.
        near = min(reach, index, len(positions) - 1 - index)
        window = positions[index - near : index + near + 1]
        result.append(
            (sum(p[0] for p in window) / len(window), sum(p[1] for p in window) / len(window))
        )
    return result


def _headings(positions: list[tuple[float, float]]) -> list[float]:
    """Unwrapped direction of every step in degrees; a step without length keeps the last one."""
    headings: list[float] = []
    for (x0, y0), (x1, y1) in zip(positions, positions[1:], strict=False):
        if x0 == x1 and y0 == y1:
            headings.append(headings[-1] if headings else 0.0)
            continue
        heading = degrees(atan2(x1 - x0, y1 - y0))
        if headings:
            heading = headings[-1] + (heading - headings[-1] + 180) % 360 - 180
        headings.append(heading)
    return headings


def _gaps(points: Sequence[ProfilePoint]) -> list[tuple[float, float]]:
    return [
        (left.distance_m, right.distance_m)
        for left, right in zip(points, points[1:], strict=False)
        if right.distance_m - left.distance_m > MAX_POINT_GAP_M
    ]


def tight_curves(segment: SegmentProfile) -> list[TightCurve]:
    """Tight curves in riding order; every turn of an S-curve counts by itself."""
    count = int(segment.distance_m // STEP_M) + 1
    half = round(WINDOW_M / STEP_M) // 2
    if len(segment.points) < 2 or count <= 2 * half + 1:
        return []
    headings = _headings(_smoothed(_positions(segment, [i * STEP_M for i in range(count)])))
    last = len(headings) - 1
    turns = [
        headings[min(last, index + half)] - headings[max(0, index - half)]
        for index in range(len(headings))
    ]
    gaps = _gaps(segment.points)
    curves = []
    index = 0
    while index <= last:
        if abs(turns[index]) < TURN_DEG:
            index += 1
            continue
        left = turns[index] > 0
        first = index
        while index <= last and abs(turns[index]) >= TURN_DEG and (turns[index] > 0) == left:
            index += 1
        begin, end = max(0, first - half), min(last, index - 1 + half)
        initial = headings[begin]
        while begin < first and abs(headings[begin] - initial) < EDGE_TURN_DEG:
            begin += 1
        final = headings[end]
        while end > index - 1 and abs(final - headings[end]) < EDGE_TURN_DEG:
            end -= 1
        middle = (headings[begin] + headings[end]) / 2
        apex = min(range(begin, end + 1), key=lambda i: abs(headings[i] - middle))
        # A heading belongs to the step from its index to the next one.
        curve = TightCurve(begin * STEP_M, (apex + 0.5) * STEP_M, (end + 1) * STEP_M)
        if not any(curve.start_m <= b + STEP_M and curve.end_m >= a - STEP_M for a, b in gaps):
            curves.append(curve)
    return curves
