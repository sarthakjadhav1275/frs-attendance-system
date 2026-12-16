"""Camera worker state and OpenCV log hygiene.

Opening a device that is missing or busy is a normal state (a laptop with one
webcam, a second camera unplugged).  It must not flood the console, and a camera
that is powered off must not keep reporting the previous session's frame.
"""

from types import SimpleNamespace

import cv2
import numpy as np
import pytest

import threading
import time

from frs.config import CameraSourceConfig, load_config
from frs.core.quality import frame_noise_score, is_noise_frame
from frs.service import runner
from frs.service.runner import CameraWorker, _silent_cv2_probe


def _has_log_api() -> bool:
    return getattr(getattr(cv2, "utils", None), "logging", None) is not None


def test_probe_restores_cv2_log_level():
    if not _has_log_api():
        pytest.skip("This OpenCV build has no utils.logging")
    api = cv2.utils.logging
    original = api.getLogLevel()
    with _silent_cv2_probe():
        assert api.getLogLevel() == api.LOG_LEVEL_SILENT
    assert api.getLogLevel() == original


def test_probe_restores_level_even_when_the_probe_raises():
    if not _has_log_api():
        pytest.skip("This OpenCV build has no utils.logging")
    api = cv2.utils.logging
    original = api.getLogLevel()
    with pytest.raises(RuntimeError):
        with _silent_cv2_probe():
            raise RuntimeError("device probe exploded")
    assert api.getLogLevel() == original


def _worker() -> CameraWorker:
    """A worker that never opens a device, for state tests only."""
    cfg = load_config()
    camera = CameraSourceConfig(id="cam-test", label="Test", index=99)
    manager = SimpleNamespace(gallery=object(), cfg=cfg)
    return CameraWorker(manager, camera)


class _OverlapTracker:
    """Fake ``cv2.VideoCapture`` that records how many opens run at once."""

    def __init__(self) -> None:
        self.open = 0
        self.max_open = 0
        self.calls = 0
        self._lock = threading.Lock()

    def __call__(self, index, backend=None):
        with self._lock:
            self.calls += 1
            self.open += 1
            self.max_open = max(self.max_open, self.open)
        time.sleep(0.05)  # a real device open takes far longer than this
        with self._lock:
            self.open -= 1
        return _FakeCap(np.zeros((4, 4, 3), np.uint8))


def test_two_cameras_never_open_a_device_at_the_same_time(monkeypatch):
    """MSMF corrupts frames when two devices are opened concurrently."""
    tracker = _OverlapTracker()
    monkeypatch.setattr(runner.cv2, "VideoCapture", tracker)

    workers = [_worker(), _worker()]
    errors: list[BaseException] = []

    def open_camera(worker: CameraWorker) -> None:
        try:
            worker._open_capture()
        except BaseException as exc:  # pragma: no cover - surfaced below
            errors.append(exc)

    threads = [threading.Thread(target=open_camera, args=(w,)) for w in workers]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert not errors
    assert tracker.calls == 2, "both workers must really open a device"
    assert tracker.max_open == 1, "device opens overlapped"



def test_release_capture_clears_frame_and_counters():
    worker = _worker()
    worker._latest_frame = np.zeros((4, 4, 3), np.uint8)
    worker._latest_raw_frame = np.zeros((4, 4, 3), np.uint8)
    worker._last_frame_ts = 123.456
    worker._active_tracks = 2
    worker._open_failures = 4

    worker._release_capture()

    assert worker._latest_frame is None
    assert worker._latest_raw_frame is None
    assert worker._last_frame_ts == 0.0
    assert worker._active_tracks == 0
    assert worker._open_failures == 0


def _scene() -> np.ndarray:
    """A smooth horizontal ramp, like a normal indoor frame."""
    row = np.linspace(40, 200, 64, dtype=np.uint8)
    return np.tile(row[None, :, None], (48, 1, 3))


def _noise() -> np.ndarray:
    """Uniform random pixels, like a stale capture buffer."""
    rng = np.random.default_rng(1234)
    return rng.integers(0, 256, size=(48, 64, 3), dtype=np.uint8)


def test_noise_score_separates_scene_from_corrupt_buffer():
    scene_score = frame_noise_score(_scene())
    noise_score = frame_noise_score(_noise())

    assert scene_score < 30
    assert noise_score > 30
    assert noise_score > scene_score * 5
    assert is_noise_frame(_noise(), 30) is True
    assert is_noise_frame(_scene(), 30) is False


class _FakeCap:
    def __init__(self, frame: np.ndarray) -> None:
        self.frame = frame

    def isOpened(self) -> bool:
        return True

    def set(self, prop, value) -> bool:
        return True

    def read(self):
        return True, self.frame


def test_read_frame_rejects_noise_and_flags_it():
    worker = _worker()
    worker.cap = _FakeCap(_noise())

    assert worker._read_frame() is None
    assert "noise" in worker._last_error.lower()


def test_read_frame_accepts_a_real_scene():
    worker = _worker()
    frame = _scene()
    worker.cap = _FakeCap(frame)

    out = worker._read_frame()
    assert out is not None
    assert np.array_equal(out, frame)


def test_noise_warning_clears_when_the_device_recovers():
    worker = _worker()
    worker.cap = _FakeCap(_noise())

    assert worker._read_frame() is None
    assert worker._last_error == CameraWorker.NOISE_ERROR

    worker.cap = _FakeCap(_scene())
    assert worker._read_frame() is not None
    assert worker._last_error == ""


def test_noise_warning_does_not_clear_an_unrelated_error():
    worker = _worker()
    worker._last_error = "Could not open camera source 3"
    worker.cap = _FakeCap(_scene())

    assert worker._read_frame() is not None
    assert worker._last_error == "Could not open camera source 3"
