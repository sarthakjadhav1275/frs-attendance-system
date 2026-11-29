"""Tests for full-frame attendance evidence (storage and API)."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from fastapi.testclient import TestClient

from frs.config import EvidenceConfig
from frs.service.api import app, db, runner, token_manager
from frs.service.auth import hash_password
from frs.service.db import Event, Person
from frs.service.evidence import EvidenceStore

client = TestClient(app)


def _frame() -> np.ndarray:
    return np.zeros((48, 64, 3), dtype=np.uint8)


@pytest.fixture
def store(tmp_path) -> EvidenceStore:
    return EvidenceStore(EvidenceConfig(enabled=True, retention_days=7), root=tmp_path)


@pytest.fixture
def admin_auth():
    db.set_admin_password_hash(hash_password("test_admin_pass"))
    token_manager._tokens["evidence_token"] = time.time() + 3600
    yield {"Authorization": "Bearer evidence_token"}
    token_manager._tokens.pop("evidence_token", None)


def _log_allow(person_id: str, snapshot_path: str | None) -> int:
    db.add_person(Person(id=person_id, name=f"Person {person_id}", role="qa"))
    db.log_event(
        Event(
            id=0,
            ts=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            mode="attendance",
            person_id=person_id,
            decision="allow",
            score=0.9,
            margin=0.2,
            liveness=0.8,
            snapshot_path=snapshot_path,
            camera_id="cam-01",
        )
    )
    with db._connect() as conn:
        row = conn.execute(
            "SELECT id FROM event WHERE person_id = ? ORDER BY id DESC LIMIT 1",
            (person_id,),
        ).fetchone()
    return int(row["id"])


def test_store_disabled_returns_none(tmp_path):
    store = EvidenceStore(EvidenceConfig(enabled=False), root=tmp_path)
    assert store.save(_frame(), "cam-01", "p1") is None


def test_store_saves_and_resolves(store):
    rel = store.save(_frame(), "cam-01", "p1")
    assert rel is not None
    assert rel.endswith(".jpg")
    resolved = store.resolve(rel)
    assert resolved is not None and resolved.is_file()


def test_store_filename_is_sanitised(store):
    rel = store.save(_frame(), "cam/01", "../../p1")
    assert rel is not None
    assert ".." not in rel
    assert "/" not in rel.split("/", 1)[1]


def test_resolve_rejects_traversal(store, tmp_path):
    (tmp_path / "outside.jpg").write_bytes(b"x")
    assert store.resolve("../outside.jpg") is None
    assert store.resolve("2026-01-01/../../outside.jpg") is None
    assert store.resolve("/etc/passwd") is None
    assert store.resolve(None) is None


def test_purge_expired_removes_old_days(store):
    now = datetime.now(timezone.utc)
    old = (now - timedelta(days=30)).strftime("%Y-%m-%d")
    today = now.strftime("%Y-%m-%d")
    for day in (old, today):
        folder = store.root / day
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "x.jpg").write_bytes(b"x")

    removed = store.purge_expired(now=now)

    assert removed == 1
    assert not (store.root / old).exists()
    assert (store.root / today).exists()


def test_evidence_requires_auth():
    assert client.get("/api/evidence/1").status_code == 401


def test_evidence_returns_stored_frame(store, admin_auth, monkeypatch):
    monkeypatch.setattr(runner, "evidence", store)
    rel = store.save(_frame(), "cam-01", "evidence_p1")
    event_id = _log_allow("evidence_p1", rel)

    resp = client.get(f"/api/evidence/{event_id}", headers=admin_auth)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/jpeg"
    assert resp.content.startswith(b"\xff\xd8\xff")


def test_evidence_missing_returns_404(store, admin_auth, monkeypatch):
    monkeypatch.setattr(runner, "evidence", store)
    event_id = _log_allow("evidence_p2", None)

    resp = client.get(f"/api/evidence/{event_id}", headers=admin_auth)
    assert resp.status_code == 404


def test_evidence_unknown_event_returns_404(store, admin_auth, monkeypatch):
    monkeypatch.setattr(runner, "evidence", store)
    resp = client.get("/api/evidence/999999", headers=admin_auth)
    assert resp.status_code == 404


def test_remove_person_deletes_evidence(store, monkeypatch):
    """Deleting a person must also delete their stored evidence frames."""
    monkeypatch.setattr(db.cfg.evidence, "dir", str(store.root))
    rel = store.save(_frame(), "cam-01", "evidence_p4")
    _log_allow("evidence_p4", rel)

    resolved = store.resolve(rel)
    assert resolved is not None and resolved.is_file()

    assert db.remove_person("evidence_p4") is True
    assert not resolved.exists()


def test_events_expose_evidence_url(store, admin_auth, monkeypatch):
    monkeypatch.setattr(runner, "evidence", store)
    rel = store.save(_frame(), "cam-01", "evidence_p3")
    event_id = _log_allow("evidence_p3", rel)

    resp = client.get("/api/events", params={"camera_id": "cam-01"}, headers=admin_auth)
    assert resp.status_code == 200
    match = [e for e in resp.json()["events"] if e["id"] == event_id]
    assert match and match[0]["evidence_url"] == f"/api/evidence/{event_id}"
