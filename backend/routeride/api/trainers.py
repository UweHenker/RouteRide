"""Explicit controller-only discovery. GET never accesses OS Bluetooth."""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from routeride.api.gpx_upload import reject
from routeride.application.trainer_check import TrainerCheckError
from routeride.application.trainers import TrainerSelectionError
from routeride.domain.training import ACTIVE_PHASES

router = APIRouter(prefix="/api/v1/trainers", tags=["Trainer"])


class ScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["ble", "ble_test", "ble_simulation", "ble_gear", "ble_check"]


class CheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=64)


class TrainerInteraction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal[
        "import_opened", "import_closed", "manual_selected", "quick_selected",
        "trainer_selected", "retry_clicked", "diagnostics_opened", "check_opened",
    ]
    mode: Literal[
        "mock", "ble", "ble_test", "ble_simulation", "ble_gear", "ble_check"
    ] | None = None


@router.get("")
async def status(request: Request) -> dict[str, bool | str]:
    enabled = request.app.state.trainer_discovery.bluetooth_enabled
    preferred = getattr(request.app.state, "preferred_trainer", None)
    if enabled and preferred:
        return {"bluetooth_enabled": True, "preferred_trainer": preferred}
    return {"bluetooth_enabled": enabled}


@router.post("/scan")
async def scan(request: Request, choice: ScanRequest) -> dict[str, list[dict[str, str]]]:
    sessions = request.app.state.training_sessions
    # Serialize with preparation/exit so a scan cannot race an active connection.
    async with sessions.selection_lock():
        current = sessions.current
        if current and current.snapshot().state in ACTIVE_PHASES:
            raise reject(409, "trainer_busy", "Bitte das aktuelle Training zuerst beenden.")
        try:
            return {"devices": await request.app.state.trainer_discovery.scan(choice.mode)}
        except TrainerSelectionError as error:
            raise reject(409, "trainer_scan_failed", str(error)) from None


@router.post("/check")
async def check(request: Request, choice: CheckRequest) -> dict:
    """Werkzeuge → Trainer prüfen: read-only, about 15 s, then disconnected."""
    sessions = request.app.state.training_sessions
    async with sessions.selection_lock():
        current = sessions.current
        if current and current.snapshot().state in ACTIVE_PHASES:
            raise reject(409, "trainer_busy", "Bitte das aktuelle Training zuerst beenden.")
        try:
            return await request.app.state.trainer_discovery.check(choice.id)
        except (TrainerSelectionError, TrainerCheckError) as error:
            raise reject(409, "trainer_check_failed", str(error)) from None


@router.post("/interaction", status_code=204)
async def interaction(request: Request, entry: TrainerInteraction) -> None:
    request.app.state.diagnostic_trace.record("interaction", action=entry.action, mode=entry.mode)


@router.get("/diagnostics")
async def diagnostics(request: Request, download: bool = False) -> JSONResponse:
    engine = request.app.state.training_sessions.current
    data = {
        "format": "routeride-trainer-diagnostics", "version": 1,
        "created_at": datetime.now(UTC).isoformat(),
        "bluetooth_enabled": request.app.state.trainer_discovery.bluetooth_enabled,
        "trainer": engine.diagnostics() if engine is not None else None,
        "trainer_check": request.app.state.trainer_discovery.last_check,
        "trace": request.app.state.diagnostic_trace.snapshot(),
    }
    headers = {"Content-Disposition": 'attachment; filename="routeride-diagnose.json"'} \
        if download else {}
    return JSONResponse(data, headers=headers)
