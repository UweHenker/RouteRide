"""Automatic virtual gear selection by power (ADR 0023). Pure logic, no trainer access.

The automatic gearbox aims at about TARGET_POWER_W of model power (the road load of the current
gear at the current cadence, which scales with the gear ratio). Cadence limits take precedence:
above MAX_CADENCE_RPM it shifts heavier, below MIN_CADENCE_RPM lighter.
"""

from math import isfinite

TARGET_POWER_W = 100.0
POWER_TOLERANCE_W = 10.0
MAX_CADENCE_RPM = 90.0
MIN_CADENCE_RPM = 60.0
MANUAL_HOLD_S = 15.0
DWELL_S = 2.0
MIN_INTERVAL_S = 1.5
COAST_RPM = 20.0
STOPPED_MPS = 0.5


def _finite(*values: float) -> bool:
    return all(isfinite(v) for v in values)


def _scaled(power_w: float, ratios: tuple[float, ...], gear: int, other: int) -> float:
    """Model power in another gear at the same cadence and road speed."""
    return power_w * ratios[other - 1] / ratios[gear - 1]


def _next_distinct(gear: int, direction: int, ratios: tuple[float, ...]) -> int | None:
    """Nearest gear in the direction whose ratio differs; equal ratios change nothing."""
    other = gear + direction
    while 1 <= other <= len(ratios):
        if ratios[other - 1] != ratios[gear - 1]:
            return other
        other += direction
    return None


def desired_step(
    *, cadence_rpm: float, power_w: float | None, gear: int, ratios: tuple[float, ...]
) -> int:
    """Gear step for the current tick, before dwell and interval rules.

    Usually -1, 0 or +1; gears with the same ratio as the current one are skipped, so the step
    can be larger (ADR 0027).
    """
    if cadence_rpm > MAX_CADENCE_RPM:
        other = _next_distinct(gear, 1, ratios)
        return 0 if other is None else other - gear
    if cadence_rpm < MIN_CADENCE_RPM:
        other = _next_distinct(gear, -1, ratios)
        return 0 if other is None else other - gear
    if power_w is None or abs(power_w - TARGET_POWER_W) <= POWER_TOLERANCE_W:
        return 0
    found = _next_distinct(gear, 1 if power_w < TARGET_POWER_W else -1, ratios)
    if found is None:
        return 0
    other = found
    # Only shift when the neighbouring gear is closer to the target: no pendulum.
    closer = abs(_scaled(power_w, ratios, gear, other) - TARGET_POWER_W) < abs(
        power_w - TARGET_POWER_W
    )
    return other - gear if closer else 0


class AutoShift:
    """Returns a gear step per telemetry tick. Feed only ticks of a running ride."""

    def __init__(self) -> None:
        self._direction = 0
        self._since: float | None = None
        self._last_shift_s: float | None = None

    def reset(self) -> None:
        self._direction = 0
        self._since = None

    def update(
        self,
        *,
        now_s: float,
        cadence_rpm: float,
        speed_mps: float,
        power_w: float | None,
        gear: int,
        start_gear: int,
        ratios: tuple[float, ...],
    ) -> int:
        if not _finite(now_s, cadence_rpm, speed_mps) or (
            power_w is not None and not isfinite(power_w)
        ):
            raise ValueError("Auto shift needs finite inputs")
        if cadence_rpm < COAST_RPM:
            self.reset()
            if speed_mps < STOPPED_MPS and gear > start_gear:
                return self._shift(now_s, start_gear - gear)
            return 0
        direction = desired_step(cadence_rpm=cadence_rpm, power_w=power_w, gear=gear,
                                 ratios=ratios)
        if direction == 0:
            self.reset()
            return 0
        sign = 1 if direction > 0 else -1
        if sign != self._direction or self._since is None:
            self._direction, self._since = sign, now_s
        if now_s - self._since >= DWELL_S and self._ready(now_s):
            self._since = now_s
            return self._shift(now_s, direction)
        return 0

    def match(
        self,
        *,
        now_s: float,
        cadence_rpm: float,
        power_w: float | None,
        gear: int,
        ratios: tuple[float, ...],
    ) -> int:
        """Step straight to the fitting gear when the automatic gearbox takes over.

        No dwell, several gears at once. Cadence above the limit shifts at least one heavier,
        below the limit at least one lighter. Returns 0 when coasting or nothing fits better.
        """
        if not _finite(now_s, cadence_rpm) or (power_w is not None and not isfinite(power_w)):
            raise ValueError("Auto shift needs finite inputs")
        if not 1 <= gear <= len(ratios):
            raise ValueError("Gear outside the gearbox")
        self.reset()
        if cadence_rpm < COAST_RPM:
            return 0
        best = gear
        if power_w is not None and power_w > 0:
            best = min(range(1, len(ratios) + 1), key=lambda g: (
                abs(_scaled(power_w, ratios, gear, g) - TARGET_POWER_W), abs(g - gear)))
        heavier, lighter = _next_distinct(gear, 1, ratios), _next_distinct(gear, -1, ratios)
        if cadence_rpm > MAX_CADENCE_RPM and heavier is not None:
            best = max(best, heavier)
        elif cadence_rpm < MIN_CADENCE_RPM and lighter is not None:
            best = min(best, lighter)
        return self._shift(now_s, best - gear) if best != gear else 0

    def _ready(self, now_s: float) -> bool:
        return self._last_shift_s is None or now_s - self._last_shift_s >= MIN_INTERVAL_S

    def _shift(self, now_s: float, step: int) -> int:
        self._last_shift_s = now_s
        return step
