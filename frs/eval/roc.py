"""E2 Verification analysis: ROC/DET curves, d' (d-prime), EER, and calibration metrics.

Formula for d-prime:
    d' = (mu_g - mu_i) / sqrt((sd_g^2 + sd_i^2) / 2)
Reported separately for:
  - Same-session genuine pairs (optimistic)
  - Cross-session genuine pairs (realistic; used for calibration)
Includes 95% non-parametric bootstrap confidence interval for d'.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from frs.eval.stats import bootstrap_ci, fmt_rate, wilson


def compute_d_prime(genuine_scores: np.ndarray, impostor_scores: np.ndarray) -> float:
    """Compute d-prime between genuine and impostor score distributions."""
    if len(genuine_scores) == 0 or len(impostor_scores) == 0:
        return 0.0
    mu_g = float(np.mean(genuine_scores))
    mu_i = float(np.mean(impostor_scores))
    var_g = float(np.var(genuine_scores, ddof=1)) if len(genuine_scores) > 1 else 0.0
    var_i = float(np.var(impostor_scores, ddof=1)) if len(impostor_scores) > 1 else 0.0
    pooled_sd = np.sqrt((var_g + var_i) / 2.0)
    if pooled_sd <= 1e-9:
        return 0.0
    return float((mu_g - mu_i) / pooled_sd)


def d_prime_bootstrap_ci(
    genuine: np.ndarray,
    impostor: np.ndarray,
    n_boot: int = 1000,
    seed: int = 42,
) -> Tuple[float, float]:
    """Calculate 95% bootstrap CI for d-prime."""
    if len(genuine) < 2 or len(impostor) < 2:
        return 0.0, 0.0

    rng = np.random.default_rng(seed)
    boot_vals = []
    n_g, n_i = len(genuine), len(impostor)
    for _ in range(n_boot):
        g_sample = rng.choice(genuine, size=n_g, replace=True)
        i_sample = rng.choice(impostor, size=n_i, replace=True)
        boot_vals.append(compute_d_prime(g_sample, i_sample))

    lo = float(np.percentile(boot_vals, 2.5))
    hi = float(np.percentile(boot_vals, 97.5))
    return lo, hi


def compute_roc_curve(
    genuine: np.ndarray,
    impostor: np.ndarray,
    taus: Optional[np.ndarray] = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Compute FAR, TAR, and empirical AUC across thresholds."""
    if taus is None:
        taus = np.linspace(0.0, 1.0, 101)

    n_g = len(genuine)
    n_i = len(impostor)
    if n_g == 0 or n_i == 0:
        return np.zeros_like(taus), np.zeros_like(taus), taus, 0.0

    fars = np.zeros(len(taus))
    tars = np.zeros(len(taus))

    for idx, tau in enumerate(taus):
        tp = np.sum(genuine >= tau)
        fp = np.sum(impostor >= tau)
        tars[idx] = tp / n_g
        fars[idx] = fp / n_i

    # Trapezoidal AUC: integrate TAR over FAR (from FAR=0 to FAR=1)
    # Sort by increasing FAR
    sort_idx = np.argsort(fars)
    auc = float(np.trapezoid(tars[sort_idx], fars[sort_idx]))
    return fars, tars, taus, auc


def compute_eer(fars: np.ndarray, tars: np.ndarray, taus: np.ndarray) -> Tuple[float, float]:
    """Find Equal Error Rate (where FAR == FRR = 1 - TAR)."""
    frrs = 1.0 - tars
    diffs = np.abs(fars - frrs)
    best_idx = int(np.argmin(diffs))
    eer = float((fars[best_idx] + frrs[best_idx]) / 2.0)
    tau_eer = float(taus[best_idx])
    return eer, tau_eer


def analyze_pair_scores(
    pair_csv_path: Path,
    out_dir: Path,
) -> Dict[str, Any]:
    """Analyze pair scores and output curves, summary JSON, and plots."""
    out_dir.mkdir(parents=True, exist_ok=True)

    same_session_gen: List[float] = []
    cross_session_gen: List[float] = []
    impostor: List[float] = []

    with open(pair_csv_path, "r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            score = float(row["score"])
            is_same_person = row.get("same_person", "").lower() in ("true", "1") or row.get("type") == "genuine"
            is_same_session = row.get("same_session", "").lower() in ("true", "1")

            if is_same_person:
                if is_same_session:
                    same_session_gen.append(score)
                else:
                    cross_session_gen.append(score)
            else:
                impostor.append(score)

    g_same = np.array(same_session_gen, dtype=np.float32)
    g_cross = np.array(cross_session_gen, dtype=np.float32)
    imp = np.array(impostor, dtype=np.float32)

    # Use cross-session as primary genuine if available, else same-session
    primary_gen = g_cross if len(g_cross) > 0 else g_same

    d_prime_same = compute_d_prime(g_same, imp) if len(g_same) > 0 else None
    d_prime_same_ci = d_prime_bootstrap_ci(g_same, imp) if len(g_same) > 1 else None

    d_prime_cross = compute_d_prime(g_cross, imp) if len(g_cross) > 0 else None
    d_prime_cross_ci = d_prime_bootstrap_ci(g_cross, imp) if len(g_cross) > 1 else None

    fars, tars, taus, auc = compute_roc_curve(primary_gen, imp)
    eer, tau_eer = compute_eer(fars, tars, taus)

    summary = {
        "n_genuine_same_session": len(g_same),
        "n_genuine_cross_session": len(g_cross),
        "n_impostor": len(imp),
        "d_prime_same_session": d_prime_same,
        "d_prime_same_session_95ci": d_prime_same_ci,
        "d_prime_cross_session": d_prime_cross,
        "d_prime_cross_session_95ci": d_prime_cross_ci,
        "auc": auc,
        "eer": eer,
        "tau_eer": tau_eer,
    }

    # Plot ROC and DET
    _plot_curves(fars, tars, out_dir / "roc.png", out_dir / "det.png")
    return summary


def _plot_curves(fars: np.ndarray, tars: np.ndarray, roc_path: Path, det_path: Path) -> None:
    """Plot ROC and DET curves."""
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.plot(fars, tars, label="ROC Curve", color="#2563eb", lw=2)
    ax.plot([0, 1], [0, 1], "k--", alpha=0.5, label="Random")
    ax.set_xlabel("False Accept Rate (FAR)")
    ax.set_ylabel("True Accept Rate (TAR)")
    ax.set_title("Verification ROC Curve")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(roc_path, dpi=150)
    plt.close(fig)

    fig2, ax2 = plt.subplots(figsize=(6, 5))
    frrs = np.clip(1.0 - tars, 1e-4, 1.0)
    fars_clipped = np.clip(fars, 1e-4, 1.0)
    ax2.plot(fars_clipped, frrs, color="#dc2626", lw=2)
    ax2.set_xlabel("False Accept Rate (FAR)")
    ax2.set_ylabel("False Reject Rate (FRR)")
    ax2.set_title("Detection Error Tradeoff (DET) Curve")
    ax2.set_xscale("log")
    ax2.set_yscale("log")
    ax2.grid(True, which="both", alpha=0.3)
    fig2.tight_layout()
    fig2.savefig(det_path, dpi=150)
    plt.close(fig2)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores", default="results/pair_scores.csv", help="Input pair scores CSV")
    parser.add_argument("--out-dir", default="results/ident", help="Output directory")
    args = parser.parse_args()

    in_path = Path(args.scores)
    if not in_path.exists():
        print(f"[roc] Error: Scores file not found: {in_path}", file=sys.stderr)
        return 1

    summary = analyze_pair_scores(in_path, Path(args.out_dir))
    print(f"[roc] Summary: {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
