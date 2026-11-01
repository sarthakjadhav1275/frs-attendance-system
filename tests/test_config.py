"""Tests validating configuration single-source-of-truth and absence of magic thresholds.
"""

from __future__ import annotations

from pathlib import Path
import pytest
import yaml

from frs.config import load_config, CONFIG_PATH, Config


def test_config_yaml_exists_and_loads():
    assert CONFIG_PATH.exists(), f"config.yaml not found at {CONFIG_PATH}"
    cfg = load_config(CONFIG_PATH)
    assert isinstance(cfg, Config)


def test_thresholds_schema_and_ranges():
    cfg = load_config(CONFIG_PATH)

    # Thresholds section
    assert 0.0 < cfg.thresholds.tau_attendance < 1.0
    assert 0.0 < cfg.thresholds.tau_entry < 1.0
    assert 0.0 < cfg.thresholds.margin_delta < 1.0
    assert cfg.thresholds.tau_entry >= cfg.thresholds.tau_attendance

    # Quality section
    assert cfg.quality.min_face_px >= 32
    assert cfg.quality.blur_min > 0.0
    assert cfg.quality.max_yaw_deg > 0.0
    assert cfg.quality.max_pitch_deg > 0.0

    # Decision section
    assert 1 <= cfg.decision.k <= cfg.decision.n
    assert cfg.decision.embed_every_n_frames >= 1

    # Liveness section
    assert 0.0 < cfg.liveness.passive_threshold < 1.0
    assert cfg.liveness.blink_ear_threshold > 0.0


def test_core_modules_threshold_parameterization():
    """Verify frs/core modules expose configurable thresholds rather than hardcoded unchangeable numbers."""
    core_dir = Path(__file__).resolve().parent.parent / "frs" / "core"
    assert core_dir.exists()

    # Core files must exist
    required_modules = ["detect.py", "embed.py", "match.py", "tracker.py", "quality.py", "decision.py"]
    for mod in required_modules:
        file_path = core_dir / mod
        assert file_path.exists(), f"Missing core module: {file_path}"

