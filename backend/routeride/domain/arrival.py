"""Expected remaining riding time for the arrival estimate (#189), independent of I/O.

With timestamps of the original ride, the remaining time of the original ride from the rider's
current position is scaled by the rider's own pace so far (own active time / original time to the
same place). Climbs and descents still ahead therefore count. Without timestamps the remaining
distance is divided by the average speed since the start. Standstill of the original ride before
its start and after its finish is ignored.
"""

from bisect import bisect_left
from math import isfinite

from routeride.domain.original_ride import OriginalRide
from routeride.domain.ride_average import average_speed_mps

# Below this ridden distance the own pace says too little for a useful estimate.
MIN_PROGRESS_M = 100.0


def _time_at(reference: OriginalRide, distance_m: float) -> float:
    """First time the original ride reached ``distance_m`` (distances never decrease)."""
    distances, times = reference.distances_m, reference.times_s
    index = bisect_left(distances, distance_m)
    if index <= 0:
        return times[0]
    if index >= len(distances):
        return times[-1]
    left, right = distances[index - 1], distances[index]
    fraction = (distance_m - left) / (right - left)
    return times[index - 1] + fraction * (times[index] - times[index - 1])


def _departure_s(reference: OriginalRide) -> float:
    """Last time the original ride was still at its starting point."""
    first = reference.distances_m[0]
    index = bisect_left(reference.distances_m, first + 1e-9) - 1
    return reference.times_s[max(0, index)]


def _scaled_by_original(
    reference: OriginalRide, ridden_m: float, elapsed_s: float
) -> float | None:
    if reference.status != "available" or len(reference.times_s) < 2:
        return None
    end_m = reference.distances_m[-1]
    if end_m <= ridden_m:
        return None
    here_s = _time_at(reference, ridden_m)
    original_so_far_s = here_s - _departure_s(reference)
    original_rest_s = _time_at(reference, end_m) - here_s
    if original_so_far_s <= 0 or original_rest_s <= 0:
        return None
    return original_rest_s * elapsed_s / original_so_far_s


def expected_remaining_s(
    reference: OriginalRide,
    ridden_m: float,
    remaining_m: float,
    elapsed_s: float,
) -> float | None:
    """Expected active riding time to the finish; ``None`` while it cannot be estimated."""
    values = (ridden_m, remaining_m, elapsed_s)
    if not all(isfinite(v) and v >= 0 for v in values):
        return None
    if remaining_m == 0:
        return 0.0
    if ridden_m < MIN_PROGRESS_M or elapsed_s <= 0:
        return None
    scaled = _scaled_by_original(reference, ridden_m, elapsed_s)
    if scaled is not None:
        return scaled
    speed = average_speed_mps(ridden_m, elapsed_s)
    return None if not speed else remaining_m / speed
