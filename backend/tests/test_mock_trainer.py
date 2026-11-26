import asyncio
from dataclasses import FrozenInstanceError

import pytest

from routeride.adapters.mock_trainer import MOCK_DEVICE, MockTrainer, VirtualClock
from routeride.domain.trainer import (
    SimulationParameters,
    TelemetryValues,
    Trainer,
    TrainerBusy,
    TrainerConnectionError,
    TrainerConnectionLost,
    TrainerNotConnected,
)


async def connect(trainer: Trainer) -> None:
    device = (await trainer.discover())[0]
    await trainer.connect(device.device_id)


def test_adapter_satisfies_async_trainer_contract() -> None:
    async def scenario(trainer: Trainer) -> None:
        devices = await trainer.discover()
        assert len(devices) == 1
        await trainer.connect(devices[0].device_id)
        capabilities = await trainer.capabilities()
        assert capabilities.simulation
        assert capabilities.min_grade_pct < 0 < capabilities.max_grade_pct
        stream = trainer.telemetry()
        try:
            assert (await anext(stream)).values.power_w == 150.0
            await trainer.set_simulation(SimulationParameters(5.0))
            await trainer.stop()
        finally:
            await stream.aclose()
            await trainer.disconnect()

    asyncio.run(scenario(MockTrainer()))


def test_script_and_virtual_timestamps_are_repeatable() -> None:
    async def scenario() -> list:
        trainer = MockTrainer(
            script=(TelemetryValues(120, 4, 70), TelemetryValues(None, None, None)),
            interval_s=0.5,
        )
        await connect(trainer)
        stream = trainer.telemetry()
        try:
            return [await anext(stream) for _ in range(3)]
        finally:
            await stream.aclose()
            await trainer.disconnect()

    first = asyncio.run(scenario())
    assert first == asyncio.run(scenario())
    assert [sample.monotonic_s for sample in first] == [0.5, 1.0, 1.5]
    assert first[1].values == TelemetryValues(None, None, None)
    assert first[0].values == first[2].values


def test_zero_measurements_are_distinct_from_unknown() -> None:
    assert TelemetryValues(0, 0, 0) != TelemetryValues(None, None, None)


def test_parameters_and_measurements_are_immutable() -> None:
    parameters = SimulationParameters(3)
    with pytest.raises(FrozenInstanceError):
        parameters.grade_pct = 4
    values = TelemetryValues()
    with pytest.raises(FrozenInstanceError):
        values.power_w = 0


@pytest.mark.parametrize("grade_pct", [-10, 0, 10])
def test_simulation_acknowledgement_stop_and_explicit_resume(grade_pct: float) -> None:
    async def scenario() -> None:
        trainer = MockTrainer()
        await connect(trainer)
        parameters = SimulationParameters(grade_pct, wind_mps=-2)
        await trainer.set_simulation(parameters)
        assert trainer.last_simulation == parameters
        await trainer.stop()
        await trainer.stop()
        assert trainer.last_simulation is None
        stream = trainer.telemetry()
        try:
            assert (await anext(stream)).values.power_w == 150
        finally:
            await stream.aclose()
        await trainer.set_simulation(parameters)
        assert trainer.last_simulation == parameters
        await trainer.disconnect()
        assert trainer.last_simulation is None

    asyncio.run(scenario())


@pytest.mark.parametrize("grade_pct", [-10.01, 10.01])
def test_out_of_range_grade_does_not_change_applied_load(grade_pct: float) -> None:
    async def scenario() -> None:
        trainer = MockTrainer()
        await connect(trainer)
        original = SimulationParameters(2)
        await trainer.set_simulation(original)
        with pytest.raises(ValueError):
            await trainer.set_simulation(SimulationParameters(grade_pct))
        assert trainer.last_simulation == original

    asyncio.run(scenario())


@pytest.mark.parametrize("operation", ["capabilities", "set_simulation", "stop", "telemetry"])
def test_operations_require_connection(operation: str) -> None:
    async def scenario() -> None:
        trainer = MockTrainer()
        with pytest.raises(TrainerNotConnected):
            if operation == "set_simulation":
                await trainer.set_simulation(SimulationParameters(0))
            elif operation == "telemetry":
                await anext(trainer.telemetry())
            else:
                await getattr(trainer, operation)()
        await trainer.disconnect()  # Idempotent even before connect.

    asyncio.run(scenario())


def test_connection_failures_and_explicit_retry() -> None:
    async def scenario() -> None:
        trainer = MockTrainer()
        with pytest.raises(TrainerConnectionError):
            await trainer.connect("not-a-device")
        trainer.fail_next_connect()
        with pytest.raises(TrainerConnectionError):
            await connect(trainer)
        assert not trainer.connected
        await connect(trainer)
        assert trainer.connected
        await trainer.set_simulation(SimulationParameters(2))
        await connect(trainer)  # An already-connected call must not reset load.
        assert trainer.last_simulation == SimulationParameters(2)

    asyncio.run(scenario())


@pytest.mark.parametrize("after_samples", [0, 2])
def test_scripted_connection_loss_blocks_commands_until_reconnect(after_samples: int) -> None:
    async def scenario() -> None:
        trainer = MockTrainer(disconnect_after_samples=after_samples)
        await connect(trainer)
        await trainer.set_simulation(SimulationParameters(3))
        stream = trainer.telemetry()
        for _ in range(after_samples):
            await anext(stream)
        with pytest.raises(TrainerConnectionLost):
            await anext(stream)
        assert not trainer.connected
        assert trainer.last_simulation is None
        with pytest.raises(TrainerNotConnected):
            await trainer.set_simulation(SimulationParameters(1))
        await connect(trainer)
        assert trainer.connected
        assert trainer.last_simulation is None  # No automatic load restoration.
        await trainer.disconnect()

    asyncio.run(scenario())


def test_reconnect_restarts_script_but_cannot_revive_old_stream() -> None:
    async def scenario() -> None:
        trainer = MockTrainer(script=(TelemetryValues(100), TelemetryValues(200)))
        await connect(trainer)
        old_stream = trainer.telemetry()
        assert (await anext(old_stream)).values.power_w == 100
        await trainer.disconnect()
        await connect(trainer)
        new_stream = trainer.telemetry()
        try:
            assert (await anext(new_stream)).values.power_w == 100
            with pytest.raises(TrainerConnectionLost):
                await anext(old_stream)
            blocked = trainer.telemetry()
            with pytest.raises(TrainerBusy):
                await anext(blocked)
            assert (await anext(new_stream)).values.power_w == 200
        finally:
            await new_stream.aclose()
            await trainer.disconnect()

    asyncio.run(scenario())


def test_close_releases_stream_and_preserves_script_position() -> None:
    async def scenario() -> None:
        trainer = MockTrainer(script=(TelemetryValues(100), TelemetryValues(200)))
        await connect(trainer)
        stream = trainer.telemetry()
        await anext(stream)
        with pytest.raises(TrainerBusy):
            await anext(trainer.telemetry())
        await stream.aclose()
        replacement = trainer.telemetry()
        try:
            assert (await anext(replacement)).values.power_w == 200
        finally:
            await replacement.aclose()

    asyncio.run(scenario())


class GateClock:
    def __init__(self) -> None:
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    def now_s(self) -> float:
        return 1.0

    async def wait(self, interval_s: float) -> None:
        self.entered.set()
        await self.release.wait()


def test_disconnect_during_pending_sample_emits_no_stale_measurement() -> None:
    async def scenario() -> None:
        clock = GateClock()
        trainer = MockTrainer(clock=clock)
        await connect(trainer)
        stream = trainer.telemetry()
        pending = asyncio.create_task(anext(stream))
        await clock.entered.wait()
        trainer.simulate_disconnect()
        await connect(trainer)
        clock.release.set()
        with pytest.raises(TrainerConnectionLost):
            await pending
        assert trainer.connected

    asyncio.run(scenario())


def test_cancellation_releases_telemetry_consumer() -> None:
    async def scenario() -> None:
        clock = GateClock()
        trainer = MockTrainer(clock=clock)
        await connect(trainer)
        pending = asyncio.create_task(anext(trainer.telemetry()))
        await clock.entered.wait()
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
        clock.release.set()
        stream = trainer.telemetry()
        try:
            assert (await anext(stream)).monotonic_s == 1.0
        finally:
            await stream.aclose()

    asyncio.run(scenario())


def test_injected_virtual_clock_preserves_external_advances() -> None:
    async def scenario() -> None:
        clock = VirtualClock()
        clock.advance(10)
        trainer = MockTrainer(clock=clock)
        await connect(trainer)
        stream = trainer.telemetry()
        try:
            assert (await anext(stream)).monotonic_s == 11
            clock.advance(5)
            assert (await anext(stream)).monotonic_s == 17
        finally:
            await stream.aclose()

    asyncio.run(scenario())


@pytest.mark.parametrize("field", [
    "grade_pct", "wind_mps", "rolling_resistance", "wind_resistance_kg_per_m",
])
@pytest.mark.parametrize("invalid", [float("nan"), float("inf"), float("-inf")])
def test_simulation_rejects_non_finite_values(field: str, invalid: float) -> None:
    kwargs = {"grade_pct": 0.0, field: invalid}
    with pytest.raises(ValueError):
        SimulationParameters(**kwargs)


@pytest.mark.parametrize("field", ["rolling_resistance", "wind_resistance_kg_per_m"])
def test_simulation_rejects_negative_resistance(field: str) -> None:
    with pytest.raises(ValueError):
        SimulationParameters(**{"grade_pct": 0.0, field: -0.1})


@pytest.mark.parametrize("field", ["power_w", "speed_mps", "cadence_rpm"])
@pytest.mark.parametrize("invalid", [-1.0, float("nan"), float("inf")])
def test_invalid_measurements_are_rejected(field: str, invalid: float) -> None:
    with pytest.raises(ValueError):
        TelemetryValues(**{field: invalid})


@pytest.mark.parametrize("interval_s", [0, -1, float("nan"), float("inf")])
def test_invalid_sampling_interval(interval_s: float) -> None:
    with pytest.raises(ValueError):
        MockTrainer(interval_s=interval_s)


@pytest.mark.parametrize("count", [-1, 0.5, True])
def test_invalid_disconnect_count(count: int) -> None:
    with pytest.raises(ValueError):
        MockTrainer(disconnect_after_samples=count)


def test_empty_script_is_rejected_and_input_is_snapshotted() -> None:
    with pytest.raises(ValueError):
        MockTrainer(script=[])
    script = [TelemetryValues(100)]
    trainer = MockTrainer(script=script)
    script[0] = TelemetryValues(200)

    async def scenario() -> None:
        await trainer.connect(MOCK_DEVICE.device_id)
        stream = trainer.telemetry()
        try:
            assert (await anext(stream)).values.power_w == 100
        finally:
            await stream.aclose()

    asyncio.run(scenario())


@pytest.mark.parametrize("duration_s", [-1, float("nan"), float("inf")])
def test_virtual_clock_rejects_invalid_advances(duration_s: float) -> None:
    clock = VirtualClock()
    with pytest.raises(ValueError):
        clock.advance(duration_s)
    assert clock.now_s() == 0
