"""Mock-only, process-local training sessions from uploads or saved routes."""

from collections.abc import Callable, Coroutine
from dataclasses import replace
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from routeride.adapters.gpx_import import GPXImportError, parse_gpx
from routeride.api.gpx_upload import read_gpx_upload, reject
from routeride.api.profile import ProfileResponse, profile_response
from routeride.application.training import SessionConflict, SessionManager, SessionSnapshot
from routeride.domain.original_ride import OriginalRide, ReferenceStatus, build_original_ride
from routeride.domain.route_profile import (
    SMOOTHING_WINDOW_M,
    RouteProfile,
    SegmentProfile,
    build_profile,
)
from routeride.domain.training import InvalidTransition, Phase, validate_segment


class SessionRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def safe_handler(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError as error:
                raise reject(
                    422, "invalid_session_input", "Ungültige Trainingsaktion oder Segmentwahl."
                ) from error

        return safe_handler


router = APIRouter(prefix="/api/v1/sessions", tags=["Mock-Training"], route_class=SessionRoute)


class EventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    sequence: int
    phase: Phase
    reason: str
    monotonic_s: float | None


class OriginalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    status: ReferenceStatus
    distance_m: float | None
    elevation_m: float | None
    latitude_deg: float | None
    longitude_deg: float | None
    duration_s: float | None
    finished: bool


class SessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    route_id: str | None
    route_name: str
    track_index: int
    segment_index: int
    state: Phase
    reason: str
    distance_m: float
    length_m: float
    remaining_m: float
    speed_mps: float
    elapsed_s: float
    power_w: float | None
    cadence_rpm: float | None
    sample_age_s: float | None
    sample_timeout_s: float
    elevation_m: float | None
    latitude_deg: float
    longitude_deg: float
    original: OriginalResponse
    trainer_speed_mps: float | None
    grade_pct: float | None
    applied_grade_pct: float | None
    stop_confirmed: bool | None
    telemetry_ready: bool
    events: tuple[EventResponse, ...]
    trainer_type: Literal["mock"] = "mock"
    stored: Literal[False] = False


class ActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["start", "pause", "resume", "stop", "fault"]


class SavedSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route_id: UUID
    track_index: int = Field(default=0, ge=0)
    segment_index: int = Field(default=0, ge=0)


@router.post("/from-route", response_model=SessionResponse, status_code=201)
async def create_saved_session(request: Request, selection: SavedSessionRequest) -> SessionResponse:
    route_id = str(selection.route_id)
    async with request.app.state.route_library.for_training(route_id) as record:
        try:
            segment, name, reference = await run_in_threadpool(
                select_segment,
                record.payload,
                selection.track_index,
                selection.segment_index,
            )
            state = await manager(request).create(segment, name, reference, route_id=route_id)
            return response(state)
        except GPXImportError:
            raise reject(
                409, "saved_route_corrupt", "Gespeicherte Strecke ist nicht mehr lesbar."
            ) from None
        except SessionConflict:
            raise reject(
                409, "session_conflict", "Bitte das laufende Training zuerst beenden."
            ) from None


def response(snapshot: SessionSnapshot) -> SessionResponse:
    return SessionResponse.model_validate(snapshot)


def manager(request: Request) -> SessionManager:
    return request.app.state.training_sessions


def select_segment(
    payload: bytes, track_index: int, segment_index: int
) -> tuple[SegmentProfile, str, OriginalRide]:
    imported = parse_gpx(payload)
    profile = build_profile(imported)
    selected = next(
        (
            s
            for s in profile.segments
            if s.track_index == track_index and s.segment_index == segment_index
        ),
        None,
    )
    if selected is None:
        raise reject(422, "invalid_segment", "Das gewählte GPX-Segment existiert nicht.")
    try:
        validate_segment(selected)
    except ValueError as error:
        raise reject(
            422,
            "segment_not_trainable",
            "Das Segment benötigt eine positive Länge und vollständige, auswertbare Höhen.",
        ) from error
    reference = build_original_ride(imported.tracks[track_index].segments[segment_index])
    return selected, imported.name, reference


@router.post("", response_model=SessionResponse, status_code=201)
async def create_session(
    request: Request,
    track_index: int = Query(ge=0),
    segment_index: int = Query(ge=0),
) -> SessionResponse:
    payload = await read_gpx_upload(request)
    try:
        segment, name, reference = await run_in_threadpool(
            select_segment,
            payload,
            track_index,
            segment_index,
        )
        return response(await manager(request).create(segment, name, reference))
    except GPXImportError as error:
        raise reject(
            413 if error.code == "file_too_large" else 422, error.code, str(error)
        ) from error
    except SessionConflict as error:
        raise reject(
            409, "session_conflict", "Bitte das laufende Training zuerst beenden."
        ) from error


@router.get("/current", response_model=SessionResponse | None)
async def current_session(request: Request) -> SessionResponse | None:
    engine = manager(request).current
    return response(engine.snapshot()) if engine is not None else None


@router.get("/{session_id}", response_model=SessionResponse)
async def get_session(request: Request, session_id: str) -> SessionResponse:
    try:
        return response(manager(request).get(session_id).snapshot())
    except KeyError as error:
        raise reject(
            404, "session_not_found", "Training nicht gefunden oder bereits ersetzt."
        ) from error


def session_profile(segment: SegmentProfile) -> ProfileResponse:
    heights = [p.elevation_m for p in segment.points]
    ascent = sum(
        max(0, right - left)
        for left, right in zip(heights, heights[1:], strict=False)
        if left is not None and right is not None
    )
    return profile_response(
        RouteProfile(
            segment.distance_m,
            ascent,
            True,
            0,
            (replace(segment, offset_m=0),),
            SMOOTHING_WINDOW_M,
        )
    )


@router.get("/{session_id}/profile", response_model=ProfileResponse)
async def get_session_profile(request: Request, session_id: str) -> ProfileResponse:
    try:
        segment = manager(request).get(session_id).segment
    except KeyError as error:
        raise reject(
            404, "session_not_found", "Training nicht gefunden oder bereits ersetzt."
        ) from error
    return await run_in_threadpool(session_profile, segment)


@router.post("/{session_id}/actions", response_model=SessionResponse)
async def session_action(
    request: Request, session_id: str, action: ActionRequest
) -> SessionResponse:
    try:
        return response(await manager(request).get(session_id).action(action.action))
    except KeyError as error:
        raise reject(
            404, "session_not_found", "Training nicht gefunden oder bereits ersetzt."
        ) from error
    except (InvalidTransition, SessionConflict) as error:
        raise reject(
            409,
            "invalid_transition",
            "Aktion im aktuellen Zustand nicht möglich; frische Leistungswerte abwarten.",
        ) from error
