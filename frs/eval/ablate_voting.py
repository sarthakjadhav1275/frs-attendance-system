"""E4 Ablation: Single frame vs k-of-n voting.

Compares recognition accuracy with single-frame decisions vs k-of-n voting
on the same evaluation data.

Usage:
    python -m frs.eval.ablate_voting --scores results/scores.csv --k 3 --n 5
    python -m frs.eval.ablate_voting --help
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Dict, List

import numpy as np


def _load_scores(path: Path) -> Dict[str, List[float]]:
    """Load scores.csv, return person -> list of scores."""
    # This expects scores.csv with columns: person, type, score
    # (genuine pairs have same person, impostor pairs have different)
    data: Dict[str, List[float]] = {}
    with open(path, "r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            # We need person_id for each score; assume it's in the CSV
            person = row.get("person", "unknown")
            data.setdefault(person, []).append((row["type"], float(row["score"])))
    return data


def _single_frame_rates(person_scores: Dict[str, List[float]], tau: float) -> tuple:
    """Compute FRR/FAR for single-frame decisions."""
    # For single-frame, we just threshold each score
    genuine = [s for scores in person_scores.values() for t, s in scores if t == "genuine"]
    impostor = [s for scores in person_scores.values() for t, s in scores if t == "impostor"]
    if not genuine or not impostor:
        return 0.0, 0.0
    fn = sum(1 for s in genuine if s < tau)
    fp = sum(1 for s in impostor if s >= tau)
    return fn / len(genuine), fp / len(impostor)


def _voting_rates(person_scores: Dict[str, List[float]], tau: float, k: int, n: int) -> tuple:
    """Simulate k-of-n voting by sampling n scores per person and requiring k matches.

    Since we don't have temporal sequences, we simulate: for each person,
    draw n scores from their genuine pool and n from impostor pool, check if
    >=k pass threshold.
    """
    rng = np.random.default_rng(42)
    genuine_trials = 0
    genuine_passes = 0
    impostor_trials = 0
    impostor_passes = 0

    # Build pools
    genuine_pool = {p: [s for t, s in scores if t == "genuine"] for p, scores in person_scores.items()}
    impostor_pool = {p: [s for t, s in scores if t == "impostor"] for p, scores in person_scores.items()}

    # Genuine trials: each person vs their own scores
    for person, gen_scores in genuine_pool.items():
        if len(gen_scores) < n:
            continue
        for _ in range(100):  # 100 voting trials per person
            sample = rng.choice(gen_scores, size=n, replace=True)
            passes = sum(1 for s in sample if s >= tau)
            genuine_trials += 1
            if passes >= k:
                genuine_passes += 1

    # Impostor trials: each person vs other people's scores
    people = list(person_scores.keys())
    for person in people:
        other_scores = []
        for other in people:
            if other == person:
                continue
            other_scores.extend([s for t, s in person_scores[other] if t == "impostor"])
        if len(other_scores) < n:
            continue
        for _ in range(100):
            sample = rng.choice(other_scores, size=n, replace=True)
            passes = sum(1 for s in sample if s >= tau)
            impostor_trials += 1
            if passes >= k:
                impostor_passes += 1

    frr = 1 - (genuine_passes / genuine_trials) if genuine_trials else 0.0
    far = impostor_passes / impostor_trials if impostor_trials else 0.0
    return frr, far


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scores", required=True, help="Scores CSV with person_id column")
    parser.add_argument("--k", type=int, default=3, help="k in k-of-n voting")
    parser.add_argument("--n", type=int, default=5, help="n in k-of-n voting")
    parser.add_argument("--tau", type=float, default=0.35, help="Decision threshold")
    parser.add_argument("--out", default="results/ablation_voting.csv", help="Output CSV")
    args = parser.parse_args()

    scores_path = Path(args.scores)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if not scores_path.exists():
        print(f"[ablate_voting] ERROR: scores file not found: {scores_path}")
        return 1

    person_scores = _load_scores(scores_path)

    frr_1, far_1 = _single_frame_rates(person_scores, args.tau)
    frr_v, far_v = _voting_rates(person_scores, args.tau, args.k, args.n)

    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["setting", "k", "n", "tau", "FRR", "FAR"])
        writer.writerow(["single_frame", 1, 1, f"{args.tau:.4f}", f"{frr_1:.4f}", f"{far_1:.4f}"])
        writer.writerow([f"voting_k{args.k}_n{args.n}", args.k, args.n, f"{args.tau:.4f}", f"{frr_v:.4f}", f"{far_v:.4f}"])

    print(f"[ablate_voting] Single frame: FRR={frr_1:.4f} FAR={far_1:.4f}")
    print(f"[ablate_voting] Voting k={args.k}/n={args.n}: FRR={frr_v:.4f} FAR={far_v:.4f}")
    print(f"[ablate_voting] Wrote to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())