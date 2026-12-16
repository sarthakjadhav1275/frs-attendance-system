"""Face quality assessment.

Evaluates face size, pose (yaw/pitch), and sharpness (blur).
Returns a pass/fail decision with a human-readable hint.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

import cv2
import numpy as np

from frs.config import load_config
from frs.core.detect import Face


@dataclass(slots=True)
class QualityReport:
    """Result of quality assessment."""

    passed: bool
    face_size_px: int
    yaw_deg: float
    pitch_deg: float
    blur_score: float
    hint: str  # Human-readable guidance (empty if passed)


def _estimate_pose(landmark: np.ndarray) -> Tuple[float, float]:
    """Estimate yaw and pitch from 5 landmarks using simple geometry.

    Landmarks order: left_eye, right_eye, nose, left_mouth, right_mouth
    Returns (yaw_deg, pitch_deg).
    """
    # Eye centers
    left_eye = landmark[0]
    right_eye = landmark[1]
    nose = landmark[2]
    left_mouth = landmark[3]
    right_mouth = landmark[4]

    eye_center = (left_eye + right_eye) / 2.0
    eye_dist = float(np.linalg.norm(right_eye - left_eye))
    if eye_dist <= 1e-6:
        return 0.0, 0.0

    # Yaw: based on eye-nose-eye horizontal alignment
    nose_offset_x = nose[0] - eye_center[0]
    # Normalize by half eye distance; yaw ~ arcsin(offset / (eye_dist/2))
    yaw_rad = np.arcsin(np.clip(nose_offset_x / (eye_dist / 2.0), -1.0, 1.0))
    yaw_deg = float(np.degrees(yaw_rad))

    # Pitch: based on relative vertical position of the nose between eyes and mouth.
    # On a neutral frontal face, the nose tip is roughly halfway between the eye line and mouth line.
    mouth_center = (left_mouth + right_mouth) / 2.0
    eye_to_nose_y = nose[1] - eye_center[1]
    nose_to_mouth_y = mouth_center[1] - nose[1]
    # When head tilts up, eye_to_nose decreases (< 0). When head tilts down, eye_to_nose increases (> 0).
    pitch_offset = eye_to_nose_y - nose_to_mouth_y
    pitch_rad = np.arctan2(pitch_offset, eye_dist)
    pitch_deg = float(np.degrees(pitch_rad))

    return yaw_deg, pitch_deg


def _blur_score(frame_bgr: np.ndarray, bbox: np.ndarray) -> float:
    """Variance of Laplacian in the face region (higher = sharper)."""
    x1, y1, x2, y2 = bbox.astype(int)
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(frame_bgr.shape[1], x2), min(frame_bgr.shape[0], y2)
    if x2 <= x1 or y2 <= y1:
        return 0.0
    face_roi = frame_bgr[y1:y2, x1:x2]
    gray = cv2.cvtColor(face_roi, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def assess(
    frame_bgr: np.ndarray,
    face: Face,
    blur_threshold: Optional[float] = None,
) -> QualityReport:
    """Assess face quality against thresholds from config.

    Args:
        frame_bgr: Full frame (H, W, 3) BGR uint8.
        face: Detected face with bbox and landmark.
        blur_threshold: Optional override for blur_min (e.g. for photo uploads).

    Returns:
        QualityReport with pass/fail and metrics.
    """
    cfg = load_config()
    q = cfg.quality

    # Face size (width of bbox)
    bbox = face.bbox
    face_w = int(bbox[2] - bbox[0])
    face_h = int(bbox[3] - bbox[1])
    face_size = min(face_w, face_h)

    # Pose
    yaw_deg, pitch_deg = _estimate_pose(face.landmark)

    # Blur
    blur = _blur_score(frame_bgr, face.bbox)

    # Checks
    checks = []
    hints = []

    if face_size < q.min_face_px:
        checks.append(False)
        hints.append(f"move closer (face {face_size}px < {q.min_face_px}px)")
    else:
        checks.append(True)

    if abs(yaw_deg) > q.max_yaw_deg:
        checks.append(False)
        hints.append(f"face too turned (yaw {yaw_deg:.0f}° > {q.max_yaw_deg}°)")
    else:
        checks.append(True)

    if abs(pitch_deg) > q.max_pitch_deg:
        checks.append(False)
        hints.append(f"face tilted (pitch {pitch_deg:.0f}° > {q.max_pitch_deg}°)")
    else:
        checks.append(True)

    min_blur = blur_threshold if blur_threshold is not None else q.blur_min
    if blur < min_blur:
        checks.append(False)
        hints.append(f"image blurry (sharpness {blur:.0f} < {min_blur:.0f})")
    else:
        checks.append(True)

    passed = all(checks)
    hint = "" if passed else " | ".join(hints)

    return QualityReport(
        passed=passed,
        face_size_px=face_size,
        yaw_deg=yaw_deg,
        pitch_deg=pitch_deg,
        blur_score=blur,
        hint=hint,
    )


def frame_noise_score(frame_bgr: np.ndarray) -> float:
    """Mean absolute difference between adjacent grey pixels (0-255 scale).

    Real scenes are locally smooth, so a healthy frame scores in the single
    digits.  A stale or corrupt capture buffer (for example after a device is
    re-enumerated) returns colourful noise with ``read()`` still reporting
    success; that scores far higher.
    """
    if frame_bgr is None or frame_bgr.size == 0:
        return 0.0
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    if gray.shape[1] < 2:
        return 0.0
    return float(np.abs(np.diff(gray.astype(np.int16), axis=1)).mean())


def is_noise_frame(frame_bgr: np.ndarray, threshold: float) -> bool:
    """True when the frame looks like sensor noise rather than a scene."""
    return frame_noise_score(frame_bgr) >= float(threshold)


if __name__ == "__main__":
    # Quick test
    from frs.core.detect import Detector
    import cv2

    det = Detector()
    cap = cv2.VideoCapture(0)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        print("No frame")
        exit(1)

    faces = det.detect(frame)
    for f in faces:
        q = assess(frame, f)
        print(f"Quality: passed={q.passed} size={q.face_size_px} yaw={q.yaw_deg:.1f} "
              f"pitch={q.pitch_deg:.1f} blur={q.blur_score:.1f} hint='{q.hint}'")
    det.close()