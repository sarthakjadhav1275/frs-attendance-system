"""E2 score-pair computation: genuine and impostor cosine similarities.

Reads ``data/eval/metadata.csv`` (produced by ``frs.eval.collect``) and
computes:
  - Genuine scores: similarity between enrollment embeddings and test
    embeddings of the SAME person.
  - Impostor scores: similarity between embeddings of DIFFERENT people.

Writes ``results/scores.csv`` with one row per pair.

Usage:
    python -m frs.eval.scores --enroll data/eval/enroll --test data/eval
    python -m frs.eval.scores --help
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

from frs.core.embed import Embedder
from frs.core.detect import Detector


def _embed_all(images: List[Path], detector: Detector, embedder: Embedder) -> Dict[str, np.ndarray]:
    """Return {image_path_str: embedding} for every image with a detected face."""
    import cv2

    out: Dict[str, np.ndarray] = {}
    for img_path in images:
        frame = cv2.imread(str(img_path))
        if frame is None:
            continue
        faces = detector.detect(frame)
        if not faces:
            continue
        try:
            emb = embedder.embed(frame, faces[0])
            out[str(img_path)] = emb
        except Exception as exc:
            print(f"[scores] WARN: {img_path}: {exc}", file=sys.stderr)
    return out


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--enroll", default="data/eval/enroll", help="Enrollment image directory")
    parser.add_argument("--test", default="data/eval", help="Test image directory")
    parser.add_argument("--manifest", default="data/eval/metadata.csv", help="Metadata CSV path")
    parser.add_argument("--out", default="results/scores.csv", help="Output CSV path")
    args = parser.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Load manifest to map person -> test images
    manifest_path = Path(args.manifest)
    if not manifest_path.exists():
        print(f"[scores] ERROR: manifest not found: {manifest_path}")
        print("[scores] Run 'python -m frs.eval.collect' first to capture data.")
        return 1

    person_images: Dict[str, List[str]] = {}
    with open(manifest_path, "r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            person_images.setdefault(row["person"], []).append(row["file"])

    if not person_images:
        print("[scores] ERROR: no entries in manifest")
        return 1

    print(f"[scores] Found {len(person_images)} people in manifest")

    # Collect all images
    all_images: List[Path] = []
    for imgs in person_images.values():
        for p in imgs:
            all_images.append(Path(p))
    # Add enrollment images
    enroll_dir = Path(args.enroll)
    if enroll_dir.exists():
        all_images.extend(sorted(enroll_dir.glob("*.jpg")))
        all_images.extend(sorted(enroll_dir.glob("*.png")))

    # Deduplicate
    all_images = list(dict.fromkeys(all_images))
    print(f"[scores] Embedding {len(all_images)} images...")

    detector = Detector()
    embedder = Embedder()
    embeddings = _embed_all(all_images, detector, embedder)
    detector.close()
    embedder.close()

    print(f"[scores] Embedded {len(embeddings)} images with faces")

    # Build person -> embeddings map (using manifest person labels)
    person_embs: Dict[str, List[np.ndarray]] = {}
    for img_path, emb in embeddings.items():
        # Find person from manifest
        person = None
        for p, imgs in person_images.items():
            if img_path in imgs:
                person = p
                break
        if person is None:
            # Enrollment image — try to infer from path
            for p in person_images:
                if p in img_path:
                    person = p
                    break
        if person is None:
            continue
        person_embs.setdefault(person, []).append(emb)

    # Compute genuine and impostor pairs
    genuine: List[float] = []
    impostor: List[float] = []

    people = sorted(person_embs.keys())
    for person, embs in person_embs.items():
        # Genuine: all pairs within the same person
        for i in range(len(embs)):
            for j in range(i + 1, len(embs)):
                genuine.append(_cosine(embs[i], embs[j]))
        # Impostor: pairs between this person and every other person
        for other in people:
            if other == person:
                continue
            for e_other in person_embs[other]:
                for e_self in embs:
                    impostor.append(_cosine(e_self, e_other))

    # Write CSV
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["type", "score"])
        for s in genuine:
            writer.writerow(["genuine", f"{s:.6f}"])
        for s in impostor:
            writer.writerow(["impostor", f"{s:.6f}"])

    print(f"[scores] Wrote {len(genuine)} genuine + {len(impostor)} impostor pairs to {out_path}")
    if genuine:
        print(f"[scores] Genuine: mean={np.mean(genuine):.4f} std={np.std(genuine):.4f} "
              f"min={np.min(genuine):.4f} max={np.max(genuine):.4f}")
    if impostor:
        print(f"[scores] Impostor: mean={np.mean(impostor):.4f} std={np.std(impostor):.4f} "
              f"min={np.min(impostor):.4f} max={np.max(impostor):.4f}")

    return 0


if __name__ == "__main__":
    sys.exit(main())