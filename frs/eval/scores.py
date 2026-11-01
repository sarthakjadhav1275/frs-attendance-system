"""E2 score-pair computation: genuine (same-session & cross-session) and impostor similarities.

Reads metadata manifest (e.g. ``data/eval/metadata.csv``) with columns:
  person_id, session_id, lighting, distance, yaw, accessory, file
and computes:
  - Genuine same-session pairs: same person, same session (optimistic)
  - Genuine cross-session pairs: same person, different sessions (realistic)
  - Impostor pairs: different people

Writes ``pair_scores.csv`` with columns:
  p1, p2, session1, session2, same_session, score
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Dict, List, NamedTuple, Tuple

import cv2
import numpy as np

from frs.core.detect import Detector
from frs.core.embed import Embedder


class SampleMeta(NamedTuple):
    person_id: str
    session_id: str
    file_path: Path


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Compute cosine similarity between two unit-normalised float32 vectors."""
    return float(np.dot(a, b))


def check_metadata(manifest_path: Path) -> Tuple[bool, str, Dict[str, Any]]:
    """Check evaluation metadata.csv and return status, detail, and counts."""
    if not manifest_path.exists():
        return False, f"Manifest '{manifest_path}' does not exist.", {}

    samples: List[SampleMeta] = []
    with open(manifest_path, "r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            pid = row.get("person_id") or row.get("person", "")
            sid = row.get("session_id") or row.get("session", "1")
            fpath = Path(row.get("file", ""))
            if pid and fpath:
                samples.append(SampleMeta(person_id=pid, session_id=str(sid), file_path=fpath))

    total_images = len(samples)
    persons = sorted(set(s.person_id for s in samples))
    num_persons = len(persons)
    sessions_per_person: Dict[str, set[str]] = {}
    for s in samples:
        sessions_per_person.setdefault(s.person_id, set()).add(s.session_id)

    persons_multi_session = sum(1 for p, sess in sessions_per_person.items() if len(sess) >= 2)

    stats = {
        "total_images": total_images,
        "num_persons": num_persons,
        "persons_multi_session": persons_multi_session,
        "sessions_per_person": {p: len(sess) for p, sess in sessions_per_person.items()},
    }

    if num_persons == 0 or total_images == 0:
        return False, "Metadata manifest is empty.", stats

    if persons_multi_session < 5:
        detail = (
            f"T3 blocked on data: need evaluation dataset with known identity and session IDs. "
            f"Existing data has {total_images} images / {num_persons} persons, "
            f"with only {persons_multi_session} persons having >=2 sessions (spec requires >=5)."
        )
        return False, detail, stats

    return True, f"Dataset valid with {total_images} images across {num_persons} persons.", stats


def compute_pair_scores(
    samples: List[SampleMeta],
    embeddings: Dict[str, np.ndarray],
    out_csv_path: Path,
) -> List[Dict[str, Any]]:
    """Compute pair-level similarities and write to pair_scores.csv."""
    out_csv_path.parent.mkdir(parents=True, exist_ok=True)
    rows: List[Dict[str, Any]] = []

    # Valid samples with embeddings
    valid_samples = [s for s in samples if str(s.file_path) in embeddings]

    n = len(valid_samples)
    for i in range(n):
        s1 = valid_samples[i]
        e1 = embeddings[str(s1.file_path)]
        for j in range(i + 1, n):
            s2 = valid_samples[j]
            e2 = embeddings[str(s2.file_path)]
            score = cosine_similarity(e1, e2)
            same_person = s1.person_id == s2.person_id
            same_session = same_person and (s1.session_id == s2.session_id)

            rows.append({
                "p1": s1.person_id,
                "p2": s2.person_id,
                "session1": s1.session_id,
                "session2": s2.session_id,
                "same_person": same_person,
                "same_session": same_session,
                "score": f"{score:.6f}",
            })

    with open(out_csv_path, "w", newline="", encoding="utf-8") as fh:
        fieldnames = ["p1", "p2", "session1", "session2", "same_person", "same_session", "score"]
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default="data/eval/metadata.csv", help="Path to metadata.csv")
    parser.add_argument("--out", default="results/pair_scores.csv", help="Output pair_scores.csv path")
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    valid, message, stats = check_metadata(manifest_path)
    if not valid:
        print(f"[scores] {message}", file=sys.stderr)
        return 1

    print(f"[scores] {message}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
