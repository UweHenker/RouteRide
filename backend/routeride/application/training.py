"""One owned trainer, telemetry reader and serialized controller per session."""

import asyncio
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from dataclasses import asdict, dataclass, replace
from math import isfinite, pi
from uuid import uuid4

from routeride.adapters.commissioning_trainer import CommissioningTrainer
from routeride.adapters.ftms_trainer import FTMSPreparationError, FTMSTrainer
from routeride.adapters.ftms_transport import FTMSLinkError
from routeride.adapters.mock_trainer import MOCK_DEVICE, Clock, MockTrainer
from routeride.application.clock import RealtimeClock
from routeride.application.history import HistoryRecorder, HistoryService
from routeride.diagnostic_trace import trace_event
from routeride.domain import fixed_power_test as fixed_test
from routeride.domain.gearbox import DEFAULT_GEARBOX, GearboxConfig, GearboxState
from routeride.domain.history import HistoryUnavailable
from routeride.domain.load_strategy import (
    FTMS_GEAR_LOAD_LIMITS,
    MOCK_LOAD_LIMITS,
    LoadTarget,
)
from routeride.domain.mock_inputs import MockInputs
from routeride.domain.original_power import estimate_original_power
from routeride.domain.original_ride import OriginalPosition, OriginalRide, original_position
from routeride.domain.physics import DEFAULT_PARAMETERS, PhysicsParameters
from routeride.domain.ride_load import plan_gear_load
from routeride.domain.route_profile import SegmentProfile, interpolate
from routeride.domain.settings import SettingsSnapshot
from routeride.domain.trainer import (
    SimulationParameters,
    TelemetrySample,
    TelemetryValues,
    Trainer,
)
from routeride.domain.training import (
    ACTIVE_PHASES,
    TERMINAL_PHASES,
    InvalidTransition,
    Phase,
    TrainingState,
    advance_training,
    transition,
    validate_segment,
)

MAX_EVENTS = 200
GRADE_LIMIT_PCT = 10.0
GRADE_RATE_PCT_PER_S = 2.0
EXPERIMENTAL_GRADE_RATE_PCT_PER_S = 0.5
EXPERIMENTAL_MIN_CADENCE_RPM = 20.0
FIRST_TEST_DURATION_S = 10.0


class SessionConflict(ValueError):
    pass


class _StopRequested(Exception):
    """Unwind a lower-priority operation so the waiting stop can take the lock."""


@dataclass(frozen=True)
class SessionEvent:
    sequence: int
    phase: Phase
    reason: str
    monotonic_s: float | None


@dataclass(frozen=True)
class GearSnapshot:
    number: int
    ratio: float
    ratios: tuple[float, ...]
    start_gear: int
    revision: int
    input_source: str | None
    min_gear: int = 1
    max_gear: int = 24
    load_strategy: str = "simulation"
    load_effective: bool = False
    click_status: str = "not_integrated"


@dataclass(frozen=True)
class LoadSnapshot:
    mode: str
    raw_torque_nm: float | None
    applied_torque_nm: float | None
    target_power_w: float | None
    command_gear: int | None
    limited_by: tuple[str, ...]
    max_torque_nm: float = MOCK_LOAD_LIMITS.max_torque_nm
    max_power_w: float = MOCK_LOAD_LIMITS.max_power_w
    torque_rate_nm_s: float = MOCK_LOAD_LIMITS.torque_rate_nm_s
    hardware_validated: bool = False
    requested_power_w: float | None = None


@dataclass(frozen=True)
class MockInputSnapshot:
    power_w: float | None
    cadence_rpm: float | None
    revision: int


@dataclass(frozen=True)
class SessionSnapshot:
    id: str
    route_name: str
    track_index: int
    segment_index: int
    state: Phase
    reason: str
    distance_m: float
    length_m: float
    remaining_m: float
    speed_mps: float
    elapsed_s: float
    power_w: float | None
    cadence_rpm: float | None
    sample_age_s: float | None
    grade_pct: float | None
    applied_grade_pct: float | None
    stop_confirmed: bool | None
    telemetry_ready: bool
    events: tuple[SessionEvent, ...]
    elevation_m: float | None
    trainer_speed_mps: float | None
    sample_timeout_s: float
    latitude_deg: float
    longitude_deg: float
    original: OriginalPosition
    route_id: str | None
    gear: GearSnapshot
    settings: SettingsSnapshot
    load: LoadSnapshot
    recording_status: str
    trainer_type: str = "mock"
    mock_inputs: MockInputSnapshot | None = None
    heart_rate_bpm: int | None = None
    original_power_w: float | None = None


class TrainingEngine:
    @property
    def gearbox(self) -> GearboxState:
        return self._gearbox

    @property
    def route_id(self) -> str | None:
        return self._route_id

    @property
    def segment(self) -> SegmentProfile:
        """Immutable session route; reading it never advances training."""
        return self._segment

    def __init__(
        self,
        segment: SegmentProfile,
        route_name: str,
        trainer: Trainer,
        clock: Clock,
        *,
        parameters: PhysicsParameters = DEFAULT_PARAMETERS,
        sample_timeout_s: float = 5.0,
        command_timeout_s: float = 3.0,
        prepare_timeout_s: float | None = None,
        gearbox_config: GearboxConfig = DEFAULT_GEARBOX,
        device_id: str = MOCK_DEVICE.device_id,
        trainer_type: str = "mock",
        telemetry_only: bool = False,
    ) -> None:
        validate_segment(segment)
        if prepare_timeout_s is None:
            prepare_timeout_s = command_timeout_s
        if not all(
            isfinite(v) and v > 0 for v in (sample_timeout_s, command_timeout_s, prepare_timeout_s)
        ):
            raise ValueError("Timeouts must be finite and positive")
        self.id = str(uuid4())
        self._segment = segment
        self._route_name = route_name[:200]
        self._trainer = trainer
        self._device_id = device_id
        self._trainer_type = trainer_type
        self._telemetry_only = telemetry_only
        self._physical_grade = trainer_type in {"ble_simulation", "ble_gear"}
        self._physical_gears = trainer_type == "ble_gear"
        self._clock = clock
        self._parameters = parameters
        self._sample_timeout_s = sample_timeout_s
        self._command_timeout_s = command_timeout_s
        self._prepare_timeout_s = prepare_timeout_s
        self._state = TrainingState()
        self._lock = asyncio.Lock()
        self._reader: asyncio.Task[None] | None = None
        self._closed = False
        self._values = TelemetryValues(None, None, None)
        self._sample_s: float | None = None
        self._tick_s: float | None = None
        self._command_s: float | None = None
        self._applied: float | None = None
        self._stop_confirmed: bool | None = None
        self._min_grade = -GRADE_LIMIT_PCT
        self._max_grade = GRADE_LIMIT_PCT
        self._events: deque[SessionEvent] = deque(maxlen=MAX_EVENTS)
        self._sequence = 0
        self._original = OriginalRide("missing_time")
        self._route_id: str | None = None
        self._gearbox = GearboxState.start(gearbox_config)
        self._gear_revision = 0
        self._gear_source: str | None = None
        self._settings = SettingsSnapshot()
        self._history: HistoryRecorder | None = None
        self._load_mode = "ftms_gear" if self._physical_gears else "simulation"
        self._confirmed_load: LoadTarget | None = None
        self._load_command_gear: int | None = None
        self._load_torque_nm = 0.0
        self._load_ramp_power_w = 0.0
        self._mock_input_revision = 0
        self._diagnostic_capabilities: dict[str, bool | float] | None = None
        self._bluetooth_os_error: int | None = None
        self._test_task: asyncio.Task[None] | None = None
        self._test_id: str | None = None
        self._test_deadline = 0.0
        self._test_status = "idle"
        self._test_reason = "not_started"
        self._test_stop: bool | None = None
        self._fixed_test = False
        self._fixed_requested_w = 0
        self._fixed_confirmed_w: int | None = None
        self._fixed_index = 0
        self._fixed_next_at = 0.0
        self._fixed_started_at = 0.0
        self._fixed_elapsed_s = 0.0
        self._fixed_phase = "not_started"
        self._fixed_stage: int | None = None
        self._fixed_soft_since: float | None = None
        self._fixed_results: list[fixed_test.StageResult] = []
        self._fixed_hold_started_at = 0.0
        self._fixed_evaluated_sample_s: float | None = None
        self._interruptible_command: asyncio.Future[object] | None = None
        self._stop_task: asyncio.Task[SessionSnapshot] | None = None

    def commissioning_status(self) -> dict[str, object]:
        snapshot = self.snapshot()
        adapter = self._trainer if isinstance(self._trainer, CommissioningTrainer) else None
        target = adapter.test_target_w if adapter else None
        valid = (snapshot.telemetry_ready and snapshot.cadence_rpm is not None
                 and 30 <= snapshot.cadence_rpm <= 120 and snapshot.power_w is not None
                 and snapshot.power_w <= 200)
        fixed_available = self._fixed_test_available()
        fixed_valid = (valid and snapshot.cadence_rpm is not None
                       and fixed_test.START_MIN_CADENCE_RPM <= snapshot.cadence_rpm
                       <= fixed_test.MAX_CADENCE_RPM)
        reported_range = getattr(self._trainer, "power_range", None)
        if adapter is None and reported_range is not None:
            reported_range = {"min_w": reported_range["minimum_w"],
                              "max_w": reported_range["maximum_w"],
                              "step_w": reported_range["increment_w"]}
        return {
            "session_id": self.id, "source": self._trainer_type,
            "state": str(snapshot.state), "status": self._test_status,
            "test_id": self._test_id, "reason": self._test_reason,
            "can_start": bool(adapter and target is not None and valid and not self._closed
                              and self._state.phase == Phase.READY and self._test_status == "idle"),
            "target_power_w": target, "power_range": reported_range,
            "fixed_mode": self._fixed_test,
            "can_start_power_steps": bool(fixed_available and fixed_valid and not self._closed
                                   and self._state.phase == Phase.READY
                                   and self._test_status == "idle"),
            "fixed_requested_w": self._fixed_requested_w,
            "fixed_confirmed_w": self._fixed_confirmed_w,
            "fixed_phase": self._fixed_phase,
            "fixed_elapsed_s": self._fixed_elapsed_s,
            "fixed_plateaus_w": fixed_test.PLATEAUS_W,
            "fixed_max_torque_nm": fixed_test.MAX_TORQUE_NM,
            **self._fixed_progress(),
            "capability_note": adapter.test_reason if adapter else "Bluetooth-Trainer vorbereiten.",
            "remaining_s": max(0.0, (fixed_test.MAX_SECONDS - self._fixed_elapsed_s)
                               if self._fixed_test else self._test_deadline - self._clock.now_s())
            if self._test_status == "running" else 0.0,
            "stop_confirmed": self._test_stop, "power_w": snapshot.power_w,
            "cadence_rpm": snapshot.cadence_rpm, "sample_age_s": snapshot.sample_age_s,
            "hardware_validated": False,
        }

    def _fixed_test_available(self) -> bool:
        adapter = self._trainer
        return bool(self._physical_gears and isinstance(adapter, FTMSTrainer)
                    and adapter.power_range is not None
                    and adapter.power_range["maximum_w"] >= fixed_test.MAX_POWER_W
                    and all(adapter.quantize_power(w) == w for w in range(
                        0, fixed_test.MAX_POWER_W + 1, fixed_test.STEP_W
                    )))

    async def _fixed_power(self, power_w: int, phase: str = "starting") -> None:
        if type(power_w) is not int or not 0 <= power_w <= fixed_test.MAX_POWER_W:
            raise ValueError("Power target outside the fixed test range")
        cadence = self.snapshot().cadence_rpm
        if (cadence is None or cadence < fixed_test.MIN_CADENCE_RPM
            or power_w / (cadence / 60 * 2 * pi) > fixed_test.MAX_TORQUE_NM):
            raise SessionConflict("Kadenz oder Drehmoment außerhalb der Testgrenzen.")
        self._fixed_requested_w = power_w
        await self._interruptible(
            lambda: self._command(self._trainer.set_target_power(power_w))
        )
        self._fixed_phase = phase
        self._fixed_confirmed_w = power_w
        trace_event("fixed_power_confirmed", target_power_w=power_w,
                    cadence_rpm=cadence, phase=self._fixed_phase)

    def _fixed_sample_violation(self, now: float) -> bool:
        """True when the latest sample breaks a hard limit or a soft limit for GRACE_S."""
        sample = self.snapshot()
        if (not sample.telemetry_ready or sample.cadence_rpm is None or sample.power_w is None
                or not fixed_test.HARD_MIN_CADENCE_RPM <= sample.cadence_rpm
                <= fixed_test.HARD_MAX_CADENCE_RPM
                or sample.power_w > fixed_test.HARD_MAX_MEASURED_POWER_W):
            return True
        soft = (not fixed_test.MIN_CADENCE_RPM <= sample.cadence_rpm
                <= fixed_test.MAX_CADENCE_RPM
                or sample.power_w > fixed_test.MAX_MEASURED_POWER_W)
        if not soft:
            self._fixed_soft_since = None
            return False
        if self._fixed_soft_since is None:
            self._fixed_soft_since = now
            trace_event("fixed_power_soft_limit", cadence_rpm=sample.cadence_rpm,
                        power_w=sample.power_w)
        return now - self._fixed_soft_since >= fixed_test.GRACE_S

    async def _watch_fixed_test(self) -> None:
        while True:
            await asyncio.sleep(.25)
            async with self._lock:
                if self._test_status != "running":
                    return
                now = asyncio.get_running_loop().time()
                self._fixed_elapsed_s = min(fixed_test.MAX_SECONDS, now - self._fixed_started_at)
                if self._fixed_sample_violation(now):
                    await self._finish_test("telemetry_unsafe")
                    return
                self._evaluate_fixed_sample(now)
                if now >= self._fixed_started_at + fixed_test.MAX_SECONDS:
                    await self._finish_test("time_limit")
                    return
                if now < self._fixed_next_at:
                    continue
                if self._fixed_index == len(fixed_test.STEPS):
                    await self._finish_test("programme_complete")
                    return
                if self._fixed_soft_since is not None:
                    continue  # Never raise the load while a soft limit is being exceeded.
                step = fixed_test.STEPS[self._fixed_index]
                deadline = asyncio.timeout_at(self._fixed_started_at + fixed_test.MAX_SECONDS)
                try:
                    async with deadline:
                        await self._fixed_power(step.target_w, step.phase)
                except _StopRequested:
                    return
                except Exception:
                    reason = "time_limit" if deadline.expired() else "command_failed"
                    await self._finish_test(reason)
                    return
                self._fixed_index += 1
                self._fixed_stage = step.stage
                self._fixed_next_at = asyncio.get_running_loop().time() + step.hold_s
                if step.phase.startswith("hold_"):
                    self._fixed_hold_started_at = asyncio.get_running_loop().time()
                    self._fixed_results.append(fixed_test.StageResult(step.stage, step.target_w))

    def _evaluate_fixed_sample(self, now: float) -> None:
        """Collect each new measured sample of a settled hold for the stage result."""
        if (not self._fixed_phase.startswith("hold_") or not self._fixed_results
                or now - self._fixed_hold_started_at < fixed_test.SETTLE_S
                or self._sample_s is None or self._sample_s == self._fixed_evaluated_sample_s
                or self._values.power_w is None):
            return
        self._fixed_evaluated_sample_s = self._sample_s
        self._fixed_results[-1].add(float(self._values.power_w))

    def _fixed_progress(self) -> dict[str, object]:
        hold_remaining: float | None = None
        if (self._test_status == "running" and self._fixed_phase.startswith("hold_")):
            hold_remaining = max(0.0, self._fixed_next_at - asyncio.get_running_loop().time())
        upcoming = (fixed_test.STEPS[self._fixed_index]
                    if self._fixed_index < len(fixed_test.STEPS) else None)
        return {
            "fixed_stage": self._fixed_stage,
            "fixed_stage_count": len(fixed_test.PROGRAMME),
            "fixed_hold_remaining_s": hold_remaining,
            "fixed_next_target_w": upcoming.target_w if upcoming else None,
            "fixed_programme": [{"target_w": w, "hold_s": h} for w, h in fixed_test.PROGRAMME],
            "fixed_max_s": fixed_test.MAX_SECONDS,
            "fixed_soft_limit": self._fixed_soft_since is not None,
            "fixed_stage_results": [result.report() for result in self._fixed_results],
            "fixed_settle_s": fixed_test.SETTLE_S,
        }

    async def commissioning_action(
        self, action: str, test_id: str | None = None
    ) -> dict[str, object]:
        if action == "stop":
            if self._test_id is None or test_id != self._test_id:
                raise SessionConflict("Test wurde ersetzt oder nicht gestartet.")
            if self._test_status == "running":
                await self._request_stop()
            return self.commissioning_status()
        if action not in {"start", "start_power_steps"}:
            raise SessionConflict("Unbekannter Testbefehl.")
        async with self._lock:
            if self._stop_task is not None:
                raise SessionConflict("Training wird beendet.")
            if test_id is not None:
                raise SessionConflict("Start benötigt eine neue ausdrückliche Freigabe.")
            fixed = action == "start_power_steps"
            allowed = self.commissioning_status()["can_start_power_steps" if fixed else "can_start"]
            if not allowed:
                cadence_range = "70–110" if fixed else "30–120"
                raise SessionConflict(
                    f"Bereiten Zustand, frische Leistung und {cadence_range} U/min prüfen."
                )
            self._fixed_test = fixed
            self._fixed_started_at = asyncio.get_running_loop().time()
            self._fixed_phase = "starting" if fixed else "not_started"
            self._fixed_index, self._fixed_stage, self._fixed_soft_since = 0, None, None
            self._fixed_results, self._fixed_evaluated_sample_s = [], None
            self._test_id, self._test_status = str(uuid4()), "running"
            self._test_reason, self._test_stop = "testing", None
            self._test_deadline = self._clock.now_s() + (
                fixed_test.MAX_SECONDS if fixed else FIRST_TEST_DURATION_S
            )
            self._test_task = asyncio.create_task(
                self._watch_fixed_test() if fixed else self._watch_test()
            )
            try:
                if fixed:
                    await self._fixed_power(0)
                    self._fixed_next_at = asyncio.get_running_loop().time() + 1
                else:
                    await self._interruptible(self._trainer.begin_test)
            except _StopRequested:
                pass  # The pending stop completes and disconnects the test.
            except asyncio.CancelledError:
                await asyncio.shield(self._finish_test("cancelled"))
                raise
            except Exception:
                await self._finish_test("command_failed")
            return self.commissioning_status()

    async def _watch_test(self) -> None:
        # Wall-clock bound survives browser closure and missing telemetry.
        deadline = asyncio.get_running_loop().time() + FIRST_TEST_DURATION_S
        while True:
            await asyncio.sleep(0.25)
            async with self._lock:
                if self._test_status != "running":
                    return
                sample = self.snapshot()
                if (not sample.telemetry_ready or sample.cadence_rpm is None
                    or not 30 <= sample.cadence_rpm <= 120 or sample.power_w is None
                    or sample.power_w > 200):
                    await self._finish_test("telemetry_unsafe")
                    return
                if asyncio.get_running_loop().time() >= deadline:
                    await self._finish_test("time_limit")
                    return

    async def _finish_test(self, reason: str) -> None:
        task, self._test_task = self._test_task, None
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        self._test_reason = reason
        self._test_stop = (await self._stop() if self._fixed_test
                           else await self._trainer.end_test())
        if self._fixed_test:
            self._fixed_requested_w = 0
            if self._test_stop:
                self._fixed_confirmed_w = None
            self._fixed_phase = "ended"
            for result in self._fixed_results:
                summary = result.report()
                trace_event("fixed_power_stage_result", stage=result.stage,
                            target_w=result.target_w, samples=result.samples,
                            mean_w=summary["mean_w"], within_tolerance=summary["within_tolerance"])
            trace_event("fixed_power_test_finished", reason=reason,
                        stop_confirmed=self._test_stop)
        self._stop_confirmed = self._test_stop
        await self._cancel_reader()
        disconnected = await self._disconnect()
        if not disconnected:
            self._test_reason = "disconnect_failed"
        completed = reason in {"user_stopped", "programme_complete"}
        completed = completed or (reason == "time_limit" and not self._fixed_test)
        okay = self._test_stop and disconnected and completed
        self._test_status = "finished" if okay else "fault"
        self._commit(replace(self._state, phase=Phase.FINISHED if okay else Phase.FAULT,
                             reason="trainer_test_finished" if okay else "trainer_test_failed"))


    async def set_mock_inputs(self, values: MockInputs) -> SessionSnapshot:
        async with self._lock:
            if (
                self._closed
                or self._state.phase not in {Phase.READY, Phase.RUNNING, Phase.PAUSED}
                or self._trainer_type != "mock"
                or not isinstance(self._trainer, MockTrainer)
                or not self._trainer.connected
            ):
                raise SessionConflict("Mock inputs require an active actual MockTrainer")
            before = self._trainer.input_values
            self._trainer.set_inputs(values)
            if (before.power_w, before.cadence_rpm) != (values.power_w, values.cadence_rpm):
                self._mock_input_revision += 1
            return self.snapshot()

    async def change_gear(
        self, *, direction: int | None = None, number: int | None = None
    ) -> GearboxState:
        async with self._lock:
            if (self._test_status == "running" or self._closed
                or self._state.phase not in {Phase.READY, Phase.RUNNING}):
                raise SessionConflict("Gear changes require a ready or running session")
            if (direction is None) == (number is None):
                raise ValueError("Exactly one gear selection is required")
            selected = (
                self._gearbox.shift(direction)
                if direction is not None
                else self._gearbox.select(number)
            )
            if selected != self._gearbox:
                self._gear_revision += 1
                self._gear_source = "ui"
            self._gearbox = selected
            return self._gearbox

    async def configure_gearbox(self, config: GearboxConfig) -> GearboxState:
        async with self._lock:
            if (self._test_status == "running" or self._closed
                or self._state.phase not in {Phase.DISCONNECTED, Phase.READY}):
                raise SessionConflict("Gear configuration is fixed after training starts")
            selected = GearboxState.start(config)
            if selected != self._gearbox:
                self._gear_revision += 1
                self._gear_source = "ui"
            self._gearbox = selected
            return self._gearbox

    async def configure_load_mode(self, mode: str) -> None:
        async with self._lock:
            if self._physical_gears:
                raise SessionConflict("The FTMS gear mode is fixed for this connection")
            if mode not in {"simulation", "mock_gear"}:
                raise ValueError("Unknown load mode")
            if self._closed or self._state.phase != Phase.READY:
                raise SessionConflict("Load mode is fixed after training starts")
            if mode == "mock_gear" and not isinstance(self._trainer, MockTrainer):
                raise SessionConflict("Mock gear load requires the actual MockTrainer")
            self._load_mode = mode
            self._confirmed_load = None
            self._load_command_gear = None
            self._load_torque_nm = 0.0
            self._load_ramp_power_w = 0.0

    async def _apply_gear_load(self, target: LoadTarget) -> None:
        ramp_torque, ramp_power = target.command_torque_nm, target.target_power_w
        if self._physical_gears and isinstance(self._trainer, FTMSTrainer):
            cadence = self._values.cadence_rpm
            if cadence is None or cadence < 0:
                raise SessionConflict("Fresh cadence is required for physical gear load")
            omega = cadence / 60 * (2 * pi)
            ramp_power = min(
                ramp_power, self._trainer.quantize_power(FTMS_GEAR_LOAD_LIMITS.max_power_w)
            )
            ramp_torque = ramp_power / omega if omega else 0.0
            power = self._trainer.quantize_power(ramp_power)
            target = replace(target, target_power_w=float(power),
                             command_torque_nm=power / omega if omega else 0.0)
            await self._interruptible(lambda: self._command(self._trainer.set_target_power(power)))
        elif isinstance(self._trainer, MockTrainer):
            await self._command(self._trainer.set_gear_load(target))
        else:
            raise SessionConflict("No gear load output available")
        self._confirmed_load = target
        # Keep the continuous ramp separate from the downward-rounded wire target.
        self._load_torque_nm = ramp_torque
        self._load_ramp_power_w = ramp_power
        self._load_command_gear = self._gearbox.number
        trace_event("load_confirmed", mode=self._load_mode,
                    gear=self._gearbox.number, cadence_rpm=self._values.cadence_rpm,
                    requested_power_w=target.requested_power_w,
                    target_power_w=target.target_power_w,
                    limited_by=",".join(target.limited_by))
        self._applied = None

    def configure_settings(self, settings: SettingsSnapshot) -> None:
        if self._state.phase != Phase.DISCONNECTED or self._closed:
            raise SessionConflict("Settings are fixed before preparation")
        self._parameters = settings.physics(self._parameters)
        self._settings = settings

    def configure_saved_route(self, route_id: str) -> None:
        if self._state.phase != Phase.DISCONNECTED or self._closed:
            raise SessionConflict("Route is fixed for this session")
        self._route_id = route_id

    def configure_original(self, reference: OriginalRide) -> None:
        """Attach the immutable reference before preparation; never while training."""
        if self._state.phase != Phase.DISCONNECTED or self._closed:
            raise SessionConflict("Original reference is fixed for this session")
        self._original = reference

    def configure_history(self, recorder: HistoryRecorder) -> None:
        if self._state.phase != Phase.DISCONNECTED:
            raise SessionConflict("History attaches before preparation")
        self._history = recorder

    def _record(self, kind: str) -> None:
        if self._history is not None:
            self._history.capture(self.snapshot(), kind)

    def _commit(self, state: TrainingState) -> None:
        changed = (self._state.phase, self._state.reason) != (state.phase, state.reason)
        self._state = state
        if changed:
            trace_event("training_state", mode=self._trainer_type, state=str(state.phase),
                        reason=state.reason)
            self._sequence += 1
            now = self._clock.now_s()
            self._events.append(
                SessionEvent(
                    self._sequence,
                    state.phase,
                    state.reason,
                    now if isfinite(now) else None,
                )
            )

        self._record("state" if changed else "telemetry")

    def diagnostics(self) -> dict[str, object]:
        """Read cached state only; never poll the adapter or expose route/device identifiers."""
        state = self.snapshot()
        return {
            "source": self._trainer_type,
            "state": str(state.state),
            "reason": state.reason,
            "connected": not self._closed
            and state.state in ACTIVE_PHASES
            and state.state != Phase.CONNECTING,
            "sample_age_s": state.sample_age_s,
            "sample_timeout_s": state.sample_timeout_s,
            "fresh": state.sample_age_s is not None
            and state.sample_age_s <= state.sample_timeout_s
            and state.state in ACTIVE_PHASES,
            "power_w": state.power_w,
            "cadence_rpm": state.cadence_rpm,
            "trainer_speed_mps": state.trainer_speed_mps,
            "heart_rate_bpm": state.heart_rate_bpm,
            "capabilities": self._diagnostic_capabilities,
            "load_control": asdict(state.load),
            "route_grade_pct": state.grade_pct,
            "applied_grade_pct": state.applied_grade_pct,
            "gear_number": state.gear.number,
            "power_range": getattr(self._trainer, "power_range", None),
            "reported_features": getattr(self._trainer, "reported_features", None),
            "bluetooth_os_error": self._bluetooth_os_error,
            "hardware_validated": False,
        }

    def _cadence_ready(self, cadence_rpm: float | None) -> bool:
        if self._physical_grade:
            return cadence_rpm is not None
        return self._load_mode == "simulation" or cadence_rpm is not None

    def snapshot(self) -> SessionSnapshot:
        now = self._clock.now_s()
        age = (
            now - self._sample_s
            if self._sample_s is not None and isfinite(now) and now >= self._sample_s
            else None
        )
        fresh = (
            age is not None and age <= self._sample_timeout_s and self._state.phase in ACTIVE_PHASES
        )
        known_power = fresh and self._values.power_w is not None
        ready = known_power and self._cadence_ready(self._values.cadence_rpm)
        position = self._state.motion.distance_m
        point = interpolate(self._segment, position)
        return SessionSnapshot(
            self.id,
            self._route_name,
            self._segment.track_index,
            self._segment.segment_index,
            self._state.phase,
            self._state.reason,
            position,
            self._segment.distance_m,
            max(0.0, self._segment.distance_m - position),
            self._state.motion.speed_mps,
            self._state.elapsed_s,
            self._values.power_w if known_power else None,
            self._values.cadence_rpm if fresh else None,
            age,
            point.grade_pct,
            self._applied,
            self._stop_confirmed,
            ready,
            tuple(self._events),
            point.smoothed_elevation_m,
            self._values.speed_mps if fresh else None,
            self._sample_timeout_s,
            point.latitude_deg,
            point.longitude_deg,
            original_position(self._original, self._segment, self._state.elapsed_s),
            self._route_id,
            GearSnapshot(
                self._gearbox.number,
                self._gearbox.ratio,
                self._gearbox.config.ratios,
                self._gearbox.config.start_gear,
                self._gear_revision,
                self._gear_source,
                load_strategy=self._load_mode,
                load_effective=self._physical_gears and self._state.phase == Phase.RUNNING
                and self._confirmed_load is not None,
            ),
            self._settings,
            LoadSnapshot(
                self._load_mode,
                self._confirmed_load.raw_torque_nm if self._confirmed_load else None,
                self._confirmed_load.command_torque_nm
                if self._confirmed_load
                else (
                    0.0 if self._load_mode in {"mock_gear", "ftms_gear"}
                    and self._stop_confirmed else None
                ),
                self._confirmed_load.target_power_w
                if self._confirmed_load
                else (0.0 if self._load_mode in {"mock_gear", "ftms_gear"}
                      and self._stop_confirmed else None),
                self._load_command_gear,
                self._confirmed_load.limited_by if self._confirmed_load else (),
                max_torque_nm=(
                    FTMS_GEAR_LOAD_LIMITS.max_torque_nm
                    if self._physical_gears else MOCK_LOAD_LIMITS.max_torque_nm
                ),
                max_power_w=(
                    FTMS_GEAR_LOAD_LIMITS.max_power_w
                    if self._physical_gears else MOCK_LOAD_LIMITS.max_power_w
                ),
                torque_rate_nm_s=(
                    FTMS_GEAR_LOAD_LIMITS.torque_rate_nm_s
                    if self._physical_gears else MOCK_LOAD_LIMITS.torque_rate_nm_s
                ),
                requested_power_w=(self._confirmed_load.requested_power_w
                                   if self._confirmed_load else None),
            ),
            self._history.status if self._history is not None else "disabled",
            self._trainer_type,
            MockInputSnapshot(
                self._trainer.input_values.power_w,
                self._trainer.input_values.cadence_rpm,
                self._mock_input_revision,
            )
            if isinstance(self._trainer, MockTrainer) and self._trainer_type == "mock"
            else None,
            self._values.heart_rate_bpm if fresh else None,
            estimate_original_power(
                self._original, self._segment, self._state.elapsed_s, self._parameters
            ),
        )

    async def _command(self, operation: Awaitable[None]) -> None:
        await asyncio.wait_for(operation, timeout=self._command_timeout_s)

    async def _interruptible(self, operation: Callable[[], Awaitable[object]]) -> None:
        if self._stop_task is not None:
            raise _StopRequested
        command = asyncio.ensure_future(operation())
        self._interruptible_command = command
        try:
            await command
        except asyncio.CancelledError:
            caller = asyncio.current_task()
            if self._stop_task is not None and caller is not None and not caller.cancelling():
                raise _StopRequested from None
            raise
        finally:
            self._interruptible_command = None

    async def _stop(self) -> bool:
        gear_controlled = self._physical_gears and self._confirmed_load is not None
        control_attempted = (
            self._physical_grade and isinstance(self._trainer, FTMSTrainer)
            and self._trainer.control_attempted
        )
        self._confirmed_load = None
        self._load_command_gear = None
        self._load_torque_nm = 0.0
        self._load_ramp_power_w = 0.0
        if self._telemetry_only:
            self._stop_confirmed = None  # Virtual pause/stop, no physical acknowledgement.
            self._applied = None
            return True
        try:
            await self._command(self._trainer.stop())
        except Exception:
            self._stop_confirmed = False
            return False
        # A session that never sent a simulation command has no physical stop to confirm.
        if self._trainer_type not in {"ble_simulation", "ble_gear"} or self._applied is not None:
            self._stop_confirmed = True
        if gear_controlled or control_attempted:
            self._stop_confirmed = True
        self._applied = None
        return True

    async def _disconnect(self) -> bool:
        try:
            await self._command(self._trainer.disconnect())
        except Exception:
            return False
        return True

    async def _fail(self, reason: str, *, stop_attempted: bool = False) -> None:
        if self._test_status == "running":
            await self._finish_test(reason)
            return
        if self._state.phase not in ACTIVE_PHASES:
            return
        await self._cancel_reader()
        if not stop_attempted:
            await self._stop()
        await self._disconnect()
        self._applied = None
        self._commit(transition(self._state, "fault", reason=reason))
        self._tick_s = None

    async def prepare(self) -> SessionSnapshot:
        async with self._lock:
            if self._closed:
                raise SessionConflict("Session is closed")
            try:
                return await self._prepare_locked()
            except asyncio.CancelledError:
                await self._fail("action_cancelled")
                raise

    async def _prepare_locked(self) -> SessionSnapshot:
        self._commit(transition(self._state, "connect"))
        try:
            await asyncio.wait_for(self._trainer.connect(self._device_id), self._prepare_timeout_s)
            caps = await asyncio.wait_for(
                self._trainer.capabilities(),
                timeout=self._command_timeout_s,
            )
            if caps.telemetry_only != self._telemetry_only:
                raise ValueError("Trainer mode mismatch")
            if self._physical_gears and (
                not isinstance(self._trainer, FTMSTrainer) or self._trainer.power_range is None
            ):
                raise ValueError("Unsupported power capabilities")
            if not self._telemetry_only and not self._physical_gears and (
                not caps.simulation
                or not isfinite(caps.min_grade_pct)
                or not isfinite(caps.max_grade_pct)
                or not caps.min_grade_pct <= 0 <= caps.max_grade_pct
            ):
                raise ValueError("Unsupported simulation capabilities")
            self._diagnostic_capabilities = {
                "simulation": caps.simulation,
                "telemetry_only": caps.telemetry_only,
                "min_grade_pct": caps.min_grade_pct,
                "max_grade_pct": caps.max_grade_pct,
            }
            self._min_grade = max(-GRADE_LIMIT_PCT, caps.min_grade_pct)
            self._max_grade = min(GRADE_LIMIT_PCT, caps.max_grade_pct)
        except FTMSLinkError as error:
            self._bluetooth_os_error = error.os_error
            await self._fail(error.reason)
        except FTMSPreparationError as error:
            await self._fail(str(error))
        except Exception:
            await self._fail("connection_failed")
        else:
            self._commit(transition(self._state, "ready"))
            self._reader = asyncio.create_task(self._collect())
        return self.snapshot()

    async def _cancel_reader(self) -> None:
        if self._reader is not None and self._reader is not asyncio.current_task():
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
                    if not await self._receive(sample):
                        break
        except asyncio.CancelledError:
            raise
        except Exception:
            async with self._lock:
                await self._fail("telemetry_lost")
        finally:
            await stream.aclose()
            if self._reader is asyncio.current_task():
                self._reader = None

    async def _receive(self, sample: TelemetrySample) -> bool:
        if self._state.phase not in ACTIVE_PHASES:
            return False
        now = self._clock.now_s()
        if (
            not isfinite(now)
            or not isfinite(sample.monotonic_s)
            or sample.monotonic_s > now
            or now - sample.monotonic_s > self._sample_timeout_s
            or (self._sample_s is not None and sample.monotonic_s <= self._sample_s)
            or (self._tick_s is not None and now < self._tick_s)
        ):
            await self._fail("invalid_telemetry_time")
            return False
        self._sample_s = sample.monotonic_s
        self._values = sample.values
        if self._state.phase != Phase.RUNNING:
            self._record("telemetry")
            return True
        if not self._cadence_ready(sample.values.cadence_rpm):
            if not await self._stop():
                await self._fail("stop_failed", stop_attempted=True)
                return False
            self._commit(transition(self._state, "pause", reason="missing_cadence"))
            self._tick_s = None
            return True
        duration = now - self._tick_s if self._tick_s is not None else 0.0
        if duration > self._sample_timeout_s:
            await self._fail("tick_gap")
            return False
        # Zero rpm is coasting. A delayed residual watt value must not propel
        # the virtual bike once the crank has explicitly stopped. None stays None.
        motion_power_w = sample.values.power_w
        if self._physical_grade and sample.values.cadence_rpm == 0 and motion_power_w is not None:
            motion_power_w = 0.0
        candidate = advance_training(
            self._state, self._segment, duration, motion_power_w, self._parameters
        )
        if candidate.phase in {Phase.PAUSED, Phase.FINISHED}:
            if not await self._stop():
                await self._fail("stop_failed", stop_attempted=True)
                return False
            self._commit(candidate)
            self._tick_s = None
            if candidate.phase == Phase.FINISHED:
                if not await self._disconnect():
                    self._commit(replace(candidate, phase=Phase.FAULT, reason="disconnect_failed"))
                return False
            return True
        target = interpolate(self._segment, candidate.motion.distance_m).grade_pct
        target *= self._settings.grade_factor
        if not self._physical_gears:
            target = min(self._max_grade, max(self._min_grade, target))
        interval = max(0.0, now - self._command_s) if self._command_s is not None else 0.0
        try:
            if self._load_mode in {"mock_gear", "ftms_gear"}:
                request = plan_gear_load(
                    speed_mps=candidate.motion.speed_mps,
                    grade_pct=target,
                    cadence_rpm=sample.values.cadence_rpm,
                    gear_ratio=self._gearbox.ratio,
                    parameters=self._parameters,
                    previous_torque_nm=self._load_torque_nm,
                    duration_s=min(self._sample_timeout_s, 5.0, interval),
                    physical=self._physical_gears,
                    previous_power_w=self._load_ramp_power_w,
                    # The virtual physics already integrates inertia. Feeding its acceleration
                    # back into physical resistance cancels the grade force while slowing down.
                    acceleration_mps2=(candidate.motion.speed_mps - self._state.motion.speed_mps)
                    / duration
                    if duration > 0 and not self._physical_gears
                    else 0.0,
                )
                await self._apply_gear_load(request)
            elif not self._telemetry_only:
                previous = self._applied if self._applied is not None else 0.0
                rate = (
                    EXPERIMENTAL_GRADE_RATE_PCT_PER_S
                    if self._physical_grade else GRADE_RATE_PCT_PER_S
                )
                change = rate * interval
                applied = min(previous + change, max(previous - change, target))
                await self._set_simulation(applied)
                self._applied = applied
        except _StopRequested:
            return False
        except Exception:
            await self._fail("command_failed")
            return False
        self._command_s = self._clock.now_s()
        if self._physical_grade and sample.values.cadence_rpm < EXPERIMENTAL_MIN_CADENCE_RPM:
            candidate = replace(candidate, reason="coasting")
        else:
            candidate = replace(candidate, reason="running")
        self._commit(candidate)
        self._tick_s = now
        return True

    async def history_checkpoint(self) -> int:
        async with self._lock:
            if self._history is None or not self._history.sequence:
                raise SessionConflict("Training has not recorded any samples")
            if self._history.error:
                raise HistoryUnavailable("Recording is incomplete")
            return self._history.sequence

    async def action(self, action: str) -> SessionSnapshot:
        if action == "stop":
            return await self._request_stop()
        async with self._lock:
            try:
                return await self._action_locked(action)
            except asyncio.CancelledError:
                await self._fail("action_cancelled")
                raise

    async def _request_stop(self) -> SessionSnapshot:
        if self._stop_task is None:
            task = asyncio.create_task(self._finish_requested_stop())
            self._stop_task = task
            if self._interruptible_command is not None:
                self._interruptible_command.cancel()
        else:
            task = self._stop_task
        # A browser disconnect must not cancel an already requested stop.
        return await asyncio.shield(task)

    async def _finish_requested_stop(self) -> SessionSnapshot:
        try:
            async with self._lock:
                return await self._action_locked("stop")
        finally:
            self._stop_task = None

    async def _set_simulation(self, grade_pct: float) -> None:
        parameters = SimulationParameters(grade_pct, rolling_resistance=self._settings.crr)
        if self._physical_grade:
            await self._interruptible(
                lambda: self._command(self._trainer.set_simulation(parameters))
            )
        else:
            await self._command(self._trainer.set_simulation(parameters))

    async def _action_locked(self, action: str) -> SessionSnapshot:
        if self._closed:
            raise InvalidTransition("Session is closed")
        if self._test_status == "running":
            if action == "stop":
                await self._finish_test("user_stopped")
                return self.snapshot()
            raise SessionConflict("Ersttest beenden, danach eine neue Fahrt vorbereiten.")
        if action == "fault":
            if self._trainer_type != "mock":
                raise SessionConflict(
                    "Ein simulierter Verbindungsabbruch ist nur mit MockTrainer möglich."
                )
            if self._state.phase not in ACTIVE_PHASES:
                raise InvalidTransition("Session is not active")
            await self._cancel_reader()
            await self._disconnect()
            await self._fail("connection_lost")
            return self.snapshot()
        candidate = transition(self._state, action)
        if action in {"start", "resume"}:
            if not self.snapshot().telemetry_ready:
                raise SessionConflict("Fresh power and required cadence are needed")
            try:
                if self._load_mode in {"mock_gear", "ftms_gear"}:
                    await self._apply_gear_load(LoadTarget(0, 0, 0, 0, ("starting",)))
                elif not self._telemetry_only:
                    await self._set_simulation(0)
                    self._applied = 0.0
            except _StopRequested:
                return self.snapshot()
            except Exception:
                await self._fail("command_failed")
                return self.snapshot()
            self._stop_confirmed = None
            self._tick_s = self._command_s = self._clock.now_s()
        else:
            if not await self._stop():
                await self._fail("stop_failed", stop_attempted=True)
                return self.snapshot()
            self._tick_s = None
        self._commit(candidate)
        if action == "stop":
            await self._cancel_reader()
            if not await self._disconnect():
                self._commit(replace(candidate, phase=Phase.FAULT, reason="disconnect_failed"))
        return self.snapshot()

    async def close(self) -> None:
        async with self._lock:
            if self._closed:
                return
            if self._test_status == "running":
                await self._finish_test("shutdown")
            self._closed = True
            await self._cancel_reader()
            was_active = self._state.phase in ACTIVE_PHASES
            stopped = True
            if self._state.phase in ACTIVE_PHASES:
                stopped = await self._stop()
            disconnected = await self._disconnect()
            self._applied = None
            self._tick_s = None
            if was_active:
                self._commit(
                    replace(
                        self._state,
                        phase=Phase.DISCONNECTED if stopped and disconnected else Phase.FAULT,
                        motion=replace(self._state.motion, speed_mps=0),
                        reason="shutdown" if stopped and disconnected else "shutdown_failed",
                    )
                )


def create_training_engine(segment: SegmentProfile, name: str) -> TrainingEngine:
    clock = RealtimeClock()
    return TrainingEngine(segment, name, MockTrainer(clock=clock), clock)


class SessionManager:
    def __init__(
        self,
        factory: Callable[[SegmentProfile, str], TrainingEngine] = create_training_engine,
    ) -> None:
        self.current: TrainingEngine | None = None
        self._factory = factory
        self.history: HistoryService | None = None
        self._lock = asyncio.Lock()
        self._closed = False

    @asynccontextmanager
    async def selection_lock(self) -> AsyncIterator[None]:
        async with self._lock:
            yield

    @asynccontextmanager
    async def for_exit(self, expected_id: str | None) -> AsyncIterator[TrainingEngine | None]:
        async with self._lock:
            if self._closed or (self.current.id if self.current else None) != expected_id:
                raise SessionConflict("Session changed before exit")
            yield self.current
            self._closed = True

    def get(self, session_id: str) -> TrainingEngine:
        if self.current is None or self.current.id != session_id:
            raise KeyError(session_id)
        return self.current

    async def create(
        self,
        segment: SegmentProfile,
        name: str,
        original: OriginalRide | None = None,
        *,
        route_id: str | None = None,
        settings: SettingsSnapshot | None = None,
        engine_factory: Callable[[SegmentProfile, str], TrainingEngine] | None = None,
    ) -> SessionSnapshot:
        async with self._lock:
            if self._closed:
                raise SessionConflict("Session manager is closed")
            if self.current is not None:
                if self.current.snapshot().state not in TERMINAL_PHASES:
                    raise SessionConflict("An active session already exists")
                await self.current.close()
            engine = (engine_factory or self._factory)(segment, name)
            if self.history is not None:
                engine.configure_history(self.history.recorder())
            if settings is not None:
                engine.configure_settings(settings)
            if route_id is not None:
                engine.configure_saved_route(route_id)
            if original is not None:
                engine.configure_original(original)
            self.current = engine
            return await engine.prepare()

    async def close(self) -> None:
        async with self._lock:
            self._closed = True
            if self.current is not None:
                await self.current.close()
