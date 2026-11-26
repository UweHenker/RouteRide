"""Endpoints deliberately restricted to the application-owned mock session."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from routeride.application.demo import DemoSession, DemoState
from routeride.domain.trainer import TrainerError

router = APIRouter(prefix="/api/v1/demo", tags=["Mock-Demo"])


class DemoAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["connect", "disconnect", "simulation", "stop", "fault"]
    grade_pct: float | None = Field(default=None, ge=-10, le=10, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_grade(self) -> "DemoAction":
        if (self.action == "simulation") != (self.grade_pct is not None):
            raise ValueError("grade_pct is required only for simulation")
        return self


def session(request: Request) -> DemoSession:
    return request.app.state.demo_session


@router.get("", response_model=DemoState)
async def state(request: Request) -> DemoState:
    return session(request).snapshot()


@router.post("/actions", response_model=DemoState)
async def action(command: DemoAction, request: Request) -> DemoState:
    try:
        return await session(request).action(command.action, command.grade_pct)
    except (TrainerError, ValueError) as error:
        raise HTTPException(
            status_code=409, detail={"code": "demo_action_rejected", "message": str(error)}
        ) from error
