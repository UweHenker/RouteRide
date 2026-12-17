import asyncio
import csv
import json
from functools import partial
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_ftms_gears import sample, setup

from routeride.adapters.ftms_trainer import FTMSTrainer
from routeride.application.training import SessionConflict, SessionManager, TrainingEngine
from routeride.domain import fixed_power_test as programme
from routeride.main import create_app


def run(coro):
    return asyncio.run(coro)


async def wait_until(predicate):
    async with asyncio.timeout(3):
        while not predicate():
            await asyncio.sleep(.01)


def test_programme_has_exact_plateaus_and_only_five_watt_steps():
    targets = [0] + [w for w, _, _ in programme.STEPS]
    assert max(targets) == 200 and targets[-1] == 150
    assert all(abs(a - b) <= 5 for a, b in zip(targets, targets[1:], strict=False))
    assert sum(hold for _, hold, _ in programme.STEPS) + 1 < programme.MAX_SECONDS
    assert [(w, hold, phase) for w, hold, phase in programme.STEPS if phase.startswith('hold')] == [
        (100, 20, 'hold_1'), (150, 20, 'hold_2'), (200, 20, 'hold_3'), (150, 20, 'hold_4')
    ]


def test_explicit_fixed_test_is_exclusive_ramps_and_stops_without_route_motion():
    async def scenario():
        engine, adapter, transport, clock, _ = await setup()
        try:
            await engine._cancel_reader()  # This scenario injects deterministic engine samples.
            await sample(engine, clock, cadence=72, power=50)
            status = engine.commissioning_status()
            assert status['can_start_power_steps'] and not status['can_start']
            assert transport.sent_commands == []
            status = await engine.commissioning_action('start_power_steps')
            assert status['fixed_confirmed_w'] == 0
            assert [c[0] for c in transport.sent_commands] == [0, 5, 7]
            for action in ['start', 'pause']:
                with pytest.raises(SessionConflict):
                    await engine.action(action)
            with pytest.raises(SessionConflict):
                await engine.change_gear(direction=1)
            with pytest.raises(SessionConflict):
                await engine.commissioning_action('stop', 'wrong-id')
            for index in range(len(programme.STEPS)):
                await sample(engine, clock, cadence=72, power=engine._fixed_confirmed_w)
                engine._fixed_next_at = 0  # Advance each real watcher tick without long holds.
                await wait_until(lambda index=index: engine._fixed_index == index + 1)
                assert engine._fixed_confirmed_w == programme.STEPS[index][0]
            engine._fixed_next_at = 0
            await wait_until(lambda: engine.commissioning_status()["status"] != "running")
            status = engine.commissioning_status()
            assert status['status'] == 'finished' and status['reason'] == 'programme_complete'
            assert status['stop_confirmed'] and not transport.connected
            assert transport.sent_commands[-1] == b'\x08\x01'
            assert engine.snapshot().distance_m == 0 and engine.snapshot().elapsed_s == 0
            assert engine.snapshot().load.max_torque_nm == 45
            assert all(c[0] != 0x11 for c in transport.sent_commands)
            targets = [int.from_bytes(c[1:], 'little', signed=True)
                       for c in transport.sent_commands if c[0] == 5]
            assert targets == [0] + [w for w, _, _ in programme.STEPS]
        finally:
            await engine.close()
    run(scenario())


@pytest.mark.parametrize('cadence,power', [(64, 50), (111, 50), (None, 50), (72, None), (72, 231)])
def test_sensor_boundaries_abort_and_disconnect(cadence, power):
    async def scenario():
        engine, _, transport, clock, _ = await setup()
        try:
            await sample(engine, clock, cadence=72, power=50)
            await engine.commissioning_action('start_power_steps')
            await sample(engine, clock, cadence=cadence, power=power)
            await wait_until(lambda: engine.commissioning_status()["status"] != "running")
            report = engine.commissioning_status()
            assert report['status'] == 'fault' and report['reason'] == 'telemetry_unsafe'
            assert report['stop_confirmed'] and not transport.connected
        finally:
            await engine.close()
    run(scenario())


def test_stale_data_deadline_and_shutdown_do_not_need_a_browser():
    async def scenario():
        for mode in ['stale', 'deadline', 'shutdown']:
            engine, _, transport, clock, _ = await setup()
            await sample(engine, clock, cadence=72, power=50)
            await engine.commissioning_action('start_power_steps')
            if mode == 'stale':
                clock.advance(6)
            elif mode == 'deadline':
                engine._fixed_started_at -= programme.MAX_SECONDS
            else:
                await engine.close()
            await wait_until(
                lambda engine=engine: engine.commissioning_status()["status"] != "running"
            )
            status = engine.commissioning_status()
            if mode == 'deadline':
                assert status['status'] == 'fault' and status['reason'] == 'time_limit'
            assert not transport.connected
            assert transport.sent_commands[-1] == b'\x08\x01'
            await engine.close()
    run(scenario())


@pytest.mark.parametrize('settings', [{'maximum': 199}, {'increment': 3}])
def test_incompatible_power_range_never_starts(settings):
    async def scenario():
        engine, _, transport, clock, _ = await setup(**settings)
        try:
            await sample(engine, clock, cadence=72, power=50)
            assert not engine.commissioning_status()['can_start_power_steps']
            with pytest.raises(SessionConflict):
                await engine.commissioning_action('start_power_steps')
            assert transport.sent_commands == []
        finally:
            await engine.close()
    run(scenario())


def test_api_requires_confirmation_and_saves_fixed_test_without_training_history(tmp_path):
    from test_ftms_gears import PowerTransport
    from test_training_engine import ManualClock
    clock = ManualClock()
    transport = PowerTransport()
    def factory(profile, name):
        return TrainingEngine(profile, name,
                              FTMSTrainer(transport, power_mode=True, defer_control=True), clock,
                              device_id='fake:ftms', trainer_type='ble_gear')
    app = create_app(SessionManager(factory), library_path=tmp_path/'routes.db',
                     test_export_root=tmp_path/'Downloads')
    with TestClient(app) as client:
        route = Path(__file__).parents[2]/'fixtures/gpx/Test.GPX'
        prepared = client.post('/api/v1/sessions?track_index=0&segment_index=0',
                               content=route.read_bytes(),
                               headers={'Content-Type':'application/gpx+xml'})
        prepared.raise_for_status()
        sid = prepared.json()['id']
        client.portal.call(partial(sample, app.state.training_sessions.current,
                                   clock, cadence=72, power=50))
        url = '/api/v1/trainers/test/'+sid
        for confirmed in [False, 'true', 1]:
            response = client.post(url, json={'action':'start_power_steps','confirmed':confirmed})
            assert response.status_code == 422
        assert transport.sent_commands == []
        started = client.post(url, json={
            'action':'start_power_steps','confirmed':True, 'version':'0.2.4001'
        })
        started.raise_for_status()
        assert started.json()['fixed_mode']
        assert client.get('/api/v1/test-guide').json()['active']
        app.state.training_sessions.current._fixed_next_at = 0
        client.portal.call(asyncio.sleep, .3)
        stopped = client.post(url, json={'action':'stop', 'confirmed':True,
                                        'test_id':started.json()['test_id']})
        assert stopped.json()['stop_confirmed']
        client.portal.call(asyncio.sleep, 1.2)
        saved = client.get('/api/v1/test-guide').json()
        assert not saved['active'] and saved['archive'] and not saved['route_matches']
        folder = Path(saved['folder'])
        report = json.loads((folder/'leistungstest.json').read_text())
        assert report['fixed_mode'] and report['status'] == 'finished'
        rows = list(csv.DictReader((folder/'messwerte.csv').open(encoding='utf-8-sig')))
        assert 'test_confirmed_power_w' in rows[0]
        assert sid not in client.get('/api/v1/history').text


def test_normal_route_limit_reaches_300w_at_72rpm_without_changing_test_limit():
    from routeride.domain.load_strategy import FTMS_GEAR_LOAD_LIMITS
    from routeride.domain.physics import PhysicsParameters
    from routeride.domain.ride_load import plan_gear_load
    power, torque = 0.0, 0.0
    for _ in range(60):
        target = plan_gear_load(speed_mps=3, grade_pct=8, cadence_rpm=72, gear_ratio=3.5,
                                parameters=PhysicsParameters(), previous_torque_nm=torque,
                                previous_power_w=power, duration_s=1, physical=True)
        assert 0 <= target.target_power_w <= 300
        assert target.command_torque_nm <= 45
        assert target.target_power_w <= power + 20
        power, torque = target.target_power_w, target.command_torque_nm
    assert power == 300 and FTMS_GEAR_LOAD_LIMITS.max_power_w == 300
    assert programme.MAX_POWER_W == 200 and programme.MAX_TORQUE_NM == 30


def test_stop_interrupts_an_unconfirmed_fixed_power_write():
    async def scenario():
        engine, adapter, transport, clock, _ = await setup()
        adapter._command_timeout_s = 3
        try:
            await sample(engine, clock, cadence=72, power=50)
            status = await engine.commissioning_action('start_power_steps')
            transport.responses = [None]
            engine._fixed_next_at = 0
            await wait_until(lambda: engine._interruptible_command is not None)
            assert engine._interruptible_command is not None
            stopped = await asyncio.wait_for(
                engine.commissioning_action('stop', status['test_id']), timeout=.5
            )
            assert stopped['stop_confirmed'] and stopped['status'] == 'finished'
            assert not transport.connected
            assert engine._fixed_confirmed_w is None
        finally:
            await engine.close()
    run(scenario())


def test_unconfirmed_step_is_reported_as_command_failure():
    async def scenario():
        engine, _, transport, clock, _ = await setup()
        try:
            await sample(engine, clock, cadence=72, power=50)
            await engine.commissioning_action('start_power_steps')
            transport.responses = [None]
            engine._fixed_next_at = 0
            await wait_until(lambda: engine.commissioning_status()['status'] != 'running')
            status = engine.commissioning_status()
            assert status['status'] == 'fault' and status['reason'] == 'command_failed'
            assert status['stop_confirmed'] and not transport.connected
        finally:
            await engine.close()
    run(scenario())
