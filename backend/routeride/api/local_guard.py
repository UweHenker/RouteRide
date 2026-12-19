"""Pure ASGI guard: RouteRide answers only its own local browser (ADR 0041, formerly ADR 0004)."""

import ipaddress
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from routeride.api.live import LOCAL_HOSTS, local_origin

SECURITY_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"cache-control", b"no-store"),
]


def local_host(host: str) -> bool:
    """The Host header names this machine only: no other name, credentials or path."""
    try:
        parsed = urlsplit("//" + host.lower())
        _ = parsed.port  # raises for a malformed port
    except ValueError:
        return False
    return (
        parsed.hostname in LOCAL_HOSTS
        and not parsed.username
        and not parsed.password
        and not parsed.path
        and not parsed.query
        and not parsed.fragment
    )


class LocalOnlyGuard:
    """Rejects other machines even if the server is bound to a network address by mistake."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        websocket = scope["type"] == "websocket"

        async def deny(code: str, message: str) -> None:
            if websocket:
                await send({"type": "websocket.close", "code": 1008})
                return
            response = JSONResponse(
                {"detail": {"code": code, "message": message}},
                status_code=403,
                headers={"Cache-Control": "no-store"},
            )
            await response(scope, receive, send)

        client = scope.get("client")
        try:
            address = ipaddress.ip_address(client[0]) if client else None
        except ValueError:
            address = None
        if address is None or not address.is_loopback or not local_host(headers.get("host", "")):
            await deny("local_only", "RouteRide ist nur auf diesem PC erreichbar.")
            return
        origin = headers.get("origin")
        if origin and not local_origin(origin):
            await deny("origin_rejected", "Browserherkunft ist nicht erlaubt.")
            return
        if websocket and scope.get("query_string"):
            await deny("invalid_stream", "Ungültige Live-Anfrage.")
            return

        async def secured_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                message = {**message, "headers": [*message.get("headers", []), *SECURITY_HEADERS]}
            await send(message)

        await self.app(scope, receive, secured_send)
