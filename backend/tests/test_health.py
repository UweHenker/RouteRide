from fastapi.testclient import TestClient

from routeride.main import create_app


def test_health_contract() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"status": "ok"}


def test_unknown_endpoint_is_not_health() -> None:
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/missing").status_code == 404


def test_health_is_read_only() -> None:
    with TestClient(create_app()) as client:
        assert client.post("/api/v1/health").status_code == 405
        assert client.get("/api/v1/health").json() == {"status": "ok"}
