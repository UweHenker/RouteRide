"""Automatikgetriebe nach Trittfrequenz in der Trainings-Engine (ADR 0023, ADR 0029).

Start immer in Automatik (Ziel ca. 85 U/min, Schaltschwellen 78/92 U/min). Ein manueller
Schaltvorgang hat Vorrang: höchstens 15 s, früher nach 2 s über 92 U/min. Während des Vorrangs
schaltet die Automatik nie; danach entscheidet sie sofort anhand der aktuellen Werte.
"""

import asyncio

from fastapi.testclient import TestClient
from test_ftms_gears import sample
from test_real_ride_load import climb, wire_targets
from test_sessions_api import prepare

from routeride.main import create_app


def test_ride_starts_in_automatic_mode_with_cadence_target():
    async def scenario():
        engine, _, _ = await climb(200)
        try:
            gear = engine.snapshot().gear
            assert (gear.shift_mode, gear.auto_resume_s, gear.number) == ("auto", None, 10)
            assert (gear.cadence_band, gear.target_power_w) == ((70.0, 92.0), 100.0)
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_steady_85_rpm_keeps_the_gear_even_on_a_climb():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            for _ in range(20):
                snapshot = await sample(engine, clock, cadence=85)
            assert snapshot.gear.number == 10
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_low_cadence_shifts_lighter():
    async def scenario():
        engine, transport, clock = await climb(200)
        try:
            gears = []
            for _ in range(8):
                snapshot = await sample(engine, clock, cadence=65)
                gears.append(snapshot.gear.number)
            assert gears[0] == 10 and gears[-1] < 10
            assert snapshot.gear.input_source == "auto"
            assert max(wire_targets(transport)) <= 300
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_cadence_above_92_shifts_heavier_even_on_a_climb():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            for _ in range(5):
                snapshot = await sample(engine, clock, cadence=100)
            assert snapshot.gear.number > 10
            assert snapshot.gear.input_source == "auto"
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_manual_gear_has_priority_for_10_s_then_automatic_decides_at_once():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            await sample(engine, clock, cadence=85)
            await engine.change_gear(direction=1, source="click")
            gear = engine.snapshot().gear
            assert (gear.number, gear.shift_mode, gear.input_source) == (11, "manual", "click")
            assert gear.auto_resume_s == 10.0
            # 65 rpm would shift lighter in automatic mode, but the manual gear has priority.
            for _ in range(9):
                snapshot = await sample(engine, clock, cadence=65)
            assert (snapshot.gear.number, snapshot.gear.shift_mode) == (11, "manual")
            assert snapshot.gear.auto_resume_s == 1.0
            # At 10 s the automatic gearbox returns and shifts at once (65 rpm for 9 s).
            snapshot = await sample(engine, clock, cadence=65)
            assert (snapshot.gear.shift_mode, snapshot.gear.auto_resume_s) == ("auto", None)
            assert snapshot.gear.number < 11
            assert snapshot.gear.input_source == "auto"
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_manual_shift_just_before_the_end_restarts_the_10_s():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            await sample(engine, clock, cadence=85)
            await engine.change_gear(direction=1)
            for _ in range(9):
                await sample(engine, clock, cadence=65)
            await engine.change_gear(direction=-1)
            assert engine.snapshot().gear.auto_resume_s == 10.0
            for _ in range(9):
                snapshot = await sample(engine, clock, cadence=65)
            assert (snapshot.gear.shift_mode, snapshot.gear.number) == ("manual", 10)
            snapshot = await sample(engine, clock, cadence=65)
            assert snapshot.gear.shift_mode == "auto" and snapshot.gear.number < 10
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_return_inside_the_band_keeps_the_manual_gear():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            await sample(engine, clock, cadence=85)
            await engine.change_gear(number=8)
            for _ in range(15):
                snapshot = await sample(engine, clock, cadence=84)
            assert (snapshot.gear.shift_mode, snapshot.gear.number) == ("auto", 8)
            for _ in range(10):
                snapshot = await sample(engine, clock, cadence=84)
            assert snapshot.gear.number == 8
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_cadence_above_92_ends_the_manual_override_early():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            await sample(engine, clock, cadence=85)
            await engine.change_gear(number=5)
            first = await sample(engine, clock, cadence=100)
            second = await sample(engine, clock, cadence=100)
            assert (first.gear.shift_mode, second.gear.shift_mode) == ("manual", "manual")
            third = await sample(engine, clock, cadence=100)
            assert third.gear.shift_mode == "auto"
            for _ in range(3):
                snapshot = await sample(engine, clock, cadence=100)
            assert snapshot.gear.number >= 6
            assert snapshot.gear.input_source == "auto"
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_implausible_cadence_holds_the_gear():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            for _ in range(6):
                snapshot = await sample(engine, clock, cadence=250)
            assert snapshot.gear.number == 10 and snapshot.state == "running"
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_short_fast_spike_keeps_the_manual_override():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            await sample(engine, clock, cadence=80)
            await engine.change_gear(number=5)
            for cadence in [100, 85, 100, 85, 100, 85]:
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
        assert 9 < manual["gear"]["auto_resume_s"] <= 10


# ADR 0040 (#165): the engine gives the gearbox the grade change on the next 40 m of the route.
def _ramp_engine(flat_m: float):
    """Flat for flat_m, then 300 m at 6 %; ble_gear with a fake FTMS link."""
    from test_ftms_gears import PowerTransport
    from test_grade_ahead import segment as profile_segment
    from test_training_engine import ManualClock

    from routeride.adapters.ftms_trainer import FTMSTrainer
    from routeride.application.training import TrainingEngine

    async def build():
        transport = PowerTransport()
        clock = ManualClock()
        trainer = FTMSTrainer(transport, power_mode=True, defer_control=True,
                              command_timeout_s=0.05)
        engine = TrainingEngine(profile_segment((flat_m, 0.0), (300, 6.0)), "Rampe", trainer,
                                clock, device_id="fake:ftms", trainer_type="ble_gear")
        await engine.prepare()
        await sample(engine, clock)
        await engine.action("start")
        return engine, clock
    return build()


def test_a_climb_ahead_shifts_lighter_below_80_rpm_before_the_road_rises():
    async def scenario(flat_m):
        engine, clock = await _ramp_engine(flat_m)
        try:
            snapshot = await sample(engine, clock, cadence=78)
            return snapshot.gear.number, snapshot.gear.input_source, snapshot.grade_pct
        finally:
            await engine.close()
    # 20 m before a 6 % climb: lighter at once, still on the flat. ADR 0044: the grade at the end
    # of the look-ahead counts (+6 points), so two gears instead of one.
    gear, source, grade = asyncio.run(scenario(20))
    assert (gear, source) == (8, "auto")
    assert grade == 0
    # The climb is 200 m away: 78 rpm stays inside the hysteresis (ADR 0037, below 70 rpm).
    assert asyncio.run(scenario(200))[0] == 10


def test_coasting_on_a_climb_preselects_a_light_gear_adr_0044():
    async def scenario():
        engine, _, clock = await climb(200)  # about 9 %
        try:
            for _ in range(6):
                await sample(engine, clock, cadence=85)
            before = engine.snapshot().gear.number
            for _ in range(4):
                snapshot = await sample(engine, clock, cadence=5)
            return before, snapshot
        finally:
            await engine.close()

    before, snapshot = asyncio.run(scenario())
    assert snapshot.gear.number < before and snapshot.gear.input_source == "auto"
    assert snapshot.state.value == "running"  # a gear choice only, nothing started or paused


def test_an_announced_climb_still_counts_once_the_rider_is_on_it_adr_0045():
    async def scenario():
        engine, clock = await _ramp_engine(30)
        try:
            snapshot = engine.snapshot()
            for _ in range(200):
                snapshot = await sample(engine, clock, cadence=85)
                if snapshot.distance_m > 40:
                    break
            assert 40 < snapshot.distance_m < 100  # on the 6 % climb
            before = snapshot.gear.number
            snapshot = await sample(engine, clock, cadence=75)
            return before, snapshot.gear.number
        finally:
            await engine.close()

    before, after = asyncio.run(scenario())
    assert after < before  # at once, not after the 8 s of the sustained rule
