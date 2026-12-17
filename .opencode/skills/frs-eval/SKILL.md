---
name: FRS Evaluation Harness
description: Run, record or audit FRS experiments E1-E6 and hardening tracks T0-T8 under docs/EVALUATION_PROTOCOL.md. Use when adding or re-running an evaluation script in frs/eval, changing thresholds in config.yaml, writing a section in docs/results.md, or when asked whether a calibration or liveness claim is backed by data.
---

# FRS Evaluation Harness

An experiment is not a result until its script, CSV/PNG output and dated
summary row exist together. Follow `docs/EVALUATION_PROTOCOL.md`; this skill
is the working checklist.

## Where things live

- Experiment code: `frs/eval/` only. Do not put measurement code in
  `frs/core/` or `frs/service/`.
- Raw data: `data/eval/` (gitignored). Consented volunteers only.
- Outputs: `results/` (gitignored), CSV + PNG, written by the script.
- Write-up: append a dated section to `docs/results.md`. Never rewrite an old
  result silently; mark superseded numbers as historical.
- Tests: `tests/test_roc.py`, `test_ident_eval.py`, `test_spoof.py`,
  `test_ablations.py`, `test_bench.py`, `test_benchmark_models.py`,
  `test_benchmark_timing.py`, `test_stats.py`.

## Existing scripts

| Script | Covers |
|---|---|
| `frs/eval/collect.py` | capture sessions and `data/eval/metadata.csv` |
| `frs/eval/scores.py`, `roc.py` | E2 threshold calibration; ROC/DET |
| `frs/eval/ident_eval.py` | rank-1 identification accuracy, EER, TAR@FAR |
| `frs/eval/ablate_gate.py`, `ablate_voting.py` | E3 quality gate, E4 voting |
| `frs/eval/spoof_tests.py` | E5 / T4 presentation attacks (PAD) |
| `frs/eval/bench.py`, `benchmark_timing.py` | E6 latency and per-stage timing |
| `frs/eval/benchmark_models.py` | E1 buffalo_l vs buffalo_s |
| `frs/eval/stats.py` | Wilson CI, rule of three, shared statistics |

## Before running

1. Check that the data the experiment needs exists. Today
   `data/eval/metadata.csv` and `data/eval/spoof/` are **not** in the repo,
   so T3 calibration (EER, TAR@FAR) and T4 (PAD) cannot produce real numbers.
   Say so; do not fabricate a dataset or use unconsented images.
2. Fix random seeds and record software versions (Python, onnxruntime,
   insightface, OpenCV) and the hardware profile. The known machine is a
   Ryzen 5 4600H / 16 GB RAM / GTX 1650, running
   `CPUExecutionProvider` because the CUDA provider is not initialised.
3. Make sure the experiment does not tune a threshold on the same split used
   to report the final number.
4. Never edit a claimed result in place to match a new run. Add the new run
   and state which row supersedes which.

## Running

```powershell
.venv\Scripts\python.exe -m pytest -q tests/test_roc.py tests/test_ident_eval.py tests/test_spoof.py tests/test_ablations.py tests/test_bench.py tests/test_benchmark_models.py tests/test_benchmark_timing.py tests/test_stats.py
.venv\Scripts\python.exe -m frs.eval.<script>
```

Check that the command wrote a non-empty CSV and PNG to `results/` before
touching `docs/results.md`. If it only ran on fixture or synthetic data, the
summary must say "fixture data — not a measurement".

## Recording a result in docs/results.md

Append a section with:

- Title, date (UTC date is fine here), branch or commit, script name.
- Hardware and provider, e.g. `CPUExecutionProvider`.
- The number of trials `n` next to every rate, with a 95% Wilson confidence
  interval. With zero errors in `n` trials, state the rule-of-three bound
  `3/n`; do not claim a rate below it.
- Per-condition breakdowns that the protocol requires (per attack type for
  E5, per lighting/distance/pose/accessory for E3). Never average attack
  types away.
- The artifact paths: `results/<file>.csv` and `.png`.
- Limits and what the result does **not** show.

Honesty constraints from `AGENTS.md` and the protocol:

- Liveness claims must cite an E5 row from `docs/results.md`. Without one,
  the wording is "not yet measured".
- The current thresholds are `tau_attendance: 0.550`,
  `tau_entry: 0.650`, `margin_delta: 0.100` in `config.yaml`. The older
  values 0.35 / 0.50 / 0.05 are historical calibration only; do not present
  them as current.
- Do not claim a security property that was not tested (no "replay-proof",
  no "certified", no "FAR below X" without the trial count).

## Output format when reporting an experiment

```text
Experiment:   <E1-E6 / Tn>
Data:         <path, n trials, or MISSING -> blocked>
Ran:          <script, tests pass/skip counts>
Artifacts:    results/<csv>, results/<png> | none
Summary:      docs/results.md section added | unchanged (reason)
Supersedes:   <old row or none>
Limits:       <one or two sentences>
```
