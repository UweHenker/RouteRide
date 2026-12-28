"""Bounded profile preview; statistics always use the complete imported route."""

from pydantic import BaseModel

from routeride.domain.route_profile import RouteProfile

MAX_PREVIEW_SEGMENTS = 100
MAX_PREVIEW_POINTS = 2000


class PreviewPoint(BaseModel):
    distance_m: float
    elevation_m: float | None
    grade_pct: float | None
    break_before: bool
    latitude_deg: float
    longitude_deg: float


class PreviewSegment(BaseModel):
    track_index: int
    segment_index: int
    offset_m: float
    distance_m: float
    points: list[PreviewPoint]


class TightCurveResponse(BaseModel):
    start_m: float
    apex_m: float
    end_m: float


class ProfileResponse(BaseModel):
    distance_m: float
    ascent_m: float | None
    ascent_complete: bool
    smoothing_window_m: float
    preview_limited: bool
    segments: list[PreviewSegment]
    # Only for a prepared ride (#259): found in the complete track, not in the limited preview.
    tight_curves: list[TightCurveResponse] = []


def profile_response(profile: RouteProfile) -> ProfileResponse:
    visible = profile.segments[:MAX_PREVIEW_SEGMENTS]
    budget = MAX_PREVIEW_POINTS // max(1, len(visible))
    limited = len(visible) < len(profile.segments)
    segments = []
    for segment in visible:
        points = segment.points
        count = min(budget, len(points))
        indices = (
            [round(i * (len(points) - 1) / (count - 1)) for i in range(count)]
            if count > 1
            else list(range(count))
        )
        limited |= count < len(points)
        missing_prefix = [0]
        for point in points:
            missing_prefix.append(missing_prefix[-1] + (point.smoothed_elevation_m is None))
        samples = []
        previous = 0
        for index in indices:
            point = points[index]
            samples.append(
                PreviewPoint(
                    distance_m=point.distance_m,
                    elevation_m=point.smoothed_elevation_m,
                    grade_pct=point.grade_pct,
                    latitude_deg=point.latitude_deg,
                    longitude_deg=point.longitude_deg,
                    break_before=(
                        not samples or missing_prefix[index + 1] > missing_prefix[previous]
                    ),
                )
            )
            previous = index
        segments.append(
            PreviewSegment(
                track_index=segment.track_index,
                segment_index=segment.segment_index,
                offset_m=segment.offset_m,
                distance_m=segment.distance_m,
                points=samples,
            )
        )
    return ProfileResponse(
        distance_m=profile.distance_m,
        ascent_m=profile.ascent_m,
        ascent_complete=profile.ascent_complete,
        smoothing_window_m=profile.smoothing_window_m,
        preview_limited=limited,
        segments=segments,
    )
