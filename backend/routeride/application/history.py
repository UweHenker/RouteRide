"""Bounded recorder: engine only enqueues; SQLite never blocks trainer commands."""

from __future__ import annotations

import asyncio
import csv
import io
import json
from collections.abc import AsyncIterator, Callable, Iterable
from dataclasses import asdict, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Protocol, TypeVar

from routeride.domain.history import (
    HISTORY_QUEUE_SIZE,
    MAX_HISTORY_SAMPLES,
    HistoryRecord,
    HistoryUnavailable,
)
from routeride.domain.library import LibraryUnavailable
from routeride.domain.training_analysis import TrainingAnalysis, analyse_training

if TYPE_CHECKING:
    from routeride.application.training import SessionSnapshot


T = TypeVar("T")


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


class HistoryRepository(Protocol):
    def recover(self, now: str) -> None: ...
    def write(self, record: HistoryRecord) -> None: ...
    def mark_error(self, session_id: str) -> None: ...
    def list(self, limit: int, offset: int) -> tuple[list[dict[str, Any]], bool]: ...
    def get(self, session_id: str) -> dict[str, Any]: ...
    def samples(
        self, session_id: str, after: int, through: int, limit: int = 500
    ) -> list[dict[str, Any]]: ...
    def preview(self, session_id: str, through: int) -> list[dict[str, Any]]: ...


class HistoryRecorder:
    def __init__(self, service: HistoryService) -> None:
        self.service = service
        self.sequence = 0
        self.error = False
        self.storage_failed = False
        self.saved_sequence = 0
        self.terminal = False
        self.metadata = ""
        self.last_record: HistoryRecord | None = None

    @property
    def status(self) -> str:
        if self.error:
            return "error"
        if not self.sequence:
            return "not_started"
        return "saved" if self.terminal and self.saved_sequence == self.sequence else "recording"

    def capture(self, snapshot: SessionSnapshot, kind: str) -> None:
        if self.error or (not self.sequence and snapshot.state != "running"):
            return
        if self.sequence >= MAX_HISTORY_SAMPLES:
            self.error = True
            self.service.error = True
            if self.last_record is not None and not self.service.queue.full():
                self.service.queue.put_nowait((self, self.last_record))
            return
        if not self.sequence:
            settings = {
                **asdict(snapshot.settings),
                "total_mass_kg": snapshot.settings.total_mass_kg,
            }
            self.metadata = json.dumps(
                dict(
                    route_name=snapshot.route_name,
                    route_id=snapshot.route_id,
                    track_index=snapshot.track_index,
                    segment_index=snapshot.segment_index,
                    length_m=snapshot.length_m,
                    start_offset_m=snapshot.start_offset_m,
                    trainer_type=snapshot.trainer_type,
                    settings=settings,
                    gearbox=dict(ratios=snapshot.gear.ratios, start_gear=snapshot.gear.start_gear),
                    load_mode=snapshot.load.mode,
                ),
                allow_nan=False,
            )
        status = {
            "finished": "completed" if snapshot.reason == "completed" else "stopped",
            "fault": "fault",
            "disconnected": "interrupted",
        }.get(snapshot.state, "active")
        self.terminal = status != "active"
        now = utc_now()
        seq = self.sequence + 1
        sample = dict(
            sequence=seq,
            recorded_at=now,
            kind=kind,
            state=str(snapshot.state),
            reason=snapshot.reason,
            elapsed_s=snapshot.elapsed_s,
            distance_m=snapshot.distance_m,
            power_w=snapshot.power_w,
            cadence_rpm=snapshot.cadence_rpm,
            heart_rate_bpm=snapshot.heart_rate_bpm,
            virtual_speed_mps=snapshot.speed_mps,
            trainer_speed_mps=snapshot.trainer_speed_mps,
            grade_pct=snapshot.grade_pct,
            elevation_m=snapshot.elevation_m,
            latitude_deg=snapshot.latitude_deg,
            longitude_deg=snapshot.longitude_deg,
            gear=snapshot.gear.number,
            gear_ratio=snapshot.gear.ratio,
            applied_grade_pct=snapshot.applied_grade_pct,
            target_torque_nm=snapshot.load.applied_torque_nm,
            target_power_w=snapshot.load.target_power_w,
        )
        record = HistoryRecord(
            snapshot.id,
            seq,
            now,
            status,
            snapshot.reason,
            self.metadata,
            json.dumps(sample, allow_nan=False),
        )
        try:
            self.service.queue.put_nowait((self, record))
        except asyncio.QueueFull:
            self.error = True
            self.service.error = True
        else:
            self.sequence = seq
            self.last_record = record


class HistoryService:
    def __init__(self, repository: HistoryRepository) -> None:
        self.repository = repository
        self.queue: asyncio.Queue[tuple[HistoryRecorder, HistoryRecord] | None] = asyncio.Queue(
            HISTORY_QUEUE_SIZE
        )
        self.error = False
        self.worker: asyncio.Task[None] | None = None

    async def start(self) -> None:
        await self.call(self.repository.recover, utc_now())
        self.worker = asyncio.create_task(self._write())

    def recorder(self) -> HistoryRecorder:
        return HistoryRecorder(self)

    async def call(self, function: Callable[..., T], *args: Any) -> T:
        try:
            return await asyncio.to_thread(function, *args)
        except (LibraryUnavailable, ValueError, TypeError, KeyError):
            raise HistoryUnavailable("Training history unavailable") from None

    async def _write(self) -> None:
        while item := await self.queue.get():
            recorder, record = item
            try:
                if recorder.storage_failed:
                    continue
                written = (
                    replace(record, status="recording_error", reason="recording_failed")
                    if recorder.error
                    else record
                )
                await self.call(self.repository.write, written)
                recorder.saved_sequence = record.sequence
                if recorder.error:
                    await self.call(self.repository.mark_error, record.session_id)
            except HistoryUnavailable:
                recorder.error = True
                recorder.storage_failed = True
                self.error = True
                try:
                    await self.call(self.repository.mark_error, record.session_id)
                except HistoryUnavailable:
                    pass  # Visible error remains; recovery will label any active row interrupted.
            finally:
                self.queue.task_done()
        self.queue.task_done()

    async def flush(self) -> None:
        await self.queue.join()

    async def close(self) -> None:
        if self.worker is not None:
            await self.queue.put(None)
            await self.worker
            self.worker = None

    async def analysis(self, summary: dict[str, Any]) -> TrainingAnalysis:
        def calculate() -> TrainingAnalysis:
            def rows():
                after = 0
                while page := self.repository.samples(
                    summary["id"], after, summary["last_sequence"]
                ):
                    yield from page
                    last = page[-1]["sequence"]
                    if last <= after:
                        raise ValueError("History page did not advance")
                    after = last

            return analyse_training(
                rows(),
                active_s=summary["elapsed_s"],
                last_sequence=summary["last_sequence"],
                recording_incomplete=summary["status"] in {"interrupted", "recording_error"},
            )

        return await self.call(calculate)

    async def csv_chunks(self, summary: dict[str, Any]) -> AsyncIterator[str]:
        meta_keys = (
            "id",
            "route_name",
            "route_id",
            "track_index",
            "segment_index",
            "length_m",
            "trainer_type",
            "status",
            "started_at",
            "ended_at",
            "load_mode",
        )
        sample_keys = (
            "sequence",
            "recorded_at",
            "kind",
            "state",
            "reason",
            "elapsed_s",
            "distance_m",
            "power_w",
            "cadence_rpm",
            "heart_rate_bpm",
            "virtual_speed_mps",
            "trainer_speed_mps",
            "grade_pct",
            "elevation_m",
            "latitude_deg",
            "longitude_deg",
            "gear",
            "gear_ratio",
            "applied_grade_pct",
            "target_torque_nm",
            "target_power_w",
        )

        def row(values: Iterable[Any]) -> str:
            output = io.StringIO(newline="")
            csv.writer(output).writerow(values)
            return output.getvalue()

        yield "\ufeff" + row((*meta_keys, "settings_json", "gearbox_json", *sample_keys))
        after = 0
        while samples := await self.call(
            self.repository.samples, summary["id"], after, summary["last_sequence"]
        ):
            output = []
            for sample in samples:
                name = summary["route_name"]
                # Quoting alone does not prevent spreadsheet formula execution.
                safe_name = (
                    "'" + name
                    if name.lstrip().startswith(("=", "+", "-", "@", "\t", "\r", "\n"))
                    else name
                )
                values = [safe_name if key == "route_name" else summary[key] for key in meta_keys]
                output.append(
                    row(
                        (
                            *values,
                            json.dumps(summary["settings"]),
                            json.dumps(summary["gearbox"]),
                            *(sample.get(key) for key in sample_keys),
                        )
                    )
                )
            yield "".join(output)
            after = samples[-1]["sequence"]
