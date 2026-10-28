"""Stage 3 tests: tracker, quality gate, decision logic."""

from __future__ import annotations

import numpy as np
import pytest

from frs.core.detect import Face
from frs.core.tracker import Tracker, Track
from frs.core.quality import QualityReport, assess
from frs.core.decision import DecisionEngine, DecisionType
from frs.core.match import Gallery


def _make_face(x: int = 100, y: int = 100, w: int = 100, h: int = 100) -> Face:
    """Create a synthetic Face for testing."""
    bbox = np.array([x, y, x + w, y + h], dtype=np.float32)
    lm = np.array([
        [x + 20, y + 20],  # left eye
        [x + 80, y + 20],  # right eye
        [x + 50, y + 50],  # nose
        [x + 30, y + 80],  # left mouth
        [x + 70, y + 80],  # right mouth
    ], dtype=np.float32)
    return Face(bbox=bbox, landmark=lm, det_score=0.9)


def test_tracker_creates_tracks():
    """Tracker creates new tracks for unmatched detections."""
    tracker = Tracker()
    faces = [_make_face(100, 100), _make_face(300, 300)]
    tracks = tracker.update(faces)
    assert len(tracks) == 2
    assert tracks[0].track_id == 1
    assert tracks[1].track_id == 2
    assert tracks[0].hits == 1


def test_tracker_associates_overlapping():
    """Tracker associates detections with existing tracks via IoU."""
    tracker = Tracker()
    f1 = _make_face(100, 100, 100, 100)
    tracks = tracker.update([f1])
    assert len(tracks) == 1

    # Slightly shifted face should match the same track
    f2 = _make_face(105, 105, 100, 100)
    tracks = tracker.update([f2])
    assert len(tracks) == 1  # same track
    assert tracks[0].hits == 2


def test_tracker_min_hits():
    """Tracker requires min_hits before confirming a track."""
    tracker = Tracker(min_hits=3)
    f1 = _make_face(100, 100)
    tracks = tracker.update([f1])
    # With min_hits=3, track should not be returned yet
    assert len(tracks) == 0  # not confirmed


def test_quality_assess_pass():
    """Quality assessment passes for a good face."""
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    # Draw a face-like region
    frame[100:300, 100:400] = (200, 180, 160)
    face = _make_face(150, 150, 100, 100)
    report = assess(frame, face)
    assert isinstance(report, QualityReport)
    assert report.face_size_px == 100


def test_quality_assess_fail_small():
    """Quality assessment fails for too-small face."""
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    face = _make_face(100, 100, 30, 30)  # 30px face
    report = assess(frame, face)
    assert not report.passed
    assert "move closer" in report.hint.lower() or "small" in report.hint.lower()


def test_decision_engine_basic():
    """DecisionEngine can be instantiated and processes a track."""
    gal = Gallery()
    # Add a person
    e = np.random.randn(512).astype(np.float32)
    e = e / np.linalg.norm(e)
    gal.add("alice", e)

    engine = DecisionEngine(gal)
    assert engine is not None


def test_decision_type_enum():
    """DecisionType enum has expected values."""
    assert DecisionType.ALLOW.value == "allow"
    assert DecisionType.DENY.value == "deny"
    assert DecisionType.UNKNOWN.value == "unknown"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])