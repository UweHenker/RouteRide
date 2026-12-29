import asyncio
from dataclasses import replace
from types import SimpleNamespace

import pytest
from test_training import segment
from test_training_engine import ManualClock, flush

from routeride.adapters.bleak_transport import BleakGearTransport, BleakReadTransport
from routeride.adapters.ftms_trainer import FTMSTrainer
from routeride.adapters.ftms_transport import (
    BIKE_DATA,
    CONTROL_POINT,
    FEATURE,
    FTMS_SERVICE,
    FakeGattTransport,
    FTMSLinkError,
    GattProfile,
)
from routeride.adapters.telemetry_trainer import TelemetryTrainer
from routeride.application.trainers import TrainerDiscovery, TrainerSelectionError
from routeride.application.training import SessionConflict, TrainingEngine
from routeride.diagnostic_trace import DiagnosticTrace, active_trace
from routeride.domain.trainer import SimulationParameters, TrainerBusy, TrainerError

FRAME = bytes.fromhex("44 00 08 07 a0 00 96 00")  # 18 km/h, 80 rpm, 150 W


def run(coroutine):
    return asyncio.run(coroutine)


def test_cancelled_connection_is_cleaned_up_and_telemetry_has_one_consumer():
    class HangingClient(FakeBleakClient):
        async def connect(self):
            self.is_connected = True
            await asyncio.Event().wait()

    async def scenario():
        transport = BleakReadTransport(scanner=FakeScanner, client_factory=HangingClient)
        await transport.discover()
        task = asyncio.create_task(transport.connect("opaque-os-address"))
        await flush()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not transport.connected and not HangingClient.instances[-1].is_connected
        fake = FakeGattTransport()
        trainer = TelemetryTrainer(fake)
        await trainer.connect("fake:ftms")
        first = trainer.telemetry()
        pending = asyncio.create_task(anext(first))
        await flush()
        second = trainer.telemetry()
        with pytest.raises(TrainerBusy):
            await anext(second)
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
        await first.aclose()
        await trainer.disconnect()
    run(scenario())


def test_readonly_adapter_works_without_control_point_and_keeps_only_latest_sample():
    async def scenario():
        transport = FakeGattTransport(profile=GattProfile(frozenset({FTMS_SERVICE}), {
            FEATURE: frozenset({"read"}), BIKE_DATA: frozenset({"notify"})}))
        trainer = TelemetryTrainer(transport)
        await trainer.connect("fake:ftms")
        try:
            assert (await trainer.capabilities()).telemetry_only
            assert not (await trainer.capabilities()).simulation
            transport.emit_data(FRAME)
            transport.emit_data(FRAME[:-2] + bytes.fromhex("c8 00"))
            stream = trainer.telemetry()
            sample = await anext(stream)
            assert sample.values.power_w == 200
            assert sample.values.speed_mps == 5
            assert sample.values.cadence_rpm == 80
            await stream.aclose()
            assert transport.sent_commands == []
            assert set(transport.subscriptions) == {BIKE_DATA}
            with pytest.raises(PermissionError):
                await trainer.set_simulation(SimulationParameters(5))
            with pytest.raises(PermissionError):
                await trainer.stop()
        finally:
            await trainer.disconnect()
        assert not transport.connected
    run(scenario())


@pytest.mark.parametrize("failure", ["malformed", "disconnect", "missing_power"])
def test_notification_errors_and_missing_values_are_never_replaced_with_old_data(failure):
    async def scenario():
        transport = FakeGattTransport()
        trainer = TelemetryTrainer(transport)
        await trainer.connect("fake:ftms")
        stream = trainer.telemetry()
        old_callback = transport.subscriptions[BIKE_DATA]
        transport.emit_data(FRAME)
        assert (await anext(stream)).values.power_w == 150
        if failure == "missing_power":
            transport.emit_data(bytes.fromhex("00 00 00 00"))
            sample = await anext(stream)
            assert sample.values.power_w is None and sample.values.cadence_rpm is None
            assert sample.values.speed_mps == 0
        else:
            if failure == "malformed":
                transport.emit_data(b"\x44")
            else:
                transport.simulate_disconnect()
            old_callback(FRAME)  # A late successful frame cannot replace the failure.
            with pytest.raises(TrainerError):
                await anext(stream)
        await stream.aclose()
        await trainer.disconnect()
        old_callback(FRAME)
    run(scenario())


@pytest.mark.parametrize("profile,features", [
    (GattProfile(frozenset()), bytes(8)),
    (GattProfile(frozenset({FTMS_SERVICE}), {FEATURE: frozenset({"read"})}), bytes(8)),
    (None, bytes(7)),
])
def test_invalid_gatt_or_features_disconnect_without_any_command(profile, features):
    async def scenario():
        transport = FakeGattTransport(profile=profile, feature_bytes=features)
        with pytest.raises((TrainerError, OSError)):
            await TelemetryTrainer(transport).connect("fake:ftms")
        assert not transport.connected
        assert not transport.sent_commands
    run(scenario())


def test_real_engine_uses_telemetry_power_and_never_calls_physical_control():
    async def scenario():
        clock = ManualClock()
        transport = FakeGattTransport()
        trainer = TelemetryTrainer(transport)
        trainer._clock = clock
        engine = TrainingEngine(segment(), "Synthetic", trainer, clock,
                                telemetry_only=True, trainer_type="ble_test", device_id="fake:ftms")
        try:
            assert (await engine.prepare()).state == "ready"
            transport.emit_data(FRAME)
            await flush()
            assert engine.snapshot().telemetry_ready
            with pytest.raises(SessionConflict):
                await engine.configure_load_mode("mock_gear")
            await engine.action("start")
            clock.advance(1)
            transport.emit_data(FRAME)
            await flush()
            before = engine.snapshot()
            assert before.distance_m > 0 and before.trainer_type == "ble_test"
            assert before.applied_grade_pct is None
            paused = await engine.action("pause")
            assert paused.stop_confirmed is None
            clock.advance(10)
            transport.emit_data(FRAME)
            await flush()
            assert engine.snapshot().distance_m == before.distance_m
            assert engine.snapshot().elapsed_s == before.elapsed_s
            await engine.action("resume")
            clock.advance(1)
            transport.emit_data(bytes.fromhex("00 00 00 00"))
            await flush()
            assert engine.snapshot().state == "paused"
            assert engine.snapshot().reason == "missing_power"
            clock.advance(1)
            transport.emit_data(FRAME)
            await flush()
            assert engine.snapshot().state == "paused"  # No automatic resume.
            await engine.action("resume")
            transport.simulate_disconnect()
            await flush()
            assert engine.snapshot().state == "fault"
            assert engine.snapshot().stop_confirmed is None
            assert engine.snapshot().applied_grade_pct is None
            assert transport.sent_commands == []
        finally:
            await engine.close()
        assert engine._reader is None and not transport.connected
    run(scenario())


def test_no_samples_times_out_without_hardware_or_automatic_reconnect():
    async def scenario():
        transport = FakeGattTransport()
        trainer = TelemetryTrainer(transport)
        engine = TrainingEngine(segment(), "Synthetic", trainer, ManualClock(),
                                telemetry_only=True, trainer_type="ble_test", device_id="fake:ftms",
                                sample_timeout_s=0.01)
        await engine.prepare()
        await asyncio.sleep(0.03)
        assert engine.snapshot().state == "fault"
        assert engine.snapshot().reason == "telemetry_lost"
        assert not transport.connected and transport.sent_commands == []
        await engine.close()
    run(scenario())


def test_discovery_tokens_expire_are_single_use_and_default_blocks_os_scan():
    async def scenario():
        def forbidden():
            raise AssertionError("OS Bluetooth must not be touched")
        discovery = TrainerDiscovery(transport_factory=forbidden)
        with pytest.raises(TrainerSelectionError):
            await discovery.scan("ble")
        devices = await discovery.scan("ble_test")
        token = devices[0]["id"]
        assert devices[0]["name"] == "Bluetooth-Testtrainer (simuliert)"
        assert "fake:" not in str(devices)
        discovery._selections[token] = replace(discovery._selections[token], expires_s=0)
        with pytest.raises(TrainerSelectionError):
            discovery.engine(token, segment(), "Expired")
        token = (await discovery.scan("ble_test"))[0]["id"]
        engine = discovery.engine(token, segment(), "Synthetic")
        with pytest.raises(TrainerSelectionError):
            discovery.engine(token, segment(), "Reused")
        await engine.close()
    run(scenario())


class FakeBleakClient:
    instances = []

    def __init__(self, device, disconnected_callback, *, services=None):
        self.device = device
        self.requested_services = services
        self.disconnected_callback = disconnected_callback
        self.is_connected = False
        self.callback = None
        self.services = [SimpleNamespace(uuid=FTMS_SERVICE, characteristics=[
            SimpleNamespace(uuid=FEATURE, properties=["read"]),
            SimpleNamespace(uuid=BIKE_DATA, properties=["notify"]),
        ])]
        self.instances.append(self)

    async def connect(self):
        self.is_connected = True

    async def read_gatt_char(self, uuid):
        assert uuid == FEATURE
        return bytes(8)

    async def start_notify(self, uuid, callback):
        assert uuid == BIKE_DATA
        self.callback = callback

    async def disconnect(self):
        self.is_connected = False
        self.disconnected_callback(self)


class FakeScanner:
    calls = []

    @classmethod
    async def discover(cls, **kwargs):
        cls.calls.append(kwargs)
        return {"opaque-os-address": (
            SimpleNamespace(address="opaque-os-address", name="Test FTMS"),
            SimpleNamespace(service_uuids=["1826"], local_name=None),
        )}


@pytest.mark.parametrize(("platform", "services", "scope", "timeout_s"), [
    ("win32", None, "all_services", 25),
    ("linux", [FTMS_SERVICE], "ftms", 16),
])
def test_bleak_boundary_uses_discovered_object_and_marshals_callbacks_without_control(
    monkeypatch, platform, services, scope, timeout_s
):
    monkeypatch.setattr("routeride.adapters.bleak_transport.platform", platform)

    async def scenario():
        transport = BleakReadTransport(scanner=FakeScanner, client_factory=FakeBleakClient)
        assert not transport.connected
        devices = await transport.discover()
        assert devices[0].device_id == "opaque-os-address"
        expected = None if platform == "win32" else [FTMS_SERVICE]
        assert FakeScanner.calls[-1].get("service_uuids") == expected
        with pytest.raises(OSError):
            await transport.connect("arbitrary-address")
        trace = DiagnosticTrace()
        token = active_trace.set(trace)
        try:
            await transport.connect(devices[0].device_id)
        finally:
            active_trace.reset(token)
        client = FakeBleakClient.instances[-1]
        assert client.device.address == devices[0].device_id
        assert client.requested_services == services
        started = trace.snapshot()["events"][0]
        assert (started["event"], started["scope"], started["timeout_s"]) == (
            "gatt_connect", scope, timeout_s
        )
        assert await transport.read(FEATURE) == bytes(8)
        frames, lost = [], []
        transport.on_disconnect(lambda: lost.append(True))
        await transport.subscribe(BIKE_DATA, frames.append)
        await asyncio.to_thread(client.callback, None, bytearray(FRAME))
        await flush()
        assert frames == [FRAME]
        with pytest.raises(PermissionError):
            await transport.write_control(b"\x00")
        with pytest.raises(OSError):
            await transport.subscribe(CONTROL_POINT, frames.append)
        callback = client.callback
        await transport.disconnect()
        callback(None, bytearray(FRAME))
        await flush()
        assert frames == [FRAME] and not lost
        assert not transport.connected
    run(scenario())


def test_bleak_connection_failure_disconnects_and_scan_errors_are_sanitized():
    class BrokenClient(FakeBleakClient):
        async def connect(self):
            self.is_connected = True
            raise PermissionError(13, "raw private device address")

        async def disconnect(self):
            await super().disconnect()
            raise OSError("private cleanup details")

    class BrokenScanner:
        @staticmethod
        async def discover(**_kwargs):
            raise TimeoutError("private adapter details")

    async def scenario():
        transport = BleakReadTransport(scanner=FakeScanner, client_factory=BrokenClient)
        await transport.discover()
        with pytest.raises(FTMSLinkError) as failure:
            await transport.connect("opaque-os-address")
        assert failure.value.reason == "ftms_link_access_denied"
        assert failure.value.os_error == 13
        assert "private" not in str(failure.value)
        assert not transport.connected and not BrokenClient.instances[-1].is_connected
        discovery = TrainerDiscovery(bluetooth_enabled=True, transport_factory=lambda:
            BleakReadTransport(scanner=BrokenScanner, client_factory=FakeBleakClient))
        with pytest.raises(TrainerSelectionError) as error:
            await discovery.scan("ble")
        assert "private" not in str(error.value)
    run(scenario())


def test_the_windows_scan_logs_what_the_adapter_hears_without_names(monkeypatch):
    monkeypatch.setattr("routeride.adapters.bleak_transport.platform", "win32")

    class Neighbourhood:
        @staticmethod
        async def discover(**_kwargs):
            def entry(name, *services):
                return (SimpleNamespace(address=name, name=name),
                        SimpleNamespace(service_uuids=list(services), local_name=None))
            heard = [entry("Private headphones"), entry(None, "180d"),
                     entry("KICKR CORE 1234", "1818")]
            return {str(index): found for index, found in enumerate(heard)}

    async def scenario():
        trace = DiagnosticTrace()
        token = active_trace.set(trace)
        try:
            transport = BleakReadTransport(scanner=Neighbourhood, client_factory=FakeBleakClient)
            assert await transport.discover() == ()
        finally:
            active_trace.reset(token)
        entry = trace.snapshot()["events"][-1]
        assert (entry["event"], entry["devices"], entry["trainers"]) == ("ble_scan", 3, 0)
        assert (entry["all_devices"], entry["kickr_without_ftms"]) == (True, 1)
        assert "1234" not in str(entry) and "Private" not in str(entry)
    run(scenario())


@pytest.mark.parametrize("permanent", [False, True])
def test_simulation_feature_read_retries_transient_failures_without_control(permanent):
    class DelayedFeatures(FakeBleakClient):
        reads = 0

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.services[0].characteristics.append(
                SimpleNamespace(uuid=CONTROL_POINT, properties=["write", "indicate"])
            )

        async def read_gatt_char(self, uuid):
            self.reads += 1
            if permanent or self.reads == 1:
                raise TimeoutError("Temporary GATT delay")
            return bytes.fromhex("00 00 00 00 00 20 00 00")

        async def start_notify(self, uuid, callback):
            assert uuid in {CONTROL_POINT, BIKE_DATA}

        async def write_gatt_char(self, *args, **kwargs):
            raise AssertionError("Passive preparation must not write control commands")

    async def scenario():
        transport = BleakGearTransport(scanner=FakeScanner, client_factory=DelayedFeatures)
        trainer = FTMSTrainer(transport, defer_control=True)
        device = (await transport.discover())[0]
        try:
            if permanent:
                with pytest.raises(TrainerError, match="ftms_feature_read_failed"):
                    await trainer.connect(device.device_id)
                assert not transport.connected
            else:
                await trainer.connect(device.device_id)
                assert (await trainer.capabilities()).simulation
            assert DelayedFeatures.instances[-1].reads == 2
        finally:
            await trainer.disconnect()

    run(scenario())
