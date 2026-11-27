"""Local route-library records and persistence port; no framework or SQL."""

from dataclasses import dataclass, field
from typing import Protocol


class LibraryUnavailable(RuntimeError):
    pass


class LibrarySchemaError(LibraryUnavailable):
    pass


class RouteNotFound(KeyError):
    pass


class RouteCorrupt(LibraryUnavailable):
    pass


class RouteInUse(ValueError):
    pass


@dataclass(frozen=True)
class RouteMetadata:
    name: str
    track_count: int
    segment_count: int
    point_count: int
    distance_m: float
    ascent_m: float | None
    ascent_complete: bool


@dataclass(frozen=True)
class SavedRoute(RouteMetadata):
    id: str
    created_at: str
    byte_size: int


@dataclass(frozen=True)
class RouteRecord:
    summary: SavedRoute
    payload: bytes = field(repr=False)


class RouteRepository(Protocol):
    def save(self, payload: bytes, metadata: RouteMetadata) -> tuple[SavedRoute, bool]: ...
    def list(self, limit: int, offset: int) -> tuple[tuple[SavedRoute, ...], bool]: ...
    def get(self, route_id: str) -> RouteRecord: ...
    def delete(self, route_id: str) -> None: ...
