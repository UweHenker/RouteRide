import asyncio
import csv
import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_access import ORIGIN, login
from test_sessions_api import action, prepare

from routeride.application.access import AccessConfig
from routeride.application.test_guide import test_route_gpx as route_bytes
from routeride.main import create_app


def app_at(tmp_path):
    return create_app(library_path=tmp_path / 'routes.db', test_export_root=tmp_path / 'Downloads')


def test_guide_writes_initial_evidence_and_respects_user_observations(tmp_path):
    with TestClient(app_at(tmp_path)) as client:
        assert client.get('/api/v1/test-guide').json()['folder'] is None
        first = client.post('/api/v1/test-guide/start', json={'version': '0.2.3401'}).json()
        folder = Path(first['folder'])
        assert first['active'] and folder.is_dir()
        assert folder.parent == tmp_path / 'Downloads' / 'RouteRide-Tests'
        assert (folder / 'testvorlage-1500m.gpx').read_bytes() == route_bytes()
        assert json.loads((folder / 'diagnose.json').read_text())['trainer'] is None
        assert client.post('/api/v1/test-guide/start', json={}).json()['folder'] == str(folder)
        client.post('/api/v1/test-guide/observation', json={'step': 0, 'result': 'problem'})
        report = json.loads((folder / 'testablauf.json').read_text())
        assert report['observations'][0]['result'] == 'problem'
        client.post('/api/v1/test-guide/observation', json={'step': 0, 'result': 'problem'})
        assert len(client.get('/api/v1/test-guide').json()['observations']) == 1
        final = client.post('/api/v1/test-guide/finish').json()
        assert not final['active'] and final['saved_at']
        with zipfile.ZipFile(final['archive']) as z:
            expected = {'diagnose.json', 'testablauf.json', 'testvorlage-1500m.gpx'}
            assert expected <= set(z.namelist())


def test_background_save_on_training_end_without_browser_polling(tmp_path):
    with TestClient(app_at(tmp_path)) as client:
        client.post('/api/v1/test-guide/start', json={})
        state = prepare(client).json()
        async def sample():
            from routeride.domain.trainer import TelemetrySample, TelemetryValues
            engine = client.app.state.training_sessions.current
            async with engine._lock:
                await engine._receive(TelemetrySample(engine._clock.now_s(), TelemetryValues()))
        client.portal.call(sample)
        action(client, state['id'], 'start').raise_for_status()
        action(client, state['id'], 'stop').raise_for_status()
        client.portal.call(asyncio.sleep, 1.2)
        status = client.get('/api/v1/test-guide').json()
        assert not status['active'] and status['reason'] == 'training_finished'
        folder = Path(status['folder'])
        assert 'training.csv' in status['files']
        rows = list(csv.DictReader((folder / 'messwerte.csv').open(encoding='utf-8-sig')))
        assert rows[-1]['state'] == 'finished'
        assert (folder / 'training.csv').stat().st_size > 100
        assert json.loads((folder / 'trainingszustand.json').read_text())['id'] == state['id']


def test_previous_terminal_session_does_not_finish_a_new_guide(tmp_path):
    with TestClient(app_at(tmp_path)) as client:
        sid = prepare(client).json()['id']
        action(client, sid, 'stop')
        status = client.post('/api/v1/test-guide/start', json={}).json()
        assert status['active'] and status['reason'] is None


def test_storage_failure_is_reported_without_claiming_saved_files(tmp_path):
    root = tmp_path / 'not-a-folder'
    root.write_text('occupied')
    with TestClient(create_app(library_path=tmp_path / 'r.db', test_export_root=root)) as client:
        status = client.post('/api/v1/test-guide/start', json={}).json()
        assert status['error'] and not status['active'] and status['saved_at'] is None


def test_shutdown_saves_partial_guide_without_an_explicit_finish(tmp_path):
    with TestClient(app_at(tmp_path)) as client:
        folder = Path(client.post('/api/v1/test-guide/start', json={}).json()['folder'])
    assert folder.with_suffix('.zip').exists()
    assert not json.loads((folder / 'testablauf.json').read_text())['active']


@pytest.mark.parametrize('body', [
    {'step': 99, 'result': 'ok'}, {'step': 0, 'result': 'fabricated'},
])
def test_guide_rejects_invalid_steps_and_outcomes(tmp_path, body):
    with TestClient(app_at(tmp_path)) as client:
        assert client.post('/api/v1/test-guide/observation', json=body).status_code == 422
        invalid = client.post('/api/v1/test-guide/start', json={'folder': '/anywhere'})
        assert invalid.status_code == 422


def test_guide_needs_authenticated_controller_in_lan(tmp_path):
    app = create_app(library_path=tmp_path / 'r.db', test_export_root=tmp_path,
                     access_config=AccessConfig.lan(ORIGIN, 'synthetic-test-access-code-32-chars'))
    with TestClient(app, base_url=ORIGIN) as client:
        assert client.get('/api/v1/test-guide').status_code == 401
        headers, _ = login(client)
        assert client.post('/api/v1/test-guide/start', json={}, headers=headers).status_code == 409
        assert client.post('/api/v1/access/control', headers=headers).status_code == 200
        assert client.post('/api/v1/test-guide/start', json={}, headers=headers).status_code == 200


def test_slow_evidence_write_does_not_hold_up_stop(tmp_path):
    import threading
    from time import monotonic

    with TestClient(app_at(tmp_path)) as client:
        client.post('/api/v1/test-guide/start', json={}).raise_for_status()
        sid = prepare(client).json()['id']
        recorder = client.app.state.test_guide
        original = recorder._write
        entered, release = threading.Event(), threading.Event()
        def slow(*args):
            entered.set()
            release.wait(5)
            original(*args)
        recorder._write = slow
        worker = threading.Thread(target=lambda: client.post('/api/v1/test-guide/observation',
                                   json={'step': 0, 'result': 'problem'}))
        worker.start()
        try:
            assert entered.wait(2)
            start = monotonic()
            assert action(client, sid, 'stop').status_code == 200
            assert monotonic() - start < 1
        finally:
            release.set()
            worker.join(3)


def test_time_limit_closes_recording_without_any_trainer_command(tmp_path):
    from routeride.application.test_guide import MAX_TEST_SECONDS

    with TestClient(app_at(tmp_path)) as client:
        client.post('/api/v1/test-guide/start', json={})
        recorder = client.app.state.test_guide
        recorder._started_s -= MAX_TEST_SECONDS
        client.portal.call(asyncio.sleep, 1.2)
        status = client.get('/api/v1/test-guide').json()
        assert not status['active'] and status['reason'] == 'time_limit'
        assert Path(status['archive']).exists()
        assert client.get('/api/v1/sessions/current').json() is None


def test_windows_downloads_lookup_uses_known_folder_and_frees_native_memory(monkeypatch):
    import ctypes
    from types import SimpleNamespace

    from routeride.application import test_guide

    memory = ctypes.create_unicode_buffer('D:\\Umgeleitet\\Downloads')
    freed = []
    def get_folder(_guid, _flags, _token, result):
        ctypes.cast(result, ctypes.POINTER(ctypes.c_void_p))[0] = ctypes.addressof(memory)
        return 0
    def free(pointer):
        freed.append(pointer.value)
    monkeypatch.setattr(test_guide.sys, 'platform', 'win32')
    monkeypatch.setattr(ctypes, 'windll', SimpleNamespace(
        shell32=SimpleNamespace(SHGetKnownFolderPath=get_folder),
        ole32=SimpleNamespace(CoTaskMemFree=free)), raising=False)
    assert str(test_guide.downloads_directory()) == 'D:\\Umgeleitet\\Downloads'
    assert freed == [ctypes.addressof(memory)]


def test_persistent_timeline_retains_events_after_memory_ring_wraps(tmp_path):
    with TestClient(app_at(tmp_path)) as client:
        folder = Path(client.post('/api/v1/test-guide/start', json={}).json()['folder'])
        before = (folder / 'ereignisse.jsonl').read_text()
        for number in range(1100):
            client.app.state.diagnostic_trace.record('synthetic', sequence_in_test=number)
        client.post('/api/v1/test-guide/observation', json={'step': 0, 'result': 'problem'})
        content = (folder / 'ereignisse.jsonl').read_text()
        assert content.startswith(before)
        assert '"sequence_in_test": 1099' in content
        rows = [json.loads(line) for line in content.splitlines()]
        assert [row['sequence'] for row in rows] == sorted({row['sequence'] for row in rows})


def test_failed_attempt_then_success_records_current_session_and_both_routes(tmp_path):
    with TestClient(app_at(tmp_path)) as client:
        folder = Path(client.post('/api/v1/test-guide/start', json={}).json()['folder'])
        failed = prepare(client).json()
        engine = client.app.state.training_sessions.current
        client.portal.call(engine._fail, 'ftms_link_timeout')
        client.portal.call(client.app.state.test_guide._capture)
        status = client.get('/api/v1/test-guide').json()
        assert status['active'] and status['reason'] == 'attempt_failed_retry_available'
        assert status['session_id'] == failed['id']
        next_session = client.post('/api/v1/sessions?track_index=0&segment_index=0',
                                   content=route_bytes(),
                                   headers={'content-type': 'application/gpx+xml'}).json()
        async def sample():
            from routeride.domain.trainer import TelemetrySample, TelemetryValues
            engine = client.app.state.training_sessions.current
            async with engine._lock:
                await engine._receive(TelemetrySample(engine._clock.now_s(), TelemetryValues()))
        client.portal.call(sample)
        client.portal.call(client.app.state.test_guide._capture)
        status = client.get('/api/v1/test-guide').json()
        assert status['active'] and status['route_matches']
        assert status['session_id'] == next_session['id'] and not status['reason']
        action(client, next_session['id'], 'start').raise_for_status()
        action(client, next_session['id'], 'stop').raise_for_status()
        client.portal.call(client.app.state.test_guide._capture)
        status = client.get('/api/v1/test-guide').json()
        assert not status['active'] and status['reason'] == 'training_finished'
        saved = json.loads((folder / 'trainingszustand.json').read_text(encoding='utf-8'))
        assert saved['id'] == next_session['id'] and saved['state'] == 'finished'
        assert json.loads((folder / f"zustand-{failed['id']}.json").read_text())['state'] == 'fault'
        rows = list(csv.DictReader((folder / 'messwerte.csv').open(encoding='utf-8-sig')))
        assert rows[-1]['session_id'] == next_session['id']
        assert (folder / f"training-{next_session['id']}.csv").exists()
        assert (folder / f"strecke-{failed['id']}.gpx").exists()
        assert (folder / f"strecke-{next_session['id']}.gpx").exists()
        assert '1500' not in (folder / f"strecke-{failed['id']}.gpx").read_text()[:100]


def test_actual_segment_export_is_not_replaced_by_test_template(tmp_path):
    from routeride.adapters.route_import import parse_route
    from routeride.domain.route_profile import build_profile
    with TestClient(app_at(tmp_path)) as client:
        folder = Path(client.post('/api/v1/test-guide/start', json={}).json()['folder'])
        session = prepare(client).json()
        client.portal.call(client.app.state.test_guide._capture)
        assert not client.get('/api/v1/test-guide').json()['route_matches']
        payload = (folder / f"strecke-{session['id']}.gpx").read_bytes()
        segment = build_profile(parse_route(payload)).segments[0]
        actual = client.app.state.training_sessions.current.segment
        assert abs(segment.distance_m - actual.distance_m) < .001
        assert [(p.latitude_deg, p.longitude_deg, p.elevation_m) for p in segment.points] == [
            (p.latitude_deg, p.longitude_deg, p.elevation_m) for p in actual.points]
        assert (folder / 'testvorlage-1500m.gpx').read_bytes() == route_bytes()


def test_waypoint_acknowledgement_is_session_bound_and_only_marks_message_read(tmp_path):
    with TestClient(app_at(tmp_path)) as client:
        client.post('/api/v1/test-guide/start', json={})
        session = client.post('/api/v1/sessions?track_index=0&segment_index=0',
                                   content=route_bytes(),
                              headers={'content-type': 'application/gpx+xml'}).json()
        body = {'session_id': session['id'], 'index': 0}
        assert client.post('/api/v1/test-guide/waypoint', json=body).status_code == 409
        async def sample():
            from routeride.domain.trainer import TelemetrySample, TelemetryValues
            engine = client.app.state.training_sessions.current
            async with engine._lock:
                await engine._receive(TelemetrySample(engine._clock.now_s(), TelemetryValues()))
        client.portal.call(sample)
        action(client, session['id'], 'start').raise_for_status()
        result = client.post('/api/v1/test-guide/waypoint', json=body)
        result.raise_for_status()
        assert result.json()['waypoints'][0]['result'] == 'message_acknowledged'
        assert result.json()['observations'] == []
        response = client.post('/api/v1/test-guide/waypoint', json={**body, 'index': 4})
        assert response.status_code == 409
        response = client.post('/api/v1/test-guide/waypoint', json={**body, 'index': 20})
        assert response.status_code == 422
        assert len(client.post('/api/v1/test-guide/waypoint', json=body).json()['waypoints']) == 1


def test_downloadable_fixture_and_integrated_route_are_identical():
    fixture = Path(__file__).resolve().parents[2] / 'fixtures/gpx/routeride-guided-test-1500m.gpx'
    assert fixture.read_bytes() == route_bytes()
    from routeride.application.test_guide import _guide_segment
    from routeride.domain.route_profile import interpolate
    segment = _guide_segment()
    assert 1499 < segment.distance_m < 1501
    assert abs(interpolate(segment, 100).grade_pct) < .001
    assert abs(interpolate(segment, 350).grade_pct - 2) < .001
    assert abs(interpolate(segment, 950).grade_pct + 2) < .001


def test_status_does_not_finish_before_archive_is_ready(tmp_path):
    import threading
    with TestClient(app_at(tmp_path)) as client:
        client.post('/api/v1/test-guide/start', json={})
        recorder = client.app.state.test_guide
        original = recorder._zip
        entered, release = threading.Event(), threading.Event()
        def slow_zip():
            entered.set()
            release.wait(5)
            original()
        recorder._zip = slow_zip
        worker = threading.Thread(target=lambda: client.post('/api/v1/test-guide/finish'))
        worker.start()
        try:
            assert entered.wait(2)
            status = client.get('/api/v1/test-guide').json()
            assert status['active'] and not status['archive']
        finally:
            release.set()
            worker.join(3)
        status = client.get('/api/v1/test-guide').json()
        assert not status['active'] and Path(status['archive']).is_file()
