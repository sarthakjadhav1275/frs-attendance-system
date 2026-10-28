# FRS: Face Recognition Attendance and Entry System

A face recognition system built with machine learning that marks attendance
and controls (simulated) entry. It includes quality gating, liveness
detection (active and passive), and a documented evaluation of accuracy,
spoof resistance and speed.

> Status: Stage 0 (setup) complete. Implementation starting at Stage 1.
> This is an academic project, not a certified security product.

## Features (target)
- Guided enrollment with recorded consent
- Live recognition with face tracking, quality gate and multi-frame voting
- Liveness: passive anti-spoofing, plus a random blink/head-turn challenge in entry mode
- Attendance mode (mark once per session or day) and entry mode (stricter thresholds)
- Separate web UI (React): live view, people and guided enrollment, attendance table with CSV export, event log, delete-person
- FastAPI backend exposing REST, WebSocket and video-stream endpoints
- Evaluation suite: model comparison, ROC/DET curves, ablations, spoof tests, timing

## Documents
| File | Purpose |
|---|---|
| `AGENTS.md` | Rules for the AI coding agent |
| `docs/SPEC.md` | What the system must do (requirements, non-goals) |
| `docs/ARCHITECTURE.md` | Pipeline, modules, data model, decision logic |
| `docs/IMPLEMENTATION_PLAN.md` | Stages, checklists, acceptance criteria, agent prompts |
| `docs/EVALUATION_PROTOCOL.md` | How data is collected and experiments are run |
| `docs/PRIVACY_AND_CONSENT.md` | Data handling rules and consent form template |

## Quick start
```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m frs.cli enroll --name "Your Name"
python -m frs.cli identify

# from Stage 5 on
uvicorn frs.service.api:app --reload --port 8000
cd web && npm install && npm run dev
```

## Stage 0 results
- Repo initialised, `.gitignore` covers `data/`, `models/`, `results/`, `.venv/`, `*.db`.
- `config.yaml` + `frs/config.py` dataclass hold every threshold (placeholders
  marked "calibrate" in the plan; final values come from E2/E3/E4/E5).
- InsightFace `buffalo_l` downloaded to `~/.insightface/models/buffalo_l/`
  (SCRFD detector `det_10g.onnx`, ArcFace embedder `w600k_r50.onnx`).
- Face detection verified live on the webcam and on a sample photo: one face
  found at bbox `[298,129,466,335]`, score 0.78.
- ONNX Runtime providers: `AzureExecutionProvider, CPUExecutionProvider` —
  CPU only. `onnxruntime-gpu` (1.20.2) installs and lists CUDA/TensorRT
  providers, but the machine has no CUDA 12 redist DLLs, so sessions fall
  back to CPU and torch's private CUDA copies conflict with it. GPU
  acceleration is a Stage 0 open item; CPU-only operation is required to
  work regardless (see SPEC §7). Run `python scripts/detect_smoke.py
  --max-frames 5` to reproduce.

## Repository layout
```
frs/
  core/      detect, tracker, quality, liveness, embed, match, decision
  service/   db, attendance, door, runner, api (FastAPI)
  eval/      data collection and experiment scripts
web/         separate React + Vite + TypeScript frontend
tests/
docs/
data/ models/ results/    (gitignored)
```

## Licences and ethics
- InsightFace code is MIT-licensed, but its pretrained models are for
  non-commercial research use only. This project is for study purposes.
- All face data is collected with written consent and stored locally.
  See `docs/PRIVACY_AND_CONSENT.md`.

## Results
Filled in after the evaluation stage (see `docs/results.md`).