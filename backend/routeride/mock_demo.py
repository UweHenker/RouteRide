"""Run with python -m routeride.mock_demo; no network or hardware needed."""

import asyncio

from routeride.adapters.mock_trainer import MockTrainer
from routeride.domain.trainer import SimulationParameters, Trainer, TrainerConnectionLost


async def main() -> None:
    trainer: Trainer = MockTrainer(disconnect_after_samples=3)
    device = (await trainer.discover())[0]
    await trainer.connect(device.device_id)
    stream = trainer.telemetry()
    try:
        print(f"Connected: {device.name}; {await trainer.capabilities()}")
        await trainer.set_simulation(SimulationParameters(grade_pct=5.0))
        async for sample in stream:
            print(sample)
    except TrainerConnectionLost as error:
        print(f"Expected simulated failure: {error}")
    finally:
        await stream.aclose()
        await trainer.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
