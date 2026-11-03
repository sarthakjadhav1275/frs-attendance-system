"""SQLite database initialization and management CLI for FRS."""

import argparse
import sqlite3
from pathlib import Path

DB_PATH = Path("data/frs.db")


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def initialize_db():
    conn = get_connection()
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

    conn.commit()
    conn.close()
    print("[OK] Database schema initialized successfully.")


def print_status():
    if not DB_PATH.exists():
        print(f"[STATUS] Database file '{DB_PATH}' does not exist.")
        return

    conn = get_connection()
    c = conn.cursor()

    c.execute("SELECT COUNT(*) FROM person")
    total_people = c.fetchone()[0]

    c.execute("SELECT COUNT(*) FROM embedding")
    total_embeddings = c.fetchone()[0]

    c.execute("SELECT COUNT(*) FROM attendance")
    total_attendance = c.fetchone()[0]

    c.execute("SELECT COUNT(*) FROM event")
    total_events = c.fetchone()[0]

    print("\n=== FRS Database Status (data/frs.db) ===")
    print(f"  People Registered : {total_people}")
    print(f"  Face Embeddings   : {total_embeddings}")
    print(f"  Attendance Records: {total_attendance}")
    print(f"  Event Logs        : {total_events}")
    print("=========================================\n")

    if total_people > 0:
        c.execute("""
            SELECT p.id, p.name, COUNT(e.id) AS samples
            FROM person p
            LEFT JOIN embedding e ON p.id = e.person_id
            GROUP BY p.id
        """)
        print("Enrolled Individuals:")
        for row in c.fetchall():
            print(f"  - [{row['id']}] {row['name']} : {row['samples']} face samples")
        print()

    conn.close()


def clear_embeddings(person_id: str | None = None):
    conn = get_connection()
    c = conn.cursor()
    if person_id:
        c.execute("DELETE FROM embedding WHERE person_id = ?", (person_id,))
        print(f"[OK] Cleared {c.rowcount} embedding(s) for person '{person_id}'.")
    else:
        c.execute("DELETE FROM embedding")
        print(f"[OK] Cleared ALL face embeddings ({c.rowcount} samples removed).")
    conn.commit()
    conn.close()


def clear_attendance():
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM attendance")
    print(f"[OK] Cleared {c.rowcount} attendance record(s).")
    conn.commit()
    conn.close()


def clear_events():
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM event")
    print(f"[OK] Cleared {c.rowcount} event log(s).")
    conn.commit()
    conn.close()


def reset_db():
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM embedding")
    c.execute("DELETE FROM attendance")
    c.execute("DELETE FROM event")
    c.execute("DELETE FROM audit")
    c.execute("DELETE FROM person")
    conn.commit()
    conn.close()
    print("[OK] Factory reset complete: all tables cleared.")


def main():
    parser = argparse.ArgumentParser(description="FRS Database Management Utility")
    parser.add_argument("--status", action="store_true", help="Display current database record counts")
    parser.add_argument("--init", action="store_true", help="Initialize database tables")
    parser.add_argument("--clear-embeddings", action="store_true", help="Delete face embeddings")
    parser.add_argument("--person", type=str, help="Specific person ID for embedding deletion")
    parser.add_argument("--clear-attendance", action="store_true", help="Delete all attendance records")
    parser.add_argument("--clear-events", action="store_true", help="Delete all event logs")
    parser.add_argument("--reset", action="store_true", help="Wipe all data from the database (factory reset)")

    args = parser.parse_args()

    # If no flags passed, default to init and status
    if not any([args.status, args.init, args.clear_embeddings, args.clear_attendance, args.clear_events, args.reset]):
        initialize_db()
        print_status()
        return

    if args.init:
        initialize_db()
    if args.clear_embeddings:
        clear_embeddings(args.person)
    if args.clear_attendance:
        clear_attendance()
    if args.clear_events:
        clear_events()
    if args.reset:
        reset_db()
    if args.status or args.clear_embeddings or args.clear_attendance or args.clear_events or args.reset:
        print_status()


if __name__ == "__main__":
    main()
