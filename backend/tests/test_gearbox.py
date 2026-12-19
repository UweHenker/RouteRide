import asyncio
from dataclasses import FrozenInstanceError, replace

import pytest
from test_training_engine import pulse, setup

from routeride.application.training import SessionConflict
from routeride.domain.gearbox import DEFAULT_RATIOS, GearboxConfig, GearboxState

# The rider's table (ADR 0027): 26/36/48 x 11-36, sorted by ratio, rounded to three places.
TABLE = (
    0.722, 0.812, 0.929, 1.000, 1.083, 1.125, 1.238, 1.286, 1.333, 1.368,
    1.500, 1.500, 1.529, 1.714, 1.714, 1.733, 1.895, 2.000, 2.000, 2.118,
    2.286, 2.364, 2.400, 2.526, 2.769, 2.824, 3.200, 3.273, 3.692, 4.364,
)


def test_default_gears_follow_the_riders_table() -> None:
    assert len(DEFAULT_RATIOS) == len(TABLE) == 30
    assert all(abs(r - t) <= 0.0006 for r, t in zip(DEFAULT_RATIOS, TABLE, strict=True))
    assert DEFAULT_RATIOS[0] == 26 / 36 and DEFAULT_RATIOS[-1] == 48 / 11


def test_legacy_24_gear_boxes_stay_valid() -> None:
    legacy = GearboxConfig(ratios=tuple(0.6 * 1.08**i for i in range(24)), start_gear=12)
    assert legacy.gear_count == 24
    assert GearboxState.start(legacy).select(24).shift(1).number == 24
    with pytest.raises(ValueError):
        GearboxState.start(legacy).select(25)


def test_default_gears_are_monotone_and_transitions_are_immutable() -> None:
    initial = GearboxState.start()
    assert initial.number == 10 and len(initial.config.ratios) == 30
    assert all(a <= b for a, b in zip(DEFAULT_RATIOS, DEFAULT_RATIOS[1:], strict=False))
    assert initial.shift(1).number == 11 and initial.shift(-1).number == 9
    assert initial.number == 10 and initial.ratio == DEFAULT_RATIOS[9] == 26 / 19
    assert initial.select(30).shift(1).number == 30
    assert initial.select(1).shift(-1).number == 1
    with pytest.raises(FrozenInstanceError):
        initial.number = 2


@pytest.mark.parametrize(
    "ratios",
    [
        (),
        (1.0,) * 24,
        (1.0,) * 30,
        tuple(range(24)),
        tuple(range(24, 0, -1)),
        tuple(range(1, 26)),
        (*DEFAULT_RATIOS[:-1], float("nan")),
        (*DEFAULT_RATIOS[:-1], float("inf")),
        (*DEFAULT_RATIOS[:-1], -1),
        (*DEFAULT_RATIOS[:-1], True),
        (*DEFAULT_RATIOS[:-1], "4"),
        DEFAULT_RATIOS[:-1],
        (*DEFAULT_RATIOS, 5),
    ],
)
def test_invalid_ratios_are_rejected(ratios: tuple) -> None:
    with pytest.raises(ValueError):
        GearboxConfig(ratios=ratios)


@pytest.mark.parametrize("number", [0, 31, -1, 1.5, True, "12", None])
def test_bad_start_and_absolute_gears(number) -> None:
    with pytest.raises(ValueError):
        GearboxConfig(start_gear=number)
    with pytest.raises(ValueError):
        GearboxState.start().select(number)


@pytest.mark.parametrize("direction", [0, 2, -2, 1.5, True, "1", None])
def test_invalid_shifts(direction) -> None:
    with pytest.raises(ValueError):
        GearboxState.start().shift(direction)


def test_custom_configuration_copies_mutable_input() -> None:
    ratios = [float(n) for n in range(1, 25)]
    config = GearboxConfig(ratios=ratios, start_gear=3)
    ratios[2] = 999
    assert GearboxState.start(config).number == 3
    assert GearboxState.start(config).ratio == 3


def test_engine_serializes_concurrent_inputs_and_never_sends_shift_loads() -> None:
    async def scenario() -> None:
        engine, trainer, clock = setup()
        commands = []
        original = trainer.set_simulation

        async def record(parameters):
            commands.append(parameters)
            await original(parameters)

        trainer.set_simulation = record
        try:
            await engine.prepare()
            start = engine.snapshot()
            results = await asyncio.gather(*(engine.change_gear(direction=1) for _ in range(5)))
            assert [r.number for r in results] == [11, 12, 13, 14, 15]
            assert engine.gearbox.number == 15
            await asyncio.gather(*(engine.change_gear(direction=1) for _ in range(30)))
            assert engine.gearbox.number == 30
            assert not commands and replace(engine.snapshot(), gear=start.gear) == start
            await engine.configure_gearbox(GearboxConfig(start_gear=2))
            assert engine.gearbox.number == 2
            await pulse(clock)
            await engine.action("start")
            previous_commands = len(commands)
            previous = engine.snapshot()
            await engine.change_gear(number=5)
            assert len(commands) == previous_commands
            assert replace(engine.snapshot(), gear=previous.gear) == previous
            with pytest.raises(SessionConflict):
                await engine.configure_gearbox(GearboxConfig())
            await engine.action("pause")
            with pytest.raises(SessionConflict):
                await engine.change_gear(direction=1)
            assert engine.gearbox.number == 5
            await engine.action("resume")
            assert engine.gearbox.number == 5
            await engine.action("fault")
            previous_commands = len(commands)
            with pytest.raises(SessionConflict):
                await engine.change_gear(direction=-1)
            assert len(commands) == previous_commands
            assert engine.gearbox.number == 5
        finally:
            await engine.close()

    asyncio.run(scenario())
