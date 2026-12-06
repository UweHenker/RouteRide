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
            if "RouteRide ist bereit:" in line:
                break
        else:
            raise RuntimeError("Launcher did not acknowledge its own ready instance")
        request = Request(
            f"http://127.0.0.1:{port}/api/v1/application/exit",
            data=b'{"expected_session_id":null}',
            headers={"Content-Type": "application/json"},
        )
        with opener.open(request, timeout=5) as response:
            assert json.load(response)["server_shutdown"]
        assert process.wait(timeout=15) == 0
        assert (Path(temporary) / "routes.sqlite3").is_file()
        print(
            "Desktop launcher: real local startup, own instance, UI and managed exit passed."
        )
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=15)
