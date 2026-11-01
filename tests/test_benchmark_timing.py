"""Tests for E6 timing benchmark script."""

from __future__ import annotations

from pathlib import Path
import pytest

from frs.eval.benchmark_timing import run_benchmark, save_results, print_markdown_table


def test_benchmark_timing_run(tmp_path):
    """Verify run_benchmark outputs expected stages, frame count, and stats."""
    sample_path = "data/sample_selfie.jpg"
    if not Path(sample_path).exists():
        pytest.skip("No sample image available for benchmark test")

    num_frames = 3
    warmup_frames = 1
    records, summary = run_benchmark(
        num_frames=num_frames,
        warmup_frames=warmup_frames,
        source_path=sample_path,
        seed=42,
    )

    assert len(records) == num_frames
    expected_stages = ["detect_ms", "track_ms", "quality_ms", "liveness_ms", "embed_ms", "match_ms", "total_ms", "fps"]
    for stage in expected_stages:
        assert stage in summary
        assert summary[stage]["mean"] > 0
        assert summary[stage]["median"] > 0
        assert len([r[stage] for r in records]) == num_frames

    # Test file saving
    out_csv = tmp_path / "frames.csv"
    out_summary = tmp_path / "summary.csv"
    out_png = tmp_path / "plot.png"

    save_results(records, summary, out_csv, out_summary, out_png, "TestProvider")

    assert out_csv.exists()
    assert out_summary.exists()
    assert out_png.exists()

    md = print_markdown_table(summary, "TestProvider", num_frames)
    assert "E6 Timing and Latency Benchmark" in md
    assert "Total End-to-End Pipeline" in md

