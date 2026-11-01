# FRS End-to-End System Demonstration Script
## Step-by-Step Operator Guide for Live Demo and Video Recording

**Target Duration:** 3 – 5 minutes  
**Prerequisites:** Laptop webcam, indoor lighting, 1-click launcher (`run.bat`)

---

## Pre-Flight Checklist

- [ ] Web browser open to `http://localhost:5173`
- [ ] Backend API running on `http://127.0.0.1:8000`
- [ ] Consenting participant present for enrollment
- [ ] Printed face photo or smartphone face image ready for presentation attack check
- [ ] Database initialized or clean (use `Settings` page if you want a fresh start)

---

## Demonstration Flow (Scene by Scene)

### Scene 1: 1-Click Startup & Admin Authentication Setup (0:00 – 0:45)
1. **Action**: Open terminal or double-click `run.bat`.
2. **What Happens**:
   - Backend FastAPI server boots on `127.0.0.1:8000`.
   - React + Vite server starts on `127.0.0.1:5173`.
   - Default browser opens to `http://localhost:5173`.
   - On a clean database, the system presents the Admin Setup Wizard to establish credentials (salted scrypt hashing; no default password).
3. **Talking Point**:
   > *"The system starts with a single command, binding exclusively to localhost. The first-run wizard mandates setting a secure admin password hashed with scrypt, preventing insecure default credentials."*

---

### Scene 2: Privacy-First Camera Control & Live Monitor (0:45 – 1:15)
1. **Action**: Navigate to the **Live** tab (`/live`).
2. **What Happens**:
   - The camera begins in privacy standby (`auto_start: false`), leaving the physical webcam unmounted and LED off.
   - Click the **Turn Camera ON** switch in the monitor.
   - The low-latency video feed mounts, showing live bounding boxes and telemetry strip.
   - The WebSocket indicator in the header confirms real-time bidirectional connection.
3. **Talking Point**:
   > *"By default, camera privacy is preserved: the webcam hardware is unmounted until toggled on. The web client receives an annotated MJPEG stream from the backend runner with zero external cloud calls."*

---

### Scene 3: Guided Biometric Face Enrollment (1:15 – 2:00)
1. **Action**:
   - Navigate to the **People** tab (`/people`).
   - Click **Enroll New Person**.
   - Enter Name (e.g., `Advait Varadkar`) and Employee ID (e.g., `EMP-101`), confirming the mandatory consent timestamp checkbox.
   - Click **Start Camera Capture**.
   - Capture 5 guided facial samples under slight pose variation (straight, left, right).
   - Click **Save & Enroll Face**.
2. **What Happens**:
   - The pipeline checks face size ($\ge 80 \times 80$ px), sharpness (Laplacian variance $\ge 80$), and head pose ($[-25^\circ, +25^\circ]$).
   - Five 512-dimensional $L_2$-normalized ArcFace vectors are generated and stored in SQLite. Raw face images are discarded.
   - The person immediately appears in the directory with sample count = 5.
3. **Talking Point**:
   > *"Enrollment enforces biometric data minimization: raw photos are discarded immediately after embedding extraction. Only normalized 512-dimensional vectors are stored."*

---

### Scene 4: Real-Time Attendance Verification & CSV Export (2:00 – 2:45)
1. **Action**:
   - Return to **Live** view in **Attendance Mode** ($\tau = 0.35$).
   - Stand in front of the camera.
   - The bounding box identifies the enrolled name.
   - Navigate to the **Attendance** tab (`/attendance`).
   - Observe the check-in entry with first-in and last-seen timestamps.
   - Click **Export CSV** to download the attendance audit log.
2. **What Happens**:
   - The temporal decision engine votes across frames ($k=3$ of $n=5$) before recording attendance.
   - Debounce logic prevents redundant check-ins within the configured cooldown window.
3. **Talking Point**:
   > *"Temporal consensus voting prevents transient false triggers. Verified attendances are recorded locally and can be exported as standard CSV reports."*

---

### Scene 5: Entry Access Mode & Simulated Gate Console (2:45 – 3:30)
1. **Action**:
   - Toggle the mode switch on the Live view to **Entry Mode**.
   - The threshold automatically tightens to $\tau_{\text{entry}} = 0.50$ with a runner-up margin rule ($\text{margin\_delta} \ge 0.05$).
   - Face the camera to achieve verified entry match.
   - Observe the **Simulated Gate Console**:
     - Status updates to `ACCESS GRANTED — GATE UNLOCKED` (Signal Green).
     - Barrier indicator transitions to `OPEN [ === 🔓 === ]`.
     - 3-second auto-relocking countdown bar activates.
     - Barrier returns to `LOCKED [ = ⛔ = ]` (Signal Red).
2. **Talking Point**:
   > *"In Entry Mode, thresholds are stricter ($\tau=0.50, \delta=0.05$) and require liveness verification. The simulated turnstile actuates an unlock pulse with automatic re-locking. In accordance with safety principles, the physical exit is never governed by software."*

---

### Scene 6: Presentation Attack Defense (Spoof Block) (3:30 – 4:00)
1. **Action**:
   - Hold up a printed photo or smartphone screen display of an enrolled user in front of the camera.
2. **What Happens**:
   - The bounding box flags `SPOOF ATTEMPT / ACCESS DENIED`.
   - The Simulated Gate remains locked: `ACCESS DENIED — GATE LOCKED`.
   - A security audit event is broadcast and logged to the Events table.
3. **Talking Point**:
   > *"Passive texture reflection analysis detects spoof attempts and blocks admission. Note that for unattended security installations, dedicated near-infrared hardware is recommended."*

---

### Scene 7: Biometric Erasure & Clean Shutdown (4:00 – 4:30)
1. **Action**:
   - Go to **Settings** $\rightarrow$ scroll to **Database & Storage Management**.
   - Click **Reset Database**. Type the required confirmation phrase `WIPE_ALL` and confirm.
   - Notice all identities, embeddings, and attendance records are permanently purged.
   - In terminal, execute `.\stop.bat` to terminate backend and frontend processes cleanly.
2. **Talking Point**:
   > *"In the spirit of India's DPDP Act erasure rights, administrators can permanently delete identities and associated embeddings on request, with safety confirmation required for complete resets."*

---

## Demonstration Checklist Summary
- **Launcher**: `run.bat` & `stop.bat` verified.
- **Backend Endpoints**: `/api/video`, `/ws/events`, `/api/attendance/export.csv`, `/api/database/reset` operational on `127.0.0.1`.
- **Frontend Views**: Live, People, Attendance, Events, Settings verified offline.
