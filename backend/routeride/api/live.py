"""Read-only latest-state stream; no command channel or telemetry consumer."""

import asyncio
from contextlib import suppress
from urllib.parse import urlsplit

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from routeride.api.sessions import response

router = APIRouter()
FRAME_INTERVAL_S = 1.0
SEND_TIMEOUT_S = 3.0
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def local_origin(origin: str | None) -> bool:
    if not origin:
        return False
    try:
        url = urlsplit(origin)
        return (
            url.scheme in {"http", "https"}
            and url.hostname in LOCAL_HOSTS
            and not url.username
            and not url.password
            and url.path in {"", "/"}
            and not url.query
            and not url.fragment
        )
    except ValueError:
        return False


@router.websocket("/api/v1/live")
async def live(websocket: WebSocket) -> None:
    access = getattr(websocket.app.state, "access", None)
    origin = websocket.headers.get("origin")
    permitted = (
        origin == access.config.origin if access and access.config.enabled else local_origin(origin)
    )
    if not permitted:
        await websocket.close(code=1008)
        return
    await websocket.accept()
    incoming = asyncio.create_task(websocket.receive())
    sequence = 0
    try:
        while True:
            if access and access.config.enabled and access.session(websocket.scope) is None:
                await websocket.close(code=1008, reason="Authentication expired")
                break
            engine = websocket.app.state.training_sessions.current
            sequence += 1
            frame = {
                "version": 1,
                "type": "session",
                "sequence": sequence,
                "session": response(engine.snapshot()).model_dump(mode="json") if engine else None,
            }
            await asyncio.wait_for(websocket.send_json(frame), timeout=SEND_TIMEOUT_S)
            done, _ = await asyncio.wait({incoming}, timeout=FRAME_INTERVAL_S)
            if done:
                message = incoming.result()
                if message["type"] != "websocket.disconnect":
                    await asyncio.wait_for(
                        websocket.close(code=1008, reason="Read-only stream"),
                        SEND_TIMEOUT_S,
                    )
                break
    except (WebSocketDisconnect, OSError, TimeoutError):
        with suppress(WebSocketDisconnect, OSError, RuntimeError, TimeoutError):
            await asyncio.wait_for(websocket.close(code=1013), SEND_TIMEOUT_S)
    finally:
        incoming.cancel()
        with suppress(asyncio.CancelledError, WebSocketDisconnect):
            await incoming
