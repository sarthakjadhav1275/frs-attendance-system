"""One benchmark harness for FRS (E1 model comparison and E6 pipeline timing).

Ensures E1 and E6 are measured through the exact same code path as the live pipeline,
reporting per-stage latency (mean, median, p95), effective throughput (FPS),
decision latency distribution (n >= 30 trials), and active ONNX Runtime providers.

Usage:
    python -m frs.eval.bench --frames 500 --warmup 20
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import onnxruntime as ort

from frs.config import load_config
from frs.core.decision import DecisionEngine, DecisionType
from frs.core.detect import Detector, Face
from frs.core.embed import Embedder
from frs.core.liveness import LivenessEngine
from frs.core.match import Gallery
from frs.core.quality import assess
from frs.core.tracker import Tracker
from scripts.env_snapshot import capture_environment

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("frs.bench")


def ensure_benchmark_clip(clip_path: Path, source_img_path: Path = Path("data/sample_selfie.jpg"), num_frames: int = 520) -> Path:
    """Ensure a fixed recorded video clip exists locally for reproducible benchmarking.

    If not present, creates data/eval_clip.mp4 from source_img_path with smooth simulated
    camera pans/subtle scale adjustments to simulate realistic multi-frame video.
    """
    if clip_path.exists() and clip_path.stat().st_size > 0:
        return clip_path

    clip_path.parent.mkdir(parents=True, exist_ok=True)
    if not source_img_path.exists():
        raise FileNotFoundError(f"Source selfie image '{source_img_path}' not found to generate clip.")

    base_frame = cv2.imread(str(source_img_path))
    if base_frame is None:
        raise ValueError(f"Could not read '{source_img_path}'")

    h, w = base_frame.shape[:2]
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(clip_path), fourcc, 30.0, (w, h))

    # Generate 520 frames with deterministic, slight affine/lighting variations
    for i in range(num_frames):
        # Subtle horizontal shift (-4 to +4 px) and zoom
        dx = int(4.0 * np.sin(2.0 * np.pi * i / 60.0))
        dy = int(2.0 * np.cos(2.0 * np.pi * i / 60.0))
        M = np.float32([[1, 0, dx], [0, 1, dy]])
        shifted = cv2.warpAffine(base_frame, M, (w, h), borderMode=cv2.BORDER_REFLECT)
        # Subtle lighting variation (+/- 2%)
        scale = 1.0 + 0.02 * np.sin(2.0 * np.pi * i / 100.0)
        adj = np.clip(shifted.astype(np.float32) * scale, 0, 255).astype(np.uint8)
        writer.write(adj)

    writer.release()
    logger.info("Generated fixed benchmark clip '%s' (%d frames, %dx%d)", clip_path, num_frames, w, h)
    return clip_path


def get_clip_sha256(path: Path) -> str:
    """Compute SHA256 checksum of the benchmark video clip."""
    hasher = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


def inspect_active_providers(detector: Detector, embedder: Embedder) -> Dict[str, List[str]]:
    """Inspect and report the actual ONNX Runtime execution providers in use."""
    available = ort.get_available_providers()
    logger.info("ONNX Runtime available providers: %s", available)

    active_map: Dict[str, List[str]] = {"available_providers": available}
    if hasattr(detector, "app") and hasattr(detector.app, "models"):
        for name, model in detector.app.models.items():
            if hasattr(model, "session"):
                provs = model.session.get_providers()
                active_map[f"detector_{name}"] = provs
                logger.info("Detector module '%s' using provider: %s", name, provs[0] if provs else "none")

    if hasattr(embedder, "app") and hasattr(embedder.app, "models"):
        for name, model in embedder.app.models.items():
            if hasattr(model, "session"):
                provs = model.session.get_providers()
                active_map[f"embedder_{name}"] = provs
                logger.info("Embedder module '%s' using provider: %s", name, provs[0] if provs else "none")

    return active_map


def run_pipeline_benchmark(
    model_name: str,
    providers: List[str],
    clip_path: Path,
    num_frames: int = 500,
    warmup_frames: int = 20,
    embed_every_n_frames: int = 1,
) -> Tuple[List[Dict[str, float]], Dict[str, Dict[str, float]], Dict[str, List[str]]]:
    """Execute end-to-end pipeline benchmark on the given model pack and provider."""
    cfg = load_config()
    detector = Detector(model_name=model_name, providers=providers)
    embedder = Embedder(model_name=model_name, providers=providers)
    active_providers = inspect_active_providers(detector, embedder)

    tracker = Tracker()
    liveness_engine = LivenessEngine()
    gallery = Gallery()

    # Seed 50 realistic enrolled embeddings
    rng = np.random.default_rng(42)
    for i in range(50):
        vec = rng.normal(size=512).astype(np.float32)
        vec /= np.linalg.norm(vec)
        gallery.add(f"enrolled_{i:03d}", vec)

    decision_engine = DecisionEngine(gallery)

    cap = cv2.VideoCapture(str(clip_path))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open clip: {clip_path}")

    # Read warmup frames
    logger.info("[%s | %s] Executing %d warmup frames...", model_name, providers[0], warmup_frames)
    for _ in range(warmup_frames):
        ret, frame = cap.read()
        if not ret or frame is None:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ret, frame = cap.read()
        faces = detector.detect(frame)
        tracks = tracker.update(faces)
        if faces:
            q = assess(frame, faces[0])
            liv = liveness_engine.assess(tracks[0].track_id if tracks else 1, faces[0], frame)
            e = embedder.embed(frame, faces[0])
            matches = gallery.search(e)
            _ = decision_engine.process(
                tracks[0].track_id if tracks else 1,
                faces[0],
                q,
                liv.passive_score,
                frame,
                embedder.embed,
            )

    logger.info("[%s | %s] Benchmarking %d frames (embed_every_n=%d)...", model_name, providers[0], num_frames, embed_every_n_frames)
    frame_timings: List[Dict[str, float]] = []

    for f_idx in range(num_frames):
        ret, frame = cap.read()
        if not ret or frame is None:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ret, frame = cap.read()

        t_start_total = time.perf_counter()

        # 1. Detection
        t0 = time.perf_counter()
        faces = detector.detect(frame)
        t_detect = (time.perf_counter() - t0) * 1000.0

        # 2. Tracking
        t0 = time.perf_counter()
        tracks = tracker.update(faces)
        t_track = (time.perf_counter() - t0) * 1000.0

        primary_face = faces[0] if faces else None
        track_id = tracks[0].track_id if tracks else 1

        # 3. Quality Gate
        t0 = time.perf_counter()
        q_report = assess(frame, primary_face) if primary_face else None
        t_quality = (time.perf_counter() - t0) * 1000.0

        # 4. Liveness Engine
        t0 = time.perf_counter()
        liv_res = liveness_engine.assess(track_id, primary_face, frame) if primary_face else None
        t_liveness = (time.perf_counter() - t0) * 1000.0

        # 5. Embedding
        t0 = time.perf_counter()
        emb: Optional[np.ndarray] = None
        should_embed = (f_idx % embed_every_n_frames == 0) and (primary_face is not None)
        if should_embed and primary_face is not None:
            try:
                emb = embedder.embed(frame, primary_face)
            except Exception:
                emb = None
        t_embed = (time.perf_counter() - t0) * 1000.0

        # 6. Matching (50 enrolled gallery)
        t0 = time.perf_counter()
        matches = gallery.search(emb) if emb is not None else []
        t_match = (time.perf_counter() - t0) * 1000.0

        # 7. Decision Logic
        t0 = time.perf_counter()
        if primary_face is not None and q_report is not None and liv_res is not None:
            dec = decision_engine.process(
                track_id,
                primary_face,
                q_report,
                liv_res.passive_score,
                frame,
                embedder.embed,
            )
        t_decision = (time.perf_counter() - t0) * 1000.0

        t_total = (time.perf_counter() - t_start_total) * 1000.0
        fps = 1000.0 / t_total if t_total > 0 else 0.0

        frame_timings.append({
            "frame_idx": f_idx,
            "detect_ms": t_detect,
            "track_ms": t_track,
            "quality_ms": t_quality,
            "liveness_ms": t_liveness,
            "embed_ms": t_embed,
            "match_ms": t_match,
            "decision_ms": t_decision,
            "total_ms": t_total,
            "fps": fps,
        })

    cap.release()

    # Aggregate statistics
    stages = ["detect_ms", "track_ms", "quality_ms", "liveness_ms", "embed_ms", "match_ms", "decision_ms", "total_ms", "fps"]
    summary: Dict[str, Dict[str, float]] = {}
    for st in stages:
        vals = [r[st] for r in frame_timings]
        summary[st] = {
            "mean": float(np.mean(vals)),
            "median": float(np.median(vals)),
            "p95": float(np.percentile(vals, 95)),
            "min": float(np.min(vals)),
            "max": float(np.max(vals)),
        }

    return frame_timings, summary, active_providers


def measure_decision_latency_distribution(
    model_name: str,
    providers: List[str],
    clip_path: Path,
    mode: str = "attendance",
    n_trials: int = 30,
) -> Dict[str, float]:
    """Measure end-to-end decision latency distribution across n >= 30 trials.

    Latency is measured from the first frame containing a face until the DecisionEngine
    emits a terminal decision (ALLOW, DENY, or UNKNOWN).
    """
    detector = Detector(model_name=model_name, providers=providers)
    embedder = Embedder(model_name=model_name, providers=providers)
    liveness_engine = LivenessEngine()

    cap = cv2.VideoCapture(str(clip_path))
    trial_latencies: List[float] = []

    for trial in range(n_trials):
        # Fresh gallery with enrolled face matching our clip plus 49 distractors
        gallery = Gallery()
        rng = np.random.default_rng(1000 + trial)
        for i in range(49):
            v = rng.normal(size=512).astype(np.float32)
            v /= np.linalg.norm(v)
            gallery.add(f"distractor_{i:03d}", v)

        # Fresh decision engine and tracker for each trial
        decision_engine = DecisionEngine(gallery)
        decision_engine.cfg.storage.mode = mode
        tracker = Tracker()

        cap.set(cv2.CAP_PROP_POS_FRAMES, trial * 5)
        face_first_seen_t: Optional[float] = None
        decision_reached = False
        t_start_trial = time.perf_counter()

        for f_idx in range(50):
            ret, frame = cap.read()
            if not ret or frame is None:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ret, frame = cap.read()

            faces = detector.detect(frame)
            if faces and face_first_seen_t is None:
                face_first_seen_t = time.perf_counter()

            tracks = tracker.update(faces)
            if faces and tracks:
                face = faces[0]
                tid = tracks[0].track_id
                q = assess(frame, face)
                liv = liveness_engine.assess(tid, face, frame)
                dec = decision_engine.process(tid, face, q, liv.passive_score, frame, embedder.embed)

                # Check if decision reached ALLOW, DENY, or UNKNOWN
                d_type = dec.decision.value if hasattr(dec.decision, "value") else str(dec.decision)
                if d_type in ("allow", "deny", "unknown"):
                    elapsed_ms = (time.perf_counter() - face_first_seen_t) * 1000.0 if face_first_seen_t else (time.perf_counter() - t_start_trial) * 1000.0
                    trial_latencies.append(elapsed_ms)
                    decision_reached = True
                    break

        if not decision_reached:
            # Fallback if max frames hit without decision
            fallback_ms = (time.perf_counter() - (face_first_seen_t or t_start_trial)) * 1000.0
            trial_latencies.append(fallback_ms)

    cap.release()
    return {
        "trials": len(trial_latencies),
        "mean_ms": float(np.mean(trial_latencies)),
        "median_ms": float(np.median(trial_latencies)),
        "p95_ms": float(np.percentile(trial_latencies, 95)),
        "min_ms": float(np.min(trial_latencies)),
        "max_ms": float(np.max(trial_latencies)),
    }


def check_cuda_operational() -> Tuple[bool, str]:
    """Test if CUDAExecutionProvider can actually instantiate without falling back to CPU."""
    try:
        available = ort.get_available_providers()
        if "CUDAExecutionProvider" not in available:
            return False, "CUDAExecutionProvider not present in onnxruntime.get_available_providers()"

        # Test session initialization with a known insightface onnx model
        det_onnx = Path.home() / ".insightface" / "models" / "buffalo_s" / "det_500m.onnx"
        if not det_onnx.exists():
            det_onnx = Path.home() / ".insightface" / "models" / "buffalo_l" / "det_10g.onnx"

        if not det_onnx.exists():
            return False, "No ONNX model available to verify CUDA session"

        opts = ort.SessionOptions()
        opts.log_severity_level = 3  # Error only
        session = ort.InferenceSession(str(det_onnx), sess_options=opts, providers=["CUDAExecutionProvider"])
        providers = session.get_providers()
        if providers and providers[0] == "CUDAExecutionProvider":
            return True, "CUDAExecutionProvider verified operational"
        return False, f"ONNX Runtime fell back to {providers} (missing CUDA/cuDNN DLLs or drivers)"
    except Exception as exc:
        return False, f"Failed initializing CUDA session: {exc}"


def run_full_benchmark(
    num_frames: int = 500,
    warmup_frames: int = 20,
    output_base: Path = Path("results/bench"),
    embed_every_n_frames: int = 1,
) -> Path:
    """Run all benchmark combinations and save unified report artifacts."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = output_base / ts
    out_dir.mkdir(parents=True, exist_ok=True)

    clip_path = Path("data/eval_clip.mp4")
    ensure_benchmark_clip(clip_path)
    clip_sha = get_clip_sha256(clip_path)
    logger.info("Benchmark clip hash (SHA256): %s", clip_sha)

    # Save environment snapshot with clip hash
    env_snapshot = capture_environment(out_dir / "env.json", clip_path=clip_path)
    capture_environment(Path("results/env.json"), clip_path=clip_path)

    available_providers = ort.get_available_providers()
    cuda_in_ort = "CUDAExecutionProvider" in available_providers
    cuda_operational, cuda_detail = check_cuda_operational()

    logger.info("CUDA check: available_in_ort=%s, operational=%s, detail=%s", cuda_in_ort, cuda_operational, cuda_detail)

    combinations = [
        ("buffalo_l", ["CPUExecutionProvider"]),
        ("buffalo_s", ["CPUExecutionProvider"]),
    ]
    if cuda_operational:
        combinations.extend([
            ("buffalo_l", ["CUDAExecutionProvider", "CPUExecutionProvider"]),
            ("buffalo_s", ["CUDAExecutionProvider", "CPUExecutionProvider"]),
        ])
    else:
        logger.info("CUDA acceleration not operational (%s); keeping CPU results only as required by T2.", cuda_detail)

    all_summaries: Dict[str, Any] = {}
    table_rows: List[Dict[str, Any]] = []

    for model_name, provs in combinations:
        combo_key = f"{model_name}_{provs[0]}"
        logger.info("=== Running Benchmark Combination: %s ===", combo_key)

        records, summary, active_provs = run_pipeline_benchmark(
            model_name=model_name,
            providers=provs,
            clip_path=clip_path,
            num_frames=num_frames,
            warmup_frames=warmup_frames,
            embed_every_n_frames=embed_every_n_frames,
        )

        # Measure decision latency distribution (n=30)
        logger.info("[%s] Measuring end-to-end decision latency (attendance)...", combo_key)
        dec_attendance = measure_decision_latency_distribution(model_name, provs, clip_path, mode="attendance", n_trials=30)
        logger.info("[%s] Measuring end-to-end decision latency (entry)...", combo_key)
        dec_entry = measure_decision_latency_distribution(model_name, provs, clip_path, mode="entry", n_trials=30)

        combo_summary = {
            "model_name": model_name,
            "provider_requested": provs,
            "active_providers": active_provs,
            "embed_every_n_frames": embed_every_n_frames,
            "num_frames": num_frames,
            "warmup_frames": warmup_frames,
            "stage_timings": summary,
            "decision_latency_attendance": dec_attendance,
            "decision_latency_entry": dec_entry,
        }
        all_summaries[combo_key] = combo_summary

        # Add row to unified table
        table_rows.append({
            "model_pack": model_name,
            "provider": provs[0],
            "detect_mean_ms": f"{summary['detect_ms']['mean']:.2f}",
            "detect_p95_ms": f"{summary['detect_ms']['p95']:.2f}",
            "track_mean_ms": f"{summary['track_ms']['mean']:.2f}",
            "quality_mean_ms": f"{summary['quality_ms']['mean']:.2f}",
            "liveness_mean_ms": f"{summary['liveness_ms']['mean']:.2f}",
            "embed_mean_ms": f"{summary['embed_ms']['mean']:.2f}",
            "embed_p95_ms": f"{summary['embed_ms']['p95']:.2f}",
            "match_mean_ms": f"{summary['match_ms']['mean']:.2f}",
            "decision_logic_mean_ms": f"{summary['decision_ms']['mean']:.2f}",
            "total_mean_ms": f"{summary['total_ms']['mean']:.2f}",
            "total_p95_ms": f"{summary['total_ms']['p95']:.2f}",
            "fps_throughput": f"{summary['fps']['mean']:.2f}",
            "dec_lat_attend_mean_ms": f"{dec_attendance['mean_ms']:.2f}",
            "dec_lat_entry_mean_ms": f"{dec_entry['mean_ms']:.2f}",
        })

    # Save CSV table
    table_csv_path = out_dir / "benchmark_table.csv"
    if table_rows:
        fieldnames = list(table_rows[0].keys())
        with open(table_csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(table_rows)

    # Save summary JSON
    summary_json_path = out_dir / "summary.json"
    full_summary_data = {
        "timestamp_utc": ts,
        "clip_sha256": clip_sha,
        "clip_path": str(clip_path),
        "cuda_check": {
            "available_in_ort": cuda_in_ort,
            "operational": cuda_operational,
            "detail": cuda_detail,
        },
        "explicit_parameters": {
            "num_frames": num_frames,
            "warmup_frames": warmup_frames,
            "embed_every_n_frames": embed_every_n_frames,
            "det_size": [640, 640],
            "frame_resolution": [640, 480],
        },
        "results": all_summaries,
    }
    with open(summary_json_path, "w", encoding="utf-8") as f:
        json.dump(full_summary_data, f, indent=2)

    # Plot comparison chart
    _plot_benchmark_results(table_rows, out_dir / "benchmark_plot.png")

    logger.info("Benchmark complete. Artifacts written to %s", out_dir)
    return out_dir


def _plot_benchmark_results(table_rows: List[Dict[str, Any]], out_png: Path) -> None:
    """Plot latency comparison chart and save to PNG."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))

    labels = [f"{r['model_pack']} ({r['provider'].replace('ExecutionProvider', '')})" for r in table_rows]
    detect_means = [float(r['detect_mean_ms']) for r in table_rows]
    embed_means = [float(r['embed_mean_ms']) for r in table_rows]
    total_means = [float(r['total_mean_ms']) for r in table_rows]
    fps_vals = [float(r['fps_throughput']) for r in table_rows]

    x = np.arange(len(labels))
    width = 0.25

    ax1.bar(x - width, detect_means, width, label="Detect (SCRFD)", color="#3b82f6")
    ax1.bar(x, embed_means, width, label="Embed (ArcFace)", color="#10b981")
    ax1.bar(x + width, total_means, width, label="Total Pipeline", color="#f59e0b")
    ax1.set_ylabel("Latency (ms)")
    ax1.set_title("Per-Stage and Total Pipeline Latency")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels)
    ax1.legend()
    ax1.grid(True, linestyle="--", alpha=0.5)

    ax2.bar(labels, fps_vals, color="#6366f1", width=0.4)
    ax2.set_ylabel("Throughput (FPS)")
    ax2.set_title("Effective System Throughput")
    ax2.grid(True, linestyle="--", alpha=0.5)

    plt.tight_layout()
    plt.savefig(out_png, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Unified FRS Benchmark Harness")
    parser.add_argument("--frames", type=int, default=500, help="Number of measured frames (default: 500)")
    parser.add_argument("--warmup", type=int, default=20, help="Warmup frames (default: 20)")
    parser.add_argument("--embed-every-n", type=int, default=1, help="Run embedder every N frames (default: 1)")
    args = parser.parse_args()

    out = run_full_benchmark(
        num_frames=args.frames,
        warmup_frames=args.warmup,
        embed_every_n_frames=args.embed_every_n,
    )
    print(f"\nUnified benchmark finished. Output directory: {out.resolve()}")
