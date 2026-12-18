"""Physical gear mode exercised through a fake FTMS control point."""

import asyncio
import struct
from dataclasses import replace

import pytest
from test_training import segment
from test_training_engine import ManualClock

from routeride.adapters.ftms_trainer import FTMSTrainer
from routeride.adapters.ftms_transport import BIKE_DATA, POWER_RANGE, FakeGattTransport
from routeride.api.sessions import SessionResponse
from routeride.application.training import SessionConflict, TrainingEngine
from routeride.diagnostic_trace import DiagnosticTrace, active_trace
from routeride.domain.load_strategy import LoadLimits, calculate_load
from routeride.domain.physics import MotionState, PhysicsParameters
from routeride.domain.trainer import TelemetrySample, TelemetryValues


class PowerTransport(FakeGattTransport):
    def __init__(self, *, minimum=0, maximum=400, increment=1, power_supported=True):
        super().__init__(feature_bytes=struct.pack("<II", 0, (1 << 3) if power_supported else 0))
        self.profile.characteristics[POWER_RANGE] = frozenset({"read"})
        self.power_bytes = struct.pack("<hhH", minimum, maximum, increment)

    async def read(self, characteristic):
        if characteristic == POWER_RANGE:
            return self.power_bytes
        return await super().read(characteristic)


async def setup(**kwargs):
    transport = PowerTransport(**kwargs)
    clock = ManualClock()
    adapter = FTMSTrainer(transport, power_mode=True, defer_control=True, command_timeout_s=0.05)
    engine = TrainingEngine(
        segment(length_deg=0.01, height=120), "Synthetic", adapter, clock,
        device_id="fake:ftms", trainer_type="ble_gear",
    )
    state = await engine.prepare()
    return engine, adapter, transport, clock, state


async def sample(engine, clock, *, cadence=80, power=150, duration=1):
    clock.advance(duration)
    async with engine._lock:
        await engine._receive(TelemetrySample(
            clock.now_s(), TelemetryValues(power_w=power, cadence_rpm=cadence)
        ))
    return engine.snapshot()


def test_upshift_changes_wire_power_with_the_same_road_and_sensor_input():
    async def ride(gear):
        engine, _, transport, clock, state = await setup()
        try:
            assert state.state == "ready" and state.load.mode == "ftms_gear"
            assert transport.sent_commands == []
            await sample(engine, clock)
            await engine.change_gear(number=gear)
            await engine.action("start")
            # ADR 0021: the target is repeated once after the Start acknowledgement.
            assert [p[0] for p in transport.sent_commands] == [0, 5, 7, 5]
            assert transport.sent_commands[1] == b"\x05\x00\x00"
            # 9 s: inside the 10 s manual priority (ADR 0037), the chosen gear stays.
            for _ in range(9):
                await sample(engine, clock)
            snapshot = engine.snapshot()
            assert snapshot.gear.load_effective
            assert snapshot.load.command_gear == gear
            assert snapshot.load.max_power_w == 300
            assert 0 <= snapshot.load.applied_torque_nm <= 45
            assert snapshot.applied_grade_pct is None
            SessionResponse.model_validate(snapshot)
            assert all(p[0] != 0x11 for p in transport.sent_commands)
            powers = [
                int.from_bytes(p[1:], "little", signed=True)
                for p in transport.sent_commands if p[0] == 5
            ]
            assert max(powers) <= 300
            assert all(b - a <= 20 for a, b in zip(powers, powers[1:], strict=False))
            return snapshot.load.target_power_w, snapshot.distance_m, snapshot.grade_pct
        finally:
            await engine.close()
    low = asyncio.run(ride(1))
    high = asyncio.run(ride(24))
    assert 0 < low[0] < high[0] <= 300
    assert low[1:] == high[1:]


def test_real_road_load_stays_high_when_the_virtual_bike_slows_on_a_climb():
    async def scenario():
        transport = PowerTransport()
        clock = ManualClock()
        trainer = FTMSTrainer(transport, power_mode=True, defer_control=True)
        route = segment(length_deg=0.01, height=126.2)
        engine = TrainingEngine(route, "Synthetic climb", trainer, clock,
                                device_id="fake:ftms", trainer_type="ble_gear")
        trace = DiagnosticTrace()
        token = active_trace.set(trace)
        try:
            await engine.prepare()
            await sample(engine, clock, cadence=65, power=31)
            await engine.change_gear(number=9)
            await engine.action("start")
            # Reproduce 2.36% uphill, 65 rpm, low measured power and high entry speed.
            engine._state = replace(engine._state, motion=MotionState(6.72, 0))
            states = [await sample(engine, clock, cadence=65, power=31) for _ in range(11)]
            assert states[-1].speed_mps < 6.72
            assert states[-1].load.target_power_w >= 60
            assert states[-1].load.target_power_w > 3 * 16
            assert all(s.load.target_power_w <= 300 for s in states)
            assert all(s.load.applied_torque_nm <= 45 for s in states)
            events = trace.snapshot()["events"]
            commands = [e for e in events if e["event"] == "ftms_command"]
            assert commands[1]["opcode"] == 5 and commands[1]["target_power_w"] == 0
            assert any(e.get("target_power_w", 0) > 48 for e in commands
                       if e.get("target_power_w") is not None)
            assert all(e["result"] == 1 for e in events if e["event"] == "ftms_response")
        finally:
            await engine.close()
            active_trace.reset(token)

    asyncio.run(scenario())


def test_downhill_real_load_releases_to_zero_while_the_virtual_bike_rolls():
    async def scenario():
        transport = PowerTransport()
        clock = ManualClock()
        trainer = FTMSTrainer(transport, power_mode=True, defer_control=True)
        engine = TrainingEngine(segment(length_deg=0.01, height=50), "Synthetic descent",
                                trainer, clock, device_id="fake:ftms", trainer_type="ble_gear")
        try:
            await engine.prepare()
            await sample(engine, clock, cadence=65, power=0)
            await engine.action("start")
            engine._state = replace(engine._state, motion=MotionState(5, 0))
            state = await sample(engine, clock, cadence=65, power=0)
            assert state.speed_mps > 5 and state.distance_m > 0
            assert state.load.target_power_w == 0
            assert state.load.applied_torque_nm == 0
            assert [p for p in transport.sent_commands if p[0] == 5] == [b"\x05\x00\x00"] * 2
            coast = await sample(engine, clock, cadence=0, power=0)
            assert coast.state == "running" and coast.reason == "coasting"
            assert coast.speed_mps > state.speed_mps and coast.distance_m > state.distance_m
            assert coast.load.target_power_w == 0
            assert transport.sent_commands[-1] != b"\x08\x01"
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_pause_resume_and_low_cadence_start_from_zero_without_automatic_resume():
    async def scenario():
        engine, _, transport, clock, _ = await setup()
        try:
            await sample(engine, clock)
            await engine.action("start")
            await sample(engine, clock)
            count = len(transport.sent_commands)
            await engine.change_gear(direction=1)
            assert len(transport.sent_commands) == count
            shifted = await sample(engine, clock)
            assert shifted.load.command_gear == 11
            paused = await engine.action("pause")
            assert paused.stop_confirmed and not paused.gear.load_effective
            assert transport.sent_commands[-1] == b"\x08\x01"
            with pytest.raises(SessionConflict):
                await engine.change_gear(direction=1)
            await sample(engine, clock)
            assert engine.snapshot().state == "paused"
            await engine.action("resume")
            assert transport.sent_commands[-4:] == [b"\x00", b"\x05\x00\x00", b"\x07",
                                                    b"\x05\x00\x00"]
            coast = await sample(engine, clock, cadence=10)
            assert coast.state == "running" and coast.load.target_power_w == 0
            assert "coasting" in coast.load.limited_by
            paused = await sample(engine, clock, cadence=None)
            assert paused.state == "paused" and paused.stop_confirmed
            with pytest.raises(SessionConflict):
                await engine.action("resume")
        finally:
            await engine.close()
    asyncio.run(scenario())


@pytest.mark.parametrize("kwargs", [
    {"minimum": 5}, {"maximum": 0}, {"increment": 0}, {"increment": 25},
    {"power_supported": False},
])
def test_unsupported_power_ranges_or_features_never_send_commands(kwargs):
    async def scenario():
        engine, _, transport, _, state = await setup(**kwargs)
        assert state.state == "fault"
        report = engine.diagnostics()
        if kwargs.get("power_supported") is False:
            assert state.reason == "ftms_target_power_unsupported"
            assert report["power_range"] is None
        else:
            assert state.reason == "ftms_power_range_incompatible"
            assert report["power_range"] == {
                "minimum_w": kwargs.get("minimum", 0), "maximum_w": kwargs.get("maximum", 400),
                "increment_w": kwargs.get("increment", 1),
            }
        assert not transport.connected
        assert transport.sent_commands == []
        await engine.close()
    asyncio.run(scenario())


@pytest.mark.parametrize("drop_link", [False, True])
def test_gear_preparation_reports_subscription_failure_or_connection_loss(drop_link):
    class FailedSubscription(PowerTransport):
        async def subscribe(self, characteristic, callback):
            if not drop_link:
                raise OSError("private Bluetooth error")
            await super().subscribe(characteristic, callback)
            if characteristic == BIKE_DATA:
                self.simulate_disconnect()

    async def scenario():
        transport = FailedSubscription()
        adapter = FTMSTrainer(transport, power_mode=True, defer_control=True)
        engine = TrainingEngine(
            segment(length_deg=0.01, height=120), "Synthetic", adapter, ManualClock(),
            device_id="fake:ftms", trainer_type="ble_gear",
        )
        try:
            snapshot = await engine.prepare()
            assert snapshot.state == "fault"
            reason = "ftms_link_failed" if drop_link else "ftms_control_subscription_failed"
            assert snapshot.reason == reason
            assert engine.diagnostics()["reason"] == snapshot.reason
            assert not transport.connected
            assert transport.sent_commands == []
        finally:
            await engine.close()

    asyncio.run(scenario())


def test_range_quantization_and_mutually_exclusive_control_modes():
    async def scenario():
        engine, adapter, transport, clock, _ = await setup(maximum=93, increment=5)
        try:
            assert adapter.quantize_power(100) == 90
            assert adapter.quantize_power(4.99) == 0
            await sample(engine, clock)
            await engine.action("start")
            for _ in range(10):
                await sample(engine, clock)
            assert all(
                int.from_bytes(p[1:], "little", signed=True) % 5 == 0
                for p in transport.sent_commands if p[0] == 5
            )
            with pytest.raises(SessionConflict):
                await engine.configure_load_mode("simulation")
        finally:
            await engine.close()
    asyncio.run(scenario())


@pytest.mark.parametrize("failure", ["reject", "timeout", "disconnect", "stale", "missing_power"])
def test_failed_or_missing_feedback_stops_gear_commands(failure):
    async def scenario():
        engine, _, transport, clock, _ = await setup()
        try:
            await sample(engine, clock)
            await engine.action("start")
            if failure == "disconnect":
                transport.simulate_disconnect()
            elif failure == "reject":
                transport.responses.append(b"\x80\x05\x04")
            elif failure == "timeout":
                transport.responses.append(None)
            if failure == "stale":
                state = await sample(engine, clock, duration=6)
            elif failure == "missing_power":
                state = await sample(engine, clock, power=None)
            else:
                state = await sample(engine, clock)
            assert state.state in {"fault", "paused"}
            assert not state.gear.load_effective
            if failure == "disconnect":
                assert state.stop_confirmed is False
            count = len(transport.sent_commands)
            await sample(engine, clock)
            assert len(transport.sent_commands) == count
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_downhill_and_lower_gear_reduce_model_target_without_changing_topography():
    args = dict(
        speed_mps=5, cadence_rpm=80, parameters=PhysicsParameters(),
        previous_torque_nm=0, duration_s=5,
        limits=LoadLimits(max_torque_nm=10, max_power_w=100, torque_rate_nm_s=1),
    )
    low = calculate_load(**args, grade_pct=1, gear_ratio=0.5)
    high = calculate_load(**args, grade_pct=1, gear_ratio=1.5)
    downhill = calculate_load(**{**args, "previous_torque_nm": 5}, grade_pct=-3, gear_ratio=1.5)
    assert low.target_power_w < high.target_power_w
    assert downhill.target_power_w == 0


def test_gear_mode_api_roundtrip_and_controller_gate():
    from fastapi.testclient import TestClient
    from test_access import ORIGIN, lan_app, login
    from test_sessions_api import action, prepare

    from routeride.application.trainers import TrainerDiscovery
    from routeride.main import create_app

    transport = PowerTransport()
    discovery = TrainerDiscovery(bluetooth_enabled=True, gear_factory=lambda: transport)
    with TestClient(create_app(trainer_discovery=discovery)) as client:
        devices = client.post("/api/v1/trainers/scan", json={"mode": "ble_gear"}).json()["devices"]
        assert devices[0]["kind"] == "ble_gear"
        state = prepare(client, trainer_id=devices[0]["id"]).json()
        assert state["state"] == "ready" and state["load"]["mode"] == "ftms_gear"
        assert transport.sent_commands == []
        sid = state["id"]
        assert action(client, sid, "start").status_code == 409
        async def pedalling():
            transport.emit_data(bytes.fromhex("44 02 08 07 a0 00 96 00 78"))
        client.portal.call(pedalling)
        for _ in range(50):
            if client.get("/api/v1/sessions/current").json()["telemetry_ready"]:
                break
        started = action(client, sid, "start").json()
        assert started["state"] == "running" and started["gear"]["load_effective"]
        shifted = client.post(f"/api/v1/sessions/{sid}/gear", json={"direction": 1})
        assert shifted.status_code == 200 and shifted.json()["gear"]["number"] == 11
        assert client.put(f"/api/v1/sessions/{sid}/load-mode",
                          json={"mode": "simulation"}).status_code == 409
        paused = action(client, sid, "pause").json()
        assert paused["stop_confirmed"] and not paused["gear"]["load_effective"]
        assert paused["load"]["target_power_w"] == 0
        assert action(client, sid, "stop").json()["state"] == "finished"
        client.portal.call(client.app.state.history.flush)
        history = client.get("/api/v1/history").json()["sessions"]
        assert history[0]["trainer_type"] == "ble_gear"
        assert client.get(f"/api/v1/history/{sid}/csv").status_code == 200
        assert all(p[0] != 0x11 for p in transport.sent_commands)
    with TestClient(lan_app(), base_url=ORIGIN) as client:
        headers, _ = login(client)
        assert client.post("/api/v1/trainers/scan", json={"mode": "ble_gear"},
                           headers=headers).status_code == 409


def test_physical_transport_denies_other_modes_and_unbounded_targets():
    from routeride.adapters.bleak_transport import BleakGearTransport

    class Client:
        is_connected = True
        def __init__(self):
            self.sent = []
        async def write_gatt_char(self, uuid, payload, response):
            self.sent.append(payload)
    async def scenario():
        client = Client()
        transport = BleakGearTransport()
        transport._client = client
        for payload in [b"\x00", b"\x07", b"\x08\x01", b"\x05\x00\x00", b"\x05\x2c\x01"]:
            await transport.write_control(payload)
        for payload in [b"", b"\x05\x2d\x01", b"\x05\xff\xff",
                        b"\x11\x00\x00\x00\x00\x00\x00", b"\x04\x00\x00", b"\x01"]:
            with pytest.raises(PermissionError):
                await transport.write_control(payload)
        assert len(client.sent) == 5
    asyncio.run(scenario())


@pytest.mark.parametrize(
    "cadence,increment,interval,ticks", [(80, 5, 0.05, 100), (20, 20, 0.1, 120)]
)
def test_sub_raster_ramp_accumulates_at_high_telemetry_rates(cadence, increment, interval, ticks):
    async def scenario():
        engine, _, transport, clock, _ = await setup(increment=increment)
        try:
            await sample(engine, clock, cadence=cadence)
            await engine.change_gear(number=24)
            await engine.action("start")
            for _ in range(ticks):
                await sample(engine, clock, cadence=cadence, duration=interval)
            powers = [
                int.from_bytes(p[1:], "little", signed=True)
                for p in transport.sent_commands if p[0] == 5
            ]
            assert max(powers) > 0
            assert all(p % increment == 0 and 0 <= p <= 300 for p in powers)
            assert engine.snapshot().load.applied_torque_nm <= 45
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_zero_cadence_starts_with_zero_load_and_uphill_coasting_does_not_pause():
    async def scenario():
        engine, _, transport, clock, _ = await setup()
        try:
            ready = await sample(engine, clock, cadence=0, power=0)
            assert ready.telemetry_ready
            started = await engine.action("start")
            assert started.state == "running" and started.load.target_power_w == 0
            held = (await sample(engine, clock)).load.target_power_w
            engine._state = replace(engine._state, motion=MotionState(5, 0))
            coast = await sample(engine, clock, cadence=0, power=150)
            assert coast.state == "running" and coast.reason == "coasting"
            assert 0 < coast.speed_mps < 5
            assert coast.load.target_power_w == coast.load.applied_torque_nm == 0
            assert transport.sent_commands[-1] == b"\x05\x00\x00"
            assert "coasting" in coast.load.limited_by
            count = len(transport.sent_commands)
            await engine.change_gear(direction=1)
            assert len(transport.sent_commands) == count
            pedalling = await sample(engine, clock)
            assert pedalling.state == "running" and pedalling.reason == "running"
            # ADR 0021: within 10 s the ramp resumes at the held value, then +20 W/s.
            assert held < pedalling.load.target_power_w <= held + 20
            assert pedalling.load.requested_power_w > 0
            SessionResponse.model_validate(pedalling)
            await engine.action("pause")
            await sample(engine, clock, cadence=0, power=0)
            assert engine.snapshot().state == "paused"
            assert (await engine.action("resume")).state == "running"
            assert transport.sent_commands[-4:] == [b"\x00", b"\x05\x00\x00", b"\x07",
                                                    b"\x05\x00\x00"]
        finally:
            await engine.close()
    asyncio.run(scenario())


def test_diagnostic_report_reconstructs_demand_limit_ack_and_coasting_without_route_identity():
    async def scenario():
        engine, _, _, clock, _ = await setup()
        trace = DiagnosticTrace()
        token = active_trace.set(trace)
        try:
            await sample(engine, clock)
            await engine.change_gear(number=24)
            await engine.action("start")
            for _ in range(10):
                await sample(engine, clock)
            report = engine.diagnostics()
            assert report["gear_number"] == 24
            load = report["load_control"]
            assert load["requested_power_w"] > load["target_power_w"]
            await sample(engine, clock, cadence=0, power=0)
            report = engine.diagnostics()
            assert report["reason"] == "coasting"
            assert report["load_control"]["target_power_w"] == 0
            assert "coasting" in report["load_control"]["limited_by"]
            confirmed = [e for e in trace.snapshot()["events"] if e["event"] == "load_confirmed"]
            assert confirmed[-1]["target_power_w"] == 0
            assert confirmed[-1]["cadence_rpm"] == 0
            assert "route_name" not in report and "device_id" not in report
        finally:
            await engine.close()
            active_trace.reset(token)
    asyncio.run(scenario())
