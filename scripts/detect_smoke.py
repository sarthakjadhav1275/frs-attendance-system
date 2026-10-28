"""Stage 0 smoke test: load SCRFD via InsightFace and draw boxes + landmarks.

Draws detected face bounding boxes and 5-point landmarks on (a) a sample
photo and (b) the live webcam, then prints the active ONNX Runtime providers.
This is the Stage 0 acceptance check: "faces are detected on a photo and the
webcam; provider known".

Usage:
    python scripts/detect_smoke.py                 # webcam only
    python scripts/detect_smoke.py path/to/img.jpg # photo + webcam
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import cv2
import numpy as np

# Allow running from the repo root without an installed package.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from frs.config import load_config  # noqa: E402


def _provider_summary() -> str:
    """Active ONNX Runtime providers, as a one-line string."""
    try:
        import onnxruntime as ort
    except Exception as exc:  # pragma: no cover - environment dependent
        return f"onnxruntime unavailable ({exc})"
    return ", ".join(ort.get_available_providers())


def _make_app():
    from insightface.app import FaceAnalysis

    cfg = load_config()
    app = FaceAnalysis(name=cfg.model.name)
    app.prepare(ctx_id=0, det_size=tuple(cfg.model.det_size))
    return app


def _draw(frame: np.ndarray, faces) -> np.ndarray:
    """Draw bounding boxes and landmarks on a BGR frame copy."""
    out = frame.copy()
    for f in faces:
        x1, y1, x2, y2 = f.bbox.astype(int).tolist()
        cv2.rectangle(out, (x1, y1), (x2, y2), (0, 255, 0), 2)
        cv2.putText(
            out,
            f"{f.det_score:.2f}",
            (x1, max(0, y1 - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (0, 255, 0),
            1,
            cv2.LINE_AA,
        )
        try:
            lm = f["landmark"]
        except Exception:
            lm = None
        if lm is not None:
            for pt in lm:
                cv2.circle(out, (int(pt[0]), int(pt[1])), 2, (255, 0, 0), -1)
    return out


def _run_image(app, path: str) -> None:
    img = cv2.imread(path)
    if img is None:
        print(f"[detect_smoke] could not read image: {path}")
        return
    faces = app.get(img)
    print(f"[detect_smoke] {Path(path).name}: {len(faces)} face(s)")
    for f in faces:
        print(f"  bbox={f.bbox.astype(int).tolist()} score={f.det_score:.3f}")
    out = _draw(img, faces)
    out_path = Path(path).with_suffix(".detected.jpg")
    cv2.imwrite(str(out_path), out)
    print(f"[detect_smoke] annotated image written to {out_path}")


def _run_webcam(app, cfg) -> None:
    cap = cv2.VideoCapture(cfg.camera.index)
    if not cap.isOpened():
        print("[detect_smoke] webcam could not be opened")
        return
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cfg.camera.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cfg.camera.height)
    print("[detect_smoke] webcam opened; press 'q' to quit")
    no_display = os.environ.get("FRS_NO_DISPLAY") == "1"
    max_frames = int(os.environ.get("FRS_MAX_FRAMES", "0"))  # 0 = run until 'q'
    frame_idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        faces = app.get(frame)
        out = _draw(frame, faces)
        cv2.putText(
            out,
            f"faces={len(faces)}",
            (10, 24),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
        if no_display:
            print(f"[detect_smoke] frame {frame_idx}: {len(faces)} face(s)")
            frame_idx += 1
            if max_frames and frame_idx >= max_frames:
                break
        else:
            cv2.imshow("FRS detect smoke test", out)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    cap.release()
    if not no_display:
        cv2.destroyAllWindows()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", nargs="?", help="optional sample photo to detect first")
    parser.add_argument(
        "--max-frames",
        type=int,
        default=0,
        help="stop the webcam loop after N frames (0 = run until 'q'). Useful in headless environments.",
    )
    args = parser.parse_args()

    print(f"[detect_smoke] ONNX providers: {_provider_summary()}")

    app = _make_app()
    if args.image:
        _run_image(app, args.image)

    _run_webcam(app, load_config())


if __name__ == "__main__":
    main()