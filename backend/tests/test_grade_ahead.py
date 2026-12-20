"""Vorausschau auf das Streckenprofil für die Automatik (#165, ADR 0040).

Nutzerentscheidung vom 19. Dezember 2026: 40 m voraus, Schwelle +2 Prozentpunkte, Rampen unter
50 m werden ignoriert.
"""

import pytest

from routeride.domain.grade_ahead import (
    GRADE_CHANGE_PCT,
    LOOKAHEAD_M,
    MIN_RAMP_M,
    grade_change_ahead,
)
from routeride.domain.route_profile import ProfilePoint, SegmentProfile


def segment(*pieces: tuple[float, float | None], step_m: float = 5.0) -> SegmentProfile:
    """Consecutive pieces of (length in m, grade in %); grades are sampled every step_m."""
    points: list[ProfilePoint] = []
    position = 0.0
    for length, grade in pieces:
        end = position + length
        while position < end - 1e-9:
            points.append(ProfilePoint(position, 100.0, 100.0, grade, 52.0, 13.0))
            position += step_m
    points.append(ProfilePoint(position, 100.0, 100.0, pieces[-1][1], 52.0, 13.0))
    return SegmentProfile(0, 0, 0.0, position, tuple(points), tuple(p.distance_m for p in points))


def test_the_riders_values():
    assert (LOOKAHEAD_M, GRADE_CHANGE_PCT, MIN_RAMP_M) == (40, 2, 50)


def test_a_long_climb_ahead_is_reported_before_it_begins():
    road = segment((200, 0.0), (300, 6.0))
    assert grade_change_ahead(road, 100) == 0.0  # climb still 100 m away
    # ADR 0046: once the climb lies within the 40 m, its full grade counts (+6 points).
    assert grade_change_ahead(road, 155) == 0.0
    assert grade_change_ahead(road, 165) == pytest.approx(6.0)
    assert grade_change_ahead(road, 195) == pytest.approx(6.0)
    # On the climb the grade ahead equals the grade here: nothing to prepare.
    assert grade_change_ahead(road, 260) == 0.0


def test_a_change_below_two_points_is_ignored():
    road = segment((200, 0.0), (300, 1.8))
    assert all(grade_change_ahead(road, p) == 0.0 for p in range(0, 400, 5))


def test_a_short_ramp_under_50_m_is_ignored():
    road = segment((200, 0.0), (40, 6.0), (300, 0.0))
    # No climb is announced for it (on the ramp itself the flat road after it counts as a crest).
    assert all(grade_change_ahead(road, p) <= 0.0 for p in range(100, 240, 5))
    assert all(grade_change_ahead(road, p) == 0.0 for p in range(100, 200, 5))
    longer = segment((200, 0.0), (60, 6.0), (300, 0.0))
    assert any(grade_change_ahead(longer, p) > 2.0 for p in range(150, 200, 5))


def test_a_crest_or_descent_ahead_is_negative():
    road = segment((200, 5.0), (300, -1.0))
    assert grade_change_ahead(road, 180) < -2.0


def test_steep_route_sections_count_only_up_to_the_load_limit():
    # 10 % to 20 % changes nothing at the trainer (load limit +/-10 %).
    road = segment((200, 10.0), (300, 20.0))
    assert grade_change_ahead(road, 190) == 0.0


@pytest.mark.parametrize("position", [-1.0, float("nan"), float("inf"), 10_000.0])
def test_invalid_positions_give_no_look_ahead(position):
    assert grade_change_ahead(segment((500, 0.0)), position) == 0.0


def test_near_the_finish_and_with_missing_grades_there_is_no_look_ahead():
    road = segment((200, 0.0), (50, 8.0))
    assert grade_change_ahead(road, 220) == 0.0  # ramp to the finish shorter than 50 m
    assert grade_change_ahead(road, 230) == 0.0  # look-ahead beyond the finish
    gap = segment((200, 0.0), (100, None), (200, 6.0))
    assert all(grade_change_ahead(gap, p) == 0.0 for p in range(150, 300, 5))


def test_rejects_meaningless_parameters():
    with pytest.raises(ValueError):
        grade_change_ahead(segment((500, 0.0)), 10, lookahead_m=0)
    with pytest.raises(ValueError):
        grade_change_ahead(segment((500, 0.0)), 10, change_pct=-1)


# ADR 0046 (#180): ride of 19 Dec 2026, final climb from -6 % to +8 %, about 1 point steeper
# every 20 m. The mean over 40 m stayed 1 point above the grade here: never announced.


def steepening(from_pct: float, to_pct: float, per_20_m: float) -> SegmentProfile:
    pieces = [(200.0, from_pct)]
    grade = from_pct
    while grade < to_pct:
        grade = min(to_pct, grade + per_20_m / 4)
        pieces.append((5.0, grade))
    pieces.append((300.0, to_pct))
    return segment(*pieces)


def test_a_steadily_steepening_climb_is_announced():
    road = steepening(-4.0, 8.0, 1.0)
    hits = [p for p in range(150, 500, 5) if grade_change_ahead(road, p) >= 2.0]
    assert hits and hits[0] < 230  # within the first 30 m of the climb at 40 m look-ahead
    faster = [p for p in range(150, 500, 5)
              if grade_change_ahead(road, p, lookahead_m=100) >= 2.0]
    assert faster[0] < hits[0]  # 100 m look-ahead (45 km/h) announces it 60 m sooner


def test_look_ahead_covers_8_s_of_riding_between_40_and_150_m():
    from routeride.domain.grade_ahead import lookahead_for_speed

    assert lookahead_for_speed(2.0) == 40.0  # 7 km/h
    assert lookahead_for_speed(12.5) == 100.0  # 45 km/h
    assert lookahead_for_speed(30.0) == 150.0
    assert lookahead_for_speed(float("nan")) == 40.0
    assert lookahead_for_speed(-1.0) == 40.0


def test_a_short_ramp_far_ahead_is_still_ignored_with_a_long_look_ahead():
    road = segment((300, 0.0), (40, 6.0), (300, 0.0))
    assert all(grade_change_ahead(road, p, lookahead_m=150) <= 0.0 for p in range(100, 300, 5))


# ADR 0045 (#182): an announced climb is held until the rider is on it.


def test_climb_memory_holds_an_announced_climb_until_the_rider_is_on_it():
    from routeride.domain.grade_ahead import ClimbMemory

    memory = ClimbMemory()
    assert memory.update(100.0, 2.5, 100.0) == 2.5
    assert memory.update(150.0, 0.0, 100.0) == 2.5  # on the climb the look-ahead shows 0
    assert memory.update(150.0, 4.0, 100.0) == 4.0  # steeper announcement wins
    assert memory.update(300.0, 0.0, 100.0) == 4.0  # until 150 + 100 + 50 m
    assert memory.update(300.1, 0.0, 100.0) == 0.0
    assert memory.update(301.0, -2.5, 40.0) == -2.5  # a crest once no climb is held


def test_climb_memory_holds_a_climb_against_a_crest_and_resets():
    from routeride.domain.grade_ahead import ClimbMemory

    memory = ClimbMemory()
    memory.update(0.0, 3.0, 40.0)
    assert memory.update(50.0, -3.0, 40.0) == 3.0
    memory.reset()
    assert memory.update(50.0, -3.0, 40.0) == -3.0
    assert memory.update(float("nan"), 3.0, 40.0) == 0.0
    with pytest.raises(ValueError):
        ClimbMemory(min_ramp_m=-1)
