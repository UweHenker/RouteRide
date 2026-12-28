"""#242: Stop over HTTP is not queued behind another pending write (ADR 0016)."""

import asyncio
import threading

from fastapi.testclient import TestClient
from test_sessions_api import FIXTURE, HEADERS, action
from test_training_engine import ManualClock, pulse

from routeride.adapters.mock_trainer import MockTrainer
from routeride.application.training import SessionManager, TrainingEngine
from routeride.main import create_app

STOP_BUDGET_S = 2.0
WRITE_ENTRY_WAIT_S = 5.0
JOIN_WAIT_S = 5.0
# Real-time wait for the next mock sample with a manual clock (see test_sessions_api).
MANUAL_CLOCK_TELEMETRY_WAIT_S = 60.0


def test_stop_is_not_held_by_a_blocked_write():
    clock = ManualClock()

    def factory(profile, name):
        return TrainingEngine(profile, name, MockTrainer(clock=clock), clock,
                              telemetry_wait_s=MANUAL_CLOCK_TELEMETRY_WAIT_S)

    entered = threading.Event()
    release = asyncio.Event()
    app = create_app(SessionManager(factory))
    write_replies: list = []
    stop_replies: list = []

    @app.post("/api/v1/test-blocked-write")
    async def blocked_write() -> dict[str, bool]:
        """Stands for any slow write request; it holds the write lock until released."""
        entered.set()
        await release.wait()
        return {"done": True}

    async def release_write() -> None:
        release.set()

    with TestClient(app) as client:
        created = client.post(
            "/api/v1/sessions",
            params={"track_index": 0, "segment_index": 0},
            content=FIXTURE.read_bytes(),
            headers=HEADERS,
        )
        assert created.status_code == 201
        session_id = created.json()["id"]
        client.portal.call(pulse, clock)
        assert action(client, session_id, "start").json()["state"] == "running"

        write_thread = threading.Thread(
            target=lambda: write_replies.append(client.post("/api/v1/test-blocked-write")),
        )
        stop_thread = threading.Thread(
            target=lambda: stop_replies.append(action(client, session_id, "stop")),
        )
        try:
            write_thread.start()
            assert entered.wait(WRITE_ENTRY_WAIT_S), "The blocked write never started"
            stop_thread.start()
            stop_thread.join(STOP_BUDGET_S)
            # Without the fix the Stop waits for the pending write lock and stays alive here.
            assert not stop_thread.is_alive(), "Stop waited behind the blocked write"
            assert write_replies == [], "The write must still be pending during Stop"
            assert stop_replies[0].status_code == 200
            assert stop_replies[0].json()["state"] == "finished"
        finally:
            client.portal.call(release_write)
            write_thread.join(JOIN_WAIT_S)
            stop_thread.join(JOIN_WAIT_S)
        assert write_replies[0].json() == {"done": True}
