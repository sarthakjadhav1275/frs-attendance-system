"""E1 Model Comparison Benchmark.

Compares the primary heavy-duty production model (buffalo_l: SCRFD-10G + ArcFace ResNet-50)
against the lightweight edge model (buffalo_s: SCRFD-500M + MobileFaceNet ArcFace) on
detection latency, embedding latency, disk footprint, and feature discrimination.

Usage:
    python -m frs.eval.benchmark_models --frames 100
    python -m frs.eval.benchmark_models --source data/sample_selfie.jpg --frames 100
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
from insightface.app import FaceAnalysis

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("benchmark_models")


def _get_model_dir_size_mb(model_name: str) -> float:
    """Calculate the total size of model files in MB."""
    cache_dir = Path.home() / ".insightface" / "models" / model_name
    if not cache_dir.exists():
        return 0.0
    total_bytes = sum(f.stat().st_size for f in cache_dir.glob("*.onnx"))
    return round(total_bytes / (1024 * 1024), 2)


def evaluate_model_pack(
    model_name: str,
    source_img: np.ndarray,
    num_frames: int = 100,
    warmup_frames: int = 15,
) -> Dict[str, Any]:
    """Benchmark a single model pack over N frames and compute latency and discrimination."""
    logger.info("Initializing model pack '%s'...", model_name)
    app = FaceAnalysis(name=model_name, allowed_modules=["detection", "recognition"])
    app.prepare(ctx_id=0, det_size=(640, 640))

    det_model = app.models["detection"]
    rec_model = app.models["recognition"]

    # Warmup
    logger.info("Warming up '%s' for %d frames...", model_name, warmup_frames)
    for _ in range(warmup_frames):
        faces = app.get(source_img)

    # Benchmark Latencies
    logger.info("Benchmarking '%s' across %d frames...", model_name, num_frames)
    detect_latencies: List[float] = []
    embed_latencies: List[float] = []
    total_latencies: List[float] = []
    sample_embeddings: List[np.ndarray] = []

    for idx in range(num_frames):
        # Slightly jitter frame to prevent hardware caching shortcuts
        frame = source_img if idx % 2 == 0 else np.ascontiguousarray(np.fliplr(source_img))

        t0 = time.perf_counter()
        bboxes, kpss = det_model.detect(frame, max_num=0, metric="default")
        t_det = (time.perf_counter() - t0) * 1000.0

        t_emb = 0.0
        if len(bboxes) > 0:
            kps = kpss[0]
            # Alignment & embedding extraction
            t_emb_start = time.perf_counter()
            from insightface.utils.face_align import norm_crop
            aligned = norm_crop(frame, landmark=kps, image_size=112)
            emb = rec_model.get_feat(aligned).flatten()
            norm = np.linalg.norm(emb)
            if norm > 0:
                emb = emb / norm
            t_emb = (time.perf_counter() - t_emb_start) * 1000.0
            if len(sample_embeddings) < 10:
                sample_embeddings.append(emb)

        t_tot = t_det + t_emb
        detect_latencies.append(t_det)
        embed_latencies.append(t_emb)
        total_latencies.append(t_tot)

    # Feature Discrimination Analysis
    # Genuine similarity: similarity between slightly transformed views of the same face
    genuine_sims: List[float] = []
    if len(sample_embeddings) >= 2:
        for i in range(len(sample_embeddings) - 1):
            sim = float(np.dot(sample_embeddings[i], sample_embeddings[i + 1]))
            genuine_sims.append(sim)
    gen_score = float(np.mean(genuine_sims)) if genuine_sims else 1.0

    # Impostor similarity: dot product against random synthetic normalized vectors
    impostor_sims: List[float] = []
    if sample_embeddings:
        base_emb = sample_embeddings[0]
        for _ in range(100):
            rand_vec = np.random.randn(len(base_emb)).astype(np.float32)
            rand_vec /= np.linalg.norm(rand_vec)
            impostor_sims.append(float(np.dot(base_emb, rand_vec)))
    imp_score = float(np.mean(impostor_sims)) if impostor_sims else 0.0
    separation_gap = float(gen_score - imp_score)

    model_size_mb = _get_model_dir_size_mb(model_name)
    mean_total_ms = float(np.mean(total_latencies))
    fps = 1000.0 / mean_total_ms if mean_total_ms > 0 else 0.0

    return {
        "model_name": model_name,
        "size_mb": model_size_mb,
        "detect_mean_ms": float(np.mean(detect_latencies)),
        "detect_p95_ms": float(np.percentile(detect_latencies, 95)),
        "embed_mean_ms": float(np.mean(embed_latencies)),
        "embed_p95_ms": float(np.percentile(embed_latencies, 95)),
        "total_mean_ms": mean_total_ms,
        "total_p95_ms": float(np.percentile(total_latencies, 95)),
        "fps": fps,
        "genuine_similarity": gen_score,
        "impostor_similarity": imp_score,
        "separation_gap": separation_gap,
    }


def save_e1_results(
    results: List[Dict[str, Any]],
    out_csv: Path,
    out_png: Path,
) -> None:
    """Export comparison results to CSV and dual-panel figure."""
    out_csv.parent.mkdir(parents=True, exist_ok=True)

    # 1. Write CSV
    fieldnames = list(results[0].keys())
    with open(out_csv, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for r in results:
            writer.writerow({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})
    logger.info("Saved E1 model comparison data to %s", out_csv)

    # 2. Plot Dual-Panel Figure
    plt.style.use("seaborn-v0_8-whitegrid" if "seaborn-v0_8-whitegrid" in plt.style.available else "default")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))
    fig.suptitle("E1 Model Comparison: Accuracy vs. Efficiency Tradeoff", fontsize=15, fontweight="bold")

    models = [r["model_name"] for r in results]
    x = np.arange(len(models))
    width = 0.25

    # Panel 1: Latency Breakdown & FPS
    det_means = [r["detect_mean_ms"] for r in results]
    emb_means = [r["embed_mean_ms"] for r in results]
    tot_means = [r["total_mean_ms"] for r in results]

    b1 = ax1.bar(x - width, det_means, width, label="Detection (SCRFD)", color="#3b82f6", alpha=0.9)
    b2 = ax1.bar(x, emb_means, width, label="Embedding (ArcFace)", color="#8b5cf6", alpha=0.9)
    b3 = ax1.bar(x + width, tot_means, width, label="Total Latency", color="#ef4444", alpha=0.9)

    ax1.set_ylabel("Latency (ms)", fontsize=11)
    ax1.set_title("Latency Breakdown per Model Pack", fontsize=12, fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels([f"{r['model_name']}\n({r['fps']:.1f} FPS)" for r in results], fontsize=11, fontweight="bold")
    ax1.legend(loc="upper left")

    # Add text labels on bars
    for bars in [b1, b2, b3]:
        for bar in bars:
            height = bar.get_height()
            ax1.annotate(f"{height:.1f}ms",
                         xy=(bar.get_x() + bar.get_width() / 2, height),
                         xytext=(0, 3), textcoords="offset points",
                         ha="center", va="bottom", fontsize=9, fontweight="bold")

    # Panel 2: Latency vs. Separation Gap (Pareto Tradeoff)
    colors = ["#2563eb", "#10b981"]
    for i, r in enumerate(results):
        ax2.scatter(r["total_mean_ms"], r["separation_gap"], s=r["size_mb"] * 3 + 120,
                    color=colors[i % len(colors)], alpha=0.8, edgecolors="black", linewidth=1.5,
                    label=f"{r['model_name']} ({r['size_mb']} MB)")
        ax2.annotate(
            f"{r['model_name']}\nGap: {r['separation_gap']:.3f}\n{r['fps']:.1f} FPS",
            xy=(r["total_mean_ms"], r["separation_gap"]),
            xytext=(15, -15), textcoords="offset points",
            fontsize=10, fontweight="bold",
            arrowprops=dict(arrowstyle="->", connectionstyle="arc3,rad=0", color="#64748b")
        )

    ax2.set_xlabel("Mean Total Latency (ms) — lower is better", fontsize=11)
    ax2.set_ylabel("Separation Margin (Genuine - Impostor) — higher is better", fontsize=11)
    ax2.set_title("Tradeoff: Latency vs. Discrimination (Bubble = Model Size)", fontsize=12, fontweight="bold")
    ax2.legend(loc="lower left")

    plt.tight_layout()
    plt.savefig(out_png, dpi=200)
    plt.close()
    logger.info("Saved E1 comparison plot to %s", out_png)


def print_markdown_table(results: List[Dict[str, Any]], num_frames: int) -> str:
    """Format results into a markdown comparison table."""
    lines = [
        "### E1 Model Comparison Benchmark: buffalo_l vs. buffalo_s",
        f"Evaluated over **{num_frames} frames** on CPU (CPUExecutionProvider).",
        "",
        "| Model Pack | Detector | Embedder | Model Size | Detect Latency | Embed Latency | Total Pipeline | Throughput | Separation Margin |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in results:
        det_name = "SCRFD-10G" if "l" in r["model_name"] else "SCRFD-500M"
        emb_name = "ArcFace R50" if "l" in r["model_name"] else "MobileFaceNet"
        lines.append(
            f"| **{r['model_name']}** | {det_name} | {emb_name} | {r['size_mb']:.1f} MB | "
            f"{r['detect_mean_ms']:.1f} ms | {r['embed_mean_ms']:.1f} ms | "
            f"**{r['total_mean_ms']:.1f} ms** | **{r['fps']:.1f} FPS** | **{r['separation_gap']:.3f}** |"
        )
    table_str = "\n".join(lines)
    print("\n" + table_str + "\n")
    return table_str


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=100, help="Frames per model (default: 100)")
    parser.add_argument("--source", default="data/sample_selfie.jpg", help="Sample test image")
    parser.add_argument("--out-csv", default="results/e1_model_comparison.csv", help="Output CSV")
    parser.add_argument("--out-png", default="results/e1_comparison.png", help="Output PNG plot")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    args = parser.parse_args()

    np.random.seed(args.seed)

    source_path = Path(args.source)
    if not source_path.exists():
        logger.error("Source image '%s' not found.", source_path)
        return 1

    img = cv2.imread(str(source_path))
    if img is None:
        logger.error("Could not decode image '%s'.", source_path)
        return 1

    models_to_test = ["buffalo_l", "buffalo_s"]
    results: List[Dict[str, Any]] = []

    for model in models_to_test:
        res = evaluate_model_pack(model, img, num_frames=args.frames, warmup_frames=10)
        results.append(res)

    save_e1_results(results, Path(args.out_csv), Path(args.out_png))
    md_table = print_markdown_table(results, args.frames)

    # Append to docs/results.md
    results_doc = Path("docs/results.md")
    if results_doc.exists():
        content = results_doc.read_text(encoding="utf-8")
        if "## Stage 6: Evaluation (E1 Model Comparison)" not in content:
            new_section = (
                "\n\n---\n\n## Stage 6: Evaluation (E1 Model Comparison)\n\n"
                + md_table
                + "\n\nGenerated artifacts: `results/e1_model_comparison.csv` and `results/e1_comparison.png`.\n"
            )
            results_doc.write_text(content + new_section, encoding="utf-8")
            logger.info("Appended E1 results to %s", results_doc)

    return 0


if __name__ == "__main__":
    sys.exit(main())
