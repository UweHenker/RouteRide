"""Explicit discovery only. GET never accesses OS Bluetooth."""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from routeride.api.gpx_upload import reject
from routeride.application.trainers import TrainerSelectionError
from routeride.domain.training import ACTIVE_PHASES

router = APIRouter(prefix="/api/v1/trainers", tags=["Trainer"])


class ScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["ble", "ble_test", "ble_gear", "wifi_gear"]
    # #256: typed address of the trainer when the search in the WLAN finds nothing.
    address: str | None = Field(default=None, max_length=15)

    @model_validator(mode="after")
    def address_only_for_wifi(self) -> "ScanRequest":
        if self.address is not None and self.mode != "wifi_gear":
            raise ValueError("address is only valid for wifi_gear")
        return self


class TrainerInteraction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal[
        "import_opened", "import_closed", "manual_selected", "quick_selected",
        "trainer_selected", "retry_clicked", "diagnostics_opened", "reconnect_clicked",
    ]
    mode: Literal["mock", "ble", "ble_test", "ble_gear", "wifi_gear"] | None = None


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
            discovery = request.app.state.trainer_discovery
            return {"devices": await discovery.scan(choice.mode, address=choice.address)}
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
