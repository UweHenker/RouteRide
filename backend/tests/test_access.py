import asyncio
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from test_training import segment
from test_training_engine import ManualClock, pulse

from routeride.adapters.mock_trainer import MockTrainer
from routeride.application.access import COOKIE_NAME, AccessConfig, AccessManager
from routeride.application.training import SessionManager, TrainingEngine
from routeride.main import create_app
from routeride.serve import main

ORIGIN = "https://127.0.0.1:8443"
CODE = "synthetic-test-access-code-32-chars"


def lan_app():
    return create_app(access_config=AccessConfig.lan(ORIGIN, CODE))


def login(client: TestClient, code: str = CODE) -> tuple[dict[str, str], dict]:
    response = client.post(
        "/api/v1/access/login", json={"code": code}, headers={"origin": ORIGIN, "cookie": ""}
    )
    assert response.status_code == 200
    token = response.cookies.get(COOKIE_NAME)
    status = response.json()
    return {
        "origin": ORIGIN,
        "cookie": f"{COOKIE_NAME}={token}",
        "x-routeride-csrf": status["csrf_token"],
    }, status


def test_secure_login_and_explicit_exclusive_control() -> None:
    with TestClient(lan_app(), base_url=ORIGIN) as client:
        assert client.get("/api/v1/health").json() == {"status": "ok"}
        assert client.get("/api/v1/routes").status_code == 401
        assert client.get("/docs").status_code == 401
        assert client.get("/api/v1/access").json()["authenticated"] is False
        response = client.post(
            "/api/v1/access/login", json={"code": "wrong"}, headers={"origin": ORIGIN}
        )
        assert response.status_code == 401 and "wrong" not in response.text
        first, status = login(client)
        assert status["authenticated"] and not status["can_control"]
        cookie = client.cookies.get(COOKIE_NAME)
        assert cookie and CODE not in cookie and CODE not in repr(client.app.state.access.config)
        assert client.get("/api/v1/routes", headers=first).status_code == 200
        assert client.post("/api/v1/routes/saved", headers=first).status_code == 409
        assert client.post("/api/v1/access/control", headers=first).json()["can_control"]
        second, _ = login(client)
        conflict = client.post("/api/v1/access/control", headers=second)
        assert (
            conflict.status_code == 409 and conflict.json()["detail"]["code"] == "controller_busy"
        )
        assert client.post("/api/v1/access/control/renew", headers=second).status_code == 409
        assert (
            client.post(
                "/api/v1/demo/actions", json={"action": "connect"}, headers=second
            ).status_code
            == 409
        )
        client.post("/api/v1/access/control/release", headers=first)
        assert client.post("/api/v1/access/control", headers=second).json()["can_control"]
        assert client.get("/api/v1/access", headers=first).json()["can_control"] is False
        assert client.get("/api/v1/sessions/current", headers=second).json() is None
        assert client.post("/api/v1/access/logout", headers=second).json()["authenticated"] is False
        assert client.get("/api/v1/routes", headers=second).status_code == 401


def test_cookie_flags_and_csrf_enforced_for_every_mutation() -> None:
    with TestClient(lan_app(), base_url=ORIGIN) as client:
        result = client.post(
            "/api/v1/access/login", json={"code": CODE}, headers={"origin": ORIGIN}
        )
        cookie = result.headers["set-cookie"].lower()
        assert all(part in cookie for part in ["secure", "httponly", "samesite=strict", "path=/"])
        headers, _ = login(client)
        for path in ["/api/v1/access/control", "/api/v1/access/logout", "/api/v1/routes/saved"]:
            bad = {k: v for k, v in headers.items() if k != "x-routeride-csrf"}
            assert client.post(path, headers=bad).status_code == 403
            bad["x-routeride-csrf"] = "wrong"
            assert client.post(path, headers=bad).status_code == 403
        assert client.post("/api/v1/access/control", headers=headers).status_code == 200


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"origin": "https://evil.example"},
        {"origin": "null"},
        {"origin": ORIGIN + "/"},
        {"origin": ORIGIN, "host": "evil.example"},
        {"origin": "https://127.0.0.1:8000"},
    ],
)
def test_origin_and_host_rejected_before_login(headers: dict) -> None:
    with TestClient(lan_app(), base_url=ORIGIN) as client:
        assert (
            client.post("/api/v1/access/login", json={"code": CODE}, headers=headers).status_code
            == 403
        )


def test_plain_http_and_forwarded_headers_do_not_unlock_lan() -> None:
    with TestClient(lan_app(), base_url="http://127.0.0.1:8443") as client:
        response = client.get("/api/v1/routes", headers={"x-forwarded-proto": "https"})
        assert response.status_code == 403


@pytest.mark.parametrize("host", ["evil.example", "user@localhost", "[broken", "localhost:bad"])
def test_local_host_validation(host: str) -> None:
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/routes", headers={"host": host}).status_code == 403


def test_accidental_external_bind_cannot_expose_local_api() -> None:
    with TestClient(create_app(), client=("192.168.1.20", 1234)) as client:
        assert client.get("/api/v1/routes").status_code == 403
        assert client.get("/api/v1/health").status_code == 403
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/access").json()["can_control"]
        assert (
            client.post("/api/v1/routes", headers={"origin": "https://evil.example"}).status_code
            == 403
        )


def test_session_and_lease_expiry_never_implicitly_reacquire() -> None:
    now = [0.0]
    app = lan_app()
    app.state.access = AccessManager(
        AccessConfig.lan(ORIGIN, CODE), clock=lambda: now[0], session_ttl_s=100, lease_ttl_s=10
    )
    # Use the same manager in the guard rather than replacing a live middleware instance.
    app.user_middleware[0].kwargs["access"] = app.state.access
    with TestClient(app, base_url=ORIGIN) as client:
        first, _ = login(client)
        second, _ = login(client)
        client.post("/api/v1/access/control", headers=first)
        now[0] = 11
        assert not client.get("/api/v1/access", headers=first).json()["can_control"]
        assert client.post("/api/v1/access/control/renew", headers=first).status_code == 409
        assert client.post("/api/v1/access/control", headers=second).json()["can_control"]
        now[0] = 101
        assert client.get("/api/v1/routes", headers=second).status_code == 401
        status = client.get("/api/v1/access", headers=second).json()
        assert not status["authenticated"] and not status["controller_present"]
        assert client.get("/api/v1/sessions/current", headers=second).status_code == 401


def test_login_size_validation_rate_limit_and_no_echo() -> None:
    app = lan_app()
    with TestClient(app, base_url=ORIGIN) as client:
        invalid_unicode = client.post(
            "/api/v1/access/login",
            content=b'{"code":"\\ud800"}',
            headers={"origin": ORIGIN, "content-type": "application/json"},
        )
        assert invalid_unicode.status_code == 422
        for payload in [CODE, {"code": CODE, "extra": CODE}, {"code": [CODE]}]:
            response = client.post("/api/v1/access/login", json=payload, headers={"origin": ORIGIN})
            assert response.status_code == 422 and CODE not in response.text
        assert (
            client.post(
                "/api/v1/access/login", content=b"x" * 2049, headers={"origin": ORIGIN}
            ).status_code
            == 413
        )
        for _ in range(20):
            assert (
                client.post(
                    "/api/v1/access/login", json={"code": "wrong"}, headers={"origin": ORIGIN}
                ).status_code
                == 401
            )
        assert (
            client.post(
                "/api/v1/access/login", json={"code": CODE}, headers={"origin": ORIGIN}
            ).status_code
            == 429
        )


def test_authenticated_stream_rejects_reader_commands_and_closes_on_logout(monkeypatch) -> None:
    monkeypatch.setattr("routeride.api.live.FRAME_INTERVAL_S", 0.001)
    with TestClient(lan_app(), base_url=ORIGIN) as client:
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/api/v1/live", headers={"origin": ORIGIN}):
                pass
        first, _ = login(client)
        for headers in [{**first, "origin": "https://evil.example"}, {**first, "cookie": ""}]:
            with pytest.raises(WebSocketDisconnect):
                with client.websocket_connect("/api/v1/live", headers=headers):
                    pass
        with client.websocket_connect("/api/v1/live", headers=first) as ws:
            assert ws.receive_json()["session"] is None
            client.post("/api/v1/access/logout", headers=first)
            with pytest.raises(WebSocketDisconnect):
                while True:
                    ws.receive_json()


@pytest.mark.parametrize("stop_state", ["running", "paused"])
def test_authenticated_reader_can_pause_and_stop_without_taking_control(stop_state) -> None:
    clock = ManualClock()
    app = create_app(
        SessionManager(lambda profile, name: TrainingEngine(
            profile, name, MockTrainer(clock=clock), clock
        )),
        access_config=AccessConfig.lan(ORIGIN, CODE),
    )
    with TestClient(app, base_url=ORIGIN) as client:
        owner, _ = login(client)
        reader, _ = login(client)
        assert client.post("/api/v1/access/control", headers=owner).status_code == 200
        prepared = client.portal.call(app.state.training_sessions.create, segment(), "Review")
        client.portal.call(pulse, clock)
        url = f"/api/v1/sessions/{prepared.id}/actions"
        for action in ("start", "resume", "fault"):
            result = client.post(url, json={"action": action}, headers=reader)
            assert result.status_code == 409
            assert result.json()["detail"]["code"] == "controller_required"
        for action in ("pause", "stop"):
            assert client.post(url, json={"action": action}, headers={
                **reader, "cookie": "",
            }).status_code == 401
            denied = client.post(url, json={"action": action}, headers={
                **reader, "x-routeride-csrf": "",
            })
            assert denied.status_code == 403
            assert denied.json()["detail"]["code"] == "csrf_rejected"
            assert client.post(url, json={"action": action}, headers={
                **reader, "origin": "https://wrong.example",
            }).status_code == 403
        started = client.post(url, json={"action": "start"}, headers=owner)
        assert started.status_code == 200, started.text
        assert started.json()["state"] == "running"

        async def stop_while_lease_lock_is_held():
            transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 50000))
            async with httpx.AsyncClient(transport=transport, base_url=ORIGIN) as api:
                async with app.state.access.lock:
                    if stop_state == "paused":
                        paused = await asyncio.wait_for(
                            api.post(url, json={"action": "pause"}, headers=reader), 1
                        )
                        assert paused.json()["state"] == "paused"
                    stopped = await asyncio.wait_for(
                        api.post(url, json={"action": "stop"}, headers=reader), 1
                    )
                    assert stopped.json()["state"] == "finished"

        client.portal.call(stop_while_lease_lock_is_held)
        assert client.get("/api/v1/access", headers=owner).json()["can_control"]
        assert not client.get("/api/v1/access", headers=reader).json()["can_control"]


def test_controller_transfer_waits_until_pending_command_finishes() -> None:
    app = lan_app()
    with TestClient(app, base_url=ORIGIN) as client:
        first, _ = login(client)
        second, _ = login(client)
        client.post("/api/v1/access/control", headers=first)

        async def scenario() -> None:
            entered, finish = asyncio.Event(), asyncio.Event()

            @app.post("/api/v1/test-command")
            async def command():
                entered.set()
                await finish.wait()
                return {"done": True}

            transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 50000))
            async with httpx.AsyncClient(transport=transport, base_url=ORIGIN) as api:
                task = asyncio.create_task(api.post("/api/v1/test-command", headers=first))
                await entered.wait()
                transfer = asyncio.create_task(
                    api.post("/api/v1/access/control/release", headers=first)
                )
                await asyncio.sleep(0)
                assert not transfer.done()
                finish.set()
                assert (await task).status_code == 200
                assert (await transfer).status_code == 200
                assert (await api.post("/api/v1/access/control", headers=second)).status_code == 200

        client.portal.call(scenario)


def test_static_delivery_and_path_boundaries(tmp_path: Path) -> None:
    frontend = tmp_path / "frontend"
    frontend.mkdir()
    frontend.joinpath("index.html").write_text("<h1>RouteRide</h1>")
    tmp_path.joinpath("private.txt").write_text("private-route-data")
    app = create_app(access_config=AccessConfig.lan(ORIGIN, CODE), frontend_path=frontend)
    with TestClient(app, base_url=ORIGIN) as client:
        page = client.get("/")
        assert (
            page.status_code == 200
            and "frame-ancestors 'none'" in page.headers["content-security-policy"]
        )
        assert "no-store" in page.headers["cache-control"]
        assert "private-route-data" not in client.get("/%2e%2e/private.txt").text
        assert client.get("/api/v1/routes").status_code == 401


@pytest.mark.parametrize(
    "origin",
    [
        "http://192.168.1.5:8000",
        "https://0.0.0.0:8443",
        "https://8.8.8.8:8443",
        "https://192.168.1.5:bad",
        "https://user@192.168.1.5:8443",
        "https://192.168.1.5:8443/path",
    ],
)
def test_invalid_lan_settings(origin: str) -> None:
    with pytest.raises(ValueError):
        AccessConfig.lan(origin, CODE)


def test_launcher_refuses_unsafe_or_incomplete_start(tmp_path: Path, monkeypatch) -> None:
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
    for flags in [["--host", "0.0.0.0"], ["--host", "192.168.1.5"], ["--lan"]]:
        with pytest.raises(SystemExit):
            main(["--frontend", str(tmp_path), *flags])
    assert not invoked
    main(["--frontend", str(tmp_path)])
    assert invoked[0]["host"] == "127.0.0.1" and invoked[0]["workers"] == 1
    assert invoked[0]["proxy_headers"] is False
