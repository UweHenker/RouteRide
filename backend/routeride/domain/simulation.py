"""Simulation without a trainer (#216, ADR 0052): allowed time-lapse factors, independent of I/O."""

# Virtual seconds per real second. 1 is real time; 10 lets a one-hour ride pass in six minutes.
SIMULATION_SPEEDS: tuple[int, ...] = (1, 2, 5, 10)


class InvalidSimulationSpeed(ValueError):
    """The requested factor is not one of SIMULATION_SPEEDS."""


def validate_speed(speed: object) -> int:
    if type(speed) is not int or speed not in SIMULATION_SPEEDS:
        raise InvalidSimulationSpeed(f"Simulation speed must be one of {SIMULATION_SPEEDS}")
    return speed
