import importlib.util
import json
import socket
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

SPEC = importlib.util.spec_from_file_location(
    "desktop_start", Path(__file__).parents[2] / "scripts/start.py"
)
launcher = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(launcher)


def test_busy_port_preserves_existing_listener():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        with pytest.raises(launcher.StartError, match="belegt"):
            launcher.check_port(listener.getsockname()[1])
        assert listener.fileno() >= 0


def test_readiness_rejects_other_instance_and_exited_process(monkeypatch):
    process = Mock()
    process.poll.return_value = None
    opener = Mock()
    opener.open.return_value.__enter__ = lambda self: __import__("io").BytesIO(
        json.dumps({"instance_id": "other"}).encode()
    )
    opener.open.return_value.__exit__ = lambda *args: None
    monkeypatch.setattr(launcher, "build_opener", lambda *_: opener)
    with pytest.raises(launcher.StartError, match="nicht rechtzeitig"):
        launcher.wait_ready(process, 8000, "own", timeout_s=0.01)
    process.poll.return_value = 1
    with pytest.raises(launcher.StartError, match="vorzeitig"):
        launcher.wait_ready(process, 8000, "own")


def test_readiness_accepts_only_own_instance(monkeypatch):
    import io

    process = Mock()
    process.poll.return_value = None
    opener = Mock()
    opener.open.return_value = io.BytesIO(b'{"instance_id":"own"}')
    monkeypatch.setattr(launcher, "build_opener", lambda *_: opener)
    launcher.wait_ready(process, 8000, "own")


def test_build_fingerprint_and_missing_dependencies(tmp_path, monkeypatch):
    frontend = tmp_path / "frontend"
    (frontend / "src").mkdir(parents=True)
    (frontend / "src/App.tsx").write_text("one")
    (frontend / "package.json").write_text("{}")
    monkeypatch.setattr(launcher.shutil, "which", lambda name: None)
    with pytest.raises(launcher.StartError, match="Node.js"):
        launcher.ensure_frontend(tmp_path)
    monkeypatch.setattr(launcher.shutil, "which", lambda name: name)
    monkeypatch.setattr(
        launcher.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="v24.24.0")
    )
    with pytest.raises(launcher.StartError, match="npm ci"):
        launcher.ensure_frontend(tmp_path)
    (frontend / "node_modules").mkdir()
    (frontend / "dist").mkdir()
    (frontend / "dist/index.html").write_text("built")
    launcher.ensure_frontend(tmp_path)
    before = launcher.frontend_fingerprint(tmp_path)
    monkeypatch.setattr(
        launcher.subprocess, "run", Mock(side_effect=AssertionError("should not build"))
    )
    launcher.ensure_frontend(tmp_path)  # Current source stamp skips Node/build.
    (frontend / "src/App.tsx").write_text("two")
    assert launcher.frontend_fingerprint(tmp_path) != before


def test_failed_start_does_not_open_browser(monkeypatch):
    monkeypatch.setattr(launcher, "check_port", Mock(side_effect=launcher.StartError("belegt")))
    browser = Mock()
    monkeypatch.setattr(launcher.webbrowser, "open", browser)
    assert launcher.main([]) == 1
    browser.assert_not_called()


@pytest.mark.parametrize("choice,bluetooth", [("",False), ("1",False), ("2",True)])
def test_explicit_desktop_selection_forwards_only_chosen_bluetooth(monkeypatch, choice, bluetooth):
    monkeypatch.setattr(launcher, "check_port", Mock())
    monkeypatch.setattr(launcher, "ensure_frontend", Mock())
    monkeypatch.setattr(launcher, "wait_ready", Mock())
    monkeypatch.setattr(launcher.importlib.util, "find_spec", lambda _: object())
    monkeypatch.setattr("builtins.input", lambda _: choice)
    process = Mock()
    process.wait.return_value = 0
    process.poll.return_value = 0
    spawn = Mock(return_value=process)
    monkeypatch.setattr(launcher.subprocess, "Popen", spawn)
    assert launcher.main(["--choose-trainer", "--no-browser"]) == 0
    assert ("--bluetooth" in spawn.call_args.args[0]) is bluetooth
    assert process.wait.call_count == 1


def test_bluetooth_dependency_and_bad_selection_fail_without_scan_or_install(monkeypatch):
    monkeypatch.setattr(launcher, "check_port", Mock())
    monkeypatch.setattr(launcher.importlib.util, "find_spec", lambda _: None)
    spawn = Mock()
    monkeypatch.setattr(launcher.subprocess, "Popen", spawn)
    assert launcher.main(["--bluetooth", "--no-browser"]) == 1
    monkeypatch.setattr("builtins.input", lambda _: "invalid")
    assert launcher.main(["--choose-trainer", "--no-browser"]) == 1
    spawn.assert_not_called()


@pytest.mark.parametrize("version", ["v24.24.0", "v24.25.3", "v26.8.1", "v26.13.1\n"])
def test_supported_node_builds_frontend(tmp_path, monkeypatch, version):
    frontend = tmp_path / "frontend"
    (frontend / "src").mkdir(parents=True)
    (frontend / "node_modules").mkdir()
    (frontend / "dist").mkdir()
    (frontend / "package.json").write_text("{}")
    monkeypatch.setattr(launcher.shutil, "which", lambda name: name)
    run = Mock(return_value=SimpleNamespace(stdout=version))
    monkeypatch.setattr(launcher.subprocess, "run", run)
    launcher.ensure_frontend(tmp_path)
    assert run.call_count == 2
    assert run.call_args.args[0] == ["npm", "run", "build"]
    assert (frontend / "dist/.routeride-source").read_text().strip()


@pytest.mark.parametrize("version", [
    # Node 22 is no longer supported (#221); 24.23.0 predates the December 2026 security release.
    "v22.24.0", "v22.22.2", "v24.23.0", "v24.0.0", "v20.20.0", "v25.0.0", "v26.8.0", "v27.0.0",
    "v24.24.0-rc.1",
    "v26.8.1-rc.1", "v26.8.1+custom", "invalid", "v26.8", "", "v26.x.1",
])
def test_unsupported_or_malformed_node_does_not_build(tmp_path, monkeypatch, version):
    frontend = tmp_path / "frontend"
    (frontend / "src").mkdir(parents=True)
    (frontend / "node_modules").mkdir()
    monkeypatch.setattr(launcher.shutil, "which", lambda name: name)
    run = Mock(return_value=SimpleNamespace(stdout=version))
    monkeypatch.setattr(launcher.subprocess, "run", run)
    with pytest.raises(launcher.StartError, match="24 ab 24.24.0 oder 26 ab 26.8.1"):
        launcher.ensure_frontend(tmp_path)
    assert run.call_count == 1
    assert not (frontend / "dist/.routeride-source").exists()


def test_frontend_fingerprint_includes_remote_manifest_and_icons(tmp_path):
    frontend = tmp_path / "frontend"
    (frontend / "src").mkdir(parents=True)
    (frontend / "public").mkdir()
    manifest = frontend / "public/remote.webmanifest"
    manifest.write_text('{"name":"RouteRide"}')
    before = launcher.frontend_fingerprint(tmp_path)
    manifest.write_text('{"name":"RouteRide Fernsteuerung"}')
    assert launcher.frontend_fingerprint(tmp_path) != before
