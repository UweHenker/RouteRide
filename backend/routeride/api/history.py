"""Read-only local training archive and bounded streaming CSV export."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, ConfigDict
from starlette.concurrency import run_in_threadpool

from routeride.adapters.fit_export import FITExportError, encode_activity
from routeride.api.gpx_upload import reject
from routeride.api.sessions import SessionSettingsResponse
from routeride.domain.history import TERMINAL_HISTORY, HistoryNotFound
from routeride.domain.ride_average import average_speed_mps
from routeride.domain.ride_summary import (
    SIMULATED_TRAINERS,
    STATUS_LABELS,
    TRAINER_LABELS,
    started_text,
    summary_rows,
)
from routeride.domain.route_resume import resume_point
from routeride.domain.summary_pdf import summary_pdf

router = APIRouter(prefix="/api/v1/history", tags=["Trainingshistorie"])


class HistoryGearbox(BaseModel):
    ratios: tuple[float, ...]
    start_gear: int


class HistorySummary(BaseModel):
    id: str
    route_name: str
    route_id: str | None
    track_index: int
    segment_index: int
    length_m: float
    trainer_type: Literal["mock", "ble", "ble_test", "ble_simulation", "ble_gear",
                          "wifi_gear"]
    settings: SessionSettingsResponse
    gearbox: HistoryGearbox
    load_mode: Literal["simulation", "mock_gear", "ftms_gear"]
    started_at: str
    updated_at: str
    ended_at: str | None
    status: Literal["active", "completed", "stopped", "fault", "interrupted", "recording_error"]
    reason: str
    elapsed_s: float
    distance_m: float
    last_sequence: int
    # ADR 0048: where this ride started on the whole route segment (older rides: 0).
    start_offset_m: float = 0.0


class ResumeResponse(BaseModel):
    """End position of the last ride on its saved route (ADR 0048)."""

    model_config = ConfigDict(from_attributes=True)
    history_id: str
    route_id: str
    route_name: str
    track_index: int
    segment_index: int
    position_m: float
    route_length_m: float
    remaining_m: float


class HistorySample(BaseModel):
    sequence: int
    recorded_at: str
    kind: Literal["state", "telemetry"]
    state: str
    reason: str
    elapsed_s: float
    distance_m: float
    power_w: float | None
    cadence_rpm: float | None
    heart_rate_bpm: int | None = None
    virtual_speed_mps: float | None
    trainer_speed_mps: float | None
    grade_pct: float | None
    elevation_m: float | None
    latitude_deg: float | None = None
    longitude_deg: float | None = None
    gear: int
    gear_ratio: float
    applied_grade_pct: float | None
    target_torque_nm: float | None
    target_power_w: float | None


class HistoryPage(BaseModel):
    sessions: list[HistorySummary]
    next_offset: int | None
    recording_error: bool


class HistoryDetail(BaseModel):
    session: HistorySummary
    preview: list[HistorySample]
    preview_reduced: bool


@router.get("", response_model=HistoryPage)
async def list_history(
    request: Request,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0, le=1_000_000),
) -> HistoryPage:
    service = request.app.state.history
    await service.flush()  # Reads reflect every record queued before the request.
    rows, more = await service.call(service.repository.list, limit, offset)
    return HistoryPage(
        sessions=rows, next_offset=offset + limit if more else None, recording_error=service.error
    )


LIBRARY_PAGE = 100
# Same file: lengths agree far below one GPS point spacing.
SAME_LENGTH_M = 0.5


async def matching_library_route(request: Request, summary: dict) -> str | None:
    library = request.app.state.route_library
    length_m = float(summary.get("start_offset_m") or 0.0) + float(summary["length_m"])
    offset = 0
    while True:
        routes, more = await library.list(LIBRARY_PAGE, offset)
        for route in routes:
            if (
                route.name == summary["route_name"]
                and route.track_count == route.segment_count == 1
                and abs(route.distance_m - length_m) <= SAME_LENGTH_M
            ):
                return route.id
        if not more:
            return None
        offset += LIBRARY_PAGE


@router.get("/resume", response_model=ResumeResponse | None)
async def resume_last_ride(request: Request) -> ResumeResponse | None:
    """Only the most recent ride counts; after a completed ride there is nothing to continue."""
    service = request.app.state.history
    await service.flush()
    rows, _ = await service.call(service.repository.list, 1, 0)
    # #227: a simulation is not in the history; its end is kept apart. The newer ride counts.
    simulation = request.app.state.last_simulation.load()
    candidates = [*rows[:1], *([simulation] if simulation is not None else [])]
    if not candidates:
        return None
    summary = max(candidates, key=lambda c: str(c.get("ended_at") or c.get("updated_at") or ""))
    if summary.get("route_id") is None:
        # Older rides from a file kept no library route: use the same file once it is in the
        # library (same name, one segment, same length).
        route_id = await matching_library_route(request, summary)
        summary = {**summary, "route_id": route_id}
    point = resume_point(summary)
    return ResumeResponse.model_validate(point) if point is not None else None


@router.get("/{session_id}", response_model=HistoryDetail)
async def history_detail(request: Request, session_id: UUID) -> HistoryDetail:
    service = request.app.state.history
    await service.flush()
    row = await service.call(service.repository.get, str(session_id))
    preview = await service.call(service.repository.preview, str(session_id), row["last_sequence"])
    return HistoryDetail(
        session=row, preview=preview, preview_reduced=len(preview) < row["last_sequence"]
    )


@router.get("/{session_id}/csv")
async def history_csv(request: Request, session_id: UUID) -> StreamingResponse:
    service = request.app.state.history
    await service.flush()
    row = await service.call(service.repository.get, str(session_id))
    if row["status"] not in TERMINAL_HISTORY:
        raise reject(
            409,
            "history_active",
            "CSV ist nach Abschluss der Fahrt verfügbar. Bitte Historie aktualisieren.",
        )
    # Prefetch before headers so storage errors still receive the stable JSON error contract.
    chunks = service.csv_chunks(row)
    header = await anext(chunks)
    first = await anext(chunks, "")

    async def content():
        yield header
        yield first
        async for chunk in chunks:
            yield chunk

    return StreamingResponse(
        content(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="routeride-{session_id}.csv"'},
    )


class CheckpointResponse(BaseModel):
    session_id: str
    sequence: int
    persisted: bool
    failed: bool


@router.get("/{session_id}/checkpoint", response_model=CheckpointResponse)
async def checkpoint_status(
    request: Request, session_id: UUID, sequence: int = Query(ge=1, le=100_000)
) -> CheckpointResponse:
    service = request.app.state.history
    try:
        row = await service.call(service.repository.get, str(session_id))
    except HistoryNotFound:
        return CheckpointResponse(
            session_id=str(session_id), sequence=sequence, persisted=False, failed=service.error
        )
    failed = row["status"] == "recording_error"
    return CheckpointResponse(
        session_id=str(session_id),
        sequence=sequence,
        persisted=row["last_sequence"] >= sequence and not failed,
        failed=failed,
    )


@router.get("/{session_id}/fit")
async def history_fit(request: Request, session_id: UUID) -> Response:
    service = request.app.state.history
    await service.flush()
    row = await service.call(service.repository.get, str(session_id))
    if row["status"] not in TERMINAL_HISTORY:
        raise reject(409, "history_active", "FIT ist nach Abschluss der Fahrt verfügbar.")

    def encode() -> bytes:
        def samples():
            after = 0
            while page := service.repository.samples(str(session_id), after, row["last_sequence"]):
                yield from page
                after = page[-1]["sequence"]

        return encode_activity(row, samples())

    try:
        payload = await run_in_threadpool(encode)
    except FITExportError as error:
        raise reject(409, "fit_export_unavailable", str(error)) from None
    return Response(
        payload,
        media_type="application/vnd.ant.fit",
        headers={"Content-Disposition": f'attachment; filename="routeride-{session_id}.fit"'},
    )


class MetricAnalysisResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    average: float | None
    measured_s: float
    coverage_pct: float | None


class TrainingAnalysisResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    version: Literal[1] = 1
    session_id: str
    last_sequence: int
    trainer_type: Literal["mock", "ble", "ble_test", "ble_simulation", "ble_gear",
                          "wifi_gear"]
    status: Literal["completed", "stopped", "fault", "interrupted", "recording_error"]
    active_s: float
    power: MetricAnalysisResponse
    cadence: MetricAnalysisResponse
    heart_rate: MetricAnalysisResponse
    max_heart_rate_bpm: int | None
    work_kj: float | None
    recording_incomplete: bool
    # #176: summary of the ride.
    distance_m: float
    average_speed_mps: float | None
    ascent_m: float | None


@router.get("/{session_id}/analysis", response_model=TrainingAnalysisResponse)
async def training_analysis(request: Request, session_id: UUID) -> TrainingAnalysisResponse:
    from dataclasses import asdict

    service = request.app.state.history
    summary = await service.call(service.repository.get, str(session_id))
    if summary["status"] not in TERMINAL_HISTORY:
        raise reject(
            409,
            "analysis_pending",
            "Die Trainingsbilanz ist nach Abschluss und Speicherung verfügbar.",
        )
    result = await service.analysis(summary)
    return TrainingAnalysisResponse(
        session_id=str(session_id),
        last_sequence=summary["last_sequence"],
        trainer_type=summary["trainer_type"],
        status=summary["status"],
        distance_m=summary["distance_m"],
        average_speed_mps=average_speed_mps(summary["distance_m"], summary["elapsed_s"]),
        **asdict(result),
    )


@router.get("/{session_id}/summary.pdf")
async def summary_pdf_download(request: Request, session_id: UUID) -> Response:
    """#176: the ride summary as a one-page PDF; read-only, from the stored values."""
    service = request.app.state.history
    summary = await service.call(service.repository.get, str(session_id))
    if summary["status"] not in TERMINAL_HISTORY:
        raise reject(
            409,
            "analysis_pending",
            "Die Zusammenfassung ist nach Abschluss und Speicherung verfügbar.",
        )
    result = await service.analysis(summary)
    rows = summary_rows(
        active_s=summary["elapsed_s"],
        distance_m=summary["distance_m"],
        average_speed_mps=average_speed_mps(summary["distance_m"], summary["elapsed_s"]),
        ascent_m=result.ascent_m,
        average_cadence_rpm=result.cadence.average,
        average_power_w=result.power.average,
    )
    header = [
        f"Strecke: {summary['route_name']}",
        f"Start: {started_text(summary['started_at'])}",
        f"Trainer: {TRAINER_LABELS.get(summary['trainer_type'], summary['trainer_type'])}",
        f"Ergebnis: {STATUS_LABELS.get(summary['status'], summary['status'])}",
    ]
    notes = ["Durchschnittswerte zeitgewichtet über die aktive Trainingszeit; Pausen zählen nicht."]
    if summary["trainer_type"] in SIMULATED_TRAINERS:
        notes.append("Die Werte stammen aus einer simulierten Trainerquelle.")
    if result.recording_incomplete:
        notes.append("Aufzeichnung unvollständig: nur verfügbare gültige Messwerte.")
    payload = await run_in_threadpool(
        summary_pdf, "RouteRide – Zusammenfassung des Trainings", header, rows, notes
    )
    day = summary["started_at"][:10] if isinstance(summary["started_at"], str) else "training"
    return Response(
        payload,
        media_type="application/pdf",
        headers={
            "Content-Disposition":
                f'attachment; filename="routeride-zusammenfassung-{day}.pdf"',
        },
    )
