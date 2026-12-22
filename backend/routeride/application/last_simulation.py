"""End position of the last simulation for "Letzte Fahrt fortsetzen" (#227, ADR 0052 Nachtrag).

Simulations are not recorded in the training history (#216). To continue after one, the backend
keeps only its route and end position in one small JSON file in the data folder; the next
simulation replaces it. No samples, no summary, no coordinates.
"""

import json
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

from routeride.application.history import utc_now
from routeride.diagnostic_trace import DiagnosticTrace

if TYPE_CHECKING:
    from routeride.application.training import SessionSnapshot

FIELDS = ("id", "route_id", "route_name", "track_index", "segment_index", "start_offset_m",
          "length_m", "distance_m", "status", "ended_at")


def simulation_status(state: str, reason: str) -> str:
    """The history status a recorded ride with this end would have (ADR 0048 resume rules)."""
    if state == "finished":
        return "completed" if reason == "completed" else "stopped"
    return {"fault": "fault", "disconnected": "interrupted"}.get(state, "stopped")


class LastSimulationStore:
    def __init__(self, path: Path, trace: DiagnosticTrace | None = None) -> None:
        self.path = path
        self.trace = trace

    def save(self, snapshot: "SessionSnapshot") -> None:
        """Remember where a simulation ended; a failure is logged, the ride is not affected."""
        record = {
            "id": snapshot.id, "route_id": snapshot.route_id, "route_name": snapshot.route_name,
            "track_index": snapshot.track_index, "segment_index": snapshot.segment_index,
            "start_offset_m": snapshot.start_offset_m, "length_m": snapshot.length_m,
            "distance_m": snapshot.distance_m,
            "status": simulation_status(str(snapshot.state), snapshot.reason),
            "ended_at": utc_now(),
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(record, allow_nan=False), encoding="utf-8")
            os.replace(temporary, self.path)
        except (OSError, ValueError) as error:
            self._record("last_simulation_failed", error=type(error).__name__)
            return
        self._record("last_simulation_saved", status=record["status"],
                     distance_m=round(snapshot.distance_m))

    def load(self) -> dict[str, Any] | None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as error:
            self._record("last_simulation_unreadable", error=type(error).__name__)
            return None
        if not isinstance(data, dict) or any(key not in data for key in FIELDS):
            self._record("last_simulation_unreadable", error="fields")
            return None
        return data

    def _record(self, event: str, **details: str | int) -> None:
        if self.trace is not None:
            self.trace.record(event, **details)
