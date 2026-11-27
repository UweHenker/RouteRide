"""Analytical reference cases independent of the numerical implementation."""

from dataclasses import replace
from math import atan, sin, sqrt

import pytest

from routeride.domain.physics import (
    GRAVITY_MPS2,
    MotionState,
    PhysicsParameters,
    advance,
    forces,
)
from routeride.domain.route_profile import build_profile, interpolate
from routeride.domain.routes import ImportedRoute, RoutePoint, RouteSegment, RouteTrack

IDEAL = PhysicsParameters(rotating_mass_kg=0, air_density_kg_m3=0, crr=0, efficiency=1)


def test_no_forces_preserve_speed_and_integrate_exact_distance() -> None:
    result = advance(MotionState(5, 7), 10, 0, 0, IDEAL)
    assert result.state.speed_mps == 5
    assert result.state.distance_m == pytest.approx(57)
    assert result.integrated_s == 10
    assert result.blocked_reason is None


def test_zero_watts_and_standstill_on_flat_do_not_create_motion() -> None:
    result = advance(MotionState(), 10, 0, 0)
    assert result.state == MotionState()
    assert result.integrated_s == 10


def test_positive_power_starts_motion_without_dividing_by_zero() -> None:
    result = advance(MotionState(), 1, 200, 0)
    assert 0 < result.state.speed_mps < 4
    assert result.state.distance_m > 0


def test_driving_force_is_bounded_and_never_exceeds_available_power() -> None:
    parameters = PhysicsParameters()
    for speed in (0, 0.01, 0.5, 1, 5, 20):
        force = forces(speed, 5000, 0, parameters)
        assert force.drive_n <= parameters.max_drive_force_n
        assert force.drive_n * speed <= parameters.efficiency * 5000 + 1e-9
    assert forces(0, 0, 0, parameters).drive_n == 0


def test_downhill_zero_power_matches_constant_acceleration_reference() -> None:
    parameters = replace(IDEAL, total_mass_kg=100)
    acceleration = GRAVITY_MPS2 * sin(atan(0.1))
    result = advance(MotionState(), 10, 0, -10, parameters)
    assert result.state.speed_mps == pytest.approx(acceleration * 10)
    assert result.state.distance_m == pytest.approx(0.5 * acceleration * 100)


def test_uphill_stop_uses_stop_time_not_the_full_interval_for_distance() -> None:
    deceleration = GRAVITY_MPS2 * sin(atan(0.1))
    result = advance(MotionState(5), 10, 0, 10, IDEAL)
    assert result.state.speed_mps == 0
    assert result.state.distance_m == pytest.approx(25 / (2 * deceleration))
    # Continuing without power never rolls the virtual bike backwards.
    later = advance(result.state, 10, 0, 10, IDEAL)
    assert later.state == result.state


def test_constant_power_reference_conserves_energy_with_numerical_tolerance() -> None:
    initial_speed, duration, power = 5, 10, 200
    expected_speed = sqrt(initial_speed**2 + 2 * power * duration / IDEAL.total_mass_kg)
    expected_distance = IDEAL.total_mass_kg / (3 * power) * (expected_speed**3 - initial_speed**3)
    result = advance(MotionState(initial_speed), duration, power, 0, IDEAL)
    assert result.state.speed_mps == pytest.approx(expected_speed, abs=0.005)
    assert result.state.distance_m == pytest.approx(expected_distance, rel=0.001)


def test_grade_and_mass_affect_motion_in_the_expected_direction() -> None:
    state = MotionState(5)
    downhill = advance(state, 10, 200, -5).state
    flat = advance(state, 10, 200, 0).state
    uphill = advance(state, 10, 200, 5).state
    heavy = advance(state, 10, 200, 5, PhysicsParameters(total_mass_kg=150)).state
    assert downhill.speed_mps > flat.speed_mps > uphill.speed_mps > heavy.speed_mps
    assert downhill.distance_m > flat.distance_m > uphill.distance_m > heavy.distance_m


def test_wind_resistance_has_a_sign_and_tailwind_can_propel_a_coasting_bike() -> None:
    head = forces(5, 0, 0, PhysicsParameters(wind_mps=10))
    calm = forces(5, 0, 0, PhysicsParameters(wind_mps=0))
    tail = forces(5, 0, 0, PhysicsParameters(wind_mps=-10))
    assert head.aerodynamic_n > calm.aerodynamic_n > 0 > tail.aerodynamic_n
    assert advance(MotionState(), 10, 0, 0, PhysicsParameters(wind_mps=-10)).state.speed_mps > 0
    assert advance(MotionState(), 10, 0, 0, PhysicsParameters(wind_mps=10)).state.speed_mps == 0


@pytest.mark.parametrize("grade", [0, 5, -1])
def test_equilibrium_power_keeps_speed_constant(grade) -> None:
    parameters = PhysicsParameters()
    speed = 10
    resistance = forces(speed, 0, grade, parameters)
    needed_force = resistance.gravity_n + resistance.rolling_n + resistance.aerodynamic_n
    assert needed_force > 0
    power = needed_force * speed / parameters.efficiency
    result = advance(MotionState(speed), 10, power, grade, parameters)
    assert result.state.speed_mps == pytest.approx(speed, abs=1e-10)
    assert result.state.distance_m == pytest.approx(100)


@pytest.mark.parametrize(
    "power,grade,reason",
    [(None, 0, "missing_power"), (None, -10, "missing_power"), (200, None, "missing_grade")],
)
def test_unknown_input_freezes_state_instead_of_coasting(power, grade, reason) -> None:
    initial = MotionState(5, 42)
    result = advance(initial, 10, power, grade)
    assert result.state is initial
    assert result.integrated_s == 0
    assert result.blocked_reason == reason


def test_zero_duration_is_identity_and_results_are_deterministic() -> None:
    state = MotionState(5, 3)
    assert advance(state, 0, 200, 5).state is state
    assert advance(state, 10, 200, 5) == advance(state, 10, 200, 5)
    a = advance(state, 10, 200, 5).state
    b = state
    for _ in range(10):
        b = advance(b, 1, 200, 5).state
    assert b.speed_mps == pytest.approx(a.speed_mps)
    assert b.distance_m == pytest.approx(a.distance_m)


def test_reduced_substeps_converge_to_a_finer_reference() -> None:
    state = MotionState(1)
    fine = advance(state, 10, 300, 3, PhysicsParameters(max_substep_s=0.001)).state
    normal = advance(state, 10, 300, 3).state
    coarse = advance(state, 10, 300, 3, PhysicsParameters(max_substep_s=0.1)).state
    assert abs(normal.speed_mps - fine.speed_mps) < abs(coarse.speed_mps - fine.speed_mps)
    assert normal.speed_mps == pytest.approx(fine.speed_mps, abs=0.02)
    assert normal.distance_m == pytest.approx(fine.distance_m, abs=0.1)


def test_original_route_profile_is_unchanged_and_supplies_grade() -> None:
    route = ImportedRoute(
        "Synthetic",
        (
            RouteTrack(
                None,
                (
                    RouteSegment(
                        (
                            RoutePoint(0, 0, 100, None),
                            RoutePoint(0, 0.001, 110, None),
                        )
                    ),
                ),
            ),
        ),
        (),
    )
    profile = build_profile(route)
    sample = interpolate(profile.segments[0], 10)
    assert sample.grade_pct is not None and sample.grade_pct > 0
    uphill = advance(MotionState(5), 1, 200, sample.grade_pct)
    flat = advance(MotionState(5), 1, 200, 0)
    assert uphill.state.speed_mps < flat.state.speed_mps
    assert profile == build_profile(route)


@pytest.mark.parametrize(
    "field,value",
    [
        ("total_mass_kg", 0),
        ("total_mass_kg", 501),
        ("rotating_mass_kg", -1),
        ("air_density_kg_m3", -1),
        ("cda_m2", -1),
        ("crr", -0.1),
        ("crr", 0.2),
        ("wind_mps", float("inf")),
        ("wind_mps", 51),
        ("efficiency", 0),
        ("efficiency", 1.1),
        ("drive_speed_floor_mps", 0),
        ("max_drive_force_n", 0),
        ("max_substep_s", 0),
        ("max_substep_s", 0.0001),
        ("max_substep_s", float("nan")),
    ],
)
def test_invalid_parameters_are_rejected(field, value) -> None:
    with pytest.raises(ValueError):
        PhysicsParameters(**{field: value})


@pytest.mark.parametrize(
    "speed,distance", [(-1, 0), (float("nan"), 0), (float("inf"), 0), (0, -1), (0, float("inf"))]
)
def test_invalid_states_are_rejected(speed, distance) -> None:
    with pytest.raises(ValueError):
        MotionState(speed, distance)


@pytest.mark.parametrize(
    "duration,power,grade",
    [
        (-1, 200, 0),
        (11, 200, 0),
        (float("inf"), 200, 0),
        (float("nan"), 200, 0),
        (1, -1, 0),
        (1, 5001, 0),
        (1, float("nan"), 0),
        (1, float("inf"), 0),
        (1, 200, 101),
        (1, 200, -101),
        (1, 200, float("nan")),
        (1, None, float("nan")),
    ],
)
def test_invalid_step_inputs_are_rejected_even_with_missing_power(duration, power, grade) -> None:
    with pytest.raises(ValueError):
        advance(MotionState(), duration, power, grade)
