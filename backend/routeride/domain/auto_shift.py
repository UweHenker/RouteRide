"""Automatic virtual gear selection by cadence (ADR 0023). Pure logic, no trainer access."""

from dataclasses import dataclass
from math import isfinite

DEFAULT_BAND_RPM = (80.0, 95.0)
BAND_LOW_LIMITS_RPM = (50.0, 105.0)
MANUAL_HOLD_S = 15.0
DWELL_S = 2.0
MIN_INTERVAL_S = 1.5
COAST_RPM = 20.0
STOPPED_MPS = 0.5


@dataclass(frozen=True)
class CadenceBand:
    low_rpm: float = DEFAULT_BAND_RPM[0]
    high_rpm: float = DEFAULT_BAND_RPM[1]

    def __post_init__(self) -> None:
        low, high = self.low_rpm, self.high_rpm
        if not (isfinite(low) and isfinite(high)) or not (
            BAND_LOW_LIMITS_RPM[0] <= low <= BAND_LOW_LIMITS_RPM[1] and low < high <= 150
        ):
            raise ValueError("Invalid cadence band")


class AutoShift:
    """Returns -1, 0 or +1 per telemetry tick. Feed only ticks of a running ride."""

    def __init__(self, band: CadenceBand | None = None) -> None:
        self.band = band or CadenceBand()
        self._above_since: float | None = None
        self._below_since: float | None = None
        self._last_shift_s: float | None = None

    def reset(self) -> None:
        self._above_since = None
        self._below_since = None

    def update(
        self,
        *,
        now_s: float,
        cadence_rpm: float,
        speed_mps: float,
        gear: int,
        start_gear: int,
        min_gear: int = 1,
        max_gear: int = 24,
    ) -> int:
        if not isfinite(now_s) or not isfinite(cadence_rpm):
            raise ValueError("Auto shift needs finite time and cadence")
        if cadence_rpm < COAST_RPM:
            self.reset()
            if speed_mps < STOPPED_MPS and gear > start_gear:
                return self._shift(now_s, start_gear - gear)
            return 0
        if cadence_rpm > self.band.high_rpm:
            self._below_since = None
            self._above_since = now_s if self._above_since is None else self._above_since
            if now_s - self._above_since >= DWELL_S and gear < max_gear and self._ready(now_s):
                self._above_since = now_s
                return self._shift(now_s, 1)
            return 0
        if cadence_rpm < self.band.low_rpm:
            self._above_since = None
            self._below_since = now_s if self._below_since is None else self._below_since
            if now_s - self._below_since >= DWELL_S and gear > min_gear and self._ready(now_s):
                self._below_since = now_s
                return self._shift(now_s, -1)
            return 0
        self.reset()
        return 0

    def match(
        self, *, now_s: float, cadence_rpm: float, gear: int, ratios: tuple[float, ...]
    ) -> int:
        """Step to the gear whose cadence at the same road speed is nearest the band centre.

        Used once when the automatic gearbox takes over again: no dwell, several gears at once.
        Returns 0 when coasting or already inside the band.
        """
        if not isfinite(now_s) or not isfinite(cadence_rpm):
            raise ValueError("Auto shift needs finite time and cadence")
        if not 1 <= gear <= len(ratios):
            raise ValueError("Gear outside the gearbox")
        self.reset()
        if cadence_rpm < COAST_RPM or self.band.low_rpm <= cadence_rpm <= self.band.high_rpm:
            return 0
        centre = (self.band.low_rpm + self.band.high_rpm) / 2
        wheel = cadence_rpm * ratios[gear - 1]
        best = min(range(1, len(ratios) + 1),
                   key=lambda g: (abs(wheel / ratios[g - 1] - centre), abs(g - gear)))
        return self._shift(now_s, best - gear) if best != gear else 0

    def _ready(self, now_s: float) -> bool:
        return self._last_shift_s is None or now_s - self._last_shift_s >= MIN_INTERVAL_S

    def _shift(self, now_s: float, step: int) -> int:
        self._last_shift_s = now_s
        return step
