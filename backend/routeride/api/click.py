"""Zwift Click (ADR 0022). GET never touches Bluetooth; connect only on explicit POST."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from routeride.api.gpx_upload import reject
from routeride.application.click import ClickService, ClickSnapshot, ClickStatus, ClickUnavailable

router = APIRouter(prefix="/api/v1/click", tags=["Zwift Click"])

MESSAGES = {
    "bluetooth_disabled": "Bluetooth ist in dieser RouteRide-Installation nicht aktiviert.",
    "already_connected": "Zwift Click ist bereits verbunden oder wird gerade verbunden.",
    "not_found": "Kein Zwift Click gefunden. Eine Taste am Click drücken und erneut verbinden.",
    "connect_failed": "Zwift Click konnte nicht verbunden werden. Erneut versuchen.",
    "incompatible": "Zwift Click antwortet nicht auf die Anmeldung und wird nicht unterstützt.",
}


class ClickResponse(BaseModel):
    status: ClickStatus
    parts: int
    battery_pct: int | None
    shifts: int


def service(request: Request) -> ClickService:
    return request.app.state.click


def to_response(snapshot: ClickSnapshot) -> ClickResponse:
    return ClickResponse(
        status=snapshot.status,
        parts=snapshot.parts,
        battery_pct=snapshot.battery_pct,
        shifts=snapshot.shifts,
    )


@router.get("", response_model=ClickResponse)
async def click_status(request: Request) -> ClickResponse:
    return to_response(service(request).snapshot())


@router.post("/connect", response_model=ClickResponse)
async def connect_click(request: Request) -> ClickResponse:
    try:
        return to_response(await service(request).connect())
    except ClickUnavailable as error:
        raise reject(409, f"click_{error.reason}", MESSAGES[error.reason]) from None


@router.post("/disconnect", response_model=ClickResponse)
async def disconnect_click(request: Request) -> ClickResponse:
    return to_response(await service(request).disconnect())
