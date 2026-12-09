"""Full-frame attendance evidence storage.

Evidence frames are opt-in because a full camera frame captures every person in
view, including bystanders who have not consented.  Two independent switches
exist:

* ``evidence.enabled`` stores one frame per **allow** decision.
* ``evidence.denied_enabled`` stores the best frame seen for a **denied** or
  **unknown** track.  It is separate and off by default because those faces were
  never identified, which is a higher privacy risk.

Files live under ``evidence.dir`` in one folder per UTC date and are deleted
after ``evidence.retention_days``.
"""

from __future__ import annotations

import logging
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from frs.config import EvidenceConfig

logger = logging.getLogger(__name__)

_SAFE = re.compile(r"[^A-Za-z0-9_-]")
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _slug(value: str) -> str:
    """Reduce an identifier to filename-safe characters."""
    cleaned = _SAFE.sub("_", str(value))
    return cleaned[:64] or "unknown"


class EvidenceStore:
    """Write, resolve and expire full-frame evidence images."""

    def __init__(self, cfg: EvidenceConfig, root: Optional[Path | str] = None) -> None:
        self.cfg = cfg
        self.root = Path(root if root is not None else cfg.dir).resolve()

    @property
    def enabled(self) -> bool:
        """Whether allow-decision evidence capture is switched on."""
        return bool(self.cfg.enabled)

    @property
    def denied_enabled(self) -> bool:
        """Whether denied/unknown best-frame capture is switched on."""
        return bool(self.cfg.denied_enabled)

    def save(
        self,
        frame: Optional[np.ndarray],
        camera_id: str,
        person_id: str,
        now: Optional[datetime] = None,
    ) -> Optional[str]:
        """Write one allow-decision frame and return its relative path."""
        if not self.enabled or frame is None:
            return None
        return self._write(frame, camera_id, person_id, now)

    def save_denied(
        self,
        frame: Optional[np.ndarray],
        camera_id: str,
        decision: str,
        track_id: int,
        now: Optional[datetime] = None,
    ) -> Optional[str]:
        """Write the best denied/unknown frame for one track.

        Returns ``None`` when denied capture is disabled or the frame is
        missing.  The filename records the decision and track, not a person,
        because no identity was established.
        """
        if not self.denied_enabled or frame is None:
            return None
        return self._write(frame, camera_id, f"{decision}-t{track_id}", now)

    def _write(
        self,
        frame: np.ndarray,
        camera_id: str,
        subject: str,
        now: Optional[datetime] = None,
    ) -> Optional[str]:
        """Encode one JPEG under the current UTC day and return its path."""
        stamp = now or datetime.now(timezone.utc)
        day = stamp.strftime("%Y-%m-%d")
        name = (
            f"{_slug(camera_id)}_{_slug(subject)}_"
            f"{stamp.strftime('%H%M%S_%f')}.jpg"
        )
        directory = self.root / day
        try:
            directory.mkdir(parents=True, exist_ok=True)
            ok, buf = cv2.imencode(
                ".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, int(self.cfg.jpeg_quality)]
            )
            if not ok:
                logger.error("Could not encode evidence frame for %s", subject)
                return None
            (directory / name).write_bytes(buf.tobytes())
        except OSError as exc:
            logger.error("Could not write evidence frame: %s", exc)
            return None
        return f"{day}/{name}"

    def resolve(self, relative_path: Optional[str]) -> Optional[Path]:
        """Return the file for ``relative_path``, or ``None`` if unsafe/missing.

        The resolved path must stay inside ``root``; traversal attempts and
        absolute paths are rejected.
        """
        if not relative_path:
            return None
        candidate = (self.root / relative_path).resolve()
        try:
            if not candidate.is_relative_to(self.root):
                return None
        except ValueError:
            return None
        return candidate if candidate.is_file() else None

    def purge_expired(self, now: Optional[datetime] = None) -> int:
        """Delete date folders older than ``retention_days``. Returns file count."""
        days = int(self.cfg.retention_days)
        if days <= 0 or not self.root.exists():
            return 0

        today = (now or datetime.now(timezone.utc)).date()
        cutoff = today - timedelta(days=days)
        removed = 0

        for entry in self.root.iterdir():
            if not entry.is_dir() or not _DAY.match(entry.name):
                continue
            try:
                folder_date = datetime.strptime(entry.name, "%Y-%m-%d").date()
            except ValueError:
                continue
            if folder_date >= cutoff:
                continue
            removed += sum(1 for _ in entry.iterdir())
            shutil.rmtree(entry, ignore_errors=True)

        if removed:
            logger.info("Purged %s evidence file(s) older than %s days", removed, days)
        return removed
