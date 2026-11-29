import asyncio
import struct
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_training import segment
from test_training_engine import flush

from routeride.adapters.bleak_transport import BleakTestTransport
from routeride.adapters.commissioning_trainer import (
    CommissioningTrainer,
    DemoCommissioningTransport,
)
from routeride.adapters.ftms_transport import CONTROL_POINT, POWER_RANGE
from routeride.application.clock import RealtimeClock
from routeride.application.training import SessionConflict, TrainingEngine
from routeride.domain.training import Phase
from routeride.main import create_app


def run(coro):
    return asyncio.run(coro)


def setup():
    transport = DemoCommissioningTransport()
    trainer = CommissioningTrainer(transport, timeout_s=0.025)
    engine = TrainingEngine(segment(), 'First ride', trainer, RealtimeClock(),
                            device_id='fake:ftms', trainer_type='ble_test', telemetry_only=True)
    return engine, trainer, transport


def test_passive_prepare_then_explicit_bounded_test_and_matching_stop():
    async def scenario():
        engine, trainer, transport = setup()
        try:
            await engine.prepare()
            await flush()
            assert engine.commissioning_status()['can_start']
            assert transport.sent_commands == [] and not transport.armed
            report = await engine.commissioning_action('start')
            assert report['status'] == 'running' and report['target_power_w'] == 20
            assert transport.sent_commands == [b'\x00', b'\x05\x14\x00', b'\x07']
            with pytest.raises(SessionConflict):
                await engine.action('start')
            with pytest.raises(SessionConflict):
                await engine.commissioning_action('start')
            with pytest.raises(SessionConflict):
                await engine.commissioning_action('stop', 'old')
            stopped = await engine.commissioning_action('stop', report['test_id'])
            assert stopped['status'] == 'finished' and stopped['stop_confirmed'] is True
            assert transport.sent_commands[-1] == b'\x08\x01'
            assert not transport.connected and not transport.armed
            assert engine.snapshot().state == Phase.FINISHED
            assert engine.snapshot().elapsed_s == 0
            repeated = await engine.commissioning_action('stop', report['test_id'])
            for field in ['status','test_id','reason','stop_confirmed']:
                assert repeated[field] == stopped[field]
            with pytest.raises(SessionConflict):
                await engine.commissioning_action('start')
        finally:
            await engine.close()
    run(scenario())


@pytest.mark.parametrize('limits,expected', [
    ((0,1000,1),20), ((5,1000,10),15), ((10,15,1),15),
    ((30,1000,1),None), ((0,1000,0),None), ((-1,1000,1),None),
    ((10,5,1),None), ((0,4,1),None),
])
def test_limits_and_step_must_prove_a_small_legal_target(limits, expected):
    async def scenario():
        engine, trainer, transport = setup()
        original = transport.read

        async def read(characteristic):
            return struct.pack('<hhH', *limits) if characteristic == POWER_RANGE \
                else await original(characteristic)
        transport.read = read
        try:
            await engine.prepare()
            await flush()
            assert trainer.test_target_w == expected
            assert bool(engine.commissioning_status()['can_start']) == (expected is not None)
            assert transport.sent_commands == []
        finally:
            await engine.close()
    run(scenario())


@pytest.mark.parametrize('missing', ['feature','control','range','malformed'])
def test_unsupported_device_remains_readonly(missing):
    async def scenario():
        engine, trainer, transport = setup()
        if missing == 'feature':
            transport.feature_bytes = bytes(8)
        elif missing in {'control','range'}:
            transport.profile.characteristics.pop(
                CONTROL_POINT if missing == 'control' else POWER_RANGE
            )
        else:
            original = transport.read

            async def read(characteristic):
                return b'\x00' if characteristic == POWER_RANGE else await original(characteristic)
            transport.read = read
        try:
            assert (await engine.prepare()).state == Phase.READY
            await flush()
            assert not engine.commissioning_status()['can_start']
            with pytest.raises(SessionConflict):
                await engine.commissioning_action('start')
            assert not transport.sent_commands
        finally:
            await engine.close()
    run(scenario())


@pytest.mark.parametrize('frame', [
    '44 00 08 07 00 00 96 00',
    '44 00 08 07 a0 00 c9 00',
    '04 00 08 07 a0 00',
])
def test_unsafe_live_values_stop_test(frame):
    async def scenario():
        engine, trainer, transport = setup()
        try:
            await engine.prepare()
            await flush()
            await engine.commissioning_action('start')
            await asyncio.sleep(0.04)  # Windows monotonic timestamps can have coarse resolution.
            transport.emit_data(bytes.fromhex(frame))
            await flush()
            await asyncio.sleep(0.3)
            assert engine.commissioning_status()['status'] == 'fault'
            assert engine.commissioning_status()['reason'] == 'telemetry_unsafe'
            assert engine.commissioning_status()['stop_confirmed'] is True
            assert not transport.connected
        finally:
            await engine.close()
    run(scenario())


def test_server_deadline_stops_without_browser_and_shutdown_cleans_up(monkeypatch):
    import routeride.application.training as training
    monkeypatch.setattr(training, 'FIRST_TEST_DURATION_S', 0.05)

    async def scenario():
        engine, trainer, transport = setup()
        await engine.prepare()
        await flush()
        await engine.commissioning_action('start')
        await asyncio.sleep(0.3)
        assert engine.commissioning_status()['reason'] == 'time_limit'
        assert engine.commissioning_status()['stop_confirmed'] is True
        assert not transport.connected
        await engine.close()
        engine, trainer, transport = setup()
        await engine.prepare()
        await flush()
        await engine.commissioning_action('start')
        await engine.close()
        assert not transport.connected and not transport.armed and engine._test_task is None
        assert transport.sent_commands[-1] == b'\x08\x01'
    run(scenario())


@pytest.mark.parametrize('responses', [
    [b'\x80\x00\x05'], [None], [b'\x80\x07\x01'],
    [b'\x80\x00\x01', b'\x80\x05\x01', b'\x80\x07\x01', None],
])
def test_rejection_timeout_mismatch_and_unconfirmed_stop_are_visible(responses):
    async def scenario():
        engine, trainer, transport = setup()
        transport.responses = list(responses)
        try:
            await engine.prepare()
            await flush()
            report = await engine.commissioning_action('start')
            if report['status'] == 'running':
                report = await engine.commissioning_action('stop', report['test_id'])
                assert report['stop_confirmed'] is False
            assert report['status'] == 'fault'
            assert not transport.connected and not transport.armed
            assert b'\x08\x01' in transport.sent_commands
        finally:
            await engine.close()
    run(scenario())


def test_http_confirmation_identity_and_active_mutations(tmp_path):
    app = create_app(library_path=tmp_path/'library.sqlite3')
    with TestClient(app, base_url='http://127.0.0.1') as client:
        devices = client.post('/api/v1/trainers/scan', json={'mode':'ble_test'}).json()['devices']
        xml = (Path(__file__).parents[2]/'fixtures/gpx/synthetic-training.gpx').read_bytes()
        prepared = client.post('/api/v1/sessions?track_index=0&segment_index=0&trainer_id='
                               + devices[0]['id'], content=xml,
                               headers={'Content-Type':'application/gpx+xml'})
        assert prepared.status_code == 201, prepared.text
        sid = prepared.json()['id']
        url = '/api/v1/trainers/test/'+sid
        assert client.post(url, json={
            'action':'start','confirmed':True,
            'test_id':'00000000-0000-4000-8000-000000000000'
        }).status_code == 409
        for confirmation in [False, 1, 'true', None]:
            assert client.post(url, json={
                'action':'start','confirmed':confirmation
            }).status_code == 422
        import time
        for _ in range(20):
            if client.get(url).json()['can_start']:
                break
            time.sleep(0.01)
        started = client.post(url, json={'action':'start','confirmed':True})
        assert started.status_code == 200, started.text
        report = started.json()
        assert report['status'] == 'running'
        assert client.post('/api/v1/trainers/scan', json={'mode':'ble_test'}).status_code == 409
        assert client.post(f'/api/v1/sessions/{sid}/actions',json={
            'action':'start'
        }).status_code == 409
        assert client.post('/api/v1/backups/create',json={
            'expected_session_id':sid
        }).status_code == 409
        assert client.post(url,json={
            'action':'stop','confirmed':True,
            'test_id':'00000000-0000-4000-8000-000000000000'
        }).status_code == 409
        ended = client.post(url,json={
            'action':'stop','confirmed':True,'test_id':report['test_id']
        })
        assert ended.json()['stop_confirmed'] is True
        assert sid not in client.get('/api/v1/history').text
        assert client.get('/api/v1/trainers/test/other').status_code == 404


def test_os_transport_remains_disarmed_and_rejects_other_commands():
    async def scenario():
        transport = BleakTestTransport()
        for payload in [b'\x00', b'\x05\x14\x00', b'\x11\x00', b'\x05\xff\x7f']:
            with pytest.raises(PermissionError):
                await transport.write_control(payload)
        transport.arm_test(True)
        assert not transport.connected
        with pytest.raises(PermissionError):
            await transport.write_control(b'\x00')
        await transport.disconnect()
        assert not transport._armed
    run(scenario())


def test_authenticated_reader_and_csrf_cannot_start_hardware_test(tmp_path):
    from test_access import CODE, ORIGIN, login

    from routeride.application.access import AccessConfig

    app = create_app(library_path=tmp_path/'lan.sqlite3',
                     access_config=AccessConfig.lan(ORIGIN, CODE))
    url = '/api/v1/trainers/test/00000000-0000-4000-8000-000000000000'
    with TestClient(app, base_url=ORIGIN) as client:
        assert client.get(url).status_code == 401
        headers, _ = login(client)
        assert client.get(url, headers=headers).status_code == 404
        assert client.post(url, headers=headers, json={
            'action':'start','confirmed':True
        }).status_code == 409
        bad = {k:v for k,v in headers.items() if k != 'x-routeride-csrf'}
        assert client.post(url, headers=bad, json={
            'action':'start','confirmed':True
        }).status_code == 403


def test_writable_bleak_boundary_uses_indications_and_only_armed_low_commands():
    from types import SimpleNamespace

    from test_ble_telemetry import FakeBleakClient, FakeScanner

    class Client(FakeBleakClient):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.callbacks, self.commands = {}, []
            self.services[0].characteristics += [
                SimpleNamespace(uuid=CONTROL_POINT, properties=['write','indicate']),
                SimpleNamespace(uuid=POWER_RANGE, properties=['read']),
            ]

        async def read_gatt_char(self, characteristic):
            if characteristic == POWER_RANGE:
                return struct.pack('<hhH', 0,1000,1)
            return bytes.fromhex('00 40 00 00 08 20 00 00')

        async def start_notify(self, characteristic, callback):
            self.callbacks[characteristic] = callback

        async def write_gatt_char(self, characteristic, payload, *, response):
            assert characteristic == CONTROL_POINT and response is True
            self.commands.append(payload)
            self.callbacks[CONTROL_POINT](None, bytearray((0x80,payload[0],1)))

    async def scenario():
        transport = BleakTestTransport(scanner=FakeScanner, client_factory=Client)
        devices = await transport.discover()
        trainer = CommissioningTrainer(transport)
        await trainer.connect(devices[0].device_id)
        client = Client.instances[-1]
        assert trainer.test_target_w == 20 and client.commands == []
        await trainer.begin_test()
        assert client.commands == [b'\x00',b'\x05\x14\x00',b'\x07']
        with pytest.raises(PermissionError):
            await transport.write_control(b'\x11\x00')
        assert await trainer.end_test()
        assert client.commands[-1] == b'\x08\x01'
        await trainer.disconnect()
        assert not transport.connected and not transport._armed
    run(scenario())


@pytest.mark.parametrize('frame', [
    '44 00 08 07 00 00 96 00',
    '44 00 08 07 3a 00 96 00',
    '44 00 08 07 f2 00 96 00',
    '44 00 08 07 a0 00 c9 00',
    '04 00 08 07 a0 00',
])
def test_unsafe_initial_data_cannot_authorize_any_command(frame):
    async def scenario():
        engine, trainer, transport = setup()
        try:
            await engine.prepare()
            await flush()
            await asyncio.sleep(0.04)
            transport.emit_data(bytes.fromhex(frame))
            await flush()
            assert not engine.commissioning_status()['can_start']
            with pytest.raises(SessionConflict):
                await engine.commissioning_action('start')
            assert transport.sent_commands == [] and not transport.armed
        finally:
            await engine.close()
    run(scenario())


def test_disconnect_during_test_records_unconfirmed_stop_without_reconnect():
    async def scenario():
        engine, trainer, transport = setup()
        try:
            await engine.prepare()
            await flush()
            await engine.commissioning_action('start')
            transport.simulate_disconnect()
            await flush()
            assert engine.commissioning_status()['status'] == 'fault'
            assert engine.commissioning_status()['stop_confirmed'] is False
            assert not transport.connected and not transport.armed
            assert not engine.commissioning_status()['can_start']
        finally:
            await engine.close()
    run(scenario())


def test_cancelled_start_stops_and_truncates_the_owned_connection():
    async def scenario():
        engine, trainer, transport = setup()
        original = transport.write_control

        async def write(payload):
            if payload == b'\x00':
                await asyncio.Event().wait()
            await original(payload)
        transport.write_control = write
        try:
            await engine.prepare()
            await flush()
            pending = asyncio.create_task(engine.commissioning_action('start'))
            await flush()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
            report = engine.commissioning_status()
            assert report['status'] == 'fault' and report['reason'] == 'cancelled'
            assert report['stop_confirmed'] is True
            assert not transport.connected and not transport.armed
        finally:
            await engine.close()
    run(scenario())


def test_unexpected_driver_exception_also_revokes_control_and_disconnects():
    async def scenario():
        engine, trainer, transport = setup()

        async def broken(_payload):
            raise RuntimeError("Synthetic driver failure")
        transport.write_control = broken
        try:
            await engine.prepare()
            await flush()
            report = await engine.commissioning_action('start')
            assert report['status'] == 'fault' and report['stop_confirmed'] is False
            assert not transport.armed and not transport.connected
        finally:
            await engine.close()
    run(scenario())


def test_failed_disconnect_is_not_reported_as_a_successful_end():
    async def scenario():
        engine, trainer, transport = setup()
        original = transport.disconnect

        async def broken():
            raise RuntimeError("Synthetic disconnect failure")
        try:
            await engine.prepare()
            await flush()
            report = await engine.commissioning_action('start')
            transport.disconnect = broken
            ended = await engine.commissioning_action('stop', report['test_id'])
            assert ended['status'] == 'fault'
            assert ended['reason'] == 'disconnect_failed'
            assert ended['stop_confirmed'] is True
            assert not transport.armed
            assert not ended['can_start']
        finally:
            transport.disconnect = original
            await engine.close()
    run(scenario())
