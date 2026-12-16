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


@dataclass
class Account:
    """An operator account. Accounts are shared, not per-person."""

    id: str
    label: str
    role: str
    password_hash: str
    active: bool = True
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    last_login_at: Optional[str] = None


@dataclass
class SessionRecord:
    """A persisted login session. ``token_hash`` is a SHA-256 digest."""

    token_hash: str
    account_id: str
    created_at: str
    expires_at: str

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

            # One installation serves exactly one institute, so this table holds
            # a single row. It exists so the name can be changed at runtime
            # without editing config.yaml.
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS institute (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                name TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """)

            # Operator accounts. No usernames: an account is a label plus a role
            # and a password, shared by everyone at that access level.
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS account (
                id TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('viewer', 'admin', 'superadmin')),
                password_hash TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                last_login_at TEXT
            )
            """)

            # Only a hash of the session token is stored, never the token.
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS session (
                token_hash TEXT PRIMARY KEY,
                account_id TEXT NOT NULL REFERENCES account(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            )
            """)
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_session_account ON session(account_id)"
            )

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

            now = datetime.now(timezone.utc).isoformat()

            # Seed the single institute row. The name is display-only; a
            # superadmin can rename it through PATCH /api/institute.
            if cursor.execute("SELECT id FROM institute WHERE id = 1").fetchone() is None:
                cursor.execute(
                    "INSERT INTO institute (id, name, updated_at) VALUES (1, ?, ?)",
                    (self.cfg.institute.name, now),
                )
                logger.info("Created institute row: %s", self.cfg.institute.name)

            # Migrate the legacy single admin password into a superadmin
            # account so the existing password keeps working. admin_auth is left
            # in place but unused, so a rollback still finds the hash.
            legacy = cursor.execute(
                "SELECT password_hash FROM admin_auth WHERE id = 1"
            ).fetchone()
            has_accounts = cursor.execute("SELECT COUNT(*) FROM account").fetchone()[0]
            if legacy is not None and not has_accounts:
                cursor.execute(
                    """
                    INSERT INTO account
                        (id, label, role, password_hash, active, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "acct_superadmin",
                        "Administrator",
                        "superadmin",
                        legacy["password_hash"],
                        1,
                        now,
                        now,
                    ),
                )
                logger.info("Migrated the legacy admin password into a superadmin account.")

            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        """Connect to the SQLite database."""
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.execute('PRAGMA journal_mode=WAL;')
        conn.row_factory = sqlite3.Row
        return conn

    def get_admin_password_hash(self) -> Optional[str]:
        """Return the superadmin password hash.

        Legacy alias kept so existing tests and callers keep working. It now
        reads the primary superadmin account rather than ``admin_auth``.
        """
        account = self.get_primary_superadmin()
        return account.password_hash if account else None

    def set_admin_password_hash(self, password_hash: str) -> None:
        """Set the superadmin password hash.

        Legacy alias: updates the primary superadmin account, creating it if the
        database predates the account table.
        """
        account = self.get_primary_superadmin()
        now = datetime.now(timezone.utc).isoformat()
        if account is not None:
            self.set_account_password(account.id, password_hash)
            return

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO account
                    (id, label, role, password_hash, active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                ("acct_superadmin", "Administrator", "superadmin", password_hash, 1, now, now),
            )
            conn.commit()

    # ------------------------------------------------------------------ institute
    def get_institute_name(self) -> str:
        """Return the display name of this installation's institute."""
        with self._connect() as conn:
            row = conn.execute("SELECT name FROM institute WHERE id = 1").fetchone()
        return row["name"] if row else ""

    def set_institute_name(self, name: str) -> None:
        """Rename this installation's institute."""
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO institute (id, name, updated_at) VALUES (1, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET name = excluded.name, "
                "updated_at = excluded.updated_at",
                (name, datetime.now(timezone.utc).isoformat()),
            )
            conn.commit()

    # ------------------------------------------------------------------ accounts
    @staticmethod
    def _account_from_row(row: sqlite3.Row) -> Account:
        return Account(
            id=row["id"],
            label=row["label"],
            role=row["role"],
            password_hash=row["password_hash"],
            active=bool(row["active"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            last_login_at=row["last_login_at"],
        )

    def add_account(self, account: Account) -> bool:
        """Insert an account. Returns ``False`` if the id already exists."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO account
                        (id, label, role, password_hash, active, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        account.id,
                        account.label,
                        account.role,
                        account.password_hash,
                        1 if account.active else 0,
                        account.created_at or now,
                        now,
                    ),
                )
                conn.commit()
                return True
            except sqlite3.IntegrityError:
                logger.warning("Account %s already exists.", account.id)
                return False

    def get_account(self, account_id: str) -> Optional[Account]:
        """Return one account by id, active or not."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM account WHERE id = ?", (account_id,)
            ).fetchone()
        return self._account_from_row(row) if row else None

    def list_accounts(self, active_only: bool = False) -> List[Account]:
        """Return accounts ordered by role rank then label."""
        query = "SELECT * FROM account"
        if active_only:
            query += " WHERE active = 1"
        query += (
            " ORDER BY CASE role WHEN 'superadmin' THEN 0 WHEN 'admin' THEN 1 "
            "ELSE 2 END, label COLLATE NOCASE"
        )
        with self._connect() as conn:
            rows = conn.execute(query).fetchall()
        return [self._account_from_row(row) for row in rows]

    def update_account(
        self,
        account_id: str,
        label: Optional[str] = None,
        role: Optional[str] = None,
        active: Optional[bool] = None,
    ) -> bool:
        """Update mutable account fields. Returns ``False`` if not found."""
        fields: List[str] = []
        params: List[Any] = []
        if label is not None:
            fields.append("label = ?")
            params.append(label)
        if role is not None:
            fields.append("role = ?")
            params.append(role)
        if active is not None:
            fields.append("active = ?")
            params.append(1 if active else 0)
        if not fields:
            return self.get_account(account_id) is not None

        fields.append("updated_at = ?")
        params.append(datetime.now(timezone.utc).isoformat())
        params.append(account_id)
        with self._connect() as conn:
            cursor = conn.execute(
                f"UPDATE account SET {', '.join(fields)} WHERE id = ?", params
            )
            conn.commit()
            return cursor.rowcount > 0

    def set_account_password(self, account_id: str, password_hash: str) -> bool:
        """Replace an account's password hash."""
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE account SET password_hash = ?, updated_at = ? WHERE id = ?",
                (password_hash, datetime.now(timezone.utc).isoformat(), account_id),
            )
            conn.commit()
            return cursor.rowcount > 0

    def delete_account(self, account_id: str) -> bool:
        """Delete an account and its sessions."""
        with self._connect() as conn:
            conn.execute("DELETE FROM session WHERE account_id = ?", (account_id,))
            cursor = conn.execute("DELETE FROM account WHERE id = ?", (account_id,))
            conn.commit()
            return cursor.rowcount > 0

    def touch_account_login(self, account_id: str) -> None:
        """Record a successful login timestamp."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE account SET last_login_at = ? WHERE id = ?",
                (datetime.now(timezone.utc).isoformat(), account_id),
            )
            conn.commit()

    def count_active_superadmins(self) -> int:
        """Count active superadmin accounts, for the last-superadmin guard."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM account WHERE role = 'superadmin' AND active = 1"
            ).fetchone()
        return int(row["n"]) if row else 0

    def get_primary_superadmin(self) -> Optional[Account]:
        """Return the highest-ranked active superadmin, if any."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM account WHERE role = 'superadmin' AND active = 1 "
                "ORDER BY created_at LIMIT 1"
            ).fetchone()
        return self._account_from_row(row) if row else None

    # ------------------------------------------------------------------ sessions
    def create_session(self, session: SessionRecord) -> None:
        """Persist a session row. ``token_hash`` is a SHA-256 digest."""
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO session "
                "(token_hash, account_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (
                    session.token_hash,
                    session.account_id,
                    session.created_at,
                    session.expires_at,
                ),
            )
            conn.commit()

    def get_session(self, token_hash: str) -> Optional[Dict[str, Any]]:
        """Return a session joined with its account, or ``None``."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT s.token_hash, s.account_id, s.created_at, s.expires_at,
                       a.label, a.role, a.active
                FROM session s
                JOIN account a ON a.id = s.account_id
                WHERE s.token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
        return dict(row) if row else None

    def delete_session(self, token_hash: str) -> None:
        """Delete one session."""
        with self._connect() as conn:
            conn.execute("DELETE FROM session WHERE token_hash = ?", (token_hash,))
            conn.commit()

    def delete_sessions_for_account(
        self, account_id: str, keep_token_hash: Optional[str] = None
    ) -> int:
        """Delete an account's sessions, optionally sparing one token."""
        with self._connect() as conn:
            if keep_token_hash:
                cursor = conn.execute(
                    "DELETE FROM session WHERE account_id = ? AND token_hash != ?",
                    (account_id, keep_token_hash),
                )
            else:
                cursor = conn.execute(
                    "DELETE FROM session WHERE account_id = ?", (account_id,)
                )
            conn.commit()
            return cursor.rowcount

    def purge_expired_sessions(self) -> int:
        """Delete expired sessions. Returns the number removed."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM session WHERE expires_at <= ?", (now,))
            conn.commit()
            return cursor.rowcount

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

    def list_audit(
        self,
        limit: int = 200,
        offset: int = 0,
        actor: Optional[str] = None,
        action: Optional[str] = None,
        exclude_action_prefix: Optional[str] = None,
    ) -> Tuple[List[Audit], int]:
        """Return audit rows newest first, plus the total number of matches.

        ``actor`` matches exactly, because it is an account label.
        ``action`` matches as a prefix, so ``account.`` selects every account
        change without the operator having to know the exact verb.
        ``exclude_action_prefix`` hides one family of actions, used to keep the
        runner's per-grant door rows out of the administrative view.
        """
        conditions: List[str] = []
        params: List[Any] = []
        if actor:
            conditions.append("actor = ?")
            params.append(actor)
        if action:
            conditions.append("action LIKE ?")
            params.append(f"{action}%")
        if exclude_action_prefix:
            conditions.append("action NOT LIKE ?")
            params.append(f"{exclude_action_prefix}%")
        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""

        with self._connect() as conn:
            cursor = conn.cursor()
            total = cursor.execute(
                f"SELECT COUNT(*) FROM audit{where}", params
            ).fetchone()[0]
            rows = cursor.execute(
                f"SELECT id, ts, actor, action FROM audit{where} "
                "ORDER BY id DESC LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()

        return [Audit(**dict(row)) for row in rows], int(total)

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
