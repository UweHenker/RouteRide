"""Place names along a route for the place-name signs (#194, ADR 0050). Read-only, GET only:
a slow place service must never hold the lock that Stop, Pause and trainer commands share."""

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, Response

from routeride.application.places import InvalidPlaceArea, PlaceArea, PlaceServiceUnavailable

router = APIRouter(prefix="/api/v1", tags=["Ortsschilder"])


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
