"""Configuration loading.

``config.yaml`` is the single source of truth for every threshold and
parameter (AGENTS.md: "No magic numbers"). This module parses it into a
typed dataclass so that downstream code can rely on attribute access and
static type checking instead of nested dict lookups.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

import yaml


CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.yaml"


@dataclass
class ModelConfig:
    name: str
    det_size: list[int]
    det_score: float
    providers: list[str] = field(default_factory=lambda: ["CPUExecutionProvider"])


@dataclass
class CameraConfig:
    index: int | str  # webcam index (int) or RTSP/HTTP URL (str)
    width: int
    height: int
    fps: int
    auto_start: bool = False


@dataclass
class QualityConfig:
    min_face_px: int
    max_yaw_deg: float
    max_pitch_deg: float
    blur_min: float


@dataclass
class DecisionConfig:
    n: int
    k: int
    embed_every_n_frames: int


@dataclass
class ThresholdsConfig:
    tau_attendance: float
    tau_entry: float
    margin_delta: float


@dataclass
class LivenessConfig:
    passive_threshold: float
    challenge_timeout_s: float
    blink_ear_threshold: float
    yaw_change_deg: float


@dataclass
class OperationConfig:
    cooldown_s: float
    door_open_s: float
    enroll_images_needed: int
    enroll_prompt_interval_s: float


@dataclass
class StorageConfig:
    db_path: str
    admin_password: str
    cors_origin: str
    bind_host: str
    mode: str


@dataclass
class WebhookConfig:
    allowed_domains: list[str] = field(default_factory=lambda: [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://example.com",
        "https://internal.system.local",
        "ngrok.io",
        "ngrok-free.app",
    ])
    hmac_secret: str = "your-secure-hmac-secret-key-change-in-production"
    max_retries: int = 3
    timeout_seconds: int = 5


@dataclass
class Config:
    """Top-level configuration. Loaded from ``config.yaml``."""

    model: ModelConfig
    camera: CameraConfig
    quality: QualityConfig
    decision: DecisionConfig
    thresholds: ThresholdsConfig
    liveness: LivenessConfig
    operation: OperationConfig
    storage: StorageConfig
    webhook: WebhookConfig = field(default_factory=WebhookConfig)

    @property
    def mode(self) -> str:
        return self.storage.mode

    @property
    def tau(self) -> float:
        """Active similarity threshold for the current mode."""
        return self.thresholds.tau_entry if self.storage.mode == "entry" else self.thresholds.tau_attendance

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_config(path: Path | str = CONFIG_PATH) -> Config:
    """Load and validate ``config.yaml`` into a :class:`Config` dataclass."""
    with open(path, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    return Config(
        model=ModelConfig(**raw["model"]),
        camera=CameraConfig(**raw["camera"]),
        quality=QualityConfig(**raw["quality"]),
        decision=DecisionConfig(**raw["decision"]),
        thresholds=ThresholdsConfig(**raw["thresholds"]),
        liveness=LivenessConfig(**raw["liveness"]),
        operation=OperationConfig(**raw["operation"]),
        storage=StorageConfig(**raw["storage"]),
        webhook=WebhookConfig(**raw["webhook"]) if "webhook" in raw else WebhookConfig(),
    )


def update_config_file(updates: dict[str, Any], path: Path | str = CONFIG_PATH) -> Config:
    """Update specific parameters in config.yaml preserving existing formatting/comments, then reload."""
    import re
    path = Path(path)
    text = path.read_text(encoding="utf-8")

    # Camera updates (e.g. index)
    if "camera" in updates and "index" in updates["camera"]:
        idx_val = updates["camera"]["index"]
        text = re.sub(r"(camera:[\s\S]*?index:\s*)([^\r\n#]+)", rf"\g<1>{idx_val} ", text, count=1)

    # Threshold updates
    if "thresholds" in updates:
        t = updates["thresholds"]
        if "tau_attendance" in t:
            text = re.sub(r"(tau_attendance:\s*)[0-9.]+", rf"\g<1>{float(t['tau_attendance']):.3f}", text, count=1)
        if "tau_entry" in t:
            text = re.sub(r"(tau_entry:\s*)[0-9.]+", rf"\g<1>{float(t['tau_entry']):.3f}", text, count=1)
        if "margin_delta" in t:
            text = re.sub(r"(margin_delta:\s*)[0-9.]+", rf"\g<1>{float(t['margin_delta']):.3f}", text, count=1)

    # Liveness updates
    if "liveness" in updates and "passive_threshold" in updates["liveness"]:
        p_val = float(updates["liveness"]["passive_threshold"])
        text = re.sub(r"(passive_threshold:\s*)[0-9.]+", rf"\g<1>{p_val:.3f}", text, count=1)

    # Operation updates
    if "operation" in updates and "door_open_s" in updates["operation"]:
        d_val = float(updates["operation"]["door_open_s"])
        text = re.sub(r"(door_open_s:\s*)[0-9.]+", rf"\g<1>{d_val:.1f}", text, count=1)

    path.write_text(text, encoding="utf-8")
    return load_config(path)


if __name__ == "__main__":
    cfg = load_config()
    print(f"mode={cfg.mode} tau={cfg.tau:.2f} det_size={cfg.model.det_size} providers={cfg.model.providers}")