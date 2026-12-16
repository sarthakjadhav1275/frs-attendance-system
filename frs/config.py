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
    """Legacy single-camera defaults.

    Kept for backwards compatibility with evaluation scripts and older
    ``config.yaml`` files.  The live pipeline uses :class:`CameraSourceConfig`
    entries from :attr:`Config.cameras`.
    """

    index: int | str  # webcam index (int) or RTSP/HTTP URL (str)
    width: int
    height: int
    fps: int
    auto_start: bool = False


@dataclass
class CameraSourceConfig:
    """One camera managed by the backend.

    Attributes:
        id: Stable identifier used by the API, database and UI (e.g. ``cam-01``).
        label: Human-readable name shown in the UI.
        index: OpenCV device index (int) or RTSP/HTTP URL (str).
        width: Requested capture width in pixels.
        height: Requested capture height in pixels.
        fps: Requested processing rate for this camera.
        auto_start: Open this camera when the backend starts.
        entry: True for the single camera allowed to release the simulated
            turnstile in entry mode.
    """

    id: str
    label: str
    index: int | str
    width: int = 640
    height: int = 480
    fps: int = 30
    auto_start: bool = False
    entry: bool = False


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
    camera_retry_s: float = 2.0
    deny_log_interval_s: float = 3.0
    # Mean absolute difference between adjacent grey pixels.  A normal scene is
    # locally smooth (single digits); a stale or corrupt capture buffer is not.
    noise_frame_threshold: float = 30.0


@dataclass
class StorageConfig:
    db_path: str
    cors_origin: str
    bind_host: str
    mode: str
    # Deprecated and never read at runtime: the admin password exists only as a
    # scrypt hash in SQLite, set through /api/auth/setup. The field is optional
    # so existing config files keep loading; do not put a password here.
    admin_password: str = ""


@dataclass
class InstituteConfig:
    """Identity of this installation.

    One installation serves exactly one institute, so this is a single name used
    for display and branding, not a security boundary. A superadmin can rename
    it at runtime; the value here seeds the database on first start.
    """

    name: str = "Default Institute"


@dataclass
class WebhookConfig:
    # Exact hosts (optionally ``host:port``) that outbound dispatch may reach.
    # Matched strictly against the parsed URL host; no substring matching.
    allowed_domains: list[str] = field(default_factory=lambda: [
        "localhost:3000",
        "127.0.0.1:3000",
    ])
    # Destination for /api/share/dispatch. Empty disables outbound dispatch.
    endpoint_url: str = ""
    # Empty by default. Set FRS_WEBHOOK_HMAC_SECRET in the environment instead
    # of committing a shared secret to config.yaml.
    hmac_secret: str = ""
    max_retries: int = 3
    timeout_seconds: int = 5


@dataclass
class EvidenceConfig:
    """Full-frame attendance evidence. Disabled by default.

    A full frame captures everyone in view, not just the identified person, so
    this is opt-in, kept for a short retention window and served only to an
    authenticated admin.
    """

    enabled: bool = False
    denied_enabled: bool = False
    denied_max_tracks: int = 8
    dir: str = "data/evidence"
    retention_days: int = 7
    jpeg_quality: int = 85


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
    cameras: list[CameraSourceConfig] = field(default_factory=list)
    webhook: WebhookConfig = field(default_factory=WebhookConfig)
    evidence: EvidenceConfig = field(default_factory=EvidenceConfig)
    institute: InstituteConfig = field(default_factory=InstituteConfig)

    @property
    def mode(self) -> str:
        return self.storage.mode

    @property
    def tau(self) -> float:
        """Active similarity threshold for the current mode."""
        return self.thresholds.tau_entry if self.storage.mode == "entry" else self.thresholds.tau_attendance

    @property
    def primary_camera(self) -> CameraSourceConfig:
        """First configured camera (the legacy default)."""
        if not self.cameras:
            raise ValueError("No cameras configured")
        return self.cameras[0]

    @property
    def entry_camera(self) -> CameraSourceConfig | None:
        """The single camera allowed to release the simulated turnstile."""
        for camera in self.cameras:
            if camera.entry:
                return camera
        return None

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _load_cameras(
    raw_cameras: list[dict[str, Any]] | None,
    defaults: CameraConfig,
) -> list[CameraSourceConfig]:
    """Parse the ``cameras`` list, falling back to the legacy ``camera`` block.

    Validation rules:
    * At least one camera must exist.
    * Camera IDs and device indexes must be unique.
    * At most one camera may be marked ``entry``.  If none is marked, the first
      camera becomes the entry camera so entry mode remains functional.
    """
    if not raw_cameras:
        return [
            CameraSourceConfig(
                id="cam-01",
                label="Camera 1",
                index=defaults.index,
                width=defaults.width,
                height=defaults.height,
                fps=defaults.fps,
                auto_start=defaults.auto_start,
                entry=True,
            )
        ]

    cameras: list[CameraSourceConfig] = []
    for item in raw_cameras:
        if not isinstance(item, dict) or "id" not in item or "index" not in item:
            raise ValueError("Each camera requires 'id' and 'index' fields")
        cameras.append(
            CameraSourceConfig(
                id=str(item["id"]),
                label=str(item.get("label") or item["id"]),
                index=item["index"],
                width=int(item.get("width", defaults.width)),
                height=int(item.get("height", defaults.height)),
                fps=int(item.get("fps", defaults.fps)),
                auto_start=bool(item.get("auto_start", defaults.auto_start)),
                entry=bool(item.get("entry", False)),
            )
        )

    ids = [camera.id for camera in cameras]
    if len(ids) != len(set(ids)):
        raise ValueError("Camera IDs must be unique")

    indexes = [str(camera.index) for camera in cameras]
    if len(indexes) != len(set(indexes)):
        raise ValueError("Camera indexes must be unique")

    entry_cameras = [camera for camera in cameras if camera.entry]
    if len(entry_cameras) > 1:
        raise ValueError("At most one camera may be marked as the entry camera")
    if not entry_cameras:
        cameras[0].entry = True

    return cameras


def load_config(path: Path | str = CONFIG_PATH) -> Config:
    """Load and validate ``config.yaml`` into a :class:`Config` dataclass."""
    with open(path, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    camera = CameraConfig(**raw["camera"])

    return Config(
        model=ModelConfig(**raw["model"]),
        camera=camera,
        cameras=_load_cameras(raw.get("cameras"), camera),
        quality=QualityConfig(**raw["quality"]),
        decision=DecisionConfig(**raw["decision"]),
        thresholds=ThresholdsConfig(**raw["thresholds"]),
        liveness=LivenessConfig(**raw["liveness"]),
        operation=OperationConfig(**raw["operation"]),
        storage=StorageConfig(**raw["storage"]),
        webhook=WebhookConfig(**raw["webhook"]) if "webhook" in raw else WebhookConfig(),
        evidence=EvidenceConfig(**raw["evidence"]) if "evidence" in raw else EvidenceConfig(),
        institute=InstituteConfig(**raw["institute"]) if "institute" in raw else InstituteConfig(),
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