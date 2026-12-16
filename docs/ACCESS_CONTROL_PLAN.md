# Access Control Plan

Status: approved design, implementation in progress.

Two changes, built together because they touch the same code:

1. **Three access levels** — viewer, admin, superadmin.
2. **One installation per institute** — each institute runs its own copy with
   its own database and camera. There is no shared tenancy, so no table needs a
   tenant column.

An earlier draft planned full multi-tenant support (many institutes in one
database). That was dropped after confirming one install per institute. The
simpler model is recorded here so the decision is not re-litigated later.

---

## 1. Concepts

| Group | Logs in? | Purpose |
|---|---|---|
| Enrolled people | No | Faces the camera recognises. Enrolled by an admin. Unknown faces are tagged `unknown`. |
| Operators | Yes | People who open the dashboard, holding one of three access levels. |

The **institute** is the deployment itself: a single row holding its name, used
for display and branding. It is not a security boundary because it is the only
one.

---

## 2. Access levels

| Role | Can do |
|---|---|
| `viewer` | Read the attendance dashboard: table, percentages, first in, last seen, hours present. Nothing else. |
| `admin` | Everything operational: people, enrolment, attendance, events, evidence, cameras, door, thresholds, mode, reading the audit trail, and creating viewer/admin accounts. |
| `superadmin` | Everything an admin can do, plus superadmin accounts, destructive database operations and outbound integrations. |

Role rank is ordered (`viewer < admin < superadmin`), so a route requiring
`admin` also admits `superadmin`.

There are **no personal accounts**. An account is `(label, role, password)`,
for example `Front desk / viewer`. The audit log records the label, not a human
name. That is the accepted trade-off of shared credentials.

---

## 3. Login

One field: **password**.

```
Password  [ •••••••••••••• ]
```

The server checks the password against every active account and grants the
matching account's role. To keep that unambiguous, account creation rejects a
password already used by another account (checked with `verify_password` against
each existing hash at creation time). Passwords are never stored in a form that
allows direct comparison, so this check is the only way to enforce uniqueness.

Sessions persist in SQLite so a restart does not log everyone out. Only a
SHA-256 hash of the session token is stored; the raw token exists only in the
client's `localStorage`.

---

## 4. Data model

```sql
institute (            -- exactly one row
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  updated_at TEXT NOT NULL
)

account (
  id TEXT PRIMARY KEY,
  label TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('viewer','admin','superadmin')),
  password_hash TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  last_login_at TEXT
)

session (
  token_hash TEXT PRIMARY KEY,
  account_id TEXT NOT NULL REFERENCES account(id),
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL
)
```

No existing table changes. `admin_auth` is retired and its hash migrates into a
`superadmin` account labelled "Administrator", so the current password keeps
working.

---

## 5. Permission matrix

| Route | viewer | admin | superadmin |
|---|---|---|---|
| `GET /api/stats` | yes | yes | yes |
| `GET /api/attendance`, `/api/attendance/export.csv` | yes | yes | yes |
| `GET /api/people`, `/api/people/{id}` | no | yes | yes |
| `POST/PATCH/DELETE /api/people` | no | yes | yes |
| Enrolment (`/api/enroll/*`) | no | yes | yes |
| `GET /api/events`, `/api/evidence/{id}` | no | yes | yes |
| `GET /api/audit` | no | yes | yes |
| `GET /api/embeddings/audit`, `/api/people/{id}/embeddings` | no | yes | yes |
| Cameras (`/api/cameras/*`, `/api/camera/*`) | no | yes | yes |
| `POST /api/door/unlock` | no | yes | yes |
| `GET /api/config`, `POST /api/config/thresholds`, `PUT /api/mode` | no | yes | yes |
| Outbound integrations (`/api/share/dispatch`, `/api/webhook`, `/api/external/verification/{id}`) | no | no | yes |
| `GET/POST/PATCH/DELETE /api/accounts` | no | viewer+admin roles | any role |
| `PATCH /api/institute` | no | no | yes |
| `DELETE /api/database/*`, `POST /api/database/reset` | no | no | yes |
| `POST /api/auth/change-password`, `/api/auth/logout` | own | own | own |

Still unauthenticated, by necessity:

- `GET /api/health`
- `GET /api/auth/status`, `POST /api/auth/login`
- `GET /api/camera/status` — boolean liveness only.

`/api/video` and `/api/video_feed` move to **admin and above**, with the session
token passed as `?token=` because an `<img>` tag cannot send headers.

`/ws/events` requires a valid session.

---

## 6. Security rules

Enforced server-side and covered by tests.

1. **403, not 401.** A valid session lacking permission returns `403`. The
   client redirects to login only on `401`.
2. **Role read per request.** Role and `active` come from the database on every
   request, so demoting or disabling an account takes effect immediately rather
   than at token expiry.
3. **Last superadmin guard.** The final active superadmin cannot be demoted,
   disabled or deleted.
4. **No self-escalation.** An account cannot raise its own role.
5. **Admin ceiling.** An admin can create or edit only `viewer` and `admin`
   accounts, and cannot change their own role.
6. **Password change revokes sessions.** Changing a password deletes that
   account's other sessions.
7. **Unique passwords.** A password already in use cannot be assigned again.
8. **Audit privileged actions.** Account, destructive and integration actions
   write to `audit` with the account label.
9. **Fail closed.** A missing or unrecognised role denies access.

---

## 7. API surface

```
POST   /api/auth/setup           { password } -> first superadmin (only when no account exists)
POST   /api/auth/login           { password } -> { token, role, label }
POST   /api/auth/logout          revoke the caller's session
GET    /api/auth/me              { label, role, account_id, institute }
POST   /api/auth/change-password { current_password, new_password }

GET    /api/accounts              admin+
POST   /api/accounts              admin+ (cannot create or edit a superadmin)
PATCH  /api/accounts/{id}         admin+ (same ceiling; cannot change own role)
DELETE /api/accounts/{id}         admin+ (same ceiling; cannot delete self)

GET    /api/institute             admin+
PATCH  /api/institute             superadmin
```

`/api/auth/status` keeps returning `setup_required`, now meaning "no account
exists yet".

---

## 8. Migration

On first start after the upgrade:

1. Create `institute`, `account`, `session`.
2. Insert the institute row from `config.yaml` (`institute.name`), defaulting to
   "Default Institute".
3. Move the `admin_auth` hash into an `account` with role `superadmin`, label
   "Administrator".
4. Leave `admin_auth` in place but unused, so a rollback keeps working.

`db.get_admin_password_hash` / `set_admin_password_hash` become aliases for the
superadmin account, which keeps existing tests meaningful.

---

## 9. Build stages

| Stage | Work | Verification | Status |
|---|---|---|---|
| 1 | Schema, migration, account and session storage | migration test on a copy of a real database | done |
| 2 | Auth core: principal, login, sessions, `require_role` | login, expiry, revocation, role-change tests | done |
| 3 | Account API and self-service password change | CRUD tests, admin-ceiling test, last-superadmin test | done |
| 4 | Apply roles across all routes; WS check; video token | permission matrix test over every route | done |
| 5 | Web UI: password login, role-aware nav, attendance dashboard, accounts page | manual walkthrough per role | done |
| 6 | Docs, routes table, README | `pytest -q`, `tsc`, `npm run build` | done |

Stage 5 was checked in a browser against a running backend: superadmin sees all
six sections, admin sees the Access page without the superadmin role option or
the institute rename, and a viewer is sent to Attendance and bounced off every
admin URL. Logging out then signing in as each role produced no console errors.

Implemented as a separate track after Stage 5: `evidence.denied_enabled` stores the
best full frame seen for each `unknown` or denied track, off by default. It uses
the same retention window, the same admin-only `GET /api/evidence/{event_id}`
route and the same gitignored directory as allow evidence. It is a separate
switch because a denied frame shows people who were never identified.

---

## 10. Risks and trade-offs

1. **Shared credentials weaken attribution.** The audit log cannot distinguish
   two people using the same account. Acceptable for small on-prem sites, not
   for anything needing per-person accountability.
2. **Password-only login scans all accounts.** With a handful of accounts the
   cost is negligible; with dozens, login latency grows linearly. Uniqueness
   enforcement keeps the match unambiguous.
3. **No tenant isolation, by design.** Each institute is a separate install, so
   a compromise affects one institute only. Moving to shared tenancy later
   would be a schema-wide change.
4. **Docs must stay in step.** `AGENTS.md` and `docs/ARCHITECTURE.md` described a
   single admin; both now carry the role model and a role column in the routes
   table. Keep them updated when a route's minimum role changes.
5. **Test churn.** Existing tests write to `token_manager._tokens` directly and
   assume one admin; they need updating to the session model.
6. **Compliance surface.** Each institute is its own data controller with its
   own lawful basis, DPIA and retention. Evidence and notice requirements apply
   per institute.

---

## 11. Out of scope

- Per-person accounts, SSO, MFA.
- TLS and network exposure.
- Shared tenancy, cross-institute reporting.
- Billing or self-service signup.
