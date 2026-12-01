"""Tests for simultaneous multi-camera support."""

from __future__ import annotations

import base64
import sqlite3
import time

import pytest
import yaml
from fastapi.testclient import TestClient

from frs.config import CONFIG_PATH, load_config
from frs.service.api import app, db, runner, token_manager
from frs.service.attendance import AttendanceService
from frs.service.auth import hash_password
from frs.service.db import Database, Event, Person

client = TestClient(app)


@pytest.fixture
def admin_auth():
    """Configure a known password and return a valid bearer token header."""
    db.set_admin_password_hash(hash_password("test_admin_pass"))
    token = token_manager.create_token()
    yield {"Authorization": f"Bearer {token}"}
    token_manager.revoke_token(token)


@pytest.fixture
def bearer_auth():
    """Return a valid bearer token header."""
    token = token_manager.create_token()
    yield {"Authorization": f"Bearer {token}"}
    token_manager.revoke_token(token)


def _base_config_dict() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


# --------------------------------------------------------------------- config
def test_config_loads_two_cameras_with_one_entry():
    cfg = load_config()
    assert [camera.id for camera in cfg.cameras] == ["cam-01", "cam-02"]
    assert cfg.cameras[0].entry is True
    assert cfg.cameras[1].entry is False
    assert cfg.primary_camera.id == "cam-01"
    assert cfg.entry_camera is not None
    assert cfg.entry_camera.id == "cam-01"


def test_config_promotes_first_camera_when_entry_missing(tmp_path):
    raw = _base_config_dict()
    for camera in raw["cameras"]:
        camera.pop("entry", None)
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")

    cfg = load_config(path)
    assert cfg.cameras[0].entry is True
    assert cfg.cameras[1].entry is False


def test_config_rejects_duplicate_camera_ids(tmp_path):
    raw = _base_config_dict()
    raw["cameras"][1]["id"] = raw["cameras"][0]["id"]
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")

    with pytest.raises(ValueError, match="unique"):
        load_config(path)


def test_config_rejects_multiple_entry_cameras(tmp_path):
    raw = _base_config_dict()
    raw["cameras"][1]["entry"] = True
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")

    with pytest.raises(ValueError, match="entry"):
        load_config(path)


def test_config_rejects_duplicate_camera_indexes(tmp_path):
    raw = _base_config_dict()
    raw["cameras"][1]["index"] = raw["cameras"][0]["index"]
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")

    with pytest.raises(ValueError, match="indexes"):
        load_config(path)


# ----------------------------------------------------------------- attendance
def test_attendance_is_recorded_once_per_person_per_day():
    person_id = "test_multicam_attendance"
    db.remove_person(person_id)
    assert db.add_person(Person(id=person_id, name="Multi Cam Test", active=True))

    service = AttendanceService(db)
    service.mark_attendance(person_id, "2026-11-23T09:00:00", source="cam-01")
    service.mark_attendance(person_id, "2026-11-23T10:00:00", source="cam-02")

    with db._connect() as conn:
        rows = conn.execute(
            "SELECT * FROM attendance WHERE person_id = ? AND date = ?",
            (person_id, "2026-11-23"),
        ).fetchall()

    assert len(rows) == 1
    assert rows[0]["first_in"] == "2026-11-23T09:00:00"
    assert rows[0]["last_seen"] == "2026-11-23T10:00:00"
    assert rows[0]["source"] == "cam-02"

    records = service.get_attendance("2026-11-23")
    record = next(item for item in records if item["person_id"] == person_id)
    assert record["source_label"] == "Secondary view"

    db.remove_person(person_id)


def test_legacy_duplicate_attendance_rows_are_merged(tmp_path):
    """A pre-multi-camera database may hold duplicate person/date rows."""
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as conn:
        conn.execute(
            """
            CREATE TABLE attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                person_id TEXT NOT NULL,
                date TEXT NOT NULL,
                first_in TEXT,
                last_seen TEXT,
                source TEXT
            )
            """
        )
        conn.executemany(
            "INSERT INTO attendance (person_id, date, first_in, last_seen, source) "
            "VALUES (?, ?, ?, ?, ?)",
            [
                ("s1", "2026-11-20", "2026-11-20 08:00:00", "2026-11-20 08:00:00", "camera"),
                ("s1", "2026-11-20", "2026-11-20 09:00:00", "2026-11-20 12:00:00", "camera"),
            ],
        )

    Database(path)

    with sqlite3.connect(path) as conn:
        rows = conn.execute(
            "SELECT first_in, last_seen FROM attendance WHERE person_id = 's1'"
        ).fetchall()
        indexes = {
            row[1]
            for row in conn.execute("PRAGMA index_list(attendance)").fetchall()
        }

    assert rows == [("2026-11-20 08:00:00", "2026-11-20 12:00:00")]
    assert "idx_attendance_person_date" in indexes


# --------------------------------------------------------------------- events
def test_events_expose_camera_id_and_label(bearer_auth):
    ts = "2026-11-23 11:22:33"
    db.log_event(
        Event(
            id=0,
            ts=ts,
            mode="attendance",
            person_id=None,
            decision="unknown",
            camera_id="cam-01",
        )
    )

    response = client.get(
        "/api/events", params={"camera_id": "cam-01"}, headers=bearer_auth
    )
    assert response.status_code == 200
    events = response.json()["events"]
    matching = [event for event in events if event["ts"] == ts]
    assert matching
    assert matching[0]["camera_id"] == "cam-01"
    assert matching[0]["camera_label"] == "Main entrance"
    assert all(event["camera_id"] == "cam-01" for event in events)


# ----------------------------------------------------------------------- API
def test_camera_list_and_status(bearer_auth):
    response = client.get("/api/cameras", headers=bearer_auth)
    assert response.status_code == 200
    cameras = response.json()["cameras"]
    assert {camera["id"] for camera in cameras} == {"cam-01", "cam-02"}
    assert [camera["id"] for camera in cameras if camera["entry"]] == ["cam-01"]

    status = client.get("/api/cameras/cam-01/status", headers=bearer_auth)
    assert status.status_code == 200
    assert status.json()["label"] == "Main entrance"

    missing = client.get("/api/cameras/does-not-exist/status", headers=bearer_auth)
    assert missing.status_code == 404


def test_single_camera_toggle_stays_in_standby(admin_auth):
    response = client.post(
        "/api/cameras/cam-02/toggle",
        json={"active": False},
        headers=admin_auth,
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["camera_id"] == "cam-02"
    assert payload["active"] is False

    missing = client.post(
        "/api/cameras/does-not-exist/toggle",
        json={"active": False},
        headers=admin_auth,
    )
    assert missing.status_code == 404


def test_video_feed_accepts_camera_id():
    token = token_manager.create_token()
    response = client.get(
        "/api/video", params={"camera_id": "cam-01", "frames": 1, "token": token}
    )
    assert response.status_code == 200
    assert "multipart/x-mixed-replace" in response.headers["content-type"]
    assert b"--frame" in response.content
    assert b"Content-Type: image/jpeg" in response.content

    unknown = client.get(
        "/api/video", params={"camera_id": "nope", "frames": 1, "token": token}
    )
    assert unknown.status_code == 200
    assert b"--frame" in unknown.content
    token_manager.revoke_token(token)


def test_manual_door_unlock(admin_auth):
    response = client.post("/api/door/unlock", headers=admin_auth)
    assert response.status_code == 200
    assert response.json()["state"] == "open"
    runner.door._lock_door()
