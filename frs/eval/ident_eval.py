"""Open-set identification evaluation harness (FNIR & FPIR across gallery sizes).

Evaluates open-set identification across gallery sizes N in [10, 20, 30, 50]:
- Splits identities into enrolled (gallery) and non-enrolled (impostor probes).
- Genuine probes: identity is in gallery.
  Match correct if top-1 predicted identity == probe identity and top score >= tau.
  FNIR(tau) = 1 - (correct genuine / total genuine attempts).
- Impostor probes: identity NOT in gallery.
  FPIR(tau) = (impostor probes with top score >= tau) / total impostor attempts.
- Generates proposed_thresholds.yaml (does NOT edit config.yaml directly).
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml

from frs.eval.stats import fmt_rate, rule_of_three, wilson


def evaluate_open_set(
    gallery_embs: Dict[str, List[np.ndarray]],
    probe_enrolled: List[Tuple[str, np.ndarray]],
    probe_unenrolled: List[Tuple[str, np.ndarray]],
    taus: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray]:
    """Compute FNIR and FPIR across thresholds tau for one gallery split."""
    # Build stacked gallery matrix and corresponding label list
    labels = []
    matrix_list = []
    for pid, embs in gallery_embs.items():
        for e in embs:
            labels.append(pid)
            matrix_list.append(e)

    if not matrix_list:
        return np.ones_like(taus), np.zeros_like(taus)

    gallery_mat = np.stack(matrix_list, axis=0)  # (G, 512)
    labels_arr = np.array(labels)

    # Evaluate genuine probes
    fnir = np.zeros(len(taus))
    n_gen = len(probe_enrolled)
    if n_gen > 0:
        p_mat = np.stack([p[1] for p in probe_enrolled], axis=0)  # (P_g, 512)
        true_labels = [p[0] for p in probe_enrolled]
        sims = p_mat @ gallery_mat.T  # (P_g, G)
        top_indices = np.argmax(sims, axis=1)
        top_scores = np.max(sims, axis=1)
        top_preds = labels_arr[top_indices]

        for t_idx, tau in enumerate(taus):
            correct = sum(
                1 for i in range(n_gen)
                if top_scores[i] >= tau and top_preds[i] == true_labels[i]
            )
            fnir[t_idx] = 1.0 - (correct / n_gen)
    else:
        fnir = np.ones(len(taus))

    # Evaluate unenrolled probes (impostors)
    fpir = np.zeros(len(taus))
    n_imp = len(probe_unenrolled)
    if n_imp > 0:
        imp_mat = np.stack([p[1] for p in probe_unenrolled], axis=0)  # (P_i, 512)
        imp_sims = imp_mat @ gallery_mat.T  # (P_i, G)
        top_imp_scores = np.max(imp_sims, axis=1)

        for t_idx, tau in enumerate(taus):
            accepted = np.sum(top_imp_scores >= tau)
            fpir[t_idx] = accepted / n_imp
    else:
        fpir = np.zeros(len(taus))

    return fnir, fpir


def run_identification_experiment(
    person_embeddings: Dict[str, Dict[str, List[np.ndarray]]],
    gallery_sizes: List[int],
    n_splits: int = 20,
    out_dir: Optional[Path] = None,
    seed: int = 42,
) -> Dict[str, Any]:
    """Run open-set identification experiment across gallery sizes N."""
    rng = np.random.default_rng(seed)
    all_persons = sorted(person_embeddings.keys())
    taus = np.linspace(0.0, 1.0, 101)

    results_by_N: Dict[int, Dict[str, Any]] = {}

    for N in gallery_sizes:
        if len(all_persons) < N + 2:
            continue

        fnir_runs = np.zeros((n_splits, len(taus)))
        fpir_runs = np.zeros((n_splits, len(taus)))

        for split in range(n_splits):
            shuffled = rng.permutation(all_persons)
            enrolled_ids = shuffled[:N]
            unenrolled_ids = shuffled[N:]

            gallery_embs: Dict[str, List[np.ndarray]] = {}
            probe_enrolled: List[Tuple[str, np.ndarray]] = []
            probe_unenrolled: List[Tuple[str, np.ndarray]] = []

            for pid in enrolled_ids:
                sessions = person_embeddings[pid]
                sess_keys = sorted(sessions.keys())
                # First session to gallery, subsequent sessions to probes
                gallery_embs[pid] = sessions[sess_keys[0]]
                for s_key in sess_keys[1:]:
                    for e in sessions[s_key]:
                        probe_enrolled.append((pid, e))

            for pid in unenrolled_ids:
                sessions = person_embeddings[pid]
                for s_key, embs in sessions.items():
                    for e in embs:
                        probe_unenrolled.append((pid, e))

            fnir, fpir = evaluate_open_set(gallery_embs, probe_enrolled, probe_unenrolled, taus)
            fnir_runs[split] = fnir
            fpir_runs[split] = fpir

        results_by_N[N] = {
            "fnir_mean": np.mean(fnir_runs, axis=0).tolist(),
            "fnir_std": np.std(fnir_runs, axis=0).tolist(),
            "fpir_mean": np.mean(fpir_runs, axis=0).tolist(),
            "fpir_std": np.std(fpir_runs, axis=0).tolist(),
            "taus": taus.tolist(),
        }

    # Propose thresholds based on largest evaluated gallery
    proposed = propose_thresholds(results_by_N, taus)

    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        # Write proposed thresholds YAML
        with open(out_dir / "proposed_thresholds.yaml", "w", encoding="utf-8") as f:
            yaml.dump(proposed, f, sort_keys=False)

        # Plot FPIR vs N at representative thresholds
        _plot_fpir_vs_N(results_by_N, out_dir / "fnir_fpir_vs_N.png")

    return {
        "gallery_results": results_by_N,
        "proposed_thresholds": proposed,
    }


def propose_thresholds(results_by_N: Dict[int, Dict[str, Any]], taus: np.ndarray) -> Dict[str, Any]:
    """Pick proposed thresholds for attendance and entry."""
    if not results_by_N:
        return {
            "note": "Uncalibrated default thresholds; evaluation blocked on multi-session dataset.",
            "thresholds": {
                "tau_attendance": 0.35,
                "tau_entry": 0.50,
                "margin_delta": 0.05,
            },
        }

    largest_N = max(results_by_N.keys())
    fpir = np.array(results_by_N[largest_N]["fpir_mean"])
    fnir = np.array(results_by_N[largest_N]["fnir_mean"])

    # Attendance: FPIR <= 0.01 (1%)
    attend_indices = np.where(fpir <= 0.01)[0]
    tau_attend = float(taus[attend_indices[0]]) if len(attend_indices) > 0 else 0.35

    # Entry: FPIR <= 0.001 (0.1%)
    entry_indices = np.where(fpir <= 0.001)[0]
    tau_entry = float(taus[entry_indices[0]]) if len(entry_indices) > 0 else 0.50

    return {
        "status": "calibrated",
        "reference_gallery_size": largest_N,
        "thresholds": {
            "tau_attendance": round(tau_attend, 3),
            "tau_entry": round(tau_entry, 3),
            "margin_delta": 0.05,
        },
        "metrics_at_thresholds": {
            "attendance": {
                "target_fpir": "<= 0.01",
                "achieved_fpir": float(fpir[int(tau_attend * 100)]),
                "fnir": float(fnir[int(tau_attend * 100)]),
            },
            "entry": {
                "target_fpir": "<= 0.001",
                "achieved_fpir": float(fpir[int(tau_entry * 100)]),
                "fnir": float(fnir[int(tau_entry * 100)]),
            },
        },
    }


def _plot_fpir_vs_N(results_by_N: Dict[int, Dict[str, Any]], out_path: Path) -> None:
    """Plot FPIR growth across gallery size N."""
    fig, ax = plt.subplots(figsize=(7, 5))
    sizes = sorted(results_by_N.keys())
    if not sizes:
        plt.close(fig)
        return

    taus = np.array(results_by_N[sizes[0]]["taus"])
    t_attend_idx = int(np.argmin(np.abs(taus - 0.35)))
    t_entry_idx = int(np.argmin(np.abs(taus - 0.50)))

    fpir_attend = [results_by_N[n]["fpir_mean"][t_attend_idx] for n in sizes]
    fpir_entry = [results_by_N[n]["fpir_mean"][t_entry_idx] for n in sizes]

    ax.plot(sizes, fpir_attend, "o-", label="tau=0.35 (Attendance)", color="#f59e0b", lw=2)
    ax.plot(sizes, fpir_entry, "s-", label="tau=0.50 (Entry)", color="#10b981", lw=2)
    ax.set_xlabel("Gallery Size N")
    ax.set_ylabel("False Positive Identification Rate (FPIR)")
    ax.set_title("Open-Set FPIR vs. Gallery Size N")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)

