"""Bounded local timeline. Callers record only static labels and technical values.

With a LogFile (ADR 0031) every event is also appended to a local JSON-lines file, one per app
start, plus file-only events such as the per-second ride ticks. Nothing leaves the computer.
"""

import json
import traceback
from collections import deque
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic

TRACE_LIMIT = 1024
LOG_FILES_KEPT = 30
TraceValue = str | int | float | bool | None


class LogFile:
    """Append-only JSON-lines log in the RouteRide data folder; keeps the newest files."""

    def __init__(self, directory: Path, *, keep: int = LOG_FILES_KEPT) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
        # The clock may repeat within a few milliseconds (Windows): never reuse a file.
        number = 0
        while True:
            suffix = f"-{number}" if number else ""
            self.path = directory / f"routeride-{stamp}{suffix}.jsonl"
            try:
                self.path.touch(exist_ok=False)
                break
            except FileExistsError:
                number += 1
        self.error: str | None = None
        old = sorted(directory.glob("routeride-*.jsonl"))[:-keep]
        for file in old:
            file.unlink(missing_ok=True)

    def write(self, entry: dict[str, TraceValue]) -> None:
        if self.error is not None:
            return
        line = json.dumps({"time": datetime.now(UTC).isoformat(timespec="milliseconds"),
                           **entry}, ensure_ascii=False, allow_nan=False, default=str)
        try:
            with self.path.open("a", encoding="utf-8") as file:
                file.write(line + "\n")
        except OSError as error:
            # Not silent: the diagnostics report shows that the log file stopped.
            self.error = type(error).__name__


class DiagnosticTrace:
    def __init__(self, log: LogFile | None = None) -> None:
        self._start = monotonic()
        self._started_at = datetime.now(UTC).isoformat()
        self._sequence = 0
        self._events: deque[dict[str, TraceValue]] = deque(maxlen=TRACE_LIMIT)
        self.log = log

    def _elapsed_ms(self) -> int:
        return round((monotonic() - self._start) * 1000)

    def record(self, event: str, **details: TraceValue) -> None:
        self._sequence += 1
        entry: dict[str, TraceValue] = {
            "sequence": self._sequence, "elapsed_ms": self._elapsed_ms(),
            "event": event, **details,
        }
        self._events.append(entry)
        if self.log is not None:
            self.log.write(entry)

    def log_only(self, event: str, **details: TraceValue) -> None:
        """Frequent events (ride ticks) go to the log file only, not the bounded timeline."""
        if self.log is not None:
            self.log.write({"elapsed_ms": self._elapsed_ms(), "event": event, **details})

    def snapshot(self) -> dict[str, str | int | list[dict[str, TraceValue]]]:
        return {
            "started_at": self._started_at,
            "limit": TRACE_LIMIT,
            "discarded": self._sequence - len(self._events),
            "events": list(self._events),
            "log_file": self.log.path.name if self.log is not None else None,
            "log_file_error": self.log.error if self.log is not None else None,
        }


active_trace: ContextVar[DiagnosticTrace | None] = ContextVar("diagnostic_trace", default=None)
# The trace of the running app with a log file, for events outside a request (ride ticks, Click).
_app_trace: DiagnosticTrace | None = None


def set_app_trace(trace: DiagnosticTrace | None) -> None:
    global _app_trace
    _app_trace = trace


def _current() -> DiagnosticTrace | None:
    return active_trace.get() or _app_trace


def trace_event(event: str, **details: TraceValue) -> None:
    trace = _current()
    if trace is not None:
        trace.record(event, **details)


def ride_log(event: str, **details: TraceValue) -> None:
    trace = _current()
    if trace is not None:
        trace.log_only(event, **details)


def error_details(error: BaseException) -> dict[str, TraceValue]:
    """Type and origin (file name and line inside RouteRide) of an exception.

    The message is kept only for value and type errors, whose texts in RouteRide are static;
    transport errors may carry device data and keep only their type.
    """
    origin = None
    for frame in reversed(traceback.extract_tb(error.__traceback__)):
        if "routeride" in Path(frame.filename).parts:
            origin = f"{Path(frame.filename).name}:{frame.lineno}"
            break
    message = str(error)[:160] if isinstance(error, ValueError | TypeError | ArithmeticError) \
        else None
    return {"error_type": type(error).__name__, "origin": origin, "message": message}


def bluetooth_failure_details(error: Exception) -> dict[str, TraceValue]:
    # Map public error categories without exporting the exception message or device identifiers.
    message = str(error).casefold()
    category = next((token for token in ("unreachable", "access denied", "not found")
                     if token in message), None)
    return {
        "error_type": type(error).__name__, "category": category,
        "winerror": getattr(error, "winerror", None) if isinstance(error, OSError) else None,
        "errno": error.errno if isinstance(error, OSError) else None,
    }
