"""Tests for ISO/IEC 30107-3 presentation attack detection (PAD) log evaluation.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
import pytest

from frs.eval.spoof_tests import calculate_pad_metrics, check_pad_dataset


def test_pad_metrics_calculation_basic():
    # 2 bona fide attempts: 1 live, 1 falsely marked spoof -> BPCER = 1/2 = 50%
    # Print attack: 10 attempts, 2 accepted as live -> APCER = 2/10 = 20%
    # Replay attack: 10 attempts, 0 accepted as live -> APCER = 0/10 = 0%
    records = [
        {"subject_id": "sub1", "attack_type": "bona_fide", "liveness_decision": "allow"},
        {"subject_id": "sub2", "attack_type": "bona_fide", "liveness_decision": "deny"},
    ]
    for _ in range(2):
        records.append({"subject_id": "sub1", "attack_type": "print", "liveness_decision": "allow"})
    for _ in range(8):
        records.append({"subject_id": "sub1", "attack_type": "print", "liveness_decision": "deny"})
    for _ in range(10):
        records.append({"subject_id": "sub2", "attack_type": "replay", "liveness_decision": "deny"})

    metrics = calculate_pad_metrics(records)

    assert metrics["bona_fide_attempts"] == 2
    assert metrics["bpcer"] == pytest.approx(0.5, abs=1e-4)

    apcer_print = metrics["apcer_by_species"]["print"]
    assert apcer_print["attempts"] == 10
    assert apcer_print["false_accepts"] == 2
    assert apcer_print["apcer"] == pytest.approx(0.2, abs=1e-4)

    apcer_replay = metrics["apcer_by_species"]["replay"]
    assert apcer_replay["attempts"] == 10
    assert apcer_replay["false_accepts"] == 0
    assert apcer_replay["apcer"] == pytest.approx(0.0, abs=1e-4)

    # Worst case APCER should be 0.2 from print
    assert metrics["worst_case_species"] == "print"
    assert metrics["worst_case_apcer"] == pytest.approx(0.2, abs=1e-4)
    # Since worst_case > 0.01, security warning must be present
    assert "not suitable for unattended security" in metrics["security_warning"]


def test_pad_metrics_zero_attack_passes():
    # When attacks are completely stopped (0 false accepts)
    records = [
        {"subject_id": "sub1", "attack_type": "bona_fide", "liveness_decision": "live"},
        {"subject_id": "sub1", "attack_type": "print", "liveness_decision": "spoof"},
        {"subject_id": "sub2", "attack_type": "replay", "liveness_decision": "spoof"},
    ]
    metrics = calculate_pad_metrics(records)
    assert metrics["worst_case_apcer"] == 0.0
    assert metrics["security_warning"] is None


def test_check_pad_dataset_missing(tmp_path: Path):
    missing_manifest = tmp_path / "nonexistent.csv"
    valid, msg, stats = check_pad_dataset(missing_manifest)
    assert not valid
    assert "T4 blocked on PAD dataset" in msg

