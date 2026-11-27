import pytest
from fastapi.testclient import TestClient

from routeride.main import create_app


@pytest.fixture
def client():
    with TestClient(create_app()) as instance:
        yield instance


def test_preview_is_stateless_and_starts_no_trainer(client) -> None:
    payload = {
        "power_w": 200,
        "grade_pct": 0,
        "duration_s": 10,
        "initial_speed_mps": 0,
        "total_mass_kg": 85,
        "wind_mps": 0,
    }
    first = client.post("/api/v1/physics/preview", json=payload)
    second = client.post("/api/v1/physics/preview", json=payload)
    assert first.status_code == 200
    assert first.json() == second.json()
    assert 0 < first.json()["speed_mps"] < 10
    assert first.json()["distance_m"] > 0
    assert first.json()["integrated_s"] == 10
    assert first.json()["blocked_reason"] is None
    assert client.get("/api/v1/demo").json()["state"] == "disconnected"


def test_zero_power_and_missing_power_have_different_semantics(client) -> None:
    known = client.post("/api/v1/physics/preview", json={"power_w": 0, "grade_pct": -5}).json()
    missing = client.post(
        "/api/v1/physics/preview",
        json={
            "power_w": None,
            "grade_pct": -5,
            "initial_speed_mps": 5,
        },
    ).json()
    assert known["distance_m"] > 0
    assert known["speed_mps"] > 0
    assert known["blocked_reason"] is None
    assert missing == {
        "speed_mps": 5,
        "distance_m": 0,
        "integrated_s": 0,
        "blocked_reason": "missing_power",
    }


def test_unknown_grade_blocks_instead_of_assuming_flat(client) -> None:
    result = client.post("/api/v1/physics/preview", json={"power_w": 200, "grade_pct": None})
    assert result.status_code == 200
    assert result.json()["blocked_reason"] == "missing_grade"
    assert result.json()["distance_m"] == 0


@pytest.mark.parametrize(
    "field,value",
    [
        ("power_w", -1),
        ("power_w", 5001),
        ("power_w", True),
        ("power_w", "NaN"),
        ("grade_pct", -101),
        ("duration_s", 0),
        ("duration_s", 10.01),
        ("initial_speed_mps", -1),
        ("initial_speed_mps", 101),
        ("total_mass_kg", 0),
        ("wind_mps", 51),
        ("extra", 1),
    ],
)
def test_invalid_inputs_return_stable_safe_error(client, field, value) -> None:
    result = client.post("/api/v1/physics/preview", json={field: value})
    assert result.status_code == 422
    assert result.json()["detail"]["code"] == "invalid_physics_input"


@pytest.mark.parametrize(
    "payload",
    ['{"power_w":NaN}', '{"power_w":Infinity}', '{"grade_pct":1e999}', "[1,2]", "null", "{bad"],
)
def test_malformed_or_nonfinite_json_is_not_a_server_error(client, payload) -> None:
    result = client.post(
        "/api/v1/physics/preview", content=payload, headers={"content-type": "application/json"}
    )
    assert result.status_code == 422
    assert result.json()["detail"]["code"] == "invalid_physics_input"


def test_omitted_power_and_grade_are_unknown_not_example_measurements(client) -> None:
    missing_power = client.post("/api/v1/physics/preview", json={"grade_pct": -5}).json()
    assert missing_power["blocked_reason"] == "missing_power"
    assert missing_power["distance_m"] == 0
    missing_grade = client.post("/api/v1/physics/preview", json={"power_w": 200}).json()
    assert missing_grade["blocked_reason"] == "missing_grade"
    assert missing_grade["integrated_s"] == 0
