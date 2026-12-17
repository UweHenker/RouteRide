"""Werkzeuge → Trainer prüfen (ADR 0021): read-only, never touches the Control Point."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from test_sessions_api import prepare

from routeride.adapters.bleak_transport import BleakCheckTransport
from routeride.adapters.ftms_transport import (
    BIKE_DATA,
    CONTROL_POINT,
    FEATURE,
    FTMS_SERVICE,
    POWER_RANGE,
    FakeGattTransport,
    GattProfile,
)
from routeride.application.trainer_check import TrainerCheckError, check_trainer
from routeride.application.trainers import TrainerDiscovery, TrainerSelectionError
from routeride.main import create_app

# KICKR CORE (firmware 3.6.22) as read on 17 December 2026: 0-2000 W in 1-W steps.
KICKR_FEATURES = bytes.fromhex("8b 54 00 00 0c e0 00 00")
KICKR_POWER_RANGE = bytes.fromhex("00 00 d0 07 01 00")
FRAMES = [
    bytes.fromhex("44 02 08 07 a0 00 96 00 78"),  # speed, cadence, power, heart rate
    bytes.fromhex("64 02 08 07 a0 00 05 96 00"),  # bit 5 (resistance level): reported, not fatal
]


class CheckTransport(FakeGattTransport):
    """Fake KICKR that answers reads, emits frames and fails the test on any write."""

    def __init__(self, *, frames=FRAMES, readable=frozenset({FEATURE, POWER_RANGE}),
                 power_range=KICKR_POWER_RANGE, drop_after=None):
        chars = {FEATURE: frozenset({"read"}), BIKE_DATA: frozenset({"notify"}),
                 CONTROL_POINT: frozenset({"write", "indicate"})}
        if POWER_RANGE in readable:
            chars[POWER_RANGE] = frozenset({"read"})
        super().__init__(feature_bytes=KICKR_FEATURES,
                         profile=GattProfile(frozenset({FTMS_SERVICE}), chars))
        self.frames = frames
        self.power_range = power_range
        self.drop_after = drop_after
        self.reads: list[str] = []
        self._task = None

    async def read(self, characteristic):
        self.reads.append(characteristic)
        if characteristic == POWER_RANGE:
            return self.power_range
        return await super().read(characteristic)

    async def subscribe(self, characteristic, callback):
        await super().subscribe(characteristic, callback)
        self._task = asyncio.get_running_loop().create_task(self._emit())

    async def _emit(self):
        for index, frame in enumerate(self.frames):
            if self.drop_after is not None and index == self.drop_after:
                self.simulate_disconnect()
                return
            if self.connected:
                self.emit_data(frame)
            await asyncio.sleep(0)

    async def write_control(self, payload):
        raise AssertionError("Trainer prüfen must never write to the Control Point")

    async def disconnect(self):
        if self._task:
            self._task.cancel()
        await super().disconnect()


def run_check(transport, duration_s=0.05):
    return asyncio.run(check_trainer(transport, "fake:ftms", "KICKR CORE", duration_s=duration_s))


def test_check_reports_features_power_range_and_raw_frames_without_writing():
    transport = CheckTransport()
    result = run_check(transport)
    assert transport.sent_commands == []
    assert not any(op.startswith("write:") for op in transport.operations)
    assert transport.operations == [f"subscribe:{BIKE_DATA}"]
    assert transport.reads == [FEATURE, POWER_RANGE]
    assert not transport.connected
    assert result["writes_sent"] == 0
    assert result["power_range"] == {"minimum_w": 0, "maximum_w": 2000, "increment_w": 1}
    assert "Zielleistung (ERG)" in result["features"]["target"]
    assert "Fahrsimulation" in result["features"]["target"]
    assert result["control_point_present"] is True
    first, second = result["samples"]
    assert (first["power_w"], first["cadence_rpm"], first["speed_kmh"]) == (150, 80.0, 18.0)
    assert first["flags_hex"] == "0244" and first["error"] is None
    assert second["flags_hex"] == "0264" and second["power_w"] is None
    assert "Resistance Level" in second["error"]
    assert result["flags_seen"] == ["0244", "0264"]
    assert result["decoded_samples"] == 1
    assert result["connection_lost"] is False


def test_missing_power_range_is_reported_not_hidden():
    transport = CheckTransport(readable=frozenset({FEATURE}))
    result = run_check(transport)
    assert result["power_range"] is None
    assert "keinen lesbaren Leistungsbereich" in result["power_range_error"]
    malformed = run_check(CheckTransport(power_range=b"\x00\x00"))
    assert malformed["power_range"] is None
    assert "6 Byte" in malformed["power_range_error"]


def test_lost_connection_ends_check_early_and_is_reported():
    transport = CheckTransport(frames=FRAMES * 3, drop_after=2)
    result = run_check(transport, duration_s=5)
    assert result["connection_lost"] is True
    assert len(result["samples"]) == 2
    assert transport.sent_commands == []


def test_connect_failure_raises_check_error_and_disconnects():
    transport = CheckTransport()
    transport.feature_bytes = b"\x00"
    with pytest.raises(TrainerCheckError):
        run_check(transport)
    assert not transport.connected


def test_check_transport_refuses_control_point_writes():
    transport = BleakCheckTransport()
    assert POWER_RANGE in transport.readable and FEATURE in transport.readable
    assert CONTROL_POINT not in transport.notifiable
    with pytest.raises(PermissionError):
        asyncio.run(transport.write_control(b"\x00"))


def test_api_check_flow_and_diagnostics_report_without_device_name():
    transport = CheckTransport()
    discovery = TrainerDiscovery(bluetooth_enabled=True, check_factory=lambda: transport,
                                 check_duration_s=0.05)
    with TestClient(create_app(trainer_discovery=discovery)) as client:
        devices = client.post("/api/v1/trainers/scan", json={"mode": "ble_check"}).json()["devices"]
        assert devices[0]["kind"] == "ble_check"
        # A check selection can never prepare a ride.
        assert prepare(client, trainer_id=devices[0]["id"]).status_code == 409
        devices = client.post("/api/v1/trainers/scan", json={"mode": "ble_check"}).json()["devices"]
        reply = client.post("/api/v1/trainers/check", json={"id": devices[0]["id"]})
        assert reply.status_code == 200
        assert reply.json()["name"] == "Fake FTMS bike"
        assert reply.json()["power_range"]["maximum_w"] == 2000
        again = client.post("/api/v1/trainers/check", json={"id": devices[0]["id"]})
        assert again.status_code == 409
        report = client.get("/api/v1/trainers/diagnostics").json()
        assert report["trainer_check"]["power_range"]["maximum_w"] == 2000
        assert "name" not in report["trainer_check"]
        assert "Fake FTMS bike" not in str(report["trainer_check"])
    assert transport.sent_commands == []


def test_check_rejects_ride_selections():
    async def scenario():
        discovery = TrainerDiscovery(bluetooth_enabled=True,
                                     gear_factory=lambda: CheckTransport())
        token = (await discovery.scan("ble_gear"))[0]["id"]
        with pytest.raises(TrainerSelectionError):
            await discovery.check(token)
    asyncio.run(scenario())


def test_simulated_test_trainer_can_be_checked_without_bluetooth():
    with TestClient(create_app(trainer_discovery=TrainerDiscovery(check_duration_s=1.2))) as client:
        devices = client.post("/api/v1/trainers/scan", json={"mode": "ble_test"}).json()["devices"]
        reply = client.post("/api/v1/trainers/check", json={"id": devices[0]["id"]})
        assert reply.status_code == 200
        data = reply.json()
        assert data["power_range"] is None and data["power_range_error"]
        assert data["decoded_samples"] >= 1
