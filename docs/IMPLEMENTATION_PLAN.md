# IMPLEMENTATION PLAN

Work one stage at a time. A "session" is about 2 to 3 hours. Effort numbers
are rough estimates; add 30 to 50 percent buffer for setup problems and
volunteer scheduling.

## Time estimate
| Stage | Sessions | Hours |
|---|---|---|
| 0 Setup | 1 | 2-3 |
| 1 Baseline recognition | 2-3 | 5-9 |
| 2 Measure | 1-2 | 2-6 |
| 3 Reliability | 2-3 | 5-9 |
| 4 Liveness | 3-4 | 6-12 |
| 5a Backend API | 2-3 | 4-9 |
| 5b Web UI (React) | 4-6 | 8-18 |
| 6 Evaluation and write-up | 3-4 | 6-12 |
| Total | 18-26 | about 38-78 |

Core (Stages 0 to 4) is about 20-39 hours. At 10 hours a week the whole
project is roughly 5 to 12 weeks including buffer; at 5 hours a week, 10 to
23 weeks. Splitting the UI into its own React app adds about 8-13 hours
compared with a Streamlit dashboard.

## Stage 0: Setup
- [ ] Git repo, `.gitignore` (`data/`, `models/`, `results/`, `.venv/`, `*.db`)
- [ ] Python 3.10/3.11 venv, `requirements.txt`; confirm a current LTS Node.js is installed (needed at Stage 5b)
- [ ] Folder skeleton from `ARCHITECTURE.md`, `config.yaml` + `config.py`
- [ ] Download InsightFace `buffalo_l` models into `models/`
- [ ] Detect faces on a sample photo, then on the webcam (boxes + landmarks)
- [ ] Print ONNX Runtime providers (is CUDA available?)
- [x] Git repo, `.gitignore` (`data/`, `models/`, `results/`, `.venv/`, `*.db`)
- [x] Python 3.10/3.11 venv, `requirements.txt`; confirm a current LTS Node.js is installed (needed at Stage 5b)
- [x] Folder skeleton from `ARCHITECTURE.md`, `config.yaml` + `config.py`
- [x] Download InsightFace `buffalo_l` models into `models/`
- [x] Detect faces on a sample photo, then on the webcam (boxes + landmarks)
- [x] Print ONNX Runtime providers (is CUDA available?)

Done when: faces are detected on a photo and the webcam; provider known.

Agent prompt: "Read AGENTS.md and docs/. Do Stage 0 only: create the repo
skeleton, requirements.txt, config.yaml with a config dataclass, and a script
that loads SCRFD via InsightFace and draws boxes and landmarks on an image and
on the webcam. Plan first, then implement. Do not start Stage 1."

## Stage 1: Baseline recognition
- [ ] `core/detect.py`, `core/embed.py` (aligned 112x112, 512-d, L2-normalised)
- [ ] `core/match.py` Gallery (add, remove, search, save/load as .npz)
- [ ] `cli.py enroll` (webcam or folder) and `cli.py identify` (live, name + score)
- [ ] Tests: embedding shape and norm; same image scores about 1.0; unknown handled
- [x] `core/detect.py`, `core/embed.py` (aligned 112x112, 512-d, L2-normalised)
- [x] `core/match.py` Gallery (add, remove, search, save/load as .npz)
- [x] `cli.py enroll` (webcam or folder) and `cli.py identify` (live, name + score)
- [x] Tests: embedding shape and norm; same image scores about 1.0; unknown handled

Done when: 3-4 people are identified correctly live and strangers show "unknown".

Agent prompt: "Do Stage 1 only: detect.py, embed.py, match.py, and a CLI with
enroll and identify. Add pytest tests. Keep core free of UI code."

## Stage 2: Measure
- [ ] `eval/collect.py`: capture sessions for consenting volunteers
- [ ] `eval/scores.py`: genuine and impostor score pairs to CSV
- [ ] `eval/roc.py`: ROC/DET curves, EER, TAR at fixed FAR, threshold table
- [ ] Choose `tau_attendance`, `tau_entry`, `margin_delta`; write reasons in `docs/results.md`
- [x] `eval/collect.py`: capture sessions for consenting volunteers
- [x] `eval/scores.py`: genuine and impostor score pairs to CSV
- [x] `eval/roc.py`: ROC/DET curves, EER, TAR at fixed FAR, threshold table
- [x] Choose `tau_attendance`, `tau_entry`, `margin_delta`; write reasons in `docs/results.md`

Done when: ROC plot and CSV exist, thresholds are in `config.yaml` with a stated reason.

Agent prompt: "Do Stage 2 only: write the evaluation scripts described in
docs/EVALUATION_PROTOCOL.md for score pairs and ROC. No new features in core."

## Stage 3: Reliability
- [ ] `core/tracker.py` (IoU), `core/quality.py` (size, pose, blur, hint text)
- [ ] `core/decision.py`: k-of-n voting, margin rule
- [ ] Multi-image enrollment with averaged or top-m scoring
- [ ] Ablations E3 (gate on/off) and E4 (single frame vs voting)
- [x] `core/tracker.py` (IoU), `core/quality.py` (size, pose, blur, hint text)
- [x] `core/decision.py`: k-of-n voting, margin rule
- [x] Multi-image enrollment with averaged or top-m scoring
- [x] Ablations E3 (gate on/off) and E4 (single frame vs voting)

Done when: live recognition is stable and E3/E4 numbers are recorded.

Agent prompt: "Do Stage 3 only: tracker, quality gate, voting decision logic,
and the two ablation scripts. Thresholds come from config.yaml."

## Stage 4: Liveness
- [ ] Passive anti-spoofing model integrated (check its licence first)
- [ ] Active challenge: blink (eye aspect ratio) and head turn (yaw)
- [ ] `eval/spoof_tests.py`: print, phone replay, tablet attacks
- [ ] E5 results: attacks accepted and real users blocked, per attack type
- [x] Passive anti-spoofing model integrated (check its licence first)
- [x] Active challenge: blink (eye aspect ratio) and head turn (yaw)
- [x] `eval/spoof_tests.py`: print, phone replay, tablet attacks
- [x] E5 results: attacks accepted and real users blocked, per attack type

Done when: E5 table exists and honest limits are written down.

Agent prompt: "Do Stage 4 only: liveness.py with a passive score and an
active challenge state machine, plus the spoof test script. Do not claim
security beyond what E5 shows."

## Stage 5a: Backend API
- [x] `service/db.py` (schema from ARCHITECTURE.md), `attendance.py`, `door.py` (simulated state)
- [x] `service/runner.py`: pipeline in a background thread that owns the camera and publishes events (extended to one worker per camera in Stage 5c)
- [x] `service/api.py`: FastAPI with the routes in ARCHITECTURE.md section 10, including `GET /api/video` (MJPEG) and `WS /ws/events`
- [x] Admin authentication, localhost binding, CORS for the dev UI origin
- [x] Attendance and entry modes wired to the same pipeline with different thresholds
- [x] Encrypt the DB or keep it in an encrypted folder
- [x] API tests with FastAPI's TestClient

Done when: using the auto-generated `/docs` page you can create a person, enroll, watch the live stream and events, and download the attendance CSV.

Agent prompt: "Do Stage 5a only: SQLite service layer, runner thread, FastAPI
app with the routes in docs/ARCHITECTURE.md section 10, admin auth and API
tests. Do not create any frontend. core must not import FastAPI or the database."

## Stage 5b: Web UI (React)
- [x] `web/`: Vite + React + TypeScript; a typed API client written from `/openapi.json`
- [x] Pages: Live, People (guided enrollment), Attendance (filter + CSV), Events, Settings (mode + read-only thresholds)
- [x] WebSocket hook for live events; the MJPEG stream shown in an `<img>`
- [x] Login screen and token handling
- [x] Loading, empty and error states on every page
- [x] Database management (wipe face data, clear embeddings, reset logs) & 1-click launchers

Done when: the scripted demo runs from the browser: enroll, attendance, entry allowed, entry denied, spoof blocked.

Agent prompt: "Do Stage 5b only: build the React frontend in web/ against the
API in docs/ARCHITECTURE.md section 10. Do not change backend code except for
bug fixes I approve. Use TypeScript and keep components small."

## Stage 5c: Simultaneous multi-camera support
- [x] `CameraSourceConfig` and `cameras` list in `config.yaml`, with one entry camera
- [x] `Runner` manages one `CameraWorker` per camera; shared detector, embedder, gallery, database and door
- [x] Model inference serialized with a re-entrant lock; per-camera trackers, liveness and decisions
- [x] Global once-per-day attendance deduplication and per-event `camera_id`
- [x] Per-camera MJPEG (`/api/video?camera_id=`) and camera management endpoints
- [x] Monitor camera wall, per-camera enrollment source, event camera filter, attendance source labels
- [x] Multi-camera tests (`tests/test_multicamera.py`) and documentation updates

Done when: two configured cameras can stream and process simultaneously, only
the entry camera releases the turnstile, and attendance never duplicates a
person on the same day.

Agent prompt: "Do Stage 5c only: add simultaneous multi-camera support without
changing the model or existing routes. Keep core pure and share expensive
resources."

## Stage 6: Evaluation and write-up
- [x] E6 timing benchmark (`frs/eval/benchmark_timing.py` over 500 frames)
- [x] E1 model comparison (`frs/eval/benchmark_models.py`: buffalo_l vs. buffalo_s)
- [x] `docs/results.md`, README results section, final academic report (`docs/FINAL_REPORT.md`)
- [x] Scripted demo walkthrough and recording checklist (`docs/DEMO_SCRIPT.md`)

Done when: all six experiments are documented and the demo is recorded.

## Working with the AI agent
- One stage per conversation. Ask it to plan first, then implement.
- Review every diff before accepting. Run the tests yourself.
- Commit and tag at the end of each stage (`stage-1-done`).
- If it proposes a new dependency or a bigger scope, say no and note it in "Later".

## Later (do not build yet)
Mobile app, mask recognition, real door hardware, distributed capture across
multiple machines, browser-side webcam capture (instead of the backend owning
the camera).
