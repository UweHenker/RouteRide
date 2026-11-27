import asyncio
from dataclasses import FrozenInstanceError, replace

import pytest
from test_training_engine import pulse, setup

from routeride.application.training import SessionConflict
from routeride.domain.gearbox import DEFAULT_RATIOS, GearboxConfig, GearboxState


def test_default_gears_are_monotone_and_transitions_are_immutable() -> None:
    initial = GearboxState.start()
    assert initial.number == 12 and len(initial.config.ratios) == 24
    assert all(a < b for a, b in zip(DEFAULT_RATIOS, DEFAULT_RATIOS[1:], strict=False))
    assert initial.shift(1).number == 13 and initial.shift(-1).number == 11
    assert initial.number == 12 and initial.ratio == DEFAULT_RATIOS[11]
    assert initial.select(24).shift(1).number == 24
    assert initial.select(1).shift(-1).number == 1
    with pytest.raises(FrozenInstanceError):
        initial.number = 2


@pytest.mark.parametrize(
    "ratios",
    [
        (),
        (1.0,) * 24,
        tuple(range(24)),
        tuple(range(24, 0, -1)),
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


@pytest.mark.parametrize("number", [0, 25, -1, 1.5, True, "12", None])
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
            assert [r.number for r in results] == [13, 14, 15, 16, 17]
            assert engine.gearbox.number == 17
            await asyncio.gather(*(engine.change_gear(direction=1) for _ in range(30)))
            assert engine.gearbox.number == 24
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
