"""Explicit whole-data backup/restore. No trainer or auth state is imported."""

import asyncio
import hashlib
import json
import sqlite3
from datetime import datetime
from math import isfinite
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict

from routeride.adapters.route_import import parse_route
from routeride.api.gpx_upload import reject
from routeride.api.history import HistorySample, HistorySummary
from routeride.domain.gearbox import GEAR_COUNT, GearboxConfig
from routeride.domain.library import LibraryUnavailable
from routeride.domain.settings import SettingsSnapshot
from routeride.domain.trainer import TelemetryValues
from routeride.domain.training import TERMINAL_PHASES
from routeride.persistence.backup import MAX_BACKUP_BYTES, BackupInvalid

router = APIRouter(prefix="/api/v1/backups", tags=["Datensicherung"])
META_KEYS = {
    "route_name",
    "route_id",
    "track_index",
    "segment_index",
    "length_m",
    "trainer_type",
    "settings",
    "gearbox",
    "load_mode",
}
# ADR 0046: rides recorded since "Letzte Fahrt fortsetzen" also store their start position.
OPTIONAL_META_KEYS = {"start_offset_m"}


def finite_json(value: Any) -> None:
    if isinstance(value, float) and not isfinite(value):
        raise BackupInvalid("Die Sicherung enthält ungültige Zahlen.")
    if isinstance(value, dict):
        for item in value.values():
            finite_json(item)
    elif isinstance(value, list):
        for item in value:
            finite_json(item)


def timestamp(value: str) -> None:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise BackupInvalid("Ungültiger Zeitstempel in der Sicherung.")


def validate_records(db: sqlite3.Connection) -> None:
    settings = db.execute("SELECT * FROM training_settings").fetchall()
    if len(settings) != 1 or settings[0]["id"] != 1:
        raise BackupInvalid("Die Sicherung enthält keine vollständigen Einstellungen.")
    SettingsSnapshot(**{k: settings[0][k] for k in SettingsSnapshot.__dataclass_fields__})
    for row in db.execute("SELECT * FROM routes"):
        UUID(row["id"])
        timestamp(row["created_at"])
        payload = bytes(row["gpx"])
        if (
            len(payload) != row["byte_size"]
            or hashlib.sha256(payload).hexdigest() != row["source_hash"]
        ):
            raise BackupInvalid("Gespeicherte Streckendaten sind beschädigt.")
        parse_route(payload)
        if (
            any(
                type(row[k]) is not int or row[k] < 1
                for k in ("track_count", "segment_count", "point_count")
            )
            or not isinstance(row["distance_m"], (int, float))
            or not isfinite(row["distance_m"])
            or row["distance_m"] < 0
        ):
            raise BackupInvalid("Ungültige Streckenmetadaten.")
        if not isinstance(row["name"], str) or len(row["name"]) > 200:
            raise BackupInvalid("Ungültiger Streckenname.")
    for row in db.execute("SELECT * FROM training_history"):
        UUID(row["id"])
        metadata = json.loads(row["metadata_json"])
        keys = set(metadata)
        if (
            not META_KEYS <= keys <= META_KEYS | OPTIONAL_META_KEYS
            or len(row["metadata_json"]) > 131072
        ):
            raise BackupInvalid("Ungültige Trainingsmetadaten.")
        finite_json(metadata)
        summary = {**dict(row), **metadata}
        item = HistorySummary.model_validate_json(json.dumps(summary), strict=True)
        SettingsSnapshot(
            **{k: metadata["settings"][k] for k in SettingsSnapshot.__dataclass_fields__}
        )
        GearboxConfig(tuple(item.gearbox.ratios), item.gearbox.start_gear)
        if item.route_id is not None:
            UUID(item.route_id)
        for date in (item.started_at, item.updated_at, item.ended_at):
            if date is not None:
                timestamp(date)
        if (
            not 1 <= item.last_sequence <= 100000
            or item.length_m <= 0
            or not 0 <= item.distance_m <= item.length_m + 0.001
            or item.elapsed_s < 0
            or item.start_offset_m < 0
        ):
            raise BackupInvalid("Ungültiger Trainingsfortschritt.")
        previous_time = previous_distance = 0.0
        count = 0
        for sample in db.execute(
            "SELECT sequence,payload_json FROM history_samples "
            "WHERE session_id=? ORDER BY sequence",
            (item.id,),
        ):
            count += 1
            if len(sample["payload_json"]) > 16384:
                raise BackupInvalid("Ungültige Messwertgröße.")
            raw = json.loads(sample["payload_json"])
            finite_json(raw)
            point = HistorySample.model_validate_json(sample["payload_json"], strict=True)
            timestamp(point.recorded_at)
            TelemetryValues(
                point.power_w, point.trainer_speed_mps, point.cadence_rpm, point.heart_rate_bpm
            )
            if (
                point.sequence != count
                or sample["sequence"] != count
                or not previous_time <= point.elapsed_s <= item.elapsed_s
                or not previous_distance <= point.distance_m <= item.distance_m + 0.001
                or not 1 <= point.gear <= GEAR_COUNT
                or point.gear_ratio <= 0
            ):
                raise BackupInvalid("Messwertfolge ist unvollständig oder unplausibel.")
            if any(
                v is not None and v < 0
                for v in [
                    point.power_w,
                    point.cadence_rpm,
                    point.virtual_speed_mps,
                    point.trainer_speed_mps,
                ]
            ):
                raise BackupInvalid("Ungültige Messwerte.")
            previous_time, previous_distance = point.elapsed_s, point.distance_m
        if count != item.last_sequence:
            raise BackupInvalid("Die Trainingsmesswerte sind unvollständig.")


class ExpectedSession(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_session_id: UUID | None


async def payload(request: Request) -> bytes:
    if (
        request.headers.get("content-type", "").split(";")[0] != "application/octet-stream"
        or request.headers.get("content-encoding", "identity") != "identity"
    ):
        raise reject(415, "backup_type", "Bitte eine unkomprimierte RouteRide-Sicherung auswählen.")
    length = request.headers.get("content-length")
    if length is not None:
        try:
            size = int(length)
            if size < 0:
                raise ValueError
        except ValueError:
            raise reject(400, "backup_length", "Ungültige Dateigröße.") from None
        if size > MAX_BACKUP_BYTES:
            raise reject(413, "backup_size", "Die Sicherung darf höchstens 256 MiB groß sein.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BACKUP_BYTES:
            raise reject(413, "backup_size", "Die Sicherung darf höchstens 256 MiB groß sein.")
        data.extend(chunk)
    return bytes(data)


async def disk(function, *args):
    # Keep mutation/selection locks until a started filesystem operation has really ended.
    task = asyncio.create_task(asyncio.to_thread(function, *args))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await task
        raise
    except (BackupInvalid, ValueError, TypeError, KeyError, sqlite3.Error, RecursionError):
        raise reject(
            422,
            "backup_invalid",
            "Sicherung ungültig, beschädigt oder nicht kompatibel. "
            "Erwartet wird eine vollständige RouteRide-Sicherung (Schema 4).",
        ) from None
    except (OSError, LibraryUnavailable):
        raise reject(
            503, "backup_storage", "Datensicherung nicht möglich. Lokalen Speicher prüfen."
        ) from None


def idle(manager, expected: str | None = None, *, compare: bool = False):
    engine = manager.current
    if manager._closed or (engine is not None and engine.snapshot().state not in TERMINAL_PHASES):
        raise reject(
            409,
            "backup_training_active",
            "Bitte das vorbereitete oder laufende Training zuerst beenden.",
        )
    if compare and (engine.id if engine else None) != expected:
        raise reject(
            409, "backup_session_changed", "Trainingszustand geändert. Bitte erneut prüfen."
        )
    return engine


def attachment(data: bytes, name: str) -> Response:
    return Response(
        data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{name}.sqlite3"'},
    )


@router.post("/create")
async def create_backup(request: Request, choice: ExpectedSession) -> Response:
    manager = request.app.state.training_sessions
    async with manager.selection_lock():
        idle(
            manager,
            str(choice.expected_session_id) if choice.expected_session_id else None,
            compare=True,
        )
        await request.app.state.history.flush()
        data = await disk(request.app.state.backups.snapshot)
    return attachment(data, "routeride-backup")


@router.post("/inspect")
async def inspect_backup(request: Request):
    idle(request.app.state.training_sessions)
    data = await payload(request)
    async with request.app.state.training_sessions.selection_lock():
        idle(request.app.state.training_sessions)
        return await disk(request.app.state.backups.inspect, data, validate_records)


@router.post("/restore")
async def restore_backup(
    request: Request,
    expected_sha256: str = Query(pattern="^[a-f0-9]{64}$"),
    confirm: str = Query(),
    expected_session_id: UUID | None = None,
):
    if confirm != "ERSETZEN":
        raise reject(422, "backup_confirmation", "Wiederherstellung wurde nicht bestätigt.")
    idle(request.app.state.training_sessions)
    data = await payload(request)
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise reject(
            409, "backup_changed", "Die ausgewählte Datei wurde geändert. Vorschau erneut öffnen."
        )
    manager = request.app.state.training_sessions
    async with manager.selection_lock():
        engine = idle(
            manager, str(expected_session_id) if expected_session_id else None, compare=True
        )
        if engine is not None:
            await engine.close()
        await request.app.state.history.flush()

        async def apply():
            await disk(request.app.state.backups.restore, data, validate_records)
            manager.current = None
            request.app.state.history.error = False

        applying = asyncio.create_task(apply())
        try:
            await asyncio.shield(applying)
        except asyncio.CancelledError:
            await applying
            raise
    return {"restored": True, "recovery_available": True}


@router.post("/recovery")
async def recovery(request: Request):
    return attachment(await disk(request.app.state.backups.recovery), "routeride-before-restore")
