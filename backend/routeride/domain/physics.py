"""Deterministic forward-only cycling physics; no trainer or framework dependencies."""

from dataclasses import dataclass
from math import atan, ceil, cos, isfinite, sin
from typing import Literal

GRAVITY_MPS2 = 9.80665
MAX_DURATION_S = 10.0
MAX_POWER_W = 5000.0
MAX_GRADE_PCT = 100.0


def _range(name: str, value: float, low: float, high: float) -> None:
    if not isfinite(value) or not low <= value <= high:
        raise ValueError(f"{name} must be finite and within [{low}, {high}]")


@dataclass(frozen=True)
class PhysicsParameters:
    """Initial example parameters, not measured rider or hardware characteristics."""

    total_mass_kg: float = 85.0
    rotating_mass_kg: float = 2.0
    air_density_kg_m3: float = 1.225
    cda_m2: float = 0.4
    crr: float = 0.004
    wind_mps: float = 0.0
    efficiency: float = 0.97
    drive_speed_floor_mps: float = 1.0
    max_drive_force_n: float = 300.0
    max_substep_s: float = 0.02

    def __post_init__(self) -> None:
        _range("total_mass_kg", self.total_mass_kg, 20, 500)
        _range("rotating_mass_kg", self.rotating_mass_kg, 0, 100)
        _range("air_density_kg_m3", self.air_density_kg_m3, 0, 2)
        _range("cda_m2", self.cda_m2, 0, 2)
        _range("crr", self.crr, 0, 0.1)
        _range("wind_mps", self.wind_mps, -50, 50)
        _range("efficiency", self.efficiency, 0, 1)
        if self.efficiency == 0:
            raise ValueError("efficiency must be positive")
        _range("drive_speed_floor_mps", self.drive_speed_floor_mps, 0.1, 5)
        _range("max_drive_force_n", self.max_drive_force_n, 1, 2000)
        _range("max_substep_s", self.max_substep_s, 0.001, 0.1)

    @property
    def effective_mass_kg(self) -> float:
        return self.total_mass_kg + self.rotating_mass_kg


@dataclass(frozen=True)
class MotionState:
    speed_mps: float = 0.0
    distance_m: float = 0.0

    def __post_init__(self) -> None:
        if not isfinite(self.speed_mps) or self.speed_mps < 0:
            raise ValueError("speed_mps must be finite and nonnegative")
        if not isfinite(self.distance_m) or self.distance_m < 0:
            raise ValueError("distance_m must be finite and nonnegative")


@dataclass(frozen=True)
class Forces:
    gravity_n: float
    rolling_n: float
    aerodynamic_n: float
    drive_n: float

    @property
    def net_n(self) -> float:
        return self.drive_n - self.gravity_n - self.rolling_n - self.aerodynamic_n


@dataclass(frozen=True)
class PhysicsResult:
    state: MotionState
    integrated_s: float
    blocked_reason: Literal["missing_power", "missing_grade"] | None


DEFAULT_PARAMETERS = PhysicsParameters()


def forces(
    speed_mps: float,
    power_w: float,
    grade_pct: float,
    parameters: PhysicsParameters = DEFAULT_PARAMETERS,
) -> Forces:
    """Positive wind is a headwind; negative resistance can propel the rider."""
    if not isfinite(speed_mps) or speed_mps < 0:
        raise ValueError("speed_mps must be finite and nonnegative")
    _range("power_w", power_w, 0, MAX_POWER_W)
    _range("grade_pct", grade_pct, -MAX_GRADE_PCT, MAX_GRADE_PCT)
    angle = atan(grade_pct / 100)
    weight_n = parameters.total_mass_kg * GRAVITY_MPS2
    relative_air_mps = speed_mps + parameters.wind_mps
    result = Forces(
        gravity_n=weight_n * sin(angle),
        rolling_n=parameters.crr * weight_n * cos(angle),
        aerodynamic_n=(
            0.5
            * parameters.air_density_kg_m3
            * parameters.cda_m2
            * relative_air_mps
            * abs(relative_air_mps)
        ),
        drive_n=min(
            parameters.max_drive_force_n,
            parameters.efficiency * power_w / max(speed_mps, parameters.drive_speed_floor_mps),
        ),
    )
    if not all(
        isfinite(value)
        for value in (
            result.gravity_n,
            result.rolling_n,
            result.aerodynamic_n,
            result.drive_n,
            result.net_n,
        )
    ):
        raise ValueError("Forces exceed finite numerical range")
    return result


def advance(
    state: MotionState,
    duration_s: float,
    power_w: float | None,
    grade_pct: float | None,
    parameters: PhysicsParameters = DEFAULT_PARAMETERS,
) -> PhysicsResult:
    """Advance with constant inputs; missing data freezes motion, never means zero watts."""
    _range("duration_s", duration_s, 0, MAX_DURATION_S)
    if power_w is not None:
        _range("power_w", power_w, 0, MAX_POWER_W)
    if grade_pct is not None:
        _range("grade_pct", grade_pct, -MAX_GRADE_PCT, MAX_GRADE_PCT)
    if power_w is None:
        return PhysicsResult(state, 0, "missing_power")
    if grade_pct is None:
        return PhysicsResult(state, 0, "missing_grade")
    if duration_s == 0:
        return PhysicsResult(state, 0, None)
    count = ceil(duration_s / parameters.max_substep_s)
    step_s = duration_s / count
    speed = state.speed_mps
    distance = state.distance_m
    for _ in range(count):
        acceleration = forces(speed, power_w, grade_pct, parameters).net_n / (
            parameters.effective_mass_kg
        )
        next_speed = speed + acceleration * step_s
        if next_speed <= 0:
            # Integrate only the moving fraction; never add a full step after stopping.
            moving_s = speed / -acceleration if speed > 0 and acceleration < 0 else 0.0
            distance += 0.5 * speed * moving_s
            speed = 0.0
        else:
            distance += 0.5 * (speed + next_speed) * step_s
            speed = next_speed
    return PhysicsResult(MotionState(speed, distance), duration_s, None)
