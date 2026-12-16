"""Access control tests: roles, accounts, sessions and the permission matrix.

The suite snapshots and restores the account and session tables so the local
development database keeps its real login after the run.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from frs.service.api import app, db, throttler, token_manager
from frs.service.auth import hash_password, verify_password
from frs.service.db import Account

client = TestClient(app)


# --------------------------------------------------------------------- fixtures
@pytest.fixture(autouse=True)
def isolated_accounts():
    """Run each test with an empty account/session table, then restore it."""
    with db._connect() as conn:
        accounts = [dict(r) for r in conn.execute("SELECT * FROM account")]
        sessions = [dict(r) for r in conn.execute("SELECT * FROM session")]
        conn.execute("DELETE FROM session")
        conn.execute("DELETE FROM account")
        conn.commit()

    throttler._failures.clear()
    throttler._lockouts.clear()
    yield
    throttler._failures.clear()
    throttler._lockouts.clear()

    with db._connect() as conn:
        conn.execute("DELETE FROM session")
        conn.execute("DELETE FROM account")
        for a in accounts:
            conn.execute(
                "INSERT INTO account (id, label, role, password_hash, active, "
                "created_at, updated_at, last_login_at) VALUES (?,?,?,?,?,?,?,?)",
                (
                    a["id"],
                    a["label"],
                    a["role"],
                    a["password_hash"],
                    a["active"],
                    a["created_at"],
                    a["updated_at"],
                    a["last_login_at"],
                ),
            )
        for s in sessions:
            conn.execute(
                "INSERT INTO session (token_hash, account_id, created_at, expires_at) "
                "VALUES (?,?,?,?)",
                (s["token_hash"], s["account_id"], s["created_at"], s["expires_at"]),
            )
        conn.commit()


def _account(label: str, role: str, password: str) -> Account:
    """Create an active account directly in the database."""
    account = Account(
        id=f"acct_{label.lower().replace(' ', '_')}",
        label=label,
        role=role,
        password_hash=hash_password(password),
        active=True,
    )
    assert db.add_account(account)
    return account


def _auth(account: Account) -> dict:
    """Return a Bearer header for a session belonging to ``account``."""
    return {"Authorization": f"Bearer {token_manager.create_session(account)}"}


@pytest.fixture
def roles():
    """One account and header per access level."""
    viewer = _account("Front desk", "viewer", "viewerpass1")
    admin = _account("Manager", "admin", "adminpass1")
    superadmin = _account("Owner", "superadmin", "ownerpass1")
    return {
        "viewer": (viewer, _auth(viewer)),
        "admin": (admin, _auth(admin)),
        "superadmin": (superadmin, _auth(superadmin)),
    }


# ------------------------------------------------------------------------ setup
def test_status_reports_setup_required_without_accounts():
    resp = client.get("/api/auth/status")
    assert resp.status_code == 200
    assert resp.json()["setup_required"] is True


def test_setup_creates_superadmin_and_returns_token():
    resp = client.post("/api/auth/setup", json={"password": "setuppass1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["role"] == "superadmin"
    assert body["token"]

    me = client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {body['token']}"}
    )
    assert me.status_code == 200
    assert me.json()["role"] == "superadmin"


def test_setup_is_rejected_once_an_account_exists(roles):
    resp = client.post("/api/auth/setup", json={"password": "anotherpass1"})
    assert resp.status_code == 400


def test_setup_rejects_default_password():
    resp = client.post("/api/auth/setup", json={"password": "admin"})
    assert resp.status_code == 400


# ------------------------------------------------------------------------ login
def test_login_returns_the_role_of_the_matching_account(roles):
    for role, password in (
        ("viewer", "viewerpass1"),
        ("admin", "adminpass1"),
        ("superadmin", "ownerpass1"),
    ):
        resp = client.post("/api/auth/login", json={"password": password})
        assert resp.status_code == 200
        assert resp.json()["role"] == role


def test_login_rejects_wrong_password(roles):
    resp = client.post("/api/auth/login", json={"password": "nottherightone"})
    assert resp.status_code == 401


def test_login_requires_setup_when_no_accounts_exist():
    resp = client.post("/api/auth/login", json={"password": "anything1"})
    assert resp.status_code == 403


def test_logout_revokes_the_session(roles):
    _, headers = roles["viewer"]
    assert client.get("/api/stats", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/stats", headers=headers).status_code == 401


def test_me_reports_label_role_and_institute(roles):
    _, headers = roles["admin"]
    body = client.get("/api/auth/me", headers=headers).json()
    assert body["role"] == "admin"
    assert body["label"] == "Manager"
    assert "institute" in body


# ------------------------------------------------------------------- permissions
# (method, path, minimum role, safe_to_call). ``safe_to_call`` marks read-only
# routes that can be invoked with an authorised token in a matrix test.
MATRIX = [
    ("GET", "/api/stats", "viewer", True),
    ("GET", "/api/attendance", "viewer", True),
    ("GET", "/api/attendance/export.csv", "viewer", True),
    ("GET", "/api/people", "admin", True),
    ("GET", "/api/people/does-not-exist", "admin", True),
    ("GET", "/api/events", "admin", True),
    ("GET", "/api/audit", "admin", True),
    ("GET", "/api/config", "admin", True),
    ("GET", "/api/mode", "admin", True),
    ("GET", "/api/cameras", "admin", True),
    ("GET", "/api/embeddings/audit", "admin", True),
    ("GET", "/api/evidence/999999", "admin", True),
    ("GET", "/api/accounts", "admin", True),
    ("GET", "/api/institute", "admin", True),
    ("POST", "/api/people", "admin", False),
    ("POST", "/api/door/unlock", "admin", False),
    ("POST", "/api/config/thresholds", "admin", False),
    ("PUT", "/api/mode", "admin", False),
    ("POST", "/api/accounts", "admin", False),
    ("PATCH", "/api/institute", "superadmin", False),
    ("DELETE", "/api/database/embeddings", "superadmin", False),
    ("DELETE", "/api/database/attendance", "superadmin", False),
    ("DELETE", "/api/database/events", "superadmin", False),
    ("POST", "/api/database/reset", "superadmin", False),
    ("POST", "/api/share/dispatch", "superadmin", False),
    ("POST", "/api/webhook", "superadmin", False),
    ("GET", "/api/external/verification/does-not-exist", "superadmin", False),
]

RANK = {"viewer": 1, "admin": 2, "superadmin": 3}


@pytest.mark.parametrize("method,path,minimum,safe", MATRIX)
def test_route_requires_auth(roles, method, path, minimum, safe):
    """No token is always 401, never a permission error."""
    resp = client.request(method, path)
    assert resp.status_code == 401


@pytest.mark.parametrize("method,path,minimum,safe", MATRIX)
def test_route_denies_lower_roles(roles, method, path, minimum, safe):
    """A valid session below the required level gets 403, not 401."""
    for role in ("viewer", "admin", "superadmin"):
        if RANK[role] >= RANK[minimum]:
            continue
        _, headers = roles[role]
        resp = client.request(method, path, headers=headers)
        assert resp.status_code == 403, f"{role} should not reach {method} {path}"


@pytest.mark.parametrize("method,path,minimum,safe", MATRIX)
def test_route_allows_permitted_roles(roles, method, path, minimum, safe):
    """A permitted role passes authorisation (404/422 still proves it passed)."""
    if not safe:
        return
    for role in ("viewer", "admin", "superadmin"):
        if RANK[role] < RANK[minimum]:
            continue
        _, headers = roles[role]
        resp = client.request(method, path, headers=headers)
        assert resp.status_code not in (401, 403), (
            f"{role} should reach {method} {path}, got {resp.status_code}"
        )


def test_attendance_carries_the_enrolled_count_for_viewers(roles):
    """A viewer can show percentages without the admin-only people list."""
    _, headers = roles["viewer"]
    body = client.get("/api/attendance", headers=headers).json()
    assert "attendance" in body
    assert isinstance(body["total_people"], int)


def test_viewer_cannot_open_the_live_video(roles):
    _, headers = roles["viewer"]
    token = headers["Authorization"].split(" ", 1)[1]
    resp = client.get("/api/video", params={"frames": 1, "token": token})
    assert resp.status_code == 401


def test_viewer_cannot_subscribe_to_live_events(roles):
    """The live feed carries names and decisions, so viewers must not receive it."""
    from starlette.websockets import WebSocketDisconnect

    _, headers = roles["viewer"]
    token = headers["Authorization"].split(" ", 1)[1]
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/events?token={token}"):
            pass


def test_admin_can_open_the_live_video(roles):
    _, headers = roles["admin"]
    token = headers["Authorization"].split(" ", 1)[1]
    resp = client.get("/api/video", params={"frames": 1, "token": token})
    assert resp.status_code == 200


# ------------------------------------------------------------- session lifecycle
def test_role_change_applies_to_an_existing_session(roles):
    account, headers = roles["admin"]
    assert client.get("/api/people", headers=headers).status_code == 200

    db.update_account(account.id, role="viewer")

    assert client.get("/api/people", headers=headers).status_code == 403
    assert client.get("/api/stats", headers=headers).status_code == 200


def test_deactivation_invalidates_an_existing_session(roles):
    account, headers = roles["admin"]
    assert client.get("/api/stats", headers=headers).status_code == 200

    db.update_account(account.id, active=False)

    assert client.get("/api/stats", headers=headers).status_code == 401


def test_expired_session_is_rejected(roles):
    account, _ = roles["viewer"]
    token = token_manager.create_session(account, ttl_s=-1)
    resp = client.get("/api/stats", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_change_password_revokes_other_sessions_but_keeps_the_caller(roles):
    account, headers = roles["admin"]
    other = token_manager.create_session(account)
    other_headers = {"Authorization": f"Bearer {other}"}

    resp = client.post(
        "/api/auth/change-password",
        json={"current_password": "adminpass1", "new_password": "newadminpass1"},
        headers=headers,
    )
    assert resp.status_code == 200

    assert client.get("/api/stats", headers=headers).status_code == 200
    assert client.get("/api/stats", headers=other_headers).status_code == 401

    assert client.post("/api/auth/login", json={"password": "adminpass1"}).status_code == 401
    assert client.post("/api/auth/login", json={"password": "newadminpass1"}).status_code == 200


def test_change_password_requires_the_current_password(roles):
    _, headers = roles["admin"]
    resp = client.post(
        "/api/auth/change-password",
        json={"current_password": "wrong", "new_password": "newadminpass1"},
        headers=headers,
    )
    assert resp.status_code == 401


# ------------------------------------------------------------- account management
def test_admin_can_create_a_viewer(roles):
    _, headers = roles["admin"]
    resp = client.post(
        "/api/accounts",
        json={"label": "Reception", "role": "viewer", "password": "reception1"},
        headers=headers,
    )
    assert resp.status_code == 200
    assert resp.json()["role"] == "viewer"


def test_admin_cannot_create_a_superadmin(roles):
    _, headers = roles["admin"]
    resp = client.post(
        "/api/accounts",
        json={"label": "Sneaky", "role": "superadmin", "password": "sneakypass1"},
        headers=headers,
    )
    assert resp.status_code == 403


def test_admin_cannot_edit_a_superadmin(roles):
    superadmin, _ = roles["superadmin"]
    _, headers = roles["admin"]
    resp = client.patch(
        f"/api/accounts/{superadmin.id}",
        json={"label": "Hijacked"},
        headers=headers,
    )
    assert resp.status_code == 403


def test_password_must_be_unique(roles):
    _, headers = roles["admin"]
    resp = client.post(
        "/api/accounts",
        json={"label": "Copycat", "role": "viewer", "password": "viewerpass1"},
        headers=headers,
    )
    assert resp.status_code == 400
    assert "already in use" in resp.json()["detail"].lower()


def test_account_label_is_required(roles):
    _, headers = roles["admin"]
    resp = client.post(
        "/api/accounts",
        json={"label": "   ", "role": "viewer", "password": "nopelabel1"},
        headers=headers,
    )
    assert resp.status_code == 400


def test_unknown_role_is_rejected(roles):
    _, headers = roles["admin"]
    resp = client.post(
        "/api/accounts",
        json={"label": "Weird", "role": "root", "password": "weirdpass1"},
        headers=headers,
    )
    assert resp.status_code == 400


def test_created_account_can_log_in(roles):
    _, headers = roles["admin"]
    client.post(
        "/api/accounts",
        json={"label": "Night shift", "role": "viewer", "password": "nightshift1"},
        headers=headers,
    )
    resp = client.post("/api/auth/login", json={"password": "nightshift1"})
    assert resp.status_code == 200
    assert resp.json()["role"] == "viewer"


def test_deleting_an_account_revokes_its_sessions(roles):
    victim = _account("Temp", "viewer", "temppass123")
    victim_headers = _auth(victim)
    _, headers = roles["admin"]

    assert client.get("/api/stats", headers=victim_headers).status_code == 200
    assert client.delete(f"/api/accounts/{victim.id}", headers=headers).status_code == 200
    assert client.get("/api/stats", headers=victim_headers).status_code == 401


# ------------------------------------------------------------- superadmin guards
def test_last_superadmin_cannot_be_demoted(roles):
    superadmin, headers = roles["superadmin"]
    resp = client.patch(
        f"/api/accounts/{superadmin.id}", json={"role": "admin"}, headers=headers
    )
    assert resp.status_code == 400
    assert "last active superadmin" in resp.json()["detail"].lower()


def test_last_superadmin_cannot_be_deactivated(roles):
    superadmin, headers = roles["superadmin"]
    resp = client.patch(
        f"/api/accounts/{superadmin.id}", json={"active": False}, headers=headers
    )
    assert resp.status_code == 400


def test_last_superadmin_cannot_be_deleted(roles):
    superadmin, headers = roles["superadmin"]
    resp = client.delete(f"/api/accounts/{superadmin.id}", headers=headers)
    assert resp.status_code == 400


def test_superadmin_cannot_change_their_own_role(roles):
    superadmin, headers = roles["superadmin"]
    _account("Second owner", "superadmin", "secondpass1")
    resp = client.patch(
        f"/api/accounts/{superadmin.id}", json={"role": "admin"}, headers=headers
    )
    assert resp.status_code == 400
    assert "your own role" in resp.json()["detail"].lower()


def test_a_second_superadmin_allows_demotion(roles):
    superadmin, _ = roles["superadmin"]
    other = _account("Second owner", "superadmin", "secondpass1")
    other_headers = _auth(other)

    resp = client.patch(
        f"/api/accounts/{superadmin.id}", json={"role": "admin"}, headers=other_headers
    )
    assert resp.status_code == 200
    assert db.get_account(superadmin.id).role == "admin"
    assert db.get_account(other.id).role == "superadmin"


def test_superadmin_can_create_a_superadmin(roles):
    _, headers = roles["superadmin"]
    resp = client.post(
        "/api/accounts",
        json={"label": "Co-owner", "role": "superadmin", "password": "coownerpass1"},
        headers=headers,
    )
    assert resp.status_code == 200
    assert resp.json()["role"] == "superadmin"


# ------------------------------------------------------------------- institute
def test_superadmin_can_rename_the_institute(roles):
    _, headers = roles["superadmin"]
    original = client.get("/api/institute", headers=headers).json()["name"]
    try:
        resp = client.patch(
            "/api/institute", json={"name": "North Campus"}, headers=headers
        )
        assert resp.status_code == 200
        assert client.get("/api/institute", headers=headers).json()["name"] == "North Campus"
    finally:
        client.patch("/api/institute", json={"name": original}, headers=headers)


# --------------------------------------------------------------------- migration
def test_legacy_admin_hash_migrates_to_a_superadmin(tmp_path):
    """An existing admin_auth row becomes a superadmin account."""
    import sqlite3

    from frs.service.db import Database

    legacy = Database(db_path=tmp_path / "legacy.db")
    now = "2026-01-01T00:00:00+00:00"
    with legacy._connect() as conn:
        conn.execute(
            "INSERT INTO admin_auth (id, password_hash, updated_at) VALUES (1, ?, ?)",
            (hash_password("legacypass1"), now),
        )
        conn.execute("DELETE FROM account")
        conn.commit()

    migrated = Database(db_path=tmp_path / "legacy.db")
    account = migrated.get_primary_superadmin()
    assert account is not None
    assert account.role == "superadmin"
    assert verify_password("legacypass1", account.password_hash)
    assert migrated.get_institute_name()
