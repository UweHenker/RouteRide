"""Deterministic in-memory trainer; never imports or accesses BLE."""

import asyncio
from collections.abc import AsyncGenerator, Sequence
from math import isfinite
from typing import Protocol

from routeride.domain.load_strategy import MOCK_LOAD_LIMITS, LoadTarget
from routeride.domain.mock_inputs import MockInputs
from routeride.domain.trainer import (
    SimulationParameters,
    TelemetrySample,
    TelemetryValues,
    TrainerBusy,
    TrainerCapabilities,
    TrainerConnectionError,
    TrainerConnectionLost,
    TrainerDevice,
    TrainerNotConnected,
    require_finite,
)

MOCK_DEVICE = TrainerDevice("mock:routeride", "RouteRide MockTrainer")


class Clock(Protocol):
    def now_s(self) -> float: ...

    async def wait(self, interval_s: float) -> None: ...


class VirtualClock:
    """Advances virtual time on demand; no wall-clock delay."""

    def __init__(self) -> None:
        self._now_s = 0.0

    def now_s(self) -> float:
        return self._now_s

    def advance(self, duration_s: float) -> None:
        require_finite(duration_s, "duration_s")
        if duration_s < 0:
            raise ValueError("virtual time cannot run backwards")
        self._now_s += duration_s

    async def wait(self, interval_s: float) -> None:
        self.advance(interval_s)
        await asyncio.sleep(0)  # Yield to cancellation/disconnect, without real-time waiting.


class MockTrainer:
    """Repeats a script at a virtual interval, independent of requested load.

    Each connect starts the script at sample zero. Stop clears simulated load, but
    telemetry continues unchanged (a stop acknowledgement is not a measurement).
    A subsequent explicit set_simulation command resumes simulated load.
    """

    def __init__(
        self,
        *,
        script: Sequence[TelemetryValues] = (TelemetryValues(),),
        clock: Clock | None = None,
        interval_s: float = 1.0,
        disconnect_after_samples: int | None = None,
    ) -> None:
        require_finite(interval_s, "interval_s")
        if interval_s <= 0:
            raise ValueError("interval_s must be positive")
        if not script:
            raise ValueError("telemetry script must not be empty")
        if disconnect_after_samples is not None and (
            isinstance(disconnect_after_samples, bool)
            or not isinstance(disconnect_after_samples, int)
            or disconnect_after_samples < 0
        ):
            raise ValueError("disconnect_after_samples must be a non-negative integer")
        self._script = tuple(script)
        self._clock = clock if clock is not None else VirtualClock()
        self._interval_s = interval_s
        self._disconnect_after_samples = disconnect_after_samples
        self._connected = False
        self._generation = 0
        self._sample_index = 0
        self._manual_values: TelemetryValues | None = None
        self._stream_owner: object | None = None
        self._fail_next_connect = False
        self._last_simulation: SimulationParameters | None = None
        self._last_gear_load: LoadTarget | None = None

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def input_values(self) -> TelemetryValues:
        return (
            self._manual_values or self._script[max(0, self._sample_index - 1) % len(self._script)]
        )

    def set_inputs(self, values: MockInputs) -> None:
        """Only override future samples; never emit or refresh telemetry here."""
        self._require_connection()
        self._manual_values = TelemetryValues(values.power_w, None, values.cadence_rpm)

    @property
    def last_simulation(self) -> SimulationParameters | None:
        return self._last_simulation

    @property
    def last_gear_load(self) -> LoadTarget | None:
        return self._last_gear_load

    def fail_next_connect(self) -> None:
        self._fail_next_connect = True

    def simulate_disconnect(self) -> None:
        self._connected = False
        self._generation += 1
        self._last_simulation = None
        self._last_gear_load = None
        self._stream_owner = None

    def _require_connection(self) -> None:
        if not self._connected:
            raise TrainerNotConnected("MockTrainer is disconnected")

    def _require_generation(self, generation: int) -> None:
        if not self._connected or generation != self._generation:
            raise TrainerConnectionLost("Mock connection lost; reconnect explicitly")

    async def discover(self) -> tuple[TrainerDevice, ...]:
        return (MOCK_DEVICE,)

    async def connect(self, device_id: str) -> None:
        if device_id != MOCK_DEVICE.device_id:
            raise TrainerConnectionError("Unknown mock device")
        if self._connected:
            return
        if self._fail_next_connect:
            self._fail_next_connect = False
            raise TrainerConnectionError("Simulated connection failure")
        self._generation += 1
        self._sample_index = 0
        self._manual_values = None
        self._last_simulation = None
        self._last_gear_load = None
        self._connected = True

    async def capabilities(self) -> TrainerCapabilities:
        self._require_connection()
        return TrainerCapabilities()

    async def set_simulation(self, parameters: SimulationParameters) -> None:
        self._require_connection()
        capabilities = await self.capabilities()
        if not capabilities.min_grade_pct <= parameters.grade_pct <= capabilities.max_grade_pct:
            raise ValueError("grade_pct exceeds mock limits [-10, 10]")
        self._last_simulation = parameters
        self._last_gear_load = None

    async def set_gear_load(self, target: LoadTarget) -> None:
        """Acknowledge an in-memory mock output, never send a BLE/FTMS command."""
        self._require_connection()
        if (
            not isfinite(target.command_torque_nm)
            or not isfinite(target.target_power_w)
            or not 0 <= target.command_torque_nm <= MOCK_LOAD_LIMITS.max_torque_nm
            or not 0 <= target.target_power_w <= MOCK_LOAD_LIMITS.max_power_w + 1e-9
        ):
            raise ValueError("Mock load outside software limits")
        self._last_simulation = None
        self._last_gear_load = target

    async def stop(self) -> None:
        self._require_connection()
        self._last_simulation = None
        self._last_gear_load = None

    async def disconnect(self) -> None:
        self.simulate_disconnect()

    async def telemetry(self) -> AsyncGenerator[TelemetrySample, None]:
        self._require_connection()
        if self._stream_owner is not None:
            raise TrainerBusy("Only one telemetry consumer is allowed")
        owner = object()
        self._stream_owner = owner
        generation = self._generation
        try:
            while True:
                self._require_generation(generation)
                if (
                    self._disconnect_after_samples is not None
                    and self._sample_index >= self._disconnect_after_samples
                ):
                    self.simulate_disconnect()
                    raise TrainerConnectionLost("Scripted mock connection loss")
                await self._clock.wait(self._interval_s)
                self._require_generation(generation)
                sample = TelemetrySample(
                    self._clock.now_s(),
                    self._manual_values or self._script[self._sample_index % len(self._script)],
                )
                self._sample_index += 1
                yield sample
        finally:
            if self._stream_owner is owner:
                self._stream_owner = None
