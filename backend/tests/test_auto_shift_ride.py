"""Automatikgetriebe in der Trainings-Engine (ADR 0023), mit Fake-FTMS-Trainer."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from test_ftms_gears import sample
from test_real_ride_load import climb, wire_targets
from test_sessions_api import prepare

from routeride.application.training import AutoShiftActive, SessionConflict
from routeride.main import create_app


async def ride_auto(height=200):
    engine, transport, clock = await climb(height)
    await engine.configure_shift_mode("auto")
    return engine, transport, clock


def test_high_cadence_shifts_up_and_load_follows():
    async def scenario():
        engine, transport, clock = await ride_auto()
        try:
            gears = []
            for _ in range(8):
                snapshot = await sample(engine, clock, cadence=105)
                gears.append(snapshot.gear.number)
            assert gears[0] == 12
            assert gears[-1] > 12
            assert snapshot.gear.input_source == "auto"
            assert snapshot.gear.shift_mode == "auto"
            # One gear at most per 1.5 s, two seconds of dwell first.
            assert all(b - a in {0, 1} for a, b in zip(gears, gears[1:], strict=False))
            assert max(wire_targets(transport)) <= 300
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_low_cadence_on_climb_shifts_down():
    async def scenario():
        engine, _, clock = await ride_auto()
        try:
            for _ in range(8):
                snapshot = await sample(engine, clock, cadence=65)
            assert snapshot.gear.number < 12
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_cadence_in_band_keeps_gear():
    async def scenario():
        engine, _, clock = await ride_auto()
        try:
            for cadence in [82, 90, 94, 85, 88, 91, 83, 87] * 2:
                snapshot = await sample(engine, clock, cadence=cadence)
            assert snapshot.gear.number == 12
            assert snapshot.gear.input_source is None
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_plus_minus_move_the_band_instead_of_the_gear():
    async def scenario():
        engine, _, clock = await ride_auto()
        try:
            await engine.change_gear(direction=1, source="click")
            snapshot = await sample(engine, clock, cadence=88)
            assert snapshot.gear.cadence_band == (75.0, 90.0)
            assert snapshot.gear.number == 12
            assert snapshot.gear.input_source == "click"
            await engine.change_gear(direction=-1)
            await engine.change_gear(direction=-1)
            assert engine.snapshot().gear.cadence_band == (85.0, 100.0)
            with pytest.raises(AutoShiftActive):
                await engine.change_gear(number=5)
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_manual_mode_never_shifts_by_itself():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            for _ in range(8):
                snapshot = await sample(engine, clock, cadence=110)
            assert snapshot.gear.number == 12
            assert snapshot.gear.shift_mode == "manual"
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_paused_ride_does_not_shift():
    async def scenario():
        engine, _, clock = await ride_auto()
        try:
            await engine.action("pause")
            for _ in range(6):
                snapshot = await sample(engine, clock, cadence=110)
            assert snapshot.gear.number == 12
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_api_switches_mode_and_rejects_auto_without_gear_load():
    with TestClient(create_app()) as client:
        session = prepare(client).json()
        path = f"/api/v1/sessions/{session['id']}"
        assert session["gear"]["shift_mode"] == "manual"
        assert session["gear"]["cadence_band"] == [80.0, 95.0]
        refused = client.put(f"{path}/shift-mode", json={"mode": "auto"})
        assert refused.status_code == 409
        assert refused.json()["detail"]["code"] == "shift_mode_unavailable"
        assert client.put(f"{path}/load-mode", json={"mode": "mock_gear"}).status_code == 200
        auto = client.put(f"{path}/shift-mode", json={"mode": "auto"})
        assert auto.status_code == 200
        assert auto.json()["gear"]["shift_mode"] == "auto"
        blocked = client.post(f"{path}/gear", json={"number": 3})
        assert blocked.status_code == 409
        assert blocked.json()["detail"]["code"] == "auto_shift_active"
        moved = client.post(f"{path}/gear", json={"direction": 1})
        assert moved.json()["gear"]["cadence_band"] == [75.0, 90.0]
        assert client.put(f"{path}/shift-mode", json={"mode": "bogus"}).status_code == 422
        back = client.put(f"{path}/load-mode", json={"mode": "simulation"})
        assert back.json()["gear"]["shift_mode"] == "manual"


def test_shift_mode_conflict_is_a_session_conflict():
    assert issubclass(AutoShiftActive, SessionConflict)
