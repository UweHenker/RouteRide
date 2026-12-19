"""Grade change ahead on the route for the automatic gearbox (ADR 0040, ADR 0044). Pure logic.

The gearbox needs a moment until a new gear is felt at the trainer (dwell, shift, load ramp).
Looking at the route profile ahead lets it shift lighter before a climb instead of after the
cadence has dropped. Short ramps are ignored so the gearbox does not hunt on small bumps.
"""

from math import isfinite

from routeride.domain.route_profile import SegmentProfile, interpolate

# User decisions of 19 December 2026 (issue #165).
LOOKAHEAD_M = 40.0
GRADE_CHANGE_PCT = 2.0
MIN_RAMP_M = 50.0
# ADR 0044 (#180): at 45 km/h 40 m are only 3 s. The look-ahead covers 8 s of riding, at least
# LOOKAHEAD_M and at most 150 m, so several gears can come off before the road rises.
LOOKAHEAD_TIME_S = 8.0
MAX_LOOKAHEAD_M = 150.0
# Profile sampling step; the profile grade is already smoothed over 50 m.
SAMPLE_STEP_M = 5.0
# The load uses at most +/-10 % (ADR 0021); steeper route sections feel the same at the trainer.
GRADE_LIMIT_PCT = 10.0


def _grade(segment: SegmentProfile, position_m: float) -> float | None:
    grade = interpolate(segment, position_m).grade_pct
    if grade is None or not isfinite(grade):
        return None
    return max(-GRADE_LIMIT_PCT, min(GRADE_LIMIT_PCT, grade))


def _samples(
    segment: SegmentProfile, start_m: float, end_m: float,
) -> list[tuple[float, float]] | None:
    """(position, grade) every SAMPLE_STEP_M including both ends; None if a grade is missing."""
    positions = [start_m]
    while positions[-1] + SAMPLE_STEP_M < end_m:
        positions.append(positions[-1] + SAMPLE_STEP_M)
    if positions[-1] < end_m:
        positions.append(end_m)
    samples: list[tuple[float, float]] = []
    for position in positions:
        grade = _grade(segment, position)
        if grade is None:
            return None
        samples.append((position, grade))
    return samples


def lookahead_for_speed(speed_mps: float) -> float:
    """Look-ahead distance for the speed (ADR 0044): 8 s of riding, 40-150 m."""
    if not isfinite(speed_mps) or speed_mps <= 0:
        return LOOKAHEAD_M
    return max(LOOKAHEAD_M, min(MAX_LOOKAHEAD_M, speed_mps * LOOKAHEAD_TIME_S))


def grade_change_ahead(
    segment: SegmentProfile,
    position_m: float,
    *,
    lookahead_m: float = LOOKAHEAD_M,
    change_pct: float = GRADE_CHANGE_PCT,
    min_ramp_m: float = MIN_RAMP_M,
) -> float:
    """Signed change of the grade lookahead_m ahead against the grade here.

    ADR 0044 (#180): the grade at the end of the look-ahead, not the mean over it. On a climb that
    steepens by 1 point every 20 m the mean over 40 m stayed 1 point above the grade here, so the
    climb was never announced.

    Returns 0.0 unless the change reaches change_pct and the grade stays at least change_pct
    steeper (or flatter) for min_ramp_m from where the change begins. Also 0.0 near the end of the
    segment, with missing grades or an invalid position: the gearbox then shifts as without
    look-ahead.
    """
    if not (isfinite(position_m) and 0 <= position_m <= segment.distance_m and segment.points):
        return 0.0
    if not (lookahead_m > 0 and change_pct > 0 and min_ramp_m >= 0):
        raise ValueError("Look-ahead parameters must be positive")
    end_m = min(segment.distance_m, position_m + lookahead_m)
    if end_m - position_m < lookahead_m:
        return 0.0  # the route ends before the look-ahead: nothing to prepare for
    ahead = _samples(segment, position_m, end_m)
    if ahead is None:
        return 0.0
    here = ahead[0][1]
    change = ahead[-1][1] - here
    if abs(change) < change_pct:
        return 0.0
    direction = 1.0 if change > 0 else -1.0
    # Where does the change begin? The first sample that differs by the threshold.
    begin = next((p for p, g in ahead if direction * (g - here) >= change_pct), None)
    if begin is None:
        return 0.0
    ramp_end = begin + min_ramp_m
    if ramp_end > segment.distance_m:
        return 0.0  # a ramp shorter than min_ramp_m up to the finish
    ramp = _samples(segment, begin, ramp_end)
    # The whole min_ramp_m must stay beyond the threshold. The load follows the same smoothed
    # grade, so this is the length the rider would actually feel.
    if ramp is None or any(direction * (g - here) < change_pct for _, g in ramp):
        return 0.0
    return change


class ClimbMemory:
    """Keeps an announced climb until the rider has ridden onto it (ADR 0045, #182).

    On the climb itself the grade ahead equals the grade here, so grade_change_ahead returns 0.0
    although the rider is just starting to feel it. The memory holds the announcement until the
    position passes where the look-ahead ended plus min_ramp_m (the climb begins at the latest
    there). A crest or descent ahead is passed on unchanged once no climb is held.
    """

    def __init__(self, min_ramp_m: float = MIN_RAMP_M) -> None:
        if not min_ramp_m >= 0:
            raise ValueError("min_ramp_m must not be negative")
        self._min_ramp_m = min_ramp_m
        self._until_m: float | None = None
        self._change_pct = 0.0

    def reset(self) -> None:
        self._until_m = None
        self._change_pct = 0.0

    def update(self, position_m: float, change_pct: float, lookahead_m: float) -> float:
        """Effective grade change ahead for the gearbox at this position."""
        if not (isfinite(position_m) and isfinite(change_pct) and isfinite(lookahead_m)):
            return 0.0
        until = self._until_m
        held = until is not None and position_m <= until
        if change_pct > 0:
            self._change_pct = max(self._change_pct, change_pct) if held else change_pct
            self._until_m = position_m + lookahead_m + self._min_ramp_m
            if held and until is not None:
                self._until_m = max(until, self._until_m)
            return self._change_pct
        if held:
            return self._change_pct
        self.reset()
        return change_pct

