"""Stationary FTMS power programme with confirmed five-watt transitions."""

from dataclasses import dataclass

MAX_POWER_W = 200
MAX_TORQUE_NM = 30.0
STEP_W = 5
STEP_INTERVAL_S = 1.0
# Plateaus with hold durations after the plateau target is acknowledged.
# 200 W is deliberately short; the other stages leave time for ERG to settle.
PROGRAMME: tuple[tuple[int, float], ...] = ((100, 180.0), (150, 180.0), (200, 60.0), (150, 120.0))
PLATEAUS_W = tuple(target for target, _ in PROGRAMME)

# Cadence/measured-power limits. A short excursion is tolerated for GRACE_S so a single
# pedal surge does not abort a ten-minute test; the hard limits still stop immediately.
START_MIN_CADENCE_RPM = 70
MIN_CADENCE_RPM = 65
MAX_CADENCE_RPM = 110
HARD_MIN_CADENCE_RPM = 55
HARD_MAX_CADENCE_RPM = 120
MAX_MEASURED_POWER_W = 230
HARD_MAX_MEASURED_POWER_W = 260
GRACE_S = 3.0


@dataclass(frozen=True)
class Step:
    target_w: int
    hold_s: float
    phase: str
    stage: int


def _steps() -> tuple[Step, ...]:
    steps: list[Step] = []
    previous = 0
    for stage, (target, hold_s) in enumerate(PROGRAMME, start=1):
        increment = STEP_W if target > previous else -STEP_W
        steps.extend(Step(w, STEP_INTERVAL_S, f"ramp_{stage}", stage)
                     for w in range(previous + increment, target, increment))
        steps.append(Step(target, hold_s, f"hold_{stage}", stage))
        previous = target
    return tuple(steps)


STEPS = _steps()
NOMINAL_SECONDS = STEP_INTERVAL_S + sum(step.hold_s for step in STEPS)
# Wall-clock watchdog: nominal programme plus margin for acknowledgement latency
# (up to ~50 commands); the test never runs longer than this.
MAX_SECONDS = 720.0

# Evaluation of each hold: samples after SETTLE_S are compared with the target.
# KICKR CORE 2 is specified at +/-2 % power accuracy; ERG control adds rider variability.
SETTLE_S = 10.0
TOLERANCE_PCT = 5.0
TOLERANCE_MIN_W = 5.0


@dataclass
class StageResult:
    stage: int
    target_w: int
    samples: int = 0
    sum_w: float = 0.0
    min_w: float | None = None
    max_w: float | None = None

    def add(self, power_w: float) -> None:
        self.samples += 1
        self.sum_w += power_w
        self.min_w = power_w if self.min_w is None else min(self.min_w, power_w)
        self.max_w = power_w if self.max_w is None else max(self.max_w, power_w)

    def report(self) -> dict[str, object]:
        mean = self.sum_w / self.samples if self.samples else None
        tolerance = max(self.target_w * TOLERANCE_PCT / 100, TOLERANCE_MIN_W)
        return {
            "stage": self.stage, "target_w": self.target_w, "samples": self.samples,
            "mean_w": None if mean is None else round(mean, 1),
            "min_w": self.min_w, "max_w": self.max_w,
            "deviation_w": None if mean is None else round(mean - self.target_w, 1),
            "tolerance_w": tolerance,
            "within_tolerance": None if mean is None else abs(mean - self.target_w) <= tolerance,
        }
