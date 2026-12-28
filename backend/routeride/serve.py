"""Local single-origin server, reachable only on this PC (ADR 0041)."""

import argparse
from pathlib import Path
from uuid import UUID

import uvicorn

from routeride.adapters.power_guard import platform_power_guard
from routeride.main import create_app
from routeride.persistence.route_library import default_library_path

HOST = "127.0.0.1"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="RouteRide starten (nur auf diesem PC erreichbar)")
    parser.add_argument("--instance-id", type=UUID, help=argparse.SUPPRESS)
    parser.add_argument("--bluetooth", action="store_true",
                        help="Explizite lesende Bluetooth-Suche in der Oberfläche erlauben")
    parser.add_argument("--preferred-trainer", help="Exakter Bluetooth-Name für den Schnellstart")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--frontend", type=Path, default=Path(__file__).resolve().parents[2] / "frontend/dist"
    )
    # #225, ADR 0056: installed OpenStreetMap data for place-name signs and signposts (optional).
    parser.add_argument("--osm-data", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.preferred_trainer and not args.bluetooth:
        parser.error("--preferred-trainer erfordert --bluetooth.")
    if not 1 <= args.port <= 65535:
        parser.error("Ein gültiger Port ist nötig.")
    if not args.frontend.joinpath("index.html").is_file():
        parser.error(
            "Oberfläche fehlt. Zuerst im frontend-Verzeichnis npm ci und npm run build ausführen."
        )
    app = create_app(frontend_path=args.frontend,
                     bluetooth_enabled=args.bluetooth,
                     log_dir=default_library_path().parent / "logs",
                     osm_data=args.osm_data,
                     power_guard=platform_power_guard())
    app.state.preferred_trainer = args.preferred_trainer
    app.state.instance_id = str(args.instance_id) if args.instance_id else None
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host=HOST,
            port=args.port,
            workers=1,
            proxy_headers=False,
            access_log=False,
            limit_concurrency=128,
            timeout_graceful_shutdown=5,
        )
    )
    app.state.shutdown_callback = lambda: setattr(server, "should_exit", True)
    server.run()


if __name__ == "__main__":
    main()
