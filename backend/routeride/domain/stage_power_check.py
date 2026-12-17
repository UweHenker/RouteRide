"""Standalone four-stage KICKR power check (#139): programme, safety and evaluation.

Pure domain logic without Bluetooth, FastAPI or console access. Limits are those of the
integrated power-step test (ADR 0019); only the hold durations are shorter (ADR 0020).
"""

from dataclasses import dataclass
from math import pi

from routeride.domain import fixed_power_test as limits

# Each plateau is held for HOLD_S from the FTMS acknowledgement of its target.
HOLD_S = 15.0
PLATEAUS_W: tuple[int, ...] = (100, 150, 200, 150)
STEP_W = limits.STEP_W
STEP_INTERVAL_S = limits.STEP_INTERVAL_S
MAX_POWER_W = limits.MAX_POWER_W
MAX_TORQUE_NM = limits.MAX_TORQUE_NM

START_MIN_CADENCE_RPM = limits.START_MIN_CADENCE_RPM
MIN_CADENCE_RPM = limits.MIN_CADENCE_RPM
MAX_CADENCE_RPM = limits.MAX_CADENCE_RPM
HARD_MIN_CADENCE_RPM = limits.HARD_MIN_CADENCE_RPM
HARD_MAX_CADENCE_RPM = limits.HARD_MAX_CADENCE_RPM
MAX_MEASURED_POWER_W = limits.MAX_MEASURED_POWER_W
HARD_MAX_MEASURED_POWER_W = limits.HARD_MAX_MEASURED_POWER_W
GRACE_S = limits.GRACE_S

# A measurement older than this, or a gap in power/cadence this long, aborts the test.
STALE_S = 3.0
# Samples of a 15-s plateau are evaluated after ERG had this long to settle.
SETTLE_S = 5.0
TOLERANCE_PCT = limits.TOLERANCE_PCT
TOLERANCE_MIN_W = limits.TOLERANCE_MIN_W


@dataclass(frozen=True)
class Step:
    target_w: int
    hold_s: float
    stage: int
    plateau: bool


def build_steps(
    plateaus_w: tuple[int, ...] = PLATEAUS_W, hold_s: float = HOLD_S
) -> tuple[Step, ...]:
    """Ramps of STEP_W per STEP_INTERVAL_S from 0 W, then one plateau step per stage."""
    if any(target <= 0 or target > MAX_POWER_W or target % STEP_W for target in plateaus_w):
        raise ValueError("Plateaus must be positive multiples of the ramp step within the limit")
    steps: list[Step] = []
    previous = 0
    for stage, target in enumerate(plateaus_w, start=1):
        increment = STEP_W if target > previous else -STEP_W
        steps.extend(Step(power_w, STEP_INTERVAL_S, stage, False)
                     for power_w in range(previous + increment, target, increment))
        steps.append(Step(target, hold_s, stage, True))
        previous = target
    return tuple(steps)


STEPS = build_steps()
NOMINAL_S = sum(step.hold_s for step in STEPS)
# Wall-clock watchdog: nominal programme plus acknowledgement latency for every command.
MAX_S = 300.0


def remaining_s(steps: tuple[Step, ...], index: int, elapsed_in_step_s: float) -> float:
    """Nominal remaining programme time; acknowledgement latency is not predicted."""
    if index >= len(steps):
        return 0.0
    current = max(0.0, steps[index].hold_s - elapsed_in_step_s)
    return current + sum(step.hold_s for step in steps[index + 1:])


def power_range_problem(
    power_range: dict[str, int] | None, plateaus_w: tuple[int, ...] = PLATEAUS_W
) -> str | None:
    """Reason code if the trainer cannot represent every programme target exactly."""
    if power_range is None:
        return "power_range_missing"
    maximum, increment = power_range["maximum_w"], power_range["increment_w"]
    if power_range["minimum_w"] > STEP_W:
        return "power_range_minimum_too_high"
    if maximum < max(plateaus_w):
        return "power_range_maximum_too_low"
    if increment <= 0 or STEP_W % increment:
        return "power_range_increment_unsuitable"
    return None


def crank_torque_nm(power_w: float, cadence_rpm: float) -> float:
    return power_w * 60 / (2 * pi * cadence_rpm)


@dataclass(frozen=True)
class Measurement:
    received_at_s: float
    power_w: int | None
    cadence_rpm: float | None


@dataclass(frozen=True)
class SafetyVerdict:
    abort_reason: str | None = None
    # A soft limit or the torque guard is currently violated: send no new target.
    hold_back: bool = False


class SafetyMonitor:
    """Hard limits abort at once, soft limits after GRACE_S, stale/missing data after STALE_S."""

    def __init__(self, started_at_s: float) -> None:
        self._last_complete_s = started_at_s
        self._soft_since: dict[str, float] = {}

    def check(self, measurement: Measurement | None, now_s: float,
              next_target_w: int | None = None) -> SafetyVerdict:
        if measurement is None or now_s - measurement.received_at_s > STALE_S:
            if now_s - self._last_complete_s > STALE_S:
                return SafetyVerdict("telemetry_stale")
            return SafetyVerdict(hold_back=True)
        power, cadence = measurement.power_w, measurement.cadence_rpm
        if power is None or cadence is None:
            if now_s - self._last_complete_s > STALE_S:
                return SafetyVerdict("telemetry_missing")
            return SafetyVerdict(hold_back=True)
        self._last_complete_s = max(self._last_complete_s, measurement.received_at_s)
        if cadence < HARD_MIN_CADENCE_RPM or cadence > HARD_MAX_CADENCE_RPM:
            return SafetyVerdict("cadence_hard_limit")
        if power > HARD_MAX_MEASURED_POWER_W:
            return SafetyVerdict("power_hard_limit")
        violations = {
            "cadence_soft_limit": not MIN_CADENCE_RPM <= cadence <= MAX_CADENCE_RPM,
            "power_soft_limit": power > MAX_MEASURED_POWER_W,
        }
        for reason, violated in violations.items():
            if not violated:
                self._soft_since.pop(reason, None)
                continue
            since = self._soft_since.setdefault(reason, now_s)
            if now_s - since >= GRACE_S:
                return SafetyVerdict(reason)
        torque_exceeded = next_target_w is not None and (
            cadence <= 0 or crank_torque_nm(next_target_w, cadence) > MAX_TORQUE_NM
        )
        return SafetyVerdict(hold_back=any(violations.values()) or torque_exceeded)


def start_problem(measurement: Measurement | None, now_s: float) -> str | None:
    """The load is only applied to a rider pedalling steadily within the soft window."""
    if measurement is None or now_s - measurement.received_at_s > STALE_S:
        return "telemetry_stale"
    if measurement.cadence_rpm is None:
        return "telemetry_missing"
    if not START_MIN_CADENCE_RPM <= measurement.cadence_rpm <= MAX_CADENCE_RPM:
        return "start_cadence"
    return None


@dataclass
class StageResult:
    stage: int
    target_w: int
    samples: int = 0
    sum_w: float = 0.0
    min_w: int | None = None
    max_w: int | None = None

    def add(self, power_w: int) -> None:
        self.samples += 1
        self.sum_w += power_w
        self.min_w = power_w if self.min_w is None else min(self.min_w, power_w)
        self.max_w = power_w if self.max_w is None else max(self.max_w, power_w)

    def report(self) -> dict[str, object]:
        mean = self.sum_w / self.samples if self.samples else None
        tolerance = max(self.target_w * TOLERANCE_PCT / 100, TOLERANCE_MIN_W)
        return {
            "stage": self.stage, "target_w": self.target_w, "samples": self.samples,
            "evaluated_after_s": SETTLE_S,
            "mean_w": None if mean is None else round(mean, 1),
            "min_w": self.min_w, "max_w": self.max_w,
            "deviation_w": None if mean is None else round(mean - self.target_w, 1),
            "tolerance_w": tolerance,
            "within_tolerance": None if mean is None else abs(mean - self.target_w) <= tolerance,
        }
