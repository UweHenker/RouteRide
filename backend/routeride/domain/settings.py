"""Validated personal training settings, independent of API and persistence."""

from dataclasses import dataclass, replace
from math import isfinite

from routeride.domain.physics import DEFAULT_PARAMETERS, PhysicsParameters


class SettingsConflict(ValueError):
    pass


class SettingsUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class TrainingSettings:
    rider_mass_kg: float = 75.0
    bike_mass_kg: float = 10.0
    crr: float = 0.004
    grade_factor: float = 1.0

    def __post_init__(self) -> None:
        bounds = {
            "rider_mass_kg": (20, 400),
            "bike_mass_kg": (1, 100),
            "crr": (0, 0.02),
            "grade_factor": (0, 2),
        }
        for name, (low, high) in bounds.items():
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not isfinite(value)
                or not low <= value <= high
            ):
                raise ValueError(f"Invalid {name}")

    @property
    def total_mass_kg(self) -> float:
        return self.rider_mass_kg + self.bike_mass_kg

    def physics(self, base: PhysicsParameters = DEFAULT_PARAMETERS) -> PhysicsParameters:
        return replace(base, total_mass_kg=self.total_mass_kg, crr=self.crr)


@dataclass(frozen=True)
class SettingsSnapshot(TrainingSettings):
    revision: int = 0

    def __post_init__(self) -> None:
        super().__post_init__()
        if type(self.revision) is not int or not 0 <= self.revision < 2**53:
            raise ValueError("Invalid settings revision")
