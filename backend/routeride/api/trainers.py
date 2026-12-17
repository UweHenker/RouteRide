"""Explicit controller-only discovery. GET never accesses OS Bluetooth."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from routeride.api.access import require_controller
from routeride.api.gpx_upload import reject
from routeride.application.trainers import TrainerSelectionError
from routeride.application.training import SessionConflict
from routeride.diagnostic_trace import trace_event
from routeride.domain.training import ACTIVE_PHASES

router = APIRouter(prefix="/api/v1/trainers", tags=["Trainer"])


class ScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["ble", "ble_test", "ble_simulation", "ble_gear"]


class TrainerInteraction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal[
        "import_opened", "import_closed", "manual_selected", "quick_selected",
        "trainer_selected", "retry_clicked", "diagnostics_opened",
    ]
    mode: Literal["mock", "ble", "ble_test", "ble_simulation", "ble_gear"] | None = None


class TestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["start", "stop", "start_100w"]
    confirmed: Literal[True]
    test_id: UUID | None = None
    version: str = Field(default="Entwicklung", pattern=r"^(Entwicklung|\d+\.\d+\.\d+)$")

    @field_validator("confirmed", mode="before")
    @classmethod
    def explicit_confirmation(cls, value: object) -> object:
        if value is not True:
            raise ValueError("Explizite Bestätigung erforderlich.")
        return value


@router.get("/test/{session_id}")
async def test_status(request: Request, session_id: str) -> dict[str, object]:
    try:
        return request.app.state.training_sessions.get(session_id).commissioning_status()
    except KeyError:
        raise reject(404, "session_not_found", "Training wurde ersetzt. Neu vorbereiten.") from None


@router.post("/test/{session_id}")
async def test_action(request: Request, session_id: str, choice: TestRequest) -> dict[str, object]:
    trace_event("first_ride_action", action=choice.action)
    sessions = request.app.state.training_sessions
    test_id = str(choice.test_id) if choice.test_id else None
    try:
        if choice.action == "stop":
            async with require_controller(request, serialize=False):
                return await sessions.get(session_id).commissioning_action("stop", test_id)
        if choice.action == "start_100w":
            async with require_controller(request, serialize=False):
                engine = sessions.get(session_id)
                if not engine.commissioning_status()["can_start_100w"]:
                    raise SessionConflict(
                        "Virtuelle Schaltung vorbereiten; frisch mit 70–110 U/min treten."
                    )
                saved = await request.app.state.test_guide.start(choice.version)
                if saved["error"]:
                    raise SessionConflict("Testaufzeichnung nicht verfügbar. Speicher prüfen.")
        async with require_controller(request), sessions.selection_lock():
            return await sessions.get(session_id).commissioning_action(choice.action, test_id)
    except KeyError:
        raise reject(
            404, "session_not_found", "Training wurde ersetzt. Neu vorbereiten."
        ) from None
    except SessionConflict as error:
        raise reject(409, "test_unavailable", str(error)) from None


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
        "trace": request.app.state.diagnostic_trace.snapshot(),
    }
    headers = {"Content-Disposition": 'attachment; filename="routeride-diagnose.json"'} \
        if download else {}
    return JSONResponse(data, headers=headers)
