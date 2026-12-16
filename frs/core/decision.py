"""Decision logic: k-of-n voting with margin rule.

Per-track state machine: GATING -> LIVENESS -> MATCHING -> DECIDED -> COOLDOWN
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Deque, List, Optional

import numpy as np

from frs.config import load_config
from frs.core.detect import Face
from frs.core.match import Gallery, MatchResult
from frs.core.quality import QualityReport


class DecisionType(Enum):
    """Final decision outcome."""

    ALLOW = "allow"
    DENY = "deny"
    UNKNOWN = "unknown"
    GATING = "gating"       # waiting for quality pass
    LIVENESS = "liveness"   # waiting for liveness challenge
    COOLDOWN = "cooldown"   # duplicate suppression


@dataclass(slots=True)
class Decision:
    """Decision result for a track."""

    decision: DecisionType
    person_id: Optional[str] = None
    score: float = 0.0
    margin: float = 0.0
    liveness: float = 0.0
    quality: Optional[QualityReport] = None
    reason: str = ""


@dataclass
class TrackState:
    """Per-track state for the decision pipeline."""

    track_id: int
    stage: str = "GATING"  # GATING, LIVENESS, MATCHING, DECIDED, COOLDOWN
    quality_history: Deque[QualityReport] = field(default_factory=lambda: deque(maxlen=10))
    match_history: Deque[MatchResult] = field(default_factory=lambda: deque(maxlen=10))
    liveness_scores: Deque[float] = field(default_factory=lambda: deque(maxlen=10))
    decided_person: Optional[str] = None
    decided_at: int = 0
    cooldown_frames: int = 0
    # Carried forward so the overlay can show the match that earned the
    # cooldown instead of the Decision default score of 0.0.
    decided_score: float = 0.0
    decided_margin: float = 0.0


class DecisionEngine:
    """K-of-n voting with margin rule, driven by config.yaml thresholds."""

    def __init__(self, gallery: Gallery, fps: float = 30.0) -> None:
        self.gallery = gallery
        self.cfg = load_config()
        self.tracks: dict[int, TrackState] = {}
        self._frame_counter = 0
        # Frames are not guaranteed to arrive at 30 FPS, especially when
        # several cameras share one inference lock.  The owning camera sets
        # this to its configured processing rate.
        self.fps = max(1.0, float(fps))

    def reset(self) -> None:
        """Clear all tracks and reset frame counter."""
        self.tracks.clear()
        self._frame_counter = 0

    def _get_track(self, track_id: int) -> TrackState:
        if track_id not in self.tracks:
            self.tracks[track_id] = TrackState(track_id=track_id)
        return self.tracks[track_id]

    def _cleanup_tracks(self, active_track_ids: List[int]) -> None:
        """Remove tracks not seen in this frame."""
        to_remove = [tid for tid in list(self.tracks.keys()) if tid not in active_track_ids]
        for tid in to_remove:
            del self.tracks[tid]

    def process(
        self,
        track_id: int,
        face: Face,
        quality: QualityReport,
        liveness_score: float,
        frame_bgr: np.ndarray,
        embed_fn,
    ) -> Decision:
        """Process one frame for a track, return current decision."""
        self._frame_counter += 1
        track = self._get_track(track_id)

        # COOLDOWN / DECIDED check
        if track.stage in ("COOLDOWN", "DECIDED"):
            if track.cooldown_frames > 0:
                track.cooldown_frames -= 1
                return Decision(
                    decision=DecisionType.COOLDOWN,
                    person_id=track.decided_person,
                    score=track.decided_score,
                    margin=track.decided_margin,
                    reason=f"cooldown ({track.cooldown_frames} frames left)",
                )
            else:
                # Cooldown period completed! Reset track state cleanly to GATING
                track.stage = "GATING"
                track.decided_person = None
                track.decided_score = 0.0
                track.decided_margin = 0.0
                track.match_history.clear()
                track.quality_history.clear()
                track.liveness_scores.clear()

        # Stage: GATING - wait for quality pass
        if track.stage == "GATING":
            track.quality_history.append(quality)
            if quality.passed:
                track.stage = "LIVENESS"
            return Decision(
                decision=DecisionType.GATING,
                quality=quality,
                reason=quality.hint or "waiting for quality",
            )

        # Stage: LIVENESS - passive score check
        if track.stage == "LIVENESS":
            track.liveness_scores.append(liveness_score)
            if liveness_score >= self.cfg.liveness.passive_threshold:
                track.stage = "MATCHING"
            return Decision(
                decision=DecisionType.LIVENESS,
                liveness=liveness_score,
                reason=f"liveness {liveness_score:.2f} < {self.cfg.liveness.passive_threshold}",
            )

        # Stage: MATCHING - embed every N frames, collect votes
        if track.stage == "MATCHING":
            embed_every = self.cfg.decision.embed_every_n_frames
            if self._frame_counter % embed_every == 0:
                try:
                    emb = embed_fn(frame_bgr, face)
                    res = self.gallery.search(emb)
                    track.match_history.append(res)
                except Exception as exc:
                    return Decision(
                        decision=DecisionType.DENY,
                        reason=f"embedding failed: {exc}",
                    )

            # Check if we have enough votes
            if len(track.match_history) >= self.cfg.decision.n:
                return self._decide(track)

            return Decision(
                decision=DecisionType.LIVENESS,  # reuse LIVENESS as "matching in progress"
                liveness=liveness_score,
                reason=f"collecting votes ({len(track.match_history)}/{self.cfg.decision.n})",
            )

        return Decision(decision=DecisionType.DENY, reason="unknown stage")

    def _decide(self, track: TrackState) -> Decision:
        """Apply k-of-n voting and margin rule."""
        cfg = self.cfg.decision
        thresh = self.cfg.thresholds

        # Get last n matches
        recent = list(track.match_history)[-cfg.n:]
        if not recent:
            track.stage = "GATING"
            track.match_history.clear()
            return Decision(decision=DecisionType.DENY, reason="no matches")

        # Count votes per person and gather gallery margins
        votes: dict[str, list[float]] = {}
        margins: dict[str, list[float]] = {}
        for res in recent:
            if res.person_id:
                votes.setdefault(res.person_id, []).append(res.score)
                margins.setdefault(res.person_id, []).append(res.margin)

        if not votes:
            track.stage = "GATING"
            track.match_history.clear()
            return Decision(decision=DecisionType.UNKNOWN, reason="no matches above threshold")

        # Find person with most votes
        best_person = max(votes, key=lambda p: len(votes[p]))
        best_scores = votes[best_person]
        vote_count = len(best_scores)

        # Margin rule: must separate from gallery runner-up (gallery margin)
        # AND from any conflicting votes in the window (voting margin)
        gallery_margins = margins.get(best_person, [0.0])
        avg_gallery_margin = float(np.mean(gallery_margins))

        other_best = 0.0
        for person, scores in votes.items():
            if person == best_person:
                continue
            other_best = max(other_best, max(scores))

        avg_score = float(np.mean(best_scores))
        voting_margin = avg_score - other_best
        margin = min(avg_gallery_margin, voting_margin)

        # Active threshold depends on mode
        tau = thresh.tau_entry if self.cfg.storage.mode == "entry" else thresh.tau_attendance

        # Decision
        if (vote_count >= cfg.k and
            avg_score >= tau and
            margin >= thresh.margin_delta):

            track.decided_person = best_person
            track.decided_score = avg_score
            track.decided_margin = margin
            track.stage = "COOLDOWN"
            track.cooldown_frames = max(1, int(self.cfg.operation.cooldown_s * self.fps))
            return Decision(
                decision=DecisionType.ALLOW,
                person_id=best_person,
                score=avg_score,
                margin=margin,
                reason=f"k={vote_count}/{cfg.n} score={avg_score:.3f} margin={margin:.3f}",
            )
        else:
            track.stage = "GATING"  # reset, try again
            track.match_history.clear()
            is_unknown = avg_score < tau
            return Decision(
                decision=DecisionType.UNKNOWN if is_unknown else DecisionType.DENY,
                score=avg_score,
                margin=margin,
                reason=f"k={vote_count}/{cfg.n} score={avg_score:.3f} margin={margin:.3f} (need k>={cfg.k}, tau>={tau}, margin>={thresh.margin_delta})",
            )

    def cleanup(self, active_track_ids: List[int]) -> None:
        self._cleanup_tracks(active_track_ids)


def decide(track: TrackState, gallery: Gallery, config) -> Decision:
    """Convenience function (not used by engine)."""
    engine = DecisionEngine(gallery)
    # Not fully implemented as convenience; use DecisionEngine class
    return Decision(decision=DecisionType.DENY, reason="use DecisionEngine")


if __name__ == "__main__":
    # Quick test
    from frs.core.match import Gallery
    from frs.core.detect import Face
    import numpy as np

    gal = Gallery()
    # Add dummy embeddings
    for name in ["alice", "bob"]:
        for _ in range(3):
            e = np.random.randn(512).astype(np.float32)
            e = e / np.linalg.norm(e)
            gal.add(name, e)

    engine = DecisionEngine(gal)
    print("DecisionEngine initialized")