"""Face gallery: store embeddings per person and search by cosine similarity.

Embeddings are float32[512], L2-normalized. Similarity = dot product.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np


@dataclass(slots=True)
class MatchResult:
    """Result of a gallery search.

    Attributes:
        person_id: Identifier of the matched person (or None if no match).
        score: Cosine similarity (0..1) of the best embedding.
        margin: Difference between best and second-best score (0..1).
    """

    person_id: Optional[str]
    score: float
    margin: float


class Gallery:
    """In-memory gallery with per-person embedding lists.

    Each person can have multiple embeddings (e.g., from multi-image enrollment).
    Search returns the best match across all embeddings with a margin check.
    """

    def __init__(self) -> None:
        self._data: Dict[str, List[np.ndarray]] = {}  # person_id -> [emb1, emb2, ...]
        # Camera workers search the gallery concurrently while the API thread
        # may add or remove enrollments.  A re-entrant lock keeps both safe.
        self._lock = threading.RLock()

    def add(self, person_id: str, embedding: np.ndarray) -> None:
        """Add an embedding for a person.

        Args:
            person_id: Unique identifier for the person.
            embedding: float32[512], L2-normalized.
        """
        emb = embedding.astype(np.float32, copy=False)
        # Ensure unit norm
        norm = np.linalg.norm(emb)
        if norm > 0:
            emb = emb / norm
        with self._lock:
            self._data.setdefault(person_id, []).append(emb)

    def remove(self, person_id: str) -> bool:
        """Remove all embeddings for a person. Returns True if existed."""
        with self._lock:
            if person_id in self._data:
                del self._data[person_id]
                return True
            return False

    def clear(self) -> None:
        """Clear all embeddings from the gallery."""
        with self._lock:
            self._data.clear()

    def get(self, person_id: str) -> List[np.ndarray]:
        """Return all embeddings for a person (empty list if unknown)."""
        with self._lock:
            return list(self._data.get(person_id, []))

    def people(self) -> List[str]:
        """Return sorted list of enrolled person IDs."""
        with self._lock:
            return sorted(self._data.keys())

    def search(
        self,
        query: np.ndarray,
        top_k: int = 1,
    ) -> MatchResult:
        """Find the best match for a query embedding.

        Args:
            query: float32[512], L2-normalized query embedding.
            top_k: Number of top scores to consider per person for averaging
                   (unused in v1; best single embedding is used).

        Returns:
            MatchResult with person_id (or None), best score, and margin.
        """
        query = query.astype(np.float32, copy=False)
        norm = np.linalg.norm(query)
        if norm > 0:
            query = query / norm

        with self._lock:
            if not self._data:
                return MatchResult(person_id=None, score=0.0, margin=0.0)

            best_person = None
            best_score = -1.0
            second_best = -1.0

            for person_id, embs in self._data.items():
                if not embs:
                    continue
                # Stack embeddings: (n, 512) @ (512,) -> (n,) cosine scores
                mat = np.stack(embs, axis=0)  # (n, 512)
                scores = mat @ query  # cosine since both normalized
                person_best = float(np.max(scores))

                if person_best > best_score:
                    second_best = best_score
                    best_score = person_best
                    best_person = person_id
                elif person_best > second_best:
                    second_best = person_best

            margin = best_score - second_best if second_best >= 0 else best_score
            return MatchResult(person_id=best_person, score=best_score, margin=margin)

    def save(self, path: Path | str) -> None:
        """Save gallery to .npz file.

        Format: each person's embeddings concatenated with a separator key.
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            save_dict = {}
            for person_id, embs in self._data.items():
                if embs:
                    save_dict[person_id] = np.stack(embs, axis=0)  # (n, 512)
        np.savez_compressed(path, **save_dict)

    @classmethod
    def load(cls, path: Path | str) -> "Gallery":
        """Load gallery from .npz file."""
        gallery = cls()
        path = Path(path)
        if not path.exists():
            return gallery
        data = np.load(path)
        for person_id, arr in data.items():
            # arr is (n, 512)
            for i in range(arr.shape[0]):
                gallery.add(person_id, arr[i])
        return gallery

    def __len__(self) -> int:
        """Total number of embeddings across all people."""
        with self._lock:
            return sum(len(v) for v in self._data.values())

    def __contains__(self, person_id: str) -> bool:
        with self._lock:
            return person_id in self._data


if __name__ == "__main__":
    # Quick test
    gal = Gallery()
    for i in range(3):
        e = np.random.randn(512).astype(np.float32)
        e = e / np.linalg.norm(e)
        gal.add("alice", e)
    for i in range(2):
        e = np.random.randn(512).astype(np.float32)
        e = e / np.linalg.norm(e)
        gal.add("bob", e)

    # Self-match should be ~1.0
    q = np.random.randn(512).astype(np.float32)
    q = q / np.linalg.norm(q)
    res = gal.search(q)
    print(f"Random query: {res}")

    # Test with alice's embedding
    res = gal.search(gal.get("alice")[0])
    print(f"Alice self: {res}")