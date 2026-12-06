import asyncio
from collections.abc import Callable

import pytest

from routeride.adapters.ftms_codec import FTMSProtocolError
from routeride.adapters.ftms_trainer import FTMSCommandRejected, FTMSTimeout, FTMSTrainer
from routeride.adapters.ftms_transport import (
    BIKE_DATA,
    CONTROL_POINT,
    FEATURE,
    FTMS_SERVICE,
    Advertisement,
    FakeGattTransport,
    GattProfile,
)
from routeride.domain.trainer import (
    SimulationParameters,
    Trainer,
    TrainerBusy,
    TrainerConnectionError,
    TrainerConnectionLost,
    TrainerError,
    TrainerNotConnected,
)


async def eventually(predicate: Callable[[], bool]) -> None:
    async def wait() -> None:
        while not predicate():
            await asyncio.sleep(0)
    await asyncio.wait_for(wait(), timeout=2)


async def connect(trainer: Trainer) -> None:
    device = (await trainer.discover())[0]
    await trainer.connect(device.device_id)


def test_discovery_filters_ftms_and_normalizes_uuid_without_connecting() -> None:
    async def scenario() -> None:
        transport = FakeGattTransport(advertisements=(
            Advertisement("a", "Short UUID", frozenset({"1826"})),
            Advertisement("b", "Unrelated", frozenset({"180D"})),
            Advertisement("c", "Full UUID", frozenset({FTMS_SERVICE.upper()})),
        ))
        devices = await FTMSTrainer(transport).discover()
        assert [device.device_id for device in devices] == ["a", "c"]
        assert not transport.connected
        assert transport.sent_commands == []

    asyncio.run(scenario())


def test_adapter_contract_handshake_simulation_stop_and_resume() -> None:
    async def scenario() -> None:
        transport = FakeGattTransport()
        adapter = FTMSTrainer(transport)
        trainer: Trainer = adapter
        await connect(trainer)
        assert (await trainer.capabilities()).simulation
        assert transport.sent_commands == [b"\x00", b"\x07"]
        assert transport.operations[0] == f"subscribe:{CONTROL_POINT}"
        await trainer.set_simulation(SimulationParameters(5))
        assert transport.sent_commands[-1] == bytes.fromhex("11 00 00 F4 01 28 1E")
        assert adapter.last_simulation == SimulationParameters(5)
        transport.emit_data(bytes.fromhex("44 00 08 07 A0 00 96 00"))
        stream = trainer.telemetry()
        try:
            sample = await anext(stream)
            assert sample.values.power_w == 150
            assert sample.values.speed_mps == 5
            assert sample.values.cadence_rpm == 80
            assert sample.monotonic_s >= 0
        finally:
            await stream.aclose()
        await trainer.stop()
        assert transport.sent_commands[-1] == b"\x08\x01"
        assert adapter.last_simulation is None
        await trainer.set_simulation(SimulationParameters(1))
        assert transport.sent_commands[-2] == b"\x07"
        await trainer.disconnect()
        await trainer.disconnect()
        assert not transport.connected
        assert not transport.subscriptions

    asyncio.run(scenario())


def test_no_start_when_explicitly_disabled() -> None:
    async def scenario() -> None:
        transport = FakeGattTransport()
        trainer = FTMSTrainer(transport, start_required=False)
        await connect(trainer)
        await trainer.set_simulation(SimulationParameters(0))
        assert [command[0] for command in transport.sent_commands] == [0, 0x11]
        await trainer.disconnect()

    asyncio.run(scenario())


@pytest.mark.parametrize("profile", [
    GattProfile(frozenset()),
    GattProfile(frozenset({FTMS_SERVICE}), {FEATURE: frozenset({"read"})}),
    GattProfile(frozenset({FTMS_SERVICE}), {
        FEATURE: frozenset({"read"}), BIKE_DATA: frozenset({"notify"}),
        CONTROL_POINT: frozenset({"write"}),
    }),
])
def test_incompatible_gatt_profile_is_rejected_before_any_write(profile: GattProfile) -> None:
    async def scenario() -> None:
        transport = FakeGattTransport(profile=profile)
        trainer = FTMSTrainer(transport)
        with pytest.raises(TrainerConnectionError):
            await connect(trainer)
        assert transport.sent_commands == []
        assert not transport.connected

    asyncio.run(scenario())


@pytest.mark.parametrize("features", [b"\x00" * 8, b"\x00", b"\x00" * 9])
def test_feature_gate_precedes_control_requests(features: bytes) -> None:
    async def scenario() -> None:
        transport = FakeGattTransport(feature_bytes=features)
        trainer = FTMSTrainer(transport)
        with pytest.raises(TrainerError):
            await connect(trainer)
        assert transport.sent_commands == []
        assert not transport.connected

    asyncio.run(scenario())


@pytest.mark.parametrize("response", [
    bytes.fromhex("80 00 05"), bytes.fromhex("80 07 01"), b"bad",
])
def test_bad_handshake_cleans_transport(response: bytes) -> None:
    async def scenario() -> None:
        transport = FakeGattTransport(responses=[response])
        trainer = FTMSTrainer(transport)
        with pytest.raises(TrainerError):
            await connect(trainer)
        assert not transport.connected
        assert not transport.subscriptions
        with pytest.raises(TrainerNotConnected):
            await trainer.set_simulation(SimulationParameters(0))

    asyncio.run(scenario())


@pytest.mark.parametrize("response,error_type", [
    (bytes.fromhex("80 11 02"), FTMSCommandRejected),
    (bytes.fromhex("80 11 03"), FTMSCommandRejected),
    (bytes.fromhex("80 11 04"), FTMSCommandRejected),
    (bytes.fromhex("80 11 05"), FTMSCommandRejected),
    (bytes.fromhex("80 08 01"), FTMSProtocolError),
    (bytes.fromhex("80 11 06"), FTMSProtocolError),
    (b"", FTMSProtocolError),
])
def test_ack_errors_never_confirm_load(response: bytes, error_type: type[Exception]) -> None:
    async def scenario() -> None:
        transport = FakeGattTransport()
        trainer = FTMSTrainer(transport)
        await connect(trainer)
        transport.responses.append(response)
        with pytest.raises(error_type):
            await trainer.set_simulation(SimulationParameters(2))
        assert trainer.last_simulation is None
        with pytest.raises(TrainerNotConnected):
            await trainer.stop()
        await trainer.disconnect()

    asyncio.run(scenario())


def test_timeout_rejects_late_ack_until_explicit_reconnect() -> None:
    async def scenario() -> None:
        transport = FakeGattTransport()
        trainer = FTMSTrainer(transport, command_timeout_s=0.01)
        await connect(trainer)
        old_response = transport.subscriptions[CONTROL_POINT]
        transport.responses.append(None)
        with pytest.raises(FTMSTimeout):
            await trainer.set_simulation(SimulationParameters(2))
        old_response(bytes.fromhex("80 11 01"))
        with pytest.raises(TrainerNotConnected):
            await trainer.set_simulation(SimulationParameters(3))
        await connect(trainer)
        assert trainer.last_simulation is None
        await trainer.set_simulation(SimulationParameters(1))
        await trainer.disconnect()

    asyncio.run(scenario())


def test_missing_handshake_ack_is_bounded_and_cleans_up() -> None:
    async def scenario() -> None:
        transport = FakeGattTransport(responses=[None])
        trainer = FTMSTrainer(transport, command_timeout_s=0.01)
        with pytest.raises(TrainerError):
            await connect(trainer)
        assert not transport.connected
        assert not transport.subscriptions

    asyncio.run(scenario())


def test_transport_write_failure_faults_session() -> None:
    async def scenario() -> None:
        transport = FakeGattTransport()
        trainer = FTMSTrainer(transport)
        await connect(trainer)
        transport.fail_write = True
        with pytest.raises(TrainerConnectionLost):
            await trainer.set_simulation(SimulationParameters(2))
        with pytest.raises(TrainerNotConnected):
            await trainer.capabilities()
        await trainer.disconnect()

    asyncio.run(scenario())


def test_only_one_control_procedure_is_outstanding() -> None:
    async def scenario() -> None:
        transport = FakeGattTransport()
        trainer = FTMSTrainer(transport)
        await connect(trainer)
        transport.responses.extend([None, None])
        first = asyncio.create_task(trainer.set_simulation(SimulationParameters(1)))
        await eventually(lambda: len(transport.sent_commands) == 3)
        assert trainer.last_simulation is None
        second = asyncio.create_task(trainer.set_simulation(SimulationParameters(2)))
        await asyncio.sleep(0)
        assert len(transport.sent_commands) == 3
        transport.subscriptions[CONTROL_POINT](bytes.fromhex("80 11 01"))
        await eventually(lambda: len(transport.sent_commands) == 4)
        transport.subscriptions[CONTROL_POINT](bytes.fromhex("80 11 01"))
        await asyncio.gather(first, second)
        assert trainer.last_simulation == SimulationParameters(2)
        await trainer.disconnect()

    asyncio.run(scenario())


def test_cancelling_outstanding_command_blocks_further_writes() -> None:
    async def scenario() -> None:
        transport = FakeGattTransport()
        trainer = FTMSTrainer(transport)
        await connect(trainer)
        transport.responses.append(None)
        pending = asyncio.create_task(trainer.set_simulation(SimulationParameters(1)))
        await eventually(lambda: len(transport.sent_commands) == 3)
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
        with pytest.raises(TrainerNotConnected):
            await trainer.stop()
        assert trainer.last_simulation is None
        await trainer.disconnect()

    asyncio.run(scenario())


def test_disconnect_interrupts_pending_command_and_telemetry() -> None:
    async def scenario() -> None:
        transport = FakeGattTransport()
        trainer = FTMSTrainer(transport)
        await connect(trainer)
        transport.responses.append(None)
        command = asyncio.create_task(trainer.set_simulation(SimulationParameters(1)))
        stream = trainer.telemetry()
        sample = asyncio.create_task(anext(stream))
        await eventually(lambda: len(transport.sent_commands) == 3)
        transport.simulate_disconnect()
        for task in (command, sample):
            with pytest.raises(TrainerConnectionLost):
                await task
        assert trainer.last_simulation is None
        await trainer.disconnect()

    asyncio.run(scenario())


def test_old_callbacks_cannot_complete_a_new_session_command() -> None:
    async def scenario() -> None:
        transport = FakeGattTransport()
        trainer = FTMSTrainer(transport)
        await connect(trainer)
        old_response = transport.subscriptions[CONTROL_POINT]
        old_data = transport.subscriptions[BIKE_DATA]
        await trainer.disconnect()
        await connect(trainer)
        transport.responses.append(None)
        pending = asyncio.create_task(trainer.set_simulation(SimulationParameters(1)))
        await eventually(lambda: len(transport.sent_commands) == 5)
        old_response(b"bad")
        old_data(b"bad")
        assert not pending.done()
        transport.subscriptions[CONTROL_POINT](bytes.fromhex("80 11 01"))
        await pending
        await trainer.disconnect()

    asyncio.run(scenario())


def test_old_stream_cannot_revive_or_release_new_stream_owner() -> None:
    async def scenario() -> None:
        transport = FakeGattTransport()
        trainer = FTMSTrainer(transport)
        await connect(trainer)
        old = trainer.telemetry()
        transport.emit_data(bytes.fromhex("00 00 08 07"))
        await anext(old)
        await trainer.disconnect()
        await connect(trainer)
        new = trainer.telemetry()
        transport.emit_data(bytes.fromhex("00 00 00 00"))
        await anext(new)
        with pytest.raises(TrainerConnectionLost):
            await anext(old)
        with pytest.raises(TrainerBusy):
            await anext(trainer.telemetry())
        await new.aclose()
        await trainer.disconnect()

    asyncio.run(scenario())


def test_malformed_telemetry_faults_session_and_discards_previous_values() -> None:
    async def scenario() -> None:
        transport = FakeGattTransport()
        trainer = FTMSTrainer(transport)
        await connect(trainer)
        transport.emit_data(bytes.fromhex("00 00 08 07"))
        transport.emit_data(b"bad")
        with pytest.raises(TrainerNotConnected):
            await trainer.capabilities()
        assert trainer.last_simulation is None
        await trainer.disconnect()

    asyncio.run(scenario())


def test_telemetry_timeout_does_not_invent_zero_power() -> None:
    async def scenario() -> None:
        transport = FakeGattTransport()
        trainer = FTMSTrainer(transport, telemetry_timeout_s=0.01)
        await connect(trainer)
        with pytest.raises(TrainerConnectionLost):
            await anext(trainer.telemetry())
        with pytest.raises(TrainerNotConnected):
            await trainer.set_simulation(SimulationParameters(1))
        await trainer.disconnect()

    asyncio.run(scenario())


def test_invalid_grade_preserves_previous_confirmed_load_without_write() -> None:
    async def scenario() -> None:
        transport = FakeGattTransport()
        trainer = FTMSTrainer(transport)
        await connect(trainer)
        await trainer.set_simulation(SimulationParameters(1))
        count = len(transport.sent_commands)
        for grade in (-10.01, 10.01):
            with pytest.raises(ValueError):
                await trainer.set_simulation(SimulationParameters(grade))
        assert len(transport.sent_commands) == count
        assert trainer.last_simulation == SimulationParameters(1)
        await trainer.disconnect()

    asyncio.run(scenario())


@pytest.mark.parametrize("timeout", [0, -1, float("nan"), float("inf")])
def test_invalid_timeout_configuration(timeout: float) -> None:
    with pytest.raises(ValueError):
        FTMSTrainer(FakeGattTransport(), command_timeout_s=timeout)


def test_experimental_loss_blocks_grade_and_cannot_confirm_stop() -> None:
    async def scenario() -> None:
        transport = FakeGattTransport()
        trainer = FTMSTrainer(transport, defer_control=True)
        await connect(trainer)
        assert transport.sent_commands == []
        with pytest.raises(ValueError):
            await trainer.set_simulation(SimulationParameters(3.1))
        assert transport.sent_commands == []
        await trainer.set_simulation(SimulationParameters(0))
        count = len(transport.sent_commands)
        transport.simulate_disconnect()
        with pytest.raises(TrainerNotConnected):
            await trainer.set_simulation(SimulationParameters(1))
        with pytest.raises(TrainerNotConnected):
            await trainer.stop()
        assert len(transport.sent_commands) == count
        await trainer.disconnect()

    asyncio.run(scenario())


def test_experimental_rejected_grade_allows_a_bounded_stop_attempt() -> None:
    async def scenario() -> None:
        transport = FakeGattTransport()
        trainer = FTMSTrainer(transport, defer_control=True)
        await connect(trainer)
        await trainer.set_simulation(SimulationParameters(0))
        transport.responses.append(bytes.fromhex("80 11 04"))
        with pytest.raises(FTMSCommandRejected):
            await trainer.set_simulation(SimulationParameters(1))
        assert trainer.last_simulation is None
        await trainer.stop()
        assert transport.sent_commands[-1] == b"\x08\x01"
        with pytest.raises(TrainerNotConnected):
            await trainer.set_simulation(SimulationParameters(-1))
        await trainer.disconnect()

    asyncio.run(scenario())
