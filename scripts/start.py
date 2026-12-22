"""Local desktop entry point. Standard library only; no installs or hardware access."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


class StartError(RuntimeError):
    pass


OSM_DATA = Path("osm/routeride-osm.sqlite3")


def frontend_fingerprint(root: Path) -> str:
    frontend = root / "frontend"
    files = [
        p
        for p in frontend.iterdir()
        if p.is_file() and p.suffix in {".json", ".ts", ".js", ".html"}
    ]
    files += [p for folder in ("src", "public")
              for p in (frontend / folder).rglob("*") if p.is_file()]
    digest = hashlib.sha256()
    for path in sorted(files):
        digest.update(str(path.relative_to(frontend)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def ensure_frontend(root: Path) -> None:
    fingerprint = frontend_fingerprint(root)
    marker = root / "frontend/dist/.routeride-source"
    if (
        (root / "frontend/dist/index.html").is_file()
        and marker.is_file()
        and marker.read_text().strip() == fingerprint
    ):
        return
    node, npm = shutil.which("node"), shutil.which("npm")
    if not node or not npm:
        raise StartError(
            "Zum Bauen wird Node.js 24 ab 24.24.0 oder 26 ab 26.8.1 benötigt. "
            "Installation siehe docs/START.md."
        )
    version = subprocess.run(
        [node, "--version"], capture_output=True, text=True, check=True
    ).stdout
    match = re.fullmatch(r"v?([0-9]+)\.([0-9]+)\.([0-9]+)", version.strip())
    parts = tuple(map(int, match.groups())) if match else ()
    if not (
        (parts and parts[0] == 24 and parts >= (24, 24, 0))
        or (parts and parts[0] == 26 and parts >= (26, 8, 1))
    ):
        raise StartError(
            "Bitte Node.js 24 ab 24.24.0 oder 26 ab 26.8.1 verwenden "
            "(siehe docs/START.md)."
        )
    if not (root / "frontend/node_modules").is_dir():
        raise StartError(
            "Frontend-Abhängigkeiten fehlen. Einmal im frontend-Ordner npm ci ausführen."
        )
    print("Oberfläche wird für diesen Programmstand gebaut …", flush=True)
    subprocess.run([npm, "run", "build"], cwd=root / "frontend", check=True)
    marker.write_text(fingerprint + "\n")


def check_port(port: int) -> None:
    try:
        with socket.socket() as probe:
            if sys.platform == "win32":
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            probe.bind(("127.0.0.1", port))
    except OSError:
        raise StartError(
            f"Port {port} ist belegt. Laufende RouteRide-Instanz zuerst beenden. "
            "Es wurde kein anderer Prozess verändert."
        ) from None


def wait_ready(
    process: subprocess.Popen, port: int, instance: str, timeout_s: float = 25
) -> None:
    deadline = time.monotonic() + timeout_s
    opener = build_opener(
        ProxyHandler({})
    )  # Local requests must not leave through a proxy.
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise StartError(
                "Der Server wurde vorzeitig beendet. Fehlermeldung im Fenster prüfen."
            )
        try:
            with opener.open(
                f"http://127.0.0.1:{port}/api/v1/application/instance", timeout=0.5
            ) as response:
                data = json.load(response)
            if data == {"instance_id": instance}:
                return
        except (OSError, URLError, ValueError):
            pass  # Startup is bounded and process exit is checked on every attempt.
        time.sleep(0.1)
    raise StartError(
        "Der eigene Server ist nicht rechtzeitig bereit. Fehlermeldung prüfen."
    )


def stop_owned(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    try:
        process.send_signal(
            signal.CTRL_BREAK_EVENT if sys.platform == "win32" else signal.SIGINT
        )
        process.wait(timeout=12)
    except (OSError, subprocess.TimeoutExpired):
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RouteRide lokal starten")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--bluetooth", action="store_true")
    parser.add_argument("--choose-trainer", action="store_true")
    parser.add_argument("--installed", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--preferred-trainer")
    args = parser.parse_args(argv)
    if args.preferred_trainer and args.choose_trainer:
        parser.error("--preferred-trainer und --choose-trainer sind Alternativen.")
    process = None
    try:
        if sys.version_info[:2] != (3, 12):
            raise StartError(
                "Die Projektumgebung benötigt Python 3.12. Siehe docs/START.md."
            )
        if not 1 <= args.port <= 65535:
            raise StartError("Ungültiger Port.")
        check_port(args.port)
        bluetooth = args.bluetooth or bool(args.preferred_trainer)
        if args.choose_trainer:
            try:
                choice = input(
                    "Trainerquelle: [1] Mock/Testtrainer (Standard), [2] Bluetooth: "
                ).strip()
            except EOFError:
                raise StartError("Keine Auswahl möglich. Ohne Auswahl starten.") from None
            if choice not in {"", "1", "2"}:
                raise StartError("Bitte 1 oder 2 wählen und erneut starten.")
            bluetooth = choice == "2"
        if bluetooth and importlib.util.find_spec("bleak") is None:
            raise StartError("Bluetooth-Paket fehlt. Einmal requirements-bluetooth.lock gemäß "
                             "docs/START.md installieren. Keine automatische Installation.")
        if args.installed:
            if not (ROOT / "frontend/dist/index.html").is_file():
                raise StartError("Installierte Oberfläche fehlt. RouteRide-MSI reparieren.")
        else:
            ensure_frontend(ROOT)
        instance = str(uuid4())
        command = [
            sys.executable,
            "-m",
            "routeride.serve",
            "--port",
            str(args.port),
            "--frontend",
            str(ROOT / "frontend/dist"),
            "--instance-id",
            instance,
        ]
        # #225, ADR 0056: OpenStreetMap data for Germany and France, installed by the MSI.
        osm_data = ROOT / OSM_DATA
        if osm_data.is_file():
            command.extend(["--osm-data", str(osm_data)])
        if bluetooth:
            command.append("--bluetooth")
        if args.preferred_trainer:
            command.extend(["--preferred-trainer", args.preferred_trainer])
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
        process = subprocess.Popen(
            command, cwd=ROOT if args.installed else ROOT / "backend", env=os.environ.copy(), creationflags=flags
        )
        wait_ready(process, args.port, instance)
        url = f"http://127.0.0.1:{args.port}"
        print(
            f"RouteRide ist bereit: {url}\nZum Beenden in der Oberfläche „Beenden“ wählen "
            "oder hier Ctrl+C drücken.",
            flush=True,
        )
        if not args.no_browser and not webbrowser.open(url):
            print(
                "Browser konnte nicht geöffnet werden. Die Adresse bitte manuell öffnen.",
                flush=True,
            )
        return process.wait()
    except KeyboardInterrupt:
        return 0
    except (StartError, OSError, subprocess.CalledProcessError) as error:
        print(
            f"RouteRide konnte nicht gestartet werden: {error}",
            file=sys.stderr,
            flush=True,
        )
        return 1
    finally:
        if process is not None:
            stop_owned(process)


if __name__ == "__main__":
    sys.exit(main())
