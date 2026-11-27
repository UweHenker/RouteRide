import pytest


@pytest.fixture(autouse=True)
def isolated_library(tmp_path, monkeypatch):
    """No test may read or write the real user's route library."""
    monkeypatch.setenv("ROUTERIDE_DATA_DIR", str(tmp_path / "route-library"))
