"""ADR 0038: a prepared KICKR ride starts by itself when the rider pedals; never resumes."""

import asyncio

from test_ftms_gears import PowerTransport, sample
from test_training import segment
from test_training_engine import ManualClock

from routeride.adapters.ftms_trainer import FTMSTrainer
from routeride.application.training import TrainingEngine


async def ready(auto_start=True):
    transport = PowerTransport()
    clock = ManualClock()
    trainer = FTMSTrainer(transport, power_mode=True, defer_control=True, command_timeout_s=0.05)
    engine = TrainingEngine(segment(length_deg=0.01, height=0), "Flat", trainer, clock,
                            device_id="fake:ftms", trainer_type="ble_gear",
                            auto_start=auto_start)
    await engine.prepare()
    return engine, clock


def test_pedalling_two_seconds_starts_the_ride():
    async def scenario():
        engine, clock = await ready()
        try:
            assert (await sample(engine, clock, cadence=60, power=80)).state == "ready"
            assert (await sample(engine, clock, cadence=60, power=80)).state == "ready"
            assert (await sample(engine, clock, cadence=60, power=80)).state == "running"
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_slow_turning_or_a_break_does_not_start():
    async def scenario():
        engine, clock = await ready()
        try:
            for cadence in (30, 30, 30, 60, 0, 60, 60):  # below 40 rpm, then interrupted
                snapshot = await sample(engine, clock, cadence=cadence, power=50)
            assert snapshot.state == "ready"
            snapshot = await sample(engine, clock, cadence=60, power=50)
            assert snapshot.state == "running"
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_without_auto_start_the_ride_waits_for_the_button():
    async def scenario():
        engine, clock = await ready(auto_start=False)
        try:
            for _ in range(5):
                snapshot = await sample(engine, clock, cadence=80, power=120)
            assert snapshot.state == "ready"
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_a_paused_ride_is_never_resumed_by_pedalling():
    async def scenario():
        engine, clock = await ready()
        try:
            for _ in range(3):
                await sample(engine, clock, cadence=80, power=120)
            await engine.action("pause")
            for _ in range(5):
                snapshot = await sample(engine, clock, cadence=80, power=120)
            assert snapshot.state == "paused"
        finally:
            await engine.close()
    asyncio.run(scenario())
