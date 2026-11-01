"""Unit tests for open-set identification evaluation (frs/eval/ident_eval.py)."""

import numpy as np
import pytest

from frs.eval.ident_eval import (
    evaluate_open_set,
    run_identification_experiment,
    propose_thresholds,
)
from frs.eval.scores import check_metadata


def test_check_metadata_missing(tmp_path):
    p = tmp_path / "non_existent_metadata.csv"
    valid, msg, stats = check_metadata(p)
    assert not valid
    assert "does not exist" in msg


def test_evaluate_open_set_synthetic():
    # 2 enrolled persons, 1 unenrolled
    v1 = np.zeros(512, dtype=np.float32)
    v1[0] = 1.0
    v2 = np.zeros(512, dtype=np.float32)
    v2[1] = 1.0
    v_imp = np.zeros(512, dtype=np.float32)
    v_imp[2] = 1.0

    gallery = {
        "P01": [v1],
        "P02": [v2],
    }
    probe_enrolled = [("P01", v1), ("P02", v2)]
    probe_unenrolled = [("P03", v_imp)]

    taus = np.array([0.1, 0.5, 0.9])
    fnir, fpir = evaluate_open_set(gallery, probe_enrolled, probe_unenrolled, taus)

    # Genuine match score is 1.0 >= all taus -> fnir is 0.0
    assert np.all(fnir == 0.0)
    # Impostor dot product with orthogonal gallery vectors is 0.0 < all taus -> fpir is 0.0
    assert np.all(fpir == 0.0)


def test_run_identification_experiment_synthetic(tmp_path):
    # Create 12 synthetic identities with 2 sessions each
    rng = np.random.default_rng(123)
    data = {}
    for i in range(12):
        pid = f"P{i:02d}"
        v_base = rng.normal(size=512).astype(np.float32)
        v_base /= np.linalg.norm(v_base)
        data[pid] = {
            "sess1": [v_base],
            "sess2": [v_base + rng.normal(scale=0.01, size=512).astype(np.float32)],
        }
        # renormalize
        data[pid]["sess2"][0] /= np.linalg.norm(data[pid]["sess2"][0])

    res = run_identification_experiment(data, gallery_sizes=[5], n_splits=2, out_dir=tmp_path)
    assert 5 in res["gallery_results"]
    assert "proposed_thresholds" in res
    assert (tmp_path / "proposed_thresholds.yaml").exists()
    assert (tmp_path / "fnir_fpir_vs_N.png").exists()

