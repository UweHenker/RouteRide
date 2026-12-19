import asyncio

import pytest
from test_training import segment

from routeride.adapters.mock_trainer import MockTrainer
from routeride.application.training import SessionConflict, SessionManager, TrainingEngine
from routeride.domain.trainer import TelemetrySample, TelemetryValues, TrainerError
from routeride.domain.training import InvalidTransition, Phase


class ManualClock:
    def __init__(self):
        self.now = 0.0
        self.waiters = []

    def now_s(self):
        return self.now

    async def wait(self, duration):
        future = asyncio.get_running_loop().create_future()
        self.waiters.append((self.now + duration, future))
        await future

    def advance(self, duration):
        self.now += duration
        for deadline, future in self.waiters:
            if deadline <= self.now and not future.done():
                future.set_result(None)
        self.waiters = [(t, f) for t, f in self.waiters if not f.done()]


async def flush():
    for _ in range(20):
        await asyncio.sleep(0)


async def pulse(clock, duration=1):
    await flush()
    clock.advance(duration)
    await flush()


def setup(*, route=None, script=None, trainer_class=MockTrainer, **settings):
    clock = ManualClock()
    trainer = trainer_class(clock=clock, script=(TelemetryValues(),) if script is None else script)
    engine = TrainingEngine(route or segment(), "Synthetic", trainer, clock, **settings)
    return engine, trainer, clock


def test_start_pause_resume_excludes_paused_time_and_cleanup():
    async def scenario():
        engine, trainer, clock = setup()
        try:
            assert (await engine.prepare()).state == Phase.READY
            with pytest.raises(SessionConflict):
                await engine.action("start")
            await pulse(clock)
            await engine.action("start")
            await pulse(clock)
            before = engine.snapshot()
            paused = await engine.action("pause")
            assert paused.stop_confirmed
            assert trainer.last_simulation is None
            await pulse(clock, 100)
            assert engine.snapshot().distance_m == before.distance_m
            assert engine.snapshot().elapsed_s == before.elapsed_s
            await engine.action("resume")
            await pulse(clock)
            after = engine.snapshot()
            assert after.elapsed_s == pytest.approx(before.elapsed_s + 1)
            assert after.distance_m > before.distance_m
            final = await engine.action("stop")
            assert final.state == Phase.FINISHED and final.stop_confirmed
            assert not trainer.connected
            assert [e.phase for e in final.events] == [
                Phase.CONNECTING,
                Phase.READY,
                Phase.RUNNING,
                Phase.PAUSED,
                Phase.RUNNING,
                Phase.FINISHED,
            ]
        finally:
            await engine.close()
        assert not trainer.connected
        assert engine._reader is None

    asyncio.run(scenario())


def test_missing_power_pauses_without_automatic_recovery():
    async def scenario():
        engine, trainer, clock = setup(
            script=(TelemetryValues(), TelemetryValues(None), TelemetryValues(200))
        )
        try:
            await engine.prepare()
            await pulse(clock)
            await engine.action("start")
            await pulse(clock)
            assert engine.snapshot().state == Phase.PAUSED
            assert engine.snapshot().reason == "missing_power"
            assert engine.snapshot().distance_m == 0
            assert trainer.last_simulation is None
            await pulse(clock)
            assert engine.snapshot().telemetry_ready
            assert engine.snapshot().state == Phase.PAUSED
            assert engine.snapshot().distance_m == 0
            await engine.action("resume")
            await pulse(clock)
            assert engine.snapshot().distance_m > 0
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_target_is_exact_and_trainer_is_stopped_and_disconnected():
    async def scenario():
        engine, trainer, clock = setup(route=segment(0.000005))
        try:
            await engine.prepare()
            await pulse(clock)
            await engine.action("start")
            for _ in range(10):
                await pulse(clock)
                if engine.snapshot().state == Phase.FINISHED:
                    break
            final = engine.snapshot()
            assert final.state == Phase.FINISHED
            assert final.distance_m == final.length_m
            assert final.remaining_m == 0
            assert final.stop_confirmed and not trainer.connected
            await pulse(clock, 100)
            assert engine.snapshot().elapsed_s == final.elapsed_s
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_connection_loss_is_terminal_and_needs_a_new_session():
    async def scenario():
        engine, trainer, clock = setup()
        try:
            await engine.prepare()
            await pulse(clock)
            await engine.action("start")
            fault = await engine.action("fault")
            assert fault.state == Phase.FAULT
            assert fault.stop_confirmed is False
            assert fault.applied_grade_pct is None
            assert not trainer.connected
            with pytest.raises(InvalidTransition):
                await engine.action("resume")
            await pulse(clock, 100)
            assert engine.snapshot().distance_m == fault.distance_m
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_stale_stream_times_out_even_before_start():
    async def scenario():
        engine, trainer, _ = setup(sample_timeout_s=0.01)
        try:
            await engine.prepare()
            await asyncio.sleep(0.04)
            assert engine.snapshot().state == Phase.FAULT
            assert engine.snapshot().reason == "telemetry_lost"
            assert not trainer.connected
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_real_time_wait_can_be_separated_from_the_manual_clock():
    """A slow CI runner (Windows, 19 Dec 2026) must not turn a manual-clock test into a lost link.

    With telemetry_wait_s the real-time wait for the next sample is longer than sample_timeout_s;
    staleness is still judged on the engine clock.
    """
    async def scenario():
        engine, _, clock = setup(sample_timeout_s=0.01, telemetry_wait_s=5.0)
        try:
            await engine.prepare()
            await pulse(clock, 0.005)
            await asyncio.sleep(0.04)  # longer than sample_timeout_s in real time
            assert engine.snapshot().state == Phase.READY
            clock.now += 1  # the engine clock ages the last sample
            assert not engine.snapshot().telemetry_ready
        finally:
            await engine.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("wait_s", [0.0, -1.0, float("nan"), float("inf")])
def test_telemetry_wait_must_be_finite_and_positive(wait_s):
    with pytest.raises(ValueError):
        setup(telemetry_wait_s=wait_s)


class RejectingTrainer(MockTrainer):
    reject = False
    reject_stop = False
    hang = False

    async def set_simulation(self, parameters):
        if self.hang:
            await asyncio.Future()
        if self.reject:
            raise TrainerError("Scripted refusal")
        await super().set_simulation(parameters)

    async def stop(self):
        if self.reject_stop:
            raise TrainerError("Scripted stop refusal")
        await super().stop()


@pytest.mark.parametrize("failure", ["reject", "hang"])
def test_load_refusal_and_command_timeout_do_not_start_motion(failure):
    async def scenario():
        engine, trainer, clock = setup(trainer_class=RejectingTrainer, command_timeout_s=0.01)
        try:
            await engine.prepare()
            await pulse(clock)
            setattr(trainer, failure, True)
            result = await engine.action("start")
            assert result.state == Phase.FAULT
            assert result.reason == "command_failed"
            assert result.distance_m == 0
            assert engine._reader is None
            assert not trainer.connected
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_unconfirmed_stop_is_fault_instead_of_success():
    async def scenario():
        engine, trainer, clock = setup(trainer_class=RejectingTrainer)
        try:
            await engine.prepare()
            await pulse(clock)
            await engine.action("start")
            trainer.reject_stop = True
            state = await engine.action("pause")
            assert state.state == Phase.FAULT
            assert state.reason == "stop_failed"
            assert state.stop_confirmed is False
            assert not trainer.connected
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_competing_start_commands_are_serialized():
    async def scenario():
        engine, _, clock = setup()
        try:
            await engine.prepare()
            await pulse(clock)
            results = await asyncio.gather(
                engine.action("start"), engine.action("start"), return_exceptions=True
            )
            assert sum(isinstance(r, InvalidTransition) for r in results) == 1
            assert engine.snapshot().state == Phase.RUNNING
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_grade_limits_and_rate_do_not_modify_virtual_grade():
    async def scenario():
        engine, trainer, clock = setup(route=segment(height=130))
        try:
            await engine.prepare()
            await pulse(clock)
            await engine.action("start")
            previous = 0
            for _ in range(8):
                await pulse(clock)
                current = engine.snapshot()
                assert current.grade_pct > 10
                assert 0 <= current.applied_grade_pct <= 10
                assert current.applied_grade_pct - previous <= 2 + 1e-9
                previous = current.applied_grade_pct
            assert trainer.last_simulation.grade_pct == 10
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_large_running_clock_gap_is_not_integrated():
    async def scenario():
        engine, _, clock = setup()
        try:
            await engine.prepare()
            await pulse(clock)
            await engine.action("start")
            await pulse(clock, 10)
            assert engine.snapshot().state == Phase.FAULT
            assert engine.snapshot().reason == "tick_gap"
            assert engine.snapshot().distance_m == 0
        finally:
            await engine.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("bad_time", [float("nan"), float("inf"), -100, 100])
def test_invalid_sample_timestamps_cannot_drive_progress(bad_time):
    class BadTimeTrainer(MockTrainer):
        async def telemetry(self):
            await self._clock.wait(1)
            yield TelemetrySample(bad_time, TelemetryValues())

    async def scenario():
        engine, _, clock = setup(trainer_class=BadTimeTrainer)
        try:
            await engine.prepare()
            await pulse(clock)
            assert engine.snapshot().state == Phase.FAULT
            assert engine.snapshot().reason == "invalid_telemetry_time"
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_session_manager_owns_one_session_and_removes_replaced_ids():
    async def scenario():
        created = []

        def factory(route, name):
            engine, _, _ = setup(route=route)
            created.append(engine)
            return engine

        manager = SessionManager(factory)
        try:
            first = await manager.create(segment(), "first")
            with pytest.raises(SessionConflict):
                await manager.create(segment(), "second")
            await manager.get(first.id).action("stop")
            second = await manager.create(segment(), "second")
            assert second.id != first.id
            with pytest.raises(KeyError):
                manager.get(first.id)
        finally:
            await manager.close()
        assert all(e._reader is None for e in created)
        with pytest.raises(SessionConflict):
            await manager.create(segment(), "closed")

    asyncio.run(scenario())


def test_cancelled_start_faults_and_cleans_up_the_reader():
    async def scenario():
        engine, trainer, clock = setup(trainer_class=RejectingTrainer)
        try:
            await engine.prepare()
            await pulse(clock)
            trainer.hang = True
            pending = asyncio.create_task(engine.action("start"))
            await flush()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
            assert engine.snapshot().state == Phase.FAULT
            assert engine.snapshot().reason == "action_cancelled"
            assert engine._reader is None
            assert not trainer.connected
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_running_command_failure_does_not_commit_unconfirmed_progress():
    async def scenario():
        engine, trainer, clock = setup(trainer_class=RejectingTrainer)
        try:
            await engine.prepare()
            await pulse(clock)
            await engine.action("start")
            trainer.reject = True
            await pulse(clock)
            assert engine.snapshot().state == Phase.FAULT
            assert engine.snapshot().reason == "command_failed"
            assert engine.snapshot().distance_m == 0
            assert not trainer.connected
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_shutdown_stops_active_motion_and_all_tasks():
    async def scenario():
        engine, trainer, clock = setup()
        await engine.prepare()
        await pulse(clock)
        await engine.action("start")
        await pulse(clock)
        position = engine.snapshot().distance_m
        await engine.close()
        state = engine.snapshot()
        assert state.state == Phase.DISCONNECTED
        assert state.speed_mps == 0 and state.distance_m == position
        assert state.stop_confirmed
        assert not trainer.connected and engine._reader is None
        with pytest.raises(SessionConflict):
            await engine.prepare()

    asyncio.run(scenario())


def test_backwards_clock_is_fault_without_progress():
    async def scenario():
        engine, _, clock = setup()
        try:
            await engine.prepare()
            await pulse(clock)
            await engine.action("start")
            clock.now = 0
            # Wake the outstanding sample with a backwards timestamp.
            for _, future in clock.waiters:
                if not future.done():
                    future.set_result(None)
            await flush()
            assert engine.snapshot().state == Phase.FAULT
            assert engine.snapshot().reason == "invalid_telemetry_time"
            assert engine.snapshot().distance_m == 0
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_missing_simulation_capability_is_rejected_before_reading():
    from routeride.domain.trainer import TrainerCapabilities

    class IncompatibleTrainer(MockTrainer):
        async def capabilities(self):
            return TrainerCapabilities(simulation=False)

    async def scenario():
        engine, trainer, _ = setup(trainer_class=IncompatibleTrainer)
        try:
            state = await engine.prepare()
            assert state.state == Phase.FAULT
            assert state.reason == "connection_failed"
            assert not trainer.connected and engine._reader is None
        finally:
            await engine.close()

    asyncio.run(scenario())
