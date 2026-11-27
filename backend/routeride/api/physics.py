"""Stateless physics example; never creates a training session or trainer command."""

from collections.abc import Callable, Coroutine
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field

from routeride.domain.physics import (
    MAX_DURATION_S,
    MAX_GRADE_PCT,
    MAX_POWER_W,
    MotionState,
    PhysicsParameters,
    advance,
)


class PreviewRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def safe_handler(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError as error:
                # Do not serialize offending NaN/Infinity values from validation errors.
                raise HTTPException(
                    status_code=422,
                    detail={
                        "code": "invalid_physics_input",
                        "message": (
                            "Bitte gültige Zahlen innerhalb der angegebenen Grenzen eingeben."
                        ),
                    },
                ) from error

        return safe_handler


router = APIRouter(prefix="/api/v1/physics", tags=["Fahrphysik"], route_class=PreviewRoute)


class PhysicsPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)

    power_w: float | None = Field(default=None, ge=0, le=MAX_POWER_W)
    grade_pct: float | None = Field(default=None, ge=-MAX_GRADE_PCT, le=MAX_GRADE_PCT)
    duration_s: float = Field(default=10, gt=0, le=MAX_DURATION_S)
    initial_speed_mps: float = Field(default=0, ge=0, le=100)
    total_mass_kg: float = Field(default=85, ge=20, le=500)
    wind_mps: float = Field(default=0, ge=-50, le=50)


class PhysicsPreviewResponse(BaseModel):
    speed_mps: float
    distance_m: float
    integrated_s: float
    blocked_reason: Literal["missing_power", "missing_grade"] | None


@router.post("/preview", response_model=PhysicsPreviewResponse)
def preview(request: PhysicsPreviewRequest) -> PhysicsPreviewResponse:
    result = advance(
        MotionState(request.initial_speed_mps),
        request.duration_s,
        request.power_w,
        request.grade_pct,
        PhysicsParameters(total_mass_kg=request.total_mass_kg, wind_mps=request.wind_mps),
    )
    return PhysicsPreviewResponse(
        speed_mps=result.state.speed_mps,
        distance_m=result.state.distance_m,
        integrated_s=result.integrated_s,
        blocked_reason=result.blocked_reason,
    )
