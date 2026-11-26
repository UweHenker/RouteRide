"""Stateless GPX import with calculated profile; persistence follows separately."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from routeride.adapters.gpx_import import MAX_GPX_BYTES, GPXImportError, parse_gpx
from routeride.api.profile import ProfileResponse, profile_response
from routeride.domain.route_profile import build_profile

router = APIRouter(prefix="/api/v1/routes", tags=["GPX-Import"])


class WarningResponse(BaseModel):
    code: str
    message: str
    count: int


class ImportResponse(BaseModel):
    name: str
    track_count: int
    segment_count: int
    point_count: int
    warnings: list[WarningResponse]
    profile: ProfileResponse
    stored: Literal[False] = False


def reject(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


@router.post("", response_model=ImportResponse)
async def import_route(request: Request) -> ImportResponse:
    if request.headers.get("content-encoding", "identity").lower() != "identity":
        raise reject(415, "unsupported_encoding", "Bitte eine unkomprimierte GPX-Datei hochladen.")
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if media_type not in {
        "application/gpx+xml",
        "application/xml",
        "text/xml",
        "application/octet-stream",
    }:
        raise reject(415, "unsupported_media_type", "Erwartet wird eine GPX-/XML-Datei.")
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            declared_size = int(content_length)
            if declared_size < 0:
                raise ValueError
        except ValueError as error:
            raise reject(400, "invalid_length", "Ungültige Dateigröße.") from error
        if declared_size > MAX_GPX_BYTES:
            raise reject(413, "file_too_large", "Die GPX-Datei darf höchstens 20 MiB groß sein.")
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > MAX_GPX_BYTES:
            raise reject(413, "file_too_large", "Die GPX-Datei darf höchstens 20 MiB groß sein.")
        payload.extend(chunk)
    try:
        return await run_in_threadpool(import_with_profile, bytes(payload))
    except GPXImportError as error:
        status = 413 if error.code == "file_too_large" else 422
        raise reject(status, error.code, str(error)) from error


def import_with_profile(payload: bytes) -> ImportResponse:
    imported = parse_gpx(payload)
    profile = build_profile(imported)
    warnings = [
        WarningResponse(code=item.code, message=item.message, count=item.count)
        for item in imported.warnings
    ]
    if profile.duplicate_points:
        warnings.append(
            WarningResponse(
                code="duplicate_positions",
                count=profile.duplicate_points,
                message=(
                    "Doppelte Positionen im Profil zusammengefasst; "
                    "widersprüchliche Höhen bleiben unbekannt."
                ),
            )
        )
    return ImportResponse(
        name=imported.name[:200],
        track_count=len(imported.tracks),
        segment_count=imported.segment_count,
        point_count=imported.point_count,
        warnings=warnings,
        profile=profile_response(profile),
    )
