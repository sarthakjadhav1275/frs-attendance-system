"""SQLite database service layer for FRS."""

from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass
import logging
from frs.config import load_config

logger = logging.getLogger(__name__)

@dataclass
class Person:
    id: str
    name: str
    role: Optional[str] = None
    consent_at: Optional[str] = None
    active: bool = True

@dataclass
class Embedding:
    person_id: str
    vector: bytes
    id: Optional[int] = None
    quality: Optional[float] = None
    created_at: Optional[str] = None

@dataclass
class Event:
    id: int
    ts: str
    mode: str
    person_id: Optional[str] = None
    decision: str = ""
    score: Optional[float] = None
    margin: Optional[float] = None
    liveness: Optional[float] = None
    snapshot_path: Optional[str] = None
    camera_id: Optional[str] = None

@dataclass
class Attendance:
    id: int
    person_id: str
    date: str
    first_in: Optional[str] = None
    last_seen: Optional[str] = None
    source: Optional[str] = None

@dataclass
class Audit:
    id: int
    ts: str
    actor: str
    action: str

class Database:
    """SQLite database service layer."""

    def __init__(self, db_path: Optional[str | Path] = None):
        self.cfg = load_config()
        self.db_path = Path(db_path) if db_path else Path(self.cfg.storage.db_path)
        self._ensure_db_exists()

    def _ensure_db_exists(self) -> None:
        """Ensure the database file and schema exist, then apply migrations."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize_db()
        self._migrate()

    def _initialize_db(self) -> None:
        """Initialize the database with required tables."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS person (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                role TEXT,
                consent_at TEXT,
                active BOOLEAN DEFAULT 1
            )
            """)

            cursor.execute("""
            CREATE TABLE IF NOT EXISTS embedding (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                person_id TEXT NOT NULL,
                vector BLOB NOT NULL,
                quality REAL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(person_id) REFERENCES person(id)
            )
            """)

            cursor.execute("""
            CREATE TABLE IF NOT EXISTS event (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                mode TEXT NOT NULL,
                person_id TEXT,
                decision TEXT NOT NULL,
                score REAL,
                margin REAL,
                liveness REAL,
                snapshot_path TEXT,
                camera_id TEXT,
                FOREIGN KEY(person_id) REFERENCES person(id)
            )
            """)

            cursor.execute("""
            CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                person_id TEXT NOT NULL,
                date TEXT NOT NULL,
                first_in TEXT,
                last_seen TEXT,
                source TEXT,
                FOREIGN KEY(person_id) REFERENCES person(id)
            )
            """)

            cursor.execute("""
            CREATE TABLE IF NOT EXISTS audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                actor TEXT NOT NULL,
                action TEXT NOT NULL
            )
            """)

            cursor.execute("""
            CREATE TABLE IF NOT EXISTS admin_auth (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                password_hash TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """)

    def _migrate(self) -> None:
        """Apply idempotent schema migrations to an existing database.

        * Add ``event.camera_id`` for multi-camera event attribution.
        * Collapse duplicate ``(person_id, date)`` attendance rows, keeping the
          earliest ``first_in`` and latest ``last_seen``.
        * Enforce one attendance row per person per day with a unique index.
        """
        with self._connect() as conn:
            cursor = conn.cursor()

            event_columns = {
                row["name"] for row in cursor.execute("PRAGMA table_info(event)").fetchall()
            }
            if "camera_id" not in event_columns:
                cursor.execute("ALTER TABLE event ADD COLUMN camera_id TEXT")
                logger.info("Migrated event table: added camera_id column.")

            # Merge pre-existing duplicate attendance rows before the unique
            # index is created.  The first row keeps the merged timestamps.
            cursor.execute(
                """
                UPDATE attendance
                SET first_in = (
                        SELECT MIN(a2.first_in) FROM attendance a2
                        WHERE a2.person_id = attendance.person_id
                          AND a2.date = attendance.date
                    ),
                    last_seen = (
                        SELECT MAX(a2.last_seen) FROM attendance a2
                        WHERE a2.person_id = attendance.person_id
                          AND a2.date = attendance.date
                    )
                WHERE id IN (
                    SELECT MIN(id) FROM attendance GROUP BY person_id, date
                )
                """
            )
            cursor.execute(
                """
                DELETE FROM attendance
                WHERE id NOT IN (
                    SELECT MIN(id) FROM attendance GROUP BY person_id, date
                )
                """
            )
            merged = cursor.rowcount
            if merged and merged > 0:
                logger.info("Merged %d duplicate attendance row(s).", merged)

            cursor.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_attendance_person_date
                ON attendance(person_id, date)
                """
            )
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        """Connect to the SQLite database."""
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.execute('PRAGMA journal_mode=WAL;')
        conn.row_factory = sqlite3.Row
        return conn

    def get_admin_password_hash(self) -> Optional[str]:
        """Retrieve stored salted scrypt hash of the admin password."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT password_hash FROM admin_auth WHERE id = 1")
            row = cursor.fetchone()
            return row["password_hash"] if row else None

    def set_admin_password_hash(self, password_hash: str) -> None:
        """Store salted scrypt hash of the admin password."""
        with self._connect() as conn:
            cursor = conn.cursor()
            now = datetime.now(timezone.utc).isoformat()
            cursor.execute(
                "INSERT OR REPLACE INTO admin_auth (id, password_hash, updated_at) VALUES (1, ?, ?)",
                (password_hash, now),
            )
            conn.commit()

    def add_person(self, person: Person) -> bool:
        """Add a person to the database."""
        with self._connect() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "INSERT INTO person (id, name, role, consent_at, active) VALUES (?, ?, ?, ?, ?)",
                    (person.id, person.name, person.role, person.consent_at, person.active)
                )
                conn.commit()
                return True
            except sqlite3.IntegrityError:
                logger.warning(f"Person {person.id} already exists.")
                return False

    def get_person(self, person_id: str) -> Optional[Person]:
        """Get a person from the database."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM person WHERE id = ?", (person_id,))
            row = cursor.fetchone()
            if row:
                return Person(
                    id=row["id"],
                    name=row["name"],
                    role=row["role"],
                    consent_at=row["consent_at"],
                    active=bool(row["active"])
                )
            return None

    def remove_person(self, person_id: str) -> bool:
        """Remove a person and all their associated embeddings from the database."""
        """Remove a person and all their associated embeddings, snapshots, and attendance from the database."""
        with self._connect() as conn:
            cursor = conn.cursor()
            try:
                # 1. Clean up evidence frames on disk. Paths are stored
                #    relative to the evidence root, so resolve them there and
                #    refuse anything outside it.
                cursor.execute("SELECT snapshot_path FROM event WHERE person_id = ?", (person_id,))
                evidence_root = Path(self.cfg.evidence.dir).resolve()
                for row in cursor.fetchall():
                    snap_p = row["snapshot_path"]
                    if not snap_p:
                        continue
                    candidate = Path(snap_p)
                    if not candidate.is_absolute():
                        candidate = evidence_root / candidate
                    candidate = candidate.resolve()
                    if not candidate.is_relative_to(evidence_root):
                        continue
                    try:
                        candidate.unlink(missing_ok=True)
                        candidate.parent.rmdir()  # drop the empty day folder
                    except OSError:
                        pass

                # 2. Delete database records
                cursor.execute("DELETE FROM embedding WHERE person_id = ?", (person_id,))
                cursor.execute("DELETE FROM attendance WHERE person_id = ?", (person_id,))
                cursor.execute("DELETE FROM event WHERE person_id = ?", (person_id,))
                cursor.execute("DELETE FROM person WHERE id = ?", (person_id,))
                conn.commit()
                return True
            except sqlite3.Error as e:
                logger.error(f"Error removing person {person_id}: {e}")
                return False

    def add_embedding(self, embedding: Embedding) -> bool:
        """Add an embedding to the database."""
        with self._connect() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "INSERT INTO embedding (person_id, vector, quality, created_at) VALUES (?, ?, ?, ?)",
                    (embedding.person_id, embedding.vector, embedding.quality, embedding.created_at)
                )
                conn.commit()
                return True
            except sqlite3.Error as e:
                logger.error(f"Error adding embedding: {e}")
                return False

    def log_event(self, event: Event) -> bool:
        """Log an event to the database."""
        with self._connect() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "INSERT INTO event (ts, mode, person_id, decision, score, margin, liveness, snapshot_path, camera_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (event.ts, event.mode, event.person_id, event.decision, event.score, event.margin, event.liveness, event.snapshot_path, event.camera_id)
                )
                conn.commit()
                return True
            except sqlite3.Error as e:
                logger.error(f"Error logging event: {e}")
                return False

    def log_audit(self, audit: Audit) -> bool:
        """Log an audit entry to the database."""
        with self._connect() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "INSERT INTO audit (ts, actor, action) VALUES (?, ?, ?)",
                    (audit.ts, audit.actor, audit.action)
                )
                conn.commit()
                return True
            except sqlite3.Error as e:
                logger.error(f"Error logging audit: {e}")
                return False


    def clear_embeddings(self, person_id: Optional[str] = None) -> int:
        """Clear face embeddings for a specific person or all people."""
        with self._connect() as conn:
            cursor = conn.cursor()
            if person_id:
                cursor.execute("DELETE FROM embedding WHERE person_id = ?", (person_id,))
            else:
                cursor.execute("DELETE FROM embedding")
            deleted = cursor.rowcount
            conn.commit()
            return deleted

    def clear_attendance(self, date: Optional[str] = None) -> int:
        """Clear attendance records for a specific date or all dates."""
        with self._connect() as conn:
            cursor = conn.cursor()
            if date:
                cursor.execute("DELETE FROM attendance WHERE date = ?", (date,))
            else:
                cursor.execute("DELETE FROM attendance")
            deleted = cursor.rowcount
            conn.commit()
            return deleted

    def clear_events(self) -> int:
        """Clear all live event logs."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM event")
            deleted = cursor.rowcount
            conn.commit()
            return deleted

    def reset_all(self) -> None:
        """Factory reset: drop all records while preserving table schemas."""
        with self._connect() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM embedding")
            cursor.execute("DELETE FROM attendance")
            cursor.execute("DELETE FROM event")
            cursor.execute("DELETE FROM audit")
            cursor.execute("DELETE FROM person")
            conn.commit()

    def close(self) -> None:
        """Close the database connection."""
        pass  # SQLite connections are closed automatically when the context is exited
        pass
