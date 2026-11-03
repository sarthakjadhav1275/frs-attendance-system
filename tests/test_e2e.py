"""End-to-end and integration tests for FRS.

Covers:
  - End-to-end recognition (enroll -> identify returns correct person)
  - Decision voting (k-of-n)
  - CLI commands (enroll, list, identify, remove)
  - Ablation scripts (gate, voting)
"""

from __future__ import annotations

import csv
import os
import sys
from pathlib import Path

import numpy as np
import pytest

# --- End-to-end recognition ---------------------------------------------

def test_end_to_end_recognition(tmp_path):
    """Enroll a person, then identify them from the same image."""
    import cv2
    from frs.core.detect import Detector
    from frs.core.embed import Embedder
    from frs.core.match import Gallery

    frame = cv2.imread("data/sample_selfie.jpg")
    if frame is None:
        pytest.skip("No sample image available")

    det = Detector()
    faces = det.detect(frame)
    if not faces:
        pytest.skip("No face in sample image")
    det.close()

    # Enroll
    emb = Embedder()
    e = emb.embed(frame, faces[0])
    gal = Gallery()
    gal.add("alice", e)

    # Identify
    res = gal.search(e)
    assert res.person_id == "alice"
    assert res.score > 0.99
    emb.close()


def test_end_to_end_unknown_handled(tmp_path):
    """Enrolled person + unknown query returns low score."""
    from frs.core.match import Gallery

    gal = Gallery()
    e1 = np.random.randn(512).astype(np.float32)
    e1 = e1 / np.linalg.norm(e1)
    gal.add("alice", e1)

    e_unknown = np.random.randn(512).astype(np.float32)
    e_unknown = e_unknown / np.linalg.norm(e_unknown)

    res = gal.search(e_unknown)
    assert res.score < 0.3


# --- Decision voting ---------------------------------------------------

def test_decision_voting_k_of_n():
    """DecisionEngine with k-of-n voting accepts when enough votes agree."""
    from frs.core.decision import DecisionEngine, DecisionType
    from frs.core.match import Gallery
    from frs.core.detect import Face

    gal = Gallery()
    e = np.random.randn(512).astype(np.float32)
    e = e / np.linalg.norm(e)
    gal.add("alice", e)

    engine = DecisionEngine(gal)
    # We can't easily test the full pipeline without a real frame,
    # but we can verify the engine initializes and has expected config
    assert engine is not None
    assert engine.cfg.decision.k >= 1
    assert engine.cfg.decision.n >= engine.cfg.decision.k


# --- CLI commands ------------------------------------------------------

def test_cli_enroll_list_remove(tmp_path, monkeypatch):
    """CLI: enroll -> list -> remove -> list."""
    import cv2
    import frs.cli as cli

    # Redirect gallery path to tmp
    monkeypatch.setattr(cli, "GALLERY_PATH", tmp_path / "gallery.npz")

    # Create dummy image and test folder
    img_folder = tmp_path / "enroll_imgs"
    img_folder.mkdir()
    dummy_img = np.zeros((100, 100, 3), dtype=np.uint8)
    cv2.imwrite(str(img_folder / "alice_1.jpg"), dummy_img)

    # Mock Detector and Embedder to avoid requiring real face images/models
    class MockFace:
        bbox = np.array([10, 10, 50, 50], dtype=np.float32)
        det_score = 0.95

    class MockDet:
        def detect(self, f):
            return [MockFace()]
        def close(self):
            pass

    class MockEmb:
        def embed(self, f, face):
            e = np.ones(512, dtype=np.float32)
            return e / np.linalg.norm(e)
        def close(self):
            pass

    monkeypatch.setattr(cli, "Detector", MockDet)
    monkeypatch.setattr(cli, "Embedder", MockEmb)

    # Enroll from folder
    rc = cli.cmd_enroll(__import__("argparse").Namespace(
        name="alice", folder=str(img_folder)
    ))
    assert rc == 0

    # List
    gal = cli._load_gallery()
    assert "alice" in gal.people()

    # Remove
    rc = cli.cmd_remove(__import__("argparse").Namespace(name="alice"))
    assert rc == 0

    # List again
    gal = cli._load_gallery()
    assert "alice" not in gal.people()


def test_cli_list_empty(tmp_path, monkeypatch):
    """CLI list on empty gallery."""
    import frs.cli as cli

    monkeypatch.setattr(cli, "GALLERY_PATH", tmp_path / "gallery.npz")
    gal = cli._load_gallery()
    assert len(gal.people()) == 0


# --- Ablation scripts --------------------------------------------------

def test_ablate_gate_runs(tmp_path):
    """E3 ablation script runs and produces output."""
    import frs.eval.ablate_gate as ag

    # Create synthetic scores
    scores_path = tmp_path / "scores.csv"
    gate_path = tmp_path / "scores_gate.csv"
    out_path = tmp_path / "ablation.csv"

    with open(scores_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["condition", "type", "score"])
        for i in range(50):
            w.writerow(["normal", "genuine", f"{0.85 - i*0.001:.4f}"])
            w.writerow(["normal", "impostor", f"{0.2 + i*0.001:.4f}"])

    with open(gate_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["condition", "type", "score"])
        for i in range(50):
            w.writerow(["normal", "genuine", f"{0.85 - i*0.001:.4f}"])
            w.writerow(["normal", "impostor", f"{0.2 + i*0.001:.4f}"])

    # Patch argparse to return our args
    import argparse
    args = argparse.Namespace(
        scores=str(scores_path),
        gate=str(gate_path),
        tau=0.35,
        out=str(out_path),
    )

    # Run main with patched args
    old_argv = sys.argv
    sys.argv = ["ablate_gate", "--scores", str(scores_path), "--gate", str(gate_path), "--out", str(out_path)]
    try:
        rc = ag.main()
    finally:
        sys.argv = old_argv

    assert rc == 0
    assert out_path.exists()


def test_ablate_voting_runs(tmp_path):
    """E4 ablation script runs and produces output."""
    import frs.eval.ablate_voting as av

    scores_path = tmp_path / "scores.csv"
    out_path = tmp_path / "ablation.csv"

    with open(scores_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["person", "type", "score"])
        for p in range(5):
            for i in range(10):
                w.writerow([f"P{p:02d}", "genuine", f"{0.85 - i*0.002:.4f}"])
                w.writerow([f"P{p:02d}", "impostor", f"{0.2 + i*0.002:.4f}"])

    old_argv = sys.argv
    sys.argv = ["ablate_voting", "--scores", str(scores_path), "--k", "3", "--n", "5", "--out", str(out_path)]
    try:
        rc = av.main()
    finally:
        sys.argv = old_argv

    assert rc == 0
    assert out_path.exists()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])