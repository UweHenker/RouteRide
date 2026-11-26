from math import degrees, pi

import pytest
from fastapi.testclient import TestClient

from routeride.api.profile import MAX_PREVIEW_POINTS, MAX_PREVIEW_SEGMENTS, profile_response
from routeride.domain.route_profile import EARTH_RADIUS_M, build_profile, distance_m, interpolate
from routeride.domain.routes import ImportedRoute, RoutePoint, RouteSegment, RouteTrack
from routeride.main import create_app


def point(position_m: float, height: float | None) -> RoutePoint:
    return RoutePoint(0, degrees(position_m / EARTH_RADIUS_M), height, None)


def route(*segments: list[tuple[float, float | None]]) -> ImportedRoute:
    return ImportedRoute(
        "Reference",
        (
            RouteTrack(
                None,
                tuple(RouteSegment(tuple(point(x, h) for x, h in segment)) for segment in segments),
            ),
        ),
        (),
    )


@pytest.mark.parametrize(
    "heights,ascent,grade",
    [([100, 110, 120], 20, 10), ([120, 110, 100], 0, -10), ([100, 100, 100], 0, 0)],
)
def test_analytical_equatorial_ramps(heights, ascent, grade) -> None:
    profile = build_profile(route(list(zip([0, 100, 200], heights, strict=True))))
    assert profile.distance_m == pytest.approx(200)
    assert profile.ascent_m == pytest.approx(ascent)
    assert profile.ascent_complete
    segment = profile.segments[0]
    assert [p.grade_pct for p in segment.points] == pytest.approx([grade] * 3)
    middle = interpolate(segment, segment.distance_m / 2)
    assert middle.elevation_m == pytest.approx(heights[1])
    assert middle.smoothed_elevation_m == pytest.approx(heights[1])
    assert middle.grade_pct == pytest.approx(grade)
    assert interpolate(segment, 0) == segment.points[0]
    assert interpolate(segment, segment.distance_m) == segment.points[-1]


def test_distance_weighted_smoothing_independent_of_sampling_density() -> None:
    sparse = build_profile(route([(0, 0), (50, 10), (100, 0)]))
    dense = build_profile(route([(0, 0), (49, 9.8), (50, 10), (51, 9.8), (100, 0)]))
    peak = sparse.segments[0].points[1]
    assert peak.smoothed_elevation_m == pytest.approx(7.5)
    assert peak.grade_pct == pytest.approx(0, abs=1e-8)
    assert dense.segments[0].points[2].smoothed_elevation_m == pytest.approx(7.5)
    assert sparse.ascent_m == dense.ascent_m == 10
    assert sparse.segments[0].points[0].smoothed_elevation_m == pytest.approx(2.5)


def test_linear_interpolation_between_samples() -> None:
    segment = build_profile(route([(0, 100), (100, 110)])).segments[0]
    result = interpolate(segment, segment.distance_m * 0.25)
    assert result.elevation_m == pytest.approx(102.5)
    assert result.grade_pct == pytest.approx(10)
    assert result.smoothed_elevation_m == pytest.approx(103.125)


def test_segment_gap_does_not_add_distance_ascent_or_smoothing() -> None:
    profile = build_profile(route([(0, 0), (100, 10)], [(10000, 500), (10100, 490)]))
    assert profile.distance_m == pytest.approx(200)
    assert profile.ascent_m == 10
    assert profile.segments[1].offset_m == pytest.approx(100)
    assert profile.segments[0].points[-1].grade_pct == pytest.approx(10)
    assert profile.segments[1].points[0].grade_pct == pytest.approx(-10)


def test_missing_elevations_break_smoothing_ascent_and_interpolation() -> None:
    profile = build_profile(route([(0, 0), (10, 1), (20, None), (30, 50), (40, 52)]))
    assert profile.distance_m == pytest.approx(40)
    assert profile.ascent_m == 3
    assert not profile.ascent_complete
    segment = profile.segments[0]
    assert segment.points[2].smoothed_elevation_m is None
    assert interpolate(segment, 15).elevation_m is None
    assert interpolate(segment, 25).grade_pct is None
    assert segment.points[1].grade_pct == pytest.approx(10)
    assert segment.points[3].grade_pct == pytest.approx(20)


def test_all_heights_unknown_are_not_zero_ascent_or_zero_grade() -> None:
    profile = build_profile(route([(0, None), (100, None)]))
    assert profile.ascent_m is None
    assert not profile.ascent_complete
    assert interpolate(profile.segments[0], 50).grade_pct is None


def test_duplicate_positions_and_conflicting_heights_are_explicit() -> None:
    same = build_profile(route([(0, 0), (0, 0), (100, 10)]))
    assert same.duplicate_points == 1
    assert same.ascent_m == 10
    assert len(same.segments[0].points) == 2
    conflict = build_profile(route([(0, 0), (0, 100), (100, 110)]))
    assert conflict.ascent_m is None
    assert not conflict.ascent_complete
    assert interpolate(conflict.segments[0], 0).elevation_m is None
    assert interpolate(conflict.segments[0], 50).grade_pct is None


def test_empty_singleton_and_zero_length_segments() -> None:
    profile = build_profile(route([], [(0, 12)], [(0, 0), (0, 0)]))
    assert profile.distance_m == 0
    assert profile.ascent_m == 0
    assert interpolate(profile.segments[1], 0).elevation_m == 12
    assert interpolate(profile.segments[1], 0).grade_pct is None
    with pytest.raises(ValueError, match="Empty segment"):
        interpolate(profile.segments[0], 0)


@pytest.mark.parametrize("position", [-1, 101, float("nan"), float("inf")])
def test_interpolation_rejects_outside_and_nonfinite_positions(position) -> None:
    with pytest.raises(ValueError, match="outside"):
        interpolate(build_profile(route([(0, 0), (100, 10)])).segments[0], position)


@pytest.mark.parametrize("window", [0, -1, float("nan"), float("inf")])
def test_invalid_windows_rejected(window) -> None:
    with pytest.raises(ValueError, match="window"):
        build_profile(route([(0, 0), (100, 10)]), window)


def test_great_circle_dateline_and_antipodes() -> None:
    a = RoutePoint(0, 179.9, None, None)
    b = RoutePoint(0, -179.9, None, None)
    assert distance_m(a, b) == pytest.approx(EARTH_RADIUS_M * pi / 900)
    assert distance_m(a, b) == pytest.approx(distance_m(b, a))
    assert distance_m(point(0, 0), RoutePoint(0, -180, None, None)) == pytest.approx(
        pi * EARTH_RADIUS_M
    )
    assert distance_m(a, a) == 0


def test_preview_is_bounded_and_never_bridges_omitted_unknown_heights() -> None:
    values = [(float(i), None if i == 1 else float(i)) for i in range(5000)]
    response = profile_response(build_profile(route(values)))
    assert response.preview_limited
    assert len(response.segments[0].points) <= MAX_PREVIEW_POINTS
    assert response.segments[0].points[1].break_before
    assert response.distance_m == pytest.approx(4999)
    many = profile_response(build_profile(route(*([[(0, 0), (10, 1)]] * 101))))
    assert len(many.segments) == MAX_PREVIEW_SEGMENTS
    assert sum(len(s.points) for s in many.segments) <= MAX_PREVIEW_POINTS
    assert many.preview_limited
    assert many.distance_m == pytest.approx(1010)


def test_api_analytical_profile_contract() -> None:
    longitude = degrees(100 / EARTH_RADIUS_M)
    payload = (
        '<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1" creator="test">'
        '<trk><trkseg><trkpt lat="0" lon="0"><ele>100</ele></trkpt>'
        f'<trkpt lat="0" lon="{longitude}"><ele>110</ele></trkpt>'
        "</trkseg></trk></gpx>"
    )
    with TestClient(create_app()) as client:
        result = client.post(
            "/api/v1/routes", content=payload, headers={"content-type": "application/gpx+xml"}
        )
    assert result.status_code == 200
    profile = result.json()["profile"]
    assert profile["distance_m"] == pytest.approx(100)
    assert profile["ascent_m"] == 10
    assert profile["ascent_complete"]
    assert profile["smoothing_window_m"] == 50
    assert profile["segments"][0]["points"][0]["grade_pct"] == pytest.approx(10)


def test_track_boundaries_have_independent_distance_and_height_runs() -> None:
    first = RouteTrack("A", (RouteSegment((point(0, 0), point(100, 10))),))
    second = RouteTrack("B", (RouteSegment((point(10000, 500), point(10100, 520))),))
    profile = build_profile(ImportedRoute("Two tracks", (first, second), ()))
    assert profile.distance_m == pytest.approx(200)
    assert profile.ascent_m == 30
    assert [segment.track_index for segment in profile.segments] == [0, 1]
    assert profile.segments[1].offset_m == pytest.approx(100)


def test_api_conflicting_duplicates_report_warning_and_unknown_ascent() -> None:
    payload = (
        '<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1" creator="test">'
        '<trk><trkseg><trkpt lat="0" lon="0"><ele>100</ele></trkpt>'
        '<trkpt lat="0" lon="0"><ele>200</ele></trkpt>'
        '<trkpt lat="0" lon="0.01"><ele>210</ele></trkpt>'
        "</trkseg></trk></gpx>"
    )
    with TestClient(create_app()) as client:
        result = client.post(
            "/api/v1/routes", content=payload, headers={"content-type": "application/gpx+xml"}
        )
    assert result.status_code == 200
    body = result.json()
    assert body["point_count"] == 3
    assert body["warnings"][-1]["code"] == "duplicate_positions"
    assert body["warnings"][-1]["count"] == 1
    assert body["profile"]["ascent_m"] is None
    assert body["profile"]["ascent_complete"] is False
    assert body["profile"]["segments"][0]["points"][0]["elevation_m"] is None
