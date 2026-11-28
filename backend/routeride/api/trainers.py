"""Explicit controller-only discovery. GET never accesses OS Bluetooth."""

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict

from routeride.api.gpx_upload import reject
from routeride.application.trainers import TrainerSelectionError
from routeride.domain.training import ACTIVE_PHASES

router = APIRouter(prefix="/api/v1/trainers", tags=["Trainer"])


class ScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["ble", "ble_test"]


@router.get("")
async def status(request: Request) -> dict[str, bool]:
    return {"bluetooth_enabled": request.app.state.trainer_discovery.bluetooth_enabled}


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
