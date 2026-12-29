"""#256: FTMS over WLAN (Direct Connect) against a simulated trainer; no hardware, no network."""

import asyncio
import contextlib
import json

import pytest
from dircon_simulator import DEVICE_INFO, SimulatedTrainer
from fastapi.testclient import TestClient

from routeride.adapters import dircon_codec as codec
from routeride.adapters.dircon_transport import DirconTransport, trainer_address
from routeride.adapters.ftms_trainer import FTMSCommandRejected, FTMSTrainer
from routeride.adapters.ftms_transport import (
    BIKE_DATA,
    CONTROL_POINT,
    FEATURE,
    FTMS_SERVICE,
    FTMSLinkError,
)
from routeride.adapters.mdns import ServiceInstance
from routeride.application.trainers import TrainerDiscovery, TrainerSelectionError
from routeride.diagnostic_trace import DiagnosticTrace, active_trace
from routeride.domain.trainer import TrainerConnectionLost

NAME = "KICKR CORE TEST"


def link(simulator, **kwargs) -> DirconTransport:
    async def browser():
        return [ServiceInstance(NAME, "127.0.0.1", simulator.port)]

    return DirconTransport(browser=browser, check_address=str, **kwargs)


@contextlib.asynccontextmanager
async def connected(**kwargs):
    async with SimulatedTrainer() as simulator:
        transport = link(simulator, **kwargs)
        device = (await transport.discover())[0]
        trainer = FTMSTrainer(transport, power_mode=True, defer_control=True,
                              connection_timeout_s=2, command_timeout_s=0.5)
        await trainer.connect(device.device_id)
        try:
            yield simulator, transport, trainer
        finally:
            await trainer.disconnect()


def test_frames_match_the_documented_layout():
    frame = codec.Frame(codec.Message.WRITE, 7, 0, codec.encode_uuid(CONTROL_POINT) + b"\x07")
    data = codec.encode_frame(frame)
    assert data.hex() == "010407000011" + "00002ad900001000800000805f9b34fb" + "07"
    head, length = codec.decode_header(data[:6])
    assert (head.message, head.sequence, length) == (4, 7, 17)
    assert codec.split_value(data[6:]) == (CONTROL_POINT, b"\x07")


@pytest.mark.parametrize("header", ["", "0104", "020401000000", "0104010010ff", "01040100ffff"])
def test_bad_headers_are_rejected(header):
    with pytest.raises(codec.DirconProtocolError):
        codec.decode_header(bytes.fromhex(header))


def test_bad_lists_are_rejected_and_too_long_bodies_never_sent():
    with pytest.raises(codec.DirconProtocolError):
        codec.decode_services(bytes(17))
    with pytest.raises(codec.DirconProtocolError):
        codec.decode_characteristics(codec.encode_uuid(DEVICE_INFO), FTMS_SERVICE)
    with pytest.raises(codec.DirconProtocolError):
        codec.decode_characteristics(codec.encode_uuid(FTMS_SERVICE) + bytes(16), FTMS_SERVICE)
    with pytest.raises(codec.DirconProtocolError):
        codec.split_value(b"short")
    with pytest.raises(ValueError):
        codec.encode_frame(codec.Frame(4, 1, 0, bytes(5000)))


@pytest.mark.parametrize("value", ["192.168.1.20", " 10.0.0.7 ", "172.16.3.4", "169.254.1.1"])
def test_home_network_addresses_are_accepted(value):
    assert trainer_address(value) == value.strip()


@pytest.mark.parametrize(
    "value", ["127.0.0.1", "8.8.8.8", "0.0.0.0", "224.0.0.251", "kickr.local", "1.2.3", "::1", ""]
)
def test_other_addresses_are_refused(value):
    with pytest.raises(ValueError):
        trainer_address(value)


@pytest.mark.parametrize("split", [False, True])
def test_target_power_and_telemetry_over_wlan(split):
    async def scenario():
        async with connected() as (simulator, _, trainer):
            simulator.split = split
            assert simulator.commands == []  # Connecting never takes control.
            for target in (100, 150, 200, 150):
                assert await trainer.set_target_power(target) == target
                assert simulator.target_power_w == target
            stream = trainer.telemetry()
            simulator.ride(148, 85)
            values = (await anext(stream)).values
            assert (values.power_w, values.cadence_rpm, values.speed_mps) == (
                148, 85, pytest.approx(25 / 3.6))
            simulator.ride(150, None)
            missing = (await anext(stream)).values
            assert (missing.power_w, missing.cadence_rpm) == (150, None)
            await stream.aclose()
            await trainer.stop()
            assert simulator.commands[-1] == b"\x08\x01"
            assert {c[0] for c in simulator.commands} == {0x00, 0x05, 0x07, 0x08}

    asyncio.run(scenario())


def test_the_same_bounds_as_bluetooth():
    async def scenario():
        async with connected() as (simulator, transport, _):
            for payload in (b"\x05\x2d\x01", b"\x05\xff\xff", b"\x11\0\0\0\0\0\0", b"\x01", b""):
                with pytest.raises(PermissionError):
                    await transport.write_control(payload)
            with pytest.raises(OSError):
                await transport.read(BIKE_DATA)
            with pytest.raises(OSError):
                await transport.subscribe(FEATURE, print)
            assert simulator.commands == []

    asyncio.run(scenario())


def test_a_dropped_link_ends_the_session_and_only_an_explicit_connect_returns():
    async def scenario():
        async with connected() as (simulator, transport, trainer):
            await trainer.set_target_power(100)
            stream = trainer.telemetry()
            waiting = asyncio.ensure_future(anext(stream))
            await asyncio.sleep(0)
            simulator.drop()
            with pytest.raises(TrainerConnectionLost):
                await waiting
            assert not transport.connected
            with pytest.raises(Exception, match="explicit"):
                await trainer.set_target_power(150)
            await asyncio.sleep(0.05)
            assert simulator.connections == 1  # No reconnect by itself.
            device = (await transport.discover())[0]
            await trainer.connect(device.device_id)
            assert simulator.connections == 2 and simulator.target_power_w == 100
            assert await trainer.set_target_power(150) == 150

    asyncio.run(scenario())


def test_silent_and_refusing_trainers_fail_with_a_reason():
    async def reason(change, **kwargs):
        async with SimulatedTrainer() as simulator:
            change(simulator)
            transport = link(simulator, **kwargs)
            device = (await transport.discover())[0]
            with pytest.raises(FTMSLinkError) as error:
                await transport.connect(device.device_id)
            await asyncio.sleep(0.01)
            assert not transport.connected and simulator.open == 0
            return error.value.reason

    async def scenario():
        assert await reason(lambda s: s.mute.add(1), request_timeout_s=0.05) == "dircon_timeout"
        assert await reason(lambda s: s.errors.update({2: 3})) == "dircon_protocol"
        assert await reason(
            lambda s: setattr(s, "raw_reply", b"HTTP/1.1 400 Bad Request\r\n")) == "dircon_protocol"
        assert await reason(lambda s: setattr(s, "raw_reply", b"\x01\x01\x01\x00\x00\x03abc")
                            ) == "dircon_protocol"

    asyncio.run(scenario())


def test_an_unreachable_trainer_and_an_unknown_selection():
    async def scenario():
        async with SimulatedTrainer() as simulator:
            transport = link(simulator)
            device = (await transport.discover())[0]
        with pytest.raises(FTMSLinkError) as error:
            await transport.connect(device.device_id)
        assert error.value.reason == "dircon_unreachable"
        with pytest.raises(OSError):
            await transport.connect("mdns:9")
        await transport.disconnect()

    asyncio.run(scenario())


def test_a_late_answer_does_not_confirm_the_next_request():
    async def scenario():
        async with connected(request_timeout_s=0.1) as (simulator, transport, _):
            simulator.mute.add(codec.Message.READ)
            with pytest.raises(TimeoutError):
                await transport.read(FEATURE)
            late = codec.encode_uuid(FEATURE) + b"old"
            assert simulator._writer is not None
            answer = codec.Frame(3, transport._sequence, 0, late)
            simulator._writer.write(codec.encode_frame(answer))
            simulator.mute.clear()
            assert await transport.read(FEATURE) == simulator.values[FEATURE]

    asyncio.run(scenario())


def test_a_failed_write_is_no_confirmed_command():
    async def scenario():
        async with connected() as (simulator, _, trainer):
            simulator.errors[codec.Message.WRITE] = 6
            with pytest.raises((TrainerConnectionLost, FTMSCommandRejected)):
                await trainer.set_target_power(100)

    asyncio.run(scenario())


def test_discovery_only_offers_home_network_trainers_and_checks_a_typed_address():
    async def scenario():
        async def browser():
            return [ServiceInstance("Fremd", "8.8.8.8", 36866),
                    ServiceInstance(NAME, "192.168.1.20", 36866)]

        found = await DirconTransport(browser=browser).discover()
        assert [d.name for d in found] == [NAME]
        async with SimulatedTrainer() as simulator:
            typed = DirconTransport("127.0.0.1", port=simulator.port, check_address=str)
            (device,) = await typed.discover()
            assert device.name == "WLAN-Trainer 127.0.0.1" and FTMS_SERVICE in device.services
            assert not typed.connected
            await asyncio.sleep(0.01)
            await typed.connect(device.device_id)
            await typed.disconnect()
            simulator.services = [DEVICE_INFO]
            discovery = TrainerDiscovery(wifi_factory=lambda _: typed)
            with pytest.raises(TrainerSelectionError, match="FTMS"):
                await discovery.scan("wifi_gear", address="192.168.1.20")
        with pytest.raises(TrainerSelectionError, match="nicht erreichbar"):
            await discovery.scan("wifi_gear", address="192.168.1.20")
        with pytest.raises(TrainerSelectionError, match="Heimnetz"):
            await TrainerDiscovery().scan("wifi_gear", address="8.8.8.8")

    asyncio.run(scenario())


def test_a_ride_over_http_uses_one_link_and_logs_target_and_actual_power():
    from test_sessions_api import action, prepare

    from routeride.main import create_app

    simulator = SimulatedTrainer()
    # Without --bluetooth: WLAN is independent of it.
    discovery = TrainerDiscovery(wifi_factory=lambda _address: link(simulator))
    app = create_app(trainer_discovery=discovery)
    with TestClient(app) as client:
        client.portal.call(simulator.__aenter__)
        scan = client.post("/api/v1/trainers/scan", json={"mode": "wifi_gear"}).json()["devices"]
        assert [(d["name"], d["kind"]) for d in scan] == [(NAME, "wifi_gear")]
        assert simulator.connections == 0
        state = prepare(client, trainer_id=scan[0]["id"]).json()
        assert (state["state"], state["trainer_type"], state["load"]["mode"]) == (
            "ready", "wifi_gear", "ftms_gear")
        assert simulator.commands == []
        # A second connection of any kind is refused while this ride holds the trainer.
        for mode in ("wifi_gear", "ble_gear"):
            assert client.post("/api/v1/trainers/scan", json={"mode": mode}).status_code == 409

        async def pedal():
            simulator.ride(150, 80)
            await asyncio.sleep(0.02)

        client.portal.call(pedal)
        sid = state["id"]
        current = client.get("/api/v1/sessions/current").json()
        if current["state"] == "ready":
            current = action(client, sid, "start").json()
        assert current["state"] == "running"
        client.portal.call(pedal)
        assert 0x05 in {c[0] for c in simulator.commands}
        assert simulator.connections == 1
        paused = action(client, sid, "pause").json()
        assert paused["stop_confirmed"] and simulator.commands[-1] == b"\x08\x01"
        client.portal.call(simulator.drop)
        for _ in range(100):
            current = client.get("/api/v1/sessions/current").json()
            if current["state"] == "fault":
                break
        assert (current["state"], current["reason"]) == ("fault", "telemetry_lost")
        assert simulator.connections == 1
        trace = app.state.diagnostic_trace.snapshot()["events"]
        names = {e["event"] for e in trace}
        assert {"dircon_connect", "dircon_connected", "ftms_command", "ftms_response"} <= names
        assert "127.0.0.1" not in json.dumps(trace)
        client.portal.call(client.app.state.history.flush)
        assert client.get("/api/v1/history").json()["sessions"][0]["trainer_type"] == "wifi_gear"
        client.portal.call(simulator.__aexit__)


def test_the_scan_request_takes_an_address_only_for_wlan():
    from routeride.main import create_app

    with TestClient(create_app()) as client:
        for body in ({"mode": "ble_gear", "address": "192.168.1.20"},
                     {"mode": "wifi_gear", "address": "192.168.100.200.1"}):
            assert client.post("/api/v1/trainers/scan", json=body).status_code == 422
        refused = client.post("/api/v1/trainers/scan",
                              json={"mode": "wifi_gear", "address": "8.8.8.8"})
        assert refused.status_code == 409
        assert "Heimnetz" in refused.json()["detail"]["message"]


def test_the_link_loss_is_logged_without_an_address():
    trace = DiagnosticTrace()

    async def scenario():
        active_trace.set(trace)
        async with connected() as (simulator, _, __):
            simulator.drop()
            await asyncio.sleep(0.05)

    asyncio.run(scenario())
    lost = [e for e in trace.snapshot()["events"] if e["event"] == "dircon_link_lost"]
    assert len(lost) == 1 and "127.0.0.1" not in json.dumps(trace.snapshot())


def test_after_a_link_loss_only_an_explicit_reconnect_continues_the_same_ride():
    """#256: the faulted WLAN ride can be continued at its end over a new link, on request only."""
    from test_sessions_api import action, prepare

    from routeride.main import create_app

    simulator = SimulatedTrainer()
    discovery = TrainerDiscovery(wifi_factory=lambda _address: link(simulator))
    app = create_app(trainer_discovery=discovery)

    def scan() -> str:
        devices = client.post("/api/v1/trainers/scan", json={"mode": "wifi_gear"}).json()["devices"]
        assert len(devices) == 1
        return devices[0]["id"]

    async def pedal():
        simulator.ride(150, 80)
        await asyncio.sleep(0.05)

    with TestClient(app) as client:
        client.portal.call(simulator.__aenter__)
        first = prepare(client, trainer_id=scan()).json()
        client.portal.call(pedal)
        if client.get("/api/v1/sessions/current").json()["state"] == "ready":
            action(client, first["id"], "start")
        for _ in range(20):
            client.portal.call(pedal)
        client.portal.call(simulator.drop)
        for _ in range(100):
            lost = client.get("/api/v1/sessions/current").json()
            if lost["state"] == "fault":
                break
        assert (lost["state"], lost["reason"]) == ("fault", "telemetry_lost")
        # Nothing reconnects by itself.
        client.portal.call(asyncio.sleep, 0.2)
        assert simulator.connections == 1
        assert client.get("/api/v1/sessions/current").json()["id"] == first["id"]

        point = client.get("/api/v1/history/resume").json()
        assert point["history_id"] == first["id"]
        assert point["position_m"] == pytest.approx(lost["distance_m"])
        # The rider asks to reconnect: a new search, then the rest of the same route.
        commands = len(simulator.commands)
        ready = client.post("/api/v1/sessions/from-route", json={
            "route_id": point["route_id"], "track_index": point["track_index"],
            "segment_index": point["segment_index"], "start_offset_m": point["position_m"],
            "trainer_id": scan(),
        }).json()
        assert (ready["state"], ready["trainer_type"]) == ("ready", "wifi_gear")
        assert ready["id"] != first["id"] and ready["distance_m"] == 0
        assert ready["start_offset_m"] == pytest.approx(point["position_m"])
        assert simulator.connections == 2
        # Preparing sends no load; the trainer only gets commands once the rider starts.
        assert simulator.commands[commands:] == []
        action(client, ready["id"], "stop")
        client.portal.call(simulator.__aexit__)
