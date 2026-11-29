# ARCHITECTURE

## 1. Pipeline
```mermaid
flowchart LR
  A[Camera] --> B[Detect + track]
  B --> C[Quality gate]
  C --> D[Liveness]
  D --> E[Embed]
  E --> F[Match]
  F --> G[Decision]
  G --> H[Actions: log, door, UI]
```
Colors in the design diagram: ML models (detect, embed, match), rules and
security gates (quality, liveness, decision), input/output (camera, actions).

## 2. Modules and interfaces
All in `frs/core` unless noted. Embeddings are `float32[512]`, L2-normalised.

| Module | Interface | Notes |
|---|---|---|
| `detect.py` | `detect(frame_bgr) -> list[Face]` | `Face` = bbox, 5 landmarks (5x2), score. SCRFD via InsightFace |
| `tracker.py` | `Tracker.update(faces) -> list[Track]` | Simple IoU tracker with track ids |
| `quality.py` | `assess(frame, face) -> QualityReport` | size, yaw/pitch, blur (variance of Laplacian), overall pass/fail + hint |
| `liveness.py` | `PassiveLiveness.score(frame, face) -> float`; `ActiveChallenge` state machine | Active: blink via eye aspect ratio, head turn via yaw from landmarks |
| `embed.py` | `embed(frame, face) -> ndarray[512]` | Align with 5-point similarity transform to 112x112 |
| `match.py` | `Gallery.add/remove/search(emb) -> (person_id, score, margin)` | Matrix dot product; keep all embeddings per person, score = max or mean of top-m |
| `decision.py` | `decide(track, mode, config) -> Decision` | Thresholds and k-of-n voting |
| `service/db.py` | SQLite access | See data model |
| `service/attendance.py` | mark-once logic with cooldown | |
| `service/door.py` | `open_door(seconds)` | Simulated state shown in the UI, or serial relay later |
| `service/runner.py` | camera manager and per-camera worker threads | Owns capture, tracking and decisions for every configured camera |
| `service/api.py` | FastAPI app: REST, WebSocket, MJPEG | See section 10 |
| `web/` | React + Vite + TypeScript frontend | Separate app; talks to the API only |

## 3. Per-track state machine
`NEW -> GATING -> LIVENESS -> MATCHING -> DECIDED -> COOLDOWN`
- GATING: wait for frames that pass the quality gate.
- LIVENESS: passive score above threshold; in entry mode also complete the active challenge within a timeout.
- MATCHING: embed once per N frames per track; collect up to n results.
- DECIDED: accept if at least k of n agree on the same person, best score >= tau, and (best - second best) >= delta.
- COOLDOWN: ignore the same track or person for `cooldown_s` seconds.

## 4. Configuration (`config.yaml`)
| Parameter | Meaning | Value source |
|---|---|---|
| `min_face_px` | smallest allowed face width | tune in E3 |
| `max_yaw_deg`, `max_pitch_deg` | pose limits | tune in E3 |
| `blur_min` | minimum sharpness | tune in E3 |
| `k`, `n` | voting (k of last n frames) | tune in E4 |
| `tau_attendance` | cosine threshold, attendance | calibrate (E2) |
| `tau_entry` | cosine threshold, entry | calibrate (E2) |
| `margin_delta` | best minus second-best gap | calibrate (E2) |
| `liveness_threshold` | passive score cutoff | calibrate (E5) |
| `challenge_timeout_s` | time allowed for blink or turn | tune manually |
| `cooldown_s` | duplicate suppression | tune manually |
| `door_open_s` | simulated unlock duration | tune manually |
| `webhook.endpoint_url` | fixed outbound dispatch destination; empty disables dispatch | operator |
| `webhook.allowed_domains` | exact hosts dispatch may reach | operator |
| `evidence.enabled` | store a full camera frame per allow decision | operator (default off) |
| `evidence.retention_days` | days before evidence files are purged | operator |

Secrets are not stored in `config.yaml`. The admin password exists only as a
scrypt hash in SQLite, and the dispatch signing key is read from
`FRS_WEBHOOK_HMAC_SECRET`.

## 5. Data model (SQLite)
```
person(id, name, role, consent_at, active)
embedding(id, person_id, vector BLOB, quality, created_at)
event(id, ts, mode, person_id NULL, decision, score, margin, liveness, snapshot_path NULL)
attendance(person_id, date, first_in, last_seen, source)
audit(id, ts, actor, action)
```
Deleting a person removes their embeddings and any snapshots linked to them.

## 6. Entry-mode rules
- Evaluate the largest face only; log possible tailgating if another face is close.
- Unknown, uncertain or non-live faces are denied and logged.
- The simulated door has an open timer. A real exit must never depend on this software.

## 7. Performance notes
- Run the detector every frame (or every 2nd frame); run the embedder per track only every N frames.
- Use ONNX Runtime with the CUDA provider if available, else CPU. Report both in E6.
- Resize frames before detection (for example 640 px wide) to keep latency low.

## 8. Directory layout
```
frs/
  core/     detect.py tracker.py quality.py liveness.py embed.py match.py decision.py
  service/  db.py attendance.py door.py runner.py api.py
  eval/     collect.py scores.py roc.py spoof_tests.py bench.py
  cli.py    config.py
src/        React + Vite + TypeScript frontend (pages, api, components, styles)
tests/
docs/
data/ models/ results/    (gitignored)
```

## 9. Privacy by design
Store embeddings, not photos. Encrypt the database. Keep everything local.

Attendance evidence is the one exception, and it is off by default. When
`evidence.enabled` is true, each allow decision writes one **full camera frame**
to `data/evidence/<date>/`. A full frame shows everyone in view, including
bystanders who have not consented, so the feature is opt-in, files are deleted
after `evidence.retention_days` (purged on startup), and they are served only to
an authenticated admin through `GET /api/evidence/{event_id}`. There is no
public or static route to the evidence directory. Before enabling it, record the
lawful basis and tell people in view that they may be recorded.
Provide delete-person and a consent record. See `PRIVACY_AND_CONSENT.md`.

## 10. Backend API and web UI

The UI is a separate app in `src/` at the repository root (React, Vite,
TypeScript). It never imports Python code and never touches the database. It
only calls the backend API.

```mermaid
flowchart LR
  subgraph Browser
    UI[React web UI]
  end
  subgraph Backend process
    API[FastAPI: REST, WebSocket, MJPEG]
    RUN[Runner: one worker per camera]
    DB[(SQLite)]
  end
  UI -- REST --> API
  UI -- live events --> API
  UI -- video stream --> API
  API --> DB
  RUN --> DB
  RUN -- events --> API
```

### Process model
- One backend process. `Runner` manages a `CameraWorker` thread per configured
  camera. Each worker owns its capture handle, tracker, liveness engine and
  decision engine, and runs the pipeline for its own frames.
- Detector, embedder, gallery, database, attendance and the simulated door are
  shared. ONNX inference is serialized with a re-entrant lock so concurrent
  cameras cannot corrupt model state; per-camera FPS drops when cameras share
  the GPU/CPU.
- Only the camera marked `entry: true` may release the turnstile. Every camera
  contributes attendance and events; attendance is deduplicated globally with
  a unique `(person_id, date)` row.
- Decisions, liveness prompts, enrollment progress and door state go to an
  in-memory queue, which the API forwards to WebSocket clients.
- Annotated frames (boxes, names) are served per camera as MJPEG streams.
- Why the backend owns the cameras: lower latency, raw frames never leave the
  machine, and no video upload from the browser. Browser-side capture can be
  added later.

### Routes
| Route | Purpose |
|---|---|
| `POST /api/auth/login` | admin login, returns a token |
| `GET /api/health` | liveness probe, no auth |
| `GET /api/people`, `POST /api/people` | list people; create with consent |
| `PATCH /api/people/{id}`, `DELETE /api/people/{id}` | disable; delete person and data |
| `POST /api/enroll/{id}/start`, `POST /api/enroll/{id}/cancel` | guided enrollment (progress and prompts arrive over the WebSocket) |
| `GET /api/attendance?date=`, `GET /api/attendance/export.csv` | table and CSV, including source camera |
| `GET /api/events?mode=&decision=&camera_id=&from=&to=` | event log with camera labels and `evidence_url` when a frame exists |
| `GET /api/evidence/{event_id}` | stored full camera frame for one event, authenticated, `no-store` |
| `GET /api/mode`, `PUT /api/mode` | attendance or entry |
| `GET /api/config` | read-only thresholds |
| `GET /api/cameras` | configured cameras with live status |
| `GET /api/cameras/{id}/status` | one camera's status |
| `POST /api/cameras/{id}/toggle` | start or stop one camera |
| `GET /api/video?camera_id=` | MJPEG annotated stream per camera |
| `POST /api/door/unlock` | manual simulated unlock, authenticated and audited |
| `POST /api/share/dispatch` | queue an attendance summary to the configured partner endpoint, authenticated |
| `POST /api/webhook` | authenticated inbound webhook sink; only field names are logged |
| `GET /api/external/verification/{id}` | identity, latest attendance and photo, authenticated |
| `WS /ws/events?token=` | live messages; the session token is required |

Every route except `/api/health`, `/api/auth/*`, `GET /api/camera/status` and
`GET /api/video` requires an admin Bearer token. The two camera reads stay open
because the browser renders them through `<img>`/polling and cannot attach the
header; they expose only camera liveness, never identity or attendance data.

WebSocket messages (JSON):
```
{"type":"decision","ts":"...","mode":"entry","person":"Name or null","decision":"allow|deny|unknown","score":0.0,"margin":0.0,"liveness":0.0}
{"type":"prompt","text":"Turn your head left"}
{"type":"enroll_progress","captured":3,"needed":5,"hint":"..."}
{"type":"door","state":"open|closed"}
```

### Security
- Bind to `127.0.0.1` by default. Admin token required on every route except
  `/api/health`, authentication setup/login, `GET /api/camera/status` and the
  local MJPEG stream (a browser `<img>` cannot send the bearer header).
- The WebSocket handshake cannot carry an Authorization header either, so the
  token travels as `?token=`. A missing or expired token is refused before the
  socket is accepted (HTTP 403 / close code 1008).
- Outbound dispatch never accepts a caller-supplied URL. The destination is
  fixed in `config.yaml` (`webhook.endpoint_url`), must match an entry in
  `webhook.allowed_domains` exactly, and the endpoint returns `503` while it is
  unset. Payloads are signed with `FRS_WEBHOOK_HMAC_SECRET`; callers cannot
  attach their own image.
- CORS allows only the dev UI origin (for example `http://localhost:5173`).
  The MJPEG response no longer sends a wildcard `Access-Control-Allow-Origin`.
- Store the admin password hashed in SQLite; never in `config.yaml`. Keep
  tokens, passwords and webhook payload values out of logs.
- Do not expose the API to a network until auth, HTTPS and rate limiting are in place.

### Web UI pages
| Page | Route | Content |
|---|---|---|
| Monitor | `/live` | simultaneous camera wall with per-camera power and status, attendance/entry mode, decision panel, simulated turnstile, recent events |
| Activity | `/events` | searchable decision log with mode and camera filters, score/margin/liveness detail |
| People | `/people` | directory filters, add person with consent timestamp, guided camera or upload enrollment with camera selection, disable/delete |
| Attendance | `/attendance` | date/search/status filters, source camera, presence and punctuality metrics, hourly and seven-day charts, CSV export |
| System | `/settings` | operating mode, editable thresholds, per-camera management, local data summary, security controls, danger zone |

The visual system is documented in `docs/DESIGN_SYSTEM.md`: Signal palette,
Archivo and IBM Plex Mono self-hosted fonts, plain CSS, and a routed shell.

### Dev setup
- Backend: `uvicorn frs.service.api:app --reload --port 8000` (interactive API docs at `/docs`).
- Frontend: `npm install && npm run dev` from the repository root (Vite dev server, default port 5173).
- Use a current LTS Node.js.
