"""Trainer port. Units are SI except grade in percent and cadence in rpm."""

from collections.abc import AsyncGenerator
from dataclasses import dataclass
from math import isfinite
from typing import Protocol

# Trainer types whose load follows route and virtual gear by FTMS target power: over Bluetooth
# and over WLAN (#256). Everything above the transport is the same for both.
GEAR_CONTROL_TYPES = frozenset({"ble_gear", "wifi_gear"})


class TrainerError(Exception):
    """Base class for adapter failures."""


class TrainerNotConnected(TrainerError):
    """An operation requires an established connection."""


class TrainerConnectionError(TrainerError):
    """Connection could not be established."""


class TrainerConnectionLost(TrainerError):
    """An established connection was lost; explicit reconnect is required."""


class TrainerBusy(TrainerError):
    """A telemetry consumer already owns this adapter."""


@dataclass(frozen=True)
class TrainerDevice:
    device_id: str
    name: str


@dataclass(frozen=True)
class TrainerCapabilities:
    simulation: bool = True
    min_grade_pct: float = -10.0
    max_grade_pct: float = 10.0
    telemetry_only: bool = False


def require_finite(value: float, name: str) -> None:
    if not isfinite(value):
        raise ValueError(f"{name} must be finite")


@dataclass(frozen=True)
class TelemetryValues:
    power_w: float | None = 150.0
    speed_mps: float | None = 5.0
    cadence_rpm: float | None = 80.0
    heart_rate_bpm: int | None = None

    def __post_init__(self) -> None:
        if self.heart_rate_bpm is not None and (
            type(self.heart_rate_bpm) is not int or not 1 <= self.heart_rate_bpm <= 254
        ):
            raise ValueError("heart_rate_bpm must be an integer within 1–254 or None")
        for name in ("power_w", "speed_mps", "cadence_rpm"):
            value = getattr(self, name)
            if value is not None:
                require_finite(value, name)
                if value < 0:
                    raise ValueError(f"{name} must be non-negative or None")


@dataclass(frozen=True)
class TelemetrySample:
    monotonic_s: float
    values: TelemetryValues


@dataclass(frozen=True)
class SimulationParameters:
    grade_pct: float
    wind_mps: float = 0.0
    rolling_resistance: float = 0.004
    wind_resistance_kg_per_m: float = 0.30

    def __post_init__(self) -> None:
        for name in ("grade_pct", "wind_mps", "rolling_resistance", "wind_resistance_kg_per_m"):
            require_finite(getattr(self, name), name)
        if self.rolling_resistance < 0 or self.wind_resistance_kg_per_m < 0:
            raise ValueError("resistance coefficients must be non-negative")


class Trainer(Protocol):
    """One owner sends commands; telemetry has one consumer.

    Awaited commands return only after adapter acknowledgement, or raise TrainerError.
    Implementations must never reconnect automatically.
    """

    async def discover(self) -> tuple[TrainerDevice, ...]: ...

    async def connect(self, device_id: str) -> None: ...

    async def capabilities(self) -> TrainerCapabilities: ...

    def telemetry(self) -> AsyncGenerator[TelemetrySample, None]: ...

    async def set_simulation(self, parameters: SimulationParameters) -> None: ...

    async def stop(self) -> None: ...

    async def disconnect(self) -> None: ...
