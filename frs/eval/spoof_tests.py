"""E5 Presentation Attack Detection (PAD) protocol (ISO/IEC 30107-3).

Evaluates liveness detection against presentation attacks:
  - Print attack (printed photo on paper / cardboard)
  - Phone replay (screen replay of still image or video)
  - Tablet replay (larger screen replay)
  - Mask attack (where available)

Metrics computed:
  - APCER (Attack Presentation Classification Error Rate) per attack type:
    Proportion of attack presentations incorrectly classified as bona fide (live).
  - Worst-Case APCER: max_i(APCER_i) across all attack species.
  - BPCER (Bona Fide Presentation Classification Error Rate):
    Proportion of bona fide (live) presentations incorrectly classified as attacks.
  - Wilson 95% confidence intervals for all error rates.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

import numpy as np

from frs.eval.stats import fmt_rate, wilson


def check_pad_dataset(manifest_path: Path) -> Tuple[bool, str, Dict[str, Any]]:
    """Check existence and sufficiency of PAD dataset."""
    if not manifest_path.exists():
        msg = "T4 blocked on PAD dataset: need print, replay, and mask attack samples. No dataset found at " + str(manifest_path)
        return False, msg, {}

    rows: List[Dict[str, str]] = []
    with open(manifest_path, "r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for r in reader:
            rows.append(r)

    if not rows:
        return False, "T4 blocked on PAD dataset: manifest is empty.", {}

    subjects = set(r.get("subject_id", "") for r in rows if r.get("subject_id"))
    attacks: Dict[str, int] = {}
    for r in rows:
        atype = r.get("attack_type", "unknown")
        attacks[atype] = attacks.get(atype, 0) + 1

    stats = {
        "total_attempts": len(rows),
        "num_subjects": len(subjects),
        "attacks": attacks,
    }

    if len(subjects) < 5 or any(count < 20 for count in attacks.values()):
        msg = (
            f"T4 blocked on PAD dataset: insufficient samples. "
            f"Found {len(rows)} attempts across {len(subjects)} subjects. "
            f"Protocol target is >= 60 attempts per species across >= 5 subjects."
        )
        return False, msg, stats

    return True, f"PAD dataset valid with {len(rows)} attempts.", stats


def calculate_pad_metrics(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Calculate APCER per species, Worst-Case APCER, and BPCER with Wilson 95% CIs."""
    bona_fide = [r for r in records if r.get("attack_type") in ("bona_fide", "live", "genuine", None)]
    attacks = [r for r in records if r.get("attack_type") not in ("bona_fide", "live", "genuine", None)]

    # 1. BPCER (Bona fide presentations classified as attack)
    n_bf = len(bona_fide)
    k_bf_err = sum(
        1 for r in bona_fide
        if str(r.get("liveness_decision", "")).lower() in ("deny", "fake", "spoof", "0", "false")
    )
    bpcer = (k_bf_err / n_bf) if n_bf > 0 else 0.0
    bpcer_ci = wilson(k_bf_err, n_bf) if n_bf > 0 else (0.0, 0.0)

    # 2. APCER per attack species
    species_map: Dict[str, List[Dict[str, Any]]] = {}
    for a in attacks:
        species = a.get("attack_type", "unknown")
        species_map.setdefault(species, []).append(a)

    apcer_by_species: Dict[str, Dict[str, Any]] = {}
    for sp_name, sp_records in species_map.items():
        n_sp = len(sp_records)
        # APCER: attack presentation accepted as live
        k_sp_err = sum(
            1 for r in sp_records
            if str(r.get("liveness_decision", "")).lower() in ("allow", "live", "1", "true")
        )
        rate = (k_sp_err / n_sp) if n_sp > 0 else 0.0
        ci = wilson(k_sp_err, n_sp) if n_sp > 0 else (0.0, 0.0)
        apcer_by_species[sp_name] = {
            "attempts": n_sp,
            "false_accepts": k_sp_err,
            "apcer": rate,
            "apcer_95ci": ci,
            "formatted": fmt_rate(k_sp_err, n_sp) if n_sp > 0 else "N/A",
        }

    # 3. Worst-case APCER
    if apcer_by_species:
        worst_species = max(apcer_by_species.keys(), key=lambda k: apcer_by_species[k]["apcer"])
        worst_apcer = apcer_by_species[worst_species]["apcer"]
        worst_ci = apcer_by_species[worst_species]["apcer_95ci"]
    else:
        worst_species = "none"
        worst_apcer = 0.0
        worst_ci = (0.0, 0.0)

    # Security recommendation wording
    warning = None
    if worst_apcer > 0.01:
        warning = "not suitable for unattended security without additional hardware (for example a near-infrared camera)"

    return {
        "bona_fide_attempts": n_bf,
        "bpcer": bpcer,
        "bpcer_95ci": bpcer_ci,
        "bpcer_formatted": fmt_rate(k_bf_err, n_bf) if n_bf > 0 else "N/A",
        "apcer_by_species": apcer_by_species,
        "worst_case_species": worst_species,
        "worst_case_apcer": worst_apcer,
        "worst_case_apcer_95ci": worst_ci,
        "security_warning": warning,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default="data/eval/spoof/spoof_manifest.csv")
    parser.add_argument("--out-dir", default="results/pad")
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    valid, message, stats = check_pad_dataset(manifest_path)
    if not valid:
        print(f"[pad] {message}", file=sys.stderr)
        return 1

    print(f"[pad] {message}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
