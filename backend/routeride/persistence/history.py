"""History snapshots have no FK to routes; short independent transactions."""

from __future__ import annotations

import json
from math import ceil
from typing import Any

from routeride.domain.history import PREVIEW_POINTS, HistoryNotFound, HistoryRecord
from routeride.persistence.database import SQLiteDatabase

HISTORY_SCHEMA = (
    """CREATE TABLE training_history (
        id TEXT PRIMARY KEY, metadata_json TEXT NOT NULL, started_at TEXT NOT NULL,
        updated_at TEXT NOT NULL, ended_at TEXT, status TEXT NOT NULL, reason TEXT NOT NULL,
        elapsed_s REAL NOT NULL, distance_m REAL NOT NULL, last_sequence INTEGER NOT NULL
    )""",
    "CREATE INDEX history_started ON training_history(started_at DESC, id DESC)",
    """CREATE TABLE history_samples (
        session_id TEXT NOT NULL REFERENCES training_history(id),
        sequence INTEGER NOT NULL, payload_json TEXT NOT NULL,
        PRIMARY KEY(session_id, sequence)
    )""",
)


class SQLiteHistoryRepository:
    def __init__(self, database: SQLiteDatabase) -> None:
        self.database = database

    @staticmethod
    def _summary(row: Any) -> dict[str, Any]:
        result = {k: row[k] for k in row.keys() if k != "metadata_json"}
        result.update(json.loads(row["metadata_json"]))
        return result

    def recover(self, now: str) -> None:
        with self.database.transaction() as db:
            db.execute("""UPDATE training_history SET status='interrupted',
                reason='server_interrupted', ended_at=updated_at
                WHERE status='active'""")

    def write(self, record: HistoryRecord) -> None:
        sample = json.loads(record.sample_json)
        ended = None if record.status == "active" else record.recorded_at
        with self.database.transaction() as db:
            db.execute(
                """INSERT INTO training_history VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET updated_at=excluded.updated_at,
                ended_at=excluded.ended_at, status=excluded.status, reason=excluded.reason,
                elapsed_s=excluded.elapsed_s, distance_m=excluded.distance_m,
                last_sequence=excluded.last_sequence
                WHERE excluded.last_sequence > training_history.last_sequence""",
                (
                    record.session_id,
                    record.metadata_json,
                    record.recorded_at,
                    record.recorded_at,
                    ended,
                    record.status,
                    record.reason,
                    sample["elapsed_s"],
                    sample["distance_m"],
                    record.sequence,
                ),
            )
            db.execute(
                "INSERT OR IGNORE INTO history_samples VALUES (?, ?, ?)",
                (record.session_id, record.sequence, record.sample_json),
            )

    def mark_error(self, session_id: str) -> None:
        with self.database.transaction() as db:
            db.execute(
                """UPDATE training_history SET status='recording_error',
                reason='recording_failed', ended_at=updated_at WHERE id=?""",
                (session_id,),
            )

    def list(self, limit: int, offset: int) -> tuple[list[dict[str, Any]], bool]:
        with self.database.connection() as db:
            rows = db.execute(
                "SELECT * FROM training_history ORDER BY started_at DESC, id DESC LIMIT ? OFFSET ?",
                (limit + 1, offset),
            ).fetchall()
            return [self._summary(row) for row in rows[:limit]], len(rows) > limit

    def get(self, session_id: str) -> dict[str, Any]:
        with self.database.connection() as db:
            row = db.execute("SELECT * FROM training_history WHERE id=?", (session_id,)).fetchone()
            if row is None:
                raise HistoryNotFound(session_id)
            return self._summary(row)

    def samples(
        self, session_id: str, after: int, through: int, limit: int = 500
    ) -> list[dict[str, Any]]:
        with self.database.connection() as db:
            rows = db.execute(
                """SELECT payload_json FROM history_samples
                WHERE session_id=? AND sequence>? AND sequence<=? ORDER BY sequence LIMIT ?""",
                (session_id, after, through, limit),
            ).fetchall()
            return [json.loads(row[0]) for row in rows]

    def preview(self, session_id: str, through: int) -> list[dict[str, Any]]:
        # Any gap/pause in a bucket breaks all preview lines; full CSV stays lossless.
        stride = max(1, ceil(through / PREVIEW_POINTS))
        result: list[dict[str, Any]] = []
        bucket: list[dict[str, Any]] = []
        after = 0
        previous_sequence = 0
        while rows := self.samples(session_id, after, through):
            for row in rows:
                if row["sequence"] != previous_sequence + 1:
                    row = {**row, "heart_rate_bpm": None}
                previous_sequence = row["sequence"]
                bucket.append(row)
                if len(bucket) >= stride:
                    result.append(self._preview_point(bucket))
                    bucket = []
            after = rows[-1]["sequence"]
        if bucket:
            result.append(self._preview_point(bucket))
        return result

    @staticmethod
    def _preview_point(bucket: list[dict[str, Any]]) -> dict[str, Any]:
        point = dict(bucket[-1])
        for key in ("power_w", "cadence_rpm", "virtual_speed_mps", "heart_rate_bpm"):
            if any(row["state"] != "running" or row.get(key) is None for row in bucket):
                point[key] = None
        return point
