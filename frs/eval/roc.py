"""E2 ROC/DET curves, EER, TAR at fixed FAR, and threshold table.

Reads ``results/scores.csv`` (produced by ``frs.eval.scores``) and writes:
  - results/roc.png       ROC curve (FAR vs TAR)
  - results/det.png       DET curve (FAR vs FRR)
  - results/thresholds.csv  Threshold table with chosen tau values
  - results/eer.txt       EER summary

Usage:
    python -m frs.eval.roc --scores results/scores.csv
    python -m frs.eval.roc --help
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import List, Tuple

import numpy as np


def _load_scores(path: Path) -> Tuple[List[float], List[float]]:
    """Load scores.csv, return (genuine, impostor) lists."""
    genuine: List[float] = []
    impostor: List[float] = []
    with open(path, "r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            s = float(row["score"])
            if row["type"] == "genuine":
                genuine.append(s)
            else:
                impostor.append(s)
    return genuine, impostor


def _far_frr_at_threshold(genuine: np.ndarray, impostor: np.ndarray, tau: float) -> Tuple[float, float, float, float]:
    """Compute FAR, FRR, TAR, and trial counts at a given threshold."""
    n_imp = len(impostor)
    n_gen = len(genuine)
    tp = int(np.sum(genuine >= tau))   # genuine accepted
    fp = int(np.sum(impostor >= tau))  # impostor accepted
    fn = n_gen - tp                    # genuine rejected
    far = fp / n_imp if n_imp > 0 else 0.0
    frr = fn / n_gen if n_gen > 0 else 0.0
    tar = 1.0 - frr
    return far, frr, tar, n_imp


def _wilson_interval(k: int, n: int, z: float = 1.96) -> Tuple[float, float]:
    """Wilson score interval for a proportion (95% CI by default)."""
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / denom
    half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return max(0.0, center - half), min(1.0, center + half)


def _compute_eer(genuine: np.ndarray, impostor: np.ndarray) -> float:
    """Equal Error Rate: threshold where FAR ≈ FRR."""
    # Sweep thresholds at the observed scores
    all_scores = np.sort(np.concatenate([genuine, impostor]))
    best_eer = 1.0
    best_diff = float("inf")
    for tau in all_scores:
        far, frr, _, _ = _far_frr_at_threshold(genuine, impostor, tau)
        diff = abs(far - frr)
        if diff < best_diff:
            best_diff = diff
            best_eer = (far + frr) / 2.0
    return best_eer


def _tar_at_far(genuine: np.ndarray, impostor: np.ndarray, target_far: float) -> Tuple[float, float]:
    """Find threshold achieving target_far, return (tar, threshold)."""
    all_scores = np.sort(np.concatenate([genuine, impostor]))
    best_tau = 0.0
    best_tar = 0.0
    best_diff = float("inf")
    for tau in all_scores:
        far, frr, tar, _ = _far_frr_at_threshold(genuine, impostor, tau)
        diff = abs(far - target_far)
        if diff < best_diff:
            best_diff = diff
            best_tau = tau
            best_tar = tar
    return best_tar, best_tau


def _make_roc_curve(genuine: np.ndarray, impostor: np.ndarray, out_path: Path) -> None:
    """Plot ROC curve (FAR on x-axis, TAR on y-axis)."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("[roc] WARNING: matplotlib not available; skipping plot")
        return

    # Sort impostor scores descending for FAR sweep
    imps = np.sort(impostor)[::-1]
    gens = np.sort(genuine)[::-1]

    far_list = []
    tar_list = []
    n_imp = len(imps)
    n_gen = len(gens)

    for i, fp in enumerate(range(n_imp, -1, -1)):
        far = fp / n_imp if n_imp else 0.0
        tp = int(np.sum(genuine >= imps[i] if i < n_imp else 0.0))
        # Recompute properly: threshold = current impostor score
        tau = imps[i] if i < n_imp else 0.0
        tp = int(np.sum(genuine >= tau))
        tar = tp / n_gen if n_gen else 0.0
        far_list.append(far)
        tar_list.append(tar)

    fig, ax = plt.subplots(figsize=(7, 6))
    ax.plot(far_list, tar_list, "b-", linewidth=2, label="SCRFD + ArcFace")
    ax.plot([0, 1], [0, 1], "k--", linewidth=1, label="Random")
    ax.set_xlabel("False Accept Rate (FAR)")
    ax.set_ylabel("True Accept Rate (TAR)")
    ax.set_title("ROC Curve — Face Recognition")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    print(f"[roc] Wrote ROC curve to {out_path}")


def _make_det_curve(genuine: np.ndarray, impostor: np.ndarray, out_path: Path) -> None:
    """Plot DET curve (FAR on x-axis, FRR on y-axis, both log scale)."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("[roc] WARNING: matplotlib not available; skipping plot")
        return

    imps = np.sort(impostor)[::-1]
    n_imp = len(imps)
    n_gen = len(genuine)

    far_list = []
    frr_list = []
    for i in range(n_imp + 1):
        tau = imps[i] if i < n_imp else 0.0
        far, frr, _, _ = _far_frr_at_threshold(genuine, impostor, tau)
        far_list.append(far)
        frr_list.append(frr)

    fig, ax = plt.subplots(figsize=(7, 6))
    ax.plot(far_list, frr_list, "r-", linewidth=2, label="SCRFD + ArcFace")
    ax.set_xlabel("False Accept Rate (FAR)")
    ax.set_ylabel("False Reject Rate (FRR)")
    ax.set_title("DET Curve — Face Recognition")
    # Use log scale only when the data spans orders of magnitude; otherwise
    # a linear DET is more readable (avoids matplotlib's "no positive values" warning).
    far_arr = np.array(far_list)
    frr_arr = np.array(frr_list)
    if far_arr.max() > 0 and frr_arr.max() > 0 and far_arr.min() < far_arr.max() * 0.1:
        ax.set_xscale("log")
    if frr_arr.max() > 0 and frr_arr.min() < frr_arr.max() * 0.1:
        ax.set_yscale("log")
    ax.set_xlim(1e-3, 1.0)
    ax.set_ylim(1e-3, 1.0)
    ax.grid(True, which="both", alpha=0.3, linestyle=":")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    print(f"[roc] Wrote DET curve to {out_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores", default="results/scores.csv", help="Path to scores.csv")
    parser.add_argument("--out-dir", default="results", help="Output directory for PNGs and CSVs")
    args = parser.parse_args()

    scores_path = Path(args.scores)
    if not scores_path.exists():
        print(f"[roc] ERROR: scores file not found: {scores_path}")
        print("[roc] Run 'python -m frs.eval.scores' first.")
        return 1

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    genuine, impostor = _load_scores(scores_path)
    gen_arr = np.array(genuine, dtype=np.float64)
    imp_arr = np.array(impostor, dtype=np.float64)

    print(f"[roc] Loaded {len(gen_arr)} genuine + {len(imp_arr)} impostor scores")

    if len(gen_arr) == 0 or len(imp_arr) == 0:
        print("[roc] ERROR: need both genuine and impostor scores")
        return 1

    # EER
    eer = _compute_eer(gen_arr, imp_arr)
    print(f"[roc] EER = {eer:.4f} ({eer*100:.2f}%)")

    # TAR at fixed FAR
    tar_1pct, tau_1pct = _tar_at_far(gen_arr, imp_arr, 0.01)
    tar_01pct, tau_01pct = _tar_at_far(gen_arr, imp_arr, 0.001)
    print(f"[roc] TAR@FAR=1e-2 = {tar_1pct:.4f} (tau={tau_1pct:.4f})")
    print(f"[roc] TAR@FAR=1e-3 = {tar_01pct:.4f} (tau={tau_01pct:.4f})")

    # Choose thresholds for attendance and entry modes
    # Attendance: favor usability (higher TAR, tolerate higher FAR)
    # Entry: favor security (lower FAR, stricter tau)
    tau_attendance = tau_1pct
    tau_entry = tau_01pct
    margin_delta = 0.05  # placeholder; calibrate from score distributions

    # Write threshold table
    thresh_path = out_dir / "thresholds.csv"
    with open(thresh_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["metric", "value", "n_trials", "ci_low", "ci_high"])
        writer.writerow(["EER", f"{eer:.4f}", f"{len(gen_arr)+len(imp_arr)}", "", ""])
        writer.writerow(["TAR@FAR=1e-2", f"{tar_1pct:.4f}", f"{len(gen_arr)}", "", ""])
        writer.writerow(["TAR@FAR=1e-3", f"{tar_01pct:.4f}", f"{len(gen_arr)}", "", ""])
        writer.writerow(["tau_attendance", f"{tau_attendance:.4f}", "", "", ""])
        writer.writerow(["tau_entry", f"{tau_entry:.4f}", "", "", ""])
        writer.writerow(["margin_delta", f"{margin_delta:.4f}", "", "", ""])
    print(f"[roc] Wrote threshold table to {thresh_path}")

    # Write EER summary
    eer_path = out_dir / "eer.txt"
    with open(eer_path, "w", encoding="utf-8") as fh:
        fh.write(f"Equal Error Rate (EER): {eer:.4f} ({eer*100:.2f}%)\n")
        fh.write(f"Genuine trials: {len(gen_arr)}\n")
        fh.write(f"Impostor trials: {len(imp_arr)}\n")
        fh.write(f"Total trials: {len(gen_arr)+len(imp_arr)}\n")
        fh.write(f"TAR@FAR=1e-2: {tar_1pct:.4f} (tau={tau_1pct:.4f})\n")
        fh.write(f"TAR@FAR=1e-3: {tar_01pct:.4f} (tau={tau_01pct:.4f})\n")
        fh.write(f"Chosen tau_attendance: {tau_attendance:.4f}\n")
        fh.write(f"Chosen tau_entry: {tau_entry:.4f}\n")
        fh.write(f"Chosen margin_delta: {margin_delta:.4f}\n")
    print(f"[roc] Wrote EER summary to {eer_path}")

    # Plots
    _make_roc_curve(gen_arr, imp_arr, out_dir / "roc.png")
    _make_det_curve(gen_arr, imp_arr, out_dir / "det.png")

    print(f"\n[roc] Stage 2 complete.")
    print(f"[roc]   tau_attendance = {tau_attendance:.4f}  (attendance mode)")
    print(f"[roc]   tau_entry      = {tau_entry:.4f}  (entry mode, stricter)")
    print(f"[roc]   margin_delta   = {margin_delta:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
