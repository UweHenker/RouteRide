"""Stationary FTMS power programme with confirmed five-watt transitions."""

MAX_SECONDS = 180.0
MAX_POWER_W = 200
MAX_TORQUE_NM = 30.0
MAX_MEASURED_POWER_W = 230
START_MIN_CADENCE_RPM = 70
MIN_CADENCE_RPM = 65
MAX_CADENCE_RPM = 110
STEP_W = 5
PLATEAUS_W = (100, 150, 200, 150)
HOLD_SECONDS = 20.0


def _steps() -> tuple[tuple[int, float, str], ...]:
    steps = []
    previous = 0
    for stage, target in enumerate(PLATEAUS_W, start=1):
        increment = STEP_W if target > previous else -STEP_W
        steps.extend((w, 1.0, f"ramp_{stage}")
                     for w in range(previous + increment, target, increment))
        steps.append((target, HOLD_SECONDS, f"hold_{stage}"))
        previous = target
    return tuple(steps)


STEPS = _steps()
