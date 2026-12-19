"""Single-origin local server; LAN is explicit and requires HTTPS and a code."""

import argparse
import getpass
import ipaddress
import ssl
from pathlib import Path
from uuid import UUID

import uvicorn

from routeride.application.access import AccessConfig, private_address
from routeride.main import create_app
from routeride.persistence.route_library import default_library_path


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="RouteRide starten (standardmäßig nur lokal)")
    parser.add_argument("--instance-id", type=UUID, help=argparse.SUPPRESS)
    parser.add_argument("--lan", action="store_true")
    parser.add_argument("--bluetooth", action="store_true",
                        help="Explizite lesende Bluetooth-Suche in der Oberfläche erlauben")
    parser.add_argument("--preferred-trainer", help="Exakter Bluetooth-Name für den Schnellstart")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int)
    parser.add_argument("--certfile", type=Path)
    parser.add_argument("--keyfile", type=Path)
    parser.add_argument("--access-code-file", type=Path)
    parser.add_argument(
        "--frontend", type=Path, default=Path(__file__).resolve().parents[2] / "frontend/dist"
    )
    args = parser.parse_args(argv)
    if args.preferred_trainer and not args.bluetooth:
        parser.error("--preferred-trainer erfordert --bluetooth.")
    port = args.port if args.port is not None else 8443 if args.lan else 8000
    if not 1 <= port <= 65535 or not private_address(args.host):
        parser.error("Eine konkrete lokale/private IP-Adresse und ein gültiger Port sind nötig.")
    if not args.frontend.joinpath("index.html").is_file():
        parser.error(
            "Oberfläche fehlt. Zuerst im frontend-Verzeichnis npm ci und npm run build ausführen."
        )
    config = AccessConfig()
    if args.lan:
        if not args.certfile or not args.keyfile:
            parser.error("LAN erfordert --certfile und --keyfile für HTTPS.")
        try:
            ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(args.certfile, args.keyfile)
            code = (
                args.access_code_file.read_text(encoding="utf-8").rstrip("\r\n")
                if args.access_code_file
                else getpass.getpass("Lokaler Zugangscode (20–256 Zeichen): ")
            )
            host = f"[{args.host}]" if ":" in args.host else args.host
            config = AccessConfig.lan(f"https://{host}:{port}", code)
        except (ValueError, OSError, ssl.SSLError):
            parser.error("Zertifikat, Schlüssel oder Zugangscode ungültig/nicht lesbar.")
    elif (
        not ipaddress.ip_address(args.host).is_loopback
        or args.certfile
        or args.keyfile
        or args.access_code_file
    ):
        parser.error("Netzwerk-/Zertifikatsoptionen erfordern ausdrücklich --lan.")
    app = create_app(access_config=config, frontend_path=args.frontend,
                     bluetooth_enabled=args.bluetooth,
                     log_dir=default_library_path().parent / "logs")
    app.state.preferred_trainer = args.preferred_trainer
    app.state.instance_id = str(args.instance_id) if args.instance_id else None
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host=args.host,
            port=port,
            workers=1,
            proxy_headers=False,
            access_log=False,
            limit_concurrency=128,
            timeout_graceful_shutdown=5,
            ssl_certfile=str(args.certfile) if args.lan else None,
            ssl_keyfile=str(args.keyfile) if args.lan else None,
        )
    )
    app.state.shutdown_callback = lambda: setattr(server, "should_exit", True)
    server.run()


if __name__ == "__main__":
    main()
