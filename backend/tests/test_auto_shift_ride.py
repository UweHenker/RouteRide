"""Automatikgetriebe nach Leistung in der Trainings-Engine (ADR 0023), mit Fake-FTMS-Trainer.

Start immer in Automatik (Ziel ca. 100 W, 60–90 U/min). Ein manueller Schaltvorgang übersteuert sie;
nach 15 s ohne Schalten oder nach 2 s über 90 U/min übernimmt die Automatik wieder und wählt sofort
den passenden Gang. Der Anstieg von climb(200) verlangt in Gang 10 deutlich mehr als 100 W.
"""

import asyncio

from fastapi.testclient import TestClient
from test_ftms_gears import sample
from test_real_ride_load import climb, wire_targets
from test_sessions_api import prepare

from routeride.main import create_app


def test_ride_starts_in_automatic_mode_with_power_target():
    async def scenario():
        engine, _, _ = await climb(200)
        try:
            gear = engine.snapshot().gear
            assert (gear.shift_mode, gear.auto_resume_s) == ("auto", None)
            assert (gear.cadence_band, gear.target_power_w) == ((60.0, 90.0), 100.0)
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_climb_shifts_lighter_towards_100_w():
    async def scenario():
        engine, transport, clock = await climb(200)
        try:
            gears = []
            for _ in range(20):
                snapshot = await sample(engine, clock, cadence=80)
                gears.append(snapshot.gear.number)
            assert gears[0] == 10 and gears[-1] < 10
            assert snapshot.gear.input_source == "auto"
            # One gear at most per 1.5 s after two seconds of dwell.
            assert all(a - b in {0, 1} for a, b in zip(gears, gears[1:], strict=False))
            assert max(wire_targets(transport)) <= 300
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_cadence_above_90_shifts_heavier_even_on_a_climb():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            for _ in range(4):
                snapshot = await sample(engine, clock, cadence=96)
            assert snapshot.gear.number == 11
            assert snapshot.gear.input_source == "auto"
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_manual_shift_overrides_for_15_s_then_automatic_matches_at_once():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            await sample(engine, clock, cadence=80)
            await engine.change_gear(direction=1, source="click")
            gear = engine.snapshot().gear
            assert (gear.number, gear.shift_mode, gear.input_source) == (11, "manual", "click")
            assert gear.auto_resume_s == 15.0
            for _ in range(10):
                snapshot = await sample(engine, clock, cadence=80)
            assert (snapshot.gear.number, snapshot.gear.shift_mode) == (11, "manual")
            assert snapshot.gear.auto_resume_s == 5.0
            # Another manual shift restarts the 15 s.
            await engine.change_gear(direction=-1)
            assert engine.snapshot().gear.auto_resume_s == 15.0
            for _ in range(14):
                snapshot = await sample(engine, clock, cadence=80)
            assert (snapshot.gear.shift_mode, snapshot.gear.number) == ("manual", 10)
            snapshot = await sample(engine, clock, cadence=80)
            assert snapshot.gear.shift_mode == "auto"
            assert snapshot.gear.auto_resume_s is None
            # The climb needs far less than gear 10 for 100 W: several gears at once.
            assert snapshot.gear.number <= 10
            assert snapshot.gear.input_source == "auto"
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_cadence_above_90_ends_the_manual_override_early():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            await sample(engine, clock, cadence=80)
            await engine.change_gear(number=5)
            first = await sample(engine, clock, cadence=95)
            second = await sample(engine, clock, cadence=95)
            assert (first.gear.shift_mode, second.gear.shift_mode) == ("manual", "manual")
            third = await sample(engine, clock, cadence=95)
            assert third.gear.shift_mode == "auto"
            assert third.gear.number >= 6
            assert third.gear.input_source == "auto"
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_short_fast_spike_keeps_the_manual_override():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            await sample(engine, clock, cadence=80)
            await engine.change_gear(number=5)
            for cadence in [95, 80, 95, 80, 95, 80]:
                snapshot = await sample(engine, clock, cadence=cadence)
            assert (snapshot.gear.shift_mode, snapshot.gear.number) == ("manual", 5)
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
            assert snapshot.gear.number == 10
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_api_mock_route_simulation_is_manual_gear_load_is_automatic():
    with TestClient(create_app()) as client:
        session = prepare(client).json()
        path = f"/api/v1/sessions/{session['id']}"
        assert session["gear"]["shift_mode"] == "manual"
        assert session["gear"]["target_power_w"] == 100.0
        auto = client.put(f"{path}/load-mode", json={"mode": "mock_gear"}).json()
        assert auto["gear"]["shift_mode"] == "auto"
        manual = client.post(f"{path}/gear", json={"direction": 1}).json()
        assert manual["gear"]["shift_mode"] == "manual"
        assert 14 < manual["gear"]["auto_resume_s"] <= 15
