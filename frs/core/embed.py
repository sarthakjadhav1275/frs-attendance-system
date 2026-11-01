"""Face embedding using ArcFace (InsightFace buffalo_l).

Produces 512-d L2-normalized float32 embeddings from aligned 112x112 faces.
"""

from __future__ import annotations

import cv2
import numpy as np
from insightface.app import FaceAnalysis

from frs.config import load_config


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


_EMBEDDER_APP: FaceAnalysis | None = None


class Embedder:
    """ArcFace embedder via InsightFace FaceAnalysis."""

    def __init__(
        self,
        model_name: str | None = None,
        providers: list[str] | None = None,
    ) -> None:
        """Initialize the embedder using FaceAnalysis."""
        global _EMBEDDER_APP
        cfg = load_config()
        effective_name = model_name or cfg.model.name
        effective_providers = providers or cfg.model.providers

        if model_name is not None or providers is not None:
            app = FaceAnalysis(
                name=effective_name,
                providers=effective_providers,
                allowed_modules=["detection", "recognition"],
            )
            app.prepare(ctx_id=0, det_size=tuple(cfg.model.det_size))
            self._app = app
        else:
            if _EMBEDDER_APP is None:
                app = FaceAnalysis(
                    name=effective_name,
                    providers=effective_providers,
                    allowed_modules=["detection", "recognition"],
                )
                app.prepare(ctx_id=0, det_size=tuple(cfg.model.det_size))
                _EMBEDDER_APP = app
            self._app = _EMBEDDER_APP
        self._rec = self._app.models["recognition"]

    @property
    def app(self) -> FaceAnalysis:
        """Return the underlying FaceAnalysis instance."""
        return self._app

    def embed(self, frame_bgr: np.ndarray, face) -> np.ndarray:
        """Extract embedding for a single detected face.

        Args:
            frame_bgr: Source BGR image (H, W, 3), uint8.
            face: A ``Face`` object from ``frs.core.detect`` with bbox and landmark.

        Returns:
            Embedding vector: float32[512], L2-normalized (unit length).
        """
        aligned = self._align_face(frame_bgr, face)
        if aligned is None:
            raise ValueError("Face alignment failed")

        # ArcFace expects RGB, normalized to [-1, 1], shape (1, 3, 112, 112)
        emb = self._rec.forward(aligned)
        emb = emb.astype(np.float32).flatten()
        # L2 normalize
        norm = np.linalg.norm(emb)
        if norm > 0:
            emb = emb / norm
        return emb

    def _align_face(self, frame_bgr: np.ndarray, face) -> np.ndarray | None:
        """Align face to 112x112 using 5-point similarity transform."""
        from skimage import transform as trans

        src = face.landmark.astype(np.float32)
        if src.shape != (5, 2):
            return None

        # skimage >= 0.26 deprecates SimilarityTransform.estimate; prefer the
        # constructor form when available to keep the warning clean.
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
        # BGR -> RGB
        aligned = cv2.cvtColor(aligned, cv2.COLOR_BGR2RGB)
        # HWC -> CHW, add batch dim, normalize to [-1, 1]
        aligned = aligned.transpose(2, 0, 1)[np.newaxis, ...].astype(np.float32)
        aligned = (aligned - 127.5) / 127.5
        return aligned

    def close(self) -> None:
        """Release resources (no-op)."""
        pass


def embed(frame_bgr: np.ndarray, face) -> np.ndarray:
    """Convenience function: create embedder, run once, return embedding."""
    emb = Embedder()
    return emb.embed(frame_bgr, face)


if __name__ == "__main__":
    import sys
    from frs.core.detect import Detector

    cap = cv2.VideoCapture(0)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        print("No frame from webcam")
        sys.exit(1)

    det = Detector()
    faces = det.detect(frame)
    if not faces:
        print("No faces detected")
        sys.exit(1)

    emb = Embedder()
    for i, f in enumerate(faces):
        e = emb.embed(frame, f)
        print(f"Face {i}: embedding shape={e.shape} dtype={e.dtype} norm={np.linalg.norm(e):.6f}")