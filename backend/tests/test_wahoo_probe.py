import asyncio
import json
import struct
from types import SimpleNamespace

from test_ble_telemetry import FRAME, FakeScanner

from routeride.adapters.ftms_transport import BIKE_DATA, FEATURE, FTMS_SERVICE, POWER_RANGE
from routeride.diagnostic_trace import DiagnosticTrace
from routeride.wahoo_probe import check


def test_standalone_probe_reads_features_power_range_and_one_packet():
    operations = []

    class Client:
        def __init__(self, device, *, services):
            assert device.address == "opaque-os-address"
            assert services == [FTMS_SERVICE]

        @property
        def services(self):
            items = [SimpleNamespace(uuid=uuid, properties=props) for uuid, props in [
                (FEATURE, ["read"]), (POWER_RANGE, ["read"]), (BIKE_DATA, ["notify"]),
            ]]
            return SimpleNamespace(
                get_service=lambda uuid: SimpleNamespace(characteristics=items)
                if uuid == FTMS_SERVICE else None
            )

        async def connect(self):
            operations.append("connect")
            self.is_connected = True

        async def read_gatt_char(self, uuid):
            operations.append(uuid)
            return (
                struct.pack("<II", 0, 8) if uuid == FEATURE else struct.pack("<hhH", 0, 200, 1)
            )

        async def start_notify(self, uuid, callback):
            operations.append(uuid)
            callback(None, bytearray(FRAME))

        async def disconnect(self):
            operations.append("disconnect")

    trace = DiagnosticTrace()
    assert asyncio.run(check(FakeScanner, Client, "Test FTMS", trace, "ftms")) == "ftms_ready"
    assert operations == ["connect", FEATURE, POWER_RANGE, BIKE_DATA, "disconnect"]
    report = trace.snapshot()
    assert "opaque-os-address" not in json.dumps(report)
    assert any(event.get("minimum_w") == 0 for event in report["events"])


def test_probe_exports_a_sanitized_connect_failure_and_disconnects():
    class RefusedClient:
        def __init__(self, _device):
            pass

        async def connect(self):
            raise PermissionError(13, "private Bluetooth address")

        async def disconnect(self):
            pass

    trace = DiagnosticTrace()
    result = asyncio.run(check(FakeScanner, RefusedClient, "Test FTMS", trace, "all_services"))
    assert result == "connect_failed"
    events = trace.snapshot()["events"]
    assert any(event.get("errno") == 13 for event in events)
    assert "private Bluetooth address" not in json.dumps(events)
    assert events[-1]["event"] == "disconnected"
