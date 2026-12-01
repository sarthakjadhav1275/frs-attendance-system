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
    """Fixture that configures the superadmin password for tests."""
    h = hash_password("test_admin_pass")
    db.set_admin_password_hash(h)
    db.remove_person("test_user")
    yield _live_cfg()
    db.remove_person("test_user")


def _basic_auth():
    """Return a Basic Authorization header for the login endpoint."""
    return {"Authorization": "Basic " + base64.b64encode(b"admin:test_admin_pass").decode("utf-8")}


def _auth():
    """Return a Bearer header carrying a valid superadmin session token."""
    return {"Authorization": f"Bearer {token_manager.create_token()}"}


_bearer_auth = _auth


def test_health_check():
    """Test health check endpoint."""
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_login_success(test_config):
    """Test successful admin login with Basic auth."""
    response = client.post("/api/auth/login", headers=_basic_auth())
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


def test_camera_devices_and_switch(test_config):
    """Test camera device listing and switching."""
    dev_resp = client.get("/api/camera/devices", headers=_auth())
    assert dev_resp.status_code == 200
    data = dev_resp.json()
    assert "current_index" in data
    assert "devices" in data
    assert isinstance(data["devices"], list)

    # Test switching to camera 0
    switch_resp = client.post("/api/camera/switch", json={"index": 0}, headers=_auth())
    assert switch_resp.status_code == 200
    assert switch_resp.json()["index"] == 0


def test_update_thresholds(test_config):
    """Test updating thresholds via API."""
    update_resp = client.post(
        "/api/config/thresholds",
        json={"tau_attendance": 0.55, "tau_entry": 0.65, "margin_delta": 0.10},
        headers=_auth(),
    )
    assert update_resp.status_code == 200
    res_data = update_resp.json()
    assert res_data["success"] is True
    assert abs(res_data["config"]["tau_attendance"] - 0.55) < 0.001
    assert abs(res_data["config"]["margin_delta"] - 0.10) < 0.001

    # Verify invalid threshold rejected
    bad_resp = client.post(
        "/api/config/thresholds",
        json={"tau_attendance": 1.50},
        headers=_auth(),
    )
    assert bad_resp.status_code == 400


def test_audit_embeddings(test_config):
    """Test auditing embeddings via API."""
    resp = client.get("/api/embeddings/audit", headers=_auth())
    assert resp.status_code == 200
    data = resp.json()
    assert "total_identities" in data
    assert "tau_attendance" in data
    assert "people" in data
    assert isinstance(data["cross_similarities"], list)


def _live_cfg():
    """Return the config object the API currently uses.

    Settings routes reassign ``frs.service.api.cfg`` to a fresh ``Config``, so the
    name imported at module load can be stale. Always read it through the module.
    """
    import frs.service.api as api_module

    return api_module.cfg


def _configured_dispatch(monkeypatch):
    """Point dispatch at an allow-listed endpoint and supply a signing secret."""
    monkeypatch.setattr(_live_cfg().webhook, "endpoint_url", "http://localhost:3000/webhook")
    monkeypatch.setenv("FRS_WEBHOOK_HMAC_SECRET", "test-secret")


def test_dispatch_requires_auth():
    """Dispatch must reject anonymous callers."""
    resp = client.post("/api/share/dispatch", json={"person_id": "test_user"})
    assert resp.status_code == 401


def test_dispatch_disabled_when_not_configured(test_config, monkeypatch):
    """Empty webhook.endpoint_url disables outbound dispatch."""
    monkeypatch.setattr(_live_cfg().webhook, "endpoint_url", "")
    resp = client.post(
        "/api/share/dispatch",
        json={"person_id": "test_user"},
        headers=_auth(),
    )
    assert resp.status_code == 503
    assert "not configured" in resp.json()["detail"]


def test_dispatch_missing_person_id(test_config, monkeypatch):
    """Test dispatch returns 400 when person_id is missing."""
    _configured_dispatch(monkeypatch)
    resp = client.post("/api/share/dispatch", json={}, headers=_auth())
    assert resp.status_code == 400
    assert resp.json()["detail"] == "Missing 'person_id' in request body"


def test_dispatch_person_not_found(test_config, monkeypatch):
    """Test dispatch returns 404 when person_id is not in database."""
    _configured_dispatch(monkeypatch)
    resp = client.post(
        "/api/share/dispatch",
        json={"person_id": "nonexistent_person_xyz_123"},
        headers=_auth(),
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Person not found"


def test_dispatch_rejects_unlisted_endpoint(test_config, monkeypatch):
    """A destination outside allowed_domains must fail closed."""
    monkeypatch.setattr(_live_cfg().webhook, "endpoint_url", "https://evil-example.com.attacker.net/x")
    monkeypatch.setenv("FRS_WEBHOOK_HMAC_SECRET", "test-secret")
    resp = client.post(
        "/api/share/dispatch",
        json={"person_id": "test_user"},
        headers=_auth(),
    )
    assert resp.status_code == 503
    assert "not permitted" in resp.json()["detail"]


def test_dispatch_queues_to_configured_endpoint(test_config, monkeypatch):
    """A configured dispatch queues one signed payload without a real HTTP call."""
    import frs.service.api as api_module
    from frs.service.db import Person

    _configured_dispatch(monkeypatch)
    captured = {}

    def fake_post(url, payload, max_retries, timeout_s):
        captured.update({"url": url, "payload": payload})
        return True

    monkeypatch.setattr(api_module, "_post_with_retry", fake_post)

    db.add_person(Person(id="dispatch_test_p", name="Dispatch Test User", role="qa"))
    try:
        resp = client.post(
            "/api/share/dispatch",
            json={"person_id": "dispatch_test_p"},
            headers=_auth(),
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "queued"
        assert captured["url"] == "http://localhost:3000/webhook"

        payload = captured["payload"]
        assert payload["id"] == "dispatch_test_p"
        assert payload["name"] == "Dispatch Test User"
        assert "timing_details" in payload
        assert payload["photo"].startswith("data:image/jpeg;base64,")
        assert len(payload["signature"]) == 64
    finally:
        db.remove_person("dispatch_test_p")


def test_verification_endpoint_requires_auth():
    """The verification payload contains personal data and must be authenticated."""
    anonymous = client.get("/api/external/verification/test_user")
    assert anonymous.status_code == 401


def test_verification_endpoint_returns_payload(test_config):
    """Authenticated callers still receive the documented shape."""
    from frs.service.db import Person
    db.add_person(Person(id="dispatch_test_p", name="Dispatch Test User", role="qa"))
    try:
        verify_resp = client.get("/api/external/verification/dispatch_test_p", headers=_auth())
        assert verify_resp.status_code == 200
        vdata = verify_resp.json()
        assert vdata["id"] == "dispatch_test_p"
        assert vdata["name"] == "Dispatch Test User"
        assert "timing_details" in vdata
    finally:
        db.remove_person("dispatch_test_p")


def test_video_feed_endpoint():
    """Test /api/video returns 200 with multipart/x-mixed-replace boundary=frame."""
    # ``frames=1`` bounds the otherwise infinite MJPEG generator so the test
    # client can buffer the response instead of streaming forever.
    token = token_manager.create_token()
    response = client.get("/api/video", params={"frames": 1, "token": token})
    assert response.status_code == 200
    assert "multipart/x-mixed-replace" in response.headers.get("content-type", "")
    assert b"--frame" in response.content
    assert b"Content-Type: image/jpeg" in response.content
    token_manager.revoke_token(token)


def test_video_feed_requires_token():
    """The live feed is personal data and must not be public."""
    assert client.get("/api/video", params={"frames": 1}).status_code == 401
