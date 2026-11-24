"""Attendance service layer for FRS."""

from __future__ import annotations
import csv
import io
import sqlite3
from datetime import datetime
from typing import Dict, List, Optional
import logging
from frs.config import load_config
from frs.service.db import Database, Attendance

logger = logging.getLogger(__name__)


class AttendanceService:
    """Service for tracking and exporting attendance records."""

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db or Database()

    def mark_attendance(
        self,
        person_id: str,
        ts: Optional[str] = None,
        source: str = "camera",
    ) -> bool:
        """Record attendance once per person per day.

        ``first_in`` is set on the first sighting and never overwritten.
        ``last_seen`` and ``source`` are updated on every later sighting,
        regardless of which camera produced it.  The upsert is atomic so
        simultaneous cameras cannot create duplicate rows.

        Args:
            person_id: Enrolled person identifier.
            ts: Local timestamp (ISO-8601 or ``YYYY-MM-DD HH:MM:SS``).
            source: Camera identifier (or another source label).
        """
        now = datetime.now()
        ts_str = ts or now.isoformat()
        date_str = ts_str.split("T")[0] if "T" in ts_str else ts_str.split(" ")[0]

        with self.db._connect() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO attendance (person_id, date, first_in, last_seen, source)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(person_id, date) DO UPDATE SET
                    first_in = COALESCE(attendance.first_in, excluded.first_in),
                    last_seen = excluded.last_seen,
                    source = excluded.source
                """,
                (person_id, date_str, ts_str, ts_str, source),
            )
            conn.commit()
            return True

    def get_attendance(self, date: Optional[str] = None) -> List[Dict[str, str]]:
        """Retrieve attendance records optionally filtered by date (YYYY-MM-DD)."""
        camera_labels = {camera.id: camera.label for camera in load_config().cameras}
        with self.db._connect() as conn:
            cursor = conn.cursor()
            query = """
                SELECT a.id, a.person_id, p.name, a.date, a.first_in, a.last_seen, a.source
                FROM attendance a
                LEFT JOIN person p ON a.person_id = p.id
            """
            params = []
            if date:
                query += " WHERE a.date = ?"
                params.append(date)
            query += " ORDER BY a.date DESC, a.first_in DESC"

            cursor.execute(query, params)
            rows = cursor.fetchall()
            return [
                {
                    "id": str(r["id"]),
                    "person_id": r["person_id"],
                    "name": r["name"] or "Unknown",
                    "date": r["date"],
                    "first_in": r["first_in"] or "",
                    "last_seen": r["last_seen"] or "",
                    "source": r["source"] or "",
                    "source_label": camera_labels.get(r["source"] or "", r["source"] or ""),
                }
                for r in rows
            ]

    def export_csv(self, date: Optional[str] = None) -> str:
        """Export attendance records to CSV string."""
        records = self.get_attendance(date)
        output = io.StringIO()
        fieldnames = [
            "id",
            "person_id",
            "name",
            "date",
            "first_in",
            "last_seen",
            "source",
            "source_label",
        ]
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        for r in records:
            writer.writerow(r)
        return output.getvalue()

