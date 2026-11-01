"""Simulated door entry controller for FRS."""

# NOTE: Entry mode: failed or uncertain identification denies entry.
# The physical exit must NEVER depend on this software.
# Free egress must always be mechanically assured independently of software state.

from __future__ import annotations
import threading
import logging
from typing import Optional, Callable
from frs.config import load_config

logger = logging.getLogger(__name__)


class DoorController:
    """Controls simulated physical door unlock state."""

    def __init__(self, on_state_change: Optional[Callable[[str], None]] = None) -> None:
        self.cfg = load_config()
        self.is_open: bool = False
        self._lock = threading.Lock()
        self._timer: Optional[threading.Timer] = None
        self._on_state_change = on_state_change

    def unlock(self, duration_s: Optional[float] = None) -> None:
        """Simulate unlocking the door for a given duration in seconds."""
        duration = duration_s or float(self.cfg.operation.door_open_s)
        with self._lock:
            self.is_open = True
            logger.info("Door UNLOCKED (open for %.1fs).", duration)
            if self._on_state_change:
                self._on_state_change("open")
            if self._timer:
                self._timer.cancel()
            self._timer = threading.Timer(duration, self._lock_door)
            self._timer.daemon = True
            self._timer.start()

    def _lock_door(self) -> None:
        with self._lock:
            self.is_open = False
            logger.info("Door LOCKED.")
            if self._on_state_change:
                self._on_state_change("closed")

    @property
    def state(self) -> str:
        """Return 'open' or 'closed'."""
        with self._lock:
            return "open" if self.is_open else "closed"

