"""Transactional SQLite route storage. Each operation owns its connection."""

import os
import sqlite3
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from routeride.adapters.gpx_import import MAX_GPX_BYTES
from routeride.domain.library import (
    LibrarySchemaError,
    LibraryUnavailable,
    RouteCorrupt,
    RouteMetadata,
    RouteNotFound,
    RouteRecord,
    SavedRoute,
)

SCHEMA_VERSION = 2
V1_SCHEMA = """CREATE TABLE routes (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    track_count INTEGER NOT NULL,
    segment_count INTEGER NOT NULL,
    point_count INTEGER NOT NULL,
    distance_m REAL NOT NULL,
    ascent_m REAL,
    ascent_complete INTEGER NOT NULL CHECK (ascent_complete IN (0, 1)),
    created_at TEXT NOT NULL,
    source_hash TEXT NOT NULL UNIQUE,
    gpx BLOB NOT NULL CHECK (length(gpx) BETWEEN 1 AND 20971520)
)"""


def default_library_path() -> Path:
    if configured := os.environ.get("ROUTERIDE_DATA_DIR"):
        directory = Path(configured).expanduser()
    elif sys.platform == "win32":
        directory = (
            Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "RouteRide"
        )
    elif sys.platform == "darwin":
        directory = Path.home() / "Library/Application Support/RouteRide"
    else:
        directory = (
            Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "routeride"
        )
    return directory / "routes.sqlite3"


class SQLiteRouteRepository:
    def __init__(self, path: Path) -> None:
        self.path = path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise LibraryUnavailable("Route storage is unavailable") from None
        self._migrate()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = None
        try:
            connection = sqlite3.connect(self.path, timeout=3, isolation_level=None)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            yield connection
        except sqlite3.Error:
            raise LibraryUnavailable("Route storage is unavailable") from None
        finally:
            if connection is not None:
                connection.close()

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise

    def _migrate(self) -> None:
        with self._transaction() as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise LibrarySchemaError("Route library needs a newer RouteRide version")
            if version == 0:
                connection.execute(V1_SCHEMA)
                connection.execute("PRAGMA user_version = 1")
                version = 1
            if version == 1:
                connection.execute(
                    "ALTER TABLE routes ADD COLUMN byte_size INTEGER NOT NULL DEFAULT 0"
                )
                connection.execute("UPDATE routes SET byte_size = length(gpx)")
                connection.execute(
                    "CREATE INDEX routes_created ON routes(created_at DESC, id DESC)"
                )
                connection.execute("PRAGMA user_version = 2")

    @staticmethod
    def _summary(row: sqlite3.Row) -> SavedRoute:
        fields = {key: row[key] for key in SavedRoute.__dataclass_fields__}
        fields["ascent_complete"] = bool(fields["ascent_complete"])
        return SavedRoute(**fields)

    def save(self, payload: bytes, metadata: RouteMetadata) -> tuple[SavedRoute, bool]:
        if not 0 < len(payload) <= MAX_GPX_BYTES:
            raise ValueError("GPX payload outside storage limit")
        digest = sha256(payload).hexdigest()
        with self._transaction() as connection:
            existing = connection.execute(
                "SELECT * FROM routes WHERE source_hash = ?", (digest,)
            ).fetchone()
            if existing is not None:
                return self._summary(existing), False
            route_id = str(uuid4())
            created = datetime.now(UTC).isoformat()
            data = {
                **asdict(metadata),
                "id": route_id,
                "created_at": created,
                "source_hash": digest,
                "gpx": payload,
                "byte_size": len(payload),
            }
            connection.execute(
                """INSERT INTO routes (
                id, name, track_count, segment_count, point_count, distance_m, ascent_m,
                ascent_complete, created_at, source_hash, gpx, byte_size
                ) VALUES (:id, :name, :track_count, :segment_count, :point_count, :distance_m,
                          :ascent_m, :ascent_complete, :created_at, :source_hash,
                          :gpx, :byte_size)""",
                data,
            )
            row = connection.execute("SELECT * FROM routes WHERE id = ?", (route_id,)).fetchone()
            return self._summary(row), True

    def list(self, limit: int, offset: int) -> tuple[tuple[SavedRoute, ...], bool]:
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError("Invalid library page")
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT id, name, track_count, segment_count, point_count,
                distance_m, ascent_m, ascent_complete, created_at, byte_size FROM routes
                ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?""",
                (limit + 1, offset),
            ).fetchall()
            return tuple(self._summary(row) for row in rows[:limit]), len(rows) > limit

    def get(self, route_id: str) -> RouteRecord:
        with self._connection() as connection:
            row = connection.execute("SELECT * FROM routes WHERE id = ?", (route_id,)).fetchone()
            if row is None:
                raise RouteNotFound(route_id)
            payload = bytes(row["gpx"])
            if (
                not 0 < len(payload) <= MAX_GPX_BYTES
                or len(payload) != row["byte_size"]
                or sha256(payload).hexdigest() != row["source_hash"]
            ):
                raise RouteCorrupt("Saved GPX data is inconsistent")
            return RouteRecord(self._summary(row), payload)

    def delete(self, route_id: str) -> None:
        with self._transaction() as connection:
            cursor = connection.execute("DELETE FROM routes WHERE id = ?", (route_id,))
            if cursor.rowcount != 1:
                raise RouteNotFound(route_id)
