"""IoU-based face tracker.

Maintains track IDs across frames using simple IoU matching.
Tracks have a state machine: NEW -> ACTIVE -> LOST -> REMOVED
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

import numpy as np

from frs.core.detect import Face


@dataclass(slots=True)
class Track:
    """A tracked face across frames."""

    track_id: int
    bbox: np.ndarray  # (4,) float32 [x1, y1, x2, y2]
    landmark: np.ndarray  # (5, 2) float32
    det_score: float
    age: int = 0  # frames since creation
    hits: int = 1  # total detections matched
    time_since_update: int = 0
    state: str = "NEW"  # NEW, ACTIVE, LOST, REMOVED
    face: Optional[Face] = None

    def update(self, face: Face) -> None:
        """Update track with a new detection."""
        self.bbox = face.bbox.copy()
        self.landmark = face.landmark.copy()
        self.det_score = face.det_score
        self.face = face
        self.age += 1
        self.hits += 1
        self.time_since_update = 0
        if self.state in ("NEW", "LOST"):
            self.state = "ACTIVE"

    def predict(self) -> None:
        """Advance track by one frame without detection."""
        self.age += 1
        self.time_since_update += 1
        self.face = None
        if self.time_since_update > 5:  # max age before removal
            self.state = "REMOVED"
        elif self.state == "ACTIVE":
            self.state = "LOST"


def _iou(bbox1: np.ndarray, bbox2: np.ndarray) -> float:
    """Intersection over Union of two bboxes [x1, y1, x2, y2]."""
    x1 = max(bbox1[0], bbox2[0])
    y1 = max(bbox1[1], bbox2[1])
    x2 = min(bbox1[2], bbox2[2])
    y2 = min(bbox1[3], bbox2[3])

    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area1 = (bbox1[2] - bbox1[0]) * (bbox1[3] - bbox1[1])
    area2 = (bbox2[2] - bbox2[0]) * (bbox2[3] - bbox2[1])
    union = area1 + area2 - inter
    return inter / union if union > 0 else 0.0


class Tracker:
    """Simple IoU tracker for faces."""

    def __init__(
        self,
        iou_threshold: float = 0.3,
        max_age: int = 30,
        min_hits: int = 1,
    ) -> None:
        """
        Args:
            iou_threshold: Minimum IoU to associate detection to track.
            max_age: Frames to keep a track without updates before removal.
            min_hits: Minimum hits before a track is considered confirmed.
        """
        self.iou_threshold = iou_threshold
        self.max_age = max_age
        self.min_hits = min_hits
        self.tracks: List[Track] = []
        self._next_id = 1

    def update(self, faces: List[Face]) -> List[Track]:
        """
        Match detections to existing tracks, create new tracks for unmatched detections.

        Returns:
            List of confirmed tracks (hits >= min_hits, state != REMOVED),
            sorted by track_id.
        """
        matched_tracks = set()
        matched_dets = set()

        if self.tracks and faces:
            iou_matrix = np.zeros((len(self.tracks), len(faces)), dtype=np.float32)
            for i, track in enumerate(self.tracks):
                for j, face in enumerate(faces):
                    iou_matrix[i, j] = _iou(track.bbox, face.bbox)

            # Greedy assignment: highest IoU first
            pairs = []
            for i in range(len(self.tracks)):
                for j in range(len(faces)):
                    if iou_matrix[i, j] >= self.iou_threshold:
                        pairs.append((iou_matrix[i, j], i, j))
            pairs.sort(reverse=True, key=lambda x: x[0])

            for _, i, j in pairs:
                if i not in matched_tracks and j not in matched_dets:
                    self.tracks[i].update(faces[j])
                    matched_tracks.add(i)
                    matched_dets.add(j)

            # Unmatched detections -> new tracks
            for j, face in enumerate(faces):
                if j not in matched_dets:
                    self.tracks.append(
                        Track(
                            track_id=self._next_id,
                            bbox=face.bbox.copy(),
                            landmark=face.landmark.copy(),
                            det_score=face.det_score,
                            face=face,
                        )
                    )
                    self._next_id += 1

            # Advance unmatched tracks (they lost their detection this frame)
            for i, track in enumerate(self.tracks):
                if i not in matched_tracks:
                    track.predict()
        elif faces:
            # No existing tracks, create new ones
            for face in faces:
                self.tracks.append(
                    Track(
                        track_id=self._next_id,
                        bbox=face.bbox.copy(),
                        landmark=face.landmark.copy(),
                        det_score=face.det_score,
                        face=face,
                    )
                )
                self._next_id += 1

        # Remove dead tracks
        self.tracks = [t for t in self.tracks if t.state != "REMOVED"]

        # Return confirmed tracks only (hits >= min_hits)
        active = [t for t in self.tracks if t.hits >= self.min_hits]
        active.sort(key=lambda t: t.track_id)
        return active

    def reset(self) -> None:
        """Clear all tracks."""
        self.tracks.clear()
        self._next_id = 1


if __name__ == "__main__":
    # Quick test
    from frs.core.detect import Detector, Face
    import cv2

    det = Detector()
    tracker = Tracker()

    cap = cv2.VideoCapture(0)
    for _ in range(10):
        ok, frame = cap.read()
        if not ok:
            break
        faces = det.detect(frame)
        tracks = tracker.update(faces)
        print(f"Frame: {len(faces)} faces -> {len(tracks)} tracks")
        for t in tracks:
            print(f"  ID={t.track_id} state={t.state} age={t.age} hits={t.hits}")
    cap.release()
    det.close()