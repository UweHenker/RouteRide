"""Local test evidence recorder. Observes cached state, never commands a trainer."""

from __future__ import annotations

import asyncio
import csv
import io
import json
import os
import sys
import zipfile
from contextlib import suppress
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

if TYPE_CHECKING:
    from routeride.application.history import HistoryService
    from routeride.application.training import SessionManager, SessionSnapshot, TrainingEngine
    from routeride.diagnostic_trace import DiagnosticTrace

from routeride.domain.history import TERMINAL_HISTORY, HistoryNotFound, HistoryUnavailable

GUIDE_STEPS = 11
MAX_TEST_SECONDS = 3600


def downloads_directory() -> Path:
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        # FOLDERID_Downloads respects redirected Windows user folders.
        folder_id = ctypes.create_string_buffer(
            UUID("374DE290-123F-4565-9164-39C4925E467B").bytes_le
        )
        result = ctypes.c_void_p()
        get_folder = ctypes.windll.shell32.SHGetKnownFolderPath
        get_folder.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.HANDLE,
                              ctypes.POINTER(ctypes.c_void_p)]
        get_folder.restype = ctypes.c_long
        hr = get_folder(folder_id, 0, None, ctypes.byref(result))
        try:
            if hr != 0:
                raise OSError("Windows-Downloadordner ist nicht verfügbar")
            return Path(ctypes.wstring_at(result))
        finally:
            ctypes.windll.ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
            ctypes.windll.ole32.CoTaskMemFree(result)
    return Path.home() / "Downloads"


def test_route_gpx() -> bytes:
    # Synthetic 1.5-km route leaves time to read the instructions while riding.
    from math import cos, radians

    points = []
    for distance in range(0, 1501, 10):
        height = (100 if distance <= 300 else 100 + (distance - 300) * .02
                  if distance <= 600 else 106 if distance <= 900
                  else 106 - (distance - 900) * .02 if distance <= 1200 else 100)
        longitude = 13 + distance / (111195 * cos(radians(52)))
        points.append(f'<trkpt lat="52" lon="{longitude:.8f}"><ele>{height:.3f}</ele></trkpt>')
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            '<gpx version="1.1" creator="RouteRide" xmlns="http://www.topografix.com/GPX/1/1">'
            '<trk><name>Geführter Test: Ebene +2% Ebene -2% Ebene</name><trkseg>'
            + ''.join(points) + '</trkseg></trk></gpx>').encode()


def _atomic_json(path: Path, data: object) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False),
                         encoding="utf-8")
    os.replace(temporary, path)


class TestGuideRecorder:
    def __init__(self, manager: SessionManager, history: HistoryService,
                 trace: DiagnosticTrace, bluetooth_enabled: bool,
                 root: Path | None = None) -> None:
        self.manager, self.history, self.trace = manager, history, trace
        self.bluetooth_enabled = bluetooth_enabled
        self.root = root
        self.active = False
        self.folder: Path | None = None
        self.archive: Path | None = None
        self.error: str | None = None
        self.step = 0
        self.version = "Entwicklung"
        self.observations: list[dict[str, str | int]] = []
        self.saved_at: str | None = None
        self.reason: str | None = None
        self._task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()
        self._trace_sequence = 0
        self._samples = 0
        self._started_s = monotonic()
        self._engine: TrainingEngine | None = None
        self._session_id: str | None = None
        self._files: set[str] = set()

    def checkpoint(self) -> None:
        # Bind immediately after a session mutation; even a sub-second failed
        # preparation must belong to this guide. No I/O on the command path.
        if self.active and self._engine is None and self.manager.current is not None:
            self._engine = self.manager.current

    def status(self) -> dict[str, Any]:
        return {"active": self.active, "folder": str(self.folder) if self.folder else None,
                "archive": str(self.archive) if self.archive else None,
                "step": self.step, "saved_at": self.saved_at, "error": self.error,
                "reason": self.reason, "files": sorted(self._files),
                "observations": list(self.observations)}

    async def start(self, version: str) -> dict[str, Any]:
        async with self._lock:
            if self.active:
                return self.status()
            if self._task:
                self._task.cancel()
                with suppress(asyncio.CancelledError):
                    await self._task
                self._task = None
            self.error = self.reason = self.saved_at = self.archive = None
            self._trace_sequence = 0
            self._started_s = monotonic()
            self.step, self._samples, self._session_id = 0, 0, None
            self.folder = self._engine = None
            self.observations, self._files = [], set()
            self.version = version
            try:
                root = self.root or await asyncio.to_thread(downloads_directory)
                self.folder = root / "RouteRide-Tests" / (
                    datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S")
                    + "_" + uuid4().hex[:8]
                )
                await asyncio.to_thread(self.folder.mkdir, parents=True, exist_ok=False)
                await asyncio.to_thread(
                    (self.folder / "teststrecke.gpx").write_bytes, test_route_gpx()
                )
                self._files.add("teststrecke.gpx")
                self.active = True
                await self._capture()
            except OSError:
                self._storage_error()
            if self.active:
                self._task = asyncio.create_task(self._run())
            return self.status()

    async def observe(self, step: int, result: str) -> dict[str, Any]:
        async with self._lock:
            if self.folder is None or self.error or len(self.observations) >= 100:
                return self.status()
            if any(row["step"] == step and row["result"] == result for row in self.observations):
                return self.status()
            self.observations.append({"at": datetime.now(UTC).isoformat(),
                                      "step": step, "result": result})
            self.step = min(GUIDE_STEPS - 1, step + 1)
            if result == "problem":
                self.reason = "user_reported_problem"
            await self._capture()
            return self.status()

    def _storage_error(self) -> None:
        self.active = False
        self.error = ("Testdateien konnten nicht vollständig gespeichert werden. "
                      "Downloadordner und freien Speicher prüfen.")

    async def _capture(self) -> None:
        if self.folder is None:
            return
        engine = self._engine or self.manager.current
        if self._engine is not None and self.manager.current is not self._engine:
            self.active = False
            self.reason = "session_changed"
        snapshot = engine.snapshot() if engine is not None else None
        if snapshot is not None and self._engine is None and snapshot.state in {
            "fault", "finished", "disconnected",
        }:
            snapshot = None  # Do not bind a new guide to a previous, completed ride.
        if snapshot is not None:
            self._engine = engine
            if self._session_id is not None and snapshot.id != self._session_id:
                self.active = False
                self.reason = "session_changed"
            self._session_id = self._session_id or snapshot.id
            if snapshot.state in {"fault", "finished", "disconnected"}:
                self.active = False
                self.reason = "training_" + snapshot.state
        if self._samples >= MAX_TEST_SECONDS or monotonic() - self._started_s >= MAX_TEST_SECONDS:
            self.active = False
            self.reason = "time_limit"
        report = {"format": "routeride-trainer-diagnostics", "version": 1,
                  "created_at": datetime.now(UTC).isoformat(),
                  "bluetooth_enabled": self.bluetooth_enabled,
                  "trainer": engine.diagnostics() if engine else None,
                  "trace": self.trace.snapshot()}
        progress = {"version": self.version, "step": self.step, "active": self.active,
                    "reason": self.reason, "observations": self.observations,
                    "samples": self._samples, "sampling": "cached_status_1s_and_checkpoints"}
        try:
            await asyncio.to_thread(self._write, report, progress, snapshot)
            if snapshot is not None and snapshot.state in {"fault", "finished", "disconnected"}:
                await self._history_csv(snapshot.id)
            if not self.active:
                await asyncio.to_thread(self._zip)
            self.saved_at = report["created_at"]
        except (OSError, HistoryUnavailable, ValueError):
            self._storage_error()

    def _write(self, report: dict[str, Any], progress: dict[str, Any],
               snapshot: SessionSnapshot | None) -> None:
        # Keep the whole recorded timeline even when the in-memory ring wraps.
        events = [event for event in report["trace"]["events"]
                  if event["sequence"] > self._trace_sequence]
        if events:
            with (self.folder / "ereignisse.jsonl").open("a", encoding="utf-8") as stream:
                for event in events:
                    stream.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n")
            self._trace_sequence = events[-1]["sequence"]
            self._files.add("ereignisse.jsonl")
        _atomic_json(self.folder / "diagnose.json", report)
        _atomic_json(self.folder / "testablauf.json", progress)
        self._files.update({"diagnose.json", "testablauf.json"})
        if snapshot is None:
            return
        # Cached 1-Hz status snapshots, not invented raw sensor ticks.
        row = {"recorded_at": report["created_at"], "state": snapshot.state,
               "reason": snapshot.reason, "elapsed_s": snapshot.elapsed_s,
               "distance_m": snapshot.distance_m, "power_w": snapshot.power_w,
               "cadence_rpm": snapshot.cadence_rpm, "sample_age_s": snapshot.sample_age_s,
               "speed_mps": snapshot.speed_mps, "grade_pct": snapshot.grade_pct,
               "gear": snapshot.gear.number, "load_mode": snapshot.load.mode,
               "requested_power_w": snapshot.load.requested_power_w,
               "target_power_w": snapshot.load.target_power_w,
               "applied_grade_pct": snapshot.applied_grade_pct,
               "limited_by": ",".join(snapshot.load.limited_by)}
        path = self.folder / "messwerte.csv"
        exists = path.exists()
        with path.open("a", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(row))
            if not exists:
                writer.writeheader()
            writer.writerow(row)
        self._samples += 1
        self._files.add("messwerte.csv")
        _atomic_json(self.folder / "trainingszustand.json", asdict(snapshot))
        self._files.add("trainingszustand.json")

    def _zip(self) -> None:
        archive = self.folder.with_suffix(".zip")
        temporary = archive.with_suffix(".zip.tmp")
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as output:
            for name in sorted(self._files):
                output.write(self.folder / name, name)
        os.replace(temporary, archive)
        self.archive = archive

    async def _history_csv(self, session_id: str) -> None:
        await self.history.flush()
        try:
            row = await self.history.call(self.history.repository.get, session_id)
        except HistoryNotFound:
            return  # A passive preparation has no training history yet.
        if row["status"] not in TERMINAL_HISTORY:
            return
        text = io.StringIO()
        async for part in self.history.csv_chunks(row):
            text.write(part)
        await asyncio.to_thread((self.folder / "training.csv").write_text,
                                text.getvalue(), encoding="utf-8")
        self._files.add("training.csv")

    async def _run(self) -> None:
        while self.active:
            await asyncio.sleep(1)
            async with self._lock:
                if self.active:
                    await self._capture()

    async def finish(self) -> dict[str, Any]:
        async with self._lock:
            if self.folder is not None and not self.error:
                self.active = False
                self.reason = self.reason or "guide_finished"
                await self._capture()
            return self.status()

    async def close(self) -> None:
        if self._task:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
        if self.active:
            await self.finish()
