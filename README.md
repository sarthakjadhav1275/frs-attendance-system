# FRS: Face Recognition Attendance and Entry System

<p align="center">
  <img src="assets/banners/frs-studio/minimal-hud-1920x720.png" alt="FRS — precision vision, instant decision" width="100%">
</p>

[![CI](https://github.com/sarthakjadhav1275/Face-Recognition-System/actions/workflows/ci.yml/badge.svg)](https://github.com/sarthakjadhav1275/Face-Recognition-System/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11-blue)
![React](https://img.shields.io/badge/react-18-61dafb)
![Backend](https://img.shields.io/badge/backend-FastAPI-009688)
[![Licence](https://img.shields.io/badge/licence-source--available%20%C2%B7%20non--commercial-orange)](LICENSE)

A face recognition system built with machine learning that marks attendance and controls simulated entry, with quality gating, liveness detection, and an empirical evaluation of accuracy, spoof resistance, and latency.

> **Status**: Stages 0–6 Complete · Hardening Tasks T0–T10 Verified

---

## Features

- **Guided Enrollment**: Multi-sample guided capture with face size, blur, and head-pose validation.
- **Biometric Minimization**: Enrollment converts face samples to 512-dimensional $L_2$-normalized ArcFace vectors and discards the raw images immediately. Optional attendance evidence (off by default) is the only path that stores a camera frame.
- **Local-Only Execution**: The backend binds strictly to `127.0.0.1` and the web UI makes no external network requests (verified via `scripts/check_no_external.py`). The one outbound path, partner dispatch, is disabled until `webhook.endpoint_url` is configured and its signing key is supplied through `FRS_WEBHOOK_HMAC_SECRET`.
- **Liveness Verification**: Passive texture reflectance scoring with active blink and head-turn challenge modes.
- **Multi-Camera Monitoring**: Simultaneous camera feeds with independent power, status and MJPEG streams. Detector, embedder and gallery are shared; only the designated entry camera can release the turnstile.
- **Attendance Mode**: Configurable threshold ($\tau=0.55$) with automated debouncing, once-per-day attendance across all cameras, and CSV report generation.
- **Entry Mode**: Stricter threshold ($\tau=0.65$) with runner-up margin rule ($\text{margin\_delta} = 0.10$) and simulated turnstile relay actuation.
- **Simulated Turnstile & Exit Safety**: Monitor panel shows relay state with visual auto-relocking; physical emergency exit remains completely independent of software.
- **Web UI**: Responsive React 18 + Vite 5 + TypeScript dashboard using the custom Signal design system (plain CSS, local Archivo and IBM Plex Mono fonts). Navigation and pages follow the signed-in access level.
- **Role-Based Access**: Shared-credential accounts at `viewer` (attendance dashboard), `admin` (operations) and `superadmin` (accounts, institute settings, destructive data operations), with sessions persisted in SQLite. Enforced on the backend, not just hidden in the UI.
- **Audit Trail**: Account, threshold, person, embedding and destructive database actions are recorded with the shared account label and readable at `/audit` (admin and above), with account and action filters.
- **FastAPI Backend**: REST, WebSocket live events (`/ws/events`), per-camera MJPEG video feeds (`/api/video?camera_id=`), and camera management endpoints.

> The thresholds above are current deployment settings. The historical E2
> calibration values and their measured operating points are recorded in
> `docs/results.md` and `docs/FINAL_REPORT.md`; re-run E2 before describing the
> current values as experimentally calibrated.

---

## Documentation

| Document | Purpose |
| :--- | :--- |
| **`docs/PROJECT_REPORT.md`** | Comprehensive project report covering architecture, calibration, benchmark findings (E1–E6), spec verification, and claims register. |
| **`docs/results.md`** | Complete experiment logs and hardening milestone reports (T0–T10). |
| **`docs/DEMO_SCRIPT.md`** | Step-by-step operator walkthrough script for live demo and evaluation. |
| **`docs/SPEC.md`** | System specification and operational requirements. |
| **`docs/ARCHITECTURE.md`** | Pipeline design, database schemas, and API protocol specification. |
| **`docs/ACCESS_CONTROL_PLAN.md`** | Access levels, shared-credential sign-in, permission matrix, and security rules. |
| **`docs/DESIGN_SYSTEM.md`** | Signal visual system: tokens, typography, shell, page archetypes, components, and responsive rules. |
| **`docs/IMPLEMENTATION_PLAN.md`** | Stage-by-stage implementation checklist and acceptance criteria. |
| **`docs/PRIVACY_AND_CONSENT.md`** | Biometric data governance, consent procedures, and DPDP alignment. |

---

## Quick Start

### 1. Setup Virtual Environment
```bash
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
npm install
```

### 2. Run Verification Checks
```bash
pytest -q
npm run build
python scripts/check_no_external.py
```
Or run everything with one command: `.\verify.ps1` (tests, type check, build,
the external-call check and a skipped-test report).

Some tests skip by design. `data/sample_selfie.jpg` is a face image, and
`AGENTS.md` forbids committing face images, so the five model and end-to-end
tests in `test_bench.py`, `test_benchmark_models.py`, `test_benchmark_timing.py`
and `test_e2e.py` skip until you put a **consented** photo at that path locally.
`scripts/test_image_dispatch.py` skips until a person with an enrolled photo
exists, or until outbound dispatch is configured. A skip is a real signal here,
not a silent pass.

### 3. Launch System
You can launch both backend and frontend simultaneously with:
```bash
.\run.bat
```
Or start individually:
```bash
# Terminal 1: Backend API (binds to 127.0.0.1:8000)
uvicorn frs.service.api:app --reload --port 8000

# Terminal 2: Web Dashboard
npm run dev
```

- Open web dashboard: `http://localhost:5173`
- Interactive API documentation: `http://127.0.0.1:8000/docs`

On first run the dashboard asks for an owner password, which creates the
`superadmin` account. Create the viewer and admin credentials on the Access
page; each account needs its own password because sign-in matches the password
to an account.

### 4. Configure Cameras

Cameras are declared in `config.yaml` under `cameras`. Each entry has an `id`,
`label`, device `index`, capture settings, `auto_start` and an `entry` flag.
Exactly one camera should set `entry: true`; only that camera releases the
simulated turnstile in entry mode. All cameras contribute attendance, and
attendance is deduplicated globally to one row per person per day.

```yaml
cameras:
  - id: cam-01
    label: Main entrance
    index: 0
    entry: true
    auto_start: false
  - id: cam-02
    label: Secondary view
    index: 1
    entry: false
    auto_start: false
```

Camera feeds can be started independently from Monitor or System, or through
`POST /api/cameras/{id}/toggle`. A missing device index is reported per camera
and retried without stopping the other feeds.

Two Windows capture quirks are handled in `frs/service/runner.py`:

- Device open and release are serialised process-wide. Opening two cameras at
  the same moment makes OpenCV's MSMF backend hand back frames from the wrong
  device, or uninitialised noise, while `read()` still reports success.
- A frame whose adjacent-pixel difference exceeds
  `operation.noise_frame_threshold` (default `30.0`) is treated as a failed read,
  so the worker reconnects instead of running the detector on gutter noise. A
  healthy indoor scene scores single digits; the threshold is configurable
  because it depends on lighting.

### 5. Authentication and Outbound Dispatch

Set the owner password through `POST /api/auth/setup` (or the login screen) on
first run. That creates a `superadmin` account; only a salted scrypt hash is
stored in SQLite. Sign-in is password-only: the matching account decides the
access level, so every account needs a unique password.

| Level | Can do |
|---|---|
| `viewer` | attendance dashboard only: records, percentages, first in, last seen, CSV |
| `admin` | everything operational: people, enrolment, cameras, door, events, evidence, thresholds, mode, and viewer/admin accounts |
| `superadmin` | the above, plus superadmin accounts, institute settings and destructive database operations |

Admins create viewer and admin accounts on the Access page; only a superadmin
can create another superadmin. The backend enforces every permission: hiding a
page in the UI is a convenience, not the boundary.

Sessions are stored in SQLite and survive restarts. Every route needs a session
except `/api/health`, `/api/auth/status`, `/api/auth/setup`, `/api/auth/login`
and `GET /api/camera/status` (liveness only). The live WebSocket and the MJPEG
stream take the token as `?token=` because a browser cannot set headers on a
handshake or an `<img>` request; both require admin.

Partner dispatch is off by default. To enable it, set `webhook.endpoint_url` in
`config.yaml` to a host listed in `webhook.allowed_domains` and export the
signing key before starting the backend:

```powershell
$env:FRS_WEBHOOK_HMAC_SECRET = "<long random secret>"
```

Callers cannot choose the destination URL, and `POST /api/share/dispatch`
returns `503` while dispatch is unconfigured.

### 6. Attendance Evidence

Evidence is off by default. When `evidence.enabled` is true, each allow decision
saves the unannotated camera frame under `data/evidence/<date>/`, the event row
records its path, and the authenticated endpoint `GET /api/evidence/{event_id}`
serves it with `Cache-Control: no-store`. Files older than
`evidence.retention_days` are purged at startup.

A second, separate switch — `evidence.denied_enabled`, also off by default —
keeps the best frame (passed quality, then largest, sharpest and most frontal)
seen for each denied or unknown track and writes it when that track's next event
is logged. `evidence.denied_max_tracks` bounds how many pending frames are held
in memory. Denied frames show people who were never identified, so treat them as
higher-risk than allow evidence.

A full frame includes everyone in view, not only the identified person. Treat it
as the highest-risk data in the system: keep retention short, restrict access,
and put a lawful basis and visible notice in place before enabling it. Evidence
files live under the gitignored `data/` directory.

---

## Empirical Benchmark Summary (CPU Baseline)

Measured across **500 frames** on reference CPU platform (AMD Ryzen 5 4600H, ONNX Runtime `CPUExecutionProvider`, fixed clip SHA-256 `14f285d5bf363a7a29359d9c4fa2f8691c2da01e7e8cd68703f430852d2554b8`):

| Metric / Stage | buffalo_l (Heavyweight) | buffalo_s (Lightweight) | Source Artifact |
| :--- | :---: | :---: | :--- |
| **Detector Latency (Mean)** | 129.20 ms (P95: 151.86 ms) | 31.34 ms (P95: 46.01 ms) | `results/bench/20261101_164308/` |
| **Embedding Latency (Mean)** | 73.93 ms (P95: 90.78 ms) | 28.44 ms (P95: 41.12 ms) | `results/bench/20261101_164308/` |
| **Total Pipeline Frame (Mean)** | 216.70 ms (P95: 258.67 ms) | 74.53 ms (P95: 104.92 ms) | `results/bench/20261101_164308/` |
| **Throughput (FPS)** | **4.65 FPS** | **13.85 FPS** | `results/bench/20261101_164308/` |
| **Attendance Decision Latency** | 7,385.42 ms | 2,134.30 ms | 30 trials |
| **Entry Decision Latency** | 7,057.32 ms | 2,118.51 ms | 30 trials |

> **Recommendation**: Deploy **`buffalo_s`** for CPU execution to achieve real-time throughput (> 10 FPS). Deploy **`buffalo_l`** where hardware acceleration (CUDA/TensorRT) is available.

---

## License & Usage Restrictions

- **Code**: **source-available, non-commercial.** See [LICENSE](LICENSE). Reading, running and studying the code is allowed; commercial use requires a separate written licence. This is not an open-source licence.
- **Models**: Pretrained InsightFace model weights (`buffalo_l`, `buffalo_s`) are for **non-commercial research and educational use only**. They are downloaded at runtime and are not redistributed in this repository.
- **Third-party components**: see [NOTICE](NOTICE).
- **Typography**: `Archivo` and `IBM Plex Mono` are distributed under the SIL Open Font License 1.1 (`public/fonts/OFL-Archivo.txt` and `public/fonts/OFL.txt`).
- **No biometric data in git**: the repository contains no face images, embeddings, database files or model weights; `data/`, `models/` and `results/` are gitignored.
