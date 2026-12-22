"""Simulation without a trainer (#216, ADR 0052): allowed time-lapse factors, independent of I/O."""

from math import pi

# Virtual seconds per real second. 1 is real time; 10 lets a one-hour ride pass in six minutes.
SIMULATION_SPEEDS: tuple[int, ...] = (1, 2, 5, 10)


class InvalidSimulationSpeed(ValueError):
    """The requested factor is not one of SIMULATION_SPEEDS."""


def validate_speed(speed: object) -> int:
    if type(speed) is not int or speed not in SIMULATION_SPEEDS:
        raise InvalidSimulationSpeed(f"Simulation speed must be one of {SIMULATION_SPEEDS}")
    return speed


# The virtual rider (#216 follow-up): constant effort, cadence from speed and gear like a bike.
SIMULATION_RIDER_POWER_W = 150.0
# Above this cadence the virtual rider stops pedalling and coasts, as a real rider in the top gear.
MAX_PEDALLING_CADENCE_RPM = 120.0


def rider_inputs(speed_mps: float, gear_ratio: float, wheel_radius_m: float) -> tuple[float, float]:
    """Power and cadence of the virtual rider at this speed in this gear.

    The cadence follows from the wheel: speed / (gear ratio × wheel circumference). So a climb in a
    hard gear drops the cadence and a descent raises it, and the automatic gearbox shifts as it
    does for a real rider. Too fast to pedal means coasting: 0 W at 0 rpm.
    """
    if not (speed_mps >= 0 and gear_ratio > 0 and wheel_radius_m > 0):
        raise ValueError("speed, gear ratio and wheel radius must be valid")
    cadence_rpm = speed_mps * 60 / (2 * pi * wheel_radius_m * gear_ratio)
    if cadence_rpm > MAX_PEDALLING_CADENCE_RPM:
        return 0.0, 0.0
    return SIMULATION_RIDER_POWER_W, cadence_rpm
