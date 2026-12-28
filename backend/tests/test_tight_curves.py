"""#259: tight curves from the recorded track, robust against noise and uneven spacing."""

from math import cos, pi, radians, sin
from random import Random

import pytest

from routeride.domain.route_profile import EARTH_RADIUS_M, build_profile
from routeride.domain.routes import ImportedRoute, RoutePoint, RouteSegment, RouteTrack
from routeride.domain.tight_curves import tight_curves

LATITUDE = 48.0


def path(*parts, step=2.0):
    """x/y track from straights ("s", length) and arcs ("a", radius, angle; positive = right)."""
    x = y = heading = 0.0
    points = [(x, y)]
    for part in parts:
        length = part[1] if part[0] == "s" else part[1] * abs(radians(part[2]))
        count = max(1, round(length / step))
        for _ in range(count):
            turn = 0.0 if part[0] == "s" else radians(part[2]) / count
            heading += turn / 2
            x += length / count * sin(heading)
            y += length / count * cos(heading)
            heading += turn / 2
            points.append((x, y))
    return points


def segment(points):
    scale = 180 / pi / EARTH_RADIUS_M
    track = tuple(
        RoutePoint(LATITUDE + y * scale, 9 + x * scale / cos(radians(LATITUDE)), 100.0, None)
        for x, y in points
    )
    route = ImportedRoute("t", (RouteTrack(None, (RouteSegment(track),)),), ())
    return build_profile(route).segments[0]


def test_a_hairpin_has_start_apex_and_end():
    (curve,) = tight_curves(segment(path(("s", 300), ("a", 12, 180), ("s", 300))))
    arc = pi * 12
    assert curve.start_m == pytest.approx(300, abs=12)
    assert curve.apex_m == pytest.approx(300 + arc / 2, abs=8)
    assert curve.end_m == pytest.approx(300 + arc, abs=12)


@pytest.mark.parametrize(
    "parts",
    [
        [("s", 1000)],
        [("s", 300), ("a", 200, 90), ("s", 300)],  # wide bend
        [("s", 300), ("a", 60, 90), ("s", 300)],
        [("s", 300), ("a", 15, 35), ("s", 300)],  # short kink
        [("s", 20)],
    ],
)
def test_straights_and_slight_bends_are_no_tight_curves(parts):
    assert tight_curves(segment(path(*parts))) == []


def test_s_curve_and_hairpin_series_keep_every_turn_in_order():
    s_curve = tight_curves(segment(path(("s", 200), ("a", 15, 120), ("a", 15, -120), ("s", 200))))
    assert len(s_curve) == 2
    assert s_curve[0].apex_m < s_curve[1].apex_m
    series = tight_curves(
        segment(path(("s", 200), ("a", 10, 180), ("s", 150), ("a", 10, -180), ("s", 150),
                     ("a", 10, 180), ("s", 200)))
    )
    assert len(series) == 3
    assert all(a.end_m < b.start_m for a, b in zip(series, series[1:], strict=False))


def test_noise_does_not_create_or_hide_curves():
    random = Random(7)
    clean = path(("s", 1500), ("a", 12, 170), ("s", 1500), step=8)
    for _ in range(5):
        noisy = [(x + random.gauss(0, 1.0), y + random.gauss(0, 1.0)) for x, y in clean]
        curves = tight_curves(segment(noisy))
        assert len(curves) == 1
        assert curves[0].apex_m == pytest.approx(1500 + 18, rel=0.03)


def test_uneven_and_coarse_recording_finds_the_same_curve():
    dense = path(("s", 300), ("a", 15, 180), ("s", 300), step=1)
    random = Random(3)
    uneven, index = [], 0
    while index < len(dense):
        uneven.append(dense[index])
        index += random.randint(1, 18)
    (curve,) = tight_curves(segment(uneven))
    assert curve.apex_m == pytest.approx(300 + pi * 15 / 2, abs=15)


def test_the_corner_of_a_recording_gap_is_no_curve():
    points = path(("s", 300))
    x, y = points[-1]
    jump = [*points, (x + 400, y), *[(x + 400, y - 2 * i) for i in range(1, 150)]]
    assert tight_curves(segment(jump)) == []


def test_the_antimeridian_is_no_curve():
    track = tuple(
        RoutePoint(0.0, (179.99 + i * 0.0001 + 180) % 360 - 180, 1.0, None) for i in range(300)
    )
    route = ImportedRoute("t", (RouteTrack(None, (RouteSegment(track),)),), ())
    assert tight_curves(build_profile(route).segments[0]) == []
