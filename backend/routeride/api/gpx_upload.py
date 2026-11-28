"""Shared bounded GPX/FIT upload reader for import and training preparation."""

from fastapi import HTTPException, Request

from routeride.adapters.gpx_import import MAX_GPX_BYTES


def reject(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code, "message": message})


async def read_gpx_upload(request: Request, *, max_bytes: int = MAX_GPX_BYTES) -> bytes:
    if request.headers.get("content-encoding", "identity").lower() != "identity":
        raise reject(
            415, "unsupported_encoding", "Bitte eine unkomprimierte GPX-/FIT-Datei hochladen."
        )
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if media_type not in {
        "application/gpx+xml",
        "application/xml",
        "text/xml",
        "application/octet-stream",
        "application/fit",
        "application/vnd.ant.fit",
    }:
        raise reject(415, "unsupported_media_type", "Erwartet wird eine GPX-/FIT-Datei.")
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            declared_size = int(content_length)
            if declared_size < 0:
                raise ValueError
        except ValueError as error:
            raise reject(400, "invalid_length", "Ungültige Dateigröße.") from error
        if declared_size > max_bytes:
            raise reject(
                413, "file_too_large", "Die Streckendatei darf höchstens 20 MiB groß sein."
            )
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > max_bytes:
            raise reject(
                413, "file_too_large", "Die Streckendatei darf höchstens 20 MiB groß sein."
            )
        payload.extend(chunk)
    return bytes(payload)
