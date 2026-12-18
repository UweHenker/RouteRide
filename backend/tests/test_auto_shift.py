"""Automatikgetriebe nach Leistung (ADR 0023): reine Schaltlogik ohne Hardware."""

import pytest

from routeride.domain.auto_shift import AutoShift, desired_step
from routeride.domain.gearbox import DEFAULT_RATIOS

RATIOS = tuple(1.0 + 0.1 * i for i in range(24))


def ride(shift, ticks, *, gear=12, start_gear=12, speed=8.0, step_s=0.25, t0=0.0):
    """ticks: (cadence, power of gear 12). Power follows the gear ratio. Returns (steps, gear)."""
    steps, t = [], t0
    for cadence, power12 in ticks:
        power = None if power12 is None else power12 * RATIOS[gear - 1] / RATIOS[11]
        step = shift.update(now_s=t, cadence_rpm=cadence, speed_mps=speed, power_w=power,
                            gear=gear, start_gear=start_gear, ratios=RATIOS)
        if step:
            gear += step
            steps.append((round(t, 2), step))
        t += step_s
    return steps, gear


def test_power_near_target_never_shifts():
    steps, gear = ride(AutoShift(), [(80, 95), (85, 104), (75, 108)] * 40)
    assert (steps, gear) == ([], 12)


def test_low_power_shifts_heavier_after_dwell_until_target():
    # Gear 12 (ratio 2.1) gives 60 W -> 100 W needs ratio 3.5 -> top gear region.
    steps, gear = ride(AutoShift(), [(80, 60)] * 40)
    assert steps[:2] == [(2.0, 1), (4.0, 1)]
    assert gear > 14


def test_high_power_shifts_lighter():
    steps, gear = ride(AutoShift(), [(80, 160)] * 40)
    assert steps[0] == (2.0, -1)
    assert gear < 12


def test_short_spike_does_not_shift():
    steps, _ = ride(AutoShift(), [(80, 60)] * 7 + [(80, 100)] * 20)
    assert steps == []


def test_cadence_above_90_shifts_heavier_even_at_target_power():
    steps, gear = ride(AutoShift(), [(95, 100)] * 9)
    assert steps == [(2.0, 1)]
    assert gear == 13


def test_cadence_below_60_shifts_lighter_even_below_target_power():
    steps, gear = ride(AutoShift(), [(50, 70)] * 9)
    assert steps == [(2.0, -1)]
    assert gear == 11


def test_no_pendulum_when_the_next_gear_is_farther_from_target():
    # Gear 12: 89 W; gear 13 would give 89 * 2.2 / 2.1 = 93.2 W -> closer, shifts.
    assert desired_step(cadence_rpm=80, power_w=89, gear=12, ratios=RATIOS) == 1
    coarse = (1.0, 2.0) + tuple(3.0 + i for i in range(22))
    # 80 W in gear 1 would become 160 W in gear 2: farther away, stays.
    assert desired_step(cadence_rpm=80, power_w=80, gear=1, ratios=coarse) == 0


def test_missing_power_uses_only_cadence_rules():
    steps, gear = ride(AutoShift(), [(80, None)] * 20)
    assert (steps, gear) == ([], 12)


def test_coasting_and_stop():
    steps, _ = ride(AutoShift(), [(10, 20)] * 12, speed=6.0)
    assert steps == []
    steps, gear = ride(AutoShift(), [(0, 0)] * 4, gear=18, start_gear=12, speed=0.2)
    assert (steps, gear) == ([(0.0, -6)], 12)


def test_gear_limits():
    assert ride(AutoShift(), [(95, 50)] * 20, gear=24)[1] == 24
    assert ride(AutoShift(), [(50, 300)] * 20, gear=1, start_gear=1)[1] == 1


def test_match_jumps_to_the_gear_nearest_100_w():
    auto = AutoShift()
    # 50 W in gear 1 (ratio 1.0): 100 W needs ratio 2.0 -> gear 11.
    assert auto.match(now_s=0, cadence_rpm=80, power_w=50, gear=1, ratios=RATIOS) == 10
    # 200 W in gear 21 (ratio 3.0): 100 W needs ratio 1.5 -> gear 6.
    assert auto.match(now_s=0, cadence_rpm=80, power_w=200, gear=21, ratios=RATIOS) == -15
    assert auto.match(now_s=0, cadence_rpm=80, power_w=100, gear=7, ratios=RATIOS) == 0


def test_match_respects_cadence_limits_and_coasting():
    auto = AutoShift()
    assert auto.match(now_s=0, cadence_rpm=95, power_w=100, gear=7, ratios=RATIOS) == 1
    assert auto.match(now_s=0, cadence_rpm=50, power_w=100, gear=7, ratios=RATIOS) == -1
    assert auto.match(now_s=0, cadence_rpm=10, power_w=10, gear=7, ratios=RATIOS) == 0
    with pytest.raises(ValueError):
        auto.match(now_s=0, cadence_rpm=float("nan"), power_w=1, gear=1, ratios=RATIOS)


def test_non_finite_input_is_rejected():
    with pytest.raises(ValueError):
        AutoShift().update(now_s=0, cadence_rpm=80, speed_mps=5, power_w=float("inf"),
                           gear=12, start_gear=12, ratios=RATIOS)


def test_equal_ratios_are_skipped_on_the_riders_gearbox() -> None:
    # Gears 11 and 12 are both 1.5 (36:24, 48:32): one step changes nothing, so skip it.
    assert DEFAULT_RATIOS[10] == DEFAULT_RATIOS[11] == 1.5
    assert desired_step(cadence_rpm=95, power_w=100, gear=11, ratios=DEFAULT_RATIOS) == 2
    assert desired_step(cadence_rpm=55, power_w=100, gear=12, ratios=DEFAULT_RATIOS) == -2
    assert desired_step(cadence_rpm=80, power_w=70, gear=11, ratios=DEFAULT_RATIOS) == 2
    assert desired_step(cadence_rpm=95, power_w=100, gear=30, ratios=DEFAULT_RATIOS) == 0
    shift = AutoShift()
    assert shift.match(now_s=0, cadence_rpm=95, power_w=100, gear=11, ratios=DEFAULT_RATIOS) == 2
