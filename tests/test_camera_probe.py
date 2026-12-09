"""Camera worker state and OpenCV log hygiene.

Opening a device that is missing or busy is a normal state (a laptop with one
webcam, a second camera unplugged).  It must not flood the console, and a camera
that is powered off must not keep reporting the previous session's frame.
"""

from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from frs.config import CameraSourceConfig, load_config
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
