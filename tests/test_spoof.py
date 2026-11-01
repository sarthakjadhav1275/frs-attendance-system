"""Unit tests for Presentation Attack Detection (PAD) evaluation (frs/eval/spoof_tests.py)."""

import pytest

from frs.eval.spoof_tests import calculate_pad_metrics, check_pad_dataset


def test_calculate_pad_metrics_synthetic():
    records = [
        # Bona fide (live) attempts: 10 live, 1 rejected -> BPCER = 1/10 = 10%
        {"attack_type": "bona_fide", "liveness_decision": "allow"},
        {"attack_type": "bona_fide", "liveness_decision": "allow"},
        {"attack_type": "bona_fide", "liveness_decision": "allow"},
        {"attack_type": "bona_fide", "liveness_decision": "allow"},
        {"attack_type": "bona_fide", "liveness_decision": "allow"},
        {"attack_type": "bona_fide", "liveness_decision": "allow"},
        {"attack_type": "bona_fide", "liveness_decision": "allow"},
        {"attack_type": "bona_fide", "liveness_decision": "allow"},
        {"attack_type": "bona_fide", "liveness_decision": "allow"},
        {"attack_type": "bona_fide", "liveness_decision": "deny"},

        # Print attack: 20 attempts, 1 accepted -> APCER = 1/20 = 5%
        *[{"attack_type": "print", "liveness_decision": "deny"} for _ in range(19)],
        {"attack_type": "print", "liveness_decision": "allow"},

        # Phone replay: 20 attempts, 3 accepted -> APCER = 3/20 = 15%
        *[{"attack_type": "phone", "liveness_decision": "deny"} for _ in range(17)],
        *[{"attack_type": "phone", "liveness_decision": "allow"} for _ in range(3)],
    ]

    metrics = calculate_pad_metrics(records)

    assert metrics["bona_fide_attempts"] == 10
    assert metrics["bpcer"] == 0.10

    apcer = metrics["apcer_by_species"]
    assert "print" in apcer
    assert apcer["print"]["false_accepts"] == 1
    assert apcer["print"]["apcer"] == 0.05

    assert "phone" in apcer
    assert apcer["phone"]["false_accepts"] == 3
    assert apcer["phone"]["apcer"] == 0.15

    assert metrics["worst_case_species"] == "phone"
    assert metrics["worst_case_apcer"] == 0.15
    assert "not suitable for unattended security" in metrics["security_warning"]


def test_check_pad_dataset_missing(tmp_path):
    p = tmp_path / "non_existent_spoofs.csv"
    valid, msg, stats = check_pad_dataset(p)
    assert not valid
    assert "need print, replay, and mask attack samples" in msg

