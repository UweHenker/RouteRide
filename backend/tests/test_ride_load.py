"""Road force, crank state and output slew are independent of Bluetooth."""

import pytest

from routeride.domain.physics import PhysicsParameters
from routeride.domain.ride_load import plan_gear_load


def plan(**overrides):
    return plan_gear_load(**{
        "speed_mps": 5.0, "grade_pct": 0.0, "cadence_rpm": 80.0,
        "gear_ratio": 1.0, "parameters": PhysicsParameters(),
        "previous_torque_nm": 5.0, "previous_power_w": 50.0,
        "duration_s": 5.0, "physical": True, **overrides,
    })


def test_grade_gear_and_mass_change_requested_effort_without_inertia_cancellation():
    flat, up, down = plan(), plan(grade_pct=2), plan(grade_pct=-3)
    assert 0 == down.target_power_w < flat.target_power_w < up.target_power_w < 100
    assert up.requested_power_w > flat.requested_power_w > down.requested_power_w
    assert plan(grade_pct=2, gear_ratio=0.5).requested_power_w < up.requested_power_w
    heavier = plan(grade_pct=2, parameters=PhysicsParameters(total_mass_kg=100))
    assert heavier.requested_power_w > up.requested_power_w
    assert plan(grade_pct=2, acceleration_mps2=-2) == up


@pytest.mark.parametrize("cadence", [0, 5, 19.9])
def test_stopped_or_slow_crank_unloads_immediately_without_a_pause_decision(cadence):
    target = plan(cadence_rpm=cadence, grade_pct=10, previous_torque_nm=10,
                  previous_power_w=100, duration_s=0.01)
    assert target.command_torque_nm == target.target_power_w == 0
    assert "coasting" in target.limited_by


def test_demand_remains_visible_above_the_300w_ceiling():
    moderate = plan(grade_pct=12, previous_torque_nm=40, previous_power_w=300)
    steep = plan(grade_pct=20, previous_torque_nm=40, previous_power_w=300)
    assert steep.requested_power_w > moderate.requested_power_w > 300
    assert moderate.target_power_w == steep.target_power_w == 300
    assert "power_limit" in moderate.limited_by


def test_resuming_pedals_uses_a_bounded_ramp_from_zero_after_coasting():
    result = plan(previous_torque_nm=0, previous_power_w=0, grade_pct=10, duration_s=0.1)
    assert 0 < result.command_torque_nm <= 0.5  # 5 Nm/s for 0.1 s (ADR 0021)
    assert 0 < result.target_power_w <= 2
    assert "rate_limit" in result.limited_by


def test_supplied_test_route_contains_repeatable_flat_uphill_and_downhill_sections():
    from pathlib import Path

    from routeride.adapters.gpx_import import parse_gpx
    from routeride.domain.route_profile import build_profile, interpolate

    path = Path(__file__).resolve().parents[2] / "fixtures/gpx/routeride-control-test.gpx"
    route = build_profile(parse_gpx(path.read_bytes())).segments[0]
    assert route.distance_m == pytest.approx(400, abs=1)
    expected = [(40, 0), (120, 2), (200, 0), (280, -2), (360, 0)]
    for distance, grade in expected:
        assert interpolate(route, distance).grade_pct == pytest.approx(grade, abs=0.01)
