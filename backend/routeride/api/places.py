"""Place names along a route for the place-name signs (#194, ADR 0050). Read-only, GET only:
a slow place service must never hold the lock that Stop, Pause and trainer commands share.

`POST /places/events` (#219, ADR 0053) writes what the frontend did with the place data into
the local log file: data loaded or failed, sign shown or missed. It touches neither session nor
engine."""

from typing import Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from routeride.application.places import InvalidPlaceArea, PlaceArea, PlaceServiceUnavailable
from routeride.diagnostic_trace import TraceValue

router = APIRouter(prefix="/api/v1", tags=["Ortsschilder"])

# Bounds of the untrusted client report (#219). Route positions are metres along the route,
# never coordinates; names of places are not logged.
MAX_ROUTE_M = 10_000_000
MAX_PLACES = 50_000
MAX_LOGGED_ENTRIES = 200
MAX_MESSAGE_LENGTH = 300
RouteMetres = Field(default=None, ge=0, le=MAX_ROUTE_M)


class PlaceSignEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event: Literal["data", "data_failed", "shown", "missed"]
    # Place-name signs (#219) or road signposts (ADR 0055); each has its own log events.
    kind: Literal["place", "signpost"] = "place"
    places: int | None = Field(default=None, ge=0, le=MAX_PLACES)
    entries: int | None = Field(default=None, ge=0, le=MAX_PLACES)
    entries_m: list[int] | None = Field(default=None, max_length=MAX_LOGGED_ENTRIES)
    country: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    position_m: int | None = RouteMetres
    entry_m: int | None = RouteMetres
    from_m: int | None = RouteMetres
    reason: Literal["jump", "stale", "data_late"] | None = None
    message: str | None = Field(default=None, max_length=MAX_MESSAGE_LENGTH)

    @model_validator(mode="after")
    def complete(self) -> "PlaceSignEvent":
        required = {
            "data": ("places", "entries", "entries_m"),
            "data_failed": ("message",),
            "shown": ("entry_m", "position_m"),
            "missed": ("entry_m", "position_m", "reason"),
        }[self.event]
        missing = [name for name in required if getattr(self, name) is None]
        if missing:
            raise ValueError(f"Für {self.event} fehlt: {', '.join(missing)}")
        positions = self.entries_m or []
        if any(not 0 <= value <= MAX_ROUTE_M for value in positions):
            raise ValueError("Streckenposition außerhalb des gültigen Bereichs")
        return self

    def details(self) -> dict[str, TraceValue]:
        values = self.model_dump(exclude={"event", "kind", "entries_m"}, exclude_none=True)
        if self.entries_m is not None:
            # Trace values are scalars: the entry positions become one comma-separated field.
            values["entries_m"] = ",".join(str(value) for value in self.entries_m)
        return values


@router.get("/places")
async def places(request: Request, boxes: str = Query(max_length=12_000),
                 centre: str = Query(max_length=20)) -> Response:
    try:
        area = PlaceArea.parse(boxes, centre)
    except InvalidPlaceArea as error:
        return JSONResponse(status_code=422, content={
            "detail": {"code": "invalid_place_area", "message": str(error)}})
    try:
        body = await request.app.state.places.lookup(area)
    except PlaceServiceUnavailable as error:
        return JSONResponse(status_code=503, content={"detail": {
            "code": "place_service_unavailable",
            "message": f"Ortsdienst nicht erreichbar ({error}).",
        }})
    return Response(content=body, media_type="application/json")


@router.get("/signposts")
async def signposts(request: Request, boxes: str = Query(max_length=12_000),
                    centre: str = Query(max_length=20)) -> Response:
    """Roads with destination tags along the route for road signposts (ADR 0055). GET only."""
    try:
        area = PlaceArea.parse(boxes, centre)
    except InvalidPlaceArea as error:
        return JSONResponse(status_code=422, content={
            "detail": {"code": "invalid_place_area", "message": str(error)}})
    try:
        body = await request.app.state.places.lookup(area, "signposts")
    except PlaceServiceUnavailable as error:
        return JSONResponse(status_code=503, content={"detail": {
            "code": "place_service_unavailable",
            "message": f"Kartendienst nicht erreichbar ({error}).",
        }})
    return Response(content=body, media_type="application/json")


@router.post("/places/events", status_code=204)
async def place_sign_event(request: Request, report: PlaceSignEvent) -> Response:
    prefix = "place_sign" if report.kind == "place" else "signpost"
    request.app.state.diagnostic_trace.record(f"{prefix}_{report.event}", **report.details())
    return Response(status_code=204)
