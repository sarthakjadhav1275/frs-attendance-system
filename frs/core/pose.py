"""Facial pose and eye-geometry helpers for active liveness challenges.

This module provides functions for:

1. Face alignment: Align faces to a standard orientation using 5-point landmarks
2. Pose estimation: Calculate yaw and pitch angles for face orientation
3. Eye aspect ratio: Calculate EAR for blink detection
4. Face rotation: Apply rotation to align faces for consistent recognition

The 68-point Dlib/IBUG landmark layout is used when available for more
accurate calculations. For the 5-point ArcFace layout, we provide simplified
versions that still enable yaw estimation but cannot support blink detection.

Landmark indices follow the 68-point convention:
    eye outer/inner corners — left eye 36..41, right eye 42..47
    nose tip                     — 30
"""

from __future__ import annotations

from typing import Tuple, Optional

import numpy as np
import cv2
from skimage import transform as trans

# 68-point indices (0-based).
_LEFT_EYE = (36, 37, 38, 39, 40, 41)
_RIGHT_EYE = (42, 43, 44, 45, 46, 47)
_NOSE_TIP = 30

# Standard 5-point landmarks for 112x112 ArcFace alignment (from InsightFace).
_ARCFACE_LANDMARKS = np.array(
    [
        [38.2946, 51.6963],   # left eye
        [73.5318, 51.5014],   # right eye
        [56.0252, 71.7366],   # nose
        [41.5493, 92.3655],   # left mouth
        [70.7299, 92.2041],   # right mouth
    ],
    dtype=np.float32,
)


def _eye_aspect_ratio(eye_points: np.ndarray) -> float:
    """Eye aspect ratio from six landmark points.

    EAR = (||p2-p6|| + ||p3-p5||) / (2 * ||p1-p4||)

    where the points are ordered outer-to-inner corner.  The ratio is
    near-constant during an open eye and collapses to ~0 on a blink.
    """
    p1, p2, p3, p4, p5, p6 = (eye_points[i] for i in range(6))
    vertical = np.linalg.norm(p2 - p6) + np.linalg.norm(p3 - p5)
    horizontal = np.linalg.norm(p1 - p4)
    if horizontal <= 0:
        return 0.0
    return float(vertical / (2.0 * horizontal))


def yaw_from_landmarks(landmark: np.ndarray) -> float:
    """Estimate head yaw (degrees) from a 5- or 68-point landmark set.

    Args:
        landmark: (N, 2) float32 landmarks.

    Returns:
        Yaw in degrees.  Positive = face turned to the camera's right.
    """
    src = np.asarray(landmark, dtype=np.float32)
    if src.shape[0] == 68:
        left_eye = src[_LEFT_EYE[0] : _LEFT_EYE[-1] + 1]
        right_eye = src[_RIGHT_EYE[0] : _RIGHT_EYE[-1] + 1]
        nose = src[_NOSE_TIP]
    else:
        # 5-point ArcFace layout: left eye, right eye, nose, left mouth, right mouth
        left_eye = src[0]
        right_eye = src[1]
        nose = src[2]

    eye_center = (left_eye + right_eye) / 2.0
    eye_dist = float(np.linalg.norm(right_eye - left_eye))
    if eye_dist <= 0:
        return 0.0
    nose_offset_x = float(nose[0] - eye_center[0])
    yaw_rad = float(np.arcsin(np.clip(nose_offset_x / (eye_dist / 2.0), -1.0, 1.0)))
    return float(np.degrees(yaw_rad))


def pitch_from_landmarks(landmark: np.ndarray) -> float:
    """Estimate head pitch (degrees) from 5- or 68-point landmarks.

    Args:
        landmark: (N, 2) float32 landmarks.

    Returns:
        Pitch in degrees.  Positive = face tilted upward.
    """
    src = np.asarray(landmark, dtype=np.float32)
    if src.shape[0] == 68:
        left_eye = src[_LEFT_EYE[0] : _LEFT_EYE[-1] + 1]
        right_eye = src[_RIGHT_EYE[0] : _RIGHT_EYE[-1] + 1]
        nose = src[_NOSE_TIP]
        left_mouth = src[33]  # left mouth corner
        right_mouth = src[48]  # right mouth corner
    else:
        # 5-point ArcFace layout: left eye, right eye, nose, left mouth, right mouth
        left_eye = src[0]
        right_eye = src[1]
        nose = src[2]
        left_mouth = src[3]
        right_mouth = src[4]

    # Calculate eye and mouth centers
    eye_center = (left_eye + right_eye) / 2.0
    mouth_center = (left_mouth + right_mouth) / 2.0

    # Calculate vertical distance between eye and mouth centers
    eye_to_mouth_y = mouth_center[1] - eye_center[1]

    # Calculate horizontal distance between eyes
    eye_dist = np.linalg.norm(right_eye - left_eye)

    # Estimate pitch angle
    if eye_dist <= 0:
        return 0.0

    pitch_rad = np.arctan2(eye_to_mouth_y, eye_dist)
    return float(np.degrees(pitch_rad))


def ear_from_landmarks(landmark: np.ndarray, eye: str = "left") -> float:
    """Eye aspect ratio for the left or right eye.

    Args:
        landmark: (68, 2) landmarks.  Returns 0.0 for any other count because
            the EAR is undefined without the 68-point eye corners.
        eye: "left" or "right".

    Returns:
        EAR value (unitless, typically 0.2-0.4 for an open eye).
    """
    src = np.asarray(landmark, dtype=np.float32)
    if src.shape[0] != 68:
        return 0.0
    idx = _LEFT_EYE if eye == "left" else _RIGHT_EYE
    return _eye_aspect_ratio(src[list(idx)])


def eye_landmarks(landmark: np.ndarray, eye: str = "left") -> Tuple[np.ndarray, np.ndarray]:
    """Return (outer_corner, inner_corner) for one eye, or (None, None).

    Used by the challenge UI to draw the eye region being measured.
    """
    src = np.asarray(landmark, dtype=np.float32)
    if src.shape[0] != 68:
        return None, None
    idx = _LEFT_EYE if eye == "left" else _RIGHT_EYE
    pts = src[list(idx)]
    return pts[0], pts[3]


def align_face(frame_bgr: np.ndarray, face: Face) -> Optional[np.ndarray]:
    """Align face to standard orientation using 5-point similarity transform.

    Args:
        frame_bgr: Source BGR image (H, W, 3), uint8.
        face: Detected face with bbox and landmark.

    Returns:
        Aligned face image (H, W, 3) as uint8, or None if alignment failed.
    """
    src = face.landmark.astype(np.float32)
    if src.shape != (5, 2):
        return None

    # Use skimage's SimilarityTransform for alignment
    try:
        if hasattr(trans.SimilarityTransform, "from_estimate"):
            tform = trans.SimilarityTransform.from_estimate(src, _ARCFACE_LANDMARKS)
        else:
            tform = trans.SimilarityTransform()
            if not tform.estimate(src, _ARCFACE_LANDMARKS):
                return None

        if not tform:  # FailedEstimation instances are falsy
            return None

        M = tform.params[0:2, :]
        aligned = cv2.warpAffine(frame_bgr, M, (112, 112), borderValue=0.0)
        return aligned
    except Exception:
        return None


def rotate_face(frame_bgr: np.ndarray, yaw_deg: float, pitch_deg: float) -> np.ndarray:
    """Rotate face to standard orientation using yaw and pitch angles.

    Args:
        frame_bgr: Source BGR image (H, W, 3), uint8.
        yaw_deg: Yaw angle in degrees (positive = right).
        pitch_deg: Pitch angle in degrees (positive = up).

    Returns:
        Rotated face image (H, W, 3) as uint8.
    """
    # Convert angles to radians
    yaw_rad = np.radians(yaw_deg)
    pitch_rad = np.radians(pitch_deg)

    # Create rotation matrix
    M = cv2.getRotationMatrix2D((frame_bgr.shape[1]//2, frame_bgr.shape[0]//2),
                                -yaw_deg, 1.0)  # Negative yaw to rotate clockwise

    # Apply rotation
    rotated = cv2.warpAffine(frame_bgr, M, (frame_bgr.shape[1], frame_bgr.shape[0]))

    return rotated