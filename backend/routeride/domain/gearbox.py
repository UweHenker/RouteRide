"""Immutable virtual gearing; no trainer commands or physics side effects."""

from dataclasses import dataclass, replace
from math import isfinite

GEAR_COUNT = 24
DEFAULT_RATIOS = tuple(round(0.6 * 1.08**index, 6) for index in range(GEAR_COUNT))


def gear_number(value: int) -> int:
    if type(value) is not int or not 1 <= value <= GEAR_COUNT:
        raise ValueError("Gear must be an integer in [1, 24]")
    return value


@dataclass(frozen=True)
class GearboxConfig:
    ratios: tuple[float, ...] = DEFAULT_RATIOS
    start_gear: int = 12

    def __post_init__(self) -> None:
        ratios = tuple(self.ratios)
        if len(ratios) != GEAR_COUNT or any(
            isinstance(r, bool) or not isinstance(r, (int, float)) or not isfinite(r) or r <= 0
            for r in ratios
        ):
            raise ValueError("Exactly 24 finite positive ratios are required")
        if any(a >= b for a, b in zip(ratios, ratios[1:], strict=False)):
            raise ValueError("Gear ratios must be strictly increasing")
        gear_number(self.start_gear)
        object.__setattr__(self, "ratios", tuple(float(r) for r in ratios))


DEFAULT_GEARBOX = GearboxConfig()


@dataclass(frozen=True)
class GearboxState:
    config: GearboxConfig
    number: int

    def __post_init__(self) -> None:
        gear_number(self.number)

    @classmethod
    def start(cls, config: GearboxConfig = DEFAULT_GEARBOX) -> "GearboxState":
        return cls(config, config.start_gear)

    @property
    def ratio(self) -> float:
        """Crank revolutions to virtual-wheel revolutions, dimensionless."""
        return self.config.ratios[self.number - 1]

    def select(self, number: int) -> "GearboxState":
        return replace(self, number=gear_number(number))

    def shift(self, direction: int) -> "GearboxState":
        if type(direction) is not int or direction not in {-1, 1}:
            raise ValueError("Shift direction must be -1 or +1")
        return self.select(min(GEAR_COUNT, max(1, self.number + direction)))
