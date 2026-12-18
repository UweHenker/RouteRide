"""Immutable virtual gearing; no trainer commands or physics side effects.

The default gearbox follows the rider's real bike (ADR 0027): chainrings 26/36/48 and cassette
11-36, all 30 combinations sorted by ratio (chainring teeth / cog teeth). Several combinations
give the same ratio, so neighbouring gears may share a ratio, as on the real bike. Stored rides
and backups from before ADR 0027 use 24 strictly increasing gears and stay valid.
"""

from dataclasses import dataclass, replace
from math import isfinite

# (chainring, cog) in the order of the rider's table, lightest first.
DEFAULT_COMBINATIONS: tuple[tuple[int, int], ...] = (
    (26, 36), (26, 32), (26, 28), (36, 36), (26, 24), (36, 32), (26, 21), (36, 28),
    (48, 36), (26, 19), (36, 24), (48, 32), (26, 17), (36, 21), (48, 28), (26, 15),
    (36, 19), (26, 13), (48, 24), (36, 17), (48, 21), (26, 11), (36, 15), (48, 19),
    (36, 13), (48, 17), (48, 15), (36, 11), (48, 13), (48, 11),
)
GEAR_COUNT = len(DEFAULT_COMBINATIONS)
LEGACY_GEAR_COUNT = 24
GEAR_COUNTS = (LEGACY_GEAR_COUNT, GEAR_COUNT)
DEFAULT_RATIOS = tuple(front / rear for front, rear in DEFAULT_COMBINATIONS)
DEFAULT_START_GEAR = 10


def gear_number(value: int, count: int = GEAR_COUNT) -> int:
    if type(value) is not int or not 1 <= value <= count:
        raise ValueError(f"Gear must be an integer in [1, {count}]")
    return value


@dataclass(frozen=True)
class GearboxConfig:
    ratios: tuple[float, ...] = DEFAULT_RATIOS
    start_gear: int = DEFAULT_START_GEAR

    def __post_init__(self) -> None:
        ratios = tuple(self.ratios)
        if len(ratios) not in GEAR_COUNTS or any(
            isinstance(r, bool) or not isinstance(r, (int, float)) or not isfinite(r) or r <= 0
            for r in ratios
        ):
            raise ValueError("Exactly 24 or 30 finite positive ratios are required")
        if any(a > b for a, b in zip(ratios, ratios[1:], strict=False)):
            raise ValueError("Gear ratios must not decrease")
        if ratios[0] == ratios[-1]:
            raise ValueError("Gear ratios must not all be equal")
        gear_number(self.start_gear, len(ratios))
        object.__setattr__(self, "ratios", tuple(float(r) for r in ratios))

    @property
    def gear_count(self) -> int:
        return len(self.ratios)


DEFAULT_GEARBOX = GearboxConfig()


@dataclass(frozen=True)
class GearboxState:
    config: GearboxConfig
    number: int

    def __post_init__(self) -> None:
        gear_number(self.number, self.config.gear_count)

    @classmethod
    def start(cls, config: GearboxConfig = DEFAULT_GEARBOX) -> "GearboxState":
        return cls(config, config.start_gear)

    @property
    def ratio(self) -> float:
        """Crank revolutions to virtual-wheel revolutions, dimensionless."""
        return self.config.ratios[self.number - 1]

    def select(self, number: int) -> "GearboxState":
        return replace(self, number=gear_number(number, self.config.gear_count))

    def shift(self, direction: int) -> "GearboxState":
        if type(direction) is not int or direction not in {-1, 1}:
            raise ValueError("Shift direction must be -1 or +1")
        return self.select(min(self.config.gear_count, max(1, self.number + direction)))
