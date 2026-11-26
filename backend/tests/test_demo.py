import asyncio
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from routeride.adapters.mock_trainer import MockTrainer
from routeride.application.demo import DemoSession
from routeride.domain.trainer import TelemetryValues
from routeride.main import create_app


class TickClock:
    def __init__(self) -> None:
        self.ticks: asyncio.Queue[None] = asyncio.Queue()
        self.now = 0.0

    def now_s(self) -> float:
        return self.now

    async def wait(self, interval_s: float) -> None:
        await self.ticks.get()
        self.now += interval_s


async def eventually(predicate: Callable[[], bool]) -> None:
    async def wait() -> None:
        while not predicate():
            await asyncio.sleep(0)
    await asyncio.wait_for(wait(), timeout=2)


def test_demo_api_connect_grade_stop_fault_reconnect_disconnect() -> None:
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/demo").json()["state"] == "disconnected"
        connected = client.post("/api/v1/demo/actions", json={"action": "connect"})
        assert connected.status_code == 200
        assert connected.json()["state"] == "connected"
        applied = client.post(
            "/api/v1/demo/actions", json={"action": "simulation", "grade_pct": 4.5}
        )
        assert applied.json()["grade_pct"] == 4.5
        stopped = client.post("/api/v1/demo/actions", json={"action": "stop"})
        assert stopped.json()["grade_pct"] is None
        assert stopped.json()["state"] == "connected"
        fault = client.post("/api/v1/demo/actions", json={"action": "fault"})
        assert fault.json()["state"] == "fault"
        assert fault.json()["grade_pct"] is None
        assert client.post(
            "/api/v1/demo/actions", json={"action": "simulation", "grade_pct": 2}
        ).status_code == 409
        reconnected = client.post("/api/v1/demo/actions", json={"action": "connect"})
        assert reconnected.json()["state"] == "connected"
        assert reconnected.json()["grade_pct"] is None
        assert reconnected.json()["sample_count"] == 0
        for _ in range(2):
            assert client.post(
                "/api/v1/demo/actions", json={"action": "disconnect"}
            ).json()["state"] == "disconnected"


@pytest.mark.parametrize("payload", [
    {"action": "simulation"},
    {"action": "simulation", "grade_pct": 10.1},
    {"action": "simulation", "grade_pct": -10.1},
    {"action": "simulation", "grade_pct": "NaN"},
    {"action": "connect", "grade_pct": 2},
    {"action": "hardware"},
    {"action": "connect", "device_id": "real-device"},
])
def test_api_rejects_invalid_commands_without_connecting(payload: dict) -> None:
    with TestClient(create_app()) as client:
        assert client.post("/api/v1/demo/actions", json=payload).status_code == 422
        assert client.get("/api/v1/demo").json()["state"] == "disconnected"


@pytest.mark.parametrize("action", ["simulation", "stop", "fault"])
def test_disconnected_commands_are_rejected(action: str) -> None:
    with TestClient(create_app()) as client:
        payload = {"action": action}
        if action == "simulation":
            payload["grade_pct"] = 0
        response = client.post("/api/v1/demo/actions", json=payload)
        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "demo_action_rejected"


def test_api_state_is_per_application_and_shutdown_cleans_up() -> None:
    app = create_app()
    with TestClient(app) as first:
        first.post("/api/v1/demo/actions", json={"action": "connect"})
        with TestClient(create_app()) as second:
            assert second.get("/api/v1/demo").json()["state"] == "disconnected"
    assert app.state.demo_session.snapshot().state == "disconnected"


def test_reader_is_independent_of_poll_count_and_preserves_unknown_values() -> None:
    async def scenario() -> None:
        clock = TickClock()
        trainer = MockTrainer(clock=clock, script=(TelemetryValues(None, 5, None),))
        demo = DemoSession(trainer)
        try:
            await demo.action("connect")
            for _ in range(20):
                assert demo.snapshot().sample_count == 0
            clock.ticks.put_nowait(None)
            await eventually(lambda: demo.snapshot().sample_count == 1)
            state = demo.snapshot()
            assert state.power_w is None
            assert state.speed_mps == 5
            assert state.cadence_rpm is None
            assert state.sample_age_s is not None
            assert state.sample_age_s >= 0
            await demo.action("simulation", 5)
            await demo.action("connect")  # Must not start another reader or clear load.
            assert demo.snapshot().grade_pct == 5
            await demo.action("stop")
            assert demo.snapshot().grade_pct is None
            assert demo.snapshot().speed_mps == 5
        finally:
            await demo.close()
        assert not trainer.connected

    asyncio.run(scenario())


def test_reader_handles_scripted_disconnect_without_restoring_load() -> None:
    async def scenario() -> None:
        clock = TickClock()
        demo = DemoSession(MockTrainer(clock=clock, disconnect_after_samples=1))
        try:
            await demo.action("connect")
            await demo.action("simulation", 2)
            clock.ticks.put_nowait(None)
            await eventually(lambda: demo.snapshot().state == "fault")
            assert demo.snapshot().sample_count == 1
            assert demo.snapshot().grade_pct is None
            with pytest.raises(ValueError):
                await demo.action("simulation", 2)
            await demo.action("connect")
            assert demo.snapshot().state == "connected"
            assert demo.snapshot().grade_pct is None
        finally:
            await demo.close()

    asyncio.run(scenario())


def test_missing_telemetry_times_out_and_cleanup_finishes() -> None:
    async def scenario() -> None:
        trainer = MockTrainer(clock=TickClock())
        demo = DemoSession(trainer, sample_timeout_s=0.01)
        await demo.action("connect")
        await eventually(lambda: demo.snapshot().state == "fault")
        assert not trainer.connected
        assert demo.snapshot().grade_pct is None
        await asyncio.wait_for(demo.close(), timeout=2)

    asyncio.run(scenario())
