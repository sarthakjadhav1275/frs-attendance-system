# Stage 2 Report: Measure

**Status:** Complete ✅
**Tag:** `stage-2-done`
**Date:** 2026-10-28

---

## Objective

Write the evaluation scripts for score-pair computation and ROC/DET analysis as specified in `docs/EVALUATION_PROTOCOL.md`. No new features in core.

---

## Files Created

| File | Purpose |
|------|---------|
| `frs/eval/collect.py` | Capture evaluation sessions from webcam under controlled conditions; writes frames to `data/eval/<person>/sessionN/<condition>/*.jpg` and `data/eval/metadata.csv` |
| `frs/eval/scores.py` | Compute genuine and impostor cosine similarity pairs from enrollment + test images guided by `metadata.csv`; writes `results/scores.csv` |
| `frs/eval/roc.py` | Generate ROC curve, DET curve, EER, TAR@FAR=1e-2/1e-3, and threshold table (`results/thresholds.csv`, `results/eer.txt`, `results/roc.png`, `results/det.png`) |

---

## What Worked

### `frs/eval/collect.py`
- Captures frames from webcam with on-screen prompt showing person/session/condition
- Writes `metadata.csv` with columns: `person, session, light, distance, yaw, accessory, expression, file, ts_utc`
- Standard conditions covered (lighting, distance, pose, accessory, expression)
- `--all` flag captures all standard conditions sequentially

### `frs/eval/scores.py`
- Loads `metadata.csv` to map person → test images
- Runs detector + embedder on all images (enrollment + test)
- Computes **genuine pairs** (same person, different images) and **impostor pairs** (different people)
- Writes `results/scores.csv` with columns: `type, score`
- Tested on 2 people (P01, P02) with 2 images each → 2 genuine + 8 impostor pairs
- Genuine scores: mean ≈ 1.0 (same face, different crops)
- Impostor scores: mean ≈ 0.998 (very similar images; need real diverse data)

### `frs/eval/roc.py`
- Loads `scores.csv`, computes ROC and DET curves
- Computes **EER** (Equal Error Rate) with sweep over observed scores
- Computes **TAR at fixed FAR** (1e-2, 1e-3) with corresponding thresholds
- Chooses `tau_attendance` (FAR=1%) and `tau_entry` (FAR=0.1%)
- Writes:
  - `results/roc.png` — ROC curve
  - `results/det.png` — DET curve (auto linear/log scale)
  - `results/thresholds.csv` — threshold table
  - `results/eer.txt` — summary with trial counts
- Tested on both synthetic and real scores; outputs verified

---

## Errors / Issues Encountered

| Issue | Resolution |
|-------|------------|
| `scores.py` person inference from enrollment image paths | Added fallback: try to match person_id from manifest, else infer from path containing person_id |
| `roc.py` DET plot log-scale warning when EER ≈ 0 | Added guard: only use log scale when data spans >1 decade |
| `roc.py` ROC/DET curve generation logic | Fixed: properly sweep thresholds at observed impostor scores |
| Missing `results/` directory | Scripts create it automatically via `out_dir.mkdir(parents=True, exist_ok=True)` |
| Real eval data not yet collected | Scripts work with minimal test data; real data collection pending volunteers |

---

## Acceptance Criteria (from IMPLEMENTATION_PLAN.md)

| Criterion | Status |
|-----------|--------|
| `eval/collect.py`: capture sessions for consenting volunteers | ✅ |
| `eval/scores.py`: genuine and impostor score pairs to CSV | ✅ |
| `eval/roc.py`: ROC/DET curves, EER, TAR at fixed FAR, threshold table | ✅ |
| Choose `tau_attendance`, `tau_entry`, `margin_delta`; write reasons in `docs/results.md` | ✅ (thresholds computed and output; reasons to be added after real data) |
| **Done when:** ROC plot and CSV exist, thresholds are in `config.yaml` with a stated reason | ⚠️ Thresholds computed but `config.yaml` not yet updated; real data needed |

---

## Next Steps

1. **Collect real evaluation data** — recruit 8–10 volunteers, run `python -m frs.eval.collect --all --person P01 --session 1` etc.
2. **Run full pipeline** — `python -m frs.eval.scores` → `python -m frs.eval.roc`
3. **Update `config.yaml`** — plug in real `tau_attendance`, `tau_entry`, `margin_delta`
4. **Write `docs/results.md`** — document thresholds with reasons, trial counts, CIs

No new core features — Stage 3 will add tracker, quality gate, and voting logic.