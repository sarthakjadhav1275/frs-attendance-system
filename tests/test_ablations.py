"""Unit tests for quality gate and voting ablations (frs/eval/ablate_gate.py and ablate_voting.py)."""

import pytest

from frs.eval.ablate_gate import compute_rates_with_ci
from frs.eval.ablate_voting import compute_voting_comparison


def test_compute_rates_with_ci():
    # 20 genuine scores: 19 >= 0.35, 1 < 0.35 -> FRR = 1/20 (5%)
    scores = [("genuine", 0.8)] * 19 + [("genuine", 0.2)]
    # 20 impostor scores: 1 >= 0.35, 19 < 0.35 -> FAR = 1/20 (5%)
    scores += [("impostor", 0.1)] * 19 + [("impostor", 0.5)]

    res = compute_rates_with_ci(scores, tau=0.35)
    assert res["n_genuine"] == 20
    assert res["fn_count"] == 1
    assert res["frr"] == 0.05
    assert res["frr_95ci"][0] < 0.05 < res["frr_95ci"][1]

    assert res["n_impostor"] == 20
    assert res["fp_count"] == 1
    assert res["far"] == 0.05


def test_compute_voting_comparison():
    # Synthetic scores for 2 persons
    data = {
        "P01": [("genuine", 0.7)] * 10 + [("impostor", 0.1)] * 10,
        "P02": [("genuine", 0.8)] * 10 + [("impostor", 0.15)] * 10,
    }

    res = compute_voting_comparison(data, tau=0.35, k=3, n=5, trials_per_person=20)
    assert "single_frame" in res
    assert "voting" in res
    assert "latency_cost" in res
    assert "overhead_description" in res["latency_cost"]

