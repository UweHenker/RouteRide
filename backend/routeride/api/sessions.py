"""Process-local GPX sessions with explicit mock or read-only telemetry source."""

from collections.abc import Callable, Coroutine
from dataclasses import replace
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, model_validator
from starlette.concurrency import run_in_threadpool

from routeride.adapters.gpx_import import GPXImportError
from routeride.adapters.route_import import parse_route
from routeride.api.gpx_upload import read_gpx_upload, reject
from routeride.api.profile import ProfileResponse, TightCurveResponse, profile_response
from routeride.api.routes import import_with_profile
from routeride.application.keep_awake import KeepAwakeStatus
from routeride.application.trainers import TrainerSelectionError
from routeride.application.training import (
    SessionConflict,
    SessionManager,
    SessionSnapshot,
    create_simulation_engine,
)
from routeride.diagnostic_trace import trace_event
from routeride.domain.gearbox import GEAR_COUNT, LEGACY_GEAR_COUNT, GearboxConfig
from routeride.domain.library import LibraryUnavailable, RouteMetadata
from routeride.domain.mock_inputs import MAX_MOCK_CADENCE_RPM, MAX_MOCK_POWER_W, MockInputs
from routeride.domain.original_ride import OriginalRide, ReferenceStatus, build_original_ride
from routeride.domain.route_profile import (
    SMOOTHING_WINDOW_M,
    RouteProfile,
    SegmentProfile,
    build_profile,
)
from routeride.domain.route_resume import trim_original, trim_segment
from routeride.domain.simulation import InvalidSimulationSpeed, validate_speed
from routeride.domain.tight_curves import tight_curves
from routeride.domain.training import InvalidTransition, Phase, validate_segment


class SessionRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def safe_handler(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError as error:
                raise reject(
                    422,
                    "invalid_session_input",
                    "Ungültige Trainingsaktion, Segment- oder Gangwahl.",
                ) from error

        return safe_handler


# Longer than any trainable route; the exact bound is checked against the selected segment.
MAX_START_OFFSET_M = 10_000_000.0

router = APIRouter(prefix="/api/v1/sessions", tags=["Training"], route_class=SessionRoute)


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


class GearResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    number: int
    ratio: float
    ratios: tuple[float, ...]
    start_gear: int
    revision: int
    input_source: Literal["ui", "auto"] | None
    min_gear: Literal[1]
    max_gear: Literal[24, 30]
    load_strategy: Literal["simulation", "mock_gear", "ftms_gear"]
    load_effective: bool
    shift_mode: Literal["manual", "auto"]
    cadence_band: tuple[float, float]
    target_power_w: float
    auto_resume_s: float | None


class SessionSettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    rider_mass_kg: float
    bike_mass_kg: float
    total_mass_kg: float
    crr: float
    grade_factor: float
    revision: int


class LoadResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    mode: Literal["simulation", "mock_gear", "ftms_gear"]
    raw_torque_nm: float | None
    applied_torque_nm: float | None
    target_power_w: float | None
    command_gear: int | None
    limited_by: tuple[str, ...]
    max_torque_nm: float
    max_power_w: float
    torque_rate_nm_s: float
    hardware_validated: Literal[False]
    requested_power_w: float | None


class LoadModeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["simulation", "mock_gear", "ftms_gear"]


class MockInputsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    power_w: float | None
    cadence_rpm: float | None
    revision: int


# Same values as domain.simulation.SIMULATION_SPEEDS (checked in test_simulation.py).
SimulationSpeed = Literal[1, 2, 5, 10]


class SimulationSpeedRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    speed: SimulationSpeed


class MockInputsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    power_w: StrictFloat = Field(ge=0, le=MAX_MOCK_POWER_W)
    cadence_rpm: StrictFloat = Field(ge=0, le=MAX_MOCK_CADENCE_RPM)


class SessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    route_id: str | None
    gear: GearResponse
    settings: SessionSettingsResponse
    recording_status: Literal["disabled", "not_started", "recording", "saved", "error"]
    load: LoadResponse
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
    trainer_type: Literal["mock", "ble", "ble_test", "ble_simulation", "ble_gear",
                          "wifi_gear"] = "mock"
    mock_inputs: MockInputsResponse | None = None
    heart_rate_bpm: int | None = None
    original_power_w: float | None = None
    average_speed_mps: float | None = None
    average_power_w: float | None = None
    expected_remaining_s: float | None = None
    start_offset_m: float = 0.0
    simulation_speed: SimulationSpeed | None = None
    keep_awake: KeepAwakeStatus = "off"
    stored: Literal[False] = False


class ActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["start", "pause", "resume", "stop", "fault"]


class SavedSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route_id: UUID
    trainer_id: UUID | None = None
    track_index: int = Field(default=0, ge=0)
    segment_index: int = Field(default=0, ge=0)
    # ADR 0048: continue at this position of the segment; ridden values start at zero.
    start_offset_m: StrictFloat | StrictInt = Field(default=0, ge=0, le=MAX_START_OFFSET_M)
    # #216: ride the route without trainer, on the MockTrainer in time lapse, not recorded.
    simulation: bool = False
    simulation_speed: SimulationSpeed = 1

    @model_validator(mode="after")
    def simulation_without_trainer(self) -> "SavedSessionRequest":
        if self.simulation and self.trainer_id is not None:
            raise ValueError("A simulation runs without a trainer")
        return self


class GearRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    direction: StrictInt | None = None
    number: StrictInt | None = None

    @model_validator(mode="after")
    def selection(self) -> "GearRequest":
        if (self.direction is None) == (self.number is None):
            raise ValueError("Exactly one selection is required")
        if self.direction is not None and self.direction not in {-1, 1}:
            raise ValueError("Invalid direction")
        if self.number is not None and not 1 <= self.number <= GEAR_COUNT:
            raise ValueError("Invalid gear number")
        return self


class GearConfigRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ratios: tuple[StrictFloat, ...] = Field(min_length=LEGACY_GEAR_COUNT, max_length=GEAR_COUNT)
    start_gear: StrictInt = Field(ge=1, le=GEAR_COUNT)

    @model_validator(mode="after")
    def configuration(self) -> "GearConfigRequest":
        GearboxConfig(self.ratios, self.start_gear)
        return self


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
                float(selection.start_offset_m),
            )
            settings = await request.app.state.settings.get()
            state = await manager(request).create(
                segment,
                name,
                reference,
                route_id=route_id,
                settings=settings,
                engine_factory=simulation_factory(selection.simulation_speed)
                if selection.simulation
                else trainer_factory(request, selection.trainer_id),
                start_offset_m=float(selection.start_offset_m),
                record=not selection.simulation,
            )
            return response(state)
        except TrainerSelectionError as error:
            raise reject(409, "trainer_selection_expired", str(error)) from None
        except GPXImportError:
            raise reject(
                409, "saved_route_corrupt", "Gespeicherte Strecke ist nicht mehr lesbar."
            ) from None
        except SessionConflict:
            raise reject(
                409, "session_conflict", "Bitte das laufende Training zuerst beenden."
            ) from None


def simulation_factory(speed: int):
    def simulated(segment: SegmentProfile, name: str):
        trace_event("simulation_prepared", speed=speed)
        return create_simulation_engine(segment, name, speed)

    return simulated


def trainer_factory(request: Request, token: UUID | None):
    if token is None:
        return None

    def selected(segment: SegmentProfile, name: str):
        return request.app.state.trainer_discovery.engine(str(token), segment, name)

    return selected


def response(snapshot: SessionSnapshot) -> SessionResponse:
    return SessionResponse.model_validate(snapshot)


def manager(request: Request) -> SessionManager:
    return request.app.state.training_sessions


def select_segment(
    payload: bytes, track_index: int, segment_index: int, start_offset_m: float = 0.0
) -> tuple[SegmentProfile, str, OriginalRide]:
    imported = parse_route(payload)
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
        raise reject(422, "invalid_segment", "Das gewählte Streckensegment existiert nicht.")
    try:
        validate_segment(selected)
    except ValueError as error:
        raise reject(
            422,
            "segment_not_trainable",
            "Das Segment benötigt eine positive Länge und vollständige, auswertbare Höhen.",
        ) from error
    reference = build_original_ride(imported.tracks[track_index].segments[segment_index])
    if start_offset_m:
        try:
            selected = trim_segment(selected, start_offset_m)
        except ValueError as error:
            raise reject(
                422,
                "invalid_start_position",
                "Die Fortsetzungsposition liegt nicht mehr auf der Strecke.",
            ) from error
        reference = trim_original(reference, start_offset_m)
    return selected, imported.name, reference


async def keep_route(request: Request, payload: bytes) -> str | None:
    """Save the ridden file in the route library (idempotent by content hash).

    The ride does not depend on it: if the library is unavailable the error is logged and the
    ride starts without a library route, as before; it then just cannot be continued.
    """
    try:
        preview = await run_in_threadpool(import_with_profile, payload)
        saved, _ = await request.app.state.route_library.save(
            payload,
            RouteMetadata(
                preview.name,
                preview.track_count,
                preview.segment_count,
                preview.point_count,
                preview.profile.distance_m,
                preview.profile.ascent_m,
                preview.profile.ascent_complete,
            ),
        )
    except (LibraryUnavailable, OSError) as error:
        trace_event("route_keep_failed", error=type(error).__name__)
        return None
    return saved.id


@router.post("", response_model=SessionResponse, status_code=201)
async def create_session(
    request: Request,
    track_index: int = Query(ge=0),
    segment_index: int = Query(ge=0),
    trainer_id: Annotated[UUID | None, Query()] = None,
    simulation: bool = False,
    simulation_speed: Annotated[int, Query()] = 1,
) -> SessionResponse:
    if simulation and trainer_id is not None:
        raise reject(422, "simulation_with_trainer", "Eine Simulation läuft ohne Trainer.")
    try:
        validate_speed(simulation_speed)
    except InvalidSimulationSpeed:
        raise reject(
            422, "invalid_simulation_speed", "Zeitraffer nur mit 1×, 2×, 5× oder 10×."
        ) from None
    payload = await read_gpx_upload(request)
    try:
        segment, name, reference = await run_in_threadpool(
            select_segment,
            payload,
            track_index,
            segment_index,
        )
        settings = await request.app.state.settings.get()
        # ADR 0048: a ride from a file can only be continued if its route is kept; since #227 a
        # simulation can be continued too, so its route is kept as well (no history entry).
        route_id = await keep_route(request, bytes(payload))
        return response(
            await manager(request).create(
                segment,
                name,
                reference,
                route_id=route_id,
                settings=settings,
                engine_factory=simulation_factory(simulation_speed)
                if simulation
                else trainer_factory(request, trainer_id),
                record=not simulation,
            )
        )
    except TrainerSelectionError as error:
        raise reject(409, "trainer_selection_expired", str(error)) from None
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
    response = profile_response(
        RouteProfile(
            segment.distance_m,
            ascent,
            True,
            0,
            (replace(segment, offset_m=0),),
            SMOOTHING_WINDOW_M,
        )
    )
    response.tight_curves = [
        TightCurveResponse(start_m=curve.start_m, apex_m=curve.apex_m, end_m=curve.end_m)
        for curve in tight_curves(segment)
    ]
    return response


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
    trace_event("training_action", action=action.action)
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


@router.post("/{session_id}/gear", response_model=SessionResponse)
async def change_gear(request: Request, session_id: str, selection: GearRequest) -> SessionResponse:
    trace_event("gear_action", direction=selection.direction, number=selection.number)
    try:
        engine = manager(request).get(session_id)
        await engine.change_gear(direction=selection.direction, number=selection.number)
        return response(engine.snapshot())
    except KeyError:
        raise reject(
            404, "session_not_found", "Training nicht gefunden oder bereits ersetzt."
        ) from None
    except SessionConflict:
        raise reject(
            409,
            "gear_unavailable",
            "Gangwahl ist nur bei bereitem oder laufendem Training möglich.",
        ) from None


@router.put("/{session_id}/gearbox", response_model=SessionResponse)
async def configure_gears(
    request: Request, session_id: str, config: GearConfigRequest
) -> SessionResponse:
    try:
        engine = manager(request).get(session_id)
        await engine.configure_gearbox(GearboxConfig(config.ratios, config.start_gear))
        return response(engine.snapshot())
    except KeyError:
        raise reject(
            404, "session_not_found", "Training nicht gefunden oder bereits ersetzt."
        ) from None
    except SessionConflict:
        raise reject(
            409, "gear_configuration_locked", "Getriebe nur vor dem Trainingsstart konfigurieren."
        ) from None


@router.put("/{session_id}/load-mode", response_model=SessionResponse)
async def configure_load_mode(
    request: Request, session_id: str, choice: LoadModeRequest
) -> SessionResponse:
    try:
        engine = manager(request).get(session_id)
        await engine.configure_load_mode(choice.mode)
        return response(engine.snapshot())
    except KeyError:
        raise reject(
            404, "session_not_found", "Training nicht gefunden oder bereits ersetzt."
        ) from None
    except SessionConflict:
        raise reject(
            409, "load_mode_locked", "Mock-Lastmodus nur vor Trainingsstart mit MockTrainer wählen."
        ) from None


class SaveCheckpointResponse(BaseModel):
    session_id: str
    sequence: int


@router.put("/{session_id}/simulation-speed", response_model=SessionResponse)
async def set_simulation_speed(
    request: Request, session_id: str, selection: SimulationSpeedRequest
) -> SessionResponse:
    try:
        return response(
            await manager(request).get(session_id).set_simulation_speed(selection.speed)
        )
    except KeyError:
        raise reject(
            404, "session_not_found", "Training nicht gefunden oder bereits ersetzt."
        ) from None
    except (SessionConflict, InvalidSimulationSpeed):
        raise reject(
            409,
            "simulation_speed_unavailable",
            "Die Geschwindigkeit gibt es nur bei einer laufenden Simulation.",
        ) from None


@router.put("/{session_id}/mock-inputs", response_model=SessionResponse)
async def set_mock_inputs(
    request: Request, session_id: str, values: MockInputsRequest
) -> SessionResponse:
    try:
        return response(
            await manager(request)
            .get(session_id)
            .set_mock_inputs(MockInputs(values.power_w, values.cadence_rpm))
        )
    except KeyError:
        raise reject(
            404, "session_not_found", "Training nicht gefunden oder bereits ersetzt."
        ) from None
    except SessionConflict:
        raise reject(
            409,
            "mock_inputs_unavailable",
            "Mock-Werte sind nur bei bereitem, laufendem oder pausiertem Mock-Training änderbar.",
        ) from None


@router.post("/{session_id}/save", response_model=SaveCheckpointResponse, status_code=202)
async def save_checkpoint(request: Request, session_id: str) -> SaveCheckpointResponse:
    try:
        sequence = await manager(request).get(session_id).history_checkpoint()
        return SaveCheckpointResponse(session_id=session_id, sequence=sequence)
    except KeyError:
        raise reject(
            404, "session_not_found", "Training nicht gefunden oder bereits ersetzt."
        ) from None
    except SessionConflict:
        raise reject(
            409, "history_not_started", "Aufzeichnung beginnt erst mit dem Trainingsstart."
        ) from None
