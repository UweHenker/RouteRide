"""Restore excludes all data responses; ordinary reads remain concurrent."""

import asyncio
import json
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from starlette.types import ASGIApp, Message, Receive, Scope, Send

# #242: only POST /api/v1/sessions/{id}/actions can carry the Stop action.
SESSION_ACTION_PATH = re.compile(r"/api/v1/sessions/[^/]+/actions")


async def _is_stop_request(scope: Scope, receive: Receive) -> tuple[bool, Receive]:
    """Reads the small JSON body of a session action once and replays it to the app."""
    if scope["method"] != "POST" or SESSION_ACTION_PATH.fullmatch(scope["path"]) is None:
        return False, receive
    messages: list[Message] = []
    body = b""
    more = True
    while more:
        message = await receive()
        messages.append(message)
        if message["type"] != "http.request":
            break
        body += message.get("body", b"")
        more = message.get("more_body", False)
    pending = list(messages)

    async def replay() -> Message:
        if pending:
            return pending.pop(0)
        return await receive()

    try:
        parsed = json.loads(body)
    except ValueError:
        # Not a valid action body: the normal write path rejects it with 422.
        return False, replay
    return isinstance(parsed, dict) and parsed.get("action") == "stop", replay


class DataGate:
    def __init__(self) -> None:
        self.condition = asyncio.Condition()
        self.readers = 0
        self.writer = False
        self.waiting_writers = 0

    @asynccontextmanager
    async def hold(self, *, exclusive: bool = False) -> AsyncIterator[None]:
        async with self.condition:
            if exclusive:
                self.waiting_writers += 1
                try:
                    await self.condition.wait_for(lambda: not self.writer and self.readers == 0)
                    self.writer = True
                finally:
                    self.waiting_writers -= 1
                    self.condition.notify_all()
            else:
                await self.condition.wait_for(lambda: not self.writer and not self.waiting_writers)
                self.readers += 1
        try:
            yield
        finally:
            async with self.condition:
                if exclusive:
                    self.writer = False
                else:
                    self.readers -= 1
                self.condition.notify_all()


class DataMutationGuard:
    def __init__(self, app: ASGIApp, lock: asyncio.Lock) -> None:
        self.app, self.lock = app, lock
        self.gate = DataGate()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope["path"]
        protected = (
            scope["type"] == "http"
            and path.startswith("/api/v1/")
            and path != "/api/v1/health"
        )
        if not protected:
            await self.app(scope, receive, send)
            return
        if path.startswith("/api/v1/test-guide/"):
            # Filesystem evidence must not hold up Stop/Pause or trainer commands.
            async with self.gate.hold():
                await self.app(scope, receive, send)
        elif scope["method"] not in {"GET", "HEAD", "OPTIONS"}:
            stop, receive = await _is_stop_request(scope, receive)
            if stop:
                # #242, ADR 0016: Stop does not queue behind a pending write (e.g. a trainer scan).
                # The shared gate still excludes a running restore; the engine stays the only
                # writer.
                async with self.gate.hold():
                    await self.app(scope, receive, send)
            else:
                async with self.lock:
                    async with self.gate.hold(exclusive=path == "/api/v1/backups/restore"):
                        await self.app(scope, receive, send)
        else:
            # Includes the complete streaming response; no mixed pre/post-restore CSV.
            async with self.gate.hold():
                await self.app(scope, receive, send)
