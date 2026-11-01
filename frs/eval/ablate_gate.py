"""E3 Ablation: Quality gate ON vs OFF with exact sample sizes and Wilson CIs.

Runs the recognition pipeline with and without the quality gate on evaluation data,
measuring FRR and rejection rate per condition with counts, denominators, and 95% CIs.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Dict, List, Tuple, Any

from frs.eval.stats import fmt_rate, wilson


def load_scores_by_condition(path: Path) -> Dict[str, List[Tuple[str, float]]]:
    """Load scores CSV, returning condition -> list of (type, score)."""
    data: Dict[str, List[Tuple[str, float]]] = {}
    if not path.exists():
        return data

    with open(path, "r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            cond = row.get("condition", "overall")
            stype = "genuine" if row.get("same_person") in ("True", "true", "1") or row.get("type") == "genuine" else "impostor"
            score = float(row["score"])
            data.setdefault(cond, []).append((stype, score))
    return data


def compute_rates_with_ci(scores: List[Tuple[str, float]], tau: float) -> Dict[str, Any]:
    """Compute FRR and FAR with exact counts and Wilson 95% CIs."""
    genuine = [s for t, s in scores if t == "genuine"]
    impostor = [s for t, s in scores if t == "impostor"]

    n_gen = len(genuine)
    fn = sum(1 for s in genuine if s < tau)
    frr = (fn / n_gen) if n_gen > 0 else 0.0
    frr_ci = wilson(fn, n_gen) if n_gen > 0 else (0.0, 0.0)

    n_imp = len(impostor)
    fp = sum(1 for s in impostor if s >= tau)
    far = (fp / n_imp) if n_imp > 0 else 0.0
    far_ci = wilson(fp, n_imp) if n_imp > 0 else (0.0, 0.0)

    return {
        "n_genuine": n_gen,
        "fn_count": fn,
        "frr": frr,
        "frr_95ci": frr_ci,
        "frr_formatted": fmt_rate(fn, n_gen) if n_gen > 0 else "N/A",
        "n_impostor": n_imp,
        "fp_count": fp,
        "far": far,
        "far_95ci": far_ci,
        "far_formatted": fmt_rate(fp, n_imp) if n_imp > 0 else "N/A",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores", default="results/scores_baseline.csv", help="Baseline without gate")
    parser.add_argument("--gate", default="results/scores_gate_on.csv", help="With quality gate")
    parser.add_argument("--tau", type=float, default=0.35, help="Decision threshold")
    parser.add_argument("--out", default="results/ablation_gate.csv", help="Output CSV")
    args = parser.parse_args()

    baseline_path = Path(args.scores)
    gated_path = Path(args.gate)

    if not baseline_path.exists() or not gated_path.exists():
        print(f"[ablate_gate] Status: T5 ablation data missing (need baseline and gated score files).", file=sys.stderr)
        return 1

    baseline = load_scores_by_condition(baseline_path)
    gated = load_scores_by_condition(gated_path)

    all_conds = sorted(set(baseline.keys()) | set(gated.keys()))
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "condition",
            "base_fn_gen", "base_frr", "base_frr_ci_lo", "base_frr_ci_hi",
            "gated_fn_gen", "gated_frr", "gated_frr_ci_lo", "gated_frr_ci_hi",
        ])
        for c in all_conds:
            b_res = compute_rates_with_ci(baseline.get(c, []), args.tau)
            g_res = compute_rates_with_ci(gated.get(c, []), args.tau)
            writer.writerow([
                c,
                f"{b_res['fn_count']}/{b_res['n_genuine']}", f"{b_res['frr']:.4f}", f"{b_res['frr_95ci'][0]:.4f}", f"{b_res['frr_95ci'][1]:.4f}",
                f"{g_res['fn_count']}/{g_res['n_genuine']}", f"{g_res['frr']:.4f}", f"{g_res['frr_95ci'][0]:.4f}", f"{g_res['frr_95ci'][1]:.4f}",
            ])
            print(f"[ablate_gate] {c}: Baseline FRR={b_res['frr_formatted']} -> Gated FRR={g_res['frr_formatted']}")

    print(f"[ablate_gate] Wrote ablation table to {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
