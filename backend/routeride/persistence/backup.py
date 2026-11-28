"""Consistent SQLite snapshots and transactional data-only restore into canonical tables."""

import hashlib
import os
import sqlite3
import tempfile
import time
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

from routeride.persistence.route_library import SCHEMA_VERSION, SQLiteRouteRepository

MAX_BACKUP_BYTES = 256 * 1024 * 1024
TABLES = ("routes", "training_settings", "training_history", "history_samples")
Validator = Callable[[sqlite3.Connection], None]


class BackupInvalid(ValueError):
    pass


class BackupRepository:
    def __init__(self, database: SQLiteRouteRepository) -> None:
        self.database = database
        with tempfile.TemporaryDirectory() as directory:
            canonical = SQLiteRouteRepository(Path(directory) / "canonical.db")
            with canonical.connection() as db:
                self.schema = self._schema(db)
                self.columns = {
                    name: [row[1] for row in db.execute(f"PRAGMA table_info({name})")]
                    for name in TABLES
                }

    @staticmethod
    def _schema(db: sqlite3.Connection) -> list[tuple]:
        return [
            tuple(row)
            for row in db.execute(
                "SELECT type,name,tbl_name,sql FROM sqlite_master "
                "WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"
            )
        ]

    def snapshot(self) -> bytes:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "snapshot.sqlite3"
            with (
                self.database.connection() as source,
                closing(sqlite3.connect(path)) as destination,
            ):
                source.backup(destination)
            if path.stat().st_size > MAX_BACKUP_BYTES:
                raise BackupInvalid("Die Sicherung überschreitet die Grenze von 256 MiB.")
            return path.read_bytes()

    def _open(self, path: Path, validator: Validator) -> sqlite3.Connection:
        db = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        deadline = time.monotonic() + 20
        db.set_progress_handler(lambda: int(time.monotonic() > deadline), 10000)
        try:
            if db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
                raise BackupInvalid("Die Sicherung benötigt dieselbe Datenbankversion (Schema 4).")
            if self._schema(db) != self.schema:
                raise BackupInvalid("Die Datei hat kein unterstütztes RouteRide-Datenschema.")
            if (
                db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
                or db.execute("PRAGMA foreign_key_check").fetchone() is not None
            ):
                raise BackupInvalid("Die Sicherung ist beschädigt oder unvollständig.")
            validator(db)
            return db
        except BaseException:
            db.close()
            raise

    @staticmethod
    def _payload(payload: bytes, path: Path) -> None:
        if not 0 < len(payload) <= MAX_BACKUP_BYTES or not payload.startswith(
            b"SQLite format 3\x00"
        ):
            raise BackupInvalid("Bitte eine RouteRide-Sicherung bis 256 MiB auswählen.")
        path.write_bytes(payload)

    def inspect(self, payload: bytes, validator: Validator) -> dict[str, int | str]:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "upload.sqlite3"
            self._payload(payload, path)
            db = self._open(path, validator)
            try:
                return {
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "schema_version": SCHEMA_VERSION,
                    "byte_size": len(payload),
                    "routes": db.execute("SELECT count(*) FROM routes").fetchone()[0],
                    "sessions": db.execute("SELECT count(*) FROM training_history").fetchone()[0],
                    "samples": db.execute("SELECT count(*) FROM history_samples").fetchone()[0],
                }
            finally:
                db.close()

    def restore(self, payload: bytes, validator: Validator) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "upload.sqlite3"
            self._payload(payload, path)
            source = self._open(path, validator)
            try:
                # Recovery must be durable and complete before modifying live data.
                recovery = self.database.path.with_name("before-restore.sqlite3")
                staging = recovery.with_suffix(".tmp")
                try:
                    with staging.open("wb") as output:
                        output.write(self.snapshot())
                        output.flush()
                        os.fsync(output.fileno())
                    staging.chmod(0o600)
                    staging.replace(recovery)
                finally:
                    staging.unlink(missing_ok=True)
                with self.database.transaction() as destination:
                    old_revision = destination.execute(
                        "SELECT revision FROM training_settings"
                    ).fetchone()[0]
                    for name in reversed(TABLES):
                        destination.execute(f"DELETE FROM {name}")
                    for name in TABLES:
                        columns = ",".join(self.columns[name])
                        placeholders = ",".join("?" for _ in self.columns[name])
                        rows = source.execute(f"SELECT {columns} FROM {name}")
                        destination.executemany(
                            f"INSERT INTO {name} ({columns}) VALUES ({placeholders})", rows
                        )
                    new_revision = destination.execute(
                        "SELECT revision FROM training_settings"
                    ).fetchone()[0]
                    revision = max(new_revision, old_revision) + 1
                    if revision >= 2**53:
                        raise BackupInvalid("Einstellungsrevision kann nicht sicher erhöht werden.")
                    destination.execute("UPDATE training_settings SET revision=?", (revision,))
                    destination.execute(
                        "UPDATE training_history SET status='interrupted', "
                        "reason='restored_interrupted', ended_at=updated_at WHERE status='active'"
                    )
            finally:
                source.close()

    def recovery(self) -> bytes:
        path = self.database.path.with_name("before-restore.sqlite3")
        if not path.is_file() or path.stat().st_size > MAX_BACKUP_BYTES:
            raise BackupInvalid(
                "Es gibt noch keinen gesicherten Stand vor einer Wiederherstellung."
            )
        return path.read_bytes()
