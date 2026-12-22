"""Simulation without trainer in time lapse (#216, ADR 0052). No hardware, no network."""

import asyncio
import time
import typing
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_training import segment

from routeride.adapters.mock_trainer import MockTrainer
from routeride.api.sessions import SimulationSpeed
from routeride.application.clock import RealtimeClock, ScaledClock
from routeride.application.training import (
    SIMULATION_SAMPLE_TIMEOUT_S,
    SessionConflict,
    TrainingEngine,
    create_simulation_engine,
)
from routeride.domain.simulation import SIMULATION_SPEEDS, InvalidSimulationSpeed, validate_speed
from routeride.domain.training import Phase
from routeride.main import create_app

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures/gpx/synthetic-training.gpx"
HEADERS = {"content-type": "application/gpx+xml"}


class FakeReal:
    def __init__(self) -> None:
        self.now_s = 100.0

    def __call__(self) -> float:
        return self.now_s


def test_api_speeds_match_the_domain():
    assert typing.get_args(SimulationSpeed) == SIMULATION_SPEEDS


@pytest.mark.parametrize("bad", [0, 3, 20, -1, True, 2.0, "5", None])
def test_only_the_offered_speeds_are_valid(bad):
    with pytest.raises(InvalidSimulationSpeed):
        validate_speed(bad)
    assert [validate_speed(speed) for speed in SIMULATION_SPEEDS] == [1, 2, 5, 10]


def test_scaled_clock_runs_faster_and_stays_continuous_on_speed_changes():
    real = FakeReal()
    clock = ScaledClock(5, real_s=real)
    start = clock.now_s()
    real.now_s += 2
    assert clock.now_s() - start == pytest.approx(10)
    clock.set_speed(1)
    assert clock.now_s() - start == pytest.approx(10)  # no jump at the change
    real.now_s += 3
    assert clock.now_s() - start == pytest.approx(13)
    with pytest.raises(InvalidSimulationSpeed):
        clock.set_speed(4)
    assert clock.speed == 1


def test_scaled_clock_wait_follows_a_speed_change_during_the_wait():
    async def scenario() -> float:
        clock = ScaledClock(1)
        started = time.monotonic()
        waiting = asyncio.create_task(clock.wait(2.0))
        await asyncio.sleep(0.05)
        clock.set_speed(10)
        await waiting
        return time.monotonic() - started

    # 2 virtual seconds: about 0.05 s at 1x, the rest at 10x, far below 2 s of real time.
    assert asyncio.run(scenario()) < 0.6


def test_simulation_engine_rides_in_time_lapse_on_the_mock_trainer_only():
    async def scenario() -> None:
        engine = create_simulation_engine(segment(0.05), "Simulation", 10)
        try:
            ready = await engine.prepare()
            assert ready.state == Phase.READY
            assert (ready.simulation_speed, ready.trainer_type) == (10, "mock")
            assert ready.recording_status == "disabled"
            assert ready.sample_timeout_s == SIMULATION_SAMPLE_TIMEOUT_S
            # Like every ride, the start needs a fresh sample of the virtual rider first.
            with pytest.raises(SessionConflict):
                await engine.action("start")
            for _ in range(50):
                if engine.snapshot().power_w is not None:
                    break
                await asyncio.sleep(0.02)
            await engine.action("start")
            await asyncio.sleep(0.6)
            running = engine.snapshot()
            assert running.state == Phase.RUNNING
            assert running.elapsed_s >= 3  # about 6 virtual seconds in 0.6 s of real time
            assert running.distance_m > 0
            slower = await engine.set_simulation_speed(2)
            assert slower.simulation_speed == 2
            paused = await engine.action("pause")
            assert paused.state == Phase.PAUSED
            assert (await engine.set_simulation_speed(5)).simulation_speed == 5
            stopped = await engine.action("stop")
            assert stopped.state == Phase.FINISHED
            with pytest.raises(SessionConflict):
                await engine.set_simulation_speed(1)
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_real_rides_have_no_simulation_speed():
    async def scenario() -> None:
        clock = RealtimeClock()
        engine = TrainingEngine(segment(), "Mock", MockTrainer(clock=clock), clock)
        try:
            assert engine.snapshot().simulation_speed is None
            assert not engine.simulation
            with pytest.raises(SessionConflict):
                await engine.set_simulation_speed(5)
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_simulation_clock_must_belong_to_a_mock_ride():
    clock = ScaledClock(1)
    with pytest.raises(ValueError):
        TrainingEngine(segment(), "x", MockTrainer(clock=clock), RealtimeClock(),
                       simulation_clock=clock)
    with pytest.raises(ValueError):
        TrainingEngine(segment(), "x", MockTrainer(clock=clock), clock, simulation_clock=clock,
                       trainer_type="ble_gear")


@pytest.fixture
def client(tmp_path):
    app = create_app(library_path=tmp_path / "routes.sqlite3")
    with TestClient(app) as client:
        yield client
        current = client.get("/api/v1/sessions/current").json()
        if current and current["state"] in {"ready", "running", "paused"}:
            client.post(f"/api/v1/sessions/{current['id']}/actions", json={"action": "stop"})


def simulate(client, **params):
    return client.post("/api/v1/sessions", params={"track_index": 0, "segment_index": 0,
                                                   "simulation": "true", **params},
                       content=FIXTURE.read_bytes(), headers=HEADERS)


def test_api_simulation_is_not_recorded_and_leaves_the_library_alone(client):
    created = simulate(client, simulation_speed=5)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["simulation_speed"] == 5
    assert (body["trainer_type"], body["recording_status"]) == ("mock", "disabled")
    assert body["route_id"] is None
    assert client.get("/api/v1/routes").json()["routes"] == []
    session_id = body["id"]
    for _ in range(100):
        if client.get(f"/api/v1/sessions/{session_id}").json()["power_w"] is not None:
            break
        time.sleep(0.02)
    base = f"/api/v1/sessions/{session_id}"
    assert client.post(base + "/actions", json={"action": "start"}).status_code == 200
    changed = client.put(base + "/simulation-speed", json={"speed": 10})
    assert changed.status_code == 200 and changed.json()["simulation_speed"] == 10
    assert client.put(base + "/simulation-speed", json={"speed": 3}).status_code == 422
    assert client.post(f"/api/v1/sessions/{session_id}/save").status_code != 202
    client.post(f"/api/v1/sessions/{session_id}/actions", json={"action": "stop"})
    assert client.get("/api/v1/history").json()["sessions"] == []
    # Nothing to continue: "Letzte Fahrt fortsetzen" ignores simulations (no recording at all).
    assert client.get("/api/v1/history/resume").json() is None


def test_api_rejects_a_simulation_with_a_trainer_and_unknown_speeds(client):
    trainer = str(uuid.uuid4())
    assert simulate(client, trainer_id=trainer).status_code == 422
    assert simulate(client, simulation_speed=3).status_code == 422
    route = client.post("/api/v1/sessions/from-route", json={
        "route_id": str(uuid.uuid4()), "trainer_id": trainer, "simulation": True})
    assert route.status_code == 422


def test_api_speed_only_for_simulations(client):
    real = client.post("/api/v1/sessions", params={"track_index": 0, "segment_index": 0},
                       content=FIXTURE.read_bytes(), headers=HEADERS).json()
    assert real["simulation_speed"] is None and real["recording_status"] != "disabled"
    refused = client.put(f"/api/v1/sessions/{real['id']}/simulation-speed", json={"speed": 5})
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "simulation_speed_unavailable"
    unknown = client.put("/api/v1/sessions/unknown/simulation-speed", json={"speed": 5})
    assert unknown.status_code == 404


def test_api_simulation_from_a_saved_route(client):
    saved = client.post("/api/v1/routes/saved", content=FIXTURE.read_bytes(), headers=HEADERS)
    assert saved.status_code == 201, saved.text
    route_id = saved.json()["route"]["id"]
    created = client.post("/api/v1/sessions/from-route", json={
        "route_id": route_id, "simulation": True, "simulation_speed": 2})
    assert created.status_code == 201
    body = created.json()
    assert (body["simulation_speed"], body["recording_status"]) == (2, "disabled")


def test_virtual_rider_cadence_follows_speed_and_gear():
    from math import pi

    from routeride.domain.simulation import (
        MAX_PEDALLING_CADENCE_RPM,
        SIMULATION_RIDER_POWER_W,
        rider_inputs,
    )

    wheel_m = 0.35
    # 2 m/s in a ratio of 1 needs 2 / (2 pi 0.35) turns per second.
    power, cadence = rider_inputs(2.0, 1.0, wheel_m)
    assert power == SIMULATION_RIDER_POWER_W
    assert cadence == pytest.approx(2.0 * 60 / (2 * pi * wheel_m))
    # A harder gear at the same speed means a lower cadence.
    assert rider_inputs(8.0, 3.0, wheel_m)[1] < rider_inputs(8.0, 2.0, wheel_m)[1]
    # Standing still: no cadence yet, the rider pushes off with the usual power.
    assert rider_inputs(0.0, 2.0, wheel_m) == (SIMULATION_RIDER_POWER_W, 0.0)
    # Too fast to pedal: the virtual rider coasts.
    too_fast_mps = (MAX_PEDALLING_CADENCE_RPM + 1) / 60 * 2 * pi * wheel_m
    assert rider_inputs(too_fast_mps, 1.0, wheel_m) == (0.0, 0.0)
    for bad in ((-1.0, 1.0, wheel_m), (1.0, 0.0, wheel_m), (1.0, 1.0, 0.0)):
        with pytest.raises(ValueError):
            rider_inputs(*bad)


def test_simulation_shifts_with_the_automatic_gearbox():
    async def scenario() -> None:
        engine = create_simulation_engine(segment(0.05), "Simulation", 10)
        try:
            ready = await engine.prepare()
            assert (ready.gear.shift_mode, ready.gear.load_strategy) == ("auto", "mock_gear")
            for _ in range(50):
                if engine.snapshot().power_w is not None:
                    break
                await asyncio.sleep(0.02)
            await engine.action("start")
            gears = set()
            cadences = []
            for _ in range(30):
                await asyncio.sleep(0.1)
                snapshot = engine.snapshot()
                gears.add(snapshot.gear.number)
                if snapshot.cadence_rpm is not None:
                    cadences.append(snapshot.cadence_rpm)
            # Speeding up from standstill on the flat: the automatic shifts up from the start gear
            # and the cadence of the virtual rider is no longer a fixed 80 rpm.
            assert len(gears) > 1 and max(gears) > ready.gear.start_gear
            assert len({round(c) for c in cadences}) > 1
            assert all(0 <= c <= 120 for c in cadences)
            assert engine.snapshot().state == Phase.RUNNING
        finally:
            await engine.close()

    asyncio.run(scenario())
