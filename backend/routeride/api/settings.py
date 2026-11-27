"""Persist future-session settings, never mutate an already prepared session."""

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, StrictFloat, StrictInt, model_validator

from routeride.api.gpx_upload import reject
from routeride.api.sessions import SessionRoute
from routeride.domain.settings import SettingsConflict, TrainingSettings

router = APIRouter(
    prefix="/api/v1/settings", tags=["Trainingseinstellungen"], route_class=SessionRoute
)


class SettingsValues(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    rider_mass_kg: StrictFloat
    bike_mass_kg: StrictFloat
    crr: StrictFloat
    grade_factor: StrictFloat

    @model_validator(mode="after")
    def valid_settings(self) -> "SettingsValues":
        TrainingSettings(self.rider_mass_kg, self.bike_mass_kg, self.crr, self.grade_factor)
        return self


class SettingsResponse(SettingsValues):
    total_mass_kg: float
    revision: int


class SettingsUpdate(SettingsValues):
    expected_revision: StrictInt = Field(ge=0, lt=2**53 - 1)


@router.get("", response_model=SettingsResponse)
async def get_settings(request: Request) -> SettingsResponse:
    return SettingsResponse.model_validate(await request.app.state.settings.get())


@router.put("", response_model=SettingsResponse)
async def save_settings(request: Request, settings: SettingsUpdate) -> SettingsResponse:
    values = TrainingSettings(
        settings.rider_mass_kg, settings.bike_mass_kg, settings.crr, settings.grade_factor
    )
    try:
        saved = await request.app.state.settings.save(values, settings.expected_revision)
        return SettingsResponse.model_validate(saved)
    except SettingsConflict:
        raise reject(
            409, "settings_conflict", "Einstellungen wurden geändert. Bitte neu laden."
        ) from None
