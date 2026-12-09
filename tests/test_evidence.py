"""Tests for full-frame attendance evidence (storage and API)."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from frs.config import CameraSourceConfig, EvidenceConfig, load_config
from frs.core.decision import Decision, DecisionType
from frs.core.quality import QualityReport
from frs.service.api import app, db, runner, token_manager
from frs.service.auth import hash_password
from frs.service.db import Event, Person
from frs.service.evidence import EvidenceStore
from frs.service.runner import CameraWorker

client = TestClient(app)


def _frame() -> np.ndarray:
    return np.zeros((48, 64, 3), dtype=np.uint8)


@pytest.fixture
def store(tmp_path) -> EvidenceStore:
    return EvidenceStore(EvidenceConfig(enabled=True, retention_days=7), root=tmp_path)


@pytest.fixture
def admin_auth():
    db.set_admin_password_hash(hash_password("test_admin_pass"))
    token = token_manager.create_token()
    yield {"Authorization": f"Bearer {token}"}
    token_manager.revoke_token(token)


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


# ------------------------------------------------- denied / unknown best frame
def _quality(passed: bool, size: int, blur: float, yaw: float = 0.0) -> QualityReport:
    return QualityReport(
        passed=passed,
        face_size_px=size,
        yaw_deg=yaw,
        pitch_deg=0.0,
        blur_score=blur,
        hint="",
    )


def _deny_store(tmp_path) -> EvidenceStore:
    return EvidenceStore(
        EvidenceConfig(enabled=False, denied_enabled=True, denied_max_tracks=2),
        root=tmp_path,
    )


def _worker(store: EvidenceStore) -> CameraWorker:
    cfg = load_config()
    cfg.evidence = store.cfg
    camera = CameraSourceConfig(id="cam-test", label="Test", index=99)
    manager = SimpleNamespace(gallery=object(), cfg=cfg, evidence=store)
    return CameraWorker(manager, camera)


def test_denied_capture_is_independent_of_allow_capture(tmp_path):
    store = EvidenceStore(EvidenceConfig(enabled=False, denied_enabled=True), root=tmp_path)
    assert store.save(_frame(), "cam-01", "p1") is None
    assert store.save_denied(_frame(), "cam-01", "deny", 3) is not None


def test_denied_capture_off_by_default(tmp_path):
    store = EvidenceStore(EvidenceConfig(), root=tmp_path)
    assert store.save_denied(_frame(), "cam-01", "unknown", 3) is None


def test_best_deny_frame_prefers_passed_large_sharp(tmp_path):
    store = _deny_store(tmp_path)
    worker = _worker(store)

    weak = np.full((8, 8, 3), 10, dtype=np.uint8)
    strong = np.full((8, 8, 3), 200, dtype=np.uint8)
    smaller = np.full((8, 8, 3), 30, dtype=np.uint8)

    worker._remember_deny_frame(1, weak, _quality(False, 40, 5.0, yaw=20.0))
    worker._remember_deny_frame(1, strong, _quality(True, 120, 90.0))
    worker._remember_deny_frame(1, smaller, _quality(True, 60, 200.0))

    assert 1 in worker._best_deny_frames
    assert np.array_equal(worker._best_deny_frames[1][1], strong)


def test_best_deny_frames_are_bounded(tmp_path):
    store = _deny_store(tmp_path)
    worker = _worker(store)

    for track_id in (1, 2, 3):
        frame = np.full((4, 4, 3), track_id, dtype=np.uint8)
        worker._remember_deny_frame(
            track_id, frame, _quality(True, 50 + track_id, 10.0 + track_id)
        )

    assert len(worker._best_deny_frames) <= 2
    assert 1 not in worker._best_deny_frames  # weakest track evicted
    assert {2, 3}.issubset(worker._best_deny_frames)


def test_denied_capture_does_nothing_when_disabled(tmp_path):
    store = EvidenceStore(EvidenceConfig(), root=tmp_path)
    worker = _worker(store)
    worker._remember_deny_frame(1, _frame(), _quality(True, 100, 50.0))
    assert worker._best_deny_frames == {}


def test_persist_writes_the_best_deny_frame(tmp_path):
    """The deny branch must store the buffered frame and clear it."""
    store = _deny_store(tmp_path)

    class FakeDB:
        def __init__(self) -> None:
            self.events = []

        def log_event(self, event) -> bool:
            self.events.append(event)
            return True

    class FakeManager:
        def __init__(self) -> None:
            self.cfg = load_config()
            self.cfg.evidence = store.cfg
            self.gallery = object()
            self.evidence = store
            self.db = FakeDB()
            self.published = []

        def publish_event(self, payload) -> None:
            self.published.append(payload)

    manager = FakeManager()
    camera = CameraSourceConfig(id="cam-test", label="Test", index=99)
    worker = CameraWorker(manager, camera)

    weak = np.full((8, 8, 3), 10, dtype=np.uint8)
    strong = np.full((8, 8, 3), 200, dtype=np.uint8)
    worker._remember_deny_frame(1, weak, _quality(False, 40, 5.0))
    worker._remember_deny_frame(1, strong, _quality(True, 120, 90.0))

    track = SimpleNamespace(track_id=1)
    decision = Decision(decision=DecisionType.DENY, score=0.2, margin=0.05)
    liveness = SimpleNamespace(passive_score=0.9)

    worker._persist(track, decision, liveness, weak)

    assert len(manager.db.events) == 1
    recorded = manager.db.events[0]
    assert recorded.decision == "deny"
    assert recorded.snapshot_path is not None
    assert "deny-t1" in recorded.snapshot_path
    assert 1 not in worker._best_deny_frames

    path = store.resolve(recorded.snapshot_path)
    assert path is not None and path.is_file()


def test_denied_event_serves_its_frame(store, admin_auth, monkeypatch):
    denied = EvidenceStore(
        EvidenceConfig(enabled=False, denied_enabled=True), root=store.root
    )
    monkeypatch.setattr(runner, "evidence", denied)
    rel = denied.save_denied(_frame(), "cam-01", "deny", 7)
    assert rel is not None

    db.log_event(
        Event(
            id=0,
            ts=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            mode="attendance",
            person_id=None,
            decision="deny",
            score=0.2,
            margin=0.05,
            liveness=0.9,
            snapshot_path=rel,
            camera_id="cam-01",
        )
    )
    with db._connect() as conn:
        row = conn.execute(
            "SELECT id FROM event WHERE decision = 'deny' ORDER BY id DESC LIMIT 1"
        ).fetchone()
    event_id = int(row["id"])

    events = client.get("/api/events", headers=admin_auth).json()["events"]
    match = [e for e in events if e["id"] == event_id]
    assert match and match[0]["evidence_url"] == f"/api/evidence/{event_id}"

    resp = client.get(f"/api/evidence/{event_id}", headers=admin_auth)
    assert resp.status_code == 200
    assert resp.content.startswith(b"\xff\xd8\xff")
