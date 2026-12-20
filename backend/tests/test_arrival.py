"""Expected remaining riding time for the arrival estimate (#189)."""

import asyncio
import math

import pytest
from test_training import segment
from test_training_engine import pulse, setup

from routeride.domain.arrival import MIN_PROGRESS_M, expected_remaining_s
from routeride.domain.original_ride import OriginalRide
from routeride.domain.trainer import TelemetryValues

# Original: 60 s standstill at the start, 1000 m flat in 200 s, 1000 m climb in 600 s,
# then 120 s standstill after the finish.
ORIGINAL = OriginalRide(
    "available",
    (0.0, 60.0, 260.0, 860.0, 980.0),
    (0.0, 0.0, 1000.0, 2000.0, 2000.0),
)


def test_scales_remaining_original_time_with_own_pace():
    # Own pace: 1000 m in 100 s, half the original 200 s (standstill ignored).
    assert expected_remaining_s(ORIGINAL, 1000, 1000, 100) == pytest.approx(300)
    # Climb ahead counts: on the climb the original needed 600 s for 1000 m.
    assert expected_remaining_s(ORIGINAL, 1500, 500, 500) == pytest.approx(300 * 500 / 500)


def test_same_pace_as_original_gives_original_rest():
    assert expected_remaining_s(ORIGINAL, 500, 1500, 100) == pytest.approx(700)


def test_falls_back_to_average_speed_without_timestamps():
    for reference in (OriginalRide("missing_time"), OriginalRide("invalid_time")):
        assert expected_remaining_s(reference, 1000, 3000, 200) == pytest.approx(600)


def test_falls_back_when_rider_is_beyond_the_original_end():
    assert expected_remaining_s(ORIGINAL, 2000, 10, 400) == pytest.approx(2)


def test_unknown_before_minimum_progress_and_zero_at_finish():
    assert expected_remaining_s(ORIGINAL, MIN_PROGRESS_M - 1, 1900, 20) is None
    assert expected_remaining_s(ORIGINAL, 200, 1800, 0) is None
    assert expected_remaining_s(ORIGINAL, 2000, 0, 400) == 0


@pytest.mark.parametrize("bad", [math.nan, math.inf, -1.0])
def test_invalid_values_give_none(bad):
    assert expected_remaining_s(ORIGINAL, bad, 100, 100) is None
    assert expected_remaining_s(ORIGINAL, 500, bad, 100) is None
    assert expected_remaining_s(ORIGINAL, 500, 100, bad) is None


def test_engine_reports_expected_remaining_time():
    async def scenario():
        engine, _, clock = setup(route=segment(0.02), script=(TelemetryValues(250),))
        try:
            await engine.prepare()
            await pulse(clock)
            assert engine.snapshot().expected_remaining_s is None
            await engine.action("start")
            for _ in range(60):
                await pulse(clock)
                snapshot = engine.snapshot()
                if snapshot.distance_m >= MIN_PROGRESS_M:
                    break
            snapshot = engine.snapshot()
            assert snapshot.distance_m >= MIN_PROGRESS_M
            assert snapshot.remaining_m > 0
            assert snapshot.expected_remaining_s == pytest.approx(
                snapshot.remaining_m / (snapshot.distance_m / snapshot.elapsed_s)
            )
        finally:
            await engine.close()

    asyncio.run(scenario())
