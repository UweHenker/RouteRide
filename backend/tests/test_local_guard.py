"""RouteRide answers only its own local browser (ADR 0041; replaces the LAN tests of ADR 0004)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from routeride.main import create_app
from routeride.serve import main


@pytest.mark.parametrize("host", ["evil.example", "user@localhost", "[broken", "localhost:bad",
                                  "192.168.1.5:8000"])
def test_foreign_host_header_is_rejected(host: str) -> None:
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/routes", headers={"host": host}).status_code == 403


def test_other_machines_are_rejected_even_on_an_accidental_network_bind() -> None:
    with TestClient(create_app(), client=("192.168.1.20", 1234)) as client:
        assert client.get("/api/v1/routes").status_code == 403
        assert client.get("/api/v1/health").status_code == 403


def test_local_browser_may_do_everything_without_login() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert "no-store" in response.headers["cache-control"]
        assert client.get("/api/v1/access").status_code == 404  # no login API any more
        assert client.post("/api/v1/access/login", json={}).status_code == 404


@pytest.mark.parametrize("origin", ["https://evil.example", "http://192.168.1.5:8000",
                                    "http://localhost:5173/path", "null"])
def test_foreign_browser_origin_is_rejected(origin: str) -> None:
    with TestClient(create_app()) as client:
        assert client.post("/api/v1/routes", headers={"origin": origin}).status_code == 403
        with pytest.raises(WebSocketDisconnect), client.websocket_connect(
            "/api/v1/live", headers={"origin": origin}
        ) as stream:
            stream.receive_json()


def test_live_stream_accepts_local_origin_and_rejects_queries() -> None:
    with TestClient(create_app()) as client:
        with client.websocket_connect(
            "/api/v1/live", headers={"origin": "http://127.0.0.1:8000"}
        ) as stream:
            assert stream.receive_json()["type"] == "session"
        with pytest.raises(WebSocketDisconnect), client.websocket_connect(
            "/api/v1/live?x=1", headers={"origin": "http://127.0.0.1:8000"}
        ) as stream:
            stream.receive_json()


def test_static_delivery_stays_inside_the_frontend(tmp_path: Path) -> None:
    frontend = tmp_path / "frontend"
    frontend.mkdir()
    frontend.joinpath("index.html").write_text("<h1>RouteRide</h1>")
    tmp_path.joinpath("private.txt").write_text("private-route-data")
    with TestClient(create_app(frontend_path=frontend)) as client:
        page = client.get("/")
        assert page.status_code == 200 and "no-store" in page.headers["cache-control"]
        assert "private-route-data" not in client.get("/%2e%2e/private.txt").text
        assert client.get("/remote.html").status_code == 404


def test_launcher_binds_loopback_only_and_has_no_lan_options(tmp_path: Path, monkeypatch) -> None:
    tmp_path.joinpath("index.html").write_text("test")
    invoked = []

    class FakeServer:
        def __init__(self, config):
            self.config = config

        def run(self):
            invoked.append(vars(self.config))
            assert callable(self.config.app.state.shutdown_callback)
            self.config.app.state.shutdown_callback()
            assert self.should_exit

    monkeypatch.setattr("routeride.serve.uvicorn.Server", FakeServer)
    for flags in [["--host", "0.0.0.0"], ["--lan"], ["--certfile", "x"], ["--port", "0"],
                  ["--preferred-trainer", "KICKR"]]:
        with pytest.raises(SystemExit):
            main(["--frontend", str(tmp_path), *flags])
    with pytest.raises(SystemExit):
        main(["--frontend", str(tmp_path / "missing")])
    assert not invoked
    main(["--frontend", str(tmp_path)])
    assert invoked[0]["host"] == "127.0.0.1" and invoked[0]["port"] == 8000
    assert invoked[0]["workers"] == 1 and invoked[0]["proxy_headers"] is False
    assert invoked[0]["ssl_certfile"] is None
