"""Automatikgetriebe nach Trittfrequenz (ADR 0029): reine Schaltlogik ohne Hardware.

Ziel 85 U/min, Komfortbereich 80–90 U/min, Schaltschwellen 78/92 U/min, 2 s Verzögerung.
Die Leistung verändert nur die Bereitschaft zu schalten.
"""

from dataclasses import replace

import pytest

from routeride.domain.auto_shift import (
    DEFAULT_CONFIG,
    AutoShift,
    AutoShiftConfig,
    plausible,
    target_gear,
)
from routeride.domain.gearbox import DEFAULT_RATIOS

RATIOS = tuple(1.0 + 0.1 * i for i in range(24))


def ride(shift, ticks, *, gear=12, start_gear=12, speed=8.0, step_s=0.25, t0=0.0, follow=False,
         grade=0.0):
    """ticks: (cadence in gear 12, power). With follow the cadence answers the gear like on the
    road at constant speed (cadence ~ 1/ratio). grade: grade change ahead on the route in
    percentage points (ADR 0040). Returns (steps, gear)."""
    steps, t = [], t0
    for cadence12, power in ticks:
        cadence = cadence12 * RATIOS[11] / RATIOS[gear - 1] if follow else cadence12
        step = shift.update(now_s=t, cadence_rpm=cadence, speed_mps=speed, power_w=power,
                            gear=gear, start_gear=start_gear, ratios=RATIOS,
                            grade_change_ahead_pct=grade)
        if step:
            gear += step
            steps.append((round(t, 2), step))
        t += step_s
    return steps, gear


def test_config_holds_the_riders_values_and_rejects_disorder():
    c = DEFAULT_CONFIG
    assert (c.target_cadence_rpm, c.comfort_low_rpm, c.comfort_high_rpm) == (85, 80, 90)
    assert (c.downshift_below_rpm, c.upshift_above_rpm, c.dwell_s, c.manual_hold_s) == (
        70, 92, 2, 10)
    assert c.desired_power_w == 100
    with pytest.raises(ValueError):
        replace(c, downshift_below_rpm=82)
    with pytest.raises(ValueError):
        replace(c, dwell_s=0)
    with pytest.raises(ValueError):
        replace(c, high_power_w=300)


def test_steady_85_rpm_keeps_the_gear_from_100_w():
    for power in (None, 100, 120, 200, 320):
        assert ride(AutoShift(), [(85, power)] * 80) == ([], 12)


def test_whole_comfort_band_and_hysteresis_zone_hold():
    for cadence in (78, 80, 84, 90, 92):
        assert ride(AutoShift(), [(cadence, 150)] * 80) == ([], 12)


def test_below_70_rpm_for_2_s_shifts_lighter():
    # ADR 0037: lighter only below 70 rpm.
    steps, gear = ride(AutoShift(), [(65, 150)] * 60, follow=True)
    assert steps[0] == (2.0, -1)
    assert all(step == -1 for _, step in steps)  # one gear per shift (ADR 0031)
    assert 70 <= 65 * RATIOS[11] / RATIOS[gear - 1] <= 92


def test_70_to_78_rpm_shifts_one_gear_lighter_only_after_8_s():
    # ADR 0045 (#182): 69-76 rpm for 75 s on the flat felt too heavy.
    for cadence in (70, 72, 75, 77):
        steps, _ = ride(AutoShift(), [(cadence, 150)] * 80)
        assert steps[0] == (8.0, -1) and all(step == -1 for _, step in steps)
    assert ride(AutoShift(), [(78, 150)] * 80) == ([], 12)
    assert ride(AutoShift(), [(75, 150)] * 31 + [(80, 150)] * 40) == ([], 12)  # 7.75 s only


def test_above_92_rpm_for_2_s_shifts_heavier_towards_85():
    steps, gear = ride(AutoShift(), [(100, 150)] * 60, follow=True)
    assert steps[0] == (2.0, 1)
    assert all(step == 1 for _, step in steps)
    assert 78 <= 100 * RATIOS[11] / RATIOS[gear - 1] <= 92


def test_short_fluctuations_never_shift():
    dips = [(75, 150)] * 7 + [(85, 150)] * 4  # 1.75 s below 78, then back
    assert ride(AutoShift(), dips * 6) == ([], 12)
    spikes = [(95, 150)] * 7 + [(88, 150)] * 4
    assert ride(AutoShift(), spikes * 6) == ([], 12)
    back = [(75, 150)] * 6 + [(79, 150)] * 10  # 1.5 s below 78, then just inside the hysteresis
    assert ride(AutoShift(), back * 4) == ([], 12)
    jitter = [(77, 150), (79, 150), (93, 150), (91, 150)]
    assert ride(AutoShift(), jitter * 30) == ([], 12)


def test_minimum_interval_between_automatic_shifts():
    steps, _ = ride(AutoShift(), [(96, 150)] * 40)
    times = [t for t, _ in steps]
    assert times[0] == 2.0
    assert all(b - a >= 2.0 for a, b in zip(times, times[1:], strict=False))


def test_power_changes_the_readiness_to_shift():
    assert ride(AutoShift(), [(65, 80)] * 40, follow=True)[0][0][0] == 3.0  # under 100 W
    assert ride(AutoShift(), [(65, 150)] * 40, follow=True)[0][0][0] == 2.0  # normal
    assert ride(AutoShift(), [(65, 200)] * 40, follow=True)[0][0][0] == 1.5  # 180-250 W
    # ADR 0045: over 250 W a lighter gear no longer waits longer (only upshifts do).
    assert ride(AutoShift(), [(65, 300)] * 40, follow=True)[0][0][0] == 1.5


def test_high_power_with_stable_cadence_avoids_shifts():
    assert ride(AutoShift(), [(86, 300)] * 80) == ([], 12)
    # 2.5 s just above the threshold under high drive load: still no shift.
    assert ride(AutoShift(), [(94, 300)] * 10 + [(88, 300)] * 20) == ([], 12)
    # Lasting: only one gear at a time.
    steps, _ = ride(AutoShift(), [(110, 300)] * 13)
    assert steps == [(3.0, 1)]


def test_falling_cadence_with_rising_power_does_not_shift_lighter_above_70():
    # ADR 0037: the rider wants lighter gears only below 70 rpm, even when the road turns uphill.
    fall = [(88 - 1.0 * i, 120 + 10 * i) for i in range(10)] + [(79, 220)] * 20
    assert ride(AutoShift(), fall, step_s=0.25) == ([], 12)
    steep = [(88 - 2.0 * i, 120 + 10 * i) for i in range(12)] + [(66, 240)] * 20
    steps, _ = ride(AutoShift(), steep, step_s=0.25)
    assert steps and steps[0][1] < 0
    assert steps[0][0] >= 12 * 0.25  # only after the cadence fell below 70
    # The same cadence without the power trend stays inside the hysteresis: no shift.
    flat = [(88 - 1.0 * i, 150) for i in range(10)] + [(79, 150)] * 20
    assert ride(AutoShift(), flat) == ([], 12)


def test_rising_cadence_with_falling_power_shifts_heavier_early():
    rise = [(82 + 1.0 * i, 200 - 10 * i) for i in range(10)] + [(91, 110)] * 20
    steps, _ = ride(AutoShift(), rise)
    assert steps and steps[0][1] > 0
    flat = [(82 + 1.0 * i, 150) for i in range(10)] + [(91, 150)] * 20
    assert ride(AutoShift(), flat) == ([], 12)


def test_stable_trend_inside_the_comfort_band_never_anticipates():
    wave = [(84 + (i % 8) * 0.5, 120 + (i % 8) * 10) for i in range(80)]
    assert ride(AutoShift(), wave) == ([], 12)


@pytest.mark.parametrize(("cadence", "power"), [
    (float("nan"), 150), (None, 150), (-5, 150), (260, 150), (70, float("inf")), (70, -1),
    (70, 9000)])
def test_implausible_sensor_values_hold_the_gear(cadence, power):
    assert not plausible(cadence, power)
    shift = AutoShift()
    assert ride(shift, [(65, 150)] * 7) == ([], 12)  # 1.5 s below 70
    assert shift.update(now_s=1.75, cadence_rpm=cadence, speed_mps=8, power_w=power, gear=12,
                        start_gear=12, ratios=RATIOS) == 0
    # The bad value reset the timers: the dwell starts again.
    assert ride(shift, [(65, 150)] * 8, t0=2.0) == ([], 12)
    assert shift.update(now_s=4.0, cadence_rpm=65, speed_mps=float("nan"), power_w=150,
                        gear=12, start_gear=12, ratios=RATIOS) == 0


def test_coasting_holds_and_a_stop_returns_to_the_start_gear():
    assert ride(AutoShift(), [(10, 20)] * 20, speed=6.0) == ([], 12)
    steps, gear = ride(AutoShift(), [(0, 0)] * 4, gear=18, start_gear=12, speed=0.2)
    assert (steps, gear) == ([(0.0, -6)], 12)


def test_gear_limits():
    assert ride(AutoShift(), [(110, 150)] * 20, gear=24)[1] == 24
    assert ride(AutoShift(), [(50, 150)] * 20, gear=1, start_gear=1)[1] == 1


def test_take_over_uses_the_timers_from_the_manual_phase():
    shift = AutoShift()
    for i in range(12):  # 3 s at 65 rpm while the rider holds a manual gear
        shift.observe(now_s=i * 0.25, cadence_rpm=65, power_w=150)
    step = shift.take_over(now_s=3.0, cadence_rpm=65, power_w=150, gear=12, ratios=RATIOS)
    assert step < 0


def test_take_over_inside_the_band_keeps_the_manual_gear():
    shift = AutoShift()
    for i in range(12):
        shift.observe(now_s=i * 0.25, cadence_rpm=84, power_w=150)
    assert shift.take_over(now_s=3.0, cadence_rpm=84, power_w=150, gear=12, ratios=RATIOS) == 0
    for i in range(12):
        shift.observe(now_s=i * 0.25, cadence_rpm=79, power_w=150)
    assert shift.take_over(now_s=3.0, cadence_rpm=79, power_w=150, gear=12, ratios=RATIOS) == 0


def test_take_over_after_a_short_deviation_waits_for_the_rest_of_the_dwell():
    shift = AutoShift()
    shift.observe(now_s=0.0, cadence_rpm=84, power_w=150)
    shift.observe(now_s=0.5, cadence_rpm=65, power_w=150)
    assert shift.take_over(now_s=1.0, cadence_rpm=65, power_w=150, gear=12, ratios=RATIOS) == 0
    steps, _ = ride(shift, [(65, 150)] * 8, t0=1.25)
    assert steps[0][0] == 2.5  # 2 s after the cadence fell below 70, not 2 s after take-over


def test_take_over_is_not_blocked_by_the_last_automatic_shift():
    shift = AutoShift()
    ride(shift, [(110, 150)] * 9)  # automatic shift at 2.0 s
    shift.reset()  # manual shift
    for i in range(9):
        shift.observe(now_s=2.25 + i * 0.25, cadence_rpm=110, power_w=150)
    assert shift.take_over(now_s=4.5, cadence_rpm=110, power_w=150, gear=14,
                           ratios=RATIOS) > 0


def test_take_over_with_bad_values_or_coasting_holds():
    shift = AutoShift()
    assert shift.take_over(now_s=0, cadence_rpm=None, power_w=1, gear=1, ratios=RATIOS) == 0
    assert shift.take_over(now_s=0, cadence_rpm=10, power_w=1, gear=1, ratios=RATIOS) == 0
    with pytest.raises(ValueError):
        shift.take_over(now_s=0, cadence_rpm=80, power_w=1, gear=25, ratios=RATIOS)


def test_target_gear_on_the_riders_gearbox_skips_equal_ratios():
    # Gears 11 and 12 are both 1.5 (36:24, 48:32): one step would change nothing.
    assert DEFAULT_RATIOS[10] == DEFAULT_RATIOS[11] == 1.5
    assert target_gear(cadence_rpm=93, gear=11, ratios=DEFAULT_RATIOS, direction=1,
                       single_step=True) == 13
    assert target_gear(cadence_rpm=75, gear=12, ratios=DEFAULT_RATIOS, direction=-1,
                       single_step=True) == 10
    assert target_gear(cadence_rpm=100, gear=30, ratios=DEFAULT_RATIOS, direction=1) == 30
    assert target_gear(cadence_rpm=100, gear=10, ratios=DEFAULT_RATIOS, direction=1) == 11
    wide = replace(DEFAULT_CONFIG, max_step=5)
    up = target_gear(cadence_rpm=100, gear=10, ratios=DEFAULT_RATIOS, direction=1, config=wide)
    assert 80 <= 100 * DEFAULT_RATIOS[9] / DEFAULT_RATIOS[up - 1] <= 90


def test_custom_configuration_is_used():
    config = AutoShiftConfig(target_cadence_rpm=95, comfort_low_rpm=90, comfort_high_rpm=100,
                             downshift_below_rpm=88, upshift_above_rpm=102,
                             fast_upshift_above_rpm=110, anticipate_upshift_above_rpm=98,
                             climb_downshift_below_rpm=90, sustained_downshift_below_rpm=89,
                             power_floor_shift_map=((100.0, 95.0),),
                             high_power_downshift_map=((180.0, 89.0),))
    steps, gear = ride(AutoShift(config), [(85, 150)] * 40, follow=True)
    assert steps[0] == (2.0, -1)
    assert 88 <= 85 * RATIOS[11] / RATIOS[gear - 1] <= 102


# ADR 0031: lessons from the first real ride (18 Dec 2026, recorded history).

def test_start_with_low_cadence_moves_one_gear_at_a_time_not_10_to_1():
    # Recorded: 44 rpm at about 25 W for 4 s in gear 10 -> the gearbox jumped to gear 1.
    steps, gear = ride(AutoShift(), [(44, 25)] * 16, gear=10, start_gear=10)
    assert steps == [(3.0, -1)]
    assert gear == 9


def test_easy_pedalling_below_100_w_does_not_spiral_down_to_gear_1():
    # 72 rpm at 60 W: a lighter gear would only lower the power further.
    assert ride(AutoShift(), [(72, 60)] * 80) == ([], 12)
    # Below 70 rpm it still helps the rider.
    assert ride(AutoShift(), [(65, 60)] * 13)[0] == [(3.0, -1)]


def test_power_below_100_w_at_target_cadence_jumps_towards_100_w():
    # Recorded: gear 1 at 85-91 rpm and 30-45 W on the flat; one gear per 5-15 s took minutes.
    steps, gear = ride(AutoShift(), [(91, 35)] * 28, gear=1, start_gear=10)
    assert steps == [(3.0, 4), (6.0, 4)]
    assert gear == 9


def test_power_floor_jump_stops_at_the_ratio_for_100_w():
    # 90 W in gear 12 (ratio 2.1): 100 W needs ratio 2.33 -> gear 14 (2.3), not further.
    steps, gear = ride(AutoShift(), [(88, 90)] * 13)
    assert steps == [(3.0, 2)]


def test_power_floor_stops_once_the_cadence_drops_below_its_shift_point():
    shift = AutoShift()
    assert ride(shift, [(91, 60)] * 13)[0] == [(3.0, 4)]
    assert ride(shift, [(77, 70)] * 60, t0=3.25) == ([], 12)  # 60-100 W: from 80 rpm


# ADR 0038: shift map like a manual car gearbox (sixth ride: mostly 78-85 rpm under 100 W,
# the rider shifted up by hand from gear 4 to 27).

def test_spinning_with_little_power_shifts_heavier_earlier():
    assert ride(AutoShift(), [(81, 80)] * 13)[0][0][0] == 3.0   # 60-100 W: from 80 rpm
    assert ride(AutoShift(), [(79, 80)] * 40) == ([], 12)
    assert ride(AutoShift(), [(78, 50)] * 13)[0][0][0] == 3.0   # under 60 W: from 78 rpm
    assert ride(AutoShift(), [(77, 50)] * 40) == ([], 12)
    assert ride(AutoShift(), [(84, 120)] * 40) == ([], 12)      # from 100 W: only above 92


def test_turning_slowly_against_high_power_shifts_lighter_earlier():
    steps, _ = ride(AutoShift(), [(74, 150)] * 40)              # 100-180 W: below 70
    assert steps[0] == (8.0, -1)  # ADR 0045: only the sustained rule
    steps, _ = ride(AutoShift(), [(74, 200)] * 13)              # 180-250 W: below 75
    assert steps[0] == (1.5, -1)
    steps, _ = ride(AutoShift(), [(76, 200)] * 40)
    assert steps[0] == (8.0, -1)
    steps, _ = ride(AutoShift(), [(77, 300)] * 13)              # over 250 W: below 78
    assert steps[0] == (1.5, -1)  # ADR 0045: no longer slowed down


def test_shift_map_has_no_pendulum_between_its_points():
    # After an upshift at 80 rpm / 90 W the power rises and the cadence falls a little: the
    # sustained rule waits 30 s after the power floor shifted (ADR 0045).
    steps, _ = ride(AutoShift(), [(82, 90)] * 20 + [(76, 110)] * 80)
    assert steps[0][1] > 0
    assert [s for s in steps if s[1] < 0] == [] or min(t for t, s in steps if s < 0) >= 33.0
    # And the reverse: after a sustained downshift the power floor waits 30 s.
    steps, _ = ride(AutoShift(), [(75, 150)] * 36 + [(82, 90)] * 60)
    assert steps[0] == (8.0, -1)
    assert all(t >= 38.0 for t, s in steps if s > 0)
    # After a downshift at 74 rpm / 200 W the power falls and the cadence rises.
    assert ride(AutoShift(), [(82, 170)] * 80) == ([], 12)


def test_shift_map_validation():
    with pytest.raises(ValueError):
        AutoShiftConfig(power_floor_shift_map=((60.0, 72.0), (100.0, 80.0)))  # too close to 70
    with pytest.raises(ValueError):
        AutoShiftConfig(power_floor_shift_map=((60.0, 78.0),))  # does not reach 100 W
    with pytest.raises(ValueError):
        AutoShiftConfig(high_power_downshift_map=((180.0, 82.0),))  # inside the comfort band


def test_power_floor_never_fires_with_unknown_power():
    assert ride(AutoShift(), [(88, None)] * 80) == ([], 12)


# ADR 0032: second real ride, cadence 77 -> 112 rpm within 3 s at about 85 W.

def test_low_power_makes_upshifting_quicker_not_slower():
    steps, _ = ride(AutoShift(), [(95, 80)] * 8)
    assert steps[0] == (1.0, 1)
    steps, _ = ride(AutoShift(), [(75, 80)] * 20)  # going lighter stays reluctant
    assert steps == []


def test_far_above_100_rpm_shifts_after_1_s_and_up_to_two_gears():
    steps, gear = ride(AutoShift(), [(112, 150)] * 12)
    assert steps[0] == (1.0, 2)
    assert all(b - a >= 1.5 for (a, _), (b, _) in zip(steps, steps[1:], strict=False))


def test_recorded_spin_up_is_answered_within_about_a_second():
    # 20:27:03-20:27:08: 81, 89, 101, 109, 112, 114 rpm at about 80 W in gear 1.
    cadences = [81, 89, 101, 109, 112, 114, 115, 117]
    ticks = [(c, 80) for c in cadences for _ in range(4)]
    steps, gear = ride(AutoShift(), ticks, gear=1, start_gear=10)
    assert steps[0][0] <= 3.25  # before: 5 s after crossing 92 rpm
    assert gear >= 4


def test_fast_upshift_stays_cautious_above_250_w():
    steps, _ = ride(AutoShift(), [(112, 300)] * 13)
    assert steps == [(3.0, 1)]


# ADR 0040 (#166): heavier sooner when the cadence rises quickly while the power falls.
ADR_0029_TREND = replace(DEFAULT_CONFIG, trend_window_s=3.0, trend_min_span_s=1.5,
                         trend_cadence_rpm_s=3.0, trend_power_w_s=8.0,
                         anticipate_upshift_above_rpm=90.0, anticipate_upshift_dwell_s=1.0)


def test_upshift_trend_values():
    c = DEFAULT_CONFIG
    assert (c.trend_window_s, c.trend_min_span_s, c.trend_cadence_rpm_s, c.trend_power_w_s) == (
        2, 1, 2, 5)
    assert (c.anticipate_upshift_above_rpm, c.anticipate_upshift_dwell_s) == (88, 0.5)
    with pytest.raises(ValueError):
        replace(c, anticipate_upshift_above_rpm=84)  # below the target cadence
    with pytest.raises(ValueError):
        replace(c, anticipate_upshift_above_rpm=91)  # beyond the comfort band


def test_quickly_rising_cadence_with_falling_power_shifts_heavier_sooner_than_before():
    # Over the top of a hill: +2.4 rpm/s, -6 W/s, then holding 91 rpm at 120 W.
    rise = [(82 + 0.6 * i, 150 - 1.5 * i) for i in range(16)] + [(91, 126)] * 20
    now, gear = ride(AutoShift(), rise, follow=True)
    # 88 rpm is passed at 2.75 s; half a second later at 89.8 rpm one gear heavier, which brings
    # the cadence back into the comfort band.
    assert now == [(3.25, 1)] and gear == 13
    # Before ADR 0040 this trend (2.4 rpm/s, -6 W/s) was too weak and 91 rpm below the threshold.
    assert ride(AutoShift(ADR_0029_TREND), rise, follow=True) == ([], 12)


def test_rising_cadence_without_falling_power_stays_in_gear_up_to_92():
    rise = [(82 + 0.6 * i, 150) for i in range(16)] + [(91, 150)] * 20
    assert ride(AutoShift(), rise) == ([], 12)
    assert ride(AutoShift(), [(89, 150)] * 40) == ([], 12)


def test_a_crest_ahead_confirms_the_upshift_trend_without_falling_power():
    rise = [(82 + 0.6 * i, 150) for i in range(16)] + [(91, 150)] * 20
    steps, _ = ride(AutoShift(), rise, grade=-3.0)
    assert steps and steps[0][1] == 1


def test_no_early_upshift_with_a_climb_ahead():
    rise = [(82 + 0.6 * i, 150 - 1.5 * i) for i in range(16)] + [(91, 126)] * 20
    assert ride(AutoShift(), rise, grade=3.0) == ([], 12)


# ADR 0040 (#165): look-ahead on the route for lighter gears before a climb.
def test_climb_ahead_values():
    c = DEFAULT_CONFIG
    assert (c.grade_change_ahead_pct, c.climb_downshift_below_rpm, c.strong_grade_change_pct,
            c.climb_max_step) == (2, 80, 4, 2)
    assert c.downshift_below_rpm == 70  # unchanged without a climb ahead
    with pytest.raises(ValueError):
        replace(c, climb_downshift_below_rpm=82)
    with pytest.raises(ValueError):
        replace(c, grade_change_ahead_pct=5.0)  # above the strong change


def test_a_climb_ahead_shifts_lighter_below_80_at_once():
    assert ride(AutoShift(), [(78, 150)] * 40) == ([], 12)  # flat road: 70 rpm rule
    assert ride(AutoShift(), [(78, 150)] * 4, grade=3.0) == ([(0.0, -1)], 11)
    assert ride(AutoShift(), [(78, 150)] * 4, grade=1.9) == ([], 12)  # below the threshold


def test_a_steep_climb_ahead_shifts_two_gears():
    assert ride(AutoShift(), [(78, 150)] * 4, grade=4.5) == ([(0.0, -2)], 10)


def test_climb_ahead_keeps_80_rpm_and_more_and_the_minimum_interval():
    assert ride(AutoShift(), [(82, 150)] * 40, grade=3.0) == ([], 12)
    steps, _ = ride(AutoShift(), [(78, 150)] * 8, grade=3.0)
    assert steps == [(0.0, -1), (1.5, -1)]


def test_a_climb_ahead_suppresses_the_power_floor_upshift():
    assert ride(AutoShift(), [(85, 60)] * 40)[0]  # flat: heavier towards 100 W
    assert ride(AutoShift(), [(85, 60)] * 40, grade=3.0) == ([], 12)


def test_climb_ahead_works_on_take_over_and_ignores_invalid_look_ahead():
    shift = AutoShift()
    assert shift.take_over(now_s=0.0, cadence_rpm=78, power_w=150, gear=12, ratios=RATIOS,
                           grade_change_ahead_pct=3.0) == -1
    assert ride(AutoShift(), [(78, 150)] * 40, grade=float("nan")) == ([], 12)


# ADR 0044 (#180): on the final climb of 19 Dec 2026 the cadence fell to 31 rpm at 171 W in
# gear 23 while the gearbox came down one gear every 2-3 s.


def test_grinding_far_below_the_threshold_moves_several_gears_after_1_s():
    steps, gear = ride(AutoShift(), [(40, 180)] * 8, gear=23, start_gear=10)
    assert steps[0] == (1.0, -3)
    assert gear == 20  # the next one only after the 1.5 s minimum interval


def test_grinding_above_250_w_also_moves_several_gears():
    steps, _ = ride(AutoShift(), [(45, 300)] * 8, gear=23, start_gear=10)
    assert steps[0][1] == -3


def test_low_cadence_at_low_power_still_moves_one_gear_adr_0031():
    steps, _ = ride(AutoShift(), [(44, 60)] * 16, gear=10, start_gear=10)
    assert steps and all(step == -1 for _, step in steps)


def test_coasting_on_a_climb_preselects_the_gear_for_the_speed():
    from routeride.domain.auto_shift import coast_gear

    shift = AutoShift()
    step = shift.update(now_s=0.0, cadence_rpm=1.0, speed_mps=14.2 / 3.6, power_w=133.0,
                        gear=23, start_gear=10, ratios=RATIOS, grade_pct=8.0,
                        wheel_radius_m=0.35)
    goal = coast_gear(speed_mps=14.2 / 3.6, gear=23, ratios=RATIOS, wheel_radius_m=0.35)
    assert step == goal - 23 and goal <= 8
    # At 8 km/h on the next tick (after the minimum interval) lighter again, at a standstill gear 1.
    again = shift.update(now_s=2.0, cadence_rpm=1.0, speed_mps=8 / 3.6, power_w=20.0,
                         gear=goal, start_gear=10, ratios=RATIOS, grade_pct=8.0,
                         wheel_radius_m=0.35)
    assert again < 0
    assert coast_gear(speed_mps=0.0, gear=12, ratios=RATIOS, wheel_radius_m=0.35) == 1


def test_coasting_on_the_flat_or_without_wheel_keeps_the_gear():
    for grade, wheel in ((0.0, 0.35), (2.9, 0.35), (8.0, None), (float("nan"), 0.35)):
        step = AutoShift().update(now_s=0.0, cadence_rpm=1.0, speed_mps=4.0, power_w=100.0,
                                  gear=23, start_gear=10, ratios=RATIOS, grade_pct=grade,
                                  wheel_radius_m=wheel)
        assert step == 0


def test_coast_gear_never_goes_heavier():
    from routeride.domain.auto_shift import coast_gear

    assert coast_gear(speed_mps=15.0, gear=5, ratios=RATIOS, wheel_radius_m=0.35) == 5
    assert coast_gear(speed_mps=float("inf"), gear=5, ratios=RATIOS, wheel_radius_m=0.35) == 5


def test_deep_downshift_config_is_checked():
    with pytest.raises(ValueError):
        replace(DEFAULT_CONFIG, deep_downshift_below_rpm=75)
    with pytest.raises(ValueError):
        replace(DEFAULT_CONFIG, deep_max_step=0)
    with pytest.raises(ValueError):
        replace(DEFAULT_CONFIG, coast_climb_grade_pct=0)


# ADR 0045 (#182): ride of 19 Dec 2026 evening.


def test_climb_rule_takes_precedence_over_the_normal_downshift():
    # 65 rpm at 200 W: normally one gear after 1.5 s; with a climb ahead at once.
    steps, _ = ride(AutoShift(), [(65, 200)] * 4, grade=3.0)
    assert steps[0] == (0.0, -1)
    steps, _ = ride(AutoShift(), [(65, 280)] * 4, grade=4.8)
    assert steps[0] == (0.0, -2)  # strong climb: two gears, also above 250 W
    steps, _ = ride(AutoShift(), [(45, 200)] * 4, grade=4.8)
    assert steps[0] == (0.0, -3)  # grinding on the climb keeps the deep step


def test_climb_rule_does_not_stop_an_upshift_above_92_rpm():
    steps, _ = ride(AutoShift(), [(100, 150)] * 12, grade=4.0)
    assert steps and steps[0][1] > 0


def test_power_floor_follows_the_ride():
    shift = AutoShift()
    assert shift.power_floor_w == 100.0  # not enough data yet
    ride(shift, [(85, 170)] * 480, step_s=0.25)  # 2 minutes at 170 W
    assert shift.power_floor_w == pytest.approx(136.0)
    # 13:30 on 19 Dec: gear 1, 85 rpm, about 105 W after the climb -> heavier after 3 s.
    steps, _ = ride(shift, [(85, 105)] * 20, t0=120.0, gear=1, start_gear=10)
    assert steps and steps[0][1] > 0 and steps[0][0] == pytest.approx(123.0)
    # Without the ride's history 105 W is above the fixed floor: the gear stays.
    assert ride(AutoShift(), [(85, 105)] * 20, gear=1, start_gear=10) == ([], 1)


def test_power_floor_ignores_coasting_and_gaps_and_is_capped():
    shift = AutoShift()
    ride(shift, [(85, 400)] * 480, step_s=0.25)
    assert shift.power_floor_w == 250.0  # never above the very high power band
    coasting = AutoShift()
    ride(coasting, [(85, 150)] * 200 + [(5, 0)] * 200, step_s=0.25)
    assert coasting.power_floor_w == pytest.approx(120.0)  # coasting does not drag it down
    gap = AutoShift()
    ride(gap, [(85, 150)] * 160, step_s=0.25)
    ride(gap, [(85, 50)] * 2, t0=100.0)  # after a 60 s pause only 2 s count, then 0.25 s
    assert gap.power_floor_w == pytest.approx(0.8 * (150 * 39.75 + 50 * 2.25) / 42.0)


def test_reset_keeps_the_ride_power():
    shift = AutoShift()
    ride(shift, [(85, 170)] * 480, step_s=0.25)
    shift.reset()  # a manual override or implausible value
    assert shift.power_floor_w == pytest.approx(136.0)


def test_new_parameters_are_checked():
    for change in ({"sustained_downshift_below_rpm": 70}, {"sustained_downshift_below_rpm": 81},
                   {"power_floor_share": 0}, {"power_floor_share": 1.2},
                   {"power_floor_min_data_s": 200}, {"hunt_lockout_s": 0}):
        with pytest.raises(ValueError):
            replace(DEFAULT_CONFIG, **change)
