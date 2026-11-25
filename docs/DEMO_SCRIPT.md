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
- [ ] Database initialized or clean (use **System → Security → Danger zone → Reset database** for a fresh start)

> **Current deployment thresholds:** `tau_attendance = 0.55`, `tau_entry = 0.65`,
> `margin_delta = 0.10` (from `config.yaml`). These are the values used in this
> walkthrough. The E2 calibration results in `docs/results.md` and
> `docs/FINAL_REPORT.md` are historical experiment records and were measured at
> the earlier thresholds documented there.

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

### Scene 2: Privacy-First Multi-Camera Monitor (0:45 – 1:15)
1. **Action**: Navigate to **Monitor** (`/live`).
2. **What Happens**:
   - Every configured camera starts in privacy standby (`auto_start: false`), leaving its physical device unmounted and LED off.
   - The camera wall shows one card per camera with its label, source index, entry badge and standby state.
   - Click **Turn on** on the main camera card. Its low-latency MJPEG feed mounts with the HUD overlay, and the card reports live FPS and face count.
   - Power on the second camera to show both feeds running simultaneously.
   - The masthead changes **CAM** to the active count (for example `1/2`), and the status strip shows **Cameras: 1 of 2 live**.
   - The status strip shows **System: Operational**, the current **Mode**, and **Relay: Locked**.
3. **Talking Point**:
   > *"By default, camera privacy is preserved: each device stays unmounted until toggled on. The backend owns every camera and serves one annotated MJPEG stream per device with zero external cloud calls."*

---

### Scene 3: Guided Biometric Face Enrollment (1:15 – 2:00)
1. **Action**:
   - Navigate to the **People** tab (`/people`).
   - Click **Add person**.
   - In **Register new member**, enter Full name (e.g., `Advait Varadkar`), Unique ID (e.g., `advait_01`), and Role (e.g., `Student`).
   - Confirm the participant has given written consent before saving; the record stores a consent timestamp automatically.
   - Click **Save & continue**. The biometric enrollment sheet opens for the new person.
   - Keep **Live camera** selected, choose the configured camera from the dropdown, click **Turn on**, then click **Capture sample** five times under slight pose variation (straight, left, right).
   - Close the sheet; the person appears in the directory with `5 / 5` captures and an **Enrolled** status.
2. **What Happens**:
   - The pipeline checks face size, sharpness (Laplacian variance), and head pose before accepting each sample.
   - Five 512-dimensional $L_2$-normalized ArcFace vectors are generated and stored in SQLite. Raw face images are discarded.
   - The capture counter and progress bar update after every accepted sample.
3. **Talking Point**:
   > *"Enrollment enforces biometric data minimization: raw photos are discarded immediately after embedding extraction. Only normalized 512-dimensional vectors are stored."*

---

### Scene 4: Real-Time Attendance Verification & CSV Export (2:00 – 2:45)
1. **Action**:
   - Return to **Monitor** and select **Attendance** mode (current threshold $\tau_{\text{attendance}} = 0.55$).
   - Stand in front of the camera.
   - The decision panel identifies the enrolled name and shows the cosine score, liveness and margin.
   - Navigate to the **Attendance** tab (`/attendance`).
   - Observe the check-in entry with first-in and last-seen timestamps and the source camera label; use the search, date and status filters as needed.
   - Click **Export CSV** to download the attendance audit log.
2. **What Happens**:
   - The temporal decision engine votes across frames ($k=3$ of $n=5$) before recording attendance.
   - Debounce logic prevents redundant check-ins within the configured cooldown window, and attendance is deduplicated globally to one row per person per day across all cameras.
3. **Talking Point**:
   > *"Temporal consensus voting prevents transient false triggers. Verified attendances are recorded locally and can be exported as standard CSV reports."*

---

### Scene 5: Entry Access Mode & Simulated Turnstile (2:45 – 3:30)
1. **Action**:
   - On **Monitor**, switch the mode control to **Entry**.
   - The threshold tightens to $\tau_{\text{entry}} = 0.65$ with a runner-up margin rule ($\text{margin\_delta} \ge 0.10$).
   - Face the entry camera (the card marked **Entry**) to achieve a verified entry match. Other cameras record events but cannot release the turnstile.
   - Observe the **Simulated turnstile** panel:
     - Chip changes to `Unlocked` and the panel reads `Gate released`.
     - The auto-lock countdown runs for the configured 3-second relay pulse.
     - The panel returns to `Locked` / `Armed & secure`.
   - The **Recent events** rail records the decision and relay transition.
2. **Talking Point**:
   > *"In Entry Mode, thresholds are stricter ($\tau=0.65, \delta=0.10$) and require liveness verification. The simulated turnstile actuates an unlock pulse with automatic re-locking. In accordance with safety principles, the physical exit is never governed by software."*

---

### Scene 6: Presentation Attack Defense (Spoof Block) (3:30 – 4:00)
1. **Action**:
   - Hold up a printed photo or smartphone screen display of an enrolled user in front of the camera.
2. **What Happens**:
   - The decision panel changes to **Denied** with a reason such as `Liveness check failed` or `Score below cutoff threshold`.
   - The **Simulated turnstile** remains locked and reads `Gate held`.
   - A security audit event is broadcast and recorded in the **Activity** log (`/events`).
3. **Talking Point**:
   > *"Passive texture reflection analysis detects spoof attempts and blocks admission. Note that for unattended security installations, dedicated near-infrared hardware is recommended."*

---

### Scene 7: Biometric Erasure & Clean Shutdown (4:00 – 4:30)
1. **Action**:
   - Go to **System** (`/settings`) $\rightarrow$ **Security** $\rightarrow$ **Danger zone**.
   - Click **Reset database** and confirm both warnings.
   - Notice all identities, embeddings, attendance records and event logs are permanently purged.
   - In terminal, execute `.\stop.bat` to terminate backend and frontend processes cleanly.
2. **Talking Point**:
   > *"In the spirit of India's DPDP Act erasure rights, administrators can permanently delete identities and associated embeddings on request, with safety confirmation required for complete resets."*

---

## Demonstration Checklist Summary
- **Launcher**: `run.bat` & `stop.bat` verified.
- **Backend Endpoints**: `/api/video?camera_id=`, `/api/cameras`, `/ws/events`, `/api/attendance/export.csv`, `/api/database/reset` operational on `127.0.0.1`.
- **Frontend Views**: Monitor, Activity, People, Attendance, System verified offline.
- **Navigation Labels**: Monitor (`/live`), Activity (`/events`), People (`/people`), Attendance (`/attendance`), System (`/settings`).
