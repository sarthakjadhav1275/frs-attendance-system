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

    def __init__(self, start_camera: Optional[bool] = None) -> None:
        self.cap: Optional[cv2.VideoCapture] = None
        self.detector = None
        self.embedder = None
        self.running = False
        self._frame_lock = threading.Lock()
        self._latest_frame: Optional[np.ndarray] = None
        self._event_queues: List[queue.Queue] = []
        self._queues_lock = threading.Lock()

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

        should_start = getattr(self.cfg.camera, "auto_start", False) if start_camera is None else start_camera
        if should_start:
            self._initialize_camera()

    def start_camera(self) -> bool:
        """Open and start the camera feed."""
        if self.cap is not None and self.cap.isOpened():
            return True
        self._initialize_camera()
        active = self.cap is not None and self.cap.isOpened()
        if active:
            logger.info("Camera activated by user switch.")
        return active

    def stop_camera(self) -> None:
        """Release camera hardware resources into standby mode."""
        if hasattr(self, "cap") and self.cap is not None:
            try:
                if self.cap.isOpened():
                    self.cap.release()
            except Exception:
                pass
            self.cap = None
        with self._frame_lock:
            self._latest_frame = None
        logger.info("Camera released into standby mode.")

    def is_camera_active(self) -> bool:
        """Check if camera device is opened and streaming."""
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
        try:
            self.cap = cv2.VideoCapture(self.cfg.camera.index)
            if self.cap.isOpened():
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.cfg.camera.width)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.cfg.camera.height)
                logger.info("Camera initialized on index %d.", self.cfg.camera.index)
            else:
                logger.warning("Camera index %d could not be opened.", self.cfg.camera.index)
        except Exception as exc:
            logger.error("Error opening camera: %s", exc)
            self.cap = None

    def get_latest_frame(self) -> Optional[np.ndarray]:
        """Get the latest processed frame."""
        with self._frame_lock:
            return self._latest_frame.copy() if self._latest_frame is not None else None

    def _process_frame(self, frame: np.ndarray) -> None:
        """Process a single frame through the pipeline and annotate."""
        annotated = frame.copy()
        faces = self.detector.detect(frame)
        tracks = self.tracker.update(faces)

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Map tracks to faces
        for track in tracks:
            # Find closest face matching bbox
            matched_face: Optional[Face] = None
            best_iou = 0.0
            for f in faces:
                from frs.core.tracker import _iou
                score = _iou(track.bbox, f.bbox)
                if score > best_iou:
                    best_iou = score
                    matched_face = f

            face = matched_face or (faces[0] if faces else None)
            if not face:
                continue

            quality_report = assess(frame, face)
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
            color = (0, 255, 0) if dec_str == "allow" else ((0, 0, 255) if dec_str == "deny" else (0, 255, 255))
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
            q_status = "pass" if quality_report.passed else "fail"
            label = f"{person_name} [{dec_str}] q:{q_status} liv:{liveness_result.passive_score:.2f}"
            cv2.putText(annotated, label, (x1, max(y1 - 10, 20)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

            event = Event(
                id=None,
                ts=now_str,
                mode=self.cfg.storage.mode,
                person_id=decision.person_id if decision.person_id else None,
                decision=dec_str,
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
                "person": person_name if decision.person_id else None,
                "decision": dec_str,
                "score": float(decision.score) if decision.score is not None else 0.0,
                "margin": float(decision.margin) if decision.margin is not None else 0.0,
                "liveness": float(liveness_result.passive_score) if liveness_result.passive_score is not None else 0.0,
            })

            # Handle ALLOW actions
            if dec_str == "allow" and decision.person_id:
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

        with self._frame_lock:
            self._latest_frame = annotated

    def run(self) -> None:
        """Run the pipeline in a separate thread."""
        self.running = True
        logger.info("Runner thread started.")

        fps_delay = 1.0 / max(float(self.cfg.camera.fps), 1.0)
        while self.running:
            if not self.cap or not self.cap.isOpened():
                time.sleep(1.0)
                continue

            ok, frame = self.cap.read()
            if not ok:
                time.sleep(0.5)
                continue

            try:
                self._process_frame(frame)
            except Exception as exc:
                logger.error("Error processing frame: %s", exc)

            time.sleep(fps_delay)

    def stop(self) -> None:
        """Stop the runner thread."""
        self.running = False
        if hasattr(self, "cap") and self.cap is not None:
            try:
                if self.cap.isOpened():
                    self.cap.release()
            except Exception:
                pass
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
