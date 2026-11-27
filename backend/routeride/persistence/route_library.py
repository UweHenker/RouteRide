"""Transactional SQLite route storage. Each operation owns its connection."""

import os
import sqlite3
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from routeride.adapters.gpx_import import MAX_GPX_BYTES
from routeride.domain.library import (
    LibrarySchemaError,
    RouteCorrupt,
    RouteMetadata,
    RouteNotFound,
    RouteRecord,
    SavedRoute,
)
from routeride.persistence.database import SQLiteDatabase
from routeride.persistence.history import HISTORY_SCHEMA

SCHEMA_VERSION = 4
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


class SQLiteRouteRepository(SQLiteDatabase):
    def __init__(self, path: Path) -> None:
        super().__init__(path)
        self._migrate()

    def _migrate(self) -> None:
        with self.transaction() as connection:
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
                version = 2
            if version == 2:
                connection.execute("""CREATE TABLE training_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    rider_mass_kg REAL NOT NULL CHECK (rider_mass_kg BETWEEN 20 AND 400),
                    bike_mass_kg REAL NOT NULL CHECK (bike_mass_kg BETWEEN 1 AND 100),
                    crr REAL NOT NULL CHECK (crr BETWEEN 0 AND 0.02),
                    grade_factor REAL NOT NULL CHECK (grade_factor BETWEEN 0 AND 2),
                    revision INTEGER NOT NULL CHECK (revision >= 0)
                )""")
                connection.execute("INSERT INTO training_settings VALUES (1, 75, 10, 0.004, 1, 0)")
                connection.execute("PRAGMA user_version = 3")
                version = 3
            if version == 3:
                for statement in HISTORY_SCHEMA:
                    connection.execute(statement)
                connection.execute("PRAGMA user_version = 4")

    @staticmethod
    def _summary(row: sqlite3.Row) -> SavedRoute:
        fields = {key: row[key] for key in SavedRoute.__dataclass_fields__}
        fields["ascent_complete"] = bool(fields["ascent_complete"])
        return SavedRoute(**fields)

    def save(self, payload: bytes, metadata: RouteMetadata) -> tuple[SavedRoute, bool]:
        if not 0 < len(payload) <= MAX_GPX_BYTES:
            raise ValueError("GPX payload outside storage limit")
        digest = sha256(payload).hexdigest()
        with self.transaction() as connection:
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
        with self.connection() as connection:
            rows = connection.execute(
                """SELECT id, name, track_count, segment_count, point_count,
                distance_m, ascent_m, ascent_complete, created_at, byte_size FROM routes
                ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?""",
                (limit + 1, offset),
            ).fetchall()
            return tuple(self._summary(row) for row in rows[:limit]), len(rows) > limit

    def get(self, route_id: str) -> RouteRecord:
        with self.connection() as connection:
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
        with self.transaction() as connection:
            cursor = connection.execute("DELETE FROM routes WHERE id = ?", (route_id,))
            if cursor.rowcount != 1:
                raise RouteNotFound(route_id)
