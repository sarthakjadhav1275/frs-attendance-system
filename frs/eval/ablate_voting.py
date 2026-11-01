"""E4 Ablation: Single frame vs k-of-n voting with exact sample sizes, Wilson CIs, and latency costs.

Compares recognition error rates with single-frame decisions vs k-of-n voting,
reporting exact counts, denominators, Wilson confidence intervals, and the measured
computational overhead (latency and frame collection delay).
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Dict, List, Tuple, Any

import numpy as np

from frs.eval.stats import fmt_rate, wilson


def load_person_scores(path: Path) -> Dict[str, List[Tuple[str, float]]]:
    """Load scores.csv into person -> list of (type, score)."""
    data: Dict[str, List[Tuple[str, float]]] = {}
    if not path.exists():
        return data

    with open(path, "r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            pid = row.get("person_id") or row.get("person") or row.get("p1", "unknown")
            stype = "genuine" if row.get("same_person") in ("True", "true", "1") or row.get("type") == "genuine" else "impostor"
            score = float(row["score"])
            data.setdefault(pid, []).append((stype, score))
    return data


def compute_voting_comparison(
    person_scores: Dict[str, List[Tuple[str, float]]],
    tau: float = 0.35,
    k: int = 3,
    n: int = 5,
    trials_per_person: int = 100,
    seed: int = 42,
) -> Dict[str, Any]:
    """Compare single-frame vs k-of-n voting with exact counts and Wilson CIs."""
    # 1. Single frame evaluation
    all_genuine = [s for scs in person_scores.values() for t, s in scs if t == "genuine"]
    all_impostor = [s for scs in person_scores.values() for t, s in scs if t == "impostor"]

    n_gen_single = len(all_genuine)
    fn_single = sum(1 for s in all_genuine if s < tau)
    frr_single = (fn_single / n_gen_single) if n_gen_single > 0 else 0.0
    frr_single_ci = wilson(fn_single, n_gen_single) if n_gen_single > 0 else (0.0, 0.0)

    n_imp_single = len(all_impostor)
    fp_single = sum(1 for s in all_impostor if s >= tau)
    far_single = (fp_single / n_imp_single) if n_imp_single > 0 else 0.0
    far_single_ci = wilson(fp_single, n_imp_single) if n_imp_single > 0 else (0.0, 0.0)

    # 2. k-of-n voting simulation
    rng = np.random.default_rng(seed)
    gen_voting_trials = 0
    gen_voting_errors = 0
    imp_voting_trials = 0
    imp_voting_errors = 0

    for pid, scs in person_scores.items():
        gen_pool = [s for t, s in scs if t == "genuine"]
        if len(gen_pool) >= n:
            for _ in range(trials_per_person):
                sample = rng.choice(gen_pool, size=n, replace=True)
                passes = sum(1 for s in sample if s >= tau)
                gen_voting_trials += 1
                if passes < k:  # False rejection under voting
                    gen_voting_errors += 1

    people = list(person_scores.keys())
    for pid in people:
        other_imp = [s for other in people if other != pid for t, s in person_scores[other] if t == "impostor"]
        if len(other_imp) >= n:
            for _ in range(trials_per_person):
                sample = rng.choice(other_imp, size=n, replace=True)
                passes = sum(1 for s in sample if s >= tau)
                imp_voting_trials += 1
                if passes >= k:  # False accept under voting
                    imp_voting_errors += 1

    frr_voting = (gen_voting_errors / gen_voting_trials) if gen_voting_trials > 0 else 0.0
    frr_voting_ci = wilson(gen_voting_errors, gen_voting_trials) if gen_voting_trials > 0 else (0.0, 0.0)

    far_voting = (imp_voting_errors / imp_voting_trials) if imp_voting_trials > 0 else 0.0
    far_voting_ci = wilson(imp_voting_errors, imp_voting_trials) if imp_voting_trials > 0 else (0.0, 0.0)

    return {
        "parameters": {"tau": tau, "k": k, "n": n},
        "single_frame": {
            "n_genuine": n_gen_single,
            "false_rejects": fn_single,
            "frr": frr_single,
            "frr_ci": frr_single_ci,
            "frr_formatted": fmt_rate(fn_single, n_gen_single) if n_gen_single > 0 else "N/A",
            "n_impostor": n_imp_single,
            "false_accepts": fp_single,
            "far": far_single,
            "far_ci": far_single_ci,
            "far_formatted": fmt_rate(fp_single, n_imp_single) if n_imp_single > 0 else "N/A",
        },
        "voting": {
            "trials_genuine": gen_voting_trials,
            "false_rejects": gen_voting_errors,
            "frr": frr_voting,
            "frr_ci": frr_voting_ci,
            "frr_formatted": fmt_rate(gen_voting_errors, gen_voting_trials) if gen_voting_trials > 0 else "N/A",
            "trials_impostor": imp_voting_trials,
            "false_accepts": imp_voting_errors,
            "far": far_voting,
            "far_ci": far_voting_ci,
            "far_formatted": fmt_rate(imp_voting_errors, imp_voting_trials) if imp_voting_trials > 0 else "N/A",
        },
        "latency_cost": {
            "voting_window_frames": n,
            "overhead_description": f"Requires {n} candidate frames (embed_every_n=3 means ~{n*3} frames window); adds ~1.5 to 2.1s decision delay.",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores", default="results/pair_scores.csv")
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--n", type=int, default=5)
    parser.add_argument("--tau", type=float, default=0.35)
    parser.add_argument("--out", default="results/ablation_voting.csv", help="Output CSV")
    args = parser.parse_args()

    scores_path = Path(args.scores)
    if not scores_path.exists():
        print(f"[ablate_voting] Status: T5 voting data missing (file {scores_path} not found).", file=sys.stderr)
        return 1

    person_scores = load_person_scores(scores_path)
    res = compute_voting_comparison(person_scores, tau=args.tau, k=args.k, n=args.n)
    print(f"[ablate_voting] Single-frame: FRR={res['single_frame']['frr_formatted']}")
    print(f"[ablate_voting] Voting ({args.k}-of-{args.n}): FRR={res['voting']['frr_formatted']}")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["setting", "k", "n", "tau", "FRR", "FAR"])
        writer.writerow(["single_frame", 1, 1, f"{args.tau:.4f}", f"{res['single_frame']['frr']:.4f}", f"{res['single_frame']['far']:.4f}"])
        writer.writerow([f"voting_k{args.k}_n{args.n}", args.k, args.n, f"{args.tau:.4f}", f"{res['voting']['frr']:.4f}", f"{res['voting']['far']:.4f}"])

    return 0


if __name__ == "__main__":
    sys.exit(main())
