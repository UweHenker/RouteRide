"""Stateless GPX preview and explicit persistent route-library operations."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, ConfigDict
from starlette.concurrency import run_in_threadpool

from routeride.adapters.gpx_import import MAX_GPX_BYTES, GPXImportError
from routeride.adapters.route_import import parse_route
from routeride.api.gpx_upload import read_gpx_upload, reject
from routeride.api.profile import ProfileResponse, profile_response
from routeride.domain.library import RouteMetadata
from routeride.domain.route_profile import build_profile

router = APIRouter(prefix="/api/v1/routes", tags=["GPX-Import"])


class WarningResponse(BaseModel):
    code: str
    message: str
    count: int


class ImportResponse(BaseModel):
    name: str
    track_count: int
    segment_count: int
    point_count: int
    warnings: list[WarningResponse]
    profile: ProfileResponse
    stored: Literal[False] = False


class SavedRouteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    track_count: int
    segment_count: int
    point_count: int
    distance_m: float
    ascent_m: float | None
    ascent_complete: bool
    created_at: str
    byte_size: int


class SaveResponse(BaseModel):
    route: SavedRouteResponse
    created: bool


class RouteListResponse(BaseModel):
    routes: tuple[SavedRouteResponse, ...]
    next_offset: int | None


class RouteDetailResponse(BaseModel):
    route: SavedRouteResponse
    profile: ProfileResponse
    warnings: list[WarningResponse]


@router.post("/saved", response_model=SaveResponse, status_code=201)
async def save_route(request: Request, http_response: Response) -> SaveResponse:
    payload = await read_gpx_upload(request, max_bytes=MAX_GPX_BYTES)
    try:
        preview = await run_in_threadpool(import_with_profile, bytes(payload))
    except GPXImportError as error:
        raise reject(
            413 if error.code == "file_too_large" else 422, error.code, str(error)
        ) from error
    metadata = RouteMetadata(
        preview.name,
        preview.track_count,
        preview.segment_count,
        preview.point_count,
        preview.profile.distance_m,
        preview.profile.ascent_m,
        preview.profile.ascent_complete,
    )
    saved, created = await request.app.state.route_library.save(bytes(payload), metadata)
    http_response.status_code = 201 if created else 200
    return SaveResponse(route=SavedRouteResponse.model_validate(saved), created=created)


@router.get("", response_model=RouteListResponse)
async def list_routes(
    request: Request,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> RouteListResponse:
    entries, more = await request.app.state.route_library.list(limit, offset)
    return RouteListResponse(
        routes=tuple(SavedRouteResponse.model_validate(row) for row in entries),
        next_offset=offset + limit if more else None,
    )


@router.get("/{route_id}", response_model=RouteDetailResponse)
async def get_route(request: Request, route_id: UUID) -> RouteDetailResponse:
    record = await request.app.state.route_library.get(str(route_id))
    try:
        preview = await run_in_threadpool(import_with_profile, record.payload)
    except GPXImportError:
        raise reject(
            409, "saved_route_corrupt", "Gespeicherte Strecke ist nicht mehr lesbar."
        ) from None
    return RouteDetailResponse(
        route=SavedRouteResponse.model_validate(record.summary),
        profile=preview.profile,
        warnings=preview.warnings,
    )


@router.delete("/{route_id}", status_code=204)
async def delete_route(request: Request, route_id: UUID) -> Response:
    await request.app.state.route_library.delete(str(route_id), request.app.state.training_sessions)
    return Response(status_code=204)


@router.post("", response_model=ImportResponse)
async def import_route(request: Request) -> ImportResponse:
    payload = await read_gpx_upload(request, max_bytes=MAX_GPX_BYTES)
    try:
        return await run_in_threadpool(import_with_profile, bytes(payload))
    except GPXImportError as error:
        status = 413 if error.code == "file_too_large" else 422
        raise reject(status, error.code, str(error)) from error


def import_with_profile(payload: bytes) -> ImportResponse:
    imported = parse_route(payload)
    profile = build_profile(imported)
    warnings = [
        WarningResponse(code=item.code, message=item.message, count=item.count)
        for item in imported.warnings
    ]
    if profile.duplicate_points:
        warnings.append(
            WarningResponse(
                code="duplicate_positions",
                count=profile.duplicate_points,
                message=(
                    "Doppelte Positionen im Profil zusammengefasst; "
                    "widersprüchliche Höhen bleiben unbekannt."
                ),
            )
        )
    return ImportResponse(
        name=imported.name[:200],
        track_count=len(imported.tracks),
        segment_count=imported.segment_count,
        point_count=imported.point_count,
        warnings=warnings,
        profile=profile_response(profile),
    )
