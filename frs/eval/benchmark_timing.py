"""E6 Timing and Latency Benchmark.

Measures latency (ms) per pipeline stage and overall throughput (FPS) over N frames
(default: 500 frames, as specified in docs/EVALUATION_PROTOCOL.md), with options
for GPU (CUDA) and CPU providers.

Usage:
    python -m frs.eval.benchmark_timing --frames 500
    python -m frs.eval.benchmark_timing --source data/sample_selfie.jpg --frames 500
"""

from __future__ import annotations

import argparse
import csv
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from frs.config import load_config
from frs.core.detect import Detector, Face
from frs.core.embed import Embedder
from frs.core.liveness import LivenessEngine
from frs.core.match import Gallery
from frs.core.quality import assess
from frs.core.tracker import Tracker

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("benchmark_timing")


def _get_benchmark_frame(source: str | int, frame_idx: int, cached_frame: Optional[np.ndarray]) -> np.ndarray:
    """Return a valid BGR frame for benchmarking."""
    if cached_frame is not None:
        # Add slight non-destructive variation to simulate live stream variation
        if frame_idx % 2 == 1:
            return np.ascontiguousarray(np.fliplr(cached_frame))
        return cached_frame.copy()

    # If source is an image path
    path = Path(str(source))
    if path.is_file():
        img = cv2.imread(str(path))
        if img is None:
            raise FileNotFoundError(f"Could not load image from '{path}'")
        return img

    raise ValueError(f"Invalid frame source: {source}")


def run_benchmark(
    num_frames: int = 500,
    warmup_frames: int = 25,
    source_path: str = "data/sample_selfie.jpg",
    providers: Optional[List[str]] = None,
    seed: int = 42,
) -> Tuple[List[Dict[str, float]], Dict[str, Dict[str, float]]]:
    """Execute E6 latency benchmark over N frames and return raw timings and statistics."""
    np.random.seed(seed)

    cfg = load_config()
    if providers is not None:
        cfg.model.providers = providers

    logger.info("Initializing models on providers: %s", providers or cfg.model.providers)
    detector = Detector()
    embedder = Embedder()
    liveness_engine = LivenessEngine()
    tracker = Tracker()
    gallery = Gallery()

    # Pre-populate gallery with 50 synthetic identities to simulate realistic gallery search
    for i in range(50):
        dummy_emb = np.random.randn(512).astype(np.float32)
        dummy_emb /= np.linalg.norm(dummy_emb)
        gallery.add(f"person_{i:03d}", dummy_emb)

    # Load baseline test frame
    raw_img = cv2.imread(source_path)
    if raw_img is None:
        logger.warning("Source image '%s' not found. Creating synthetic face test canvas.", source_path)
        raw_img = np.zeros((cfg.camera.height, cfg.camera.width, 3), dtype=np.uint8)
        # Draw a synthetic face-like circle to trigger detector
        cv2.circle(raw_img, (cfg.camera.width // 2, cfg.camera.height // 2), 120, (200, 200, 200), -1)

    logger.info("Running %d warmup iterations...", warmup_frames)
    for _ in range(warmup_frames):
        faces = detector.detect(raw_img)
        if faces:
            _ = assess(raw_img, faces[0])
            _ = liveness_engine.assess(1, faces[0], raw_img)
            e = embedder.embed(raw_img, faces[0])
            _ = gallery.search(e)

    logger.info("Starting benchmark over %d frames...", num_frames)
    frame_records: List[Dict[str, float]] = []

    for idx in range(num_frames):
        frame = _get_benchmark_frame(source_path, idx, raw_img)
        t_start_total = time.perf_counter()

        # 1. Detection Stage (SCRFD)
        t0 = time.perf_counter()
        faces = detector.detect(frame)
        t_detect = (time.perf_counter() - t0) * 1000.0

        # 2. Tracking Stage (IoU)
        t0 = time.perf_counter()
        tracks = tracker.update(faces)
        t_track = (time.perf_counter() - t0) * 1000.0

        # Primary face selection
        face = faces[0] if faces else None

        # 3. Quality Gate Stage
        t0 = time.perf_counter()
        if face is not None:
            _ = assess(frame, face)
        t_quality = (time.perf_counter() - t0) * 1000.0

        # 4. Liveness Stage (Passive ONNX + Active Challenge)
        t0 = time.perf_counter()
        if face is not None:
            _ = liveness_engine.assess(tracks[0].track_id if tracks else 1, face, frame)
        t_liveness = (time.perf_counter() - t0) * 1000.0

        # 5. Embedding Stage (ArcFace 512-d)
        t0 = time.perf_counter()
        emb = None
        if face is not None:
            emb = embedder.embed(frame, face)
        t_embed = (time.perf_counter() - t0) * 1000.0

        # 6. Gallery Search Stage (Cosine Matching)
        t0 = time.perf_counter()
        if emb is not None:
            _ = gallery.search(emb)
        t_match = (time.perf_counter() - t0) * 1000.0

        # Total pipeline latency & instantaneous FPS
        t_total = (time.perf_counter() - t_start_total) * 1000.0
        fps = 1000.0 / t_total if t_total > 0 else 0.0

        record = {
            "frame": float(idx + 1),
            "detect_ms": t_detect,
            "track_ms": t_track,
            "quality_ms": t_quality,
            "liveness_ms": t_liveness,
            "embed_ms": t_embed,
            "match_ms": t_match,
            "total_ms": t_total,
            "fps": fps,
        }
        frame_records.append(record)

    # Clean up detector/embedder resources
    detector.close()
    embedder.close()

    # Calculate summary statistics
    stages = ["detect_ms", "track_ms", "quality_ms", "liveness_ms", "embed_ms", "match_ms", "total_ms", "fps"]
    summary: Dict[str, Dict[str, float]] = {}

    for stage in stages:
        vals = [r[stage] for r in frame_records]
        summary[stage] = {
            "mean": float(np.mean(vals)),
            "std": float(np.std(vals)),
            "median": float(np.median(vals)),
            "p90": float(np.percentile(vals, 90)),
            "p95": float(np.percentile(vals, 95)),
            "p99": float(np.percentile(vals, 99)),
            "min": float(np.min(vals)),
            "max": float(np.max(vals)),
        }

    return frame_records, summary


def save_results(
    frame_records: List[Dict[str, float]],
    summary: Dict[str, Dict[str, float]],
    out_csv: Path,
    out_summary_csv: Path,
    out_png: Path,
    provider_name: str,
) -> None:
    """Save raw CSV, summary CSV, and visualization plots."""
    out_csv.parent.mkdir(parents=True, exist_ok=True)

    # 1. Write frame-by-frame raw data
    fieldnames = list(frame_records[0].keys())
    with open(out_csv, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(frame_records)
    logger.info("Saved frame records to %s", out_csv)

    # 2. Write summary metrics CSV
    summary_fields = ["stage", "mean", "std", "median", "p90", "p95", "p99", "min", "max"]
    with open(out_summary_csv, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=summary_fields)
        writer.writeheader()
        for stage, stats in summary.items():
            row = {"stage": stage}
            row.update({k: round(v, 3) for k, v in stats.items()})
            writer.writerow(row)
    logger.info("Saved summary statistics to %s", out_summary_csv)

    # 3. Generate high-quality visualization
    plt.style.use("seaborn-v0_8-whitegrid" if "seaborn-v0_8-whitegrid" in plt.style.available else "default")
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle(f"E6 Benchmark: Pipeline Timing & Latency ({provider_name})", fontsize=15, fontweight="bold")

    # Subplot A: Latency Breakdown (Mean ms per stage)
    stages = ["detect_ms", "track_ms", "quality_ms", "liveness_ms", "embed_ms", "match_ms"]
    stage_labels = ["Detection (SCRFD)", "Tracking (IoU)", "Quality Gate", "Liveness", "Embedding (ArcFace)", "Matching (50 Gal)"]
    means = [summary[s]["mean"] for s in stages]
    stds = [summary[s]["std"] for s in stages]
    colors = ["#2563eb", "#059669", "#d97706", "#dc2626", "#7c3aed", "#475569"]

    y_pos = np.arange(len(stages))
    axes[0, 0].barh(y_pos, means, xerr=stds, align="center", color=colors, alpha=0.85, capsize=4)
    axes[0, 0].set_yticks(y_pos)
    axes[0, 0].set_yticklabels(stage_labels, fontsize=10)
    axes[0, 0].invert_yaxis()
    axes[0, 0].set_xlabel("Latency (ms)", fontsize=11)
    axes[0, 0].set_title("Mean Latency per Pipeline Stage (±1σ)", fontsize=12, fontweight="bold")
    for i, v in enumerate(means):
        axes[0, 0].text(v + stds[i] + 0.5, i, f"{v:.1f} ms", va="center", fontsize=9, fontweight="bold")

    # Subplot B: Total Latency Distribution Boxplot
    box_data = [[r[s] for r in frame_records] for s in stages + ["total_ms"]]
    box_labels = ["Detect", "Track", "Qual", "Live", "Embed", "Match", "Total"]
    try:
        axes[0, 1].boxplot(box_data, tick_labels=box_labels, showfliers=False, patch_artist=True,
                           boxprops=dict(facecolor="#93c5fd", color="#1d4ed8"))
    except TypeError:
        axes[0, 1].boxplot(box_data, labels=box_labels, showfliers=False, patch_artist=True,
                           boxprops=dict(facecolor="#93c5fd", color="#1d4ed8"))
    axes[0, 1].set_ylabel("Latency (ms)", fontsize=11)
    axes[0, 1].set_title("Latency Distribution per Stage (outliers omitted)", fontsize=12, fontweight="bold")

    # Subplot C: Frame-by-Frame Latency Timeline
    frames = [r["frame"] for r in frame_records]
    total_ms = [r["total_ms"] for r in frame_records]
    axes[1, 0].plot(frames, total_ms, color="#2563eb", alpha=0.7, linewidth=1.2, label="Total Latency (ms)")
    axes[1, 0].axhline(summary["total_ms"]["mean"], color="#dc2626", linestyle="--", label=f"Mean: {summary['total_ms']['mean']:.1f} ms")
    axes[1, 0].axhline(summary["total_ms"]["p95"], color="#d97706", linestyle=":", label=f"P95: {summary['total_ms']['p95']:.1f} ms")
    axes[1, 0].set_xlabel("Frame Index", fontsize=11)
    axes[1, 0].set_ylabel("Total Latency (ms)", fontsize=11)
    axes[1, 0].set_title("End-to-End Latency over 500 Frames", fontsize=12, fontweight="bold")
    axes[1, 0].legend(loc="upper right", fontsize=9)

    # Subplot D: Throughput (FPS) Distribution
    fps_vals = [r["fps"] for r in frame_records]
    axes[1, 1].hist(fps_vals, bins=30, color="#10b981", edgecolor="#047857", alpha=0.85)
    axes[1, 1].axvline(summary["fps"]["mean"], color="#dc2626", linestyle="--", label=f"Mean FPS: {summary['fps']['mean']:.1f}")
    axes[1, 1].axvline(summary["fps"]["median"], color="#2563eb", linestyle="-", label=f"Median FPS: {summary['fps']['median']:.1f}")
    axes[1, 1].set_xlabel("Throughput (Frames per Second)", fontsize=11)
    axes[1, 1].set_ylabel("Frequency", fontsize=11)
    axes[1, 1].set_title("Effective FPS Throughput Distribution", fontsize=12, fontweight="bold")
    axes[1, 1].legend(loc="upper right", fontsize=9)

    plt.tight_layout()
    plt.savefig(out_png, dpi=200)
    plt.close()
    logger.info("Saved benchmark plot to %s", out_png)


def print_markdown_table(summary: Dict[str, Dict[str, float]], provider_name: str, num_frames: int) -> str:
    """Format summary statistics as a clean Markdown table for docs/results.md."""
    lines = [
        f"### E6 Timing and Latency Benchmark ({provider_name})",
        f"Measured across **{num_frames} frames** using fixed seed.",
        "",
        "| Pipeline Stage | Mean (ms) | Median (ms) | P95 (ms) | P99 (ms) | Min (ms) | Max (ms) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    labels = {
        "detect_ms": "1. Face Detection (SCRFD)",
        "track_ms": "2. Face Tracking (IoU)",
        "quality_ms": "3. Quality Gate (Pose/Blur)",
        "liveness_ms": "4. Liveness Engine (Passive)",
        "embed_ms": "5. Alignment & Embedding (ArcFace)",
        "match_ms": "6. Gallery Search (50 Enrolled)",
        "total_ms": "**Total End-to-End Pipeline**",
        "fps": "**Effective Throughput (FPS)**",
    }
    for k, label in labels.items():
        s = summary[k]
        lines.append(
            f"| {label} | {s['mean']:.2f} | {s['median']:.2f} | {s['p95']:.2f} | {s['p99']:.2f} | {s['min']:.2f} | {s['max']:.2f} |"
        )
    table_str = "\n".join(lines)
    print("\n" + table_str + "\n")
    return table_str


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=500, help="Number of benchmark frames (default: 500)")
    parser.add_argument("--warmup", type=int, default=25, help="Warmup iterations (default: 25)")
    parser.add_argument("--source", default="data/sample_selfie.jpg", help="Path to sample image or video source")
    parser.add_argument("--out-csv", default="results/e6_timing_frames.csv", help="Output path for frame records CSV")
    parser.add_argument("--out-summary", default="results/e6_timing_summary.csv", help="Output path for summary CSV")
    parser.add_argument("--out-png", default="results/e6_timing.png", help="Output path for benchmark plot PNG")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42)")
    args = parser.parse_args()

    import onnxruntime as ort
    avail = ort.get_available_providers()
    provider_name = "CUDA (GPU)" if "CUDAExecutionProvider" in avail else "CPU (CPUExecutionProvider)"
    logger.info("Executing benchmark on: %s", provider_name)

    frame_records, summary = run_benchmark(
        num_frames=args.frames,
        warmup_frames=args.warmup,
        source_path=args.source,
        providers=None,  # auto-detected from config / ort
        seed=args.seed,
    )

    save_results(
        frame_records=frame_records,
        summary=summary,
        out_csv=Path(args.out_csv),
        out_summary_csv=Path(args.out_summary),
        out_png=Path(args.out_png),
        provider_name=provider_name,
    )

    md_table = print_markdown_table(summary, provider_name, args.frames)

    # Append results to docs/results.md if present
    results_doc = Path("docs/results.md")
    if results_doc.exists():
        content = results_doc.read_text(encoding="utf-8")
        if "## Stage 6: Evaluation (E6 Timing Benchmark)" not in content:
            new_section = (
                "\n\n---\n\n## Stage 6: Evaluation (E6 Timing Benchmark)\n\n"
                + md_table
                + "\n\nGenerated artifacts: `results/e6_timing_frames.csv`, `results/e6_timing_summary.csv`, and `results/e6_timing.png`.\n"
            )
            results_doc.write_text(content + new_section, encoding="utf-8")
            logger.info("Appended E6 benchmark results to %s", results_doc)

    return 0


if __name__ == "__main__":
    sys.exit(main())
