"""Pytest tests for Stage 1: core detection, embedding, and matching."""

from __future__ import annotations

import numpy as np
import pytest

from frs.core.detect import Detector, Face
from frs.core.embed import Embedder
from frs.core.match import Gallery, MatchResult


def test_detector_import_and_instantiate():
    """Detector can be imported and instantiated without error."""
    det = Detector()
    assert det is not None
    det.close()


def test_embedder_import_and_instantiate():
    """Embedder can be imported and instantiated without error."""
    emb = Embedder()
    assert emb is not None
    emb.close()


def _capture_frame():
    """Capture a single frame from the webcam (skips test if no camera)."""
    import cv2

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        pytest.skip("No webcam available")
    ok, frame = cap.read()
    cap.release()
    if not ok or frame is None:
        pytest.skip("Could not capture frame")
    return frame


def test_embedding_shape_and_norm():
    """Embedding is float32[512] with L2 norm ≈ 1.0."""
    from frs.core.detect import Detector

    frame = _capture_frame()
    det = Detector()
    faces = det.detect(frame)
    det.close()

    if not faces:
        pytest.skip("Detector did not find face in frame")

    emb = Embedder()
    e = emb.embed(frame, faces[0])
    emb.close()

    # Check shape and dtype
    assert e.shape == (512,), f"Expected shape (512,), got {e.shape}"
    assert e.dtype == np.float32, f"Expected float32, got {e.dtype}"

    # Check L2 norm ≈ 1.0
    norm = np.linalg.norm(e)
    assert abs(norm - 1.0) < 1e-5, f"Expected norm ≈ 1.0, got {norm}"


def test_same_image_self_score_close_to_one():
    """Embedding of the same face should have cosine similarity ≈ 1.0."""
    from frs.core.detect import Detector

    frame = _capture_frame()
    det = Detector()
    faces = det.detect(frame)
    det.close()

    if not faces:
        pytest.skip("Detector did not find face in frame")

    emb = Embedder()
    e1 = emb.embed(frame, faces[0])
    e2 = emb.embed(frame, faces[0])
    emb.close()

    # Cosine similarity (dot product of normalized vectors)
    sim = float(np.dot(e1, e2))
    assert sim > 0.99, f"Expected self-similarity > 0.99, got {sim}"


def test_gallery_add_and_search():
    """Gallery add/remove/search works correctly."""
    gal = Gallery()

    # Add embeddings for two people
    e1 = np.random.randn(512).astype(np.float32)
    e1 = e1 / np.linalg.norm(e1)
    e2 = np.random.randn(512).astype(np.float32)
    e2 = e2 / np.linalg.norm(e2)

    gal.add("alice", e1)
    gal.add("alice", e2)  # second embedding for alice
    gal.add("bob", e2)    # bob gets alice's second embedding

    assert "alice" in gal
    assert "bob" in gal
    assert len(gal.get("alice")) == 2
    assert len(gal.get("bob")) == 1

    # Search with alice's embedding should return alice with score ≈ 1.0
    res: MatchResult = gal.search(e1)
    assert res.person_id == "alice"
    assert res.score > 0.99, f"Expected score ≈ 1.0, got {res.score}"

    # Remove bob
    assert gal.remove("bob") is True
    assert "bob" not in gal
    assert gal.remove("bob") is False  # already gone


def test_gallery_save_load(tmp_path):
    """Gallery can be saved to and loaded from .npz."""
    gal = Gallery()
    for name in ["alice", "bob"]:
        for _ in range(3):
            e = np.random.randn(512).astype(np.float32)
            e = e / np.linalg.norm(e)
            gal.add(name, e)

    path = tmp_path / "test_gallery.npz"
    gal.save(path)

    gal2 = Gallery.load(path)
    assert set(gal2.people()) == {"alice", "bob"}
    assert len(gal2.get("alice")) == 3
    assert len(gal2.get("bob")) == 3


def test_unknown_face_handled():
    """Search with unknown face returns low score and no person_id (or low margin)."""
    gal = Gallery()

    # Add one person
    e_alice = np.random.randn(512).astype(np.float32)
    e_alice = e_alice / np.linalg.norm(e_alice)
    gal.add("alice", e_alice)

    # Query with a different random embedding
    e_unknown = np.random.randn(512).astype(np.float32)
    e_unknown = e_unknown / np.linalg.norm(e_unknown)

    res: MatchResult = gal.search(e_unknown)
    # Should still return alice (only person in gallery) but with low score
    assert res.person_id == "alice"
    # Score should be well below typical thresholds (0.35-0.5)
    assert res.score < 0.3, f"Expected low score for unknown, got {res.score}"
    # Margin should be 0 since only one person
    assert res.margin == res.score


def test_face_dataclass_fields():
    """Face dataclass has expected fields with correct dtypes."""
    bbox = np.array([10, 20, 110, 130], dtype=np.float32)
    landmark = np.array([[30, 40], [90, 40], [60, 60], [40, 80], [80, 80]], dtype=np.float32)
    face = Face(bbox=bbox, landmark=landmark, det_score=0.9)

    assert face.bbox.dtype == np.float32
    assert face.landmark.dtype == np.float32
    assert face.det_score == 0.9
    assert face.bbox.shape == (4,)
    assert face.landmark.shape == (5, 2)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])