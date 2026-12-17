"""Finite diagnostic programme; no route physics or transport writes."""

MAX_SECONDS = 90.0
MAX_POWER_W = 100
MAX_TORQUE_NM = 15.0
START_MIN_CADENCE_RPM = 70
MIN_CADENCE_RPM = 65
MAX_CADENCE_RPM = 110
# Each confirmed target lasts at least this long. Never catch up by skipping steps.
STEPS = tuple(
    [(w, 10.0 if w == 50 else 1.0, 'ramp_50') for w in range(5, 51, 5)]
    + [(w, 30.0 if w == 100 else 1.0, 'ramp_100') for w in range(55, 101, 5)]
    + [(w, 10.0 if w == 50 else 1.0, 'return_50') for w in range(95, 49, -5)]
)
