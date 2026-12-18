"""Binary test vectors for FTMS Set Target Power (opcode 0x05) and its Control Point flow.

FTMS 1.0, 4.16.2.6: parameter is sint16, little-endian, resolution 1 W.
Response indication: 0x80, request opcode, result (0x01 = success).
"""

import asyncio
import struct

import pytest
from test_ftms_gears import PowerTransport

from routeride.adapters.ftms_codec import (
    FTMSProtocolError,
    decode_target_power,
    encode_target_power,
)
from routeride.adapters.ftms_trainer import FTMSCommandRejected, FTMSTrainer
from routeride.diagnostic_trace import DiagnosticTrace, active_trace
from routeride.domain.trainer import TrainerError


@pytest.mark.parametrize("power_w,wire", [
    (0, "05 00 00"),
    (5, "05 05 00"),
    (100, "05 64 00"),
    (150, "05 96 00"),
    (200, "05 c8 00"),
    (255, "05 ff 00"),
    (256, "05 00 01"),   # Second byte is the high byte: little-endian.
    (300, "05 2c 01"),
    (-1, "05 ff ff"),    # Signed field, never produced by RouteRide (quantize rejects < 0).
    (32767, "05 ff 7f"),
])
def test_target_power_vectors(power_w, wire):
    assert encode_target_power(power_w) == bytes.fromhex(wire)
    assert decode_target_power(bytes.fromhex(wire)) == power_w


@pytest.mark.parametrize("bad", [100.0, 1.5, True, 32768, -32769, "100"])
def test_target_power_rejects_non_integer_or_out_of_range(bad):
    with pytest.raises(ValueError):
        encode_target_power(bad)


def test_every_ride_target_round_trips_exactly():
    for target_w in range(0, 301, 5):
        payload = encode_target_power(target_w)
        assert len(payload) == 3 and payload[0] == 0x05
        assert payload[1] | payload[2] << 8 == target_w
        assert decode_target_power(payload) == target_w


@pytest.mark.parametrize("payload", ["05 64", "07 64 00", "05 64 00 00"])
def test_decode_rejects_malformed_target_frames(payload):
    with pytest.raises(FTMSProtocolError):
        decode_target_power(bytes.fromhex(payload))


async def _trainer(**kwargs):
    transport = PowerTransport(**kwargs)
    trainer = FTMSTrainer(transport, power_mode=True, defer_control=True, command_timeout_s=.2)
    await trainer.connect("fake:ftms")
    return trainer, transport


def test_control_point_sequence_and_bytes_for_the_programme_plateaus():
    async def scenario():
        trace = DiagnosticTrace()
        token = active_trace.set(trace)
        try:
            trainer, transport = await _trainer()
            assert transport.sent_commands == []  # Connecting never writes.
            for target in (0, 100, 150, 200, 150):
                assert await trainer.set_target_power(target) == target
            assert [c.hex(" ") for c in transport.sent_commands] == [
                "00",            # Request Control
                "05 00 00",      # 0 W before Start, so the trainer never starts with a stale load
                "07",            # Start or Resume
                "05 00 00",      # ADR 0021: target repeated once after the Start acknowledgement
                "05 64 00", "05 96 00", "05 c8 00", "05 96 00",
            ]
            # Identical targets are not re-sent.
            await trainer.set_target_power(150)
            assert len(transport.sent_commands) == 8
            await trainer.stop()
            assert transport.sent_commands[-1] == bytes.fromhex("08 01")
            events = trace.snapshot()["events"]
            commands = [e for e in events if e["event"] == "ftms_command"]
            responses = [e for e in events if e["event"] == "ftms_response"]
            assert [e["payload_hex"] for e in commands][4:8] == [
                "05 64 00", "05 96 00", "05 c8 00", "05 96 00"]
            assert [e["target_power_w"] for e in commands if e["opcode"] == 5] == [
                0, 0, 100, 150, 200, 150]
            assert responses[3]["response_hex"] == "80 05 01"
            assert all(e["result"] == 1 for e in responses)
        finally:
            active_trace.reset(token)
    asyncio.run(scenario())


@pytest.mark.parametrize("result", [2, 3, 4, 5])
def test_rejected_target_power_raises_and_is_not_remembered(result):
    async def scenario():
        trainer, transport = await _trainer()
        await trainer.set_target_power(0)
        transport.responses = [bytes((0x80, 0x05, result))]
        with pytest.raises(FTMSCommandRejected):
            await trainer.set_target_power(100)
        assert trainer._last_power_w != 100
    asyncio.run(scenario())


def test_indication_for_another_opcode_faults_instead_of_confirming():
    async def scenario():
        trainer, transport = await _trainer()
        await trainer.set_target_power(0)
        transport.responses = [bytes.fromhex("80 07 01")]
        with pytest.raises(TrainerError):
            await trainer.set_target_power(100)
    asyncio.run(scenario())


def test_missing_indication_times_out():
    async def scenario():
        trainer, transport = await _trainer()
        await trainer.set_target_power(0)
        transport.responses = [None]
        with pytest.raises(TrainerError):
            await trainer.set_target_power(100)
    asyncio.run(scenario())


@pytest.mark.parametrize("increment,requested,expected", [
    (1, 152.9, 152), (5, 152, 150), (10, 155, 150), (1, 999, 300),
])
def test_quantization_never_rounds_up(increment, requested, expected):
    async def scenario():
        trainer, _ = await _trainer(increment=increment, maximum=4000)
        assert trainer.quantize_power(requested) == expected
    asyncio.run(scenario())


def test_supported_power_range_is_decoded_little_endian():
    async def scenario():
        trainer, _ = await _trainer(minimum=0, maximum=2000, increment=1)
        assert trainer.power_range == {"minimum_w": 0, "maximum_w": 2000, "increment_w": 1}
        assert struct.pack("<hhH", 0, 2000, 1).hex(" ") == "00 00 d0 07 01 00"
    asyncio.run(scenario())
