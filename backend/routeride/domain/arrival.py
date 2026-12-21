"""Expected remaining riding time for the arrival estimate (#189), independent of I/O.

With timestamps of the original ride, the remaining time of the original ride from the rider's
current position is scaled by the rider's own pace so far (own active time / original time to the
same place). Climbs and descents still ahead therefore count. Without timestamps the remaining
distance is divided by the average speed since the start.

Only the moving time of the original ride counts (#209): intervals slower than
``MIN_MOVING_SPEED_MPS`` (stops at a café or traffic light, standstill before the start and after
the finish) add no time. Otherwise a stop ahead of the rider delays the arrival and a stop behind
the rider shrinks the own pace factor. The comparison marker of the original ride is unaffected.
"""

from bisect import bisect_left
from math import isfinite

from routeride.domain.original_ride import OriginalRide
from routeride.domain.ride_average import average_speed_mps

# Below this ridden distance the own pace says too little for a useful estimate.
MIN_PROGRESS_M = 100.0
# Original intervals slower than this count as standstill for the arrival estimate (#209).
MIN_MOVING_SPEED_MPS = 1.0


def moving_times_s(reference: OriginalRide) -> tuple[float, ...]:
    """Cumulative moving time of the original ride at each of its points."""
    times, distances = reference.times_s, reference.distances_m
    moving = [0.0]
    for index in range(1, len(times)):
        duration_s = times[index] - times[index - 1]
        step_m = distances[index] - distances[index - 1]
        is_moving = duration_s > 0 and step_m >= MIN_MOVING_SPEED_MPS * duration_s
        moving.append(moving[-1] + (duration_s if is_moving else 0.0))
    return tuple(moving)


def _time_at(
    distances: tuple[float, ...], times: tuple[float, ...], distance_m: float
) -> float:
    """First time the original ride reached ``distance_m`` (distances never decrease)."""
    index = bisect_left(distances, distance_m)
    if index <= 0:
        return times[0]
    if index >= len(distances):
        return times[-1]
    left, right = distances[index - 1], distances[index]
    fraction = (distance_m - left) / (right - left)
    return times[index - 1] + fraction * (times[index] - times[index - 1])


def _scaled_by_original(
    reference: OriginalRide, ridden_m: float, elapsed_s: float
) -> float | None:
    if reference.status != "available" or len(reference.times_s) < 2:
        return None
    end_m = reference.distances_m[-1]
    if end_m <= ridden_m:
        return None
    moving = moving_times_s(reference)
    here_s = _time_at(reference.distances_m, moving, ridden_m)
    original_so_far_s = here_s
    original_rest_s = moving[-1] - here_s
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
