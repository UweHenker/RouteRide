from dataclasses import replace

import pytest

from routeride.domain.physics import MotionState, PhysicsParameters
from routeride.domain.route_profile import build_profile
from routeride.domain.routes import ImportedRoute, RoutePoint, RouteSegment, RouteTrack
from routeride.domain.training import (
    InvalidTransition,
    Phase,
    TrainingState,
    advance_training,
    transition,
    validate_segment,
)


def segment(length_deg=0.001, height=100):
    route = ImportedRoute(
        "Synthetic",
        (
            RouteTrack(
                None,
                (
                    RouteSegment(
                        (
                            RoutePoint(0, 0, 100, None),
                            RoutePoint(0, length_deg, height, None),
                        )
                    ),
                ),
            ),
        ),
        (),
    )
    return build_profile(route).segments[0]


def running():
    state = TrainingState()
    for action in ("connect", "ready", "start"):
        state = transition(state, action)
    return state


def test_complete_transition_sequence_and_explicit_resume():
    state = TrainingState()
    for action, expected in [
        ("connect", Phase.CONNECTING),
        ("ready", Phase.READY),
        ("start", Phase.RUNNING),
        ("pause", Phase.PAUSED),
        ("resume", Phase.RUNNING),
        ("stop", Phase.FINISHED),
    ]:
        state = transition(state, action)
        assert state.phase == expected
    assert state.reason == "stopped"


@pytest.mark.parametrize(
    "phase,action",
    [
        (Phase.DISCONNECTED, "start"),
        (Phase.READY, "resume"),
        (Phase.RUNNING, "start"),
        (Phase.PAUSED, "start"),
        (Phase.FINISHED, "resume"),
        (Phase.FAULT, "resume"),
        (Phase.READY, "pause"),
        (Phase.FINISHED, "stop"),
    ],
)
def test_invalid_transitions_are_rejected(phase, action):
    with pytest.raises(InvalidTransition):
        transition(TrainingState(phase=phase), action)


def test_pause_does_not_advance_and_resume_starts_from_standstill():
    route = segment()
    state = advance_training(running(), route, 2, 200)
    paused = transition(state, "pause")
    assert paused.motion.speed_mps == 0
    assert paused.motion.distance_m == state.motion.distance_m
    assert paused.elapsed_s == state.elapsed_s
    assert advance_training(paused, route, 5, 200) is paused
    resumed = transition(paused, "resume")
    later = advance_training(resumed, route, 1, 200)
    assert later.motion.distance_m > paused.motion.distance_m
    assert later.elapsed_s == pytest.approx(paused.elapsed_s + 1)


def test_finishes_at_exact_target_and_never_runs_afterwards():
    route = segment(0.000005)
    state = running()
    for _ in range(20):
        state = advance_training(state, route, 1, 200)
        if state.phase == Phase.FINISHED:
            break
    assert state.phase == Phase.FINISHED
    assert state.reason == "completed"
    assert state.motion.distance_m == route.distance_m
    assert state.motion.speed_mps == 0
    assert 0 < state.elapsed_s < 20
    assert advance_training(state, route, 1, 200) is state


def test_unknown_power_pauses_and_fresh_power_does_not_automatically_resume():
    route = segment()
    state = advance_training(running(), route, 1, 200)
    paused = advance_training(state, route, 1, None)
    assert paused.phase == Phase.PAUSED
    assert paused.reason == "missing_power"
    assert paused.motion.distance_m == state.motion.distance_m
    assert paused.elapsed_s == state.elapsed_s
    assert advance_training(paused, route, 1, 200) is paused


def test_known_zero_power_coasts_downhill():
    state = advance_training(running(), segment(height=95), 1, 0)
    assert state.phase == Phase.RUNNING
    assert state.motion.speed_mps > 0
    assert state.motion.distance_m > 0


def test_road_distance_is_projected_to_horizontal_gpx_distance():
    from math import atan, cos

    from routeride.domain.physics import advance
    from routeride.domain.route_profile import interpolate

    route = segment(height=110)
    state = replace(running(), motion=MotionState(5))
    grade = interpolate(route, 0).grade_pct
    expected = advance(MotionState(5), 0.02, 200, grade)
    actual = advance_training(state, route, 0.02, 200)
    assert actual.motion.distance_m == pytest.approx(
        expected.state.distance_m * cos(atan(grade / 100))
    )
    assert actual.motion.speed_mps == expected.state.speed_mps


@pytest.mark.parametrize("phase", [Phase.CONNECTING, Phase.READY, Phase.RUNNING, Phase.PAUSED])
def test_fault_stops_motion_and_retains_progress(phase):
    state = TrainingState(phase=phase, motion=MotionState(5, 12), elapsed_s=3)
    fault = transition(state, "fault", reason="connection_lost")
    assert fault.phase == Phase.FAULT
    assert fault.motion == MotionState(0, 12)
    assert fault.elapsed_s == 3


@pytest.mark.parametrize("route", [segment(0), segment(height=None)])
def test_unusable_segments_are_not_silently_repaired(route):
    with pytest.raises(ValueError):
        validate_segment(route)


@pytest.mark.parametrize("duration", [-1, 11, float("nan"), float("inf")])
def test_invalid_durations_rejected(duration):
    with pytest.raises(ValueError):
        advance_training(running(), segment(), duration, 200)


def test_numerical_settings_do_not_change_topography_or_inputs():
    route = segment(height=105)
    state = running()
    parameters = PhysicsParameters(total_mass_kg=100)
    a = advance_training(state, route, 1, 200, parameters)
    b = advance_training(state, route, 1, 200, parameters)
    assert a == b
    assert state.motion.distance_m == 0
    assert route == segment(height=105)
