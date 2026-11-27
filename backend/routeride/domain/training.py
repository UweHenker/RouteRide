"""Pure training transitions and route progress; no clocks, I/O, or trainer commands."""

from dataclasses import dataclass, replace
from enum import StrEnum
from math import atan, ceil, cos, isfinite, sqrt
from types import MappingProxyType

from routeride.domain.physics import (
    DEFAULT_PARAMETERS,
    MAX_DURATION_S,
    MAX_GRADE_PCT,
    MAX_POWER_W,
    MotionState,
    PhysicsParameters,
    advance,
    forces,
)
from routeride.domain.route_profile import SegmentProfile, interpolate


class Phase(StrEnum):
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    READY = "ready"
    RUNNING = "running"
    PAUSED = "paused"
    FINISHED = "finished"
    FAULT = "fault"


class InvalidTransition(ValueError):
    pass


@dataclass(frozen=True)
class TrainingState:
    phase: Phase = Phase.DISCONNECTED
    motion: MotionState = MotionState()
    elapsed_s: float = 0.0
    reason: str = "disconnected"


TRANSITIONS = MappingProxyType(
    {
        (Phase.DISCONNECTED, "connect"): Phase.CONNECTING,
        (Phase.CONNECTING, "ready"): Phase.READY,
        (Phase.READY, "start"): Phase.RUNNING,
        (Phase.RUNNING, "pause"): Phase.PAUSED,
        (Phase.PAUSED, "resume"): Phase.RUNNING,
        (Phase.READY, "stop"): Phase.FINISHED,
        (Phase.RUNNING, "stop"): Phase.FINISHED,
        (Phase.PAUSED, "stop"): Phase.FINISHED,
    }
)
ACTIVE_PHASES = frozenset({Phase.CONNECTING, Phase.READY, Phase.RUNNING, Phase.PAUSED})
TERMINAL_PHASES = frozenset({Phase.DISCONNECTED, Phase.FINISHED, Phase.FAULT})


def transition(state: TrainingState, action: str, *, reason: str | None = None) -> TrainingState:
    target = (
        Phase.FAULT
        if action == "fault" and state.phase in ACTIVE_PHASES
        else (TRANSITIONS.get((state.phase, action)))
    )
    if target is None:
        raise InvalidTransition(f"Cannot {action} from {state.phase}")
    motion = state.motion if target == Phase.RUNNING else replace(state.motion, speed_mps=0)
    return replace(
        state,
        phase=target,
        motion=motion,
        reason=reason or ("stopped" if action == "stop" else target.value),
    )


def validate_segment(segment: SegmentProfile) -> None:
    if not isfinite(segment.distance_m) or segment.distance_m <= 0 or len(segment.points) < 2:
        raise ValueError("Training requires a segment with positive distance")
    if any(
        p.elevation_m is None
        or p.grade_pct is None
        or not isfinite(p.grade_pct)
        or abs(p.grade_pct) > MAX_GRADE_PCT
        for p in segment.points
    ):
        raise ValueError("Training requires complete, unambiguous elevations")


def advance_training(
    state: TrainingState,
    segment: SegmentProfile,
    duration_s: float,
    power_w: float | None,
    parameters: PhysicsParameters = DEFAULT_PARAMETERS,
) -> TrainingState:
    if not isfinite(duration_s) or not 0 <= duration_s <= MAX_DURATION_S:
        raise ValueError("Invalid training duration")
    if power_w is not None and (not isfinite(power_w) or not 0 <= power_w <= MAX_POWER_W):
        raise ValueError("Invalid training power")
    if state.phase != Phase.RUNNING or duration_s == 0:
        return state
    if power_w is None:
        return transition(state, "pause", reason="missing_power")
    if not 0 <= state.motion.distance_m < segment.distance_m:
        raise ValueError("Position outside active segment")
    count = ceil(duration_s / parameters.max_substep_s)
    step_s = duration_s / count
    position = state.motion.distance_m
    speed = state.motion.speed_mps
    elapsed = state.elapsed_s
    for _ in range(count):
        grade = interpolate(segment, position).grade_pct
        if grade is None:
            return transition(
                replace(state, motion=MotionState(speed, position), elapsed_s=elapsed),
                "pause",
                reason="missing_grade",
            )
        road = advance(MotionState(speed), step_s, power_w, grade, parameters).state
        projection = cos(atan(grade / 100))
        increment = road.distance_m * projection
        remaining = segment.distance_m - position
        if increment >= remaining:
            # Solve constant-acceleration travel time within this final substep.
            acceleration = forces(speed, power_w, grade, parameters).net_n / (
                parameters.effective_mass_kg
            )
            road_remaining = remaining / projection
            denominator = speed + sqrt(max(0.0, speed * speed + 2 * acceleration * road_remaining))
            used_s = 2 * road_remaining / denominator if denominator > 0 else step_s
            return TrainingState(
                Phase.FINISHED,
                MotionState(0, segment.distance_m),
                elapsed + min(step_s, max(0.0, used_s)),
                "completed",
            )
        position += increment
        speed = road.speed_mps
        elapsed += step_s
    return replace(state, motion=MotionState(speed, position), elapsed_s=elapsed)
