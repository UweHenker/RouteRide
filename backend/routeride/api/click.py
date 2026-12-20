"""Zwift Click (ADR 0022). GET never touches Bluetooth; connect only on explicit POST."""

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from routeride.api.gpx_upload import reject
from routeride.application.click import (
    FULL_PARTS,
    ClickService,
    ClickSnapshot,
    ClickStatus,
    ClickUnavailable,
)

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
    # #169: the UI accepts at most both parts; a larger count is a backend error, not a state.
    parts: int = Field(ge=0, le=FULL_PARTS)
    battery_pct: int | None = Field(default=None, ge=0, le=100)
    shifts: int = Field(ge=0)
    # ADR 0047: periodic restart of the "-" part (0B), off by default.
    minus_refresh: bool


class MinusRefresh(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool


def service(request: Request) -> ClickService:
    return request.app.state.click


def to_response(snapshot: ClickSnapshot) -> ClickResponse:
    return ClickResponse(
        status=snapshot.status,
        parts=snapshot.parts,
        battery_pct=snapshot.battery_pct,
        shifts=snapshot.shifts,
        minus_refresh=snapshot.minus_refresh,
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


@router.put("/minus-refresh", response_model=ClickResponse)
async def set_minus_refresh(request: Request, body: MinusRefresh) -> ClickResponse:
    """Never touches Bluetooth by itself; only the running restart loop does (ADR 0047)."""
    return to_response(await service(request).set_minus_refresh(body.enabled))
