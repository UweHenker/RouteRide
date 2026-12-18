"""Automatikgetriebe (ADR 0023): reine Schaltlogik ohne Hardware."""

import pytest

from routeride.domain.auto_shift import AutoShift, CadenceBand


def ride(shift: AutoShift, cadences, *, gear=12, start_gear=12, speed=8.0, step_s=0.25, t0=0.0):
    """Feeds cadence ticks; returns (shift steps with times, final gear)."""
    steps = []
    t = t0
    for cadence in cadences:
        step = shift.update(now_s=t, cadence_rpm=cadence, speed_mps=speed, gear=gear,
                            start_gear=start_gear)
        if step:
            gear += step
            steps.append((round(t, 2), step))
        t += step_s
    return steps, gear


def test_cadence_inside_band_never_shifts():
    steps, gear = ride(AutoShift(), [80, 95, 88, 81, 94] * 40)
    assert (steps, gear) == ([], 12)


def test_short_spike_above_band_does_not_shift():
    steps, _ = ride(AutoShift(), [100] * 7 + [88] * 20)  # 1.75 s above
    assert steps == []


def test_high_cadence_upshifts_after_dwell_then_waits_again():
    steps, gear = ride(AutoShift(), [105] * 20)  # 5 s above band
    assert steps == [(2.0, 1), (4.0, 1)]
    assert gear == 14


def test_low_cadence_on_climb_downshifts_one_by_one():
    steps, gear = ride(AutoShift(), [70] * 25)
    assert steps == [(2.0, -1), (4.0, -1), (6.0, -1)]
    assert gear == 9


def test_min_interval_between_shifts_also_across_directions():
    shift = AutoShift()
    steps, gear = ride(shift, [105] * 9)  # up at 2.0 s
    assert steps == [(2.0, 1)]
    steps, _ = ride(shift, [70] * 9, gear=gear, t0=2.25)  # below from 2.25 s: dwell until 4.25 s
    assert steps == [(4.25, -1)]


def test_coasting_does_not_shift_and_restarts_dwell():
    shift = AutoShift()
    steps, _ = ride(shift, [105] * 6 + [0] * 8 + [105] * 7)
    assert steps == []


def test_stopping_returns_to_start_gear():
    steps, gear = ride(AutoShift(), [0] * 4, gear=18, start_gear=12, speed=0.2)
    assert steps == [(0.0, -6)]
    assert gear == 12


def test_coasting_at_speed_keeps_gear():
    steps, gear = ride(AutoShift(), [0] * 8, gear=18, start_gear=12, speed=6.0)
    assert (steps, gear) == ([], 18)


def test_gear_limits():
    steps, gear = ride(AutoShift(), [110] * 20, gear=24)
    assert (steps, gear) == ([], 24)
    steps, gear = ride(AutoShift(), [60] * 20, gear=1, start_gear=1)
    assert (steps, gear) == ([], 1)


def test_band_moves_by_five_and_is_clamped():
    band = CadenceBand()
    assert band.moved(1) == CadenceBand(75, 90)  # "+" heavier: lower target cadence
    assert band.moved(-1) == CadenceBand(85, 100)
    low = CadenceBand(50, 65)
    assert low.moved(1) == low
    high = CadenceBand(105, 120)
    assert high.moved(-1) == high


@pytest.mark.parametrize("low,high", [(40, 60), (90, 80), (float("nan"), 90), (106, 121)])
def test_invalid_band_is_rejected(low, high):
    with pytest.raises(ValueError):
        CadenceBand(low, high)


def test_non_finite_input_is_rejected():
    with pytest.raises(ValueError):
        AutoShift().update(now_s=0, cadence_rpm=float("nan"), speed_mps=5, gear=12, start_gear=12)
