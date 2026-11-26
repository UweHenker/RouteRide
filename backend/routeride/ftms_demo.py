"""Fake-only FTMS integration: python -m routeride.ftms_demo."""

import asyncio

from routeride.adapters.ftms_trainer import FTMSTrainer
from routeride.adapters.ftms_transport import FakeGattTransport
from routeride.domain.trainer import SimulationParameters, Trainer


async def main() -> None:
    transport = FakeGattTransport()
    trainer: Trainer = FTMSTrainer(transport)
    device = (await trainer.discover())[0]
    await trainer.connect(device.device_id)
    stream = trainer.telemetry()
    try:
        await trainer.set_simulation(SimulationParameters(5))
        transport.emit_data(bytes.fromhex("44 00 08 07 A0 00 96 00"))
        print(await anext(stream))
        await trainer.stop()
        print("Fake-only acknowledged commands:")
        for command in transport.sent_commands:
            print(command.hex(" "))
    finally:
        await stream.aclose()
        await trainer.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
