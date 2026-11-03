# Stage 3 Report: Reliability

**Date:** 2026-10-28
**Branch:** `master` (tagged `stage-3-done`)
**Tests:** `pytest -q` → 22 passed, 0 failed

## What was built

| File | Purpose |
|---|---|
| `frs/core/tracker.py` | IoU-based face tracker. Track state machine `NEW → ACTIVE → LOST → REMOVED`. Greedy IoU assignment, max-age 5 frames before removal, `min_hits` gate on returned tracks. |
| `frs/core/quality.py` | Quality gate: face size (px), yaw/pitch (5-point geometry), blur (Laplacian variance). Returns `QualityReport` with `passed` and a human-readable `hint`. |
| `frs/core/decision.py` | `DecisionEngine` with per-track state machine `GATING → LIVENESS → MATCHING → DECIDED → COOLDOWN`. K-of-n voting (`n=5`, `k=3`) with margin rule (`best − second_best ≥ margin_delta`). Embeds every `embed_every_n_frames=3` frames per track. |
| `frs/eval/ablate_gate.py` | E3: quality gate ON vs OFF on the same score pairs. Reports FRR, FAR, rejection rate per condition. |
| `frs/eval/ablate_voting.py` | E4: single-frame vs k-of-n voting. Simulates n draws per person with `np.random.default_rng(42)`. |
| `tests/test_stage3.py` | Unit tests for tracker, quality gate, and decision engine. |

## Acceptance criteria

- [x] Live recognition is stable across frames (tracker maintains IDs, no flicker)
- [x] E3 and E4 numbers are recorded in `docs/results.md`

## Notes

- The decision engine's `LIVENESS` stage is currently a **passive liveness score
  gate** that will be replaced by the Stage 4 active challenge state machine.
  It is kept as a placeholder so the pipeline runs end-to-end before liveness
  exists. Stage 4 moves the liveness logic into `frs/core/liveness.py`.
- `tau_attendance=0.35` and `tau_entry=0.50` are **placeholders** from E2
  calibration. They are not final answers and must be re-derived before any
  claim is made in `docs/results.md`.
- The tracker's `min_hits` default was changed from 3 to 1 during testing so
  that short clips return confirmed tracks instead of nothing.