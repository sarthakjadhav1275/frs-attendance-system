"""API tests for FRS."""

import base64
import pytest
from fastapi.testclient import TestClient
from frs.service.api import app, cfg, db

client = TestClient(app)


from frs.service.auth import hash_password
from frs.service.api import token_manager
import time

@pytest.fixture
def test_config():
    """Fixture that configures admin password for tests and cleans up test_user."""
    h = hash_password("test_admin_pass")
    db.set_admin_password_hash(h)
    token_manager._tokens["admin_token"] = time.time() + 3600
    db.remove_person("test_user")
    yield cfg
    db.remove_person("test_user")
    with db._connect() as conn:
        conn.execute("DELETE FROM admin_auth")


def _auth():
    """Return Authorization header with admin:test_admin_pass encoded."""
    return {"Authorization": "Basic " + base64.b64encode(b"admin:test_admin_pass").decode("utf-8")}


def _bearer_auth():
    """Return Authorization header with Bearer admin_token."""
    token_manager._tokens["admin_token"] = time.time() + 3600
    return {"Authorization": "Bearer admin_token"}


def test_health_check():
    """Test health check endpoint."""
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_login_success(test_config):
    """Test successful admin login with Basic auth."""
    response = client.post("/api/auth/login", headers=_auth())
    assert response.status_code == 200
    assert "token" in response.json() and response.json()["expires_in"] == 3600


def test_login_json_success(test_config):
    """Test successful admin login with JSON body."""
    response = client.post("/api/auth/login", json={"password": "test_admin_pass"})
    assert response.status_code == 200
    assert "token" in response.json() and response.json()["expires_in"] == 3600


def test_login_failure(test_config):
    """Test failed admin login."""
    response = client.post("/api/auth/login", headers={"Authorization": "Basic wrong_password"})
    assert response.status_code == 401


def test_list_people(test_config):
    """Test listing people."""
    response = client.get("/api/people", headers=_auth())
    assert response.status_code == 200
    assert "people" in response.json()


def test_add_person(test_config):
    """Test adding a person."""
    response = client.post(
        "/api/people",
        json={"id": "test_user", "name": "Test User", "role": "engineer"},
        headers=_auth(),
    )
    assert response.status_code == 200
    assert response.json()["id"] == "test_user"


def test_get_person(test_config):
    """Test getting a person."""
    # Ensure person exists
    client.post(
        "/api/people",
        json={"id": "test_user", "name": "Test User"},
        headers=_auth(),
    )
    response = client.get("/api/people/test_user", headers=_auth())
    assert response.status_code == 200
    assert response.json()["id"] == "test_user"


def test_update_person(test_config):
    """Test patching a person."""
    client.post(
        "/api/people",
        json={"id": "test_user", "name": "Test User"},
        headers=_auth(),
    )
    response = client.patch(
        "/api/people/test_user",
        json={"name": "Updated Name", "active": False},
        headers=_auth(),
    )
    assert response.status_code == 200


def test_remove_person(test_config):
    """Test removing a person."""
    client.post(
        "/api/people",
        json={"id": "test_user", "name": "Test User"},
        headers=_auth(),
    )
    response = client.delete("/api/people/test_user", headers=_auth())
    assert response.status_code == 200


def test_get_events(test_config):
    """Test getting events."""
    response = client.get("/api/events", headers=_auth())
    assert response.status_code == 200
    assert "events" in response.json()


def test_get_mode(test_config):
    """Test getting mode."""
    response = client.get("/api/mode", headers=_auth())
    assert response.status_code == 200
    assert response.json()["mode"] in ["attendance", "entry"]


def test_set_mode(test_config):
    """Test setting mode."""
    response = client.put(
        "/api/mode",
        json={"mode": "entry"},
        headers=_auth(),
    )
    assert response.status_code == 200
    assert response.json()["mode"] == "entry"

    # Reset back to attendance
    response = client.put(
        "/api/mode",
        json={"mode": "attendance"},
        headers=_auth(),
    )
    assert response.status_code == 200


def test_get_config(test_config):
    """Test getting thresholds and system configuration."""
    response = client.get("/api/config", headers=_auth())
    assert response.status_code == 200
    data = response.json()
    assert "tau_attendance" in data
    assert "tau_entry" in data


def test_attendance_and_csv(test_config):
    """Test attendance querying and CSV export."""
    response = client.get("/api/attendance", headers=_auth())
    assert response.status_code == 200
    assert "attendance" in response.json()

    csv_resp = client.get("/api/attendance/export.csv", headers=_auth())
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "person_id" in csv_resp.text


def test_bearer_token_access(test_config):
    """Test accessing protected endpoints with Bearer token."""
    response = client.get("/api/people", headers=_bearer_auth())
    assert response.status_code == 200


def test_camera_status_and_toggle(test_config):
    """Test camera status check and toggle endpoint."""
    status_resp = client.get("/api/camera/status")
    assert status_resp.status_code == 200
    assert "active" in status_resp.json()

    # Toggle camera off
    stop_resp = client.post("/api/camera/toggle", json={"active": False}, headers=_auth())
    assert stop_resp.status_code == 200
    assert stop_resp.json()["active"] is False

    # Check status again
    status_resp2 = client.get("/api/camera/status")
    assert status_resp2.status_code == 200
    assert status_resp2.json()["active"] is False
