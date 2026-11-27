"""Immutable history messages and storage limits, independent of trainer/API."""

from dataclasses import dataclass

MAX_HISTORY_SAMPLES = 100_000
HISTORY_QUEUE_SIZE = 256
PREVIEW_POINTS = 1000
TERMINAL_HISTORY = {"completed", "stopped", "fault", "interrupted", "recording_error"}


class HistoryUnavailable(Exception):
    pass


class HistoryNotFound(Exception):
    pass


@dataclass(frozen=True)
class HistoryRecord:
    session_id: str
    sequence: int
    recorded_at: str
    status: str
    reason: str
    metadata_json: str
    sample_json: str
