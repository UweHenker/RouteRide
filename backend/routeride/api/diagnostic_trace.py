"""Track training API actions without inspecting URLs with IDs, payloads, or connection data."""

import asyncio
import re

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from routeride.diagnostic_trace import DiagnosticTrace, active_trace

MUTATIONS = re.compile(
    r"/api/v1/(trainers/(?:scan|test/[^/]+)|routes(?:/[^/]+)?|"
    r"sessions(?:/from-route|/[^/]+/(?:actions|gear|gearbox|load-mode|mock-inputs|simulation-speed|save))?|"
    r"application/exit)"
)
READS = re.compile(r"/api/v1/(routes/[^/]+|trainers/diagnostics)")


class DiagnosticTraceMiddleware:
    def __init__(self, app: ASGIApp, trace: DiagnosticTrace) -> None:
        self.app, self.trace = app, trace

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        method, path = scope["method"], scope["path"]
        rule = READS if method == "GET" else MUTATIONS
        if not rule.fullmatch(path):
            await self.app(scope, receive, send)
            return
        parts = path.split("/")[3:]
        if len(parts) == 3:
            parts[1] = ":id"
        elif len(parts) == 2 and parts[0] == "routes" and parts[1] != "saved":
            parts[1] = ":id"
        action = "/".join(parts)
        token = active_trace.set(self.trace)
        self.trace.record("request", method=method, action=action)

        async def traced_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                self.trace.record(
                    "response", method=method, action=action, status=message["status"]
                )
            await send(message)

        try:
            await self.app(scope, receive, traced_send)
        except asyncio.CancelledError:
            self.trace.record("request_cancelled", method=method, action=action)
            raise
        except Exception:
            self.trace.record("request_error", method=method, action=action)
            raise
        finally:
            active_trace.reset(token)
