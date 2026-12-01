# AGENTS.md: Face Recognition Attendance and Entry System (FRS)

## Project
Solo academic project: a face recognition system that marks attendance and
controls (simulated) entry, with liveness checks and a measured evaluation.
Read `docs/SPEC.md`, `docs/ARCHITECTURE.md` and `docs/IMPLEMENTATION_PLAN.md`
before writing code. Work on ONE stage at a time (see the plan). Do not start
a later stage unless asked.

## Stack
- Python 3.10 or 3.11, OpenCV, NumPy, ONNX Runtime (GPU if available, else CPU)
- InsightFace `buffalo_l` models (SCRFD detector + ArcFace-type 512-d embedder)
- SQLite for storage; FastAPI backend (REST + WebSocket + MJPEG video stream)
- Web UI built separately in `web/`: React + Vite + TypeScript (current LTS Node.js)
- pytest for tests, pandas + matplotlib for evaluation
- Target machine: Windows 11, NVIDIA GTX 1650 (4 GB VRAM). Everything must
  also run on CPU only.

## Commands (create each as its stage is completed)
- Env: `python -m venv .venv` then `.venv\Scripts\activate`
- Install: `pip install -r requirements.txt`
- Tests: `pytest -q`
- Enroll: `python -m frs.cli enroll --name "<name>"`
- Identify (live): `python -m frs.cli identify`
- Backend API: `uvicorn frs.service.api:app --reload --port 8000`
- Web UI: `cd web && npm install && npm run dev`

## Structure (details in docs/ARCHITECTURE.md)
`frs/core` (vision logic), `frs/service` (db, attendance, door, runner,
FastAPI api), `web/` (separate React frontend), `site/` (static marketing
site, no build), `frs/eval` (experiments), `tests/`, `docs/`, plus gitignored
`data/`, `models/`, `results/`.

## Rules
- `frs/core` must not import UI, database, FastAPI or web code. Keep it pure and typed.
- `web/` talks to the backend ONLY through the documented REST/WebSocket API
  (docs/ARCHITECTURE.md section 10): no shared code, no direct DB access.
- The backend process owns the camera; the browser only receives the stream.
- The API binds to localhost and requires a session. Never expose it on a
  network without auth.
- Access levels are `viewer` < `admin` < `superadmin` (docs/ACCESS_CONTROL_PLAN.md).
  Enforce every permission on the backend with `require_role`; hiding a page in
  the UI is a convenience, never the boundary. New routes need a role and a row
  in the permission-matrix test.
- Accounts are shared credentials, one per level, not people. Passwords must be
  unique because login matches the password to an account. Audit records the
  account label, never a human.
- No magic numbers. Every threshold and parameter lives in `config.yaml`
  (loaded into a dataclass). Values marked "calibrate" are set from experiment E2.
- Never commit face images, embeddings, database files or model weights.
- Only use face data from consenting volunteers or public benchmark datasets
  used under their licences. Never scrape. Never upload face data to any cloud.
- InsightFace pretrained weights are for non-commercial research only. Keep
  that note in the README.
- Every experiment is a reproducible script in `frs/eval` with fixed seeds,
  writing CSV and PNG files to `results/` and a summary to `docs/results.md`.
- Entry mode: failed or uncertain identification denies entry. The physical
  exit must NEVER depend on this software (comment this in `door.py`).
- Do not claim security properties that were not tested. Liveness claims must
  point to experiment E5 results.
- Ask before adding a dependency that is not listed above.
- Small, reviewable changes. After each stage: run tests, tick the checklist
  in `docs/IMPLEMENTATION_PLAN.md`, update the README.
- Follow GRAVITAS runtime discipline (`.agents/rules/gravitas.md`): ground before mutating, verify with executable evidence before marking done.

## Conventions
- Type hints everywhere, docstrings that state shapes and units
  (example: embedding is `float32[512]`, L2-normalised).
- Similarity is cosine similarity (dot product of normalised embeddings).
- Use the `logging` module, not `print`, except for CLI output.
- Timestamps: UTC ISO-8601 in the database, local time only for display.
- Format with ruff or black.

## Definition of done for a stage
Tests pass, acceptance criteria in the plan are met, README updated, and
any measured results are recorded in `docs/results.md`.
