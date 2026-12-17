---
name: FRS Stage Gate
description: Enforce the one-stage-at-a-time rule for the FRS project. Use when starting or finishing any stage, when asked "is stage N done?", before committing or ticking a checklist item in docs/IMPLEMENTATION_PLAN.md, or when a request would start work beyond the current stage.
---

# FRS Stage Gate

This skill turns the rules in `AGENTS.md` and `docs/IMPLEMENTATION_PLAN.md`
into a check you run before saying a stage is finished. It does not write
features. It decides what may be started and proves what is done.

## 1. Locate the current stage

1. Read `AGENTS.md`, then `docs/IMPLEMENTATION_PLAN.md`.
2. Find the first unchecked `- [ ]` stage. That is the only stage allowed to
   start. If every stage is `[x]` (as at commit `2a06718`), then the project is
   in the hardening phase: the work is a fix or hardening task under an
   existing stage, not a new stage.
3. Read the stage's "Done when:" line and the matching section of
   `docs/SPEC.md` / `docs/ARCHITECTURE.md`.
4. If the request would start a later stage, or invent Stage 7, or add a
   dependency not listed in `AGENTS.md`, **stop and ask the user**. Do not
   begin it.

## 2. Map every claim to evidence

For each checklist item in scope, name the artifact that proves it:

| Claim | Evidence that must exist |
|---|---|
| Feature works | A passing test in `tests/` (name it) |
| Threshold or parameter chosen | Value in `config.yaml` with a stated reason |
| Measured result | CSV + PNG in `results/` and a dated section in `docs/results.md` |
| Acceptance criterion met | A line in `docs/results.md` or test output that shows it |

A criterion with no artifact is **not done**. Do not tick it, and say which
artifact is missing. Never tick a box from memory or from an earlier session.

## 3. Run the gate

From the repo root in PowerShell:

```powershell
.\verify.ps1
```

It runs four checks and exits non-zero if any fails:

1. `.venv\Scripts\python.exe -m pytest -q -rs` — record the exact `passed` and
   `skipped` counts.
2. `npx tsc --noEmit`
3. `npm run build --silent`
4. `.venv\Scripts\python.exe scripts\check_no_external.py`

Rules for reading the output:

- A **skipped** test is allowed only when the skip reason is honest (no
  consented data, no camera, no weights). A skip with no reason is a failure
  to investigate.
- Live-capture tests must not fail because the local backend is using the
  camera. They skip; do not kill the user's services to make them run.
- Do not run `pytest` and the live backend against the same camera at once.

## 4. Check the structural rules before committing

Only for files the diff touches:

- `frs/core` imports no UI, database, FastAPI or `web/` code.
- `web/` talks to the backend only through the REST/WS API in
  `docs/ARCHITECTURE.md` section 10.
- No new route without `require_role` and a row in the permission matrix in
  `tests/test_access_control.py`.
- No threshold or magic number outside `config.yaml` / the config dataclass.
  Tests that change settings must read `frs.service.api.cfg` dynamically
  because the module reassigns it.
- No secrets, `.db`, `*.npz`, `*.onnx`, `data/`, `models/`, `results/`, or
  face images in `git status` or `git diff --cached`.
- Audit writes use the account label from `_audit`, never a human name and
  never a hardcoded `"admin"`.
- The physical exit never depends on this software (see the comment in
  `frs/service/door.py`).

## 5. Close out the stage

1. Tick only the criteria proven in step 2, in `docs/IMPLEMENTATION_PLAN.md`.
2. Update `README.md` if behaviour, commands, routes or limits changed.
3. If numbers changed, append to `docs/results.md` with the date, hardware
   and config used — not by editing old rows silently.
4. Commit in small reviewable changes, message describing the stage and the
   evidence. Do not push unless the user asks.
5. Report back: stage, checklist diff, commands run with exact pass/skip
   counts, files changed, and every remaining blocker (missing dataset,
   licence, unproven CI, author identity).

## Output format

```text
Stage:            <n or hardening task>
Gate:             PASS | FAIL (check, exit code)
Tests:            <p> passed, <s> skipped  (skips: <reasons>)
Checklist moved:  <items ticked, or none>
Evidence added:   <test / results section / none>
Blocked on:       <list, or none>
```
