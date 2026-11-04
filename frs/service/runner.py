"""Runner thread for FRS pipeline."""

from __future__ import annotations
import threading
import time
import queue
from datetime import datetime
import cv2
import numpy as np
from frs.config import load_config
from frs.core.detect import Detector, Face
from frs.core.embed import Embedder
from frs.core.liveness import LivenessEngine
from frs.core.tracker import Tracker
from frs.core.quality import assess
from frs.core.decision import DecisionEngine, DecisionType
from frs.core.match import Gallery
from frs.service.db import Database, Event, Audit
from frs.service.door import DoorController
from frs.service.attendance import AttendanceService
from typing import List, Optional, Dict, Any
import logging

logger = logging.getLogger(__name__)


class Runner:
    """Runner thread for the FRS pipeline."""

    def __init__(self, start_camera: bool = True) -> None:
        self.cap: Optional[cv2.VideoCapture] = None
        self.detector = None
        self.embedder = None
        self.running = False
        self._cam_lock = threading.Lock()
        self._frame_lock = threading.Lock()
        self._latest_frame: Optional[np.ndarray] = None
        self._latest_raw_frame: Optional[np.ndarray] = None
        self._event_queues: List[queue.Queue] = []
        self._queues_lock = threading.Lock()
        self._camera_active = False

        self.cfg = load_config()
        self.db = Database()
        self.attendance_service = AttendanceService(self.db)
        self.door = DoorController(on_state_change=self._on_door_state_change)
        self.detector = Detector()
        self.embedder = Embedder()
        self.liveness_engine = LivenessEngine()
        self.tracker = Tracker()
        self.gallery = Gallery()
        self.load_gallery_from_db()
        self.decision_engine = DecisionEngine(self.gallery)

        self._initialize_camera()
        if start_camera:
            self.start_camera()

    def start_camera(self) -> bool:
        """Open and start the camera feed."""
        with self._cam_lock:
            if self.cap is not None and self.cap.isOpened():
                return True
        self._initialize_camera()
        with self._cam_lock:
            active = self.cap is not None and self.cap.isOpened()
        if active:
            logger.info("Camera activated by user switch.")
        return active

    def stop_camera(self) -> None:
        """Release camera hardware resources into standby mode."""
        with self._cam_lock:
            if hasattr(self, "cap") and self.cap is not None:
                try:
                    if self.cap.isOpened():
                        self.cap.release()
                except Exception:
                    pass
                self.cap = None
        with self._frame_lock:
            self._latest_frame = None
            self._latest_raw_frame = None
        logger.info("Camera released into standby mode.")

    def is_camera_active(self) -> bool:
        """Check if camera device is opened and streaming."""
        with self._cam_lock:
            return hasattr(self, "cap") and self.cap is not None and self.cap.isOpened()

    def load_gallery_from_db(self) -> None:
        """Load all enrolled embeddings from SQLite into the in-memory gallery."""
        try:
            with self.db._connect() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT person_id, vector FROM embedding")
                count = 0
                for row in cursor.fetchall():
                    vector = np.frombuffer(row["vector"], dtype=np.float32)
                    self.gallery.add(row["person_id"], vector)
                    count += 1
                logger.info("Loaded %d embeddings into gallery from database.", count)
        except Exception as exc:
            logger.warning("Failed to load gallery from database: %s", exc)

    def subscribe_events(self) -> queue.Queue:
        """Subscribe to live pipeline events."""
        q: queue.Queue = queue.Queue(maxsize=100)
        with self._queues_lock:
            self._event_queues.append(q)
        return q

    def unsubscribe_events(self, q: queue.Queue) -> None:
        """Unsubscribe from live pipeline events."""
        with self._queues_lock:
            if q in self._event_queues:
                self._event_queues.remove(q)

    def publish_event(self, event_data: Dict[str, Any]) -> None:
        """Publish an event to all subscriber queues."""
        with self._queues_lock:
            for q in list(self._event_queues):
                try:
                    q.put_nowait(event_data)
                except queue.Full:
                    try:
                        q.get_nowait()
                        q.put_nowait(event_data)
                    except Exception:
                        pass

    def _on_door_state_change(self, state: str) -> None:
        self.publish_event({"type": "door", "state": state})

    def _initialize_camera(self) -> None:
        """Initialize the camera."""
        with self._cam_lock:
            try:
                import platform
                cam_idx = self.cfg.camera.index
                if isinstance(cam_idx, str) and cam_idx.isdigit():
                    cam_idx = int(cam_idx)

                # DirectShow can throw unhandled C++ SEH on some Windows devices, so catch specifically
                if platform.system() == "Windows":
                    try:
                        self.cap = cv2.VideoCapture(cam_idx, cv2.CAP_DSHOW)
                    except Exception:
                        self.cap = None

                if self.cap is None or not self.cap.isOpened():
                    try:
                        self.cap = cv2.VideoCapture(cam_idx)
                    except Exception:
                        self.cap = None

                if self.cap is not None and self.cap.isOpened():
                    self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.cfg.camera.width)
                    self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.cfg.camera.height)
                    try:
                        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                    except Exception:
                        pass
                    logger.info("Camera initialized on index %s.", cam_idx)
                else:
                    logger.warning("Camera index %s could not be opened.", cam_idx)
            except Exception as exc:
                logger.error("Error opening camera: %s", exc)
                self.cap = None

    def switch_camera(self, new_index: int | str) -> bool:
        """Switch camera index and reconnect if currently active."""
        if isinstance(new_index, str) and new_index.isdigit():
            new_index = int(new_index)
        was_active = self.is_camera_active()
        self.stop_camera()
        self.cfg.camera.index = new_index
        if was_active:
            return self.start_camera()
        return True

    def get_available_cameras(self) -> list[dict[str, Any]]:
        """Detect available camera devices safely without probing unattached indices."""
        if hasattr(self, "_cached_cameras") and self._cached_cameras:
            return self._cached_cameras

        active_idx = self.cfg.camera.index
        if isinstance(active_idx, str) and active_idx.isdigit():
            active_idx = int(active_idx)

        # Primary default camera 0
        devices = [
            {"index": 0, "label": "Camera 0 (Default)"}
        ]
        # Include configured active index if different from 0
        if active_idx != 0:
            devices.append({"index": active_idx, "label": f"Camera {active_idx}"})

        self._cached_cameras = devices
        return devices

    def update_config(self, new_cfg) -> None:
        """Hot-reload configuration for decision engine and runner."""
        self.cfg = new_cfg
        if hasattr(self, "decision_engine") and self.decision_engine is not None:
            self.decision_engine.cfg = new_cfg
        logger.info(
            "Runner config updated: tau_attendance=%.3f tau_entry=%.3f margin_delta=%.3f cam_index=%s",
            new_cfg.thresholds.tau_attendance,
            new_cfg.thresholds.tau_entry,
            new_cfg.thresholds.margin_delta,
            new_cfg.camera.index,
        )

    def get_latest_frame(self) -> Optional[np.ndarray]:
        """Get the latest processed frame."""
        with self._frame_lock:
            return self._latest_frame.copy() if self._latest_frame is not None else None

    def get_latest_raw_frame(self) -> Optional[np.ndarray]:
        """Get the latest unannotated raw camera frame."""
        with self._frame_lock:
            return self._latest_raw_frame.copy() if self._latest_raw_frame is not None else None

    def _process_frame(self, frame: np.ndarray) -> None:
        """Process a single frame through the pipeline and annotate."""
        annotated = frame.copy()
        faces = self.detector.detect(frame)
        active_tracks = self.tracker.update(faces)
        active_ids = [t.track_id for t in active_tracks]
        self.decision_engine.cleanup(active_ids)
        if hasattr(self, "liveness_engine") and self.liveness_engine:
            self.liveness_engine.cleanup(active_ids)

        for track in active_tracks:
            face = track.face
            if face is None:
                continue

            quality_report = assess(frame, face)
            if not quality_report.passed:
                x1, y1, x2, y2 = [int(v) for v in track.bbox]
                cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 255, 255), 2)
                q_hint = quality_report.hint or "align face"
                cv2.putText(annotated, f"Align: {q_hint}", (x1, max(y1 - 10, 20)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 2)
                continue

            liveness_result = self.liveness_engine.assess(track.track_id, face, frame)
            decision = self.decision_engine.process(
                track.track_id,
                face,
                quality_report,
                liveness_result.passive_score,
                frame,
                self.embedder.embed,
            )

            # Determine decision string and handle enum vs string
            dec_str = decision.decision.value if hasattr(decision.decision, "value") else str(decision.decision)
            person_name = decision.person_id or "Unknown"

            # Draw bounding box and label
            x1, y1, x2, y2 = [int(v) for v in track.bbox]
            is_allow = dec_str == "allow" or (dec_str == "cooldown" and decision.person_id is not None)
            is_deny = dec_str == "deny"
            is_unknown = dec_str == "unknown"

            if is_allow:
                color = (0, 255, 0)       # Green
                display_status = "VERIFIED"
            elif is_deny:
                color = (0, 0, 255)       # Red
                display_status = "DENIED"
            elif is_unknown:
                color = (0, 165, 255)     # Amber/Orange
                display_status = "UNKNOWN"
            else:
                color = (0, 255, 255)     # Yellow
                display_status = dec_str.upper()

            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
            q_status = "pass" if quality_report.passed else "fail"
            score_info = f" sc:{decision.score:.2f}" if decision.score is not None else ""
            label = f"{person_name} [{display_status}]{score_info} q:{q_status} liv:{liveness_result.passive_score:.2f}"
            cv2.putText(annotated, label, (x1, max(y1 - 10, 20)), cv2.FONT_HERSHEY_SIMPLEX, 0.48, color, 2)

            # Persist key decisions: ONLY on the exact allow frame (not every cooldown frame)
            if dec_str == "allow" and decision.person_id:
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                event = Event(
                    id=None,
                    ts=now_str,
                    mode=self.cfg.storage.mode,
                    person_id=decision.person_id,
                    decision="allow",
                    score=decision.score,
                    margin=decision.margin,
                    liveness=liveness_result.passive_score,
                    snapshot_path=None,
                )
                self.db.log_event(event)

                # Publish live decision event
                self.publish_event({
                    "type": "decision",
                    "ts": now_str,
                    "mode": self.cfg.storage.mode,
                    "person": person_name,
                    "decision": "allow",
                    "score": float(decision.score) if decision.score is not None else 0.0,
                    "margin": float(decision.margin) if decision.margin is not None else 0.0,
                    "liveness": float(liveness_result.passive_score) if liveness_result.passive_score is not None else 0.0,
                })

                # Handle ALLOW actions
                if self.cfg.storage.mode == "entry":
                    self.door.unlock()
                elif self.cfg.storage.mode == "attendance":
                    self.attendance_service.mark_attendance(decision.person_id, now_str)

                audit = Audit(
                    id=None,
                    ts=now_str,
                    actor="system",
                    action=f"allow_access_{decision.person_id}",
                )
                self.db.log_audit(audit)
            elif dec_str in ("deny", "unknown"):
                last_logged = getattr(track, "_last_logged_time", 0.0)
                now_t = time.time()
                if now_t - last_logged >= 3.0:
                    setattr(track, "_last_logged_time", now_t)
                    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    event = Event(
                        id=None,
                        ts=now_str,
                        mode=self.cfg.storage.mode,
                        person_id=None,
                        decision=dec_str,
                        score=decision.score,
                        margin=decision.margin,
                        liveness=liveness_result.passive_score,
                        snapshot_path=None,
                    )
                    self.db.log_event(event)
                    self.publish_event({
                        "type": "decision",
                        "ts": now_str,
                        "mode": self.cfg.storage.mode,
                        "person": None,
                        "decision": dec_str,
                        "score": float(decision.score) if decision.score is not None else 0.0,
                        "margin": float(decision.margin) if decision.margin is not None else 0.0,
                        "liveness": float(liveness_result.passive_score) if liveness_result.passive_score is not None else 0.0,
                    })

        with self._frame_lock:
            self._latest_raw_frame = frame.copy()
            self._latest_frame = annotated

    def run(self) -> None:
        """Run the pipeline in a separate thread."""
        self.running = True
        logger.info("Runner thread started.")

        fps_target = max(1.0, min(float(self.cfg.camera.fps), 30.0))
        fps_delay = 1.0 / fps_target
        consecutive_failures = 0

        while self.running:
            frame = None
            with self._cam_lock:
                if self.cap is not None and self.cap.isOpened():
                    try:
                        ok, f = self.cap.read()
                        if ok and f is not None:
                            frame = f
                            consecutive_failures = 0
                        else:
                            consecutive_failures += 1
                    except Exception as exc:
                        logger.warning("Error reading from camera: %s", exc)
                        consecutive_failures += 1

            if consecutive_failures >= 30 and self.running:
                logger.warning("Camera read stalled (%d consecutive failures). Attempting auto-reconnect...", consecutive_failures)
                consecutive_failures = 0
                try:
                    self._initialize_camera()
                except Exception as rec_err:
                    logger.error("Auto-recovery reconnect failed: %s", rec_err)

            if frame is None:
                time.sleep(0.05)
                continue

            try:
                self._process_frame(frame)
            except Exception as exc:
                logger.error("Error processing frame: %s", exc)

            time.sleep(fps_delay)

    def stop(self) -> None:
        """Stop the runner thread."""
        self.running = False
        with self._cam_lock:
            if hasattr(self, "cap") and self.cap is not None:
                try:
                    if self.cap.isOpened():
                        self.cap.release()
                except Exception:
                    pass
                self.cap = None
        logger.info("Runner thread stopped.")

    def __del__(self) -> None:
        """Cleanup resources."""
        self.stop()
        if hasattr(self, "detector") and self.detector is not None:
            try:
                self.detector.close()
            except Exception:
                pass
        if hasattr(self, "embedder") and self.embedder is not None:
            try:
                self.embedder.close()
            except Exception:
                pass
