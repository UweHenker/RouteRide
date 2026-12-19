"""Live averages since the start of the ride (#175)."""

import asyncio
import math

import pytest
from test_training_engine import pulse, setup

from routeride.domain.mock_inputs import MockInputs
from routeride.domain.ride_average import RideAverage, average_speed_mps
from routeride.domain.trainer import TelemetryValues


def test_time_weighted_average_counts_zero_and_skips_unknown_values():
    average = RideAverage()
    assert average.average is None
    average.add(2.0, 100.0)
    average.add(1.0, 0.0)  # coasting with a measured 0 W counts
    average.add(1.0, None)  # missing value is not filled with zero
    average.add(0.0, 500.0)  # no time, no weight
    for broken in (math.nan, math.inf, -5.0):
        average.add(1.0, broken)
    average.add(math.nan, 300.0)
    average.add(-1.0, 300.0)
    assert average.average == pytest.approx(200 / 3)
    assert average.measured_s == pytest.approx(3.0)


def test_average_speed_is_distance_over_active_time():
    assert average_speed_mps(0.0, 0.0) is None
    assert average_speed_mps(100.0, 0.0) is None
    assert average_speed_mps(math.nan, 10.0) is None
    assert average_speed_mps(-1.0, 10.0) is None
    assert average_speed_mps(250.0, 50.0) == pytest.approx(5.0)


def test_engine_reports_averages_over_running_time_only():
    async def scenario():
        engine, trainer, clock = setup(script=(TelemetryValues(100),))
        try:
            await engine.prepare()
            await pulse(clock)
            assert engine.snapshot().average_power_w is None
            assert engine.snapshot().average_speed_mps is None
            await engine.action("start")
            await pulse(clock)
            await pulse(clock)
            running = engine.snapshot()
            assert running.average_power_w == pytest.approx(100)
            assert running.average_speed_mps == pytest.approx(
                running.distance_m / running.elapsed_s
            )
            trainer.set_inputs(MockInputs(power_w=300, cadence_rpm=80))
            await pulse(clock)
            await pulse(clock)
            await engine.action("pause")
            paused = engine.snapshot()
            await pulse(clock, 50)  # a pause changes neither average
            assert engine.snapshot().average_power_w == paused.average_power_w
            assert engine.snapshot().average_speed_mps == paused.average_speed_mps
            assert 100 < paused.average_power_w < 300
            final = await engine.action("stop")
            assert final.average_power_w == paused.average_power_w
        finally:
            await engine.close()

    asyncio.run(scenario())
