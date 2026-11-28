"""Manual synthetic telemetry values; these limits are not device capabilities."""

from dataclasses import dataclass
from math import isfinite

MAX_MOCK_POWER_W = 1000.0
MAX_MOCK_CADENCE_RPM = 220.0


@dataclass(frozen=True)
class MockInputs:
    power_w: float
    cadence_rpm: float

    def __post_init__(self) -> None:
        for name, upper in (
            ("power_w", MAX_MOCK_POWER_W),
            ("cadence_rpm", MAX_MOCK_CADENCE_RPM),
        ):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
                or not 0 <= value <= upper
            ):
                raise ValueError(f"Invalid mock {name}")
