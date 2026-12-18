"""Automatikgetriebe in der Trainings-Engine (ADR 0023), mit Fake-FTMS-Trainer.

Start immer in Automatik; ein manueller Schaltvorgang übersteuert sie, nach 30 s ohne manuelles
Schalten übernimmt die Automatik wieder.
"""

import asyncio

from fastapi.testclient import TestClient
from test_ftms_gears import sample
from test_real_ride_load import climb, wire_targets
from test_sessions_api import prepare

from routeride.main import create_app


def test_ride_starts_in_automatic_mode():
    async def scenario():
        engine, _, _ = await climb(200)
        try:
            gear = engine.snapshot().gear
            assert (gear.shift_mode, gear.auto_resume_s, gear.cadence_band) == (
                "auto", None, (80.0, 95.0))
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_high_cadence_shifts_up_and_load_follows():
    async def scenario():
        engine, transport, clock = await climb(200)
        try:
            gears = []
            for _ in range(8):
                snapshot = await sample(engine, clock, cadence=105)
                gears.append(snapshot.gear.number)
            assert gears[0] == 12 and gears[-1] > 12
            assert snapshot.gear.input_source == "auto"
            assert all(b - a in {0, 1} for a, b in zip(gears, gears[1:], strict=False))
            assert max(wire_targets(transport)) <= 300
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_low_cadence_on_climb_shifts_down():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            for _ in range(8):
                snapshot = await sample(engine, clock, cadence=65)
            assert snapshot.gear.number < 12
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_cadence_in_band_keeps_gear():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            for cadence in [82, 90, 94, 85, 88, 91, 83, 87] * 2:
                snapshot = await sample(engine, clock, cadence=cadence)
            assert snapshot.gear.number == 12
            assert snapshot.gear.input_source is None
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_manual_shift_overrides_for_30_s_then_automatic_resumes():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            await sample(engine, clock, cadence=88)
            await engine.change_gear(direction=1, source="click")
            gear = engine.snapshot().gear
            assert (gear.number, gear.shift_mode, gear.input_source) == (13, "manual", "click")
            assert gear.auto_resume_s == 30.0
            # High cadence for 20 s: the manual gear stays, no automatic shift.
            for _ in range(20):
                snapshot = await sample(engine, clock, cadence=110)
            assert (snapshot.gear.number, snapshot.gear.shift_mode) == (13, "manual")
            assert snapshot.gear.auto_resume_s == 10.0
            # Another manual shift restarts the 30 s.
            await engine.change_gear(direction=-1)
            assert engine.snapshot().gear.auto_resume_s == 30.0
            for _ in range(29):
                snapshot = await sample(engine, clock, cadence=110)
            assert snapshot.gear.shift_mode == "manual" and snapshot.gear.number == 12
            snapshot = await sample(engine, clock, cadence=110)
            assert snapshot.gear.shift_mode == "auto"
            assert snapshot.gear.auto_resume_s is None
            # Automatic mode starts its dwell anew after taking over.
            for _ in range(3):
                snapshot = await sample(engine, clock, cadence=110)
            assert snapshot.gear.number == 13
            assert snapshot.gear.input_source == "auto"
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_gear_number_selection_also_overrides():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            await engine.change_gear(number=5)
            gear = engine.snapshot().gear
            assert (gear.number, gear.shift_mode) == (5, "manual")
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_paused_ride_does_not_shift():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            await engine.action("pause")
            for _ in range(6):
                snapshot = await sample(engine, clock, cadence=110)
            assert snapshot.gear.number == 12
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_api_mock_route_simulation_is_manual_gear_load_is_automatic():
    with TestClient(create_app()) as client:
        session = prepare(client).json()
        path = f"/api/v1/sessions/{session['id']}"
        # Without gear-dependent load there is nothing to automate.
        assert session["gear"]["shift_mode"] == "manual"
        assert session["gear"]["auto_resume_s"] is None
        auto = client.put(f"{path}/load-mode", json={"mode": "mock_gear"}).json()
        assert auto["gear"]["shift_mode"] == "auto"
        manual = client.post(f"{path}/gear", json={"direction": 1}).json()
        assert manual["gear"]["shift_mode"] == "manual"
        assert 29 < manual["gear"]["auto_resume_s"] <= 30
        assert client.put(f"{path}/shift-mode", json={"mode": "auto"}).status_code in {404, 405}
