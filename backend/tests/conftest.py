import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def isolated_library(tmp_path, monkeypatch):
    """No test may read or write the real user's route library."""
    monkeypatch.setenv("ROUTERIDE_DATA_DIR", str(tmp_path / "route-library"))
    # No test may reach the public OpenStreetMap place service (#194).
    monkeypatch.setenv("ROUTERIDE_OVERPASS_URLS", "")


@pytest.fixture(autouse=True)
def loopback_test_transport(monkeypatch):
    """Model a real loopback peer; no production exception for TestClient hosts."""
    original = TestClient.__init__

    def initialize(self, *args, **kwargs):
        kwargs.setdefault("client", ("127.0.0.1", 50000))
        kwargs.setdefault("base_url", "http://127.0.0.1")
        original(self, *args, **kwargs)

    monkeypatch.setattr(TestClient, "__init__", initialize)
    original_websocket = TestClient.websocket_connect

    def websocket_connect(self, url, *args, **kwargs):
        if url.startswith("/"):
            base = str(self.base_url).rstrip("/")
            url = base.replace("https://", "wss://").replace("http://", "ws://") + url
        return original_websocket(self, url, *args, **kwargs)

    monkeypatch.setattr(TestClient, "websocket_connect", websocket_connect)
