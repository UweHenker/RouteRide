"""#261: display and PC stay awake during a ride, and only then."""

import ctypes
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_training_engine import ManualClock, pulse

from routeride.adapters.mock_trainer import MockTrainer
from routeride.adapters.power_guard import (
    INVALID_HANDLE_VALUE,
    POWER_REQUEST_CONTEXT_SIMPLE_STRING,
    MacPowerGuard,
    WindowsPowerGuard,
    platform_power_guard,
)
from routeride.application.keep_awake import KeepAwake, NoPowerGuard, PowerGuardError
from routeride.application.training import SessionManager, TrainingEngine
from routeride.diagnostic_trace import DiagnosticTrace
from routeride.domain.training import Phase
from routeride.main import create_app

FIXTURE = Path(__file__).parents[2] / "fixtures/gpx/synthetic-training.gpx"


class FakeGuard:
    supported = True

    def __init__(self, fail: str | None = None) -> None:
        self.calls: list[str] = []
        self.fail = fail

    def _run(self, action: str) -> None:
        self.calls.append(action)
        if self.fail == action:
            raise PowerGuardError("display", 5)

    def acquire(self) -> None:
        self._run("acquire")

    def release(self) -> None:
        self._run("release")


def test_held_from_start_through_pause_until_the_end():
    guard, trace = FakeGuard(), DiagnosticTrace()
    awake = KeepAwake(guard, trace)
    for phase in (Phase.CONNECTING, Phase.READY):
        awake.follow(phase)
    assert guard.calls == []
    for phase in (Phase.RUNNING, Phase.PAUSED, Phase.RUNNING):
        awake.follow(phase)
        assert awake.status == "active"
    assert guard.calls == ["acquire"]
    awake.follow(Phase.FINISHED)
    awake.release()
    assert (guard.calls, awake.status) == (["acquire", "release"], "off")
    assert [e["status"] for e in trace.snapshot()["events"]] == ["active", "released"]


@pytest.mark.parametrize("phase", [Phase.FINISHED, Phase.FAULT, Phase.DISCONNECTED])
def test_every_end_of_a_ride_releases(phase):
    guard = FakeGuard()
    awake = KeepAwake(guard)
    awake.follow(Phase.RUNNING)
    awake.follow(phase)
    assert guard.calls[-1] == "release"


def test_a_refusal_is_visible_and_logged_but_no_exception():
    trace = DiagnosticTrace()
    awake = KeepAwake(FakeGuard("acquire"), trace)
    awake.follow(Phase.RUNNING)
    assert awake.status == "failed"
    error = next(e for e in trace.snapshot()["events"] if e["event"] == "keep_awake_error")
    assert (error["action"], error["step"], error["code"]) == ("acquire", "display", 5)
    awake.follow(Phase.PAUSED)
    awake.follow(Phase.FINISHED)
    assert awake.status == "off"
    awake.follow(Phase.RUNNING)  # The next ride tries again.
    assert awake.status == "failed"


def test_a_failed_release_and_a_system_without_support():
    trace = DiagnosticTrace()
    awake = KeepAwake(FakeGuard("release"), trace)
    awake.follow(Phase.RUNNING)
    awake.follow(Phase.FAULT)
    assert trace.snapshot()["events"][-1]["status"] == "release_failed"
    other = KeepAwake(NoPowerGuard())
    other.follow(Phase.RUNNING)
    assert other.status == "unsupported"
    with pytest.raises(PowerGuardError):
        NoPowerGuard().acquire()


class FakeKernel32:
    def __init__(self, handle=77, refuse=None, close=1) -> None:
        self.handle, self.refuse, self.close, self.calls = handle, refuse, close, []

    def PowerCreateRequest(self, context):  # noqa: N802
        value = context._obj
        self.calls.append(("create", value.Version, value.Flags, value.Reason.SimpleReasonString))
        return self.handle

    def PowerSetRequest(self, handle, kind):  # noqa: N802
        self.calls.append(("set", handle, kind))
        return int(kind != self.refuse)

    def PowerClearRequest(self, handle, kind):  # noqa: N802
        self.calls.append(("clear", handle, kind))
        return 1

    def CloseHandle(self, handle):  # noqa: N802
        self.calls.append(("close", handle))
        return self.close


def test_windows_requests_display_and_system_and_frees_the_handle():
    kernel32 = FakeKernel32()
    guard = WindowsPowerGuard(kernel32)
    guard.acquire()
    guard.acquire()
    assert kernel32.calls == [
        ("create", 0, POWER_REQUEST_CONTEXT_SIMPLE_STRING, "RouteRide: Training läuft"),
        ("set", 77, 0),
        ("set", 77, 1),
    ]
    guard.release()
    guard.release()
    assert kernel32.calls[3:] == [("clear", 77, 0), ("clear", 77, 1), ("close", 77)]


@pytest.mark.parametrize(
    "kernel32, step, closed",
    [
        (FakeKernel32(handle=INVALID_HANDLE_VALUE), "create", False),
        (FakeKernel32(refuse=0), "display", True),
        (FakeKernel32(refuse=1), "system", True),
    ],
)
def test_windows_failures_leave_no_handle_behind(kernel32, step, closed):
    guard = WindowsPowerGuard(kernel32)
    with pytest.raises(PowerGuardError) as error:
        guard.acquire()
    assert error.value.step == step
    assert (("close", 77) in kernel32.calls) is closed


def test_windows_reports_a_failed_close():
    guard = WindowsPowerGuard(FakeKernel32(close=0))
    guard.acquire()
    with pytest.raises(PowerGuardError):
        guard.release()


@pytest.mark.skipif(sys.platform != "win32", reason="real Windows power API")
def test_windows_accepts_the_real_request():
    guard = WindowsPowerGuard()
    guard.acquire()
    guard.release()
    assert ctypes.sizeof(ctypes.c_void_p) == 8


@pytest.mark.skipif(sys.platform == "win32", reason="needs a POSIX helper program")
def test_macos_helper_runs_until_release(tmp_path):
    helper = tmp_path / "caffeinate"
    helper.write_text(f'#!/bin/sh\necho "$@" > "{tmp_path}/args"\nexec sleep 30\n')
    helper.chmod(0o755)
    guard = MacPowerGuard(str(helper))
    guard.acquire()
    process = guard._process
    assert process is not None and process.poll() is None
    assert process.args[1:4] == ["-d", "-i", "-w"]
    guard.release()
    guard.release()
    assert process.poll() is not None


def test_macos_without_the_helper_fails_clearly(tmp_path):
    with pytest.raises(PowerGuardError) as error:
        MacPowerGuard(str(tmp_path / "missing")).acquire()
    assert error.value.step == "start"


def test_the_platform_decides():
    assert isinstance(platform_power_guard("win32"), WindowsPowerGuard)
    assert isinstance(platform_power_guard("darwin"), MacPowerGuard)
    assert platform_power_guard("linux").supported is False


def test_a_ride_over_http_holds_and_releases_also_at_shutdown():
    clock = ManualClock()

    def factory(profile, name):
        return TrainingEngine(profile, name, MockTrainer(clock=clock), clock, telemetry_wait_s=60.0)

    guard = FakeGuard()
    app = create_app(SessionManager(factory), power_guard=guard)

    def prepare(client):
        return client.post(
            "/api/v1/sessions",
            params={"track_index": 0, "segment_index": 0},
            content=FIXTURE.read_bytes(),
            headers={"Content-Type": "application/gpx+xml"},
        ).json()

    def act(client, session, action):
        return client.post(
            f"/api/v1/sessions/{session['id']}/actions", json={"action": action}
        ).json()

    with TestClient(app) as client:
        session = prepare(client)
        assert session["keep_awake"] == "off" and guard.calls == []
        client.portal.call(pulse, clock)
        assert act(client, session, "start")["keep_awake"] == "active"
        assert act(client, session, "pause")["keep_awake"] == "active"
        assert act(client, session, "stop")["keep_awake"] == "off"
        assert guard.calls == ["acquire", "release"]
        session = prepare(client)
        client.portal.call(pulse, clock)
        act(client, session, "start")
    assert guard.calls == ["acquire", "release"] * 2
