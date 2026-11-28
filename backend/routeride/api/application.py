"""Explicit controlled shutdown; process control exists only in the managed launcher."""

import asyncio
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Request
from pydantic import BaseModel, ConfigDict

from routeride.api.gpx_upload import reject
from routeride.application.training import SessionConflict
from routeride.domain.history import HistoryUnavailable

router = APIRouter(prefix="/api/v1/application", tags=["Anwendung"])


class ExitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_session_id: UUID | None


class ExitResponse(BaseModel):
    server_shutdown: bool


@router.post("/exit", response_model=ExitResponse)
async def exit_application(
    request: Request, choice: ExitRequest, tasks: BackgroundTasks
) -> ExitResponse:
    app = request.app
    manager = app.state.training_sessions
    expected = str(choice.expected_session_id) if choice.expected_session_id is not None else None
    try:
        async with manager.for_exit(expected) as engine:
            if engine is not None:
                state = engine.snapshot()
                if state.state in {"ready", "running", "paused"}:
                    state = await engine.action("stop")
                if state.stop_confirmed is False:
                    raise reject(
                        409,
                        "exit_stop_unconfirmed",
                        "Stop wurde nicht bestätigt. Anwendung bleibt geöffnet.",
                    )
            try:
                await asyncio.wait_for(app.state.history.flush(), timeout=10)
            except TimeoutError:
                raise HistoryUnavailable("History flush timed out") from None
            if engine is not None and engine.snapshot().recording_status == "error":
                raise HistoryUnavailable("History recording is incomplete")
        await manager.close()
        await app.state.demo_session.close()
    except SessionConflict:
        raise reject(
            409,
            "exit_session_changed",
            "Training wurde zwischenzeitlich geändert. Bitte erneut prüfen.",
        ) from None
    callback = app.state.shutdown_callback
    if callback is not None:
        tasks.add_task(callback)
    return ExitResponse(server_shutdown=callback is not None)


@router.get("/instance")
async def instance(request: Request) -> dict[str, str | None]:
    return {"instance_id": getattr(request.app.state, "instance_id", None)}
