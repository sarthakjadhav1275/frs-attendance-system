# FRS: Face Recognition Attendance and Entry System

A face recognition system built with machine learning that marks attendance and controls simulated entry, with quality gating, liveness detection, and an empirical evaluation of accuracy, spoof resistance, and latency.

> **Status**: Stages 0–6 Complete · Hardening Tasks T0–T10 Verified

---

## Features

- **Guided Enrollment**: Multi-sample guided capture with face size, blur, and head-pose validation.
- **Biometric Minimization**: Converts face samples to 512-dimensional $L_2$-normalized ArcFace vectors; raw images are discarded immediately after extraction.
- **Local-Only Execution**: Binds strictly to `127.0.0.1` and makes no external network requests (verified via `scripts/check_no_external.py`).
- **Liveness Verification**: Passive texture reflectance scoring with active blink and head-turn challenge modes.
- **Attendance Mode**: Configurable threshold ($\tau=0.35$) with automated debouncing and CSV report generation.
- **Entry Mode**: Stricter threshold ($\tau=0.50$) with runner-up margin rule ($\text{margin\_delta} = 0.05$) and simulated turnstile relay actuation.
- **Simulated Barrier & Exit Safety**: Simulated gate console with visual auto-relocking; physical emergency exit remains completely independent of software.
- **Web UI**: Modern responsive dashboard built in React 18, Vite 5, TypeScript, and Tailwind CSS.
- **FastAPI Backend**: REST, WebSocket live events (`/ws/events`), and low-latency MJPEG video feed (`/api/video`).

---

## Documentation

| Document | Purpose |
| :--- | :--- |
| **`docs/PROJECT_REPORT.md`** | Comprehensive project report covering architecture, calibration, benchmark findings (E1–E6), spec verification, and claims register. |
| **`docs/results.md`** | Complete experiment logs and hardening milestone reports (T0–T10). |
| **`docs/DEMO_SCRIPT.md`** | Step-by-step operator walkthrough script for live demo and evaluation. |
| **`docs/SPEC.md`** | System specification and operational requirements. |
| **`docs/ARCHITECTURE.md`** | Pipeline design, database schemas, and API protocol specification. |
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

- **Code**: MIT License.
- **Models**: Pretrained InsightFace model weights (`buffalo_l`, `buffalo_s`) are for **non-commercial research and educational use only**.
- **Typography**: `Plus Jakarta Sans` and `IBM Plex Mono` are distributed under the SIL Open Font License 1.1 (`public/fonts/OFL.txt`).
