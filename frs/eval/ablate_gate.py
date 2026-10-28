"""E3 Ablation: Quality gate ON vs OFF.

Runs the recognition pipeline with and without the quality gate on the same
evaluation data, measuring FRR and rejection rate per condition.

Usage:
    python -m frs.eval.ablate_gate --scores results/scores.csv --gate results/scores_gate_on.csv
    python -m frs.eval.ablate_gate --help
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Dict, List

import numpy as np


def _load_scores(path: Path) -> Dict[str, List[float]]:
    """Load scores.csv, return dict of condition -> list of (type, score)."""
    data: Dict[str, List[tuple]] = {}
    with open(path, "r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            # Assume metadata columns are present: condition, type, score
            cond = row.get("condition", "unknown")
            data.setdefault(cond, []).append((row["type"], float(row["score"])))
    return data


def _compute_rates(genuine: List[float], impostor: List[float], tau: float) -> tuple:
    """Compute FRR, FAR, and rejection rate at threshold tau."""
    if not genuine or not impostor:
        return 0.0, 0.0, 0.0
    n_gen = len(genuine)
    n_imp = len(impostor)
    fn = sum(1 for s in genuine if s < tau)
    fp = sum(1 for s in impostor if s >= tau)
    frr = fn / n_gen
    far = fp / n_imp
    rejection_rate = (fn + (n_imp - fp)) / (n_gen + n_imp)  # total rejected / total
    return frr, far, rejection_rate


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores", required=True, help="Scores CSV without quality gate (baseline)")
    parser.add_argument("--gate", required=True, help="Scores CSV with quality gate enabled")
    parser.add_argument("--tau", type=float, default=0.35, help="Decision threshold")
    parser.add_argument("--out", default="results/ablation_gate.csv", help="Output CSV")
    args = parser.parse_args()

    scores_path = Path(args.scores)
    gate_path = Path(args.gate)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if not scores_path.exists() or not gate_path.exists():
        print(f"[ablate_gate] ERROR: one or both score files not found")
        return 1

    baseline = _load_scores(scores_path)
    gated = _load_scores(gate_path)

    all_conditions = sorted(set(baseline.keys()) | set(gated.keys()))

    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["condition", "n_genuine", "n_impostor",
                         "frr_baseline", "far_baseline", "rej_baseline",
                         "frr_gated", "far_gated", "rej_gated",
                         "delta_frr", "delta_far", "delta_rej"])

        for cond in all_conditions:
            base = baseline.get(cond, [])
            gate = gated.get(cond, [])

            base_gen = [s for t, s in base if t == "genuine"]
            base_imp = [s for t, s in base if t == "impostor"]
            gate_gen = [s for t, s in gate if t == "genuine"]
            gate_imp = [s for t, s in gate if t == "impostor"]

            frr_b, far_b, rej_b = _compute_rates(base_gen, base_imp, args.tau)
            frr_g, far_g, rej_g = _compute_rates(gate_gen, gate_imp, args.tau)

            writer.writerow([
                cond,
                len(base_gen), len(base_imp),
                f"{frr_b:.4f}", f"{far_b:.4f}", f"{rej_b:.4f}",
                f"{frr_g:.4f}", f"{far_g:.4f}", f"{rej_g:.4f}",
                f"{frr_g - frr_b:.4f}", f"{far_g - far_b:.4f}", f"{rej_g - rej_b:.4f}",
            ])
            print(f"[ablate_gate] {cond}: FRR {frr_b:.3f}->{frr_g:.3f} FAR {far_b:.3f}->{far_g:.3f} Rej {rej_b:.3f}->{rej_g:.3f}")

    print(f"[ablate_gate] Wrote ablation table to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())