"""One owned trainer, telemetry reader and serialized controller per session."""

import asyncio
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from dataclasses import asdict, dataclass, replace
from math import isfinite, pi
from uuid import uuid4

from routeride.adapters.ftms_trainer import FTMSPreparationError, FTMSTrainer
from routeride.adapters.ftms_transport import FTMSLinkError
from routeride.adapters.mock_trainer import MOCK_DEVICE, Clock, MockTrainer
from routeride.application.clock import RealtimeClock, ScaledClock
from routeride.application.history import HistoryRecorder, HistoryService
from routeride.application.keep_awake import KeepAwake, KeepAwakeStatus
from routeride.diagnostic_trace import error_details, ride_log, trace_event
from routeride.domain.arrival import expected_remaining_s
from routeride.domain.auto_shift import (
    DESIRED_POWER_W,
    DWELL_S,
    MANUAL_HOLD_S,
    SHIFT_BAND_RPM,
    AutoShift,
)
from routeride.domain.gearbox import DEFAULT_GEARBOX, GEAR_COUNT, GearboxConfig, GearboxState
from routeride.domain.grade_ahead import ClimbMemory, grade_change_ahead, lookahead_for_speed
from routeride.domain.history import HistoryUnavailable
from routeride.domain.load_strategy import (
    FTMS_GEAR_GRADE_LIMIT_PCT,
    FTMS_GEAR_LOAD_LIMITS,
    MOCK_LOAD_LIMITS,
    LoadTarget,
    calculate_load,
)
from routeride.domain.mock_inputs import MockInputs
from routeride.domain.original_power import estimate_original_power
from routeride.domain.original_ride import OriginalPosition, OriginalRide, original_position
from routeride.domain.physics import DEFAULT_PARAMETERS, PhysicsParameters
from routeride.domain.ride_average import RideAverage, average_speed_mps
from routeride.domain.ride_load import plan_gear_load, resume_power_w
from routeride.domain.route_profile import SegmentProfile, interpolate
from routeride.domain.settings import SettingsSnapshot
from routeride.domain.simulation import SIMULATION_SPEEDS, rider_inputs
from routeride.domain.trainer import (
    GEAR_CONTROL_TYPES,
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
EXPERIMENTAL_MIN_CADENCE_RPM = 20.0
# ADR 0038: a prepared ride starts by itself when the rider pedals for a moment. Only from
# READY: a paused ride is never resumed automatically.
AUTO_START_RPM = 40.0
AUTO_START_S = 2.0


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
    max_gear: int = GEAR_COUNT
    load_strategy: str = "simulation"
    load_effective: bool = False
    shift_mode: str = "manual"
    cadence_band: tuple[float, float] = SHIFT_BAND_RPM
    target_power_w: float = DESIRED_POWER_W
    auto_resume_s: float | None = None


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
    # #175: averages since the start of the ride (active time only).
    average_speed_mps: float | None = None
    average_power_w: float | None = None
    # #189: expected active riding time to the finish, for the arrival time in the UI.
    expected_remaining_s: float | None = None
    # ADR 0048: position on the whole route segment where this ride started (0 = route start).
    start_offset_m: float = 0.0
    # #216: time-lapse factor of a simulation without trainer; None for every other ride.
    simulation_speed: int | None = None
    # #261: whether the operating system keeps screen and PC awake for this ride.
    keep_awake: KeepAwakeStatus = "off"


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
        telemetry_wait_s: float | None = None,
        gearbox_config: GearboxConfig = DEFAULT_GEARBOX,
        device_id: str = MOCK_DEVICE.device_id,
        trainer_type: str = "mock",
        telemetry_only: bool = False,
        auto_start: bool = False,
        simulation_clock: ScaledClock | None = None,
    ) -> None:
        validate_segment(segment)
        if simulation_clock is not None and (
            clock is not simulation_clock or not isinstance(trainer, MockTrainer)
            or trainer_type != "mock"
        ):
            raise ValueError("A simulation runs only on the MockTrainer and its own scaled clock")
        if prepare_timeout_s is None:
            prepare_timeout_s = command_timeout_s
        # Real-time wait for the next telemetry sample; without it a lost link becomes a fault.
        # It equals sample_timeout_s unless a test drives a manual clock, where the engine clock
        # and real time differ and a slow runner must not turn into a lost link.
        if telemetry_wait_s is None:
            telemetry_wait_s = sample_timeout_s
        if not all(
            isfinite(v) and v > 0
            for v in (sample_timeout_s, command_timeout_s, prepare_timeout_s, telemetry_wait_s)
        ):
            raise ValueError("Timeouts must be finite and positive")
        self.id = str(uuid4())
        self._segment = segment
        self._route_name = route_name[:200]
        self._trainer = trainer
        self._device_id = device_id
        self._trainer_type = trainer_type
        self._telemetry_only = telemetry_only
        self._auto_start = auto_start
        self._pedal_since_s: float | None = None
        # ADR 0021: the virtual-gear ERG mode is the only physical load mode (SIM removed).
        self._physical_grade = trainer_type in GEAR_CONTROL_TYPES
        self._physical_gears = trainer_type in GEAR_CONTROL_TYPES
        self._clock = clock
        self._simulation_clock = simulation_clock
        # #227: told where a simulation ended, for "Letzte Fahrt fortsetzen".
        self._simulation_ended: Callable[[SessionSnapshot], None] | None = None
        self._parameters = parameters
        self._sample_timeout_s = sample_timeout_s
        self._command_timeout_s = command_timeout_s
        self._prepare_timeout_s = prepare_timeout_s
        self._telemetry_wait_s = telemetry_wait_s
        self._state = TrainingState()
        self._keep_awake: KeepAwake | None = None
        self._power_average = RideAverage()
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
        self._start_offset_m = 0.0
        self._gearbox = GearboxState.start(gearbox_config)
        self._gear_revision = 0
        self._gear_source: str | None = None
        self._auto = AutoShift()
        self._climb_memory = ClimbMemory()
        self._manual_since_s: float | None = None
        self._manual_fast_since_s: float | None = None
        self._settings = SettingsSnapshot()
        self._history: HistoryRecorder | None = None
        self._load_mode = "ftms_gear" if self._physical_gears else "simulation"
        if simulation_clock is not None:
            # #216 follow-up: a simulation rides with the automatic gearbox like a real ride; the
            # MockTrainer only acknowledges the gear load in memory.
            self._load_mode = "mock_gear"
        self._confirmed_load: LoadTarget | None = None
        self._load_command_gear: int | None = None
        self._load_torque_nm = 0.0
        self._load_ramp_power_w = 0.0
        # Coasting hold (ADR 0021): ramp value and start of the current coasting phase.
        self._coast_hold_power_w = 0.0
        self._coast_since_s: float | None = None
        self._mock_input_revision = 0
        self._diagnostic_capabilities: dict[str, bool | float] | None = None
        self._bluetooth_os_error: int | None = None
        self._interruptible_command: asyncio.Future[object] | None = None
        self._stop_task: asyncio.Task[SessionSnapshot] | None = None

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
            if self._closed or self._state.phase not in {Phase.READY, Phase.RUNNING}:
                raise SessionConflict("Gear changes require a ready or running session")
            if (direction is None) == (number is None):
                raise ValueError("Exactly one gear selection is required")
            if self._auto_available:
                # ADR 0023/0037: a manual shift overrides the automatic gearbox for 10 s.
                if self._manual_since_s is None:
                    self._gear_revision += 1
                    trace_event("manual_override")
                self._manual_since_s = self._clock.now_s()
                self._manual_fast_since_s = None
                self._auto.reset()
            selected = (
                self._gearbox.shift(direction)
                if direction is not None
                else self._gearbox.select(number)
            )
            trace_event("manual_shift", direction=direction, number=number,
                        gear_before=self._gearbox.number, gear_after=selected.number,
                        changed=selected != self._gearbox)
            if selected != self._gearbox:
                self._gear_revision += 1
                self._gear_source = "ui"
            self._gearbox = selected
            return self._gearbox

    @property
    def _auto_available(self) -> bool:
        return self._load_mode in {"mock_gear", "ftms_gear"}

    @property
    def _shift_mode(self) -> str:
        return "auto" if self._auto_available and self._manual_since_s is None else "manual"

    def _auto_resume_s(self, now: float) -> float | None:
        if not self._auto_available or self._manual_since_s is None:
            return None
        return max(0.0, MANUAL_HOLD_S - (now - self._manual_since_s))

    async def configure_gearbox(self, config: GearboxConfig) -> GearboxState:
        async with self._lock:
            if self._closed or self._state.phase not in {Phase.DISCONNECTED, Phase.READY}:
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
            self._manual_since_s = None
            self._auto.reset()
            self._climb_memory.reset()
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

    def configure_start_offset(self, start_offset_m: float) -> None:
        """ADR 0048: record where the (already trimmed) segment starts on the whole route."""
        if self._state.phase != Phase.DISCONNECTED or self._closed:
            raise SessionConflict("Start position is fixed for this session")
        if not isfinite(start_offset_m) or start_offset_m < 0:
            raise ValueError("Start position must be finite and nonnegative")
        self._start_offset_m = start_offset_m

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

    def configure_simulation_end(self, callback: Callable[["SessionSnapshot"], None]) -> None:
        self._simulation_ended = callback

    def configure_keep_awake(self, keep_awake: KeepAwake) -> None:
        self._keep_awake = keep_awake

    def _commit(self, state: TrainingState) -> None:
        changed = (self._state.phase, self._state.reason) != (state.phase, state.reason)
        # Cancelling a simulation before it starts must preserve the previous resume point.
        ended = (self._simulation_ended is not None and state.phase in TERMINAL_PHASES
                 and self._state.phase in {Phase.RUNNING, Phase.PAUSED})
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
            if self._keep_awake is not None:
                self._keep_awake.follow(state.phase)

        self._record("state" if changed else "telemetry")
        if ended and self._simulation_ended is not None:
            self._simulation_ended(self.snapshot())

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
                max_gear=self._gearbox.config.gear_count,
                load_strategy=self._load_mode,
                shift_mode=self._shift_mode,
                cadence_band=SHIFT_BAND_RPM,
                target_power_w=round(self._auto.power_floor_w, 1),
                auto_resume_s=self._auto_resume_s(self._clock.now_s()),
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
            average_speed_mps(position, self._state.elapsed_s),
            self._power_average.average,
            expected_remaining_s(
                self._original,
                position,
                max(0.0, self._segment.distance_m - position),
                self._state.elapsed_s,
            ),
            self._start_offset_m,
            self._simulation_clock.speed if self._simulation_clock is not None else None,
            self._keep_awake.status if self._keep_awake is not None else "off",
        )

    @property
    def simulation(self) -> bool:
        return self._simulation_clock is not None

    async def set_simulation_speed(self, speed: int) -> SessionSnapshot:
        """#216: changes only the time lapse of a simulation; never touches a trainer."""
        async with self._lock:
            if self._simulation_clock is None or self._state.phase in TERMINAL_PHASES:
                raise SessionConflict("Only an active simulation has a speed")
            self._simulation_clock.set_speed(speed)
            trace_event("simulation_speed", speed=speed)
            return self.snapshot()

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
        self._coast_hold_power_w = 0.0
        self._coast_since_s = None
        if self._telemetry_only:
            self._stop_confirmed = None  # Virtual pause/stop, no physical acknowledgement.
            self._applied = None
            return True
        try:
            await self._command(self._trainer.stop())
        except Exception as error:
            trace_event("ride_error", where="stop", **error_details(error))
            self._stop_confirmed = False
            return False
        # A session that never sent a simulation command has no physical stop to confirm.
        if self._trainer_type not in GEAR_CONTROL_TYPES or self._applied is not None:
            self._stop_confirmed = True
        if gear_controlled or control_attempted:
            self._stop_confirmed = True
        self._applied = None
        return True

    async def _disconnect(self) -> bool:
        try:
            await self._command(self._trainer.disconnect())
        except Exception as error:
            trace_event("ride_error", where="disconnect", **error_details(error))
            return False
        return True

    async def _fail(self, reason: str, *, stop_attempted: bool = False) -> None:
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
        except Exception as error:
            trace_event("ride_error", where="prepare", **error_details(error))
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
                sample = await asyncio.wait_for(anext(stream), timeout=self._telemetry_wait_s)
                async with self._lock:
                    if not await self._receive(sample):
                        break
        except asyncio.CancelledError:
            raise
        except Exception as error:
            trace_event("ride_error", where="telemetry", **error_details(error))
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
        if self._state.phase == Phase.READY and self._auto_start:
            started = await self._pedal_start(now, sample.values)
            if started is not None:
                return started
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
        # #175: the measured power of this running interval, as displayed ("Leistung").
        self._power_average.add(candidate.elapsed_s - self._state.elapsed_s, sample.values.power_w)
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
        grade_clamped = False
        if self._physical_gears:
            route_grade = target
            target = min(FTMS_GEAR_GRADE_LIMIT_PCT, max(-FTMS_GEAR_GRADE_LIMIT_PCT, target))
            grade_clamped = target != route_grade
        else:
            target = min(self._max_grade, max(self._min_grade, target))
        interval = max(0.0, now - self._command_s) if self._command_s is not None else 0.0
        planned: LoadTarget | None = None
        ahead: float | None = None
        try:
            if self._load_mode in {"mock_gear", "ftms_gear"}:
                previous_torque_nm = self._load_torque_nm
                previous_power_w = self._load_ramp_power_w
                cadence = sample.values.cadence_rpm
                if self._physical_gears and cadence < FTMS_GEAR_LOAD_LIMITS.low_cadence_rpm:
                    if self._coast_since_s is None and previous_power_w > 0:
                        self._coast_since_s = now
                        self._coast_hold_power_w = previous_power_w
                elif self._physical_gears and self._coast_since_s is not None:
                    previous_power_w = resume_power_w(
                        held_power_w=self._coast_hold_power_w,
                        coasting_s=now - self._coast_since_s, cadence_rpm=cadence,
                    )
                    previous_torque_nm = previous_power_w / (cadence / 60 * 2 * pi)
                    trace_event("coast_resume", coasting_s=round(now - self._coast_since_s, 1),
                                resume_power_w=round(previous_power_w, 1))
                    self._coast_since_s = None
                    self._coast_hold_power_w = 0.0
                if self._auto_available:
                    power = self._model_power(candidate.motion.speed_mps, target, cadence)
                    # ADR 0040/0044: grade change 8 s (40-150 m) ahead on the route; ADR 0045:
                    # an announced climb is held until the rider is on it.
                    lookahead_m = lookahead_for_speed(candidate.motion.speed_mps)
                    ahead = self._climb_memory.update(
                        candidate.motion.distance_m,
                        grade_change_ahead(
                            self._segment, candidate.motion.distance_m,
                            lookahead_m=lookahead_m,
                            change_pct=self._auto.config.grade_change_ahead_pct),
                        lookahead_m)
                    if self._take_over_due(now, cadence):
                        self._manual_since_s = None
                        self._manual_fast_since_s = None
                        self._gear_revision += 1
                        trace_event("auto_resumed")
                        # ADR 0029: decide at once on the current values, with the usual
                        # hysteresis and dwell (the timers ran during the override).
                        gearbox = self._gearbox
                        self._apply_auto_step(gearbox.number, cadence, self._auto.take_over(
                            now_s=now, cadence_rpm=cadence, power_w=power,
                            gear=gearbox.number, ratios=gearbox.config.ratios,
                            grade_change_ahead_pct=ahead), ahead)
                    elif self._shift_mode == "auto":
                        self._auto_shift(now, cadence, candidate.motion.speed_mps, power, ahead,
                                         grade_pct=target)
                    else:
                        # Manual override: never shift, only keep the cadence timers running.
                        self._auto.observe(now_s=now, cadence_rpm=cadence, power_w=power,
                                           grade_change_ahead_pct=ahead)
                request = plan_gear_load(
                    speed_mps=candidate.motion.speed_mps,
                    grade_pct=target,
                    cadence_rpm=sample.values.cadence_rpm,
                    gear_ratio=self._gearbox.ratio,
                    parameters=self._parameters,
                    previous_torque_nm=previous_torque_nm,
                    duration_s=min(self._sample_timeout_s, 5.0, interval),
                    physical=self._physical_gears,
                    previous_power_w=previous_power_w,
                    # The virtual physics already integrates inertia. Feeding its acceleration
                    # back into physical resistance cancels the grade force while slowing down.
                    acceleration_mps2=(candidate.motion.speed_mps - self._state.motion.speed_mps)
                    / duration
                    if duration > 0 and not self._physical_gears
                    else 0.0,
                )
                if grade_clamped:
                    request = replace(request, limited_by=(*request.limited_by, "grade_limit"))
                planned = request
                await self._apply_gear_load(request)
            elif not self._telemetry_only:
                previous = self._applied if self._applied is not None else 0.0
                change = GRADE_RATE_PCT_PER_S * interval
                applied = min(previous + change, max(previous - change, target))
                await self._set_simulation(applied)
                self._applied = applied
        except _StopRequested:
            return False
        except Exception as error:
            trace_event("ride_error", where="telemetry_tick", **error_details(error))
            await self._fail("command_failed")
            return False
        self._command_s = self._clock.now_s()
        if self._physical_grade and sample.values.cadence_rpm < EXPERIMENTAL_MIN_CADENCE_RPM:
            candidate = replace(candidate, reason="coasting")
        else:
            candidate = replace(candidate, reason="running")
        self._commit(candidate)
        self._tick_s = now
        if self._simulation_clock is not None and isinstance(self._trainer, MockTrainer):
            # The virtual rider's next sample: cadence from the new speed and the current gear.
            power_w, cadence_rpm = rider_inputs(
                candidate.motion.speed_mps, self._gearbox.ratio, MOCK_LOAD_LIMITS.wheel_radius_m)
            self._trainer.set_inputs(MockInputs(power_w, cadence_rpm))
        values = sample.values
        ride_log(
            "ride_tick", elapsed_s=round(candidate.elapsed_s, 1),
            distance_m=round(candidate.motion.distance_m, 1),
            speed_kmh=round(candidate.motion.speed_mps * 3.6, 1),
            cadence_rpm=values.cadence_rpm, power_w=values.power_w,
            grade_pct=None if target is None else round(target, 2),
            gear=self._gearbox.number, shift_mode=self._shift_mode,
            auto_resume_s=self._auto_resume_s(now),
            grade_change_ahead_pct=None if ahead is None else round(ahead, 1),
            target_power_w=None if planned is None else round(planned.target_power_w, 1),
            requested_power_w=None if planned is None or planned.requested_power_w is None
            else round(planned.requested_power_w, 1),
            limited_by=None if planned is None else ",".join(planned.limited_by),
        )
        return True

    async def _pedal_start(self, now: float, values: TelemetryValues) -> bool | None:
        """Presses Start for the rider after AUTO_START_S of pedalling (ADR 0038).

        Returns None while waiting, else whether the reader goes on.
        """
        cadence = values.cadence_rpm
        if cadence is None or cadence < AUTO_START_RPM or values.power_w is None:
            self._pedal_since_s = None
            return None
        if self._pedal_since_s is None:
            self._pedal_since_s = now
            return None
        if now - self._pedal_since_s < AUTO_START_S or not self.snapshot().telemetry_ready:
            return None
        self._pedal_since_s = None
        trace_event("training_action", action="start", source="pedalling",
                    cadence_rpm=round(cadence))
        await self._action_locked("start")
        return self._state.phase in ACTIVE_PHASES

    def _take_over_due(self, now: float, cadence_rpm: float) -> bool:
        """Manual override ends after the hold time or after 2 s above the upshift threshold."""
        if self._manual_since_s is None:
            return False
        if cadence_rpm > SHIFT_BAND_RPM[1]:
            if self._manual_fast_since_s is None:
                self._manual_fast_since_s = now
        else:
            self._manual_fast_since_s = None
        fast = self._manual_fast_since_s is not None and now - self._manual_fast_since_s >= DWELL_S
        return fast or self._auto_resume_s(now) == 0.0

    def _model_power(self, speed_mps: float, grade_pct: float, cadence_rpm: float) -> float:
        """Road load of the current gear at the current cadence, without ramp or caps."""
        load = calculate_load(
            speed_mps=speed_mps, grade_pct=grade_pct, cadence_rpm=cadence_rpm,
            gear_ratio=self._gearbox.ratio, parameters=self._parameters,
            previous_torque_nm=0.0, duration_s=0.0,
            limits=FTMS_GEAR_LOAD_LIMITS if self._physical_gears else MOCK_LOAD_LIMITS,
        )
        return load.requested_power_w or 0.0

    def _auto_shift(self, now: float, cadence_rpm: float, speed_mps: float,
                    power_w: float, grade_change_ahead_pct: float = 0.0,
                    grade_pct: float | None = None) -> None:
        gearbox = self._gearbox
        limits = FTMS_GEAR_LOAD_LIMITS if self._physical_gears else MOCK_LOAD_LIMITS
        step = self._auto.update(
            now_s=now, cadence_rpm=cadence_rpm, speed_mps=speed_mps, power_w=power_w,
            gear=gearbox.number, start_gear=gearbox.config.start_gear,
            ratios=gearbox.config.ratios, grade_change_ahead_pct=grade_change_ahead_pct,
            grade_pct=grade_pct, wheel_radius_m=limits.wheel_radius_m,
        )
        self._apply_auto_step(gearbox.number, cadence_rpm, step, grade_change_ahead_pct)

    def _apply_auto_step(self, number: int, cadence_rpm: float, step: int,
                         grade_change_ahead_pct: float = 0.0) -> None:
        if not step:
            return
        self._gearbox = self._gearbox.select(number + step)
        self._gear_revision += 1
        self._gear_source = "auto"
        trace_event("auto_shift", gear=self._gearbox.number, step=step,
                    cadence_rpm=round(cadence_rpm, 1),
                    grade_change_ahead_pct=round(grade_change_ahead_pct, 1))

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
            except Exception as error:
                trace_event("ride_error", where="action", **error_details(error))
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


# #216: sample age and tick gap in virtual seconds. At 10x the usual 5 s would be 0.5 s of real
# time, so a short stall of the event loop would fault the ride; the virtual rider has no sensor
# to lose.
SIMULATION_SAMPLE_TIMEOUT_S = 5.0 * max(SIMULATION_SPEEDS)


def create_simulation_engine(segment: SegmentProfile, name: str, speed: int) -> TrainingEngine:
    """#216: virtual rider on the MockTrainer in scaled time; no Bluetooth, no load commands."""
    clock = ScaledClock(speed)
    return TrainingEngine(
        segment, name, MockTrainer(clock=clock), clock, simulation_clock=clock,
        sample_timeout_s=SIMULATION_SAMPLE_TIMEOUT_S, telemetry_wait_s=5.0,
    )


class SessionManager:
    def __init__(
        self,
        factory: Callable[[SegmentProfile, str], TrainingEngine] = create_training_engine,
    ) -> None:
        self.current: TrainingEngine | None = None
        self._factory = factory
        self.history: HistoryService | None = None
        # #227: remembers the end of the last simulation (set by the app).
        self.simulation_ended: Callable[[SessionSnapshot], None] | None = None
        # #261: set by the app; held while a ride is running or paused.
        self.keep_awake: KeepAwake | None = None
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
        start_offset_m: float = 0.0,
        record: bool = True,
    ) -> SessionSnapshot:
        async with self._lock:
            if self._closed:
                raise SessionConflict("Session manager is closed")
            if self.current is not None:
                if self.current.snapshot().state not in TERMINAL_PHASES:
                    raise SessionConflict("An active session already exists")
                await self.current.close()
            engine = (engine_factory or self._factory)(segment, name)
            # #216: a simulation is never recorded (no history, no "continue last ride").
            if self.history is not None and record:
                engine.configure_history(self.history.recorder())
            if engine.simulation and self.simulation_ended is not None:
                engine.configure_simulation_end(self.simulation_ended)
            if settings is not None:
                engine.configure_settings(settings)
            if route_id is not None:
                engine.configure_saved_route(route_id)
            if original is not None:
                engine.configure_original(original)
            if start_offset_m:
                engine.configure_start_offset(start_offset_m)
            if self.keep_awake is not None:
                engine.configure_keep_awake(self.keep_awake)
            self.current = engine
            return await engine.prepare()

    async def close(self) -> None:
        async with self._lock:
            self._closed = True
            try:
                if self.current is not None:
                    await self.current.close()
            finally:
                if self.keep_awake is not None:
                    self.keep_awake.release()
