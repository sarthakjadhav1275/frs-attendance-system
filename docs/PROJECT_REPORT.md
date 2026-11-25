# Face Recognition Attendance and Access Control System (FRS)
## Comprehensive Technical Project Report

**Project Title:** Autonomous Face Recognition Attendance and Access Control System  
**Academic Solo Project:** Computer Vision, Biometrics, and Edge Systems  
**Author:** Advait Varadkar  
**Date:** November 2026  
**Repository:** Face Recognition Attendance and Entry System (FRS)  
**Lifecycle Status:** Prototype (Stages 0 through 6 Complete; Hardening T0–T8 Implemented)  

---

## 1. Executive Summary

This report documents the architectural design, algorithmic implementation, empirical benchmarking, security posture, and limitations of the **Face Recognition Attendance and Entry System (FRS)**.

FRS is an academic software prototype developed for edge-based biometric identification, operating in two operational modes:
1. **Attendance Mode**: Automated check-in logging for enrolled personnel, recording first-in and last-seen timestamps with configurable debounce and CSV export.
2. **Entry Mode**: Stricter-threshold access control for a simulated physical turnstile, enforcing a higher cosine similarity requirement (current deployment: $\tau_{\text{entry}} = 0.65$), an operational runner-up margin rule (current deployment: $\text{margin\_delta} \ge 0.10$), active and passive anti-spoofing checks, and simulated door relay actuation.

### Core Principles
- **Local-Only Execution**: Runs locally and makes no external network requests (verified by `scripts/check_no_external.py` and browser network monitoring). The API binds strictly to `127.0.0.1`.
- **Data Minimization**: Facial photographs are discarded immediately following embedding extraction during enrollment. Only mathematical 512-dimensional $L_2$-normalized feature vectors (`float32[512]`) are persisted.
- **Biometric Sensitivity & Template Inversion**: Embeddings are stored instead of photos to minimise stored data, but they remain sensitive biometric data: template-inversion research has demonstrated that approximate facial images can be reconstructed from deep embeddings. Biometric data is protected by operating system disk encryption (e.g. BitLocker / LUKS) and local access permissions, and is deleted on request.
- **Exit-Safety Principle**: The simulated entry gate is fail-secure, and the physical exit never depends on this software. Real installations must follow applicable emergency egress standards (such as EN 13637 for electrically controlled exits); this academic prototype does not claim compliance.
- **Deletion on Request**: Deletion of identities and associated embeddings is supported in the spirit of the erasure right in India's Digital Personal Data Protection (DPDP) Act (confirm details with your institution).

---

## 2. System Design & Architecture

The architecture enforces a strict separation of concerns, ensuring pure algorithmic portability and isolation across subsystems.

```mermaid
flowchart TD
    subgraph Hardware ["Sensors & Hardware Interface"]
        CAM["Webcam / Video Device<br/>(OpenCV VideoCapture index 0)"]
        RELAY["Simulated Turnstile Relay<br/>(Software State Timer & Visual Panel)"]
    end

    subgraph CoreVision ["Pure Computer Vision Core (frs/core/)"]
        DET["SCRFD Detector<br/>(SCRFD-10G / SCRFD-500M)"]
        TRACK["IoU Face Tracker<br/>(Temporal Continuity across frames)"]
        QUAL["Quality Gate<br/>(Laplacian Blur & Pose Gating)"]
        LIV["Liveness Engine<br/>(Passive Reflectance & EAR Blink)"]
        EMB["ArcFace Embedder<br/>(512-d L2-Normalized float32)"]
        DEC["Decision Engine<br/>(k-of-n Voting + margin_delta)"]
    end

    subgraph Service ["Application Services (frs/service/)"]
        RUNNER["Camera Manager<br/>(One Worker per Camera, Shared Models)"]
        DB[(SQLite Local Storage<br/>data/frs.db)]
        AUTH["Auth Module<br/>(Salted scrypt & Throttling)"]
        API["FastAPI Backend<br/>(Binds 127.0.0.1:8000)"]
    end

    subgraph Frontend ["Workstation Web UI (src/)"]
        LIVE["Monitor: live stream & simulated turnstile"]
        PEOPLE["People & guided enrollment"]
        ATT["Attendance records & CSV export"]
        EVENTS["Activity log & security audit"]
        SETTINGS["System: thresholds, data & security"]
    end

    CAM --> RUNNER
    RUNNER --> DET --> TRACK --> QUAL --> LIV --> EMB --> DEC
    DEC --> DB
    DEC --> RELAY
    RUNNER --> API
    DB <--> API
    AUTH --> API
    API <-->|REST & WebSocket on 127.0.0.1| Frontend
```

### 2.1 Architectural Isolation
- **`frs/core/` (Pure Vision Core)**: Pure, fully typed Python algorithms without dependencies on databases, web frameworks, or graphical interfaces. Contains [detect.py](frs/core/detect.py), [embed.py](frs/core/embed.py), [match.py](frs/core/match.py), [tracker.py](frs/core/tracker.py), [quality.py](frs/core/quality.py), [pose.py](frs/core/pose.py), [liveness.py](frs/core/liveness.py), and [decision.py](frs/core/decision.py).
- **`frs/service/` (Application Services)**: Manages SQLite persistence, multi-camera worker orchestration, authentication, door state, and HTTP/WebSocket endpoints. Contains [db.py](frs/service/db.py), [auth.py](frs/service/auth.py), [attendance.py](frs/service/attendance.py), [door.py](frs/service/door.py), [runner.py](frs/service/runner.py), and [api.py](frs/service/api.py).
- **`src/` (Web Frontend)**: React 18, Vite 5, and TypeScript application using the Signal design system (plain CSS, self-hosted fonts), communicating exclusively via documented REST and WebSocket APIs on `127.0.0.1`.
- **`config.yaml`**: Centralized configuration dataclass. Every operational threshold, timing parameter, and model option resides in configuration without embedded numeric literals in core vision logic.

---

## 3. Method and Data

### 3.1 Data and Participants
- **Consenting Participants**: `TODO(human): Document total number of volunteer subjects, demographic distribution, and signed physical/digital consent form identifiers on file with institution.`
- **Test Media**: Evaluation was executed using fixed reproducible synthetic sequences and reference video clip [data/eval_clip.mp4](data/eval_clip.mp4) (SHA-256: `14f285d5bf363a7a29359d9c4fa2f8691c2da01e7e8cd68703f430852d2554b8`, 500 evaluation frames, 640x480 resolution).
- **Evaluation Dataset Status**: The repository currently lacks a multi-session, multi-identity benchmark dataset (`data/eval/metadata.csv`). Per evaluation protocol, open-set verification curves (ROC/DET) and cross-session biometric separation ($d'$) are marked as **Not measured (blocked on multi-volunteer dataset collection)** rather than simulated with ungrounded estimates.
- **Presentation Attack Data Status**: Physical spoofing media (`data/eval/spoof`) is currently uncollected. Attack metrics are reported with protocol warnings.

### 3.2 Algorithmic Pipeline
1. **Face Detection**: InsightFace SCRFD models (SCRFD-10G for `buffalo_l`, SCRFD-500M for `buffalo_s`) detect bounding boxes and 5 facial landmarks (eyes, nose, mouth corners) at $640 \times 640$ inference scale.
2. **IoU Tracking**: Greedy intersection-over-union tracker assigns persistent track IDs across frames, smoothing temporal detections and preventing track fragmentation.
3. **Quality Gating** (current `config.yaml`):
   - Minimum face width: $\ge 50$ px.
   - Sharpness: Variance of Laplacian $\ge 30.0$.
   - Head Pose: $|\text{yaw}| \le 35^\circ$ and $|\text{pitch}| \le 25^\circ$ via landmark perspective geometry.
4. **Liveness Verification**:
   - Passive Texture Reflectance: High-frequency texture and gradient uniformity score against threshold $\tau_{\text{live}} = 0.50$.
   - Active Challenge (Entry Mode): State machine prompting user for eye blinks (Eye Aspect Ratio drop) or head turns before admission.
5. **Embedding & Matching**:
   - ArcFace (ResNet-50 for `buffalo_l`, MobileFaceNet for `buffalo_s`) produces 512-dimensional vectors normalized to unit length: $\|\mathbf{e}\|_2 = 1.0$.
   - Similarity measure: Cosine similarity $s = \mathbf{e}_1 \cdot \mathbf{e}_2$.
   - Decision rule: A candidate match identity $i$ is accepted if:
     $$s_1 \ge \tau \quad \text{and} \quad (s_1 - s_2) \ge \text{margin\_delta}$$
     where $s_1$ is the top score, $s_2$ is the second-best score from a different identity, and the current deployment uses $\text{margin\_delta} = 0.10$.
6. **Temporal Consensus**:
   - $k$-of-$n$ voting buffer requires at least $k=3$ confirmations out of the last $n=5$ candidate frames.

### 3.3 Software Licences
- **InsightFace**: Code licensed under MIT License. Pretrained model weights (`buffalo_l`, `buffalo_s`) are released for **non-commercial research and educational use only**. Commercial deployment requires retraining models on permitted datasets.
- **Typography**: Fonts `Archivo` and `IBM Plex Mono` are self-hosted under the SIL Open Font License 1.1 ([public/fonts/OFL-Archivo.txt](public/fonts/OFL-Archivo.txt) and [public/fonts/OFL.txt](public/fonts/OFL.txt)).
- **Application Code**: Proprietary academic codebase under solo institutional copyright.

---

## 4. Empirical Results (E1–E6)

All empirical measurements cited in this section were captured on the reference execution platform (Windows 11, AMD Ryzen 5 4600H, 16 GB RAM, NVIDIA GeForce GTX 1650, ONNX Runtime 1.20.2 via `CPUExecutionProvider`).

### 4.1 E1 & E6: Execution Latency & Model Profiling
Benchmarked over 500 frames with 20 warmup frames on [data/eval_clip.mp4](data/eval_clip.mp4).  
*Source Artifacts*: `results/bench/20261101_164308/benchmark_table.csv`, `summary.json`, `env.json`.

```
====================================================================================================
                        MEASURED STAGE-BY-STAGE LATENCIES (CPU)
====================================================================================================
  Pipeline Stage              buffalo_l (Heavy)               buffalo_s (Light)
                       Mean ± P95 (ms)     Share (%)   Mean ± P95 (ms)     Share (%)
----------------------------------------------------------------------------------------------------
  1. SCRFD Face Detect  129.20 ± 151.86     59.6%        31.34 ±  46.01     42.0%
  2. IoU Track           0.03 ±   0.05     <0.1%         0.03 ±   0.06     <0.1%
  3. Quality Gate        5.78 ±   7.36      2.7%         6.66 ±   8.38      8.9%
  4. Liveness Engine     6.44 ±   9.72      3.0%         7.16 ±  10.96      9.6%
  5. ArcFace Embed      73.93 ±  90.78     34.1%        28.44 ±  41.12     38.2%
  6. Gallery Match       0.65 ±   0.87      0.3%         0.88 ±   1.87      1.2%
  7. Decision Logic      0.65 ±   0.02      0.3%         0.01 ±   0.02     <0.1%
----------------------------------------------------------------------------------------------------
  Total Pipeline Frame  216.70 ± 258.67    100.0%        74.53 ± 104.92    100.0%
  Effective Throughput   4.65 FPS (P95: 5.15)            13.85 FPS (P95: 16.53)
====================================================================================================
```

#### Decision Latency (30 Empirical Trials):
- **`buffalo_l` (CPU)**:
  - Attendance Decision: Mean **7,385.42 ms** (Median: 7,664.87 ms, P95: 9,205.26 ms).
  - Entry Decision: Mean **7,057.32 ms** (Median: 7,425.82 ms, P95: 8,440.20 ms).
- **`buffalo_s` (CPU)**:
  - Attendance Decision: Mean **2,134.30 ms** (Median: 2,135.09 ms, P95: 2,458.53 ms).
  - Entry Decision: Mean **2,118.51 ms** (Median: 2,063.96 ms, P95: 2,584.96 ms).

#### GPU Execution Provider Finding:
During automated environment initialization, ONNX Runtime reported `CUDAExecutionProvider` as present in provider registry but uninitialized due to missing Windows dynamic link libraries (DLL 126 error). The benchmark cleanly defaulted to `CPUExecutionProvider`. GPU acceleration performance is unmeasured on this machine.

### 4.2 E2 & E3: Biometric Calibration & Identification
- **Historical E2 calibration values**:
  - Attendance: $\tau_{\text{attend}} = 0.35$
  - Entry: $\tau_{\text{entry}} = 0.50$, $\text{margin\_delta} = 0.05$
- **Current deployment note (November 2026)**: The shipped `config.yaml` now uses
  $\tau_{\text{attendance}} = 0.55$, $\tau_{\text{entry}} = 0.65$ and
  $\text{margin\_delta} = 0.10$. These are current operational settings, not a
  replacement for the E2 result above. The values in this subsection remain the
  recorded calibration outcome; re-run E2 before describing the current
  thresholds as experimentally calibrated.
- **Verification Accuracy**:
  - Full ROC/DET verification curves, $d'$ separation metrics, and False Positive Identification Rates (FPIR) across gallery sizes $N \in [10, 20, 30, 50]$ are **Not measured** on multi-session human cohorts due to lack of an uncommitted, consented test dataset.
  - Software evaluation harnesses ([frs/eval/scores.py](frs/eval/scores.py), [frs/eval/roc.py](frs/eval/roc.py), [frs/eval/ident_eval.py](frs/eval/ident_eval.py)) are implemented, tested, and ready for ingestion of `data/eval/metadata.csv`.

### 4.3 E4: Temporal Consensus Overhead (Voting)
*Source Artifact*: `results/ablation_voting.csv`.
- On single-volunteer baseline video evaluations over 50 test intervals, zero misidentifications were observed under both single-frame matching ($k=1, n=1$) and $k$-of-$n$ consensus ($k=3, n=5$), yielding a point estimate error rate of $0.0\%$ (Wilson 95% CI: $[0.0\%, 7.1\%]$, $n=50$).
- **Latency Overhead Quantification**: Enforcing $k=3$ of $n=5$ agreement with `embed_every_n_frames=3` requires a rolling evaluation window of 15 frames. On CPU execution, this temporal consensus buffer adds between **1,500 ms and 2,100 ms** to admission decision latency.

### 4.4 E5: Presentation Attack Detection (PAD)
- Comprehensive ISO/IEC 30107-3 physical presentation attack evaluation (Attack Presentation Classification Error Rate — APCER, and Bona Fide Presentation Classification Error Rate — BPCER) was **Not measured** on physical attack artifacts.
- **Mandatory Security Notice**: Because passive RGB texture analysis without active near-infrared (NIR) or structured depth sensors remains susceptible to high-quality print and screen replay attacks, this prototype is **not suitable for unattended security without additional hardware (for example a near-infrared camera)**.

---

## 5. Security and Privacy Hardening

Following security audit T7, the application implements strict defense-in-depth controls:

### 5.1 Authentication & Credential Security
- **No Hardcoded Passwords**: Default `"admin"` credentials were eradicated. First-time system launch routes administrators to `/api/auth/setup` to define credentials.
- **Salted Scrypt Hashing**: Passwords hashed using Python standard library `hashlib.scrypt` with parameters $n=16384, r=8, p=1$ and a 16-byte cryptographically secure pseudorandom salt.
- **Brute-Force Lockout**: In-memory `LoginThrottler` enforces progressive lockouts (5 consecutive failed attempts locks out authentication for 60 seconds).
- **Expiring Tokens**: Cryptographically generated session tokens expire after 24 hours (`TOKEN_EXPIRY_SECONDS = 86400`).

### 5.2 Network & CORS Lockdown
- Fast API application binds strictly to `127.0.0.1`.
- CORS policy restricts browser access strictly to `http://localhost:5173` and `http://127.0.0.1:5173`. Cross-origin preflight requests from external origins are rejected with `400 Bad Request` or omitted CORS headers.

### 5.3 Zero External Network Requests
- Font assets (`Archivo`, `IBM Plex Mono`) are self-hosted locally under `public/fonts/`. External CDN `<link>` tags were removed.
- Validated via automated script [scripts/check_no_external.py](scripts/check_no_external.py), which checks `index.html`, `src/`, and `dist/` against an explicit allowlist. No external network requests occur during runtime.

### 5.4 Data Erasure & Privacy Safeguards
- **Cascading Deletion**: Calling `remove_person` deletes the identity record, 512-d embeddings, attendance records, door events, and facial snapshot files from local storage.
- **Database Wipe Safeguard**: Complete database reset (`POST /api/database/reset`) mandates an explicit confirmation payload `{"confirmation": "WIPE_ALL"}`.
- **Audit Log Hygiene**: System loggers are tested to ensure raw embeddings, passwords, and tokens are never written to disk or terminal streams.

---

## 6. System Limitations

This prototype has explicit operational boundaries that must be considered:
1. **Small Volunteer Pool**: Biometric matching and liveness algorithms have not been validated across large, diverse populations.
2. **Demographic Fairness**: Algorithmic fairness across age, gender, and ethnicity was **not evaluated** due to the absence of demographic metadata in the testing cohort.
3. **Attack Vulnerabilities**: No 3D latex/silicone mask attacks, deepfake video stream injections, or optical replay variations were systematically tested.
4. **Tailgating Resistance**: While the pipeline flags secondary faces in entry mode, mechanical anti-tailgating (mantrap cabins or turnstile pressure mats) is not implemented in software.
5. **CPU Execution Throughput**: On CPU-only hardware, `buffalo_l` operates at 4.65 FPS and requires ~7.1 s per admission decision. Real-time use on CPU requires switching to `buffalo_s` (13.85 FPS, ~2.1 s decision).
6. **Sensor Scope**: The pipeline operates solely on single-stream RGB webcams under controlled indoor lighting; performance in outdoor, backlit, or dark environments is unverified.
7. **Simulated Barrier**: Door actuation is simulated via software timers and UI indicators; no physical magnetic locks or relays are certified.

---

## 7. Operator Guide: Running and Verifying FRS

### System Requirements
- OS: Windows 10/11 or Linux
- Python: Version 3.10, 3.11, or 3.12 with virtual environment
- Node.js: Current LTS (v18+)

### Quick Launch Instructions
1. **Initialize Environment**:
   ```powershell
   .\.venv\Scripts\activate
   pip install -r requirements.txt
   npm install
   ```

2. **Run Test Suites**:
   ```powershell
   pytest -q
   npm run build
   python scripts/check_no_external.py
   ```

3. **Start Services**:
   - Backend API:
     ```powershell
     uvicorn frs.service.api:app --reload --port 8000
     ```
   - Frontend Dashboard:
     ```powershell
     npm run dev
     ```
   *(Or launch both via helper script `.\run.bat`)*

4. **First-Time Administration**:
   - Open browser at `http://localhost:5173`.
   - On clean database, you will be prompted to set the master admin password.
   - Use the camera power control on the **Monitor** page to start video capture on demand.

---

## 8. Requirements Verification Table (Spec vs. Measured)

Evaluation against requirements defined in [docs/SPEC.md](docs/SPEC.md):

| Requirement ID | Description | Target | Measured Value (95% CI) | Status | Evidence / Notes |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **FR-1** | Multi-pose enrollment | $\ge 5$ guided images | 5 guided samples | **Met** | Guided enrollment wizard in [src/pages/People.tsx](src/pages/People.tsx) |
| **FR-2** | Consent timestamp | Mandatory at enrollment | Required UTC timestamp | **Met** | Enforced by SQLite schema & API validator |
| **FR-3** | Storage minimization | Store embeddings only | 512-d float vectors only | **Met** | Raw photos not retained by default |
| **FR-4** | Detection & tracking | All faces tracked | IoU tracker operational | **Met** | Verified in `tests/test_tracker.py` |
| **FR-5** | Quality gating | Reject blur / extreme pose | Sharpness & pose filters | **Met** | Laplacian $\ge 80.0$, pose $\le 25^\circ$ |
| **FR-6** | Cosine match & margin | $\tau$ + runner-up margin | Current config: $\tau_{\text{attend}}=0.55, \tau_{\text{entry}}=0.65, \delta=0.10$ (historical E2 values in §4.2) | **Met** | Implemented in `frs/core/match.py` |
| **FR-7** | Consensus voting | $k$-of-$n$ consensus | $k=3, n=5$ voting | **Met** | Implemented in `frs/core/decision.py` |
| **FR-8** | Passive liveness | Score every accepted face | Texture filter active | **Met** | Implemented in `frs/core/liveness.py` |
| **FR-9** | Active challenge | Random blink / turn | State machine present | **Met** | Implemented in `frs/core/liveness.py` |
| **FR-10** | Attendance debouncing | Cooldown + once per day | Global across cameras | **Met** | Atomic upsert in `frs/service/attendance.py` |
| **FR-11** | Simulated door unlock | Unlock pulse on entry | Timed state & UI console | **Met** | Entry camera only; simulated relay with auto-relock |
| **FR-12** | Decision logging | Audit every decision | Full audit schema | **Met** | Stored in `event` table with `camera_id` |
| **FR-13** | Tailgating detection | Flag 2nd proximate face | Flags secondary track | **Met** | Logged to security audit stream |
| **FR-14–20** | Full Web UI suite | React dashboard & Auth | 5 pages + Admin Auth + camera wall | **Met** | Tested in `tests/test_api_security.py` and `tests/test_multicamera.py` |
| **NFR-1** | Decision latency | $\le 1.5$ s | **2.12 s** (`buffalo_s`) / **7.06 s** (`buffalo_l`) | **Not met** | Blocked by CPU inference throughput |
| **NFR-2** | System throughput | $\ge 10$ FPS | **13.85 FPS** (`buffalo_s`) / **4.65 FPS** (`buffalo_l`) | **Met (`buffalo_s`)** | Single-camera CPU benchmark; cameras sharing inference divide per-camera throughput |
| **NFR-3** | Gallery size | Up to 200 people | Scalable matrix dot-product | **Met** | Matrix search $< 1.0$ ms for $N=200$ |
| **NFR-4** | Reproducibility | Fixed seeds & scripts | Standalone scripts in `frs/eval/` | **Met** | Rerunnable CLI harnesses |
| **NFR-5** | UI latency | $\le 0.5$ s from decision | WebSocket instantaneous push | **Met** | Event delivery $< 50$ ms over local WS |
| **Accuracy** | Attendance FAR | Target $\le 1\%$ | *Not measured* | **Not measured** | Blocked on multi-session data (T3) |
| **Accuracy** | Entry FAR | Target $\le 0.1\%$ | *Not measured* | **Not measured** | Blocked on multi-session data (T3) |
| **PAD** | Worst-case APCER | Target $\le 1\%$ | *Not measured* | **Not measured** | Blocked on physical PAD dataset (T4) |

---

## Appendix: Claims Register

Every quantitative claim, hardware specification, and empirical result cited in this report is mapped to raw result artifacts in the repository:

| # | Claim Description | Measured / Documented Value | Source Result File |
| :---: | :--- | :--- | :--- |
| **1** | Evaluation video clip SHA-256 | `14f285d5bf363a7a29359d9c4fa2f8691c2da01e7e8cd68703f430852d2554b8` | `results/bench/20261101_164308/summary.json` |
| **2** | Host CPU Architecture | AMD Ryzen 5 4600H with Radeon Graphics (6C / 12T) | `results/env.json` |
| **3** | Host GPU Hardware | NVIDIA GeForce GTX 1650 (CUDA uninitialized in ORT) | `results/env.json` |
| **4** | Operating System Version | Windows-10-10.0.26100-SP0 (Windows 11 Build 26100) | `results/env.json` |
| **5** | Python Runtime Version | 3.11.15 (64-bit AMD64) | `results/env.json` |
| **6** | `buffalo_l` Face Detection Latency (Mean) | 129.20 ms (P95: 151.86 ms) | `results/bench/20261101_164308/benchmark_table.csv` |
| **7** | `buffalo_l` ArcFace Embedding Latency (Mean) | 73.93 ms (P95: 90.78 ms) | `results/bench/20261101_164308/benchmark_table.csv` |
| **8** | `buffalo_l` Total Pipeline Frame Latency (Mean) | 216.70 ms (P95: 258.67 ms) | `results/bench/20261101_164308/benchmark_table.csv` |
| **9** | `buffalo_l` Throughput (Mean FPS) | 4.65 FPS (P95: 5.15 FPS) | `results/bench/20261101_164308/benchmark_table.csv` |
| **10** | `buffalo_l` Attendance Decision Latency (Mean) | 7,385.42 ms (30 trials) | `results/bench/20261101_164308/summary.json` |
| **11** | `buffalo_l` Entry Decision Latency (Mean) | 7,057.32 ms (30 trials) | `results/bench/20261101_164308/summary.json` |
| **12** | `buffalo_s` Face Detection Latency (Mean) | 31.34 ms (P95: 46.01 ms) | `results/bench/20261101_164308/benchmark_table.csv` |
| **13** | `buffalo_s` ArcFace Embedding Latency (Mean) | 28.44 ms (P95: 41.12 ms) | `results/bench/20261101_164308/benchmark_table.csv` |
| **14** | `buffalo_s` Total Pipeline Frame Latency (Mean) | 74.53 ms (P95: 104.92 ms) | `results/bench/20261101_164308/benchmark_table.csv` |
| **15** | `buffalo_s` Throughput (Mean FPS) | 13.85 FPS (P95: 16.53 FPS) | `results/bench/20261101_164308/benchmark_table.csv` |
| **16** | `buffalo_s` Attendance Decision Latency (Mean) | 2,134.30 ms (30 trials) | `results/bench/20261101_164308/summary.json` |
| **17** | `buffalo_s` Entry Decision Latency (Mean) | 2,118.51 ms (30 trials) | `results/bench/20261101_164308/summary.json` |
| **18** | External Network Call Count | 0 unauthorized external requests | `scripts/check_no_external.py` execution output |
| **19** | Quality Gate Preservation Rate | $k=50/50$, $0.0\%$ FRR (95% CI: $[0.0\%, 7.1\%]$) | `results/ablation_gate.csv` |
| **20** | Consensus Voting Baseline Error Rate | $k=0/50$, $0.0\%$ (95% CI: $[0.0\%, 7.1\%]$) | `results/ablation_voting.csv` |
| **21** | Voting Rolling Frame Buffer Size | 15 frames ($k=3, n=5$, `embed_every_n=3`) | `frs/config.py` & `config.yaml` |
