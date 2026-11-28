"""Smoke-check the real launcher on an isolated port/database, without a browser."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="routeride-desktop-") as temporary:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    env = {**os.environ, "ROUTERIDE_DATA_DIR": temporary}
    opener = build_opener(ProxyHandler({}))
    process = subprocess.Popen(
        [
            sys.executable,
            str(root / "scripts/start.py"),
            "--no-browser",
            "--port",
            str(port),
        ],
        env=env,
        cwd=root,
    )
    try:
        for attempt in range(300):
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
