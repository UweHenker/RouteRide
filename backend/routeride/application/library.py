"""App-owned library operations; no trainer calls within database transactions."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from routeride.application.training import SessionManager
from routeride.domain.library import (
    RouteInUse,
    RouteMetadata,
    RouteRecord,
    RouteRepository,
    SavedRoute,
)
from routeride.domain.training import ACTIVE_PHASES


class RouteLibrary:
    def __init__(self, repository: RouteRepository) -> None:
        self.repository = repository
        self._lock = asyncio.Lock()

    async def save(self, payload: bytes, metadata: RouteMetadata) -> tuple[SavedRoute, bool]:
        async with self._lock:
            return await asyncio.to_thread(self.repository.save, payload, metadata)

    async def list(self, limit: int, offset: int) -> tuple[tuple[SavedRoute, ...], bool]:
        return await asyncio.to_thread(self.repository.list, limit, offset)

    async def get(self, route_id: str) -> RouteRecord:
        return await asyncio.to_thread(self.repository.get, route_id)

    async def delete(self, route_id: str, sessions: SessionManager) -> None:
        async with self._lock:
            current = sessions.current
            if (
                current is not None
                and current.route_id == route_id
                and current.snapshot().state in ACTIVE_PHASES
            ):
                raise RouteInUse("A training session uses this route")
            await asyncio.to_thread(self.repository.delete, route_id)

    @asynccontextmanager
    async def for_training(self, route_id: str) -> AsyncIterator[RouteRecord]:
        async with self._lock:
            record = await self.get(route_id)
            # get() has closed its SQLite connection before trainer preparation begins.
            yield record
