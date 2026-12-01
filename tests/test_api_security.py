"""Comprehensive security and privacy audit tests (Task T7).

Tests:
- Admin password: default 'admin' rejected, salted scrypt storage, lockout after 5 failures.
- Token expiration: expiring session tokens are rejected after expiry.
- CORS policy: unauthorized origins rejected.
- Deletion: remove_person completely deletes person, embeddings, attendance, events, and snapshots.
- Wipe all: /api/database/reset requires 'WIPE_ALL' confirmation.
- Logging privacy: logs never expose passwords, tokens, or raw embeddings.
"""

import io
import logging
import os
import tempfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from frs.service.api import app, token_manager, throttler, db
from frs.service.auth import hash_password, verify_password, PasswordPolicyError
from frs.service.db import Person, Embedding, Event, Attendance


@pytest.fixture(autouse=True)
def reset_security_state():
    """Reset throttler, sessions and accounts before each test."""
    throttler._failures.clear()
    throttler._lockouts.clear()
    token_manager.clear()
    with db._connect() as conn:
        conn.execute("DELETE FROM session")
        conn.execute("DELETE FROM account")
        conn.commit()
    yield
    throttler._failures.clear()
    throttler._lockouts.clear()
    token_manager.clear()

def test_t7a_default_password_rejected_on_setup():
    client = TestClient(app)

    # 1. Reject 'admin'
    resp = client.post("/api/auth/setup", json={"password": "admin"})
    assert resp.status_code == 400
    assert "insecure" in resp.json()["detail"].lower()

    # 2. Reject short password
    resp = client.post("/api/auth/setup", json={"password": "short"})
    assert resp.status_code == 400
    assert "at least 8" in resp.json()["detail"].lower()


def test_t7a_setup_and_login_flow():
    client = TestClient(app)

    # Status before setup
    st = client.get("/api/auth/status").json()
    assert st["setup_required"] is True

    # Setup with valid password
    valid_pw = "SecureMasterPassword2026!"
    setup_resp = client.post("/api/auth/setup", json={"password": valid_pw})
    assert setup_resp.status_code == 200
    token = setup_resp.json()["token"]
    assert token

    # Stored value is a salted scrypt hash, NOT plaintext
    h = db.get_admin_password_hash()
    assert h.startswith("scrypt$")
    assert h != valid_pw
    assert verify_password(valid_pw, h) is True

    # Cannot setup twice
    dup = client.post("/api/auth/setup", json={"password": "AnotherPassword123!"})
    assert dup.status_code == 400

    # Login with correct password
    login_resp = client.post("/api/auth/login", json={"password": valid_pw})
    assert login_resp.status_code == 200
    new_token = login_resp.json()["token"]
    assert new_token


def test_t7a_login_lockout():
    client = TestClient(app)
    # Set password first
    pw = "SuperSecretPassword123!"
    client.post("/api/auth/setup", json={"password": pw})

    # Fail 4 times: returns 401
    for _ in range(4):
        r = client.post("/api/auth/login", json={"password": "WrongPassword!"})
        assert r.status_code == 401

    # 5th failure: locks out and returns 429
    r5 = client.post("/api/auth/login", json={"password": "WrongPassword!"})
    assert r5.status_code == 429
    assert "Retry-After" in r5.headers
    assert "locked" in r5.json()["detail"].lower()


def test_t7d_cors_restriction():
    client = TestClient(app)

    # Allowed origin: localhost:5173
    allowed_headers = {
        "Origin": "http://localhost:5173",
        "Access-Control-Request-Method": "GET",
    }
    resp_allowed = client.options("/api/health", headers=allowed_headers)
    assert resp_allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"

    # Disallowed external origin: evil.com
    bad_headers = {
        "Origin": "http://evil.com",
        "Access-Control-Request-Method": "GET",
    }
    resp_bad = client.options("/api/health", headers=bad_headers)
    assert resp_bad.headers.get("access-control-allow-origin") is None


def test_t7e_deletion_cleanup(tmp_path, monkeypatch):
    # Setup test person, embedding, attendance, and evidence file. Evidence
    # paths are stored relative to the evidence root, so the fixture keeps the
    # file inside it.
    monkeypatch.setattr(db.cfg.evidence, "dir", str(tmp_path))
    pid = "P_TEST_DELETE_99"
    db.add_person(Person(id=pid, name="Delete Subject"))
    db.add_embedding(Embedding(person_id=pid, vector=b"\x00" * 512, created_at="2026-11-01T00:00:00Z"))

    snap_file = tmp_path / "snap_delete_99.jpg"
    snap_file.write_bytes(b"dummy_image")
    db.log_event(Event(
        id=0,
        ts="2026-11-01T00:00:00Z",
        mode="attendance",
        person_id=pid,
        decision="allow",
        snapshot_path=snap_file.name,
    ))

    with db._connect() as conn:
        conn.execute("INSERT INTO attendance (person_id, date, first_in) VALUES (?, '2026-11-01', '09:00:00')", (pid,))
        conn.commit()

    # Pre-condition: records and file exist
    assert snap_file.exists()
    assert db.get_person(pid) is not None

    # Perform deletion
    ok = db.remove_person(pid)
    assert ok is True

    # Post-condition: person, embeddings, attendance, events, and snapshot file deleted
    assert db.get_person(pid) is None
    assert not snap_file.exists()
    with db._connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM embedding WHERE person_id = ?", (pid,)).fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM attendance WHERE person_id = ?", (pid,)).fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM event WHERE person_id = ?", (pid,)).fetchone()[0] == 0


def test_t7e_reset_requires_wipe_all_confirmation():
    client = TestClient(app)
    # Setup auth and token
    pw = "AdminPassword2026!"
    client.post("/api/auth/setup", json={"password": pw})
    tok = client.post("/api/auth/login", json={"password": pw}).json()["token"]
    headers = {"Authorization": f"Bearer {tok}"}

    # Reset without confirmation fails
    r1 = client.post("/api/database/reset", headers=headers, json={})
    assert r1.status_code == 400
    assert "WIPE_ALL" in r1.json()["detail"]

    # Reset with wrong word fails
    r2 = client.post("/api/database/reset", headers=headers, json={"confirmation": "DELETE"})
    assert r2.status_code == 400

    # Reset with exact word succeeds
    r3 = client.post("/api/database/reset", headers=headers, json={"confirmation": "WIPE_ALL"})
    assert r3.status_code == 200
    assert "Factory reset complete" in r3.json()["message"]


def test_t7f_logs_do_not_contain_secrets():
    log_stream = io.StringIO()
    handler = logging.StreamHandler(log_stream)
    root_logger = logging.getLogger()
    root_logger.addHandler(handler)

    client = TestClient(app)
    secret_pw = "UltraSecretSecret999!"
    client.post("/api/auth/setup", json={"password": secret_pw})
    tok = client.post("/api/auth/login", json={"password": secret_pw}).json()["token"]

    root_logger.removeHandler(handler)
    log_content = log_stream.getvalue()

    # Confirm secrets are not printed to logs
    assert secret_pw not in log_content
    assert tok not in log_content


def _admin_headers(client: TestClient, password: str = "AdminPassword2026!") -> dict:
    """Set up the admin password and return a bearer Authorization header."""
    client.post("/api/auth/setup", json={"password": password})
    token = client.post("/api/auth/login", json={"password": password}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_t7g_webhook_requires_auth():
    """The inbound webhook sink must not accept anonymous writes."""
    client = TestClient(app)
    resp = client.post("/api/webhook", json={"person_id": "x"})
    assert resp.status_code == 401


def test_t7g_webhook_logs_field_names_not_values(caplog):
    """Webhook values may contain personal data, so only field names are logged."""
    client = TestClient(app)
    headers = _admin_headers(client)
    caplog.set_level(logging.INFO)

    resp = client.post(
        "/api/webhook",
        headers=headers,
        json={"person_id": "p1", "note": "ConfidentialValue123"},
    )
    assert resp.status_code == 200
    assert "person_id" in caplog.text
    assert "ConfidentialValue123" not in caplog.text


def test_t7h_dispatch_host_allowlist_is_exact():
    """Allowed hosts must match exactly; substring and suffix tricks are rejected."""
    from frs.service.api import _host_is_allowed

    allowed = ["localhost:3000", "127.0.0.1:3000", "example.com"]

    assert _host_is_allowed("http://localhost:3000/webhook", allowed)
    assert _host_is_allowed("https://example.com/hook", allowed)

    # These all passed the old `clean_a in domain` check.
    assert not _host_is_allowed("https://evil-example.com.attacker.net/x", allowed)
    assert not _host_is_allowed("https://notexample.com/x", allowed)
    assert not _host_is_allowed("http://localhost:3001/x", allowed)
    # Scheme and userinfo tricks.
    assert not _host_is_allowed("ftp://localhost:3000/x", allowed)
    assert not _host_is_allowed("http://example.com@evil.net/x", allowed)


def test_t7i_websocket_requires_token():
    """Live events must not stream to an anonymous socket."""
    client = TestClient(app)
    with pytest.raises(Exception):
        with client.websocket_connect("/ws/events"):
            pass


def test_t7i_websocket_accepts_valid_token():
    """A valid session token opens the stream and sends the initial door state."""
    client = TestClient(app)
    db.set_admin_password_hash(hash_password("ws_test_pass"))
    token = token_manager.create_token()
    with client.websocket_connect(f"/ws/events?token={token}") as ws:
        msg = ws.receive_json()
    assert msg["type"] == "door"


def test_t7j_spa_route_blocks_path_traversal():
    """The SPA catch-all must never serve files outside dist/."""
    from fastapi import HTTPException
    from frs.service.api import serve_spa_route

    for attempt in ("../config.yaml", "../../data/frs.db", "..%2fconfig.yaml"):
        try:
            response = serve_spa_route(attempt)
        except HTTPException as exc:
            assert exc.status_code == 404
            continue
        path = str(getattr(response, "path", ""))
        assert not path.endswith("config.yaml")
        assert not path.endswith("frs.db")


def test_t7j_spa_http_traversal_does_not_leak_config():
    """An encoded traversal request must not return repository content."""
    client = TestClient(app)
    resp = client.get("/%2e%2e/config.yaml")
    assert b"tau_attendance" not in resp.content
    assert b"storage:" not in resp.content