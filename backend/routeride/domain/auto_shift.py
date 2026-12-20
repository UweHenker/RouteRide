"""Automatic virtual gear selection by cadence (ADR 0023, ADR 0029). Pure logic, no trainer access.

The rider wants to pedal steadily at about 85 rpm. Inside the shift thresholds (78-92 rpm) the gear
is held; this hysteresis around the 80-90 rpm comfort band prevents pendulum shifts. Beyond a
threshold for the dwell time the gearbox shifts to the gear whose predicted cadence at the current
road speed is closest to the target. Power modulates how readily it shifts; a clear opposing trend
of cadence and power lets it act a little earlier. All parameters live in AutoShiftConfig.
"""

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, replace
from math import isfinite, pi


@dataclass(frozen=True)
class AutoShiftConfig:
    target_cadence_rpm: float = 85.0
    comfort_low_rpm: float = 80.0
    comfort_high_rpm: float = 90.0
    # ADR 0037 (user after the sixth ride): shift lighter only below 70 rpm, manual priority 10 s.
    downshift_below_rpm: float = 70.0
    upshift_above_rpm: float = 92.0
    dwell_s: float = 2.0
    min_interval_s: float = 1.5
    manual_hold_s: float = 10.0
    coast_rpm: float = 20.0
    stopped_mps: float = 0.5
    # ADR 0045 (#182, user decision): 69-76 rpm for 75 s on the flat felt too heavy. Below this
    # cadence for sustained_dwell_s (from desired_power_w) one gear lighter; below
    # downshift_below_rpm the quick reaction stays.
    sustained_downshift_below_rpm: float = 78.0
    sustained_dwell_s: float = 8.0
    # No pendulum between the power floor (heavier from 80 rpm) and the sustained rule (lighter
    # below 78 rpm): after one of them shifted, the other waits this long.
    hunt_lockout_s: float = 30.0
    # Power modulates the dwell time (ADR 0029).
    desired_power_w: float = 100.0
    low_power_dwell_factor: float = 1.5  # below 100 W: shift reluctantly (3 s)
    high_power_w: float = 180.0
    high_power_dwell_factor: float = 0.75  # 180-250 W: react to deviations sooner (1.5 s)
    very_high_power_w: float = 250.0
    very_high_power_dwell_factor: float = 1.5  # above 250 W: upshifts wait, one gear at a time
    # ADR 0045 (#182): the power floor follows the ride: power_floor_share of the time-weighted
    # mean power over the last power_floor_window_s (pedalling only), at least desired_power_w and
    # at most very_high_power_w. Gaps (pause, coasting) count at most power_floor_max_gap_s.
    power_floor_share: float = 0.8
    power_floor_window_s: float = 120.0
    power_floor_min_data_s: float = 30.0
    power_floor_max_gap_s: float = 2.0
    # Anticipation: cadence falling while power rises (or the reverse) lets the gearbox act early.
    # ADR 0040 (#166): the trend is recognised sooner (2 s window, 1 s of data, 2 rpm/s, 5 W/s).
    trend_window_s: float = 2.0
    trend_min_span_s: float = 1.0
    trend_cadence_rpm_s: float = 2.0
    trend_power_w_s: float = 5.0
    anticipate_dwell_s: float = 1.0
    # ADR 0040 (#166): with that trend shift heavier from 88 rpm after 0.5 s.
    anticipate_upshift_above_rpm: float = 88.0
    anticipate_upshift_dwell_s: float = 0.5
    # ADR 0040 (#165): look-ahead on the route. A climb ahead (grade 8 s ahead at least 2 points
    # steeper, ramp of at least 50 m; domain/grade_ahead.py, ADR 0046) shifts one gear lighter
    # below 80 rpm without dwell, two gears from 4 points; a crest ahead confirms an upshift trend
    # sooner.
    grade_change_ahead_pct: float = 2.0
    climb_downshift_below_rpm: float = 80.0
    strong_grade_change_pct: float = 4.0
    climb_max_step: int = 2
    # ADR 0037: no early lighter shift above downshift_below_rpm; only upshifts are anticipated.
    anticipate_downshift: bool = False
    # ADR 0031 (first real ride): the rider's cadence does not follow the gear like on the road,
    # so the gearbox moves one distinct ratio per shift instead of jumping (10 -> 1 at 44 rpm).
    max_step: int = 1
    # ADR 0046 (#180): at 31 rpm in gear 23 one gear every 2-3 s came far too late on a climb.
    # Below this cadence and from desired_power_w (grinding, not the easy start of ADR 0031) the
    # gearbox moves up to deep_max_step ratios lighter after fast_dwell_s.
    deep_downshift_below_rpm: float = 55.0
    deep_max_step: int = 3
    # ADR 0046: coasting (below coast_rpm) on a climb of at least this grade preselects the gear
    # in which the current speed means the target cadence, so the rider can pedal off again.
    coast_climb_grade_pct: float = 3.0
    # Below the desired power a lighter gear only lowers the power further: shift lighter for
    # low cadence only below this cadence (start, easy pedalling).
    low_power_downshift_below_rpm: float = 70.0
    # At or above the target cadence but below the desired power for this time: one gear heavier
    # (otherwise the gearbox stays in gear 1 at 91 rpm and 35 W on the flat).
    power_floor_dwell_s: float = 3.0
    # ADR 0033 (third ride: gear 1 -> 4 on the flat took 30 s at 30-45 W): the power floor jumps
    # to the gear whose ratio would bring the power to the desired value, assuming power grows
    # in proportion to the ratio (it grows faster on the flat, so this never overshoots), at most
    # power_floor_max_step distinct ratios at once.
    power_floor_max_step: int = 4
    # ADR 0038 shift map, like a manual car gearbox: the shift points depend on the load.
    # Spinning fast with little power -> heavier: (below this power, from this cadence).
    power_floor_shift_map: tuple[tuple[float, float], ...] = ((60.0, 78.0), (100.0, 80.0))
    # Turning slowly against a high power -> lighter: (from this power, below this cadence).
    high_power_downshift_map: tuple[tuple[float, float], ...] = ((180.0, 75.0), (250.0, 78.0))
    # ADR 0032 (second ride: 77 -> 112 rpm within 3 s, upshift only after 4 s): under the
    # desired power an upshift is wanted, so it waits only half the dwell; far above the
    # threshold it reacts after 1 s and moves up to two gears.
    low_power_upshift_dwell_factor: float = 0.5
    fast_upshift_above_rpm: float = 100.0
    fast_dwell_s: float = 1.0
    fast_max_step: int = 2
    # Plausibility: values outside hold the gear (safe state).
    max_cadence_rpm: float = 200.0
    max_power_w: float = 2500.0

    def __post_init__(self) -> None:
        if not (
            0 < self.coast_rpm < self.low_power_downshift_below_rpm <= self.downshift_below_rpm
            <= self.comfort_low_rpm
            < self.target_cadence_rpm < self.comfort_high_rpm <= self.upshift_above_rpm
            < self.max_cadence_rpm
        ):
            raise ValueError("Cadence thresholds must be ordered")
        times = (self.dwell_s, self.min_interval_s, self.manual_hold_s, self.anticipate_dwell_s,
                 self.trend_window_s, self.trend_min_span_s, self.power_floor_dwell_s,
                 self.anticipate_upshift_dwell_s, self.sustained_dwell_s,
                 self.power_floor_window_s, self.power_floor_max_gap_s, self.hunt_lockout_s)
        if min(times) <= 0 or self.trend_min_span_s > self.trend_window_s:
            raise ValueError("Times must be positive")
        if type(self.power_floor_max_step) is not int or self.power_floor_max_step < 1:
            raise ValueError("power_floor_max_step must be a positive integer")
        if not (self.target_cadence_rpm < self.anticipate_upshift_above_rpm
                <= self.comfort_high_rpm):
            raise ValueError("Anticipated upshift must start between target and comfort limit")
        if not (self.downshift_below_rpm <= self.climb_downshift_below_rpm <= self.comfort_low_rpm
                and 0 < self.grade_change_ahead_pct <= self.strong_grade_change_pct
                and type(self.climb_max_step) is int and self.climb_max_step >= 1):
            raise ValueError("Climb look-ahead must lie between the shift thresholds")
        if not self.downshift_below_rpm < self.sustained_downshift_below_rpm \
                <= self.comfort_low_rpm:
            raise ValueError("Sustained downshift must lie between the threshold and comfort band")
        if not (0 < self.power_floor_share <= 1
                and 0 <= self.power_floor_min_data_s <= self.power_floor_window_s):
            raise ValueError("Power floor share and window must be meaningful")
        if not (self.coast_rpm < self.deep_downshift_below_rpm < self.low_power_downshift_below_rpm
                and type(self.deep_max_step) is int and self.deep_max_step >= 1
                and self.coast_climb_grade_pct > 0):
            raise ValueError("Deep downshift must lie between coasting and the downshift threshold")
        if type(self.max_step) is not int or self.max_step < 1 \
                or type(self.fast_max_step) is not int or self.fast_max_step < 1:
            raise ValueError("max_step must be a positive integer")
        if not self.upshift_above_rpm < self.fast_upshift_above_rpm < self.max_cadence_rpm \
                or self.fast_dwell_s <= 0 or self.low_power_upshift_dwell_factor <= 0:
            raise ValueError("Fast upshift must lie above the upshift threshold")
        floor_w = [w for w, _ in self.power_floor_shift_map]
        floor_rpm = [r for _, r in self.power_floor_shift_map]
        if not floor_w or floor_w != sorted(set(floor_w)) or floor_w[-1] != self.desired_power_w \
                or not all(self.low_power_downshift_below_rpm + 5 <= r
                           <= self.target_cadence_rpm for r in floor_rpm):
            raise ValueError("Power floor map must rise to the desired power with a gap of 5 rpm")
        high_w = [w for w, _ in self.high_power_downshift_map]
        if high_w != sorted(set(high_w)) or not all(
                self.desired_power_w < w and self.downshift_below_rpm <= r < self.comfort_low_rpm
                for w, r in self.high_power_downshift_map):
            raise ValueError("High power map must lie above the desired power and below 80 rpm")
        factors = (self.low_power_dwell_factor, self.high_power_dwell_factor,
                   self.very_high_power_dwell_factor)
        if min(factors) <= 0 or not 0 < self.desired_power_w < self.high_power_w \
                < self.very_high_power_w < self.max_power_w:
            raise ValueError("Power bands must be ordered and factors positive")


DEFAULT_CONFIG = AutoShiftConfig()
# Names used by the engine, the API snapshot and the frontend contract test.
MANUAL_HOLD_S = DEFAULT_CONFIG.manual_hold_s
DWELL_S = DEFAULT_CONFIG.dwell_s
TARGET_CADENCE_RPM = DEFAULT_CONFIG.target_cadence_rpm
COMFORT_BAND_RPM = (DEFAULT_CONFIG.comfort_low_rpm, DEFAULT_CONFIG.comfort_high_rpm)
SHIFT_BAND_RPM = (DEFAULT_CONFIG.downshift_below_rpm, DEFAULT_CONFIG.upshift_above_rpm)
DESIRED_POWER_W = DEFAULT_CONFIG.desired_power_w


def plausible(cadence_rpm: float | None, power_w: float | None,
              config: AutoShiftConfig = DEFAULT_CONFIG) -> bool:
    """False for missing, non-finite or impossible sensor values: the gearbox then holds."""
    if cadence_rpm is None or not isfinite(cadence_rpm):
        return False
    if not 0 <= cadence_rpm <= config.max_cadence_rpm:
        return False
    return power_w is None or (isfinite(power_w) and 0 <= power_w <= config.max_power_w)


def _distinct(gear: int, direction: int, ratios: tuple[float, ...]) -> int | None:
    """Nearest gear in the direction whose ratio differs; equal ratios change nothing."""
    other = gear + direction
    while 1 <= other <= len(ratios):
        if ratios[other - 1] != ratios[gear - 1]:
            return other
        other += direction
    return None


def target_gear(*, cadence_rpm: float, gear: int, ratios: tuple[float, ...], direction: int,
                single_step: bool = False, config: AutoShiftConfig = DEFAULT_CONFIG) -> int:
    """Gear in the direction whose predicted cadence is closest to the target cadence.

    At constant road speed cadence scales with 1/ratio. At least the next gear with a different
    ratio (ADR 0027), at most config.max_step distinct ratios away; with single_step exactly the
    next one. The current gear when none is left.
    """
    candidates: list[int] = []
    other: int | None = gear
    while other is not None and len(candidates) < (1 if single_step else config.max_step):
        other = _distinct(other, direction, ratios)
        if other is not None:
            candidates.append(other)
    if not candidates:
        return gear
    current = ratios[gear - 1]

    def miss(g: int) -> float:
        return abs(cadence_rpm * current / ratios[g - 1] - config.target_cadence_rpm)

    return min(candidates, key=lambda g: (miss(g), abs(g - gear)))


def coast_gear(*, speed_mps: float, gear: int, ratios: tuple[float, ...], wheel_radius_m: float,
               config: AutoShiftConfig = DEFAULT_CONFIG) -> int:
    """Lighter gear in which the current speed means the target cadence (ADR 0046).

    The gear whose ratio is closest to the needed one, never heavier than the current gear. At a
    standstill that is gear 1. A lighter gear than the speed needs only freewheels at first.
    """
    if not (isfinite(speed_mps) and wheel_radius_m > 0):
        return gear
    needed = max(0.0, speed_mps) * 60 / (2 * pi * wheel_radius_m * config.target_cadence_rpm)
    lighter = range(1, gear + 1)
    return min(lighter, key=lambda g: (abs(ratios[g - 1] - needed), -g))


def _weighted_mean(samples: Iterable[tuple[float, float, float]],
                   min_weight_s: float) -> float | None:
    """Time-weighted mean power; None with less than min_weight_s of data."""
    total = area = 0.0
    for _, power_w, weight in samples:
        total += weight
        area += power_w * weight
    if total <= 0 or total < min_weight_s:
        return None
    return area / total


class AutoShift:
    """Returns a gear step per telemetry tick of a running ride.

    During a manual override the engine calls observe() instead of update(): the demand timers keep
    running, so take_over() can decide at once with the usual hysteresis and dwell (ADR 0029).
    """

    def __init__(self, config: AutoShiftConfig = DEFAULT_CONFIG) -> None:
        self.config = config
        self._direction = 0
        self._since: float | None = None
        self._last_shift_s: float | None = None
        self._history: deque[tuple[float, float, float | None]] = deque()
        self._anticipated = False
        self._power_floor = False
        self._climb = False
        self._sustained = False
        self._grade_change_pct = 0.0
        self._now_s = 0.0
        # When the power floor last shifted heavier and the sustained rule lighter (ADR 0045).
        self._floor_shift_s: float | None = None
        self._sustained_shift_s: float | None = None
        # (time, power, weight in s) of pedalling samples for the ride's power floor (ADR 0045).
        self._power_samples: deque[tuple[float, float, float]] = deque()

    def reset(self) -> None:
        """Forget demand and trend. The ride's power history stays (ADR 0045)."""
        self._direction = 0
        self._since = None
        self._anticipated = False
        self._power_floor = False
        self._climb = False
        self._sustained = False
        self._history.clear()

    @property
    def power_floor_w(self) -> float:
        """Power below which an easy spin shifts heavier (ADR 0033/0045), from the ride."""
        c = self.config
        mean = _weighted_mean(self._power_samples, c.power_floor_min_data_s)
        if mean is None:
            return c.desired_power_w
        return max(c.desired_power_w, min(c.very_high_power_w, c.power_floor_share * mean))

    def _record_power(self, now_s: float, cadence_rpm: float, power_w: float | None) -> None:
        c = self.config
        if power_w is None or cadence_rpm < c.coast_rpm:
            return
        samples = self._power_samples
        if samples and now_s < samples[-1][0]:
            samples.clear()  # the clock went backwards: start afresh
        weight = min(now_s - samples[-1][0], c.power_floor_max_gap_s) if samples else 0.0
        samples.append((now_s, power_w, weight))
        while samples and now_s - samples[0][0] > c.power_floor_window_s:
            samples.popleft()

    def observe(self, *, now_s: float, cadence_rpm: float | None, power_w: float | None,
                grade_change_ahead_pct: float = 0.0) -> bool:
        """Track demand and trend without shifting. False for implausible input (timers reset).

        grade_change_ahead_pct: signed grade change ahead on the route (domain/grade_ahead.py);
        0 without look-ahead.
        """
        c = self.config
        if not isfinite(now_s) or not plausible(cadence_rpm, power_w, c):
            self.reset()
            return False
        assert cadence_rpm is not None
        self._grade_change_pct = grade_change_ahead_pct if isfinite(grade_change_ahead_pct) else 0.0
        self._history.append((now_s, cadence_rpm, power_w))
        while self._history and now_s - self._history[0][0] > c.trend_window_s:
            self._history.popleft()
        self._record_power(now_s, cadence_rpm, power_w)
        self._now_s = now_s
        floor, climb, sustained = self._power_floor, self._climb, self._sustained
        direction = 0 if cadence_rpm < c.coast_rpm else self._demand(cadence_rpm, power_w)
        if direction == 0:
            self._direction, self._since, self._anticipated = 0, None, False
            self._power_floor = self._climb = self._sustained = False
        elif direction != self._direction or self._since is None or floor != self._power_floor \
                or climb != self._climb or sustained != self._sustained:
            self._direction, self._since = direction, now_s
        return True

    def update(
        self,
        *,
        now_s: float,
        cadence_rpm: float | None,
        speed_mps: float,
        power_w: float | None,
        gear: int,
        start_gear: int,
        ratios: tuple[float, ...],
        grade_change_ahead_pct: float = 0.0,
        grade_pct: float | None = None,
        wheel_radius_m: float | None = None,
    ) -> int:
        """Gear step for this tick in automatic mode; 0 holds the gear.

        grade_pct and wheel_radius_m (ADR 0046) let a coast on a climb preselect a lighter gear.
        """
        c = self.config
        if not isfinite(speed_mps) or not self.observe(
                now_s=now_s, cadence_rpm=cadence_rpm, power_w=power_w,
                grade_change_ahead_pct=grade_change_ahead_pct):
            self.reset()
            return 0
        assert cadence_rpm is not None
        if cadence_rpm < c.coast_rpm:
            if grade_pct is not None and isfinite(grade_pct) \
                    and grade_pct >= c.coast_climb_grade_pct and wheel_radius_m is not None:
                goal = coast_gear(speed_mps=speed_mps, gear=gear, ratios=ratios,
                                  wheel_radius_m=wheel_radius_m, config=c)
                if goal < gear and ratios[goal - 1] != ratios[gear - 1] and self._ready(now_s):
                    return self._shift(now_s, goal - gear)
                return 0
            if speed_mps < c.stopped_mps and gear > start_gear:
                return self._shift(now_s, start_gear - gear)
            return 0
        return self._decide(now_s, cadence_rpm, power_w, gear, ratios)

    def take_over(
        self,
        *,
        now_s: float,
        cadence_rpm: float | None,
        power_w: float | None,
        gear: int,
        ratios: tuple[float, ...],
        grade_change_ahead_pct: float = 0.0,
    ) -> int:
        """Decide at once when automatic mode returns after a manual override.

        The timers kept running during the override, so a cadence beyond a threshold for the dwell
        time shifts now; inside the thresholds the manually chosen gear stays. The minimum interval
        after the last automatic shift does not apply to this first decision.
        """
        if not 1 <= gear <= len(ratios):
            raise ValueError("Gear outside the gearbox")
        if not self.observe(now_s=now_s, cadence_rpm=cadence_rpm, power_w=power_w,
                            grade_change_ahead_pct=grade_change_ahead_pct):
            return 0
        assert cadence_rpm is not None
        if cadence_rpm < self.config.coast_rpm:
            return 0
        self._last_shift_s = None
        return self._decide(now_s, cadence_rpm, power_w, gear, ratios)

    def _demand(self, cadence_rpm: float, power_w: float | None) -> int:
        c = self.config
        low_power = power_w is not None and power_w < self.power_floor_w
        self._power_floor = False
        self._climb = False
        self._sustained = False
        if cadence_rpm > c.upshift_above_rpm:
            return 1
        climb_ahead = self._grade_change_pct >= c.grade_change_ahead_pct
        if climb_ahead and cadence_rpm < c.climb_downshift_below_rpm:
            # ADR 0040/0045: a climb ahead or just begun takes precedence over every other rule
            # below 92 rpm; the lighter gear is felt by the time the road rises.
            self._climb = True
            return -1
        if cadence_rpm < self._downshift_below(power_w):
            return -1
        if cadence_rpm < c.sustained_downshift_below_rpm and power_w is not None \
                and power_w >= c.desired_power_w and not self._recent(self._floor_shift_s):
            # ADR 0045: a little too heavy for long; at low power a lighter gear would only
            # lower the power further (ADR 0031).
            self._sustained = True
            return -1
        # Before a climb a heavier gear would only have to come off again.
        if low_power and not climb_ahead and cadence_rpm >= self._power_floor_from(power_w) \
                and not self._recent(self._sustained_shift_s):
            self._power_floor = True
            return 1
        # Anticipation only outside the comfort band (below 80, from 88 rpm upwards with ADR 0040).
        # A trend starts it; it lasts while the cadence stays on that side. Without a trend,
        # coming back from beyond a threshold into this zone ends the demand.
        for direction, outside in ((-1, cadence_rpm < c.comfort_low_rpm),
                                   (1, cadence_rpm > c.anticipate_upshift_above_rpm)):
            if not outside or (direction < 0 and not c.anticipate_downshift) \
                    or (direction > 0 and climb_ahead):
                continue
            kept = self._anticipated and self._direction == direction
            if kept or self._trend_towards(direction):
                self._anticipated = True
                return direction
        self._anticipated = False
        return 0

    def _recent(self, shifted_s: float | None) -> bool:
        return shifted_s is not None and 0 <= self._now_s - shifted_s < self.config.hunt_lockout_s

    def _downshift_below(self, power_w: float | None) -> float:
        """Shift map (ADR 0038): the harder the rider pushes, the earlier a lighter gear."""
        c = self.config
        if power_w is None:
            return c.downshift_below_rpm
        if power_w < c.desired_power_w:
            return c.low_power_downshift_below_rpm
        below = c.downshift_below_rpm
        for from_w, rpm in c.high_power_downshift_map:
            if power_w >= from_w:
                below = rpm
        return below

    def _power_floor_from(self, power_w: float | None) -> float:
        """Shift map (ADR 0038): the less power, the earlier a heavier gear.

        ADR 0045: the map's power values scale with the ride's power floor.
        """
        scale = self.power_floor_w / self.config.desired_power_w
        for below_w, rpm in self.config.power_floor_shift_map:
            if power_w is not None and power_w < below_w * scale:
                return rpm
        return self.config.max_cadence_rpm

    def _trend_towards(self, direction: int) -> bool:
        """Cadence moves out of the band and power the other way (heavier load or easing off)."""
        if len(self._history) < 2:
            return False
        (t0, c0, p0), (t1, c1, p1) = self._history[0], self._history[-1]
        span = t1 - t0
        if span < self.config.trend_min_span_s or p0 is None or p1 is None:
            return False
        cadence_slope, power_slope = (c1 - c0) / span, (p1 - p0) / span
        c = self.config
        # ADR 0040: a crest ahead stands in for the falling power of an upshift trend.
        crest = direction > 0 and self._grade_change_pct <= -c.grade_change_ahead_pct
        return (direction * cadence_slope >= c.trend_cadence_rpm_s
                and (crest or -direction * power_slope >= c.trend_power_w_s))

    def _dwell(self, cadence_rpm: float, power_w: float | None) -> float:
        c = self.config
        if self._climb:
            # ADR 0040: the look-ahead already gave the time; only min_interval_s applies.
            return 0.0
        if self._sustained:
            return c.sustained_dwell_s
        if self._power_floor:
            return c.power_floor_dwell_s
        if self._direction < 0 and self._deep(cadence_rpm, power_w):
            return c.fast_dwell_s  # ADR 0046: far too heavy, react after 1 s
        very_high = power_w is not None and power_w > c.very_high_power_w
        if cadence_rpm > c.fast_upshift_above_rpm and not very_high:
            return c.fast_dwell_s
        beyond = cadence_rpm > c.upshift_above_rpm or cadence_rpm < self._downshift_below(power_w)
        if not beyond and self._direction > 0:
            # ADR 0040: an anticipated upshift waits 0.5 s; only very high power slows it down.
            factor = c.very_high_power_dwell_factor if very_high else 1.0
            return c.anticipate_upshift_dwell_s * factor
        if not beyond:
            dwell = c.anticipate_dwell_s
        elif self._trend_towards(self._direction):
            dwell = min(c.dwell_s, 1.5 * c.anticipate_dwell_s)
        else:
            dwell = c.dwell_s
        if power_w is None:
            return dwell
        if power_w > c.very_high_power_w and self._direction > 0:
            # ADR 0045: only upshifts wait longer; a rider grinding above 250 W needs a lighter
            # gear at once.
            return dwell * c.very_high_power_dwell_factor
        if power_w >= c.high_power_w:
            return dwell * c.high_power_dwell_factor
        if power_w < c.desired_power_w:
            # Low power: reluctant to go lighter, but glad to go heavier.
            factor = c.low_power_dwell_factor if self._direction < 0 \
                else c.low_power_upshift_dwell_factor
            return dwell * factor
        return dwell

    def _decide(self, now_s: float, cadence_rpm: float, power_w: float | None, gear: int,
                ratios: tuple[float, ...]) -> int:
        c = self.config
        if self._direction == 0 or self._since is None:
            return 0
        if now_s - self._since < self._dwell(cadence_rpm, power_w) or not self._ready(now_s):
            return 0
        if self._climb:
            steps = c.climb_max_step if self._grade_change_pct >= c.strong_grade_change_pct else 1
            if self._deep(cadence_rpm, power_w):
                steps = max(steps, c.deep_max_step)  # ADR 0045: the climb keeps the deep step
            goal = gear
            for _ in range(steps):
                lighter = _distinct(goal, -1, ratios)
                if lighter is None:
                    break
                goal = lighter
            if goal == gear:
                return 0
            self._since = now_s
            self._history.clear()
            return self._shift(now_s, goal - gear)
        if self._power_floor and power_w is not None:
            goal = self._power_floor_gear(power_w, gear, ratios)
            if goal == gear:
                return 0
            self._floor_shift_s = now_s
            self._since = now_s
            self._history.clear()
            return self._shift(now_s, goal - gear)
        single = self._direction > 0 and power_w is not None and power_w > c.very_high_power_w
        step_config = c
        if self._direction > 0 and cadence_rpm > c.fast_upshift_above_rpm and not single:
            step_config = replace(c, max_step=c.fast_max_step)
        elif self._direction < 0 and self._deep(cadence_rpm, power_w):
            # ADR 0046: several gears lighter at once, also above 250 W (grinding uphill).
            single = False
            step_config = replace(c, max_step=c.deep_max_step)
        goal = target_gear(cadence_rpm=cadence_rpm, gear=gear, ratios=ratios,
                           direction=self._direction, single_step=single, config=step_config)
        if goal == gear:
            return 0
        if self._sustained:
            self._sustained_shift_s = now_s
        # The cadence answers the new gear: measure demand and trend afresh.
        self._since = now_s
        self._history.clear()
        return self._shift(now_s, goal - gear)

    def _deep(self, cadence_rpm: float, power_w: float | None) -> bool:
        """Far too heavy (ADR 0046): low cadence against at least the desired power."""
        c = self.config
        return cadence_rpm < c.deep_downshift_below_rpm and power_w is not None \
            and power_w >= c.desired_power_w

    def _power_floor_gear(self, power_w: float, gear: int, ratios: tuple[float, ...]) -> int:
        """Heavier gear towards the desired power, one to power_floor_max_step ratios away."""
        c = self.config
        wanted = ratios[gear - 1] * self.power_floor_w / max(power_w, 1.0)
        goal, other = gear, gear
        for _ in range(c.power_floor_max_step):
            nxt = _distinct(other, 1, ratios)
            if nxt is None:
                break
            other = nxt
            if goal != gear and ratios[other - 1] > wanted:
                break
            goal = other
        return goal

    def _ready(self, now_s: float) -> bool:
        last = self._last_shift_s
        return last is None or now_s - last >= self.config.min_interval_s

    def _shift(self, now_s: float, step: int) -> int:
        self._last_shift_s = now_s
        return step
