import pytest
from fastapi.testclient import TestClient

from app.main import app, settings, store


@pytest.fixture(scope="session")
def admin_key():
    return settings.admin_api_key


@pytest.fixture()
def client():
    store.reset_all()
    # Also clear teams for clean state
    with store._lock:
        store._teams_by_key.clear()
        store._teams_by_id.clear()
    with TestClient(app) as c:
        yield c
    store.reset_all()
    with store._lock:
        store._teams_by_key.clear()
        store._teams_by_id.clear()


@pytest.fixture()
def team_api_key(client, admin_key):
    """Register a team and return its API key."""
    resp = client.post(
        "/admin/teams",
        json={"team_name": "Test Team Alpha"},
        headers={"X-API-Key": admin_key},
    )
    assert resp.status_code == 200
    return resp.json()["api_key"]


@pytest.fixture()
def team_headers(team_api_key):
    """Headers dict with team API key."""
    return {"X-API-Key": team_api_key}


@pytest.fixture()
def admin_headers(admin_key):
    """Headers dict with admin API key."""
    return {"X-API-Key": admin_key}


@pytest.fixture()
def second_team_key(client, admin_key):
    """Register a second team."""
    resp = client.post(
        "/admin/teams",
        json={"team_name": "Test Team Beta"},
        headers={"X-API-Key": admin_key},
    )
    assert resp.status_code == 200
    return resp.json()["api_key"]
