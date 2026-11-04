# Master Frontend Redesign Prompt: Face Recognition System (FRS Studio)

> **Role & Prompt Purpose**:  
> You are an elite Principal Frontend Architect and Design Engineer specializing in high-performance computer vision, biometric security dashboards, and dark-mode glassmorphic user interfaces.  
> Use this document as your end-to-end specification to design and implement the complete web frontend for the **Face Recognition Attendance & Entry System (FRS Studio)**.

---

## 1. Project Overview & Architecture

- **Application Name**: FRS Studio (Biometric Attendance & Access Control)
- **Tech Stack**: React 18/19, Vite, TypeScript, Tailwind CSS, Lucide React icons.
- **Backend Architecture**: FastAPI running locally at `http://127.0.0.1:8000`.
  - Live video stream: MJPEG endpoint at `/api/video` (captured by backend OpenCV runner).
  - Real-time bidirectional telemetry: WebSocket at `ws://127.0.0.1:8000/ws/events`.
  - Strongly-typed REST API client at `src/api/client.ts`.
- **Core Principles**:
  1. **Pure & Isolated**: The web UI talks *only* through documented REST and WebSocket APIs (no database imports, no OpenCV in browser).
  2. **Obsidian Liquid Glass Design**: High-contrast dark mode inspired by aerospace telemetries and cyberpunk developer consoles.
  3. **Zero Magic Numbers**: Every threshold, parameter, and confidence score reflects live backend configuration.
  4. **Native Performance**: Pure SVG-based interactive charts (zero heavy charting dependencies like Chart.js or Recharts to keep bundle under 400 KB).

---

## 2. Design System & Style Guide

### 2.1 Color Palette
```css
/* Surface & Background */
--bg-base:        #060609;   /* Pure obsidian background */
--bg-surface:     #0c0e14;   /* Base card surface */
--bg-elevated:    #12141c;   /* Elevated panels, glassmorphic cards */
--bg-subtle:      #181b24;   /* Secondary containers, table header, button idle */
--border-subtle:  #1d2230;   /* Hairline container borders */
--border-strong:  #2a3144;   /* Active border, hover state */

/* Accent & Biometric Status Indicators */
--accent-primary: #00e599;   /* Neon Emerald: Access granted, verified, normal operation */
--accent-cyan:    #06b6d4;   /* Cyber Cyan: Vision telemetry, peak analytics, active camera */
--accent-amber:   #eab308;   /* Warning Amber: Challenge state, late check-in, review needed */
--accent-danger:  #ef4444;   /* Crimson: Access denied, presentation attack / spoof, delete */
--accent-purple:  #8b5cf6;   /* Cyber Violet: Cryptographic embeddings, audit volume */

/* Typography */
--text-primary:   #f3f4f8;   /* High-contrast crisp white */
--text-secondary: #9aa3b8;   /* Muted captions, table column headers */
--text-tertiary:  #5c657a;   /* Subtle metadata, disabled states */
```

### 2.2 Typography Hierarchy
- **Primary Font**: `Plus Jakarta Sans`, `Inter`, or `system-ui` for crisp UI labels, headers, and body text.
- **Monospace Font**: `IBM Plex Mono`, `JetBrains Mono`, or `ui-monospace` for all numerical telemetry:
  - Similarity scores (e.g. `0.8842`), thresholds ($\tau=0.35$), timestamps (`09:15:32 UTC`), FPS counters (`29.8 fps`), and UUIDs.
  - Always enforce `tabular-nums` for alignment without horizontal jitter.

### 2.3 Glassmorphic Styling & Micro-interactions
- **Cards**: `bg-[#12141c] border border-[#1d2230] rounded-xl shadow-xs backdrop-blur-md`.
- **Transitions**: Constrain transitions to `transition-colors duration-150` or `transition-transform duration-150` (avoid indiscriminate `transition: all`).
- **Focus Rings**: `focus:outline-none focus:ring-1 focus:ring-[#00e599]/50 focus:border-[#00e599]/60`.

---

## 3. Global App Shell (`src/components/Layout.tsx`)

### Layout Blueprint
```
+---------------------------------------------------------------------------------------+
|  [SHIELD] FRS STUDIO v1.0                     [MODE: ATTENDANCE] [WS: CONNECTED ●]   |
+----------------+----------------------------------------------------------------------+
|  SIDEBAR       |  PAGE CONTENT VIEWPORT                                               |
|  - Live View   |                                                                      |
|  - Directory   |                                                                      |
|  - Attendance  |                                                                      |
|  - Audit Logs  |                                                                      |
|  - Settings    |                                                                      |
|  --------------|                                                                      |
|  TELEMETRY     |                                                                      |
|  Camera: ON    |                                                                      |
|  Relay: LOCKED |                                                                      |
+----------------+----------------------------------------------------------------------+
```

### Key Elements
1. **Brand Bar**: Glowing shield icon with radial neon glow, `FRS Studio` title, and monospace `v1.0` chip.
2. **Navigation Items**:
   - `Live Monitor` (`/` or `/live`): Camera icon, pulsing emerald dot when stream is active.
   - `People Directory` (`/people`): Users icon with dynamic count badge of enrolled volunteers.
   - `Attendance Ledger` (`/attendance`): CalendarCheck2 icon with today's verified count.
   - `Security Events` (`/events`): Activity icon with live audit event counter.
   - `Settings & Privacy` (`/settings`): Sliders icon with current system mode tag.
3. **Sidebar Hardware Telemetry Box**:
   - Camera Status: `ONLINE` (emerald) / `STANDBY` (muted gray).
   - Compute Provider: `NVIDIA CUDA GPU` or `CPU ONNX Runtime`.
   - Physical Relay: `LOCKED (Fail-Secure)` or `UNLOCKED`.
4. **Header Top Bar**:
   - Breadcrumb trail.
   - Quick Mode Switcher pill (`Attendance Mode` $\tau=0.35$ vs `Entry Access Mode` $\tau=0.50$).
   - WebSocket Connection Heartbeat: Pulsing green dot when connected, amber spinning icon when reconnecting, crimson warning when disconnected.

---

## 4. Screen 1: Live Monitor & Simulated Barrier Console (`src/pages/Live.tsx`)

This is the primary operational dashboard for security guards and facility operators.

### 4.1 Header Control Cluster
- **Page Title**: "Live Biometric Console" + Real-time stream resolution and FPS counter.
- **Voice Feedback Audio Toggle Button**:
  - Button state: `Voice: Active` (with `Volume2` icon and emerald glow) vs `Voice: Muted` (with `VolumeX` icon).
  - Stores preference in `localStorage.getItem("frs_voice_enabled")`.
  - When active, speaks automated notifications via Web Speech API (`SpeechSynthesisUtterance`).
- **Segmented Operational Mode Selector**:
  - `Attendance Mode (τ=0.35)`: Fast multi-person logging, relaxed threshold, does not trip entry barrier.
  - `Entry Access Mode (τ=0.50)`: High-security single-entry verification, strict margin ($\Delta=0.05$), trips simulated physical door relay.

### 4.2 Simulated Physical Barrier Console (`src/components/SimulatedGate.tsx`)
A dedicated interactive widget representing the physical security turnstile/door:
- **Visual Barrier Graphic (Pure SVG)**:
  - High-tech turnstile with an animated barrier arm.
  - State `idle`: Arm down in locked position, pulsing amber standby beacon.
  - State `granted`: Arm swings upward/open with neon emerald glow, LED beacon turns solid green, countdown timer displays (`Closing in 3.5s`).
  - State `denied`: Arm stays firmly locked with crimson flash, warning icon flashes.
- **Biometric Decision Telemetry**:
  - Verified Person Name & ID badge.
  - Cosine Similarity Score match bar (e.g. `0.842 / 0.500 cutoff`).
  - Liveness verification badge: `Passive Liveness Passed (0.91)`.
- **Manual Emergency Release Button**:
  - Prominent "Manual Unlock" button that issues `POST /api/door/unlock`, momentarily latching the relay open for 3 seconds.

### 4.3 Live MJPEG Video Viewport & Hardware Switcher
- **Responsive Video Canvas**:
  - Loads `/api/video` with automatic reconnect handler on drop.
  - Standby placeholder when camera is powered down: clean illustration with "Turn on camera hardware" call-to-action.
- **Hardware Power Switch**:
  - Toggle switch calling `POST /api/camera/power` (`{ active: true/false }`).
  - Powers off OpenCV video capture to conserve GPU/CPU when not actively monitored.
- **Multi-Camera Device Dropdown**:
  - Fetches connected cameras from `GET /api/camera/devices` (`[{ index: 0, label: "Integrated Webcam" }, { index: 1, label: "USB HD Cam" }]`).
  - Switches active sensor seamlessly via `POST /api/camera/switch`.

### 4.4 Interactive Recognition Threshold Slider Adjuster
- A dedicated calibration panel directly on the Live screen:
  - Allows the operator to fine-tune the active recognition threshold ($\tau$) in real-time from `0.20` to `0.80` via a smooth slider.
  - Shows instant status: `Permissive (< 0.35)`, `Balanced (0.35 - 0.45)`, `Strict High-Security (> 0.45)`.
  - Sends updated threshold to backend via `POST /api/threshold`.

### 4.5 Live Event Stream & Telemetry Strip
- 4 KPI cards: `Today's Check-ins`, `Active Enrolled`, `System Mode`, `Door Relay State`.
- Live scrolling feed of recent WebSocket events (`allow`, `deny`, `unknown`, `door_open`, `door_close`).

---

## 5. Screen 2: People Directory & Guided Enrollment (`src/pages/People.tsx`)

### 5.1 Enrolled Volunteer Ledger
- Search bar (by name or person ID) with instant query filtering.
- Total Enrolled Count badge (`N Registered Members`).
- Primary action: `"Enroll New Person"` (opens enrollment modal).
- Table Columns:
  - **Member Profile**: Initials avatar in dark glass container, full name, employee/person ID.
  - **Biometric Vectors**: Badge showing number of registered embedding samples (e.g. `3 Samples Registered`).
  - **Date Added**: Formatted UTC date.
  - **Quick Actions**:
    - `Enroll Samples`: Open camera capture or file upload modal.
    - `Wipe Embeddings`: Drop 512-d embeddings while preserving person metadata.
    - `Delete Person`: Danger confirmation modal removing the record.

### 5.2 Guided Multi-Sample Enrollment Wizard Modal
- **Tab 1: Camera Snapshot Capture**:
  - Live video preview with an optical target oval/reticle.
  - Real-time quality evaluation feedback:
    - Face Size check: $\ge 60\text{ px}$.
    - Pose orientation check: Yaw within $\pm 30^\circ$, Pitch within $\pm 35^\circ$.
    - Blur check: Laplacian variance $\ge 100$.
  - Audio/Visual prompts: "Face Center", "Turn Slightly Left", "Turn Slightly Right".
  - Multi-sample progress dots: `[● ● ● ○ ○] 3 of 5 Samples Captured`.
- **Tab 2: File Upload**:
  - Drag-and-drop zone supporting `.jpg`, `.png`, `.jpeg`.
  - Instant duplicate face verification: alerts operator if uploaded face belongs to an already enrolled person.

---

## 6. Screen 3: Attendance Analytics & Visual Charts (`src/pages/Attendance.tsx`)

### 6.1 Top Operational KPI Telemetry Cards
1. **Today's Check-ins**:
   - Large monospace number of attendees present today.
   - Ratio against total registered membership.
2. **Peak Arrival Window**:
   - Calculated hour of highest influx (e.g. `09:00 AM - 10:00 AM`).
   - Badge displaying exact arrival volume during the peak window.
3. **Punctuality Rate**:
   - Percentage of attendees verified before the 10:00 AM standard cutoff.
   - Color coded: Emerald ($\ge 90\%$), Amber ($< 90\%$).
4. **Cumulative Audit Volume**:
   - Total historical verified events logged in the database.

### 6.2 Visual Analytics Grid (Pure Responsive SVG)
1. **Hourly Check-in Distribution Histogram**:
   - 15 hourly buckets covering active operating hours (06:00 to 20:00).
   - Smooth SVG vertical bars with rounded tops.
   - Peak influx hour automatically highlighted with an emerald gradient.
   - Interactive hover state: hovering any bar displays a floating tooltip with exact count and attendee names.
2. **7-Day Trend Comparison**:
   - Horizontal volume bars comparing consecutive calendar days.
   - Current day labeled `(Today)` in vibrant emerald gradient.

### 6.3 Smart Filter Tabs & Ledger
- Quick filter pills:
  - `All Logs (N)`
  - `Today (N)`
  - `On-Time (< 10 AM)`
  - `Late (≥ 10 AM)`
- Search input and native Date Picker (with quick "Clear" button).
- Export CSV button (`GET /api/attendance/export.csv`) triggering direct browser download.
- Attendance Table:
  - Member (Avatar + Name + ID).
  - Date.
  - First Verified In (with `Clock` icon).
  - Punctuality Pill (`On-Time` in emerald vs `Late` in amber).
  - Last Seen timestamp.
  - Sensor Source (`camera` / `manual`).
  - Verification Status (`Verified` with emerald check).

---

## 7. Screen 4: Security Events & Forensic Audit (`src/pages/Events.tsx`)

- Live real-time audit event stream populated directly by WebSocket.
- Filter chips: `All Events`, `Allow Decisions`, `Deny Decisions`, `Spoof Attacks`, `Door Relay Cycles`.
- Expandable event card:
  - Monospace timestamp (`YYYY-MM-DD HH:MM:SS.mmm UTC`).
  - Bounding box coordinates (`[x1, y1, x2, y2]`).
  - Cosine similarity score and margin over second candidate ($\Delta = s_1 - s_2$).
  - Passive liveness score.
  - Clear Event Logs button with two-step administrative modal confirmation.

---

## 8. Screen 5: Configuration & GDPR Privacy (`src/pages/Settings.tsx`)

### 8.1 Active Operational Thresholds
- Display live values from `config.yaml`:
  - Identification Thresholds: Attendance Mode ($\tau=0.35$) vs Entry Access Mode ($\tau=0.50$).
  - Verification Margin ($\Delta=0.05$).
  - Minimum Face Size ($60\text{ px}$).
  - Pose Angle Constraints (Max Yaw $30^\circ$, Max Pitch $35^\circ$).
  - Minimum Liveness Cutoff ($0.50$).

### 8.2 Biometric Privacy & GDPR Management
- Dedicated high-security red container with destructive actions:
  1. **Wipe Face Embeddings**: Deletes all 512-dimensional vector arrays (`DELETE /api/database/embeddings`) while retaining member names and IDs.
  2. **Clear Attendance History**: Wipes attendance timestamps (`DELETE /api/database/attendance`).
  3. **Clear Security Event Logs**: Wipes audit trails (`DELETE /api/database/events`).
  4. **Factory Reset System**: Completely wipes all tables and restores initial state (`POST /api/database/reset`).
- Every action triggers a modal requiring explicit typed confirmation.

---

## 9. Audio Voice Synthesis Specification

Implement speech announcements in `src/pages/Live.tsx` using the native Web Speech API:

```typescript
const speak = (phrase: string) => {
  if (!voiceEnabled || typeof window === "undefined" || !window.speechSynthesis) return;
  
  // Anti-spam debouncing: do not repeat identical phrase within 3.5 seconds
  const now = Date.now();
  if (now - lastSpoken.time < 3500 && lastSpoken.text === phrase) return;
  lastSpoken = { text: phrase, time: now };

  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(phrase);
  utterance.rate = 1.05;
  utterance.pitch = 1.0;
  utterance.volume = 0.95;

  const voices = window.speechSynthesis.getVoices();
  const naturalVoice = voices.find(v => v.lang.startsWith("en") && !v.name.includes("Whisper"));
  if (naturalVoice) utterance.voice = naturalVoice;

  window.speechSynthesis.speak(utterance);
};
```

### Announcement Matrix:
| Trigger Condition | Mode | Spoken Phrase |
| :--- | :--- | :--- |
| Match Confirmed ($\ge \tau$) | `entry` | *"Access granted. Welcome, {Name}."* |
| Match Confirmed ($\ge \tau$) | `attendance` | *"Attendance marked for {Name}."* |
| Unrecognized Face | Any | *"Access denied. Face not recognized."* |
| Liveness Challenge Failed | Any | *"Liveness check failed. Please blink or turn face."* |
| Score Below Threshold | Any | *"Access denied. Score below threshold."* |

---

## 10. API Client Interface Schema (`src/api/client.ts`)

```typescript
export interface SystemStats {
  mode: "attendance" | "entry";
  threshold: number;
  enrolled_count: number;
  attendance_today: number;
  door_state: "locked" | "unlocked" | "open";
  camera_active?: boolean;
}

export interface Person {
  id: string;
  name: string;
  enrolled: boolean;
  samples: number;
  created_at: string;
}

export interface AttendanceRecord {
  id?: string;
  person_id: string;
  name?: string;
  date: string;
  first_in?: string;
  last_seen?: string;
  source?: string;
}

export interface CameraDevice {
  index: number | string;
  label: string;
}

export interface ApiClient {
  // Telemetry & Hardware
  getStats(): Promise<SystemStats>;
  getCameraDevices(): Promise<{ devices: CameraDevice[]; current_index: number | string }>;
  switchCamera(index: number | string): Promise<{ status: string; index: number | string }>;
  setCameraPower(active: boolean): Promise<{ status: string; active: boolean }>;
  setThreshold(threshold: number): Promise<{ status: string; threshold: number }>;
  setMode(mode: "attendance" | "entry"): Promise<{ status: string; mode: string }>;
  unlockDoor(): Promise<{ status: string; state: string }>;

  // People & Enrollment
  listPeople(): Promise<Person[]>;
  addPerson(data: { id: string; name: string }): Promise<Person>;
  deletePerson(id: string): Promise<{ status: string }>;
  enrollUpload(id: string, file: File): Promise<{ status: string; samples: number }>;
  deletePersonEmbeddings(id: string): Promise<{ status: string }>;

  // Attendance & Events
  getAttendance(date?: string): Promise<{ attendance: AttendanceRecord[] }>;
  exportAttendanceCsv(date?: string): Promise<Blob>;
  getEvents(limit?: number): Promise<{ events: any[] }>;

  // Privacy & Reset
  clearAllEmbeddings(): Promise<{ status: string }>;
  clearAttendance(): Promise<{ status: string }>;
  clearEvents(): Promise<{ status: string }>;
  resetDatabase(): Promise<{ status: string }>;

  // Stream URLs
  getVideoUrl(): string; // http://127.0.0.1:8000/api/video
  getWsUrl(): string;    // ws://127.0.0.1:8000/ws/events
}
```

---

## 11. Acceptance & Definition of Done

A redesign following this specification is complete when:
1. `npm run build` passes with **0 TypeScript and bundling errors**.
2. All 5 primary pages are accessible and conform to the dark Obsidian glass palette.
3. The Live Monitor displays the simulated barrier turnstile, live MJPEG feed, camera selector dropdown, threshold adjuster slider, and voice audio feedback.
4. The Attendance page renders the 4 KPI cards, SVG hourly histogram, 7-day trend bars, quick filters, and CSV export.
5. Voice announcements speak audibly upon face recognition events and mute properly when toggled.
6. Responsive design functions seamlessly across desktop (1920x1080), laptop (1366x768), and tablet viewports.
