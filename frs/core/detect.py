"""Face detection using SCRFD (InsightFace buffalo_l).

Returns a list of ``Face`` dataclasses with bounding box, 5 landmarks, and score.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

import cv2
import numpy as np
from insightface.app import FaceAnalysis

from frs.config import load_config  # type-only import avoided; config needed at runtime


@dataclass(slots=True)
class Face:
    """A detected face.

    Attributes:
        bbox: Bounding box [x1, y1, x2, y2] in pixels (int).
        landmark: 5 facial landmarks (5, 2) as float32 [x, y].
        det_score: Detection confidence score (0..1).
    """

    bbox: np.ndarray  # shape (4,), dtype float32
    landmark: np.ndarray  # shape (5, 2), dtype float32
    det_score: float

    def __post_init__(self) -> None:
        self.bbox = self.bbox.astype(np.float32, copy=False)
        self.landmark = self.landmark.astype(np.float32, copy=False)


_DETECTOR_APP: FaceAnalysis | None = None


class Detector:
    """SCRFD face detector via InsightFace FaceAnalysis."""

    def __init__(
        self,
        det_size: tuple[int, int] | None = None,
        det_score: float | None = None,
        model_name: str | None = None,
        providers: list[str] | None = None,
    ) -> None:
        """Initialize the detector.

        Args:
            det_size: Inference resolution (w, h). Defaults to config value.
            det_score: Minimum detection score threshold. Defaults to config value.
            model_name: Model pack name (e.g. 'buffalo_l', 'buffalo_s'). Defaults to config.
            providers: Execution providers. Defaults to config.
        """
        global _DETECTOR_APP
        cfg = load_config()
        effective_name = model_name or cfg.model.name
        effective_providers = providers or cfg.model.providers
        effective_size = det_size or tuple(cfg.model.det_size)

        if model_name is not None or providers is not None:
            app = FaceAnalysis(
                name=effective_name,
                providers=effective_providers,
                allowed_modules=["detection"],
            )
            app.prepare(ctx_id=0, det_size=effective_size)
            self._app = app
        else:
            if _DETECTOR_APP is None:
                app = FaceAnalysis(
                    name=effective_name,
                    providers=effective_providers,
                    allowed_modules=["detection"],
                )
                app.prepare(ctx_id=0, det_size=effective_size)
                _DETECTOR_APP = app
            self._app = _DETECTOR_APP
        self._det_score = det_score if det_score is not None else cfg.model.det_score

    @property
    def app(self) -> FaceAnalysis:
        """Return the underlying FaceAnalysis instance."""
        return self._app

    def detect(self, frame_bgr: np.ndarray) -> List[Face]:
        """Detect faces in a BGR image.

        Args:
            frame_bgr: Image as numpy array (H, W, 3), BGR order, uint8.

        Returns:
            List of ``Face`` objects sorted by descending detection score.
        """
        if frame_bgr is None or frame_bgr.size == 0:
            return []

        raw_faces = self._app.get(frame_bgr)
        faces: List[Face] = []
        for f in raw_faces:
            if f.det_score < self._det_score:
                continue
            # InsightFace returns 5 landmarks in f['landmark'] (or f.kps)
            lm = f.get("landmark", f.get("kps"))
            if lm is None:
                continue
            faces.append(
                Face(
                    bbox=f.bbox.astype(np.float32),
                    landmark=lm.astype(np.float32),
                    det_score=float(f.det_score),
                )
            )
        # Sort by score descending
        faces.sort(key=lambda x: x.det_score, reverse=True)
        return faces

    def close(self) -> None:
        """Release any resources (no-op for FaceAnalysis)."""
        pass


def detect(frame_bgr: np.ndarray, det_size: tuple[int, int] | None = None, det_score: float | None = None) -> List[Face]:
    """Convenience function: create a detector, run once, and return faces.

    For repeated calls, instantiate ``Detector`` once and reuse it.
    """
    det = Detector(det_size=det_size, det_score=det_score)
    return det.detect(frame_bgr)


if __name__ == "__main__":
    # Quick manual test
    import sys

    cap = cv2.VideoCapture(0)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        print("No frame from webcam")
        sys.exit(1)

    det = Detector()
    faces = det.detect(frame)
    print(f"Detected {len(faces)} face(s)")
    for i, f in enumerate(faces):
        print(f"  {i}: bbox={f.bbox.astype(int).tolist()} score={f.det_score:.3f}")