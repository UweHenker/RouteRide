"""Verify priority and acknowledgment on simulated Control Point operations."""

import asyncio

import pytest
from test_ftms_gears import PowerTransport, sample
from test_training import segment
from test_training_engine import ManualClock, flush

from routeride.adapters.commissioning_trainer import (
    CommissioningTrainer,
    DemoCommissioningTransport,
)
from routeride.adapters.ftms_trainer import FTMSTrainer
from routeride.adapters.ftms_transport import CONTROL_POINT
from routeride.application.clock import RealtimeClock
from routeride.application.training import SessionConflict, TrainingEngine

STOP_WRITE_BUDGET_S = 0.5


class StopProbe:
    def __init__(self, transport, opcode, *, hang_write=False, stop_result=1):
        self.command_entered = asyncio.Event()
        self.write_ended = asyncio.Event()
        self.stop_entered = asyncio.Event()
        self.allow_stop_reply = asyncio.Event()
        original = transport.write_control

        async def write(payload):
            if payload[0] == opcode:
                transport.responses.insert(0, None)
                await original(payload)
                self.command_entered.set()
                try:
                    if hang_write:
                        await asyncio.Event().wait()
                finally:
                    self.write_ended.set()
                return
            if payload[0] != 8:
                await original(payload)
                return
            assert self.write_ended.is_set(), "Two Control Point writes overlapped"
            transport.responses.insert(0, None)
            await original(payload)
            transport.subscriptions[CONTROL_POINT](bytes((0x80, opcode, 1)))
            self.stop_entered.set()
            await self.allow_stop_reply.wait()
            if stop_result is None:
                transport.simulate_disconnect()
            else:
                transport.subscriptions[CONTROL_POINT](bytes((0x80, 8, stop_result)))

        transport.write_control = write


@pytest.mark.parametrize("stop_result", [1, 4, None], ids=["confirmed", "rejected", "link-loss"])
def test_stop_preempts_a_hanging_gear_target_without_counting_a_late_ack(stop_result):
    async def scenario():
        transport = PowerTransport()
        trainer = FTMSTrainer(transport, power_mode=True, defer_control=True)
        clock = ManualClock()
        engine = TrainingEngine(segment(length_deg=0.01, height=120), "Test", trainer, clock,
                                device_id="fake:ftms", trainer_type="ble_gear")
        try:
            await engine.prepare()
            await sample(engine, clock)
            await engine.action("start")
            probe = StopProbe(transport, 5, stop_result=stop_result)
            pending = asyncio.create_task(sample(engine, clock))
            await asyncio.wait_for(probe.command_entered.wait(), 1)
            one = asyncio.create_task(engine.action("stop"))
            two = asyncio.create_task(engine.action("stop"))
            await asyncio.wait_for(probe.stop_entered.wait(), STOP_WRITE_BUDGET_S)
            assert engine.snapshot().stop_confirmed is None
            assert not one.done()
            probe.allow_stop_reply.set()
            first, second = await asyncio.gather(one, two)
            await pending
            expected = "finished" if stop_result == 1 else "fault"
            assert first.state == second.state == expected
            assert first.stop_confirmed is (stop_result == 1)
            if stop_result != 1:
                assert first.reason == "stop_failed"
            assert [cmd[0] for cmd in transport.sent_commands] == [0, 5, 7, 5, 8]
            assert not transport.connected
            assert engine.snapshot().state == expected
        finally:
            await engine.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("pending_opcode", [0, 5, 7])
def test_stop_preempts_begin_test_at_each_command(pending_opcode):
    async def scenario():
        transport = DemoCommissioningTransport()
        trainer = CommissioningTrainer(transport)
        engine = TrainingEngine(segment(), "Test", trainer, RealtimeClock(),
                                device_id="fake:ftms", trainer_type="ble_test", telemetry_only=True)
        try:
            await engine.prepare()
            await flush()
            assert engine.commissioning_status()["can_start"]
            probe = StopProbe(transport, pending_opcode, hang_write=True)
            start = asyncio.create_task(engine.commissioning_action("start"))
            await asyncio.wait_for(probe.command_entered.wait(), 1)
            with pytest.raises(SessionConflict):
                await engine.commissioning_action("stop", "obsolete")
            assert not probe.stop_entered.is_set()
            stop = asyncio.create_task(engine.commissioning_action(
                "stop", engine.commissioning_status()["test_id"]
            ))
            await asyncio.wait_for(probe.stop_entered.wait(), STOP_WRITE_BUDGET_S)
            assert engine.commissioning_status()["stop_confirmed"] is None
            probe.allow_stop_reply.set()
            stopped = await stop
            await start
            assert stopped["status"] == "finished" and stopped["stop_confirmed"] is True
            expected = [0, 5, 7][: [0, 5, 7].index(pending_opcode) + 1] + [8]
            assert [cmd[0] for cmd in transport.sent_commands] == expected
            assert not transport.connected and not transport.armed
        finally:
            await engine.close()

    asyncio.run(scenario())
