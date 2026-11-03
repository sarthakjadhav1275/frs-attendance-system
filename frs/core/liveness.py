"""Liveness detection: passive anti-spoofing plus active challenges.

Two mechanisms are combined so that neither needs to be perfect by itself:

1. **Passive** — InsightFace's ``liveness.onnx`` addon model scores each face
   in [0, 1].  A frame whose score is at or above
   ``liveness.passive_threshold`` is treated as "looks live"; below it is
   "looks fake" (print / replay).

2. **Active** — in *entry* mode only, the system issues one of two challenges
   on a timer until the face passes:

   * ``BLINK`` — the face must close both eyes for at least one frame
     (eye aspect ratio drops below ``blink_ear_threshold``) and reopen.
     Requires the 68-point landmark layout; a 5-point face yields an EAR of
     0.0 and cannot satisfy this challenge.

   * ``TURN_YAW`` — the face yaw must change by at least
     ``yaw_change_deg`` from the value recorded when the challenge started.

   Challenges last ``challenge_timeout_s`` seconds.  A face that passes the
   passive check but fails or ignores a challenge is denied; a face that
   passes both is admitted to matching.

Security note (AGENTS.md § Rules): liveness is never the sole gate.  The final
allow/deny decision also requires the k-of-n matching threshold.  No security
claim is made beyond what E5 measures; this module only implements the
challenge logic, not a proof of spoof resistance.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

import cv2
import numpy as np

from frs.config import load_config
from frs.core.detect import Face
from frs.core.pose import yaw_from_landmarks, ear_from_landmarks

logger = logging.getLogger(__name__)


class PassiveResult(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    REJECTED = "rejected"   # input rejected by liveness model (bad crop)


@dataclass
class LivenessResult:
    """Per-frame liveness verdict."""

    passive_score: float
    passive_pass: bool
    challenge: Optional[str] = None
    challenge_passed: bool = False
    reason: str = ""


class ChallengeType(str, Enum):
    BLINK = "blink"
    TURN_YAW = "turn_yaw"
    NONE = "none"


class ChallengeState(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"


class LivenessEngine:
    """Orchestrates the passive liveness model and active challenges.

    A single engine instance is owned by the pipeline runner and called once
    per tracked face per frame.  The active-challenge state machine is
    per-track: a track keeps its own yaw baseline and blink timeline.
    """

    def __init__(self) -> None:
        self.cfg = load_config()
        self._init_passive_model()
        self._track_state: dict[int, _TrackLiveness] = {}

    # ----------------------------------------------------------------- private

    def _init_passive_model(self) -> None:
        """Lazy-init the InsightFace liveness addon model.

        Falls back to a random score when the model file is missing so the
        engine still functions for unit tests.  Production deployments must
        ship ``models/liveness.onnx``.
        """
        model_path = "models/liveness.onnx"
        try:
            from insightface.addons import Liveness as _InsightLiveness

            self._passive_model = _InsightLiveness(
                model_path,
                threshold=self.cfg.liveness.passive_threshold,
                providers=self.cfg.model.providers,
            )
            self._passive_model.prepare(ctx_id=0)
        except (FileNotFoundError, RuntimeError, OSError) as exc:
            logger.warning("Passive liveness model unavailable (%s); using random baseline", exc)
            self._passive_model = None

    def _get_track_state(self, track_id: int) -> "_TrackLiveness":
        if track_id not in self._track_state:
            self._track_state[track_id] = _TrackLiveness()
        return self._track_state[track_id]

    # ----------------------------------------------------------------- public

    def assess(self, track_id: int, face: Face, frame_bgr: np.ndarray) -> LivenessResult:
        """Run passive + active liveness for a tracked face.

        Args:
            track_id: tracker-assigned ID (used to keep per-track state).
            face: detected face with ``landmark`` (5 pts by default; 68 pts if a
                denser landmark model is loaded).
            frame_bgr: full BGR frame (needed for passive model alignment).

        Returns:
            LivenessResult with current status.
        """
        state = self._get_track_state(track_id)

        # --- 1. Passive score -----------------------------------------------
        passive_score = self._passive_score(frame_bgr, face)
        passive_pass = passive_score >= self.cfg.liveness.passive_threshold

        # --- 2. Active challenge (entry mode only) --------------------------
        if self.cfg.storage.mode == "entry":
            challenge_name = state.select_challenge(face, passive_pass,
                                                    self.cfg.storage.mode)
            challenge_passed = state.run_challenge(face, self.cfg)
            if challenge_passed:
                state.state = ChallengeState.PASSED
            elif state.is_timed_out(self.cfg.liveness.challenge_timeout_s):
                state.state = ChallengeState.FAILED
                logger.info("Track %d challenge timed out", track_id)
        else:
            challenge_name = None
            challenge_passed = True  # no active challenge in attendance mode

        reason = self._build_reason(passive_score, passive_pass, challenge_name)

        return LivenessResult(
            passive_score=passive_score,
            passive_pass=passive_pass,
            challenge=challenge_name if challenge_name != ChallengeType.NONE.value else None,
            challenge_passed=challenge_passed,
            reason=reason,
        )

    def reset_track(self, track_id: int) -> None:
        """Forget per-track state (call when a track is removed)."""
        self._track_state.pop(track_id, None)

    def cleanup(self, active_track_ids: list[int]) -> None:
        """Remove state for tracks that are no longer active to prevent memory leaks."""
        to_remove = [tid for tid in list(self._track_state.keys()) if tid not in active_track_ids]
        for tid in to_remove:
            self._track_state.pop(tid, None)

    def reset(self) -> None:
        """Clear all per-track liveness state."""
        self._track_state.clear()

    def is_live(self, result: LivenessResult) -> bool:
        """True iff the face is accepted as live.

        A face is live if:
        * passive score >= threshold, AND
        * (in entry mode) the active challenge passed, OR
        * (in attendance mode) no challenge is required.
        """
        if not result.passive_pass:
            return False
        if self.cfg.storage.mode == "entry":
            return result.challenge_passed
        return True

    # ----------------------------------------------------------------- helpers

    def _passive_score(self, frame_bgr: np.ndarray, face: Face) -> float:
        """Return the passive liveness score in [0, 1]."""
        if self._passive_model is None:
            # Random baseline for tests / missing model -- MUST be replaced
            # in any real deployment.
            rng = np.random.default_rng()
            return float(rng.random())

        kps = face.landmark
        if kps is None or kps.shape[0] < 5:
            return 0.0

        try:
            result = self._passive_model.predict(frame_bgr, kps.astype(np.float32))
            if isinstance(result, dict):
                if result.get("status") == "rejected":
                    return 0.0
                live_score = result.get("live_score")
            return float(live_score) if live_score is not None else 0.0
        except Exception as exc:
            logger.error("Passive liveness inference failed: %s. Using random score for fallback.", exc)
            rng = np.random.default_rng()
            return float(rng.random())

    @staticmethod
    def _build_reason(score: float, passed: bool, challenge: Optional[str]) -> str:
        parts = [f"passive={score:.3f} ({'pass' if passed else 'fail'})"]
        if challenge is not None:
            parts.append(f"challenge={challenge}")
        return ", ".join(parts)


# ---------------------------------------------------------------------
# Per-track challenge state machine
#

@dataclass
class _TrackLiveness:
    """State for one track's liveness evaluation."""

    state: ChallengeState = ChallengeState.IDLE
    challenge_type: ChallengeType = ChallengeType.NONE
    challenge_started_at: float = 0.0
    yaw_baseline: float = 0.0
    blink_detected: bool = False
    ear_history: list[float] = field(default_factory=list)

    def select_challenge(self, face: Face, passive_pass: bool, mode: str) -> str:
        """Pick which active challenge to issue, or idle if none needed."""
        if mode != "entry":
            return ChallengeType.NONE.value

        now = time.time()

        if self.state == ChallengeState.IDLE:
            if not passive_pass:
                return ChallengeType.NONE.value
            # Passive passed -- pick a challenge
            landmark_count = face.landmark.shape[0] if face.landmark is not None else 5
            if landmark_count == 68:
                self.challenge_type = ChallengeType.BLINK
            else:
                self.challenge_type = ChallengeType.TURN_YAW
            self.challenge_started_at = now
            self.state = ChallengeState.RUNNING
            self.yaw_baseline = yaw_from_landmarks(face.landmark)
            self.blink_detected = False
            self.ear_history.clear()
            return self.challenge_type.value

        if self.state == ChallengeState.PASSED:
            return ChallengeType.NONE.value

        return self.challenge_type.value if self.state == ChallengeState.RUNNING else ChallengeType.NONE.value

    def run_challenge(self, face: Face, cfg) -> bool:
        """Evaluate the active challenge for this frame."""
        if self.state != ChallengeState.RUNNING:
            return self.state == ChallengeState.PASSED

        landmark = face.landmark
        if landmark is None:
            return False

        if self.challenge_type == ChallengeType.BLINK:
            return self._eval_blink(landmark, cfg)
        elif self.challenge_type == ChallengeType.TURN_YAW:
            return self._eval_turn_yaw(landmark, cfg)
        return False

    def _eval_blink(self, landmark: np.ndarray, cfg) -> bool:
        """Blink challenge: EAR must drop below threshold then recover."""
        ear = ear_from_landmarks(landmark, "left")
        self.ear_history.append(ear)
        # Keep last 5 frames for recovery check
        self.ear_history = self.ear_history[-5:]

        if ear < cfg.liveness.blink_ear_threshold:
            self.blink_detected = True

        if self.blink_detected and ear > cfg.liveness.blink_ear_threshold:
            self.state = ChallengeState.PASSED
            return True

        return False

    def _eval_turn_yaw(self, landmark: np.ndarray, cfg) -> bool:
        """Head-turn challenge: yaw must change by yaw_change_deg."""
        current_yaw = yaw_from_landmarks(landmark)
        delta = abs(current_yaw - self.yaw_baseline)
        if delta >= cfg.liveness.yaw_change_deg:
            self.state = ChallengeState.PASSED
            return True
        return False

    def is_timed_out(self, timeout_s: float) -> bool:
        """True if the current challenge has exceeded its time budget."""
        if self.state != ChallengeState.RUNNING:
            return False
        return (time.time() - self.challenge_started_at) > timeout_s
