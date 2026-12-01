# SPEC: Face Recognition Attendance and Entry System

## 1. Purpose
Build a well-engineered face recognition system for attendance and entry
control, where every accuracy and security claim is backed by measurements.

## 2. Users
- Administrator: enrolls people, views attendance, deletes data.
- Enrolled person: stands in front of the camera and is recognized.
- Evaluator (the developer): runs experiments and writes the report.

## 3. Modes
- Attendance mode: recognizes people and marks them present. A wrong
  rejection is an inconvenience (retry), so thresholds favor usability.
- Entry mode: decides whether to unlock a simulated door. A wrong
  acceptance is the serious failure, so thresholds are stricter and
  liveness is mandatory.

## 4. Functional requirements
Enrollment
- FR-1 Capture at least 5 images per person with guided prompts (look straight, turn left, turn right, smile).
- FR-2 Refuse to enroll without a recorded consent timestamp.
- FR-3 Store embeddings (not raw images) by default; keep raw images only if explicitly enabled.

Recognition
- FR-4 Detect all faces per frame and track them across frames.
- FR-5 Reject faces that fail the quality gate (too small, extreme pose, too blurry) with an on-screen hint.
- FR-6 Match using cosine similarity against the gallery, with a score threshold and a margin rule (best minus second-best).
- FR-7 Confirm identity only when at least k of the last n frames agree.

Liveness
- FR-8 Passive liveness check on every accepted face.
- FR-9 Entry mode adds a random active challenge (blink, turn left, turn right).

Decisions and actions
- FR-10 Attendance: mark a person once per day across all cameras, with a cooldown to avoid duplicates; later sightings update `last_seen`.
- FR-11 Entry: unlock the simulated door for a few seconds on success; deny and log otherwise. Only the designated entry camera may release the turnstile.
- FR-12 Log every decision (time, camera, mode, person or unknown, score, margin, liveness result).
- FR-13 Entry mode evaluates the largest face only and logs a "possible tailgating" event if a second face is close behind.

Web UI (a separate frontend that talks to the backend only through its API)
- FR-14 Live page: simultaneous camera grid with annotated streams, current mode, latest decisions, liveness challenge prompts, simulated door state.
- FR-15 People page: add a person with consent, guided enrollment from a selected camera, disable, delete-person (removes embeddings and linked images).
- FR-16 Attendance page: date filter, table, source camera, CSV export.
- FR-17 Events page: decisions with mode and camera filters, including denied and spoof events.
- FR-18 Mode switch (attendance or entry) and a read-only view of current thresholds.
- FR-19 Role-based sign-in (`viewer`, `admin`, `superadmin`) with sessions persisted in SQLite; every API route except health, authentication status/setup/login and camera liveness requires a session, and each route enforces its minimum role.
- FR-20 Camera management: list configured cameras, show per-camera state, and start or stop any camera independently.

## 5. Non-functional requirements (initial targets, validate in E6)
- Decision latency: under about 1.5 s from a face entering the frame.
- Throughput: at least about 10 FPS on the GTX 1650 laptop; usable on CPU only.
- Gallery size: up to about 200 people with simple matrix search.
- Reproducibility: all experiments rerunnable from scripts with fixed seeds.
- UI latency: a decision appears in the web UI within about 0.5 s of being made.

## 6. Security and privacy requirements
- Data stays local. No cloud upload.
- The API listens on localhost by default and requires a session; the backend owns the cameras and the browser only receives the annotated streams.
- Database file and embeddings are encrypted at rest (or stored in an encrypted folder) before any real use.
- Consent is recorded, withdrawal is honored, and a manual fallback exists for anyone who declines.
- See `PRIVACY_AND_CONSENT.md`.

## 7. Non-goals
Commercial deployment, third-party certification, large-scale galleries,
mobile app, cloud backend, distributed capture across multiple machines,
exposing the UI beyond localhost, guaranteed resistance to 3D-mask or injection
attacks.

## 8. Success criteria
1. Experiments E1 to E6 completed and documented in `docs/results.md`.
2. Attendance and entry thresholds chosen from measured genuine and
   impostor score distributions, not copied from papers.
3. FAR and FRR reported with the number of trials and confidence intervals.
4. Liveness results report attacks accepted and real users blocked, per attack type.
5. A recorded end-to-end demo: enroll, attendance, entry allowed, entry denied, spoof blocked.

## 9. Risks
| Risk | Mitigation |
|---|---|
| Too few test volunteers | Recruit early; report small-sample limits honestly |
| Poor lighting hurts accuracy | Quality gate, per-site threshold calibration |
| Liveness fooled by good attacks | Report exactly what was tested; make no blanket claims |
| GPU setup problems on Windows | CPU fallback; load ONNX models directly |
| Scope creep | "Later" list; one stage at a time |

## 10. Assumptions
One or more local cameras on a single machine (for example a laptop webcam plus
a USB camera), one person at the entry point, indoor lighting, consenting
volunteers, no deadline.
