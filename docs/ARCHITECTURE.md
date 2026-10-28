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
| `service/runner.py` | background thread running the pipeline | Owns the camera, writes decisions, publishes events |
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
web/        separate React + Vite + TypeScript frontend (src/pages, src/api, src/components)
tests/
docs/
data/ models/ results/    (gitignored)
```

## 9. Privacy by design
Store embeddings, not photos. Encrypt the database. Keep everything local.
Provide delete-person and a consent record. See `PRIVACY_AND_CONSENT.md`.

## 10. Backend API and web UI

The UI is a separate app in `web/` (React, Vite, TypeScript). It never
imports Python code and never touches the database. It only calls the
backend API.

```mermaid
flowchart LR
  subgraph Browser
    UI[React web UI]
  end
  subgraph Backend process
    API[FastAPI: REST, WebSocket, MJPEG]
    RUN[Runner thread: camera + pipeline]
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
- One backend process. The runner thread owns the camera, runs the
  pipeline and writes decisions to the database.
- Decisions, liveness prompts, enrollment progress and door state go to an
  in-memory queue, which the API forwards to WebSocket clients.
- Annotated frames (boxes, names) are served as an MJPEG stream.
- Why the backend owns the camera: lower latency, raw frames never leave the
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
| `GET /api/attendance?date=`, `GET /api/attendance/export.csv` | table and CSV |
| `GET /api/events?mode=&decision=&from=&to=` | event log |
| `GET /api/mode`, `PUT /api/mode` | attendance or entry |
| `GET /api/config` | read-only thresholds |
| `GET /api/video` | MJPEG annotated stream |
| `WS /ws/events` | live messages |

WebSocket messages (JSON):
```
{"type":"decision","ts":"...","mode":"entry","person":"Name or null","decision":"allow|deny|unknown","score":0.0,"margin":0.0,"liveness":0.0}
{"type":"prompt","text":"Turn your head left"}
{"type":"enroll_progress","captured":3,"needed":5,"hint":"..."}
{"type":"door","state":"open|closed"}
```

### Security
- Bind to `127.0.0.1` by default. Admin token required on every route except `/api/health`.
- CORS allows only the dev UI origin (for example `http://localhost:5173`).
- Store the admin password hashed; keep tokens out of logs.
- Do not expose the API to a network until auth, HTTPS and rate limiting are in place.

### Web UI pages
| Page | Content |
|---|---|
| Live | video stream, mode, latest decisions, challenge prompts, simulated door state |
| People | list, add with consent, guided enrollment, disable, delete |
| Attendance | date filter, table, CSV export |
| Events | decisions with filters; denied and spoof events highlighted |
| Settings | mode switch, read-only thresholds |

### Dev setup
- Backend: `uvicorn frs.service.api:app --reload --port 8000` (interactive API docs at `/docs`).
- Frontend: `cd web && npm install && npm run dev` (Vite dev server, default port 5173).
- Use a current LTS Node.js for `web/`.
