# FRS Improvement Roadmap

This document records the prioritized improvements identified in a static review of the current checkout. It is a planning document only; it does not imply that the fixes have been implemented or that the test suite has been run.

## How to use this roadmap

- **Critical:** fix before relying on entry mode or real biometric enrollment.
- **High:** fix in the next implementation batch because it can affect access control, privacy, or data correctness.
- **Medium:** fix after the critical paths are stable to improve reliability, usability, and maintainability.

### Suggested implementation order

1. **Access-control and liveness:** items 1–3.
2. **Pipeline correctness and auditability:** items 4–5, 8–9.
3. **Consent, privacy, and data lifecycle:** items 6–7, 11, 16.
4. **API, streams, uploads, and frontend reliability:** items 12–15.
5. **Testing and developer experience:** items 17–18.

## 1. Critical — Disabling a person does not disable recognition

**Files:** `frs/service/api.py:725-745`, `frs/service/runner.py:869-880`

### Problem

`update_person` changes only `person.active`. It does not update the in-memory gallery, and `load_gallery_from_db` loads every embedding without checking whether the associated person is active. A disabled person can therefore still be matched, marked present, and potentially allowed through entry, including after a restart.

### Solution / idea

- Load embeddings with a join that requires `person.active = 1`.
- When a person is disabled, remove their embeddings from the in-memory gallery and clear any in-flight decision state for that person.
- When a person is reactivated, deliberately reload their embeddings if reactivation is supported.
- Keep the database update and gallery update consistent, and handle failures visibly.

### Tests / acceptance criteria

- Disable a person and verify that subsequent matches do not return that person.
- Restart the runner and verify that the disabled person is still absent from the gallery.
- Verify the intended behavior when reactivating a person.

## 2. Critical — Entry mode computes active liveness but never enforces it

**Files:** `frs/service/runner.py:468-478`, `frs/core/decision.py:137-146`

### Problem

The runner passes only `liveness_result.passive_score` to the decision engine. `challenge_passed` and `LivenessEngine.is_live()` are never consulted. A face with a high passive score can therefore reach matching and allowance without completing the required blink or head-turn challenge, contrary to `docs/SPEC.md` FR-9.

### Solution / idea

- Pass the complete liveness result, or an explicit `liveness_passed` value, into the decision engine.
- In entry mode, require `LivenessEngine.is_live(result)` to be true before entering matching or returning `ALLOW`.
- In attendance mode, enforce the intended passive-liveness policy explicitly rather than relying on an implicit score comparison.
- Record the challenge and liveness outcome in the decision event for debugging and audit.

### Tests / acceptance criteria

- High passive score plus a failed active challenge must not allow entry.
- Passed passive and active checks plus a valid identity match may allow entry.
- Failed or missing liveness results must fail closed.

## 3. Critical — Liveness fails open when the model is missing or inference fails

**File:** `frs/core/liveness.py:94-110,195-216`

### Problem

A missing `models/liveness.onnx` file and inference exceptions produce a random score. In attendance mode there is no active challenge, so a spoofed photo of an enrolled person can pass the liveness gate randomly.

### Solution / idea

- Remove random fallback scores from production code.
- Represent model unavailability explicitly and deny or report liveness as unavailable.
- Use a configured, absolute model path rather than relying on the process working directory.
- Add a startup/health check so an operator can see that liveness is not ready.
- Keep random values only in explicitly mocked unit tests.

### Tests / acceptance criteria

- Missing model files must not produce a random pass.
- A passive-model exception must not produce a random pass.
- The API/runner must expose a clear unavailable or failed state.

## 4. High — Tracks never age out when no faces are detected

**File:** `frs/core/tracker.py:100-158`

### Problem

When `faces` is empty and tracks already exist, neither update branch runs. `predict()` is never called, stale tracks are returned indefinitely, and `Track.predict()` hardcodes a five-frame limit instead of honoring `max_age`. This can produce phantom decisions and repeated attendance or door actions.

### Solution / idea

- Always advance unmatched tracks, including when the current detection list is empty.
- Pass and honor the tracker's configured `max_age` instead of using a hardcoded value.
- Avoid mutating the track collection while iterating over newly added tracks.
- Reset or deliberately preserve per-camera decision state when a camera is stopped and restarted, according to a documented policy.

### Tests / acceptance criteria

- A track disappears after the configured number of frames without detections.
- Empty frames do not return a stale `face` or produce another allow decision.
- `max_age` values other than the default are honored.

## 5. High — The required largest-face and tailgating behavior is absent

**Files:** `frs/service/runner.py:460-504,551-621`, `docs/ARCHITECTURE.md:97`, `docs/PROJECT_REPORT.md`

### Problem

The runner processes every track, and every allowed track on the entry camera can unlock the door. There is no largest-face selection or secondary-face/tailgating event, despite the documentation marking FR-13 as met. Multiple people can therefore trigger the relay without the required warning.

### Solution / idea

- In entry mode, select one primary subject, using the largest suitable face/track as specified.
- Detect a nearby second face and emit a `possible_tailgating` event with camera and timestamp metadata.
- Ensure only the selected primary subject can cause the entry-camera relay action.
- Update the requirements report only after the behavior and tests exist.

### Tests / acceptance criteria

- Two people in one entry frame do not both trigger independent unlock actions.
- A secondary face produces the documented tailgating event.
- Attendance mode retains its intended multi-camera behavior.

## 6. High — Consent is auto-stamped rather than verified

**Files:** `frs/service/api.py:695-710,787-963`, `docs/SPEC.md` FR-2, `docs/PRIVACY_AND_CONSENT.md`

### Problem

`add_person` supplies the current timestamp when `consent_at` is absent, and enrollment routes do not reject a missing or null consent timestamp. This permits biometric capture without the recorded consent required by the specification.

### Solution / idea

- Require an explicit, non-empty consent timestamp or consent record; do not invent one at creation time.
- Validate the timestamp and store it in UTC.
- Check consent in every camera and upload enrollment path before detecting or embedding a face.
- Provide a withdrawal flow that blocks further capture and applies the intended data-deletion policy.
- Make the People UI collect or confirm the required consent information rather than implying that a timestamp alone proves consent.

### Tests / acceptance criteria

- Missing, null, or invalid consent is rejected before an embedding is stored.
- Withdrawn consent prevents subsequent enrollment and recognition according to the chosen policy.
- Valid consent follows the normal enrollment flow.

## 7. High — Verification dispatch can send the wrong person's image or a fabricated verified artifact

**File:** `frs/service/api.py:1421-1465,1542-1617`

### Problem

`_get_or_generate_verification_photo` uses the latest camera frame without establishing that it depicts the requested person. If no frame exists, it generates a badge saying `VERIFIED` and `HMAC-SHA256 SIGNED & AUDITED`, which is then signed and dispatched. This creates wrong-person privacy risk and can create a misleading verification artifact.

### Solution / idea

- Remove the synthesized verification badge.
- Use person-specific evidence captured at a known decision, with person, camera, event, and timestamp correlation.
- If no valid evidence exists, return no photo or a clear unavailable response; do not substitute another frame or a fabricated badge.
- Avoid sending annotated frames containing bystanders unless that sharing is explicitly authorized.
- Require and record appropriate consent for external sharing.

### Tests / acceptance criteria

- Camera-off or unrelated-frame cases never produce a fabricated verification image.
- A dispatched image is correlated with the requested person and event.
- External sharing without the required authorization is rejected.

## 8. High — Database failures can produce unaudited door grants and false enrollment success

**Files:** `frs/service/runner.py:580-621`, `frs/service/db.py:628-661`, `frs/service/api.py:940-963`

### Problem

`log_event` and `log_audit` return `False` on SQLite errors, but the runner ignores those results and unlocks the door anyway. Quality rejections are skipped before `_persist`, so not every decision is logged. Enrollment also ignores `add_embedding`'s return value and can add only the in-memory embedding while reporting success.

### Solution / idea

- Check the result of every required database write.
- Use a transaction or durable outbox for related event, audit, attendance, and action records where appropriate.
- Define and enforce a fail-closed or explicit-alert policy for a grant that cannot be audited.
- Persist quality rejections and other final decisions with a reason code.
- In enrollment, commit the database embedding before updating the in-memory gallery, and roll back or report the failure if either step fails.

### Tests / acceptance criteria

- Simulated SQLite failures do not produce false success responses.
- A door grant cannot silently lack its required audit record.
- Quality-gated rejections appear in the decision log with a useful reason.

## 9. High — Attendance timestamps can regress and use inconsistent time zones

**Files:** `frs/service/attendance.py:40-58`, `frs/service/runner.py:559`, `frs/service/api.py:553-560`

### Problem

The upsert always replaces `last_seen` with the incoming timestamp and never selects the earliest `first_in`. Out-of-order sightings from multiple cameras can therefore make the record go backward. Runner timestamps are also naive local times rather than the documented UTC ISO-8601 format.

### Solution / idea

- Use timezone-aware UTC timestamps consistently for runner events, attendance, stats, and audit records.
- Define the attendance date boundary explicitly, preferably in UTC or a documented institute timezone.
- Parse timestamps before comparison and use chronological `MIN`/`MAX` updates, or conditional updates that preserve the earliest and latest values.
- Keep display-time conversion in the frontend or presentation layer.

### Tests / acceptance criteria

- An older delayed sighting cannot overwrite a newer `last_seen`.
- An earlier sighting can correct `first_in` when records arrive out of order.
- Midnight and timezone cases produce the intended date and timestamps.

## 10. High — CLI and web enrollment use different identity stores

**Files:** `frs/cli.py:24-55,75-160,405-420`, `frs/service/runner.py:869-880`

### Problem

The CLI reads SQLite but saves enrollments and removals to `data/gallery.npz`; the API loads only SQLite embeddings and never loads that file. A CLI enrollment or removal can appear successful without changing what the web system recognizes. CLI password resets also do not revoke existing sessions.

### Solution / idea

- Make the CLI use the same `Database` and gallery services as the API.
- Enroll through person and embedding records, and remove through the same deletion path as the API.
- Either deprecate the NPZ path or explicitly migrate and synchronize it; do not maintain two independent sources of truth.
- Make CLI password changes enforce password uniqueness and revoke existing sessions.

### Tests / acceptance criteria

- CLI enrollment is visible to the API and vice versa.
- CLI removal revokes recognition in the running API and after restart.
- CLI password reset invalidates other sessions and preserves password uniqueness.

## 11. High — Destructive operations leave sensitive artifacts behind

**Files:** `frs/service/db.py:739-757`, `frs/service/evidence.py`, `frs/service/api.py:1738-1768`, `src/pages/Settings.tsx`

### Problem

Clearing events or resetting the database deletes rows but not evidence JPEGs. Evidence expiration runs only at runner startup and only when capture is enabled, so files can remain indefinitely. The UI also says clearing events clears security audit logs, but `clear_events` leaves the `audit` table untouched.

### Solution / idea

- Collect and remove evidence files associated with deleted event/person records, with a retry or reconciliation mechanism for filesystem failures.
- Include evidence cleanup in event clearing and factory reset where those operations promise complete deletion.
- Run retention cleanup periodically, and clean existing files even if capture has since been disabled.
- Separate “clear decision events” from “clear audit log” in both API behavior and UI wording, or implement the promised combined operation.

### Tests / acceptance criteria

- Evidence files are gone after the corresponding destructive operation.
- Old evidence is removed while the service remains running, not only at startup.
- UI confirmation text accurately describes the tables and files affected.

## 12. High — Live streams outlive session revocation, and tokens are exposed in URLs/storage

**Files:** `frs/service/api.py:1358-1419`, `src/api/client.ts:480-500`, `src/contexts/AuthContext.tsx`

### Problem

MJPEG and WebSocket authentication happens only when the connection opens. Logout, password change, account deactivation, or token expiry does not close an existing stream, which can continue sending camera images and identity events. Query-string tokens can leak through logs and history, while localStorage tokens are readable by injected script.

### Solution / idea

- Revalidate the session periodically in the MJPEG generator and WebSocket loop.
- Close streams on revocation, deactivation, role downgrade, or expiry; consider a session version or revocation notification mechanism.
- Prefer an HttpOnly, Secure, SameSite cookie for normal API authentication.
- Use a short-lived, single-purpose ticket for media/WebSocket access instead of placing the long-lived session token in a URL.
- Avoid storing bearer tokens in localStorage where a cookie-based design is practical.

### Tests / acceptance criteria

- Revoking a session closes an already-open stream.
- Expired or downgraded sessions cannot continue receiving identity data.
- Session tokens do not appear in stream URLs or browser storage.

## 13. Medium — Harden enrollment uploads

**File:** `frs/service/api.py:892-963`

### Problem

`file.read()` has no size limit, the duplicate-face `HTTPException(409)` is caught by the generic handler and returned as a 500, and internal exception text is exposed.

### Solution / idea

- Enforce a configurable maximum upload size and image dimensions before decoding.
- Validate the content type and decoded image rather than trusting the filename or header alone.
- Re-raise `HTTPException` before the generic exception handler.
- Return safe validation messages instead of raw internal exception strings.
- Use typed request schemas for enrollment and other dictionary-based endpoints.

### Tests / acceptance criteria

- Oversized files receive a controlled `413` or validation response without exhausting memory.
- Duplicate faces return `409`, not `500`.
- Malformed images and invalid field types produce useful client errors.

## 14. Medium — Make frontend state and permissions truthful

**Files:** `src/pages/Live.tsx:296-318`, `src/pages/Settings.tsx:262-355,800-850`

### Problem

Manual unlock sets the UI to `granted` before the request and silently ignores failure, so a failed unlock can display `Authorized` or `Gate released`. The Settings page is available to admins but renders superadmin-only destructive controls that necessarily fail with `403`; its event-clearing confirmation also overstates what is deleted.

### Solution / idea

- Set the granted state only after a confirmed API response or door-state event.
- On failure, restore the previous state and show an actionable error notice.
- Use `hasRole("superadmin")` to hide or disable superadmin-only controls and explain the required role.
- Align confirmation text with the actual API operation.

### Tests / acceptance criteria

- A rejected unlock request never leaves the UI showing a granted gate.
- Admins do not see controls they cannot perform.
- Confirmation messages match the records and files affected.

## 15. Medium — Fix configuration persistence and camera switching

**Files:** `frs/service/api.py`, `frs/config.py:294-326`, `frs/service/runner.py:792-810`

### Problem

Mode changes are memory-only. Camera switching writes the legacy `camera.index` key rather than the active `cameras[0]` entry, so the selected device reverts on restart; a later configuration reload can also undo runtime changes.

### Solution / idea

- Persist mode changes intentionally, or clearly document that they are session-only.
- Update the actual camera entry used by the runner and write configuration atomically.
- Validate camera indexes and URLs before writing YAML to prevent malformed configuration or injection.
- Honor `storage.cors_origin` and `storage.bind_host`, or remove/rename misleading configuration fields.

### Tests / acceptance criteria

- Mode and camera changes survive the intended restart/reload lifecycle.
- A later threshold update does not unexpectedly revert unrelated settings.
- Invalid camera input cannot corrupt `config.yaml`.

## 16. Medium — Stop returning raw biometric vectors unnecessarily

**File:** `frs/service/api.py:1686-1720`

### Problem

`GET /api/people/{person_id}/embeddings` returns complete `vector_512d` values to admins. This increases the exposure of sensitive biometric data without a clear product need.

### Solution / idea

- Return counts, dimensions, norms, quality statistics, and aggregate similarity information instead of raw vectors.
- If raw vectors are genuinely required, place them behind a separately audited, narrowly scoped superadmin workflow and document the necessity.
- Remove the unused frontend method or update it when the response contract changes.

### Tests / acceptance criteria

- Normal audit responses do not contain raw embedding vectors.
- Any exceptional raw-vector endpoint enforces its intended role and audit policy.

## 17. Medium — Make tests hermetic and add coverage for critical paths

**Files:** `tests/conftest.py`, `tests/test_api_security.py`, `tests/test_stage3.py`

### Problem

The test configuration imports `frs.service.api` before the database-isolation fixture can run; importing the API constructs the runner and starts its thread. Some security tests delete accounts without restoring them, making tests order-dependent. The most important liveness and pipeline behaviors currently lack direct regression coverage.

### Solution / idea

- Introduce an application factory or dependency injection so configuration, database paths, models, and runner threads can be replaced before the app is imported.
- Isolate and restore every table and global service mutated by a test.
- Mock models and camera hardware for unit tests; keep real-camera tests explicitly optional.
- Add tests for items 1–16, especially liveness enforcement, disabled people, empty tracker frames, out-of-order attendance, upload failures, and stream revocation.
- Add frontend component tests for rejected requests and role-based controls; approve any new test dependency before adding it.

### Tests / acceptance criteria

- Tests can run repeatedly in any order without touching a developer's real database.
- Critical security and data-integrity behaviors have executable regression tests.
- CI reports skipped hardware/model tests explicitly rather than hiding them.

## 18. Medium — Repair lint, dependency setup, and quickstart documentation

**Files:** `package.json`, `.eslintrc.js`, `requirements.txt`, `run.sh`, `SETUP.md`, `init_db.py`, `docs/PROJECT_REPORT.md`

### Problem

The lint script references ESLint and plugins that are not declared, and the CommonJS config conflicts with `"type": "module"`. Direct imports such as `skimage` and `requests` are not declared in `requirements.txt`. Meanwhile, `run.sh` prints `admin` as a master password, `SETUP.md` advertises `admin1234` and an unsupported `init_db.py --password` option, and `docs/PROJECT_REPORT.md` marks several requirements as met despite the code gaps above.

### Solution / idea

- Declare the ESLint packages and plugins used by the lint script, or remove the script until tooling is available.
- Use `.eslintrc.cjs` or an ESM-compatible ESLint configuration.
- Declare direct Python dependencies such as `scikit-image` and `requests`; put optional script dependencies such as Playwright and python-pptx in an documented optional extra.
- Remove default-password guidance and make first-run setup instructions match the actual authentication flow.
- Fix or remove the unsupported `init_db.py --password` command and bring the initialization schema in line with the current database layer.
- Regenerate the requirements verification table from tested behavior instead of marking unimplemented features as met.
- Add lint and a clean-install smoke check to CI.

### Tests / acceptance criteria

- A clean `npm ci` followed by `npm run lint` works.
- A clean Python environment installs and imports the runtime and documented optional tools intentionally.
- The documented quickstart works without a nonexistent database, model, password, or CLI argument.
- Documentation claims are backed by current code and tests.

## Additional improvements

These additional items came from the follow-up static review. They are proposals only; no implementation or runtime validation has been completed.

### 19. High — Complete the deletion and consent-withdrawal lifecycle

**Files:** `frs/service/db.py`, `frs/eval/collect.py`, `docs/PRIVACY_AND_CONSENT.md`

### Problem

The privacy documentation says that deleting a person removes evaluation images, but `Database.remove_person` does not remove evaluation assets under `data/eval/`. It handles person, embedding, attendance, event, and evidence records, leaving evaluation images or clips behind after deletion or withdrawal.

### Solution / idea

- Build a deletion manifest covering all person-related database rows and files, including evidence and evaluation assets covered by the documented policy.
- Define the withdrawal flow and the exact retention or deletion behavior for each data category.
- Report filesystem deletion failures visibly and provide a retry or reconciliation mechanism instead of silently claiming complete deletion.
- Keep deletion of evaluation data consistent with the privacy notice and consent form.

### Tests / acceptance criteria

- Deleting a person removes every policy-covered database record and file, including evaluation assets and evidence.
- A simulated file-deletion failure produces a visible failure and can be retried.
- A withdrawal request follows the documented deletion policy without leaving untracked artifacts.

### 20. High — Prevent spreadsheet-formula injection in CSV exports

**Files:** `frs/service/attendance.py`, `frs/service/api.py`

### Problem

`AttendanceService.export_csv` writes person names and other text fields directly through `csv.DictWriter`. CSV quoting does not prevent a value beginning with `=`, `+`, `-`, or `@` from being interpreted as a formula by spreadsheet software. A maliciously named person could therefore create a formula-injection risk when an administrator exports and opens the attendance report.

### Solution / idea

- Apply a documented spreadsheet-injection policy before writing text cells, such as prefixing dangerous values with a single quote.
- Keep the JSON API unchanged and sanitize only the export representation where appropriate.
- Cover all exported text fields, including person names and source labels, rather than only one column.

### Tests / acceptance criteria

- Names and labels beginning with `=`, `+`, `-`, or `@` are exported in a spreadsheet-safe form.
- Ordinary names, timestamps, and identifiers remain readable and correctly formatted.
- The JSON attendance response is not unexpectedly changed by the CSV safeguard.

### 21. High — Enforce SQLite foreign-key integrity

**File:** `frs/service/db.py`

### Problem

The schema declares foreign keys, but `Database._connect` does not execute `PRAGMA foreign_keys=ON`. SQLite foreign-key enforcement is therefore disabled for these connections by default, allowing invalid references or orphaned rows if a cleanup path misses a related record.

### Solution / idea

- Enable `PRAGMA foreign_keys=ON` on every database connection.
- Run `PRAGMA foreign_key_check` as part of migration or startup validation and define how existing orphaned rows are reconciled.
- Preserve transaction behavior when related records are deleted or enrollment fails.

### Tests / acceptance criteria

- Invalid child records are rejected on every connection.
- Existing databases are checked for orphaned rows during migration without losing valid data.
- Person deletion and related cleanup leave no unintended orphaned records.

### 22. Medium-high — Add consistent database backup and restore

**Files:** `frs/service/db.py`, `src/pages/Settings.tsx`, `design/preview.html`

### Problem

The design preview includes backup/export controls, but the application only provides attendance CSV export and has no consistent SQLite backup or restore workflow. An operator has no tested way to recover the identity database and associated evidence after data loss or an accidental destructive operation.

### Solution / idea

- Add superadmin-only backup using SQLite's backup API so the snapshot is consistent during concurrent writes.
- Include an evidence-file manifest and clearly define what is and is not included in a backup.
- Restore into a validated destination without accidentally overwriting a live database; provide an explicit overwrite policy.
- Connect the planned UI controls only after the corresponding API behavior exists and is tested.

### Tests / acceptance criteria

- A backup/restore round trip preserves people, embeddings, attendance, events, and audit records.
- Backup remains consistent while another process writes to the database.
- Viewers and admins cannot invoke backup or restore operations.
- Invalid restore destinations and unsafe overwrite attempts are rejected.

### 23. Medium-high — Report real health and readiness

**Files:** `frs/service/api.py`, `frs/service/runner.py`

### Problem

`GET /api/health` always returns `{"status": "healthy"}`. It does not report whether the database, recognition models, gallery, runner, or configured cameras are available, so orchestration and operators can receive a false healthy signal during a partial startup or runtime failure.

### Solution / idea

- Separate process liveness from readiness. Liveness should indicate that the process can respond; readiness should report database, model, gallery, and runner failures.
- Expose per-camera status without treating intentionally stopped optional cameras as a total service outage.
- Return safe, actionable error details and an appropriate degraded or unavailable status without exposing sensitive paths or biometric data.

### Tests / acceptance criteria

- Simulated database, model, gallery, and runner failures produce degraded or unavailable readiness responses.
- A healthy process still returns the expected healthy response.
- Health responses do not disclose secrets, raw embeddings, or sensitive filesystem details.

### 24. Medium — Add bounded event history and reproducible model setup

**Files:** `frs/service/api.py`, `frs/core/detect.py`, `frs/core/embed.py`, `frs/core/liveness.py`, `README.md`

### Problem

`GET /api/events` is hard-capped at 200 rows with no pagination, so older events become inaccessible through that endpoint as history grows. Separately, detector and embedder model packs are loaded by name and the README says model weights may be downloaded at runtime; there is no runtime model-artifact manifest pinning versions and checksums for reproducible setup.

### Solution / idea

- Add bounded pagination and date/time filters to event history, with a documented retention policy for old events and audit records.
- Provide a model-artifact manifest containing the required model names, versions, and checksums, plus an explicit offline setup path.
- Fail with a clear readiness error when a required model is missing or fails checksum validation rather than silently using an unintended artifact.

### Tests / acceptance criteria

- Events beyond the first 200 remain accessible through pagination and filters.
- A pinned offline setup starts without downloading model weights.
- A missing or checksum-mismatched model produces a clear error and is reflected in readiness.

## Verification commands for the implementation phase

Run these after installing the project dependencies and implementing each batch:

```bash
pytest -q
npx tsc --noEmit
npm run build
npm run lint
python scripts/check_no_external.py
```

Also run targeted regression tests for each item above. Real-camera and consented-biometric tests should remain explicit, opt-in tests rather than silent requirements for a clean CI run.
