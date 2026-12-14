"""Explicit guide recording to the trainer computer's own Downloads folder."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from routeride.api.access import require_controller
from routeride.application.test_guide import GUIDE_STEPS, WAYPOINTS_M, test_route_gpx

router = APIRouter(prefix="/api/v1/test-guide", tags=["Geführter Test"])


class StartGuide(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(
        default="Entwicklung", pattern=r"^(Entwicklung|\d+\.\d+\.\d+)$", max_length=32
    )


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    step: int = Field(ge=0, lt=GUIDE_STEPS)
    result: str = Field(pattern=r"^(ok|problem|skipped)$")


@router.get("")
async def status(request: Request) -> dict:
    return request.app.state.test_guide.status()


@router.get("/route")
async def route() -> Response:
    return Response(test_route_gpx(), media_type="application/gpx+xml")


@router.post("/start")
async def start(request: Request, choice: StartGuide) -> dict:
    async with require_controller(request, serialize=False):
        return await request.app.state.test_guide.start(choice.version)


@router.post("/observation")
async def observation(request: Request, choice: Observation) -> dict:
    async with require_controller(request, serialize=False):
        return await request.app.state.test_guide.observe(choice.step, choice.result)


@router.post("/finish")
async def finish(request: Request) -> dict:
    async with require_controller(request, serialize=False):
        return await request.app.state.test_guide.finish()


class WaypointAcknowledgement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: UUID
    index: int = Field(ge=0, lt=len(WAYPOINTS_M))


@router.post("/waypoint")
async def waypoint(request: Request, choice: WaypointAcknowledgement) -> dict:
    async with require_controller(request, serialize=False):
        try:
            return await request.app.state.test_guide.acknowledge_waypoint(
                str(choice.session_id), choice.index
            )
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
