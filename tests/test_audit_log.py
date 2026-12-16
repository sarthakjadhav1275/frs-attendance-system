"""Readable audit log: GET /api/audit and Database.list_audit.

The audit table records the shared account label, never a person, so these
tests assert ordering, the two filters, pagination and the total count.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from frs.service.api import app, db, token_manager
from frs.service.auth import hash_password
from frs.service.db import Account, Audit

client = TestClient(app)

ACTOR = "Audit Test Operator"


@pytest.fixture
def admin_auth():
    """Create a throwaway admin account and its Bearer header."""
    account = Account(
        id="acct_audit_test",
        label=ACTOR,
        role="admin",
        password_hash=hash_password("auditpass1"),
        active=True,
    )
    with db._connect() as conn:
        conn.execute("DELETE FROM audit WHERE actor = ?", (ACTOR,))
        conn.execute("DELETE FROM account WHERE id = ?", (account.id,))
        conn.execute("DELETE FROM session WHERE account_id = ?", (account.id,))
        conn.commit()
    assert db.add_account(account)
    token = token_manager.create_session(account)
    yield {"Authorization": f"Bearer {token}"}
    token_manager.revoke_account_sessions(account.id)
    with db._connect() as conn:
        conn.execute("DELETE FROM audit WHERE actor = ?", (ACTOR,))
        conn.execute("DELETE FROM account WHERE id = ?", (account.id,))
        conn.commit()


def _write(action: str, actor: str = ACTOR) -> None:
    assert db.log_audit(
        Audit(id=0, ts="2026-12-16T10:00:00+00:00", actor=actor, action=action)
    )


def test_requires_a_session():
    assert client.get("/api/audit").status_code == 401


def test_entries_are_newest_first(admin_auth):
    for n in range(3):
        _write(f"ztest.order:{n}")

    res = client.get("/api/audit", params={"limit": 3}, headers=admin_auth)
    assert res.status_code == 200
    ids = [entry["id"] for entry in res.json()["entries"]]
    assert ids == sorted(ids, reverse=True)


def test_actor_filter_is_exact(admin_auth):
    _write("ztest.actor:one", actor=ACTOR)
    _write("ztest.actor:two", actor=ACTOR)
    _write("ztest.actor:other", actor=f"{ACTOR} Two")

    res = client.get("/api/audit", params={"actor": ACTOR}, headers=admin_auth)
    body = res.json()
    assert body["total"] == 2
    assert [entry["action"] for entry in body["entries"]] == [
        "ztest.actor:two",
        "ztest.actor:one",
    ]


def test_action_filter_is_a_prefix(admin_auth):
    _write("ztest.prefix:alpha")
    _write("ztest.prefix:beta")
    _write("ztest.sibling:gamma")

    res = client.get(
        "/api/audit", params={"actor": ACTOR, "action": "ztest.prefix"}, headers=admin_auth
    )
    body = res.json()
    assert body["total"] == 2
    assert all(entry["action"].startswith("ztest.prefix") for entry in body["entries"])


def test_pagination_reports_the_untruncated_total(admin_auth):
    for n in range(5):
        _write(f"ztest.page:{n}")

    first = client.get(
        "/api/audit", params={"actor": ACTOR, "limit": 2, "offset": 0}, headers=admin_auth
    ).json()
    second = client.get(
        "/api/audit", params={"actor": ACTOR, "limit": 2, "offset": 2}, headers=admin_auth
    ).json()

    assert first["total"] == second["total"] == 5
    assert len(first["entries"]) == len(second["entries"]) == 2
    assert first["entries"][0]["id"] > second["entries"][0]["id"]


def test_door_grants_are_hidden_unless_requested(admin_auth):
    _write("allow_access_ztest")

    hidden = client.get(
        "/api/audit", params={"actor": ACTOR}, headers=admin_auth
    ).json()
    shown = client.get(
        "/api/audit", params={"actor": ACTOR, "include_access": True}, headers=admin_auth
    ).json()

    assert hidden["total"] == 0
    assert shown["total"] == 1
    assert shown["entries"][0]["action"] == "allow_access_ztest"


def test_limit_is_capped(admin_auth):
    res = client.get("/api/audit", params={"limit": 100000}, headers=admin_auth)
    assert res.status_code == 200
    assert res.json()["limit"] == 500


def test_door_unlock_is_audited_with_the_account_label(admin_auth):
    before = client.get(
        "/api/audit", params={"action": "door.unlock"}, headers=admin_auth
    ).json()["total"]

    assert client.post("/api/door/unlock", headers=admin_auth).status_code == 200

    after = client.get(
        "/api/audit", params={"action": "door.unlock"}, headers=admin_auth
    ).json()
    assert after["total"] == before + 1
    latest = after["entries"][0]
    assert latest["actor"] == ACTOR
    assert latest["action"] == "door.unlock:manual"
    # UTC ISO-8601, so the browser can render it in local time.
    assert "T" in latest["ts"] and latest["ts"].endswith("+00:00")
