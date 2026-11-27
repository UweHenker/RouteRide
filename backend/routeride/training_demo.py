"""Deterministic full-segment mock training, with no wall-clock wait or hardware."""

import asyncio
from pathlib import Path

from routeride.adapters.gpx_import import parse_gpx
from routeride.adapters.mock_trainer import MockTrainer, VirtualClock
from routeride.application.training import TrainingEngine
from routeride.domain.route_profile import build_profile
from routeride.domain.training import Phase


async def run_demo() -> None:
    fixture = Path(__file__).resolve().parents[2] / "fixtures/gpx/synthetic-training.gpx"
    route = parse_gpx(fixture.read_bytes())
    segment = build_profile(route).segments[0]
    clock = VirtualClock()
    trainer = MockTrainer(clock=clock)
    engine = TrainingEngine(segment, route.name, trainer, clock)
    try:
        await engine.prepare()
        while not engine.snapshot().telemetry_ready:
            await asyncio.sleep(0)
        await engine.action("start")
        paused = await engine.action("pause")
        for _ in range(20):
            await asyncio.sleep(0)
        assert engine.snapshot().distance_m == paused.distance_m
        assert engine.snapshot().elapsed_s == paused.elapsed_s
        await engine.action("resume")
        while engine.snapshot().state == Phase.RUNNING:
            await asyncio.sleep(0)
        final = engine.snapshot()
        assert final.state == Phase.FINISHED and final.reason == "completed"
        assert final.distance_m == segment.distance_m and final.remaining_m == 0
        assert final.stop_confirmed and not trainer.connected
        print(f"Mock training finished: {final.distance_m:.3f} m, {final.elapsed_s:.3f} s")
        print("Pause verified: no distance or time gained; explicit resume; confirmed stop.")
        print("States: " + " -> ".join(event.phase.value for event in final.events))
    finally:
        await engine.close()


def main() -> None:
    asyncio.run(asyncio.wait_for(run_demo(), timeout=5))


if __name__ == "__main__":
    main()
