"""Tests for unified benchmark harness (frs/eval/bench.py)."""

from pathlib import Path
import pytest

from frs.eval.bench import (
    ensure_benchmark_clip,
    get_clip_sha256,
    run_pipeline_benchmark,
    run_full_benchmark,
)


def test_ensure_benchmark_clip(tmp_path):
    """Verify benchmark clip creation and hash calculation."""
    clip_path = tmp_path / "test_clip.mp4"
    source_img = Path("data/sample_selfie.jpg")
    if not source_img.exists():
        pytest.skip("No sample image available")

    # Generate small clip with 5 frames
    res = ensure_benchmark_clip(clip_path, source_img_path=source_img, num_frames=5)
    assert res.exists()
    assert res.stat().st_size > 0

    sha = get_clip_sha256(res)
    assert isinstance(sha, str)
    assert len(sha) == 64


def test_run_pipeline_benchmark_smoke(tmp_path):
    """Smoke test running pipeline benchmark with buffalo_s for 2 frames."""
    clip_path = tmp_path / "test_clip.mp4"
    source_img = Path("data/sample_selfie.jpg")
    if not source_img.exists():
        pytest.skip("No sample image available")

    ensure_benchmark_clip(clip_path, source_img_path=source_img, num_frames=5)

    timings, summary, provs = run_pipeline_benchmark(
        model_name="buffalo_s",
        providers=["CPUExecutionProvider"],
        clip_path=clip_path,
        num_frames=2,
        warmup_frames=1,
        embed_every_n_frames=1,
    )

    assert len(timings) == 2
    for stage in ["detect_ms", "track_ms", "quality_ms", "liveness_ms", "embed_ms", "match_ms", "decision_ms", "total_ms", "fps"]:
        assert stage in summary
        assert summary[stage]["mean"] >= 0.0

