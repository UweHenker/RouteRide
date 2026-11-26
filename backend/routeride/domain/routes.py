"""Immutable GPX import data. Segments never imply connections to each other."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class RoutePoint:
    latitude_deg: float
    longitude_deg: float
    elevation_m: float | None
    recorded_at: datetime | None


@dataclass(frozen=True)
class RouteSegment:
    points: tuple[RoutePoint, ...]


@dataclass(frozen=True)
class RouteTrack:
    name: str | None
    segments: tuple[RouteSegment, ...]


@dataclass(frozen=True)
class ImportWarning:
    code: str
    message: str
    count: int


@dataclass(frozen=True)
class ImportedRoute:
    name: str
    tracks: tuple[RouteTrack, ...]
    warnings: tuple[ImportWarning, ...]

    @property
    def point_count(self) -> int:
        return sum(len(segment.points) for track in self.tracks for segment in track.segments)

    @property
    def segment_count(self) -> int:
        return sum(len(track.segments) for track in self.tracks)
