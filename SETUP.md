# FRS — AI IDE Agent & Developer Setup Guide

> **System Overview:** Face Recognition Attendance and Entry System (FRS) with anti-spoof liveness verification, SQLite persistent storage, FastAPI REST/WebSocket backend, and React/Vite/TypeScript dashboard.

This guide provides automated instructions for an **AI IDE Agent** (e.g., Antigravity, Cursor, Claude Code, Copilot Workspace) or a **human engineer** setting up and running this repository on a new machine.

---

## 1. System Requirements

- **OS:** Windows 10/11 (fully supported), Linux, or macOS
- **Python:** 3.10, 3.11, or 3.12 (64-bit)
- **Node.js:** v18+ or v20+ LTS with `npm`
- **Camera:** Any USB webcam or integrated laptop webcam (OpenCV index 0)
- **Hardware Acceleration (Optional):** NVIDIA GPU with CUDA 12 (CPU Execution Provider is the default and runs at 30 FPS).

---

## 2. Automated One-Command Quickstart (Windows)

If you are on Windows, the fastest way to start the system is:

```cmd
run.bat
```
or via PowerShell:
```powershell
.\run.ps1
```

*This will start both the FastAPI backend (`:8000`) and the Vite web dashboard (`:5173`) and launch your browser.*

---

## 3. Step-by-Step Manual Setup (For AI Agent or Clean Environment)

### Step 3.1: Python Virtual Environment

In the project root directory:

```bash
# 1. Create a dedicated Python virtual environment
python -m venv .venv

# 2. Activate the virtual environment
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Windows Command Prompt:
.\.venv\Scripts\activate.bat
# Linux / macOS:
source .venv/bin/activate

# 3. Upgrade pip and wheel
python -m pip install --upgrade pip setuptools wheel

# 4. Install all Python dependencies
pip install -r requirements.txt
```

> **Note on `insightface`:**
> `insightface>=2.0` uses `buffalo_l` (SCRFD detector + ArcFace 512-d embedder).
> On its very first run, InsightFace will automatically download the ~300 MB ONNX model pack to `~/.insightface/models/buffalo_l/`. No manual download is required.

---

### Step 3.2: Frontend Dependencies & Build

In the project root directory:

```bash
# 1. Install frontend packages
npm install

# 2. Build the production assets
npm run build
```

The production assets compile into `dist/`. FastAPI serves these files automatically at `http://127.0.0.1:8000/`.

---

### Step 3.3: Database Initialization & Credentials

The repository includes a ready-to-run SQLite database at `data/frs.db`.

- **Default Admin Password:** `admin1234`
- **Default Database Location:** `data/frs.db`

#### To change the admin password via CLI:
```bash
python -m frs.cli set-password --password "your_secure_password"
```

#### To initialize a completely fresh, empty database (optional):
```bash
python init_db.py --init --password "admin1234"
```

---

## 4. Running the System

You need two processes running simultaneously:

### Process 1: FastAPI Backend
```bash
# From virtualenv:
python -m uvicorn frs.service.api:app --host 127.0.0.1 --port 8000
```
- **API Health:** http://127.0.0.1:8000/api/health
- **Swagger Documentation:** http://127.0.0.1:8000/docs
- **Direct Web App (from `dist`):** http://127.0.0.1:8000/

### Process 2: Vite Web Studio (Frontend Dev Server)
```bash
npm run dev -- --port 5173 --host 127.0.0.1
```
- **Web Dashboard:** http://localhost:5173

---

## 5. Verification & Health Checks

For an AI IDE Agent validating the setup, run the following verification commands:

```bash
# 1. Verify all 77 core test suites pass
pytest -q

# 2. Test live detection and camera smoke test
python scripts/detect_smoke.py

# 3. Verify API authentication
python -c "
import urllib.request, json
req = urllib.request.Request('http://127.0.0.1:8000/api/auth/status')
with urllib.request.urlopen(req) as res:
    print('Auth Status:', res.read().decode())
"
```

All tests should be green (`77 passed`).

---

## 6. How to Use the System

1. Open `http://localhost:5173` in your browser.
2. Log in with password: `admin1234`.
3. **Turn On Camera:** Click the **SWITCH CAMERA ON** button in the top status bar or on the Live Monitor.
4. **Enroll a Person:**
   - Go to **People & Enroll** (`/people`).
   - Click **Register Member**, enter name and ID.
   - Align face in the oval guide and click **Capture Sample** 5 times from slightly different angles.
5. **Live Recognition & Attendance:**
   - Go to **Live Monitor** (`/live`).
   - Face detection will track the face, verify liveness, assess quality, and mark attendance with green status `[ALLOW]`.
   - View records in **Attendance Ledger** (`/attendance`) or **Security Audit** (`/events`).

---

## 7. Architecture & Code Map

| Directory / File | Description |
| :--- | :--- |
| `config.yaml` | Single source of truth for all thresholds, camera indices, and quality gates. |
| `frs/core/` | Pure vision logic: `detect.py` (SCRFD), `embed.py` (ArcFace), `match.py` (Gallery cosine match), `quality.py` (Laplacian sharpness & pose), `liveness.py` (blink & passive anti-spoof), `tracker.py` (IoU tracking). Pure Python, no DB or web dependencies. |
| `frs/service/` | Backend services: `api.py` (FastAPI REST/WebSocket/MJPEG), `runner.py` (camera processing thread), `db.py` (SQLite WAL mode), `attendance.py`, `door.py`. |
| `src/` | React 18 + TypeScript + Tailwind UI components: `pages/LiveMonitor.tsx`, `pages/People.tsx`, `pages/Attendance.tsx`, `pages/Events.tsx`, `pages/Settings.tsx`. |
| `models/` | Pre-trained ONNX models (`liveness.onnx` included). `buffalo_l` models auto-download to `~/.insightface/models/`. |
| `data/frs.db` | SQLite database storing member profiles, ArcFace 512-d float vectors, event logs, and attendance ledger. |
| `tests/` | 77 automated test suites testing detection, embedding normalization, quality checks, API security, and database isolation. |

---

## 8. Common Troubleshooting

| Symptom | Cause | Solution |
| :--- | :--- | :--- |
| `Camera index 0 could not be opened` | Another application (Teams, Zoom, browser) is using the webcam. | Close other apps using the webcam. On Windows, `cv2.CAP_DSHOW` is used automatically. If you have an external webcam, change `index: 1` in `config.yaml`. |
| `422 Quality check: image blurry` | Room lighting is dim or webcam lens is smudged. | Ensure lighting is adequate. Threshold is calibrated at `blur_min: 30.0` in `config.yaml`. |
| `422 Quality check: face tilted / turned` | Head is turned > 45° or tilted > 45°. | Look straight toward the camera lens. |
| Port `8000` or `5173` already in use | Stale background process. | Run `stop.bat` (Windows) or kill processes listening on ports 8000 and 5173. |
| `Invalid admin credentials` | Password mistyped. | Use `admin1234` or run `python -m frs.cli set-password --password admin1234`. |

