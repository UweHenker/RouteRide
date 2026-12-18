"""Pure road-load planning, separate from motion integration and FTMS writes.

A zero cadence is a measured stopped crank, not an absent sensor. Physical
power control unloads below its operating cadence without pausing the ride.
Only the caller may commit a plan after its transport acknowledgement.
"""

from dataclasses import replace
from math import isfinite, pi

from routeride.domain.load_strategy import (
    FTMS_COAST_HOLD_S,
    FTMS_GEAR_LOAD_LIMITS,
    FTMS_GEAR_POWER_RATE_W_S,
    MOCK_LOAD_LIMITS,
    LoadTarget,
    calculate_load,
)
from routeride.domain.physics import PhysicsParameters


def plan_gear_load(
    *,
    speed_mps: float,
    grade_pct: float,
    cadence_rpm: float,
    gear_ratio: float,
    parameters: PhysicsParameters,
    previous_torque_nm: float,
    previous_power_w: float,
    duration_s: float,
    physical: bool,
    acceleration_mps2: float = 0.0,
) -> LoadTarget:
    limits = FTMS_GEAR_LOAD_LIMITS if physical else MOCK_LOAD_LIMITS
    if not isfinite(previous_power_w) or not 0 <= previous_power_w <= limits.max_power_w:
        raise ValueError("Invalid previously accepted load power")
    target = calculate_load(
        speed_mps=speed_mps, grade_pct=grade_pct, cadence_rpm=cadence_rpm,
        gear_ratio=gear_ratio, parameters=parameters,
        previous_torque_nm=previous_torque_nm, duration_s=duration_s,
        # Inertia is already integrated in the virtual motion. Feeding its
        # deceleration into the real brake cancels the uphill force.
        acceleration_mps2=0.0 if physical else acceleration_mps2, limits=limits,
    )
    if not physical:
        return target
    if cadence_rpm < limits.low_cadence_rpm:
        return replace(
            target, command_torque_nm=0.0, target_power_w=0.0,
            limited_by=tuple(dict.fromkeys((*target.limited_by, "coasting"))),
        )
    power_w = min(target.target_power_w, previous_power_w + FTMS_GEAR_POWER_RATE_W_S * duration_s)
    if power_w < target.target_power_w:
        return replace(
            target, target_power_w=power_w,
            command_torque_nm=power_w / (cadence_rpm / 60 * 2 * pi),
            limited_by=tuple(dict.fromkeys((*target.limited_by, "rate_limit"))),
        )
    return target


def resume_power_w(*, held_power_w: float, coasting_s: float, cadence_rpm: float) -> float:
    """Power ramp start after coasting (ADR 0021).

    Within FTMS_COAST_HOLD_S the ramp resumes at the held value, capped by the
    torque limit at the new cadence so a slow restart never meets a heavy load.
    After the hold time the build-up starts from zero.
    """
    values = (held_power_w, coasting_s, cadence_rpm)
    if not all(isfinite(v) and v >= 0 for v in values):
        raise ValueError("Invalid coasting resume input")
    if coasting_s > FTMS_COAST_HOLD_S:
        return 0.0
    omega_rad_s = cadence_rpm / 60 * 2 * pi
    return min(held_power_w, FTMS_GEAR_LOAD_LIMITS.max_torque_nm * omega_rad_s,
               FTMS_GEAR_LOAD_LIMITS.max_power_w)
