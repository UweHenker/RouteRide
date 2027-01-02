"""Smoke-check the real launcher on an isolated port/database, without a browser."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import nullcontext
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

# A tiny synthetic GPX from the repository; the check runs from the checkout, also for an MSI.
ROUTE = Path(__file__).resolve().parents[1] / "fixtures/gpx/synthetic-original-ride.gpx"
MOCK_TIMEOUT_S = 30


def call(opener, port: int, method: str, path: str, body: bytes | None = None,
         content_type: str = "application/json") -> dict:
    request = Request(f"http://127.0.0.1:{port}{path}", data=body, method=method,
                      headers={"Content-Type": content_type})
    with opener.open(request, timeout=10) as response:
        return json.load(response)


def wait_for(opener, port: int, session_id: str, ready, what: str) -> dict:
    deadline = time.monotonic() + MOCK_TIMEOUT_S
    while time.monotonic() < deadline:
        state = call(opener, port, "GET", f"/api/v1/sessions/{session_id}")
        if ready(state):
            return state
        time.sleep(0.5)
    raise RuntimeError(f"MockTrainer: {what} not reached within {MOCK_TIMEOUT_S} s")


def mock_ride(opener, port: int) -> str:
    """Prepare, start and stop a ride on the MockTrainer through the real API (#221)."""
    route = call(opener, port, "POST", "/api/v1/routes/saved", ROUTE.read_bytes(),
                 "application/gpx+xml")["route"]["id"]
    session = call(opener, port, "POST", "/api/v1/sessions/from-route",
                   json.dumps({"route_id": route}).encode())
    assert session["trainer_type"] == "mock" and session["state"] == "ready", session
    sid = session["id"]
    # Start needs fresh MockTrainer values (409 invalid_transition before).
    wait_for(opener, port, sid, lambda s: s.get("power_w") is not None, "fresh values")
    actions = f"/api/v1/sessions/{sid}/actions"
    start = json.dumps({"action": "start"}).encode()
    assert call(opener, port, "POST", actions, start)["state"] == "running"
    moved = wait_for(opener, port, sid, lambda s: (s.get("distance_m") or 0) > 0, "distance")
    stop = json.dumps({"action": "stop"}).encode()
    assert call(opener, port, "POST", actions, stop)["state"] == "finished"
    print(f"MockTrainer ride: prepared, started, {moved['distance_m']:.1f} m, stopped.", flush=True)
    return sid


installed = len(sys.argv) == 3
root = Path(sys.argv[1]) if installed else Path(__file__).resolve().parents[1]
launcher = [
    str(root / "runtime/python.exe") if installed else sys.executable,
    "-X",
    "utf8",
    str(root / "scripts/start.py"),
    "--no-browser",
]
if installed:
    launcher.append("--installed")
data_context = (
    nullcontext(sys.argv[2]) if installed else tempfile.TemporaryDirectory(prefix="routeride-desktop-")
)
with data_context as temporary:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    env = {
        **os.environ,
        "ROUTERIDE_DATA_DIR": temporary,
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
    }
    opener = build_opener(ProxyHandler({}))
    process = subprocess.Popen(
        [*launcher, "--port", str(port)],
        env=env,
        cwd=root,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    try:
        for _attempt in range(300):
            if process.poll() is not None:
                raise RuntimeError("Desktop launcher exited before readiness")
            try:
                with opener.open(
                    f"http://127.0.0.1:{port}/api/v1/application/instance", timeout=0.5
                ) as response:
                    assert json.load(response)["instance_id"]
                with opener.open(f"http://127.0.0.1:{port}/", timeout=2) as response:
                    assert b'<div id="root">' in response.read()
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("Desktop startup timed out")
        if installed:
            occupied = subprocess.run(
                [*launcher, "--port", str(port)],
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=10,
            )
            assert occupied.returncode == 1 and "ist belegt" in occupied.stderr

        # HTTP can answer before the launcher has observed its own readiness.
        # Await the parent acknowledgement before asking the server to exit.
        assert process.stdout is not None
        for line in process.stdout:
            print(
                line.encode("ascii", errors="backslashreplace").decode("ascii"),
                end="",
                flush=True,
            )
            # Also starts the last release under its former name RouteRide (#274).
            if " ist bereit:" in line:
                break
        else:
            raise RuntimeError("Launcher did not acknowledge its own ready instance")
        # Exit confirms the session the user last saw: the finished MockTrainer ride.
        session_id = mock_ride(opener, port)
        request = Request(
            f"http://127.0.0.1:{port}/api/v1/application/exit",
            data=json.dumps({"expected_session_id": session_id}).encode(),
            headers={"Content-Type": "application/json"},
        )
        with opener.open(request, timeout=5) as response:
            assert json.load(response)["server_shutdown"]
        assert process.wait(timeout=15) == 0
        assert (Path(temporary) / "routes.sqlite3").is_file()
        print(
            "Desktop launcher: real local startup, own instance, UI, MockTrainer ride"
            " and managed exit passed."
        )
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=15)
