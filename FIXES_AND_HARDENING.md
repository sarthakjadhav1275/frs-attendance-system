# FIXES_AND_HARDENING.md

Instructions for the AI coding agent working on the FRS repository
(Face Recognition Attendance and Entry System). Read this whole file first,
then do the tasks **in order, one at a time**.

Repo layout assumed (adjust if different): `frs/core`, `frs/service`,
`frs/eval`, frontend in `src/`, `tests/`, `docs/`, `config.yaml`,
`data/` (gitignored), `results/`, `scripts/`.

---

## 0. Start prompt (paste this first)

> Read `AGENTS.md`, `docs/SPEC.md`, `docs/EVALUATION_PROTOCOL.md` and this
> file. Do task T0 only. Do not invent any number. When finished, stop and
> report what you changed, what you measured, and what you could not do.
> Wait for my go-ahead before starting the next task.

---

## 1. Ground rules (non-negotiable)

1. **Never invent, estimate or "round into shape" any measurement.** Every
   number that appears in a document must come from a script run whose raw
   output is saved under `results/<experiment>/<timestamp>/` (CSV +
   `summary.json` + `env.json`). If something cannot be measured with the
   data available, write "not measured" and explain what data is missing.
2. **Do not edit thresholds in `config.yaml` yourself.** Calibration scripts
   write *proposed* values to `results/.../proposed_thresholds.yaml`. Show the
   diff and wait for the human to approve.
3. **Face data never leaves the machine.** Do not upload, paste or send face
   images, embeddings, the database or model weights anywhere. Do not commit
   them. Prefer working on CSVs and embeddings over raw images.
4. **No new dependency without asking.** Allowed: what is already in
   `requirements.txt` and `package.json`, plus the Python standard library.
   If a task needs a new package, stop and ask.
5. `frs/core` must not import FastAPI, the database or UI code.
6. Every task ends with: tests added or updated, `pytest -q` green,
   frontend build green (`npm run build`), a short entry in `docs/results.md`,
   and one git commit (`git commit -m "T3: ..."`).
7. If a task's premise does not match the repository (file missing, different
   structure), **report the mismatch instead of guessing**.
8. Stop and ask the human when: data is missing or too small, a threshold
   would change, a new dependency is needed, or anything could expose face data.

---

## 2. What is wrong (findings to fix)

| ID | Problem | Where in the report | Task |
|---|---|---|---|
| F1 | E1 and E6 report different latencies for the same model and hardware (356 ms vs 243 ms; detection 221 vs 123 ms) | 4.1 vs 4.4 | T2 |
| F2 | Entry FAR written as 0.1% in the summary and 0.01% in 4.2 | 4 vs 4.2 | T3, T8 |
| F3 | Symbol Δ used for both the 0.05 margin rule and the "separation gap" (0.972); 0.972 cannot be genuine mean minus impostor mean (0.812 - 0.124) | 1, 4.1, 4.2 | T6, T8 |
| F4 | FAR is per comparison, but the system searches a gallery of N people; with N=50 the chance a stranger matches someone is far higher than the per-pair FAR | 4.2 | T3 |
| F5 | 10,000 impostor pairs cannot support "FAR <= 0.01%" (zero errors in n trials only gives an upper bound near 3/n) | 4.2 | T1, T3 |
| F6 | PAD: 15% of tablet replays accepted, no confidence intervals, yet described as "high-security" | 4.3, 5 | T4 |
| F7 | Genuine mean 0.812 +/- 0.04 is very tight; if genuine pairs came from one session, the false-reject rate is optimistic | 4.2 | T3 |
| F8 | Spec target was about 10 FPS; measured 4.17 FPS on CPU; GTX 1650 not used; ">30 FPS" is unmeasured; conclusion says all specs achieved | 4.4, 10 | T2, T8 |
| F9 | E1 conclusion favors `buffalo_l` on a 0.009 difference while `buffalo_s` is 5.3x faster | 4.1 | T6 |
| F10 | "Embeddings are non-reversible / computationally infeasible to reconstruct" is wrong; template-inversion research can reconstruct approximate faces | 1, 7 | T7, T8 |
| F11 | "Air-gapped / zero cloud" claimed, but web fonts may load from the internet | 1, 6, 7 | T7 |
| F12 | Claims compliance with EN 13637 (an exit-hardware standard) and GDPR Art. 17 (the user is in India; DPDP Act is relevant) | 1, 7 | T8 |
| F13 | "Production-grade" vs "academic solo project"; InsightFace pretrained weights are non-commercial | 1, 10 | T8 |
| F14 | Report contains `file:///c:/Users/...` links, the admin password, a graphify line and an odd footer | 6, 7, 8, 9 | T8 |
| F15 | No Limitations section; no data/participant description; fairness not evaluated | whole | T8, T9 |
| F16 | Default password `admin`; DB encryption required by the spec is not evidenced | 9 | T7 |
| F17 | "Eliminated 100% of glitches" (E4) and "14.5% to 1.2%" (E3) given without counts | 4 | T5 |

What is already good and must **not** be broken: clean architecture
(`frs/core` pure), camera off by default, consent flow, local-only binding,
fail-secure entry with exit independent of software, thresholds from config,
passing tests.

---

## 3. Tasks

### T0. Baseline and environment snapshot
- Create branch `fixes-and-hardening`.
- Run `pytest -q` and `npm run build`; record results.
- Write `scripts/env_snapshot.py` that saves `results/env.json`: Python
  version, OS, CPU model, GPU model (if found), `onnxruntime` version,
  `onnxruntime.get_available_providers()`, InsightFace version, OpenCV version.
- **Done when:** baseline test/build output and `results/env.json` exist.

### T1. Statistics helper (needed by every later task)
Create `frs/eval/stats.py` and `tests/test_stats.py`.

```python
from __future__ import annotations
from math import sqrt
import numpy as np

def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion k/n."""
    if n <= 0:
        raise ValueError("n must be positive")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)

def rule_of_three(n: int) -> float:
    """95% upper bound on a rate when 0 errors were seen in n trials."""
    return 3.0 / n

def fmt_rate(k: int, n: int) -> str:
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {100*k/n:.1f}% (95% CI {100*lo:.1f}-{100*hi:.1f}%)"

def bootstrap_ci(x, stat=np.mean, n_boot: int = 2000, alpha: float = 0.05, seed: int = 0):
    rng = np.random.default_rng(seed)
    x = np.asarray(x)
    vals = [stat(rng.choice(x, size=len(x), replace=True)) for _ in range(n_boot)]
    return float(np.quantile(vals, alpha / 2)), float(np.quantile(vals, 1 - alpha / 2))
```

Tests (tolerance 0.002 unless noted):
- `wilson(6, 40)` is about (0.0706, 0.2907)
- `wilson(2, 40)` is about (0.0138, 0.1650)
- `wilson(1, 50)` is about (0.0035, 0.1050)
- `wilson(0, 10000)[1]` is about 0.000384 (tolerance 1e-5)
- `rule_of_three(10000) == 0.0003`
- `wilson(0, n)[0] == 0.0` and `wilson(n, n)[1] == 1.0`

**Done when:** tests pass. From now on, every rate in any result file or
document is printed with `fmt_rate` (count, n, and CI).

### T2. One benchmark harness (fixes F1, F8)
Create or rewrite `frs/eval/bench.py` so that E1 and E6 are produced by the
**same** code path as the live pipeline.

Requirements:
- 20 warm-up frames (discarded), then 500 measured frames.
- Per-stage timing with `time.perf_counter()`: detect, track, quality,
  liveness, align+embed, match, decision. Report **mean, median, p95** per stage.
- Input: a fixed recorded clip stored locally (not in git) so runs are
  comparable; webcam only if no clip exists. Save the clip's hash in `env.json`.
- Run for each combination: model pack (`buffalo_l`, `buffalo_s`) x execution
  provider (CPU, CUDA if available).
- **Print the providers actually used.** ONNX Runtime silently falls back to
  CPU if CUDA cannot load. Adapt to the repo's wrapper:

```python
import onnxruntime as ort
print("available:", ort.get_available_providers())
for name, model in app.models.items():          # insightface FaceAnalysis
    print(name, model.session.get_providers())  # first entry = provider in use
```

- Also measure **end-to-end decision latency**: time from the first frame with
  a face to the decision event, for attendance and entry mode, as a
  distribution (n >= 30 trials). The spec target is under about 1.5 s.
- If detection runs every frame in one experiment and every Nth frame in
  another, record that as an explicit parameter in `summary.json`.
- GPU attempt (ask the human before changing the environment): the CUDA
  build is `pip uninstall onnxruntime` then `pip install onnxruntime-gpu`,
  matching the CUDA and cuDNN versions in ONNX Runtime's compatibility table.
  If it does not work, report the exact error and keep the CPU results.

**Done when:** `results/bench/<ts>/` contains one table for all combinations,
E1 and E6 numbers come from it, and any remaining difference between them is
explained by explicit parameters. **Do not write any ">30 FPS" claim unless a
measurement shows it.**

### T3. Calibration and identification evaluation (fixes F2, F4, F5, F7)
Scripts: `frs/eval/scores.py`, `frs/eval/roc.py`, new `frs/eval/ident_eval.py`.

**Data check first.** Read `data/eval/metadata.csv` (columns: person_id,
session_id, lighting, distance, yaw, accessory, file). Report: number of
people, sessions per person, images per condition. If any person has fewer
than 2 sessions, **stop and report**; list exactly what to collect (see
`docs/EVALUATION_PROTOCOL.md`). Do not fabricate or reuse near-duplicate frames.

**Pair-level analysis** (`scores.py`, `roc.py`):
- Genuine pairs split into **same-session** and **cross-session**; report
  both separately, with n for each. Calibrate on **cross-session** only.
- Impostor pairs between different people; report n.
- ROC and DET curves, EER, TAR at fixed FAR, with counts and Wilson CIs.
- Define and report **d-prime** `(mu_g - mu_i) / sqrt((sd_g^2 + sd_i^2) / 2)`
  with a bootstrap CI. This replaces the unexplained "separation gap".

**Identification analysis** (`ident_eval.py`, open-set, the real operating
condition):
1. Split people into calibration and test groups (by person, fixed seed).
   Split each person's images by session: enrollment, calibration probes,
   test probes. No image is used for more than one role.
2. Build galleries of size N from enrollment images. For each fold, hold out
   some people entirely (they are **not enrolled**).
3. Probes from **enrolled** people (later sessions): report rank-1 accuracy,
   false-negative identification rate (FNIR: enrolled person rejected or
   returned unknown), and misidentification rate (accepted as someone else).
4. Probes from **non-enrolled** people: report **FPIR** (false-positive
   identification rate: accepted as anyone) under the full decision rule:
   cosine threshold tau, margin delta, and (where probe sequences exist) the
   k-of-n voting. Report at the attendance and entry thresholds.
5. Sweep gallery size N (for example 10, 20, 30, 50, up to what the data
   allows) and plot **FPIR vs N** to show how false accepts grow.
6. Choose tau to meet a target FPIR on the **calibration** group (proposed
   targets: attendance <= 1%, entry <= 0.1%; the human may change them), then
   report the result on the **test** group only. Never tune on test data.
7. Every rate is printed with `fmt_rate`. If 0 errors were seen in n trials,
   state the upper bound from Wilson and `rule_of_three(n)`, and never claim a
   rate below roughly 3/n.

Outputs in `results/ident/<ts>/`: `roc.png`, `det.png`, `fpir_vs_gallery.png`,
`pairs.csv`, `summary.json`, `proposed_thresholds.yaml`.
Show the diff against `config.yaml` and wait for approval.

**Done when:** the report can state, with counts and CIs, the entry and
attendance FPIR at the current gallery size, and F2/F4/F5/F7 are resolved
with real numbers or an explicit "not measured, because ..."

### T4. Presentation-attack (PAD) re-evaluation (fixes F6)
Update `frs/eval/spoof_tests.py`.

- Log **one row per attempt**: subject_id, attack_type (print, phone replay,
  tablet replay, other), device, distance_cm, angle_deg, liveness_score,
  liveness_decision, final_decision (accepted/rejected), mode, timestamp.
- Attacks use only images and videos of **consenting** subjects. Destroy
  attack material after testing.
- Report **APCER per attack type** and the **worst-case APCER across types**
  (the ISO/IEC 30107-3 convention), plus **BPCER** from genuine presentations,
  all with counts and Wilson CIs, and a per-subject breakdown.
- Choose the liveness threshold on a calibration subset of attempts and report
  on a held-out subset. Aim for at least 60 attempts per attack type across at
  least 5 subjects; if the data is smaller, say so in the output.
- Keep one scripted summary table; it replaces the one in the report.
- Required wording in the report if worst-case APCER is above 1%: "not
  suitable for unattended security without additional hardware (for example
  a near-infrared camera)".

**Done when:** `results/pad/<ts>/summary.json` and the table exist.

### T5. Re-state E3 and E4 with counts (fixes F17)
- E3 (quality gate): rerun with gate on and off over the same probes. Report
  counts and CIs for false rejects, overall and for extreme-pose frames.
- E4 (voting): report the number of single-frame errors, the number of errors
  after k-of-n voting, and both as rates with CIs. **Do not write "100%".**
  State the cost: extra frames and latency added by voting.

**Done when:** both experiments print counts, n and CIs.

### T6. Honest model choice (fixes F3, F9)
Using T2 and T3 results, build one decision table for `buffalo_l` vs
`buffalo_s`: d-prime with CI, TAR at the attendance FAR with CI, FPIR with CI,
per-stage latency (mean and p95), memory, and measured FPS per provider.
**Do not pre-write the conclusion.** If the accuracy confidence intervals
overlap, the recommendation must follow the hardware: the faster pack for
CPU-only machines, the larger pack where a working GPU is measured to meet
the latency target. Rename the 0.05 margin everywhere to `margin_delta`
(symbol delta) and use d-prime for separation.

**Done when:** `docs/results.md` has the decision table and the wording follows from it.

### T7. Security and privacy hardening (fixes F10, F11, F16)
Make each change small, tested and separate.

a) **Admin password.** Remove the default `admin`. On first run the API must
require setting a password. Store only a salted hash using the standard
library (`hashlib.scrypt`, for example n=2**14, r=8, p=1, 16-byte random
salt). Add login throttling (for example lock for 60 s after 5 failures, in
memory). Tests: default password rejected, wrong password counted, lockout
works, hash is not the password.

b) **Encryption at rest.** The spec requires the database to be encrypted.
Python's standard library has no authenticated encryption. **Ask the human**
whether to add the `cryptography` package (AES-GCM for embedding BLOBs and
snapshot files, key from an environment variable or the OS keyring, never in
the repo, fresh nonce per record). If the human declines, document that
protection relies on OS disk encryption (for example BitLocker) and the report
must say exactly that.

c) **No external requests.** Self-host the two fonts as local `woff2` files
under `public/fonts/` (include their open font licence files) and reference them
with `@font-face`. Create `scripts/check_no_external.py`: scan `index.html`,
`src/`, and the built `dist/` for `http://` or `https://` URLs that are not
`localhost` or `127.0.0.1`, and fail unless the URL is in
`scripts/external_allowlist.txt`. Every allowlist entry needs a one-line
justification, for example an XML namespace or a library error-message string
that is never fetched. Then verify manually: run the app with the network
disabled and confirm every page renders; check the browser DevTools Network
tab for any non-localhost request.

d) **Network exposure.** Confirm the API binds to `127.0.0.1`. Restrict CORS
to `http://localhost:5173` and `http://127.0.0.1:5173`. Add a test that other
origins are rejected. Confirm tokens expire.

e) **Deletion.** Add a test: after delete-person, no embedding rows, no
attendance link to the person's identity beyond what the policy keeps, and no
snapshot or evaluation images remain. "Wipe all" must require typing a
confirmation word.

f) **Logs.** Test that logs never contain embeddings, tokens or passwords.

**Done when:** all tests pass, `check_no_external.py` passes, and the manual
offline check is recorded in `docs/results.md`.

### T8. Rewrite the report (fixes F2, F3, F8, F10-F15)
Keep the old file as `docs/overall_project_report.old.md`. Write
`docs/PROJECT_REPORT.md` from the structure below. **Every number must be
linked to a file in `results/`** in a "Claims register" appendix
(claim, value, result path). Anything unmeasured says "not measured".

Required replacements:

| Replace | With |
|---|---|
| "production-grade", "high-security" | "prototype"; "stricter threshold" |
| "Zero Cloud Dependence: operates 100% offline" | "Runs locally and makes no external network requests (checked by `scripts/check_no_external.py` and the DevTools Network tab)", only if T7c passed |
| "Air-Gapped Offline Execution" | "Local-only execution (binds to 127.0.0.1)" |
| "Emergency Safety (EN 13637 Standard)" | "Exit-safety principle: the simulated entry gate is fail-secure and the physical exit never depends on this software. Real installations must follow the applicable standards (such as EN 13637 for electrically controlled exits); this prototype does not claim compliance." |
| "Right to Erasure (GDPR Article 17)" | "Deletion on request, in the spirit of the erasure right in India's DPDP Act (confirm with your institution)" |
| "Non-reversible embeddings ... computationally infeasible" | "Embeddings are stored instead of photos to minimise data, but they remain sensitive biometric data: template-inversion research has shown approximate face images can be reconstructed from embeddings. They are encrypted (or protected by disk encryption, see T7b) and deleted on request." |
| "achieves all design specifications" | A table: each SPEC requirement, target, measured value with CI, status (Met / Not met / Not measured) |
| Entry FAR "0.1%" and "<= 0.01%" | One value from T3 with n and CI, or the upper bound |
| "eliminated 100% of glitches" | counts and CIs from T5 |
| "Future: > 30 FPS on GPU" | measured GPU result from T2, or "expected to improve; not yet measured" |
| delta (both meanings) | `margin_delta` for the rule; d-prime for separation |
| `file:///c:/Users/...` links | relative links such as `src/pages/Live.tsx` |

Remove: the printed admin password, the graphify line, the "GRAVITAS"
footer, and marketing phrases ("AI slop", "human-crafted", "Impeccable").

Add these sections:
- **Data and participants:** number of volunteers, sessions, conditions,
  images, how pairs were formed, consent forms on file. Facts the agent cannot
  know are written as `TODO(human): ...`, never guessed.
- **Licences:** InsightFace code is MIT but its pretrained models are for
  non-commercial research use only (re-check the current licence text before
  repeating this); fonts under their open licences.
- **Limitations (must include):** small volunteer pool; fairness across
  demographic groups not evaluated (unless T9 ran); no mask, 3D-mask or
  injection attacks tested; no tailgating test; CPU-only performance unless T2
  shows otherwise; simulated gate only; webcam RGB only; results hold for the
  lighting, cameras and people tested.
- **Spec vs measured** table (above).
- **Claims register** (appendix).

Suggested structure: 1 Summary, 2 System design, 3 Method and data,
4 Results (E1-E6 with CIs), 5 Security and privacy, 6 Limitations,
7 Operator guide (no passwords), 8 Spec vs measured, Appendix: claims register.

**Done when:** no sentence in the report contradicts a file in `results/`.

### T9. Optional: fairness slices
Only if volunteers gave explicit consent for aggregate group reporting.
Do not store sensitive attributes per person in the repository. Compute
FNIR and FPIR per group with Wilson CIs, and suppress any group with fewer
than 10 people ("too small to report"). If this cannot be done, the report
says: "Demographic fairness was not evaluated."

### T10. Test and check suite
Add or confirm:
- `tests/test_stats.py` (T1)
- `tests/test_ident_eval.py`: synthetic unit-vector embeddings with a known
  separation; FPIR must fall as tau rises and must rise with gallery size
- `tests/test_api_security.py`: password flow, lockout, CORS, token expiry,
  deletion, log hygiene (T7)
- `tests/test_config.py`: thresholds exist only in `config.yaml`; no numeric
  threshold literals in `frs/core`
- `tests/test_pad_log.py`: attempt-log schema and APCER/BPCER computation
- `scripts/check_no_external.py` runs as part of the release checklist

---

## 4. Order, effort and checkpoints

| Order | Task | Rough effort |
|---|---|---|
| 1 | T0, T1 | 1-2 h |
| 2 | T2 (benchmark, GPU attempt) | 2-4 h |
| 3 | T3 (needs enough multi-session data) | 3-6 h plus data collection |
| 4 | T4, T5 | 2-5 h plus spoof sessions |
| 5 | T6 | 1-2 h |
| 6 | T7 | 3-6 h |
| 7 | T8 | 2-3 h |
| 8 | T9 (optional), T10 | 1-3 h |

The biggest risk is not the code but the **data**: T3 and T4 need multiple
sessions per person and enough spoof attempts. Plan those collection sessions
first (see `docs/EVALUATION_PROTOCOL.md`).

---

## 5. Final verification checklist (human runs this)

- [ ] `pytest -q` passes; `npm run build` passes
- [ ] `python scripts/check_no_external.py` passes; app works with the network off
- [ ] Every number in `docs/PROJECT_REPORT.md` appears in the claims register
      with a path under `results/`
- [ ] E1 and E6 agree or the difference is explained by listed parameters
- [ ] Entry and attendance FPIR are reported with n and 95% CI
- [ ] PAD reports APCER per attack type, worst case, and BPCER with CIs
- [ ] Spec vs measured table shows Met / Not met / Not measured honestly
- [ ] Default password is gone; admin password is set by the user
- [ ] No face images, embeddings, DB or weights are tracked by git
      (`git ls-files | grep -E "data/|models/|\.db"` returns nothing)
- [ ] Limitations section is present and specific
- [ ] No local `c:/Users/...` paths or credentials remain (`grep -rn "Users/" docs/`)

## 6. Definition of done
All tasks T0-T8 and T10 complete (T9 optional), the checklist above fully
ticked, and the report makes no claim that a file in `results/` does not support.
