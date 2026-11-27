"""Async I/O boundary for personal settings; no cached mutable training state."""

import asyncio
from typing import Protocol

from routeride.domain.settings import SettingsSnapshot, TrainingSettings


class SettingsRepository(Protocol):
    def get(self) -> SettingsSnapshot: ...
    def save(self, settings: TrainingSettings, expected_revision: int) -> SettingsSnapshot: ...


class SettingsService:
    def __init__(self, repository: SettingsRepository) -> None:
        self.repository = repository

    async def get(self) -> SettingsSnapshot:
        return await asyncio.to_thread(self.repository.get)

    async def save(self, settings: TrainingSettings, revision: int) -> SettingsSnapshot:
        return await asyncio.to_thread(self.repository.save, settings, revision)
