"""ADR 0021 ride mode: faster build-up, coasting hold, ±10 % grade, all via a fake FTMS link."""

import asyncio
from math import pi

import pytest
from test_ftms_gears import PowerTransport, sample
from test_training import segment
from test_training_engine import ManualClock

from routeride.adapters.ftms_trainer import FTMSTrainer
from routeride.application.training import TrainingEngine
from routeride.domain.load_strategy import FTMS_GEAR_LOAD_LIMITS
from routeride.domain.ride_load import resume_power_w


async def climb(height):
    """About 1.1 km; height 200 is roughly 9 %, height 260 roughly 14 %."""
    transport = PowerTransport()
    clock = ManualClock()
    trainer = FTMSTrainer(transport, power_mode=True, defer_control=True, command_timeout_s=0.05)
    engine = TrainingEngine(segment(length_deg=0.01, height=height), "Climb", trainer, clock,
                            device_id="fake:ftms", trainer_type="ble_gear")
    await engine.prepare()
    await sample(engine, clock)
    await engine.action("start")
    return engine, transport, clock


def wire_targets(transport):
    return [int.from_bytes(c[1:], "little", signed=True) for c in transport.sent_commands
            if c[0] == 5]


def test_load_builds_from_zero_to_200_w_in_about_ten_seconds():
    async def scenario():
        engine, transport, clock = await climb(200)
        try:
            targets = []
            for _ in range(14):
                targets.append((await sample(engine, clock)).load.target_power_w)
            reached = next(i + 1 for i, w in enumerate(targets) if w >= 200)
            assert 9 <= reached <= 11, targets
            steps = [b - a for a, b in zip([0.0, *targets], targets, strict=False)]
            assert max(steps) <= 20 + 1e-9  # Power ramp 20 W/s governs, not the torque ramp.
            assert max(wire_targets(transport)) <= 300
        finally:
            await engine.close()
    asyncio.run(scenario())


@pytest.mark.parametrize("coast_s,resumes_at_held", [(5, True), (11, False)])
def test_short_coasting_resumes_at_the_held_load_long_coasting_from_zero(coast_s,
                                                                         resumes_at_held):
    async def scenario():
        engine, transport, clock = await climb(200)
        try:
            for _ in range(5):
                held = (await sample(engine, clock)).load.target_power_w
            assert 80 <= held <= 100
            for _ in range(coast_s):
                coast = await sample(engine, clock, cadence=0, power=0)
                assert coast.state == "running" and coast.load.target_power_w == 0
            resumed = (await sample(engine, clock)).load.target_power_w
            if resumes_at_held:
                assert held < resumed <= held + 20
            else:
                assert 0 < resumed <= 20
            assert wire_targets(transport)[-1] == int(resumed)
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_pause_clears_the_coasting_hold():
    async def scenario():
        engine, _, clock = await climb(200)
        try:
            for _ in range(5):
                await sample(engine, clock)
            await sample(engine, clock, cadence=0, power=0)
            await engine.action("pause")
            await sample(engine, clock, cadence=0, power=0)
            await engine.action("resume")
            assert (await sample(engine, clock)).load.target_power_w <= 20
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_resume_power_is_capped_by_torque_at_low_cadence():
    omega_25_rpm = 25 / 60 * 2 * pi
    assert resume_power_w(held_power_w=250, coasting_s=3, cadence_rpm=25) == pytest.approx(
        FTMS_GEAR_LOAD_LIMITS.max_torque_nm * omega_25_rpm)
    assert resume_power_w(held_power_w=100, coasting_s=10, cadence_rpm=90) == 100
    assert resume_power_w(held_power_w=100, coasting_s=10.01, cadence_rpm=90) == 0
    with pytest.raises(ValueError):
        resume_power_w(held_power_w=-1, coasting_s=1, cadence_rpm=80)


def test_route_grade_above_ten_percent_is_clamped_and_shown():
    async def scenario():
        steep, _, steep_clock = await climb(260)
        mild, _, mild_clock = await climb(200)
        try:
            state = await sample(steep, steep_clock)
            assert state.grade_pct > 10
            assert "grade_limit" in state.load.limited_by
            assert "grade_limit" not in (await sample(mild, mild_clock)).load.limited_by
        finally:
            await steep.close()
            await mild.close()
    asyncio.run(scenario())
