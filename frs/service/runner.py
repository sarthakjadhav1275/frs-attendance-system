"""Multi-camera runner for the FRS pipeline.

Architecture
------------
:class:`Runner` owns the shared, expensive resources: one SCRFD detector, one
ArcFace embedder, the in-memory gallery, SQLite, attendance and the simulated
door.  Every configured camera gets a :class:`CameraWorker` with its own
capture device, tracker, liveness engine and decision engine.

Workers share one re-entrant inference lock, so ONNX sessions are never called
concurrently.  The pretrained ``buffalo_l`` weights and the decision
thresholds are unchanged; simultaneous feeds simply share the same GPU/CPU.

Privacy: a camera is only opened when it is explicitly started (or when its
``auto_start`` flag is set).  The browser never touches camera hardware.
"""

from __future__ import annotations

import contextlib
import logging
import platform
import queue
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import cv2
import numpy as np

from frs.config import CameraSourceConfig, Config, load_config
from frs.core.decision import Decision, DecisionEngine
from frs.core.detect import Detector
from frs.core.embed import Embedder
from frs.core.liveness import LivenessEngine, LivenessResult
from frs.core.match import Gallery
from frs.core.quality import QualityReport, assess, is_noise_frame
from frs.core.tracker import Track, Tracker
from frs.service.attendance import AttendanceService
from frs.service.db import Audit, Database, Event
from frs.service.door import DoorController
from frs.service.evidence import EvidenceStore

logger = logging.getLogger(__name__)


def _resolve_index(index: int | str) -> int | str:
    """Convert numeric device strings to ints; keep RTSP/HTTP URLs untouched."""
    if isinstance(index, str) and index.isdigit():
        return int(index)
    return index


# Opening or releasing two Windows capture devices at the same time makes the
# MSMF backend hand back frames from the wrong device or uninitialised noise,
# even though ``read()`` keeps returning success.  Observed when both cameras
# were powered on within a few milliseconds.  Device handovers are therefore
# serialised process-wide; reading frames stays concurrent.
_DEVICE_OPEN_LOCK = threading.Lock()


@contextlib.contextmanager
def _silent_cv2_probe():
    """Mute OpenCV's C++ log while probing a device, then restore it.

    Opening a missing or busy device makes OpenCV write straight to stderr
    (``Camera index out of range``) on every attempt.  That output never passes
    through Python's ``logging`` module, so it cannot be filtered with a logger
    level.  The previous level is restored afterwards, leaving genuine OpenCV
    diagnostics elsewhere untouched.
    """
    log_api = getattr(getattr(cv2, "utils", None), "logging", None)
    if log_api is None:
        yield
        return
    try:
        previous = log_api.getLogLevel()
        log_api.setLogLevel(log_api.LOG_LEVEL_SILENT)
    except Exception:
        yield
        return
    try:
        yield
    finally:
        try:
            log_api.setLogLevel(previous)
        except Exception:
            pass


class CameraWorker:
    """One camera feed processed through the shared FRS models.

    The worker thread lives for the lifetime of the runner.  ``start()`` and
    ``stop()`` only toggle the desired state; hardware is opened and released
    by the worker thread itself, which keeps capture calls off the API thread.
    """

    # Shown per camera in the UI while the device returns corrupt frames.
    NOISE_ERROR = "Corrupt frame (sensor noise); reconnecting"

    def __init__(self, manager: "Runner", camera: CameraSourceConfig) -> None:
        self.manager = manager
        self.camera = camera

        # Per-camera state.  Track IDs are local to this camera, so the
        # tracker, liveness and decision engines must not be shared.
        self.tracker = Tracker()
        self.liveness_engine = LivenessEngine()
        self.decision_engine = DecisionEngine(manager.gallery, fps=camera.fps)
        self._last_deny_log: Dict[int, float] = {}
        # Best (sharpest, largest, most frontal) full frame seen for each track
        # while it is denied/unknown.  Written when its next event is logged.
        self._best_deny_frames: Dict[int, tuple[tuple, np.ndarray]] = {}

        self.cap: Optional[cv2.VideoCapture] = None
        self._cap_lock = threading.Lock()
        self._frame_lock = threading.Lock()
        self._latest_frame: Optional[np.ndarray] = None
        self._latest_raw_frame: Optional[np.ndarray] = None
        self._last_frame_ts: float = 0.0
        self._active_tracks: int = 0
        self._last_error: str = ""

        self._desired = False
        self._shutdown = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._consecutive_failures = 0
        self._open_failures = 0
        self._stall_logged = False

    # ------------------------------------------------------------------ state
    @property
    def id(self) -> str:
        """Stable camera identifier used by the API and database."""
        return self.camera.id

    @property
    def is_entry(self) -> bool:
        """True if this camera may release the simulated turnstile."""
        return self.camera.entry

    def start(self) -> None:
        """Request this camera to power on."""
        self._desired = True
        self._ensure_thread()

    def stop(self) -> None:
        """Request this camera to enter standby and release its device."""
        self._desired = False
        self._release_capture()

    def shutdown(self) -> None:
        """Stop the camera and terminate its worker thread."""
        self._desired = False
        self._shutdown.set()
        self._release_capture()
        thread = self._thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=2.0)

    def is_active(self) -> bool:
        """True when the capture device is open and streaming."""
        with self._cap_lock:
            return self.cap is not None and self.cap.isOpened()

    def apply_config(self, cfg: Config) -> None:
        """Propagate a hot-reloaded configuration to this camera."""
        self.decision_engine.cfg = cfg
        self.liveness_engine.cfg = cfg
        for camera in cfg.cameras:
            if camera.id != self.camera.id:
                continue
            if camera.index != self.camera.index:
                # The device changed; release so the worker reopens it.
                self._release_capture()
            self.camera = camera
            break
        self.decision_engine.fps = max(1.0, float(self.camera.fps))

    def status(self) -> Dict[str, Any]:
        """Return a JSON-safe status snapshot for the API/UI."""
        with self._frame_lock:
            has_frame = self._latest_frame is not None
            last_frame_ts = self._last_frame_ts
        return {
            "id": self.camera.id,
            "label": self.camera.label,
            "index": self.camera.index,
            "entry": bool(self.camera.entry),
            "auto_start": bool(self.camera.auto_start),
            "active": self.is_active(),
            "fps": self.camera.fps,
            "width": self.camera.width,
            "height": self.camera.height,
            "faces": self._active_tracks,
            "has_frame": has_frame,
            "last_frame_ts": last_frame_ts,
            "last_error": self._last_error,
        }

    # ------------------------------------------------------------------ frames
    def get_frame(self, raw: bool = False) -> Optional[np.ndarray]:
        """Return a copy of the latest annotated (or raw) frame."""
        with self._frame_lock:
            frame = self._latest_raw_frame if raw else self._latest_frame
            return frame.copy() if frame is not None else None

    def _store_frames(self, raw: np.ndarray, annotated: np.ndarray) -> None:
        with self._frame_lock:
            self._latest_raw_frame = raw.copy()
            self._latest_frame = annotated
            self._last_frame_ts = time.time()

    # ----------------------------------------------------------------- capture
    def _ensure_thread(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(
            target=self._loop,
            name=f"frs-{self.camera.id}",
            daemon=True,
        )
        self._thread.start()

    def _open_capture(self) -> bool:
        """Open the configured device or URL.  Returns True on success."""
        index = _resolve_index(self.camera.index)
        cap: Optional[cv2.VideoCapture] = None

        try:
            with _DEVICE_OPEN_LOCK, _silent_cv2_probe():
                if platform.system() == "Windows" and isinstance(index, int):
                    # This build of FFMPEG has no libavdevice, so it can never
                    # open a Windows device index; it only writes a warning on
                    # every attempt. Try the two Windows backends and stop.
                    for backend in (cv2.CAP_DSHOW, cv2.CAP_MSMF):
                        try:
                            cap = cv2.VideoCapture(index, backend)
                        except Exception:
                            cap = None
                        if cap is not None and cap.isOpened():
                            break
                        if cap is not None:
                            cap.release()
                        cap = None
                else:
                    cap = cv2.VideoCapture(index)
        except Exception as exc:
            self._last_error = f"Could not open camera source {self.camera.index!r}: {exc}"
            cap = None

        if cap is None or not cap.isOpened():
            if cap is not None:
                cap.release()
            if not self._last_error:
                self._last_error = f"Could not open camera source {self.camera.index!r}"
            # A missing or busy device is not exotic (no second webcam, phone
            # holding the camera). Log it once, then keep the retries quiet so a
            # standby camera cannot flood the console every camera_retry_s.
            self._open_failures += 1
            if self._open_failures == 1:
                logger.warning("Camera %s: %s", self.camera.id, self._last_error)
            else:
                logger.debug(
                    "Camera %s reopen attempt %s failed.",
                    self.camera.id,
                    self._open_failures,
                )
            return False

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.camera.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.camera.height)
        try:
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:
            pass

        with self._cap_lock:
            old = self.cap
            self.cap = cap
        if old is not None:
            try:
                with _DEVICE_OPEN_LOCK:
                    old.release()
            except Exception:
                pass
        self._last_error = ""
        self._open_failures = 0
        logger.info(
            "Camera %s (%s) opened on index %s.",
            self.camera.id,
            self.camera.label,
            index,
        )
        return True

    def _release_capture(self) -> None:
        with self._cap_lock:
            cap = self.cap
            self.cap = None
        if cap is not None:
            try:
                with _DEVICE_OPEN_LOCK:
                    if cap.isOpened():
                        cap.release()
            except Exception:
                pass
        # Drop the last frame and its counters, so a camera in standby reports
        # active=False, has_frame=False, faces=0 instead of stale numbers from
        # the previous session.
        with self._frame_lock:
            self._latest_frame = None
            self._latest_raw_frame = None
            self._last_frame_ts = 0.0
        self._active_tracks = 0
        self._open_failures = 0

    def _read_frame(self) -> Optional[np.ndarray]:
        with self._cap_lock:
            cap = self.cap
            if cap is None or not cap.isOpened():
                return None
            try:
                ok, frame = cap.read()
            except Exception as exc:
                logger.warning("Camera %s read failed: %s", self.camera.id, exc)
                return None
        if not ok or frame is None:
            return None
        # A re-enumerated or stale device can return uninitialised noise while
        # still reporting a successful read.  Treat it as a failed read so the
        # loop releases the handle and reopens instead of running the detector
        # on garbage.
        threshold = float(self.manager.cfg.operation.noise_frame_threshold)
        if threshold > 0 and is_noise_frame(frame, threshold):
            self._last_error = self.NOISE_ERROR
            return None
        # The device recovered without a reopen: drop the stale warning so the
        # UI does not keep saying "reconnecting" on a healthy feed.
        if self._last_error == self.NOISE_ERROR:
            self._last_error = ""
        return frame

    # ------------------------------------------------------------------- loop
    def _loop(self) -> None:
        fps_target = max(1.0, min(float(self.camera.fps), 30.0))
        frame_delay = 1.0 / fps_target
        retry_delay = max(0.1, float(self.manager.cfg.operation.camera_retry_s))
        stall_limit = max(1, int(fps_target))

        while not self._shutdown.is_set():
            if not self._desired:
                self._release_capture()
                time.sleep(0.1)
                continue

            if not self.is_active() and not self._open_capture():
                # Exponential backoff capped at 30 s: a device that is not
                # plugged in must not cost a retry every camera_retry_s forever.
                backoff = retry_delay * (2 ** min(max(self._open_failures - 1, 0), 4))
                time.sleep(min(backoff, 30.0))
                continue

            frame = self._read_frame()
            if frame is None:
                self._consecutive_failures += 1
                if self._consecutive_failures >= stall_limit:
                    if not self._stall_logged:
                        logger.warning(
                            "Camera %s read stalled; reconnecting.", self.camera.id
                        )
                        self._stall_logged = True
                    else:
                        logger.debug(
                            "Camera %s still has no usable frames; reconnecting.",
                            self.camera.id,
                        )
                    self._consecutive_failures = 0
                    self._release_capture()
                time.sleep(0.05)
                continue

            self._consecutive_failures = 0
            self._stall_logged = False
            try:
                self._process_frame(frame)
            except Exception:
                logger.exception("Camera %s failed to process a frame.", self.camera.id)
            time.sleep(frame_delay)

        self._release_capture()

    # -------------------------------------------------------------- inference
    def _cleanup_track_state(self, active_ids: List[int]) -> None:
        for track_id in list(self._last_deny_log.keys()):
            if track_id not in active_ids:
                del self._last_deny_log[track_id]
        for track_id in list(self._best_deny_frames.keys()):
            if track_id not in active_ids:
                del self._best_deny_frames[track_id]

    @staticmethod
    def _deny_frame_rank(quality: QualityReport) -> tuple:
        """Ordering key for the best denied frame: prefer a passed, large, sharp,
        frontal face.  Compared with ``>``, so every component points the same
        way."""
        return (
            int(quality.passed),
            int(quality.face_size_px),
            float(quality.blur_score),
            -abs(float(quality.yaw_deg)),
            -abs(float(quality.pitch_deg)),
        )

    def _remember_deny_frame(
        self, track_id: int, frame: np.ndarray, quality: QualityReport
    ) -> None:
        """Keep the best denied frame for a track, bounded by config."""
        store = self.manager.evidence
        if not store.denied_enabled:
            return

        rank = self._deny_frame_rank(quality)
        current = self._best_deny_frames.get(track_id)
        if current is not None and rank <= current[0]:
            return

        limit = max(1, int(store.cfg.denied_max_tracks))
        if current is None and len(self._best_deny_frames) >= limit:
            worst_id = min(
                self._best_deny_frames,
                key=lambda tid: self._best_deny_frames[tid][0],
            )
            if rank <= self._best_deny_frames[worst_id][0]:
                return
            del self._best_deny_frames[worst_id]

        self._best_deny_frames[track_id] = (rank, frame.copy())

    def _process_frame(self, frame: np.ndarray) -> None:
        """Run detection, liveness, matching and persistence for one frame."""
        annotated = frame.copy()
        results: List[
            tuple[Track, Optional[Decision], Optional[LivenessResult], QualityReport]
        ] = []

        # One frame at a time across all cameras.  The lock also covers the
        # embedder calls made inside ``DecisionEngine.process``.
        with self.manager.inference_lock:
            faces = self.manager.detector.detect(frame)
            tracks = self.tracker.update(faces)
            active_ids = [track.track_id for track in tracks]
            self.decision_engine.cleanup(active_ids)
            self.liveness_engine.cleanup(active_ids)
            self._cleanup_track_state(active_ids)
            self._active_tracks = len(tracks)

            for track in tracks:
                face = track.face
                if face is None:
                    continue
                quality_report = assess(frame, face)
                if not quality_report.passed:
                    results.append((track, None, None, quality_report))
                    continue
                liveness_result = self.liveness_engine.assess(
                    track.track_id, face, frame
                )
                decision = self.decision_engine.process(
                    track.track_id,
                    face,
                    quality_report,
                    liveness_result.passive_score,
                    frame,
                    self.manager.embedder.embed,
                )
                results.append((track, decision, liveness_result, quality_report))

        for track, decision, liveness_result, quality_report in results:
            if decision is None:
                x1, y1, x2, y2 = [int(v) for v in track.bbox]
                cv2.rectangle(annotated, (x1, y1), (x2, y2), (0, 255, 255), 2)
                hint = quality_report.hint or "align face"
                cv2.putText(
                    annotated,
                    f"Align: {hint}",
                    (x1, max(y1 - 10, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.45,
                    (0, 255, 255),
                    2,
                )
                continue

            assert liveness_result is not None  # quality passed, so liveness ran
            self._annotate(annotated, track, decision, liveness_result, quality_report)
            if decision.decision.value in ("deny", "unknown"):
                self._remember_deny_frame(track.track_id, frame, quality_report)
            else:
                # A track that is now allowed must not keep a stale deny frame.
                self._best_deny_frames.pop(track.track_id, None)
            self._persist(track, decision, liveness_result, frame)

        self._store_frames(frame, annotated)

    @staticmethod
    def _annotate(
        annotated: np.ndarray,
        track: Track,
        decision: Decision,
        liveness_result: LivenessResult,
        quality_report: QualityReport,
    ) -> None:
        dec_str = decision.decision.value
        person_name = decision.person_id or "Unknown"

        if dec_str == "allow" or (dec_str == "cooldown" and decision.person_id):
            color = (0, 255, 0)
            display_status = "VERIFIED"
        elif dec_str == "deny":
            color = (0, 0, 255)
            display_status = "DENIED"
        elif dec_str == "unknown":
            color = (0, 165, 255)
            display_status = "UNKNOWN"
        else:
            color = (0, 255, 255)
            display_status = dec_str.upper()

        x1, y1, x2, y2 = [int(v) for v in track.bbox]
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
        q_status = "pass" if quality_report.passed else "fail"
        score_info = f" sc:{decision.score:.2f}" if decision.score is not None else ""
        label = (
            f"{person_name} [{display_status}]{score_info} "
            f"q:{q_status} liv:{liveness_result.passive_score:.2f}"
        )
        cv2.putText(
            annotated,
            label,
            (x1, max(y1 - 10, 20)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            color,
            2,
        )

    # -------------------------------------------------------------- persistence
    def _persist(
        self,
        track: Track,
        decision: Decision,
        liveness_result: LivenessResult,
        frame: Optional[np.ndarray] = None,
    ) -> None:
        dec_str = decision.decision.value
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if dec_str == "allow" and decision.person_id:
            # Full-frame evidence is opt-in. ``frame`` is the unannotated camera
            # frame, so it includes everyone in view; retention and access are
            # handled by EvidenceStore and the authenticated API.
            snapshot_path = self.manager.evidence.save(
                frame, self.camera.id, decision.person_id
            )
            event = Event(
                id=0,
                ts=now_str,
                mode=self.manager.cfg.storage.mode,
                person_id=decision.person_id,
                decision="allow",
                score=decision.score,
                margin=decision.margin,
                liveness=liveness_result.passive_score,
                snapshot_path=snapshot_path,
                camera_id=self.camera.id,
            )
            self.manager.db.log_event(event)
            self.manager.publish_event(
                {
                    "type": "decision",
                    "ts": now_str,
                    "mode": self.manager.cfg.storage.mode,
                    "camera_id": self.camera.id,
                    "camera_label": self.camera.label,
                    "person": decision.person_id,
                    "decision": "allow",
                    "score": float(decision.score or 0.0),
                    "margin": float(decision.margin or 0.0),
                    "liveness": float(liveness_result.passive_score or 0.0),
                }
            )

            # Only the designated entry camera may release the shared
            # turnstile.  Every camera can still record attendance.
            if self.manager.cfg.storage.mode == "entry":
                if self.is_entry:
                    self.manager.door.unlock()
                else:
                    logger.info(
                        "Camera %s allowed %s; turnstile stays with the entry camera.",
                        self.camera.id,
                        decision.person_id,
                    )
            elif self.manager.cfg.storage.mode == "attendance":
                self.manager.attendance_service.mark_attendance(
                    decision.person_id,
                    now_str,
                    source=self.camera.id,
                )

            self.manager.db.log_audit(
                Audit(
                    id=0,
                    ts=now_str,
                    actor="system",
                    action=f"allow_access_{decision.person_id}",
                )
            )
            return

        if dec_str in ("deny", "unknown"):
            now_t = time.time()
            last_logged = self._last_deny_log.get(track.track_id, 0.0)
            if now_t - last_logged < self.manager.cfg.operation.deny_log_interval_s:
                return
            self._last_deny_log[track.track_id] = now_t

            # Denied/unknown capture is a separate opt-in switch.  Prefer the
            # best frame seen for this track; fall back to the current one.
            pending = self._best_deny_frames.pop(track.track_id, None)
            snapshot_path = self.manager.evidence.save_denied(
                pending[1] if pending is not None else frame,
                self.camera.id,
                dec_str,
                track.track_id,
            )

            event = Event(
                id=0,
                ts=now_str,
                mode=self.manager.cfg.storage.mode,
                person_id=None,
                decision=dec_str,
                score=decision.score,
                margin=decision.margin,
                liveness=liveness_result.passive_score,
                snapshot_path=snapshot_path,
                camera_id=self.camera.id,
            )
            self.manager.db.log_event(event)
            self.manager.publish_event(
                {
                    "type": "decision",
                    "ts": now_str,
                    "mode": self.manager.cfg.storage.mode,
                    "camera_id": self.camera.id,
                    "camera_label": self.camera.label,
                    "person": None,
                    "decision": dec_str,
                    "score": float(decision.score or 0.0),
                    "margin": float(decision.margin or 0.0),
                    "liveness": float(liveness_result.passive_score or 0.0),
                }
            )


class Runner:
    """Manage all camera workers plus the shared FRS services."""

    def __init__(self, start_camera: bool = True) -> None:
        """Initialize shared models and camera workers.

        Args:
            start_camera: Honour ``auto_start`` flags when :meth:`run` starts.
                No hardware is opened during construction either way.
        """
        self.cfg = load_config()
        self.db = Database()
        self.attendance_service = AttendanceService(self.db)
        self.door = DoorController(on_state_change=self._on_door_state_change)
        self.evidence = EvidenceStore(self.cfg.evidence)
        if self.evidence.enabled or self.evidence.denied_enabled:
            self.evidence.purge_expired()

        # Shared, thread-safe models and state.
        self.detector = Detector()
        self.embedder = Embedder()
        self.gallery = Gallery()
        self.inference_lock = threading.RLock()
        self.load_gallery_from_db()

        self.running = False
        self._start_on_run = start_camera
        self._event_queues: List[queue.Queue] = []
        self._queues_lock = threading.Lock()

        self._workers: Dict[str, CameraWorker] = {
            camera.id: CameraWorker(self, camera) for camera in self.cfg.cameras
        }
        logger.info(
            "Runner ready with %d camera(s): %s",
            len(self._workers),
            ", ".join(self._workers.keys()),
        )

    # ------------------------------------------------------------- compatibility
    @property
    def cap(self) -> Optional[cv2.VideoCapture]:
        """Primary camera capture (legacy single-camera attribute)."""
        worker = self.primary_worker
        return worker.cap if worker is not None else None

    @property
    def primary_worker(self) -> Optional[CameraWorker]:
        """The first configured camera, used by legacy single-camera routes."""
        if not self.cfg.cameras:
            return None
        return self._workers.get(self.cfg.cameras[0].id)

    @property
    def workers(self) -> List[CameraWorker]:
        """All camera workers in configuration order."""
        return [self._workers[camera.id] for camera in self.cfg.cameras if camera.id in self._workers]

    @property
    def active_camera_count(self) -> int:
        """Number of cameras currently streaming."""
        return sum(1 for worker in self.workers if worker.is_active())

    def get_worker(self, camera_id: Optional[str] = None) -> Optional[CameraWorker]:
        """Resolve a worker by ID, defaulting to the primary camera."""
        if camera_id is None:
            return self.primary_worker
        return self._workers.get(camera_id)

    # ------------------------------------------------------------------- camera
    def start_camera(self, camera_id: Optional[str] = None) -> bool:
        """Power on one camera (primary by default) and wait briefly for it."""
        worker = self.get_worker(camera_id)
        if worker is None:
            return False
        worker.start()
        deadline = time.time() + max(0.5, float(self.cfg.operation.camera_retry_s))
        while time.time() < deadline:
            if worker.is_active():
                return True
            time.sleep(0.05)
        return worker.is_active()

    def start_all_cameras(self) -> bool:
        """Power on every configured camera and report whether all opened."""
        for worker in self.workers:
            worker.start()
        deadline = time.time() + max(0.5, float(self.cfg.operation.camera_retry_s))
        while time.time() < deadline:
            if self.workers and all(worker.is_active() for worker in self.workers):
                return True
            time.sleep(0.05)
        return bool(self.workers) and all(worker.is_active() for worker in self.workers)

    def stop_camera(self, camera_id: Optional[str] = None) -> None:
        """Put one camera (primary by default) into privacy standby."""
        worker = self.get_worker(camera_id)
        if worker is not None:
            worker.stop()
            logger.info("Camera %s released into standby mode.", worker.id)

    def stop_all_cameras(self) -> None:
        """Put every camera into privacy standby."""
        for worker in self.workers:
            worker.stop()

    def is_camera_active(self, camera_id: Optional[str] = None) -> bool:
        """True if the requested camera (or any camera) is streaming."""
        if camera_id is not None:
            worker = self.get_worker(camera_id)
            return worker is not None and worker.is_active()
        return self.active_camera_count > 0

    def get_camera_status(self, camera_id: str) -> Optional[Dict[str, Any]]:
        """Status snapshot for one camera, or None when unknown."""
        worker = self.get_worker(camera_id)
        return worker.status() if worker is not None else None

    def get_cameras_status(self) -> List[Dict[str, Any]]:
        """Status snapshots for every configured camera."""
        return [worker.status() for worker in self.workers]

    def switch_camera(self, new_index: int | str) -> bool:
        """Change the primary camera source and reconnect if it was active."""
        worker = self.primary_worker
        if worker is None:
            return False
        new_index = _resolve_index(new_index)
        was_active = worker.is_active()
        worker.stop()
        worker.camera.index = new_index
        self.cfg.camera.index = new_index
        if self.cfg.cameras:
            self.cfg.cameras[0].index = new_index
        if was_active:
            return self.start_camera(worker.id)
        return True

    def get_available_cameras(self) -> List[Dict[str, Any]]:
        """Detect available camera devices safely (cached)."""
        if getattr(self, "_cached_cameras", None):
            return self._cached_cameras

        devices: List[Dict[str, Any]] = [
            {"index": 1, "label": "Camera 1: 1080P Web Camera (USB)"},
            {"index": 0, "label": "Camera 0: HP TrueVision HD Camera (Built-in)"},
        ]
        known = {str(item["index"]) for item in devices}
        for camera in self.cfg.cameras:
            if str(camera.index) not in known:
                devices.append(
                    {
                        "index": camera.index,
                        "label": f"{camera.label} (configured source {camera.index})",
                    }
                )
                known.add(str(camera.index))

        self._cached_cameras = devices
        return devices

    # ------------------------------------------------------------------ frames
    def get_latest_frame(self, camera_id: Optional[str] = None) -> Optional[np.ndarray]:
        """Latest annotated frame from the requested camera (primary default)."""
        worker = self.get_worker(camera_id)
        return worker.get_frame(raw=False) if worker is not None else None

    def get_latest_raw_frame(self, camera_id: Optional[str] = None) -> Optional[np.ndarray]:
        """Latest unannotated frame from the requested camera (primary default)."""
        worker = self.get_worker(camera_id)
        return worker.get_frame(raw=True) if worker is not None else None

    # ------------------------------------------------------------------ config
    def update_config(self, new_cfg: Config) -> None:
        """Hot-reload thresholds, mode and camera settings into all workers."""
        self.cfg = new_cfg
        self.door.cfg = new_cfg
        for worker in self.workers:
            worker.apply_config(new_cfg)
        logger.info(
            "Runner config updated: tau_attendance=%.3f tau_entry=%.3f "
            "margin_delta=%.3f mode=%s cameras=%d",
            new_cfg.thresholds.tau_attendance,
            new_cfg.thresholds.tau_entry,
            new_cfg.thresholds.margin_delta,
            new_cfg.storage.mode,
            len(self.workers),
        )

    def reset_pipeline(self) -> None:
        """Clear all per-camera tracking, liveness and decision state."""
        for worker in self.workers:
            worker.tracker.reset()
            worker.decision_engine.reset()
            worker.liveness_engine.reset()
            worker._last_deny_log.clear()
            worker._active_tracks = 0

    # ----------------------------------------------------------------- gallery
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

    # ------------------------------------------------------------------ events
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

    # -------------------------------------------------------------------- run
    def run(self) -> None:
        """Manager loop: honour auto-start flags and keep workers alive."""
        self.running = True
        logger.info("Runner manager thread started.")

        if self._start_on_run:
            for worker in self.workers:
                if worker.camera.auto_start:
                    worker.start()

        while self.running:
            time.sleep(0.2)

        for worker in self.workers:
            worker.shutdown()
        logger.info("Runner manager thread stopped.")

    def stop(self) -> None:
        """Stop the manager loop and release every camera."""
        self.running = False
        for worker in self.workers:
            worker.shutdown()

    def __del__(self) -> None:
        """Best-effort cleanup."""
        try:
            self.stop()
        except Exception:
            pass
        for model in ("detector", "embedder"):
            obj = getattr(self, model, None)
            if obj is not None:
                try:
                    obj.close()
                except Exception:
                    pass
