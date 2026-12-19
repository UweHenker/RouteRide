import asyncio

import pytest
from test_training_engine import pulse, setup

from routeride.adapters.mock_trainer import MOCK_DEVICE, MockTrainer
from routeride.application.training import SessionConflict, TrainingEngine
from routeride.domain.load_strategy import LoadLimits, calculate_load
from routeride.domain.physics import PhysicsParameters
from routeride.domain.trainer import SimulationParameters, TelemetryValues, TrainerError
from routeride.domain.training import InvalidTransition


def target(**changes):
    arguments = dict(
        speed_mps=5.0,
        grade_pct=0.0,
        cadence_rpm=60.0,
        gear_ratio=2.0,
        parameters=PhysicsParameters(air_density_kg_m3=0),
        previous_torque_nm=0.0,
        duration_s=1.0,
    )
    return calculate_load(**{**arguments, **changes})


def test_analytical_flat_road_torque_and_gear_direction() -> None:
    # 85 kg on Crr .004, radius .35 m and ratio 2, efficiency .97.
    result = target()
    assert result.raw_torque_nm == pytest.approx(2.40617, abs=0.00001)
    assert result.command_torque_nm == result.raw_torque_nm
    assert result.target_power_w == pytest.approx(15.1184, abs=0.001)
    assert target(acceleration_mps2=0.1).raw_torque_nm - result.raw_torque_nm == pytest.approx(
        6.2783505
    )
    assert (
        target(gear_ratio=3).raw_torque_nm
        > result.raw_torque_nm
        > target(gear_ratio=1).raw_torque_nm
    )


def test_downhill_low_cadence_caps_and_bounded_increase() -> None:
    assert target(grade_pct=-10).command_torque_nm == 0
    assert "downhill" in target(grade_pct=-10).limited_by
    assert target(cadence_rpm=0, previous_torque_nm=10).command_torque_nm == 0
    assert target(cadence_rpm=10).command_torque_nm == pytest.approx(
        target(cadence_rpm=20).command_torque_nm / 2
    )
    ramp = target(grade_pct=10, gear_ratio=10, duration_s=0.1)
    assert ramp.command_torque_nm == pytest.approx(0.5) and "rate_limit" in ramp.limited_by
    capped = target(grade_pct=10, gear_ratio=10, duration_s=5)
    assert capped.command_torque_nm == 25 and "torque_limit" in capped.limited_by
    power = target(grade_pct=10, gear_ratio=10, cadence_rpm=300, previous_torque_nm=25)
    assert power.target_power_w == pytest.approx(300)
    assert "power_limit" in power.limited_by and "safety_reduction" in power.limited_by


@pytest.mark.parametrize(
    "changes",
    [
        {"cadence_rpm": None},
        {"cadence_rpm": float("nan")},
        {"gear_ratio": 0},
        {"duration_s": -1},
        {"duration_s": 6},
        {"previous_torque_nm": 26},
        {"grade_pct": float("inf")},
        {"speed_mps": -1},
        {"gear_ratio": True},
    ],
)
def test_invalid_inputs_never_create_a_target(changes) -> None:
    with pytest.raises(ValueError):
        target(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"max_torque_nm": 46},
        {"max_power_w": 301},
        {"torque_rate_nm_s": 6},
        {"wheel_radius_m": 0},
        {"low_cadence_rpm": float("nan")},
    ],
)
def test_invalid_limits(changes) -> None:
    with pytest.raises(ValueError):
        LoadLimits(**changes)


def test_mock_sink_keeps_strategies_exclusive_and_stop_clears_both() -> None:
    async def scenario():
        trainer = MockTrainer()
        await trainer.connect(MOCK_DEVICE.device_id)
        await trainer.set_simulation(SimulationParameters(3))
        await trainer.set_gear_load(target())
        assert trainer.last_simulation is None and trainer.last_gear_load is not None
        await trainer.set_simulation(SimulationParameters(1))
        assert trainer.last_gear_load is None
        await trainer.set_gear_load(target())
        await trainer.stop()
        assert trainer.last_simulation is None and trainer.last_gear_load is None
        await trainer.set_gear_load(target())
        await trainer.disconnect()
        assert trainer.last_gear_load is None

    asyncio.run(scenario())


def test_mode_is_explicit_and_physics_is_identical_with_slew_limited_commands() -> None:
    async def ride(mode):
        engine, trainer, clock = setup()
        calls = []
        original = trainer.set_simulation

        async def record(parameters):
            calls.append(parameters)
            await original(parameters)

        trainer.set_simulation = record
        try:
            await engine.prepare()
            assert engine.snapshot().load.mode == "simulation"
            if mode == "mock_gear":
                await engine.configure_load_mode(mode)
                # Manual gear: the automatic gearbox (ADR 0023) stays out of this check.
                await engine.change_gear(number=12)
            await pulse(clock)
            await engine.action("start")
            previous = 0
            for _ in range(3):
                await pulse(clock)
                if mode == "mock_gear":
                    assert engine.snapshot().load.applied_torque_nm <= previous + 5
                    previous = engine.snapshot().load.applied_torque_nm
            state = engine.snapshot()
            if mode == "mock_gear":
                assert not calls and trainer.last_simulation is None
                assert trainer.last_gear_load.command_torque_nm > 0
                assert state.load.command_gear == 12 and state.load.hardware_validated is False
                await engine.change_gear(direction=1)
                await pulse(clock)
                assert engine.snapshot().load.command_gear == 13
                with pytest.raises(SessionConflict):
                    await engine.configure_load_mode("simulation")
                await engine.action("pause")
                assert (
                    trainer.last_gear_load is None and engine.snapshot().load.applied_torque_nm == 0
                )
                await pulse(clock, 100)
                await engine.action("resume")
                assert trainer.last_gear_load.command_torque_nm == 0
            return state
        finally:
            await engine.close()

    standard, mock = asyncio.run(ride("simulation")), asyncio.run(ride("mock_gear"))
    assert mock.distance_m == standard.distance_m and mock.speed_mps == standard.speed_mps
    assert mock.grade_pct == standard.grade_pct and mock.original == standard.original


def test_missing_cadence_pauses_and_fresh_data_never_resumes() -> None:
    async def scenario():
        engine, trainer, clock = setup(
            script=[TelemetryValues(), TelemetryValues(cadence_rpm=None), TelemetryValues()]
        )
        try:
            await engine.prepare()
            await engine.configure_load_mode("mock_gear")
            await pulse(clock)
            await engine.action("start")
            await pulse(clock)
            state = engine.snapshot()
            assert state.state == "paused" and state.reason == "missing_cadence"
            assert trainer.last_gear_load is None and state.stop_confirmed
            await pulse(clock)
            assert engine.snapshot().state == "paused"
            assert engine.snapshot().distance_m == state.distance_m
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_rejected_mock_command_faults_and_cleans_up() -> None:
    class Reject(MockTrainer):
        async def set_gear_load(self, target):
            raise TrainerError("synthetic rejection")

    async def scenario():
        engine, trainer, clock = setup(trainer_class=Reject)
        try:
            await engine.prepare()
            await engine.configure_load_mode("mock_gear")
            await pulse(clock)
            assert (await engine.action("start")).state == "fault"
            assert not trainer.connected and engine.snapshot().load.applied_torque_nm == 0
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_non_mock_adapter_is_rejected_before_any_load_command() -> None:
    from test_training import segment
    from test_training_engine import ManualClock

    class FakePort:
        def __init__(self, clock):
            self.delegate = MockTrainer(clock=clock)

        def __getattr__(self, key):
            return getattr(self.delegate, key)

    async def scenario():
        clock = ManualClock()
        port = FakePort(clock)
        engine = TrainingEngine(segment(), "Fake port", port, clock)
        try:
            await engine.prepare()
            with pytest.raises(SessionConflict):
                await engine.configure_load_mode("mock_gear")
            assert port.delegate.last_gear_load is None
            assert engine.snapshot().load.mode == "simulation"
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_missing_cadence_blocks_start_until_an_explicit_action_with_fresh_values() -> None:
    async def scenario():
        engine, trainer, clock = setup(
            script=[TelemetryValues(cadence_rpm=None), TelemetryValues()]
        )
        try:
            await engine.prepare()
            await engine.configure_load_mode("mock_gear")
            await pulse(clock)
            assert engine.snapshot().power_w == 150 and not engine.snapshot().telemetry_ready
            with pytest.raises(SessionConflict):
                await engine.action("start")
            await pulse(clock)
            assert engine.snapshot().state == "ready" and trainer.last_gear_load is None
            assert (await engine.action("start")).state == "running"
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_mock_command_timeout_faults_without_confirming_a_target() -> None:
    class Unresponsive(MockTrainer):
        async def set_gear_load(self, target):
            await asyncio.Future()

    async def scenario():
        engine, trainer, clock = setup(trainer_class=Unresponsive, command_timeout_s=0.01)
        try:
            await engine.prepare()
            await engine.configure_load_mode("mock_gear")
            await pulse(clock)
            state = await engine.action("start")
            assert state.state == "fault" and state.reason == "command_failed"
            assert trainer.last_gear_load is None and not trainer.connected
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_mock_connection_loss_clears_confirmed_output_without_recovery() -> None:
    async def scenario():
        engine, trainer, clock = setup()
        try:
            await engine.prepare()
            await engine.configure_load_mode("mock_gear")
            await pulse(clock)
            await engine.action("start")
            await pulse(clock)
            assert trainer.last_gear_load is not None
            state = await engine.action("fault")
            assert state.state == "fault" and state.load.applied_torque_nm is None
            assert trainer.last_gear_load is None and trainer.last_simulation is None
            with pytest.raises(InvalidTransition):
                await engine.action("resume")
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_concurrent_shifts_are_serialized_and_never_write_during_pause_or_fault() -> None:
    async def scenario():
        engine, trainer, clock = setup()
        commands = []
        original = trainer.set_gear_load

        async def record(request):
            commands.append(request)
            await original(request)

        trainer.set_gear_load = record
        try:
            await engine.prepare()
            await engine.configure_load_mode("mock_gear")
            await pulse(clock)
            await engine.action("start")
            before = len(commands)
            await asyncio.gather(*(engine.change_gear(direction=1) for _ in range(30)))
            assert engine.snapshot().gear.number == 30 and len(commands) == before
            await pulse(clock)
            assert engine.snapshot().load.command_gear == 30 and len(commands) == before + 1
            await engine.action("pause")
            for phase in ("paused", "fault"):
                if phase == "fault":
                    await engine.action("fault")
                with pytest.raises(SessionConflict):
                    await engine.change_gear(direction=-1)
                await pulse(clock)
                assert len(commands) == before + 1 and trainer.last_gear_load is None
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_descent_load_uses_the_speed_of_the_gear_not_the_coasting_speed() -> None:
    """ADR 0030: on -3 % the bike coasts at about 34 km/h. A heavy gear at 85 rpm drives it at
    about 49 km/h and must meet that air drag; a light gear spins slower and freewheels."""
    from math import pi

    from routeride.domain.gearbox import DEFAULT_RATIOS
    from routeride.domain.load_strategy import FTMS_GEAR_LOAD_LIMITS
    from routeride.domain.physics import forces

    params = PhysicsParameters()
    coast = 33.9 / 3.6

    def load(gear):
        return calculate_load(speed_mps=coast, grade_pct=-3, cadence_rpm=85,
                              gear_ratio=DEFAULT_RATIOS[gear - 1], parameters=params,
                              previous_torque_nm=0, duration_s=0, limits=FTMS_GEAR_LOAD_LIMITS)

    heavy, light = load(30), load(10)
    pedal = 85 / 60 * 2 * pi * 0.35 * DEFAULT_RATIOS[29]
    road = forces(pedal, 0, -3, params)
    # ADR 0035: only half of the downhill pull lightens the load.
    expected = (0.5 * road.gravity_n + road.rolling_n + road.aerodynamic_n) * pedal \
        / params.efficiency
    assert heavy.requested_power_w == pytest.approx(expected)
    assert heavy.requested_power_w > 300  # about 500 W: the rider really has to push
    assert light.requested_power_w == 0 and "downhill" in light.limited_by
    # Before ADR 0030 the load was taken at the coasting speed: almost nothing in any gear.
    at_coast = forces(coast, 0, -3, params)
    assert at_coast.gravity_n + at_coast.rolling_n + at_coast.aerodynamic_n < 1


def test_at_pedal_speed_equal_to_bike_speed_the_load_is_unchanged() -> None:
    """In steady riding the bike moves at the gear speed: flat and climbs feel as before."""
    from math import pi

    from routeride.domain.physics import forces

    params = PhysicsParameters()
    for grade in (0, 5, 9):
        pedal = 85 / 60 * 2 * pi * 0.35 * 1.5
        result = target(speed_mps=pedal, grade_pct=grade, cadence_rpm=85, gear_ratio=1.5,
                        parameters=params, duration_s=0)
        road = forces(pedal, 0, grade, params)
        assert result.raw_torque_nm == pytest.approx(
            (road.gravity_n + road.rolling_n + road.aerodynamic_n) * 0.35 * 1.5
            / params.efficiency)


def test_descent_keeps_load_in_middle_gears() -> None:
    """ADR 0035 (fourth ride: "bergab immer noch zu leicht"): with full gravity every gear below
    26 had no load from -2 %; with half the downhill pull gear 20 at 85 rpm still needs ~40 W."""
    from routeride.domain.gearbox import DEFAULT_RATIOS
    from routeride.domain.load_strategy import FTMS_GEAR_LOAD_LIMITS, LoadLimits

    def load(gear, grade, limits=FTMS_GEAR_LOAD_LIMITS):
        return calculate_load(speed_mps=8, grade_pct=grade, cadence_rpm=85,
                              gear_ratio=DEFAULT_RATIOS[gear - 1], parameters=PhysicsParameters(),
                              previous_torque_nm=0, duration_s=0, limits=limits).requested_power_w

    assert load(20, -2) == pytest.approx(39, abs=2)
    assert load(26, -4) == pytest.approx(51, abs=2)
    full = LoadLimits(max_torque_nm=45, descent_gravity_factor=1.0)
    assert load(20, -2, full) == 0
    assert load(20, 2) == load(20, 2, full)  # climbs unchanged
    with pytest.raises(ValueError):
        LoadLimits(descent_gravity_factor=0)
