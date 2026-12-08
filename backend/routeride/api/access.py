"""Explicit login and controller ownership; codes never occur in response bodies."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Request, Response

from routeride.api.gpx_upload import reject
from routeride.application.access import COOKIE_NAME, AccessManager

router = APIRouter(prefix="/api/v1/access", tags=["Browserzugriff"])
MAX_LOGIN_BYTES = 2048
CONTROLLER_REQUIRED = "Dieser Browser ist nur lesend. Bitte Steuerung übernehmen."


def access(request: Request) -> AccessManager:
    return request.app.state.access


@asynccontextmanager
async def require_controller(request: Request, *, serialize: bool = True) -> AsyncIterator[None]:
    """Authorize a validated command on an action route after the ASGI CSRF guard."""
    manager = access(request)
    if not manager.config.enabled:
        yield
    elif serialize:
        async with manager.lock:
            if not manager.controls(manager.session(request.scope)):
                raise reject(409, "controller_required", CONTROLLER_REQUIRED)
            yield
    else:
        # A test stop may interrupt its controller's own in-flight start.
        if not manager.controls(manager.session(request.scope)):
            raise reject(409, "controller_required", CONTROLLER_REQUIRED)
        yield


@router.get("")
async def status(request: Request) -> dict[str, object]:
    manager = access(request)
    return manager.status(manager.session(request.scope))


@router.post("/login")
async def login(request: Request, response: Response) -> dict[str, object]:
    manager = access(request)
    if not manager.config.enabled:
        raise reject(409, "local_mode", "Im lokalen Modus ist keine Anmeldung erforderlich.")
    payload = bytearray()
    try:
        async with asyncio.timeout(5):
            async for chunk in request.stream():
                if len(payload) + len(chunk) > MAX_LOGIN_BYTES:
                    raise reject(413, "invalid_login", "Anmeldeanfrage ist zu groß.")
                payload.extend(chunk)
    except TimeoutError:
        raise reject(408, "invalid_login", "Anmeldeanfrage hat zu lange gedauert.") from None
    try:
        data = json.loads(payload)
        if (
            not isinstance(data, dict)
            or set(data) != {"code"}
            or not isinstance(data["code"], str)
            or not 1 <= len(data["code"]) <= 256
        ):
            raise ValueError
        data["code"].encode("utf-8")  # JSON can contain lone surrogate escapes.
    except (ValueError, UnicodeDecodeError):
        raise reject(422, "invalid_login", "Ungültige Anmeldeanfrage.") from None
    async with manager.lock:
        try:
            authenticated = manager.login(data["code"])
        except OverflowError:
            raise reject(
                429, "access_limit", "Zu viele Anmeldungen. Bitte später erneut versuchen."
            ) from None
        if authenticated is None:
            raise reject(401, "login_failed", "Zugangscode ist ungültig.")
        token, session = authenticated
        previous = manager.session(request.scope)
        if previous:
            manager.logout(previous)
        response.set_cookie(
            COOKIE_NAME,
            token,
            secure=True,
            httponly=True,
            samesite="strict",
            path="/",
            max_age=int(manager.session_ttl_s),
        )
        return manager.status(session)


@router.post("/control")
async def acquire(request: Request) -> dict[str, object]:
    manager = access(request)
    async with manager.lock:
        session = manager.session(request.scope)
        if session is None or not manager.acquire(session):
            raise reject(
                409, "controller_busy", "Ein anderer Browser steuert bereits das Training."
            )
        return manager.status(session)


@router.post("/control/renew")
async def renew(request: Request) -> dict[str, object]:
    manager = access(request)
    async with manager.lock:
        session = manager.session(request.scope)
        if session is None or not manager.renew(session):
            raise reject(
                409,
                "controller_required",
                "Steuerberechtigung abgelaufen. Bitte ausdrücklich übernehmen.",
            )
        return manager.status(session)


@router.post("/control/release")
async def release(request: Request) -> dict[str, object]:
    manager = access(request)
    async with manager.lock:
        session = manager.session(request.scope)
        if session:
            manager.release(session)
        return manager.status(session)


@router.post("/logout")
async def logout(request: Request, response: Response) -> dict[str, object]:
    manager = access(request)
    async with manager.lock:
        session = manager.session(request.scope)
        if session:
            manager.logout(session)
        response.delete_cookie(COOKIE_NAME, secure=True, httponly=True, samesite="strict", path="/")
        return manager.status(None)
