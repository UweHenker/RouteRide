"""Restore excludes all data responses; ordinary reads remain concurrent."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from starlette.types import ASGIApp, Receive, Scope, Send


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
            and not path.startswith("/api/v1/access")
        )
        if not protected:
            await self.app(scope, receive, send)
            return
        if path.startswith("/api/v1/test-guide/"):
            # Filesystem evidence must not hold up Stop/Pause or trainer commands.
            async with self.gate.hold():
                await self.app(scope, receive, send)
        elif scope["method"] not in {"GET", "HEAD", "OPTIONS"}:
            async with self.lock:
                async with self.gate.hold(exclusive=path == "/api/v1/backups/restore"):
                    await self.app(scope, receive, send)
        else:
            # Includes the complete streaming response; no mixed pre/post-restore CSV.
            async with self.gate.hold():
                await self.app(scope, receive, send)
