"""Environment snapshot utility for FRS.

Captures Python runtime, operating system, CPU, GPU, and critical vision
library versions into a reproducible JSON artifact (results/env.json).
"""

from __future__ import annotations

import json
import logging
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def get_cpu_model() -> str:
    """Retrieve the hardware model name of the host CPU."""
    system = platform.system()
    try:
        if system == "Windows":
            # Try CIM / WMI via powershell first
            cmd = ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor).Name"]
            out = subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL).strip()
            if out:
                return out
            # Fallback to WMIC
            cmd = ["wmic", "cpu", "get", "name"]
            out = subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL)
            lines = [line.strip() for line in out.splitlines() if line.strip() and "Name" not in line]
            if lines:
                return lines[0]
        elif system == "Linux":
            with open("/proc/cpuinfo", "r", encoding="utf-8") as f:
                for line in f:
                    if "model name" in line:
                        return line.split(":", 1)[1].strip()
        elif system == "Darwin":
            cmd = ["sysctl", "-n", "machdep.cpu.brand_string"]
            return subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL).strip()
    except Exception as exc:
        logger.debug("Failed to query CPU model: %s", exc)

    return platform.processor() or "Unknown CPU"


def get_gpu_models() -> List[str]:
    """Retrieve hardware model names of any detected display / compute GPUs."""
    system = platform.system()
    gpus: List[str] = []

    try:
        if system == "Windows":
            cmd = ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController).Name"]
            out = subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL).strip()
            for line in out.splitlines():
                name = line.strip()
                if name and name not in gpus:
                    gpus.append(name)
        elif system == "Linux":
            cmd = ["lspci"]
            out = subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL)
            for line in out.splitlines():
                if "VGA" in line or "3D" in line or "Display" in line:
                    parts = line.split(":", 2)
                    gpus.append(parts[-1].strip() if len(parts) > 2 else line.strip())
        elif system == "Darwin":
            cmd = ["system_profiler", "SPDisplaysDataType"]
            out = subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL)
            for line in out.splitlines():
                if "Chipset Model:" in line:
                    gpus.append(line.split(":", 1)[1].strip())
    except Exception as exc:
        logger.debug("Failed to query GPU models via system commands: %s", exc)

    # Secondary check: nvidia-smi if available
    if not any("NVIDIA" in g for g in gpus):
        try:
            cmd = ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"]
            out = subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL).strip()
            for line in out.splitlines():
                name = line.strip()
                if name and name not in gpus:
                    gpus.append(name)
        except Exception:
            pass

    return gpus


def capture_environment(
    output_path: Optional[Path] = None,
    clip_path: Optional[str | Path] = None,
) -> Dict[str, Any]:
    """Capture environment snapshot and write to JSON."""
    if output_path is None:
        output_path = Path("results/env.json")

    # Import libraries dynamically to record versions
    ort_version = "unknown"
    ort_providers: List[str] = []
    try:
        import onnxruntime
        ort_version = getattr(onnxruntime, "__version__", "unknown")
        ort_providers = onnxruntime.get_available_providers()
    except ImportError:
        pass

    insightface_version = "unknown"
    try:
        import insightface
        insightface_version = getattr(insightface, "__version__", "unknown")
    except ImportError:
        pass

    opencv_version = "unknown"
    try:
        import cv2
        opencv_version = getattr(cv2, "__version__", "unknown")
    except ImportError:
        pass

    gpus = get_gpu_models()
    gpu_repr = gpus[0] if len(gpus) == 1 else (gpus if gpus else "None detected")

    clip_info: Dict[str, str] = {}
    if clip_path is not None:
        c_path = Path(clip_path)
        if c_path.exists():
            import hashlib
            with open(c_path, "rb") as f:
                sha = hashlib.sha256(f.read()).hexdigest()
            clip_info["clip_path"] = str(c_path)
            clip_info["clip_sha256"] = sha
        else:
            clip_info["clip_path"] = str(c_path)
            clip_info["clip_sha256"] = "not_found"

    snapshot: Dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "python_version": platform.python_version(),
        "python_details": sys.version,
        "os": platform.platform(),
        "os_release": platform.release(),
        "cpu_model": get_cpu_model(),
        "gpu_model": gpu_repr,
        "gpu_list": gpus,
        "onnxruntime_version": ort_version,
        "onnxruntime_providers": ort_providers,
        "insightface_version": insightface_version,
        "opencv_version": opencv_version,
        **clip_info,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, indent=2)

    return snapshot


if __name__ == "__main__":
    out_file = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("results/env.json")
    data = capture_environment(out_file)
    print(f"Environment snapshot successfully saved to {out_file.resolve()}:")
    print(json.dumps(data, indent=2))

