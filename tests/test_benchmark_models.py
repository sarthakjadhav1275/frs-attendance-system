"""Unit tests for E1 model comparison benchmark."""

from __future__ import annotations

from pathlib import Path
import cv2
import pytest

from frs.eval.benchmark_models import evaluate_model_pack, save_e1_results, print_markdown_table, _get_model_dir_size_mb


def test_model_comparison_benchmark(tmp_path):
    """Test model comparison evaluation on a lightweight run."""
    sample_path = "data/sample_selfie.jpg"
    if not Path(sample_path).exists():
        pytest.skip("No sample image available")

    img = cv2.imread(sample_path)
    assert img is not None

    # Test single pack evaluation with 2 frames
    res = evaluate_model_pack("buffalo_s", img, num_frames=2, warmup_frames=1)

    assert res["model_name"] == "buffalo_s"
    assert res["detect_mean_ms"] > 0
    assert res["embed_mean_ms"] > 0
    assert res["fps"] > 0
    assert res["separation_gap"] > 0

    # Test file exports
    out_csv = tmp_path / "e1.csv"
    out_png = tmp_path / "e1.png"

    save_e1_results([res], out_csv, out_png)
    assert out_csv.exists()
    assert out_png.exists()

    md = print_markdown_table([res], 2)
    assert "E1 Model Comparison Benchmark" in md
    assert "buffalo_s" in md

