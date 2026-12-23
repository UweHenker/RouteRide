"""ASGI entry point; startup never connects a trainer."""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from routeride.api.application import router as application_router
from routeride.api.backups import router as backups_router
from routeride.api.click import router as click_router
from routeride.api.data_mutations import DataMutationGuard
from routeride.api.diagnostic_trace import DiagnosticTraceMiddleware
from routeride.api.health import router
from routeride.api.history import router as history_router
from routeride.api.live import router as live_router
from routeride.api.local_guard import LocalOnlyGuard
from routeride.api.places import router as places_router
from routeride.api.routes import router as routes_router
from routeride.api.sessions import router as sessions_router
from routeride.api.settings import router as settings_router
from routeride.api.trainers import router as trainers_router
from routeride.application.click import ClickService
from routeride.application.history import HistoryService
from routeride.application.last_simulation import LastSimulationStore
from routeride.application.library import RouteLibrary
from routeride.application.offline_osm import open_offline_osm
from routeride.application.places import PlaceLookup
from routeride.application.settings import SettingsService
from routeride.application.trainers import TrainerDiscovery
from routeride.application.training import SessionManager
from routeride.diagnostic_trace import DiagnosticTrace, LogFile, set_app_trace
from routeride.domain.history import HistoryNotFound, HistoryUnavailable
from routeride.domain.library import LibraryUnavailable, RouteCorrupt, RouteInUse, RouteNotFound
from routeride.domain.settings import SettingsUnavailable
from routeride.persistence.backup import BackupRepository
from routeride.persistence.history import SQLiteHistoryRepository
from routeride.persistence.route_library import SQLiteRouteRepository, default_library_path
from routeride.persistence.settings import SQLiteSettingsRepository


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.diagnostic_trace.record(
        "server_started", bluetooth_enabled=app.state.trainer_discovery.bluetooth_enabled
    )
    repository = await asyncio.to_thread(
        SQLiteRouteRepository,
        app.state.library_path or default_library_path(),
    )
    app.state.route_library = RouteLibrary(repository)
    app.state.backups = BackupRepository(repository)
    app.state.settings = SettingsService(SQLiteSettingsRepository(repository))
    training = app.state.training_override or SessionManager()
    # #227: "Letzte Fahrt fortsetzen" also after a simulation (only route and end position).
    training.simulation_ended = app.state.last_simulation.save
    history = HistoryService(SQLiteHistoryRepository(repository))
    await history.start()
    app.state.history = history
    training.history = history
    app.state.training_sessions = training
    click: ClickService = app.state.click
    training.click_status = lambda: click.status

    async def shift_from_click(direction: int) -> None:
        engine = training.current
        if engine is None:
            raise LookupError("no training session")
        await engine.change_gear(direction=direction, source="click")

    click.shift_handler = shift_from_click
    try:
        yield
    finally:
        try:
            await click.close()
            await training.close()
        finally:
            await history.close()


def create_app(
    training_manager: SessionManager | None = None,
    *,
    library_path: Path | None = None,
    frontend_path: Path | None = None,
    shutdown_callback: Callable[[], None] | None = None,
    trainer_discovery: TrainerDiscovery | None = None,
    bluetooth_enabled: bool = False,
    click_service: ClickService | None = None,
    log_dir: Path | None = None,
    osm_data: Path | None = None,
) -> FastAPI:
    app = FastAPI(title="RouteRide", version="1.4.2", lifespan=lifespan)
    app.state.shutdown_callback = shutdown_callback
    app.state.trainer_discovery = trainer_discovery or TrainerDiscovery(
        bluetooth_enabled=bluetooth_enabled
    )
    app.state.training_override = training_manager
    app.state.library_path = library_path
    # ADR 0031: the desktop app writes a local log file per start (serve.py passes log_dir).
    app.state.diagnostic_trace = DiagnosticTrace(LogFile(log_dir) if log_dir else None)
    if log_dir:
        set_app_trace(app.state.diagnostic_trace)
    app.state.click = click_service or ClickService(
        bluetooth_enabled=app.state.trainer_discovery.bluetooth_enabled,
        trace=app.state.diagnostic_trace,
    )
    # Place names for the place-name signs; answers are kept next to the route library (ADR 0050).
    # #225, ADR 0056: the MSI ships OpenStreetMap data for Germany and France (serve.py passes it).
    offline, offline_error = open_offline_osm(osm_data)
    if offline is not None:
        app.state.diagnostic_trace.record(
            "offline_osm", outcome="loaded", source_date=offline.info.source_date,
            countries=offline.info.countries)
    elif offline_error is not None:
        app.state.diagnostic_trace.record("offline_osm", outcome="unavailable",
                                          message=offline_error)
    app.state.last_simulation = LastSimulationStore(
        (library_path or default_library_path()).parent / "last_simulation.json",
        trace=app.state.diagnostic_trace,
    )
    app.state.places = PlaceLookup(
        (library_path or default_library_path()).parent / "places",
        trace=app.state.diagnostic_trace,
        offline=offline,
    )
    app.add_middleware(DataMutationGuard, lock=asyncio.Lock())
    app.add_middleware(DiagnosticTraceMiddleware, trace=app.state.diagnostic_trace)
    app.add_middleware(LocalOnlyGuard)

    @app.exception_handler(RouteNotFound)
    async def route_missing(_request: Request, _error: RouteNotFound) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={
                "detail": {
                    "code": "route_not_found",
                    "message": "Gespeicherte Strecke wurde nicht gefunden.",
                }
            },
        )

    @app.exception_handler(RouteInUse)
    async def route_used(_request: Request, _error: RouteInUse) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={
                "detail": {
                    "code": "route_in_use",
                    "message": (
                        "Diese Strecke wird im Training verwendet. "
                        "Bitte das Training zuerst beenden."
                    ),
                }
            },
        )

    @app.exception_handler(RouteCorrupt)
    async def route_corrupt(_request: Request, _error: RouteCorrupt) -> JSONResponse:
        return JSONResponse(
            status_code=409,
            content={
                "detail": {
                    "code": "saved_route_corrupt",
                    "message": "Gespeicherte Strecke ist nicht mehr lesbar.",
                }
            },
        )

    @app.exception_handler(LibraryUnavailable)
    async def library_unavailable(_request: Request, _error: LibraryUnavailable) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={
                "detail": {
                    "code": "library_unavailable",
                    "message": "Streckenbibliothek ist vorübergehend nicht verfügbar.",
                }
            },
        )

    @app.exception_handler(SettingsUnavailable)
    async def settings_unavailable(_request: Request, _error: SettingsUnavailable) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={
                "detail": {
                    "code": "settings_unavailable",
                    "message": "Trainingseinstellungen sind nicht verfügbar.",
                }
            },
        )

    @app.exception_handler(HistoryUnavailable)
    async def history_unavailable(_request: Request, _error: HistoryUnavailable) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={
                "detail": {
                    "code": "history_unavailable",
                    "message": "Trainingshistorie ist vorübergehend nicht verfügbar.",
                }
            },
        )

    @app.exception_handler(HistoryNotFound)
    async def history_missing(_request: Request, _error: HistoryNotFound) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={
                "detail": {"code": "history_not_found", "message": "Training wurde nicht gefunden."}
            },
        )

    app.include_router(router)
    app.include_router(backups_router)
    app.include_router(history_router)
    app.include_router(settings_router)
    app.include_router(application_router)
    app.include_router(routes_router)
    app.include_router(trainers_router)
    app.include_router(click_router)
    app.include_router(places_router)
    app.include_router(sessions_router)
    app.include_router(live_router)
    if frontend_path is not None:
        app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")
    return app


app = create_app()
