# FRS — Manual Checklist

Use this file to work through the project stage by stage. Each stage has
what to do, the commands to run, and how to check it worked.

---

## Stage 0: Setup ✅ DONE

### What was done
- Git repo initialised, `.gitignore` configured
- Python 3.12 virtual environment (`.venv/`) with all dependencies
- `config.yaml` + `frs/config.py` dataclass with all thresholds
- InsightFace `buffalo_l` models downloaded
- Face detection verified on photo and webcam

### Manual verification
```powershell
.venv\Scripts\activate
python scripts/detect_smoke.py
```
Expected: a window opens showing your webcam with green boxes + blue dots.
Press `q` to quit.

---

## Stage 1: Baseline Recognition ✅ DONE

### What was done
- `frs/core/detect.py` — SCRFD face detector
- `frs/core/embed.py` — ArcFace embedding (512-d, L2-normalized)
- `frs/core/match.py` — Gallery with cosine similarity matching
- `frs/cli.py` — CLI: `enroll`, `identify`, `list`, `remove`
- `tests/test_core.py` — 8 pytest tests (6 pass, 2 skip without camera)

### Manual verification
```powershell
.venv\Scripts\activate

# List enrolled people (should be empty)
python -m frs.cli list

# Enroll a person from a folder of photos
python -m frs.cli enroll --name "Alice" --folder data/alice/

# List again
python -m frs.cli list

# Live identification (opens webcam window, press 'q' to quit)
python -m frs.cli identify
```

### Tests
```powershell
python -m pytest tests/test_core.py -v
```

---

## Stage 2: Measure ⬜ NOT STARTED

### What to do
- `eval/collect.py` — capture sessions for consenting volunteers
- `eval/scores.py` — genuine and impostor score pairs to CSV
- `eval/roc.py` — ROC/DET curves, EER, TAR at fixed FAR, threshold table
- Choose `tau_attendance`, `tau_entry`, `margin_delta` and write reasons in `docs/results.md`

### Manual verification
```powershell
.venv\Scripts\activate

# Collect evaluation data
python -m frs.eval.collect --help

# Compute score pairs
python -m frs.eval.scores --help

# Generate ROC/DET curves
python -m frs.eval.roc --help
```

### Expected output
- `results/roc.png` — ROC curve
- `results/det.png` — DET curve
- `results/scores.csv` — genuine and impostor scores
- `docs/results.md` — threshold table with reasons

---

## Stage 3: Reliability ⬜ NOT STARTED

### What to do
- `core/tracker.py` — IoU tracker with track IDs
- `core/quality.py` — size, pose, blur, hint text
- `core/decision.py` — k-of-n voting, margin rule
- Multi-image enrollment with averaged or top-m scoring
- Ablations E3 (gate on/off) and E4 (single frame vs voting)

### Manual verification
```powershell
.venv\Scripts\activate
python -m frs.cli identify
```
Expected: recognition is stable across frames (no jumping between names).

---

## Stage 4: Liveness ⬜ NOT STARTED

### What to do
- Passive anti-spoofing model integrated (check licence first)
- Active challenge: blink (eye aspect ratio) and head turn (yaw)
- `eval/spoof_tests.py` — print, phone replay, tablet attacks
- E5 results: attacks accepted and real users blocked, per attack type

### Manual verification
```powershell
.venv\Scripts\activate
python -m frs.cli identify
```
Expected: spoof attempts (photo on phone) are rejected.

---

## Stage 5a: Backend API ⬜ NOT STARTED

### What to do
- `service/db.py` — SQLite schema
- `service/attendance.py` — mark-once logic with cooldown
- `service/door.py` — simulated door state
- `service/runner.py` — pipeline in background thread owning the camera
- `service/api.py` — FastAPI with REST, WebSocket, MJPEG
- Admin authentication, localhost binding, CORS
- API tests with FastAPI's TestClient

### Manual verification
```powershell
.venv\Scripts\activate
uvicorn frs.service.api:app --reload --port 8000
```
Then open http://localhost:8000/docs for the interactive API docs.

---

## Stage 5b: Web UI (React) ⬜ NOT STARTED

### What to do
- `web/` — Vite + React + TypeScript
- Pages: Live, People (guided enrollment), Attendance (filter + CSV), Events, Settings
- WebSocket hook for live events; MJPEG stream in `<img>`
- Login screen and token handling

### Manual verification
```powershell
cd web
npm install
npm run dev
```
Then open http://localhost:5173

---

## Stage 6: Evaluation and Write-up ⬜ NOT STARTED

### What to do
- E1 model comparison, E6 timing benchmark
- `docs/results.md`, README results section, final report
- Demo video

---

## Quick Reference

| Command | What it does |
|---------|-------------|
| `python -m frs.cli list` | List enrolled people |
| `python -m frs.cli enroll --name "X" --folder data/x/` | Enroll from folder |
| `python -m frs.cli enroll --name "X"` | Enroll from webcam |
| `python -m frs.cli identify` | Live identification |
| `python -m frs.cli remove --name "X"` | Remove a person |
| `python -m pytest tests/ -v` | Run all tests |
| `python scripts/detect_smoke.py` | Test face detection |
| `uvicorn frs.service.api:app --reload --port 8000` | Start backend API |