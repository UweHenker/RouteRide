"""#242: Stop over HTTP is not queued behind a pending Click connect (ADR 0016)."""

import asyncio
import threading

from fastapi.testclient import TestClient
from test_sessions_api import FIXTURE, HEADERS, action
from test_training_engine import ManualClock, pulse

from routeride.adapters.mock_trainer import MockTrainer
from routeride.application.click import ClickService
from routeride.application.training import SessionManager, TrainingEngine
from routeride.main import create_app

STOP_BUDGET_S = 2.0
CLICK_ENTRY_WAIT_S = 5.0
JOIN_WAIT_S = 5.0
# Real-time wait for the next mock sample with a manual clock (see test_sessions_api).
MANUAL_CLOCK_TELEMETRY_WAIT_S = 60.0


class BlockedClickTransport:
    """Fake Bluetooth transport: discovery hangs until the test releases it. No hardware."""

    def __init__(self, entered: threading.Event, release: asyncio.Event) -> None:
        self.entered = entered
        self.release = release

    async def discover(self):
        self.entered.set()
        await self.release.wait()
        raise OSError("released by test")

    async def disconnect(self) -> None:
        return None


def test_stop_is_not_held_by_blocked_click_connect():
    clock = ManualClock()

    def factory(profile, name):
        return TrainingEngine(profile, name, MockTrainer(clock=clock), clock,
                              telemetry_wait_s=MANUAL_CLOCK_TELEMETRY_WAIT_S)

    entered = threading.Event()
    release = asyncio.Event()
    click = ClickService(
        bluetooth_enabled=True,
        transport_factory=lambda: BlockedClickTransport(entered, release),
    )
    app = create_app(SessionManager(factory), click_service=click)
    connect_replies: list = []
    stop_replies: list = []

    async def release_click() -> None:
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

        connect_thread = threading.Thread(
            target=lambda: connect_replies.append(client.post("/api/v1/click/connect")),
        )
        stop_thread = threading.Thread(
            target=lambda: stop_replies.append(action(client, session_id, "stop")),
        )
        try:
            connect_thread.start()
            assert entered.wait(CLICK_ENTRY_WAIT_S), "Click connect never reached Bluetooth"
            stop_thread.start()
            stop_thread.join(STOP_BUDGET_S)
            # Without the fix the Stop waits for the connect's write lock and stays alive here.
            assert not stop_thread.is_alive(), "Stop waited behind the blocked Click connect"
            assert connect_replies == [], "Click connect must still be pending during Stop"
            assert stop_replies[0].status_code == 200
            assert stop_replies[0].json()["state"] == "finished"
        finally:
            client.portal.call(release_click)
            connect_thread.join(JOIN_WAIT_S)
            stop_thread.join(JOIN_WAIT_S)
        assert connect_replies[0].status_code == 409
