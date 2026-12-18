"""Crank-torque load model independent of trainer transport."""

from dataclasses import dataclass
from math import isfinite, pi

from routeride.domain.physics import PhysicsParameters, forces


@dataclass(frozen=True)
class LoadLimits:
    max_torque_nm: float = 25.0
    max_power_w: float = 300.0
    torque_rate_nm_s: float = 5.0
    wheel_radius_m: float = 0.35
    low_cadence_rpm: float = 20.0
    # ADR 0035: on a descent only this share of the downhill pull lightens the load (like a 50 %
    # trainer difficulty). Full gravity left every gear below 26 without load from -2 %.
    descent_gravity_factor: float = 0.5

    def __post_init__(self) -> None:
        bounds = {
            "max_torque_nm": (0, 45),
            "max_power_w": (0, 300),
            "torque_rate_nm_s": (0, 5),
            "wheel_radius_m": (0.1, 1),
            "low_cadence_rpm": (1, 60),
            "descent_gravity_factor": (0, 1),
        }
        for name, (low, high) in bounds.items():
            v = getattr(self, name)
            if (
                isinstance(v, bool)
                or not isinstance(v, (float, int))
                or not isfinite(v)
                or not low < v <= high
            ):
                raise ValueError("Invalid mock load limits")


MOCK_LOAD_LIMITS = LoadLimits()
# ADR 0021: 5 Nm/s lets the 20 W/s power ramp govern the build-up (0 -> 200 W in about 10 s).
FTMS_GEAR_LOAD_LIMITS = LoadLimits(max_torque_nm=45, max_power_w=300, torque_rate_nm_s=5)
FTMS_GEAR_POWER_RATE_W_S = 20.0
# ADR 0021: route grade entering the physical gear load, and the coasting hold time.
FTMS_GEAR_GRADE_LIMIT_PCT = 10.0
FTMS_COAST_HOLD_S = 10.0


@dataclass(frozen=True)
class LoadTarget:
    raw_torque_nm: float
    command_torque_nm: float
    target_power_w: float
    cadence_factor: float
    limited_by: tuple[str, ...]
    requested_power_w: float | None = None

    def __post_init__(self) -> None:
        if self.requested_power_w is not None and (
            not isfinite(self.requested_power_w) or self.requested_power_w < 0
        ):
            raise ValueError("Invalid requested road power")
        values = (
            self.raw_torque_nm,
            self.command_torque_nm,
            self.target_power_w,
            self.cadence_factor,
        )
        if any(
            isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(v) or v < 0
            for v in values
        ):
            raise ValueError("Invalid mock load target")
        if (
            self.command_torque_nm > max(MOCK_LOAD_LIMITS.max_torque_nm,
                                         FTMS_GEAR_LOAD_LIMITS.max_torque_nm)
            or self.target_power_w > MOCK_LOAD_LIMITS.max_power_w + 1e-9
            or self.cadence_factor > 1
        ):
            raise ValueError("Mock load target exceeds software limits")


def calculate_load(
    *,
    speed_mps: float,
    grade_pct: float,
    cadence_rpm: float,
    gear_ratio: float,
    parameters: PhysicsParameters,
    previous_torque_nm: float,
    duration_s: float,
    acceleration_mps2: float = 0.0,
    limits: LoadLimits = MOCK_LOAD_LIMITS,
) -> LoadTarget:
    values = (
        speed_mps,
        grade_pct,
        cadence_rpm,
        gear_ratio,
        previous_torque_nm,
        duration_s,
        acceleration_mps2,
    )
    if any(
        isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(v) for v in values
    ):
        raise ValueError("Load inputs must be finite numbers")
    if (
        speed_mps < 0
        or cadence_rpm < 0
        or gear_ratio <= 0
        or not 0 <= previous_torque_nm <= limits.max_torque_nm
        or not 0 <= duration_s <= 5
    ):
        raise ValueError("Load input outside model range")
    # ADR 0030: the crank drives the bike at the speed the gear gives at this cadence (pedal
    # speed), so the road load is taken at that speed. On a descent a heavy gear then meets the
    # air drag of the faster speed instead of the near-zero net force at the coasting speed;
    # a light gear that spins slower than the bike freewheels (no load), like on the road.
    pedal_speed_mps = cadence_rpm / 60 * 2 * pi * limits.wheel_radius_m * gear_ratio
    road = forces(pedal_speed_mps, 0, grade_pct, parameters)
    gravity_n = road.gravity_n
    if gravity_n < 0:
        gravity_n *= limits.descent_gravity_factor
    resistance = (
        gravity_n
        + road.rolling_n
        + road.aerodynamic_n
        + parameters.effective_mass_kg * acceleration_mps2
    )
    if not isfinite(resistance):
        raise ValueError("Load force exceeds finite model range")
    raw = max(0.0, resistance * limits.wheel_radius_m * gear_ratio / parameters.efficiency)
    if not isfinite(raw):
        raise ValueError("Load exceeds finite model range")
    flags: list[str] = []
    if resistance < 0:
        flags.append("downhill")
    factor = min(1.0, cadence_rpm / limits.low_cadence_rpm)
    if factor < 1:
        flags.append("low_cadence")
    desired = raw * factor
    if desired > limits.max_torque_nm:
        flags.append("torque_limit")
    desired = min(limits.max_torque_nm, desired)
    omega = cadence_rpm / 60 * (2 * pi)
    power_cap = limits.max_power_w / omega if omega > 0 else 0.0
    if desired > power_cap:
        flags.append("power_limit")
    desired = min(desired, power_cap)
    change = limits.torque_rate_nm_s * duration_s
    commanded = min(previous_torque_nm + change, max(previous_torque_nm - change, desired))
    if abs(commanded - desired) > 1e-12:
        flags.append("rate_limit")
    # Safety caps override a downward ramp; a stopped crank never receives torque.
    ramped = commanded
    commanded = min(commanded, limits.max_torque_nm, power_cap)
    if cadence_rpm == 0 or resistance <= 0:
        commanded = 0.0
    if commanded < ramped - 1e-12:
        flags.append("safety_reduction")
    return LoadTarget(raw, commanded, commanded * omega, factor, tuple(flags), raw * omega)
