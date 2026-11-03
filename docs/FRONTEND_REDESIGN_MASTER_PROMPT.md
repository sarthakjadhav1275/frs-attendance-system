# Master Frontend Redesign Prompt: Face Recognition System (FRS Studio)

Use this complete prompt to redesign the entire FRS frontend. It covers every screen, modal, button, interaction state, and API integration with zero ambiguities.

---

## System Overview & Tech Stack
- **Framework**: React 18, Vite 5, TypeScript, Tailwind CSS, Lucide React icons.
- **Backend Architecture**: FastAPI backend running at `http://127.0.0.1:8000`, providing REST endpoints, an MJPEG live camera stream at `/api/video`, and a bidirectional WebSocket stream at `/ws/events`.
- **Primary Design Aesthetic**: **Obsidian Liquid Glass (Onyx UI Standard + Make Interfaces Feel Better)**
  - **Background**: Deep Obsidian `#060609` with secondary surfaces at `#0A0A10` and `#0F0F18`.
  - **Cards & Surfaces**: Frosted glass (`backdrop-blur-md bg-white/[0.03] border border-white/[0.08] rounded-2xl`).
  - **Typography**: Plus Jakarta Sans for UI headers/body; JetBrains Mono (`font-mono`) with `tabular-nums` for timestamps, confidence scores, and FPS counters.
  - **Accents**: Emerald Green (`#10B981`) for verified access, Cyber Violet (`#6A5CFF`) for active processing, Amber (`#F59E0B`) for warnings/challenges, Crimson (`#EF4444`) for spoof denials.
  - **Micro-Interactions**: Smooth 150ms transform/color transitions (never `transition: all`), optical alignments, concentric border radii ($R_{\text{outer}} = R_{\text{inner}} + \text{padding}$).

---

## 1. Global Shell & Navigation Layout (`src/components/Layout.tsx`)

### Visual Structure
- **Sidebar (Fixed Left, 260px)**:
  - **Brand Header**:
    - App Icon: Shield with camera iris icon in vibrant violet gradient box.
    - Title: "FRS Studio" with a micro version pill `v1.0` in monospace.
    - Subtitle: "Biometric Attendance & Access".
  - **Navigation Links**:
    1. **Live Dashboard** (`/live`): Camera icon, live pulsing red indicator when camera is active.
    2. **People & Directory** (`/people`): Users icon with dynamic enrolled count pill.
    3. **Attendance Records** (`/attendance`): CalendarCheck2 icon.
    4. **Audit Logs & Events** (`/events`): Activity icon with real-time event counter.
    5. **System Settings** (`/settings`): Sliders icon with current mode tag (`ENTRY` or `ATTENDANCE`).
  - **Sidebar Footer**:
    - **Telemetry Card**: Live camera resolution (`640x480`), active provider (`CPU / GPU`), and door status (`LOCKED / UNLOCKED`).
    - **User Card & Logout Button**: Administrator name, role badge, and a distinct logout button with confirmation.
- **Top Header Bar**:
  - Breadcrumbs & dynamic page title.
  - **Live Operational Mode Badge**: Clickable pill switching between `Attendance Mode` and `Entry Access Mode`.
  - **WebSocket Connection State**: Real-time indicator (`Connected` with emerald pulse, `Reconnecting` with amber pulse, `Offline` with red badge).

---

## 2. Authentication & Login Window (`src/pages/Login.tsx`)

### Layout & Components
- **Container**: Centered floating glassmorphic card on an obsidian grid background.
- **Header**: Biometric Shield logo with radial violet ambient glow, title "Authenticate Terminal", subtitle "Enter administrative credentials to access local vision controls."
- **Form Controls**:
  - **Username Field**: Text input with user icon, auto-focused, dark surface (`bg-black/40 border-white/10`).
  - **Password Field**: Password input with lock icon, eye toggle to reveal/hide password.
  - **Remember Terminal Toggle**: Checkbox for persistent local storage session.
  - **Submit Button**: Full-width gradient button ("Sign In to Station"), showing a spinner during API call.
- **Error Banner**: Shake animation on invalid credentials with clear descriptive error message.

---

## 3. Screen 1: Live Video & Real-Time Monitoring (`src/pages/Live.tsx`)

### Left/Center Viewport: Live Camera Feed (65% width)
- **Viewport Frame**:
  - Header overlay: Camera name ("ENTRANCE 01"), stream FPS counter, and resolution badge.
  - **MJPEG Video Canvas**: Responsive `16:9` or `4:3` container displaying `/api/video` with automatic fallback reconnection on error.
  - **Biometric Target Reticle Overlay**:
    - Dynamic corner brackets (`border-emerald-400 border-2 w-4 h-4`) framing detected faces.
    - Floating identification pill: Name, confidence score (e.g., `98.4%`), and status badge (`VERIFIED`, `UNKNOWN`, `SPOOF`).
    - Sub-label: Passive liveness score and pose angles (`Yaw: -4°, Pitch: 12°`).
  - **Bottom Floating Action Bar**:
    - Quick Snapshot Button: Captures current frame to download.
    - Mode Switch Toggle: One-click switch between `Attendance Mode` ($\tau=0.35$) and `Entry Access Mode` ($\tau=0.45$).
    - Manual Door Trigger: Emerald button ("Manual Unlock") that sends `POST /api/door/unlock`.

### Right Sidebar: Telemetry & Real-Time Events (35% width)
- **Door Relay Status Widget**:
  - Visual lock state: Large animated padlock (Red locked icon vs. glowing Green open icon).
  - Status text: `DOOR LOCKED` or `DOOR UNLOCKED (Closing in 2.8s)`.
  - Relay health: Shows `Fail-Secure Circuit Active`.
- **Today's Metric Summary Cards**:
  - `Present Today`: Large tabular counter (e.g. `42`) with daily target progress bar.
  - `Pass Rate`: Percentage (e.g. `99.2%`).
  - `Active Mode`: Badge showing threshold criteria.
- **Real-Time Live Event Stream**:
  - Scrollable feed connected to `WS /ws/events`.
  - Event Cards:
    - **Allow Event**: Green accent, user initials avatar, name, similarity score, exact timestamp (`17:02:14`).
    - **Deny / Unknown Event**: Amber accent, "Unrecognized Face", threshold difference.
    - **Spoof Block Event**: Crimson accent with warning icon, "Presentation Attack Blocked (Phone Replay / Photo)".

---

## 4. Screen 2: People Directory & Guided Enrollment (`src/pages/People.tsx`)

### Main View: Enrolled Directory
- **Action Toolbar**:
  - Search Input: Real-time filtering by name or ID.
  - Total Enrolled Pill: e.g., "12 Registered Volunteers".
  - **"Enroll New Person" Button**: Primary vibrant button with `UserPlus` icon opening the enrollment wizard.
- **People Table / Grid**:
  - Columns: Avatar Initials, Full Name, ID code, Role/Department, Samples Enrolled (e.g. `5 / 5 Samples`), Date Added, Actions.
  - **Action Buttons per Row**:
    - `Enroll / Add Samples`: Opens camera capture modal for this person.
    - `Wipe Embeddings`: Drops face vectors for this person while preserving ID.
    - `Delete Person`: Danger trash icon triggering delete confirmation modal (`DELETE /api/people/{id}`).

### Modal 1: Create Person Profile
- Form inputs: Person ID (auto-formatted slug), Full Name, Department/Role.
- Buttons: "Cancel" and "Save & Proceed to Face Capture".

### Modal 2: Guided Face Enrollment Wizard
- **Live Camera Capture Preview**: Displays live feed from webcam.
- **Quality Feedback HUD**:
  - Face Position Reticle: Circular or oval target guide.
  - Pose Check Indicators: Yaw angle tag, Pitch angle tag, and Blur warning ("Hold Still", "Turn Slightly Left", "Face Camera").
- **Multi-Sample Progress Counter**:
  - Visual progress dots: `[● ● ● ○ ○] 3 of 5 Samples Captured`.
  - Thumbnails row showing snapshots already acquired.
- **Capture Controls**:
  - `Capture Sample` Button: Snaps current frame, verifies quality via backend, appends sample.
  - `Upload Image File` Alternative Tab: Allows drag-and-dropping photo files.
  - `Save & Complete Enrollment` Button: Sends samples to backend and updates gallery.

---

## 5. Screen 3: Attendance History & Reporting (`src/pages/Attendance.tsx`)

### Filter Toolbar & Summary
- **Date Filter**: Date picker defaulting to Today, with "Yesterday", "Last 7 Days" quick chips.
- **Search Bar**: Quick lookup by person name or ID.
- **CSV Export Button**: Prominent download button triggering `GET /api/attendance/export.csv`.
- **Top Summary Cards**: Total Check-ins, Unique Attendees, First Arrival Time, Peak Arrival Window.

### Attendance Data Table
- Columns:
  - Employee: Avatar, Name, and Employee ID.
  - Date & Time: Tabular UTC & Local time.
  - Mode: Badge showing whether check-in occurred under `Attendance` or `Entry` mode.
  - Confidence Score: Cosine similarity score bar (e.g. `0.88` with visual progress fill).
  - Status: Green `Verified Present` badge.
- **Empty State**: Friendly illustration when no records match selected date.

---

## 6. Screen 4: Security & Audit Event Logs (`src/pages/Events.tsx`)

### Controls & Metrics
- **Filter Tabs**: `All Events`, `Allow Decisions`, `Deny Decisions`, `Spoof Attacks`, `Door State Changes`.
- **Search & Auto-Scroll**: Filter by keyword and toggle for pinning to latest live event.
- **Clear Logs Button**: Administrative action with modal confirmation.

### Audit Feed Items
- Timestamp in monospace font.
- Event Type Badge with color coding.
- Details Drawer (Expandable):
  - Shows full JSON telemetry: track ID, bounding box coordinates, similarity score, decision margin, and liveness score.

---

## 7. Screen 5: Configuration & Database Privacy (`src/pages/Settings.tsx`)

### Section 1: System Operation Mode
- Radio cards allowing administrator to switch between:
  - **Attendance Mode**: Relaxed threshold ($\tau=0.35$), designed for fast throughput.
  - **Entry Access Mode**: Strict threshold ($\tau=0.45$), margin rule ($\Delta=0.05$), active door relay trigger.

### Section 2: Calibration & Algorithm Thresholds (Read-Only/Configurable)
- Grid cards showing active configuration loaded from `config.yaml`:
  - Face Resolution minimum ($60\text{ px}$).
  - Pose limits (Max Yaw $30^\circ$, Max Pitch $35^\circ$).
  - Blur threshold (Laplacian variance $> 100$).
  - Liveness passive threshold ($0.50$) & challenge timeout ($5\text{s}$).

### Section 3: Database & Biometric Privacy Management (GDPR Compliance)
- Red-tinted security administration container:
  - **"Clear All Face Embeddings"**: Deletes all 512-d biometric vectors across the database while keeping person profiles intact (`DELETE /api/database/embeddings`).
  - **"Clear Attendance History"**: Wipes attendance logs (`DELETE /api/database/attendance`).
  - **"Clear Security Event Logs"**: Wipes event audit stream (`DELETE /api/database/events`).
  - **"Factory Reset System"**: Complete reset wiping people, embeddings, attendance, and logs (`POST /api/database/reset`).
- **Confirmation Modals**: Every destructive button must open a modal requiring explicit confirmation ("This action is permanent and cannot be undone.").

---

## 8. API Client Integration Schema (`src/api/client.ts`)
Ensure every component calls the strongly-typed API client:
- `api.getStats()` $\rightarrow$ `GET /api/stats`
- `api.listPeople()` $\rightarrow$ `GET /api/people`
- `api.addPerson(data)` $\rightarrow$ `POST /api/people`
- `api.deletePerson(id)` $\rightarrow$ `DELETE /api/people/{id}`
- `api.enrollUpload(id, file)` $\rightarrow$ `POST /api/people/{id}/enroll`
- `api.deletePersonEmbeddings(id)` $\rightarrow$ `DELETE /api/people/{id}/embeddings`
- `api.getAttendance(date)` $\rightarrow$ `GET /api/attendance`
- `api.getEvents(limit)` $\rightarrow$ `GET /api/events`
- `api.setMode(mode)` $\rightarrow$ `POST /api/mode`
- `api.unlockDoor()` $\rightarrow$ `POST /api/door/unlock`
- `api.clearAllEmbeddings()` $\rightarrow$ `DELETE /api/database/embeddings`
- `api.clearAttendanceHistory()` $\rightarrow$ `DELETE /api/database/attendance`
- `api.clearEventLogs()` $\rightarrow$ `DELETE /api/database/events`
- `api.resetDatabase()` $\rightarrow$ `POST /api/database/reset`
- `api.getVideoUrl()` $\rightarrow$ `/api/video` (MJPEG)
- `api.getWsUrl()` $\rightarrow$ `/ws/events` (WebSocket)

