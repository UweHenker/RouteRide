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
    # 20 m before the climb half of the look-ahead is steep: mean about +3 pp.
    assert grade_change_ahead(road, 180) == pytest.approx(3.0, abs=0.5)
    assert grade_change_ahead(road, 195) > 2.0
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
