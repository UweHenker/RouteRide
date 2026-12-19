"""Live averages since the start of a ride (#175), independent of I/O.

Same rules as the training balance (#73): only active riding time counts, a measured 0 W counts,
a missing value is not filled with zero.
"""

from dataclasses import dataclass
from math import isfinite


def _known(value: float | None) -> bool:
    return value is not None and isfinite(value) and value >= 0


@dataclass
class RideAverage:
    """Time-weighted mean of a measured value over the running intervals."""

    integral: float = 0.0
    measured_s: float = 0.0

    def add(self, duration_s: float, value: float | None) -> None:
        """Adds one running interval; zero or invalid durations and unknown values are ignored."""
        if not isfinite(duration_s) or duration_s <= 0 or not _known(value):
            return
        assert value is not None
        self.integral += duration_s * value
        self.measured_s += duration_s

    @property
    def average(self) -> float | None:
        return self.integral / self.measured_s if self.measured_s > 0 else None


def average_speed_mps(distance_m: float, elapsed_s: float) -> float | None:
    """Distance over active training time; None before anything was ridden."""
    if not (isfinite(distance_m) and isfinite(elapsed_s)) or distance_m < 0 or elapsed_s <= 0:
        return None
    return distance_m / elapsed_s
