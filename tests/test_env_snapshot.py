"""Unit tests for environment snapshot script."""

from pathlib import Path
import json
from scripts.env_snapshot import capture_environment, get_cpu_model, get_gpu_models


def test_env_snapshot_capture(tmp_path: Path):
    target_file = tmp_path / "env.json"
    data = capture_environment(target_file)

    assert target_file.exists()
    assert "python_version" in data
    assert "os" in data
    assert "cpu_model" in data
    assert "onnxruntime_version" in data
    assert "onnxruntime_providers" in data
    assert isinstance(data["onnxruntime_providers"], list)

    with open(target_file, "r", encoding="utf-8") as f:
        loaded = json.load(f)
    assert loaded["python_version"] == data["python_version"]


def test_get_cpu_and_gpu():
    cpu = get_cpu_model()
    assert isinstance(cpu, str)
    assert len(cpu) > 0

    gpus = get_gpu_models()
    assert isinstance(gpus, list)

