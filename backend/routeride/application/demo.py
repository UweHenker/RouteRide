"""Mock-only demo session; separate from the future training state machine."""

import asyncio
from contextlib import suppress
from time import monotonic
from typing import Literal

from pydantic import BaseModel

from routeride.adapters.mock_trainer import MOCK_DEVICE, MockTrainer
from routeride.domain.trainer import (
    SimulationParameters,
    TelemetryValues,
    TrainerError,
)


class RealtimeClock:
    def now_s(self) -> float:
        return monotonic()

    async def wait(self, interval_s: float) -> None:
        await asyncio.sleep(interval_s)


class DemoState(BaseModel):
    state: Literal["disconnected", "connected", "fault"]
    power_w: float | None = None
    speed_mps: float | None = None
    cadence_rpm: float | None = None
    sample_age_s: float | None = None
    grade_pct: float | None = None
    sample_count: int = 0
    message: str


def create_demo_trainer() -> MockTrainer:
    return MockTrainer(
        clock=RealtimeClock(),
        script=(
            TelemetryValues(150, 5, 80),
            TelemetryValues(180, 5.5, 85),
            TelemetryValues(210, 6, 90),
            TelemetryValues(None, 5, None),
        ),
    )


class DemoSession:
    """One application-owned adapter/reader, independent of browser polling."""

    def __init__(
        self, trainer: MockTrainer | None = None, *, sample_timeout_s: float = 5.0
    ) -> None:
        self._trainer = trainer if trainer is not None else create_demo_trainer()
        self._sample_timeout_s = sample_timeout_s
        self._lock = asyncio.Lock()
        self._reader: asyncio.Task[None] | None = None
        self._state: Literal["disconnected", "connected", "fault"] = "disconnected"
        self._values = TelemetryValues(None, None, None)
        self._received_s: float | None = None
        self._sample_count = 0
        self._message = "MockTrainer ist getrennt."

    def snapshot(self) -> DemoState:
        applied = self._trainer.last_simulation
        return DemoState(
            state=self._state,
            power_w=self._values.power_w,
            speed_mps=self._values.speed_mps,
            cadence_rpm=self._values.cadence_rpm,
            sample_age_s=(
                max(0.0, monotonic() - self._received_s)
                if self._received_s is not None else None
            ),
            grade_pct=applied.grade_pct if applied is not None else None,
            sample_count=self._sample_count,
            message=self._message,
        )

    async def _cancel_reader(self) -> None:
        if self._reader is not None:
            self._reader.cancel()
            with suppress(asyncio.CancelledError):
                await self._reader
            self._reader = None

    async def _collect(self) -> None:
        stream = self._trainer.telemetry()
        try:
            while True:
                sample = await asyncio.wait_for(anext(stream), timeout=self._sample_timeout_s)
                async with self._lock:
                    self._values = sample.values
                    self._received_s = monotonic()
                    self._sample_count += 1
        except (TrainerError, TimeoutError, StopAsyncIteration):
            async with self._lock:
                await self._trainer.disconnect()
                self._state = "fault"
                self._message = "Mock-Verbindung verloren. Bitte ausdrücklich neu verbinden."
        finally:
            await stream.aclose()

    async def action(self, action: str, grade_pct: float | None = None) -> DemoState:
        async with self._lock:
            if action == "connect":
                if self._state != "connected":
                    await self._cancel_reader()
                    await self._trainer.connect(MOCK_DEVICE.device_id)
                    self._values = TelemetryValues(None, None, None)
                    self._received_s = None
                    self._sample_count = 0
                    self._state = "connected"
                    self._reader = asyncio.create_task(self._collect())
                self._message = "MockTrainer verbunden. Simulierte Messwerte werden empfangen."
            elif action == "disconnect":
                await self._cancel_reader()
                await self._trainer.disconnect()
                self._state = "disconnected"
                self._values = TelemetryValues(None, None, None)
                self._received_s = None
                self._message = "MockTrainer ist getrennt."
            elif self._state != "connected":
                raise ValueError("Bitte zuerst den MockTrainer verbinden.")
            elif action == "simulation":
                if grade_pct is None:
                    raise ValueError("Steigung fehlt.")
                await self._trainer.set_simulation(SimulationParameters(grade_pct))
                self._message = f"Mock-Vorgabe bestätigt: {grade_pct:g} %."
            elif action == "stop":
                await self._trainer.stop()
                self._message = "Mock-Last gestoppt. Skriptmesswerte laufen weiter."
            elif action == "fault":
                self._trainer.simulate_disconnect()
                await self._cancel_reader()
                self._state = "fault"
                self._message = "Verbindungsabbruch simuliert. Bitte ausdrücklich neu verbinden."
            else:
                raise ValueError("Unbekannte Demo-Aktion.")
            return self.snapshot()

    async def close(self) -> None:
        await self.action("disconnect")
