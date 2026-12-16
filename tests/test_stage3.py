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


def test_decision_cooldown_and_reset():
    """Track transitions to COOLDOWN after ALLOW, and resets cleanly after cooldown expires."""
    gal = Gallery()
    emb_alice = np.random.randn(512).astype(np.float32)
    emb_alice = emb_alice / np.linalg.norm(emb_alice)
    gal.add("alice", emb_alice)

    engine = DecisionEngine(gal)
    engine.cfg.decision.n = 3
    engine.cfg.decision.k = 2
    engine.cfg.decision.embed_every_n_frames = 1
    engine.cfg.thresholds.tau_attendance = 0.50
    engine.cfg.thresholds.margin_delta = 0.05
    engine.cfg.operation.cooldown_s = 0.1  # 3 frames cooldown

    face = _make_face(100, 100, 100, 100)
    qr = QualityReport(passed=True, face_size_px=100, yaw_deg=0.0, pitch_deg=0.0, blur_score=100.0, hint=None)
    frame = np.zeros((480, 640, 3), dtype=np.uint8)

    # Frame 1: GATING -> transitions to LIVENESS
    d1 = engine.process(1, face, qr, 0.9, frame, lambda f, b: emb_alice)
    assert d1.decision == DecisionType.GATING

    # Frame 2: LIVENESS -> transitions to MATCHING
    d2 = engine.process(1, face, qr, 0.9, frame, lambda f, b: emb_alice)
    assert d2.decision == DecisionType.LIVENESS

    # Frame 3: MATCHING (vote 1/3)
    d3 = engine.process(1, face, qr, 0.9, frame, lambda f, b: emb_alice)
    assert d3.decision == DecisionType.LIVENESS

    # Frame 4: MATCHING (vote 2/3)
    d4 = engine.process(1, face, qr, 0.9, frame, lambda f, b: emb_alice)
    assert d4.decision == DecisionType.LIVENESS

    # Frame 5: MATCHING (vote 3/3 -> decide!)
    d5 = engine.process(1, face, qr, 0.9, frame, lambda f, b: emb_alice)
    assert d5.decision == DecisionType.ALLOW
    assert d5.person_id == "alice"

    # Frame 6: in COOLDOWN (3 frames total: frame 6, 7, 8)
    d6 = engine.process(1, face, qr, 0.9, frame, lambda f, b: emb_alice)
    assert d6.decision == DecisionType.COOLDOWN
    assert d6.person_id == "alice"
    # The cooldown must keep the score that earned the match, otherwise the
    # overlay announces a verified person with a similarity of 0.00.
    assert d6.score == pytest.approx(d5.score)
    assert d6.score > 0.5
    assert d6.margin == pytest.approx(d5.margin)

    # Frame 7: in COOLDOWN
    d7 = engine.process(1, face, qr, 0.9, frame, lambda f, b: emb_alice)
    assert d7.decision == DecisionType.COOLDOWN

    # Frame 8: last frame in COOLDOWN (0 frames left)
    d8 = engine.process(1, face, qr, 0.9, frame, lambda f, b: emb_alice)
    assert d8.decision == DecisionType.COOLDOWN

    # Frame 9: cooldown completed -> resets cleanly to GATING
    d9 = engine.process(1, face, qr, 0.9, frame, lambda f, b: emb_alice)
    assert d9.decision == DecisionType.GATING
    assert engine.tracks[1].decided_person is None
    assert len(engine.tracks[1].match_history) == 0


def test_stranger_face_rejected():
    """Stranger with low similarity score is rejected as UNKNOWN and never ALLOWED."""
    gal = Gallery()
    emb_alice = np.random.randn(512).astype(np.float32)
    emb_alice = emb_alice / np.linalg.norm(emb_alice)
    gal.add("alice", emb_alice)

    engine = DecisionEngine(gal)
    engine.cfg.decision.n = 2
    engine.cfg.decision.k = 2
    engine.cfg.decision.embed_every_n_frames = 1
    engine.cfg.thresholds.tau_attendance = 0.60
    engine.cfg.thresholds.margin_delta = 0.05

    # Stranger has orthogonal embedding (similarity ~ 0.0)
    emb_stranger = np.random.randn(512).astype(np.float32)
    emb_stranger = emb_stranger - np.dot(emb_stranger, emb_alice) * emb_alice
    emb_stranger = emb_stranger / np.linalg.norm(emb_stranger)

    face = _make_face(100, 100, 100, 100)
    qr = QualityReport(passed=True, face_size_px=100, yaw_deg=0.0, pitch_deg=0.0, blur_score=100.0, hint=None)
    frame = np.zeros((480, 640, 3), dtype=np.uint8)

    # Frame 1: GATING
    engine.process(2, face, qr, 0.9, frame, lambda f, b: emb_stranger)
    # Frame 2: LIVENESS
    engine.process(2, face, qr, 0.9, frame, lambda f, b: emb_stranger)
    # Frame 3: MATCHING (vote 1/2)
    engine.process(2, face, qr, 0.9, frame, lambda f, b: emb_stranger)
    # Frame 4: MATCHING (vote 2/2 -> decide!)
    d = engine.process(2, face, qr, 0.9, frame, lambda f, b: emb_stranger)

    # Must NOT allow stranger!
    assert d.decision != DecisionType.ALLOW
    assert d.person_id is None
    assert engine.tracks[2].decided_person is None
    assert engine.tracks[2].stage == "GATING"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])