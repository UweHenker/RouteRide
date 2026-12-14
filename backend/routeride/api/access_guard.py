"""Pure ASGI guard for HTTP, static delivery and WebSocket handshakes."""

import ipaddress
import re
import secrets
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from routeride.api.access import CONTROLLER_REQUIRED
from routeride.api.live import local_origin
from routeride.application.access import AccessManager

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
PUBLIC_API = {"/api/v1/health", "/api/v1/access", "/api/v1/access/login"}
ACTION_ROUTE = re.compile(r"/api/v1/(?:sessions/[^/]+/actions|trainers/test/[^/]+)")


class AccessGuard:
    def __init__(self, app: ASGIApp, access: AccessManager) -> None:
        self.app = app
        self.access = access

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        websocket = scope["type"] == "websocket"
        lan = self.access.config.enabled

        async def deny(status: int, code: str, message: str) -> None:
            if websocket:
                await send({"type": "websocket.close", "code": 1008})
            else:
                response = JSONResponse(
                    {"detail": {"code": code, "message": message}},
                    status_code=status,
                    headers={"Cache-Control": "no-store"},
                )
                await response(scope, receive, send)

        host = headers.get("host", "").lower()
        origin = headers.get("origin")
        client = scope.get("client")
        try:
            address = ipaddress.ip_address(client[0]) if client else None
        except ValueError:
            address = None
        try:
            parsed_host = urlsplit("//" + host)
            local_host = (
                parsed_host.hostname in {"localhost", "127.0.0.1", "::1"}
                and not parsed_host.username
                and not parsed_host.password
                and not parsed_host.path
                and not parsed_host.query
                and not parsed_host.fragment
            )
            _ = parsed_host.port
        except ValueError:
            local_host = False
        if lan:
            expected = urlsplit(self.access.config.origin or "")
            if scope["scheme"] not in {"https", "wss"} or host != expected.netloc:
                await deny(
                    403,
                    "secure_origin_required",
                    "Nur die konfigurierte HTTPS-Adresse ist erlaubt.",
                )
                return
        elif address is None or not address.is_loopback or not local_host:
            await deny(403, "local_only", "LAN-Zugriff ist nicht aktiviert.")
            return

        unsafe = not websocket and scope["method"] not in SAFE_METHODS
        if origin and not (origin == self.access.config.origin if lan else local_origin(origin)):
            await deny(403, "origin_rejected", "Browserherkunft ist nicht erlaubt.")
            return
        if lan and (unsafe or websocket) and origin != self.access.config.origin:
            await deny(403, "origin_rejected", "Browserherkunft ist nicht erlaubt.")
            return
        session = self.access.session(scope) if lan else None
        protected = scope["path"].startswith("/api/") and scope["path"] not in PUBLIC_API
        protected = protected or scope["path"] in {"/docs", "/openapi.json", "/redoc"}
        if lan and (protected or websocket) and session is None:
            await deny(401, "authentication_required", "Bitte am RouteRide-Server anmelden.")
            return
        if lan and unsafe and scope["path"] != "/api/v1/access/login":
            if session is None or not secrets.compare_digest(
                headers.get("x-routeride-csrf", "").encode(), session.csrf.encode()
            ):
                await deny(403, "csrf_rejected", "Anfrage konnte nicht bestätigt werden.")
                return
        if websocket and scope.get("query_string"):
            await deny(403, "invalid_stream", "Ungültige Live-Anfrage.")
            return

        async def secured_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                extra = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"cache-control", b"no-store"),
                ]
                if lan:
                    stream_origin = (self.access.config.origin or "").replace(
                        "https://", "wss://", 1
                    )
                    extra.append(
                        (
                            b"content-security-policy",
                            (
                                b"default-src 'self'; script-src 'self'; "
                                b"style-src 'self' 'unsafe-inline'; "
                                b"img-src 'self' data: https://tile.openstreetmap.org; "
                                b"connect-src 'self' " + stream_origin.encode() + b"; "
                                b"frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
                            ),
                        )
                    )
                message = {**message, "headers": [*message.get("headers", []), *extra]}
            await send(message)

        action_route = (
            unsafe and scope["method"] == "POST" and (ACTION_ROUTE.fullmatch(scope["path"])
            or scope["path"] in {"/api/v1/test-guide/start", "/api/v1/test-guide/finish",
                                "/api/v1/test-guide/observation", "/api/v1/test-guide/waypoint"})
        )
        if (lan and unsafe and protected and not action_route
                and not scope["path"].startswith("/api/v1/access/")):
            async with self.access.lock:
                # Hold ownership through the entire command, including awaited trainer I/O.
                if not self.access.controls(session):
                    await deny(
                        409,
                        "controller_required",
                        CONTROLLER_REQUIRED,
                    )
                    return
                await self.app(scope, receive, secured_send)
        else:
            await self.app(scope, receive, secured_send)
