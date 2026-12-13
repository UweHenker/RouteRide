"""Bounded local timeline. Callers record only static labels and technical values."""

from collections import deque
from contextvars import ContextVar
from datetime import UTC, datetime
from time import monotonic

TRACE_LIMIT = 1024
TraceValue = str | int | float | bool | None


class DiagnosticTrace:
    def __init__(self) -> None:
        self._start = monotonic()
        self._started_at = datetime.now(UTC).isoformat()
        self._sequence = 0
        self._events: deque[dict[str, TraceValue]] = deque(maxlen=TRACE_LIMIT)

    def record(self, event: str, **details: TraceValue) -> None:
        self._sequence += 1
        self._events.append({
            "sequence": self._sequence, "elapsed_ms": round((monotonic() - self._start) * 1000),
            "event": event, **details,
        })

    def snapshot(self) -> dict[str, str | int | list[dict[str, TraceValue]]]:
        return {
            "started_at": self._started_at,
            "limit": TRACE_LIMIT,
            "discarded": self._sequence - len(self._events),
            "events": list(self._events),
        }


active_trace: ContextVar[DiagnosticTrace | None] = ContextVar("diagnostic_trace", default=None)


def trace_event(event: str, **details: TraceValue) -> None:
    trace = active_trace.get()
    if trace is not None:
        trace.record(event, **details)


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
