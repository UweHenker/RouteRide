from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from routeride.adapters.gpx_import import parse_gpx
from routeride.api.profile import MAX_PREVIEW_POINTS, profile_response
from routeride.domain.route_profile import build_profile, interpolate
from routeride.domain.routes import ImportedRoute, RoutePoint, RouteSegment, RouteTrack
from routeride.main import create_app

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures/gpx/synthetic-track.gpx"


def test_profile_preserves_coordinates_even_when_elevation_is_missing():
    route = parse_gpx(FIXTURE.read_bytes())
    profile = build_profile(route)
    for track in route.tracks:
        for original, prepared in zip(track.segments, profile.segments, strict=True):
            for source, point in zip(original.points, prepared.points, strict=True):
                assert point.latitude_deg == source.latitude_deg
                assert point.longitude_deg == source.longitude_deg
    unknown = profile.segments[1].points[0]
    assert unknown.elevation_m is None
    assert (unknown.latitude_deg, unknown.longitude_deg) == (50.001, 10.001)


def test_api_map_geometry_keeps_separate_segments_and_original_coordinates():
    with TestClient(create_app()) as client:
        result = client.post(
            "/api/v1/routes",
            content=FIXTURE.read_bytes(),
            headers={"content-type": "application/gpx+xml"},
        )
    assert result.status_code == 200
    segments = result.json()["profile"]["segments"]
    assert len(segments) == 2
    assert segments[0]["points"][0]["latitude_deg"] == 50
    assert segments[1]["points"][0]["longitude_deg"] == 10.001
    assert segments[1]["points"][0]["elevation_m"] is None


def test_interpolated_longitude_uses_short_dateline_crossing():
    points = (RoutePoint(10, 179.9, 100, None), RoutePoint(20, -179.9, 110, None))
    route = ImportedRoute("Dateline", (RouteTrack(None, (RouteSegment(points),)),), ())
    segment = build_profile(route).segments[0]
    middle = interpolate(segment, segment.distance_m / 2)
    assert middle.latitude_deg == pytest.approx(15)
    assert middle.longitude_deg == pytest.approx(-180)
    assert interpolate(segment, 0).longitude_deg == 179.9
    assert interpolate(segment, segment.distance_m).longitude_deg == -179.9


def test_map_preview_shares_existing_point_budget_and_keeps_poles_original():
    points = tuple(RoutePoint(0, i / 100000, 100, None) for i in range(5000))
    route = ImportedRoute("Large", (RouteTrack(None, (RouteSegment(points),)),), ())
    response = profile_response(build_profile(route))
    assert response.preview_limited
    assert sum(len(s.points) for s in response.segments) <= MAX_PREVIEW_POINTS
    assert response.segments[0].points[-1].longitude_deg == points[-1].longitude_deg
    polar = ImportedRoute(
        "Polar",
        (
            RouteTrack(
                None,
                (
                    RouteSegment(
                        (
                            RoutePoint(89, 0, None, None),
                            RoutePoint(90, 0, None, None),
                        )
                    ),
                ),
            ),
        ),
        (),
    )
    assert profile_response(build_profile(polar)).segments[0].points[-1].latitude_deg == 90
