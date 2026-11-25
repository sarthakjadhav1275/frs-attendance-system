# FRS · Signal Design System

Signal is the operator interface for the Face Recognition Attendance and Entry
System. It replaces the earlier sage/Plus Jakarta dashboard with a denser,
instrument-like visual language built for a localhost control room.

The approved static reference lives in `design/preview.html` and its
stylesheets. It is a design reference only. The production implementation is in
`src/` and is the source of truth for behaviour.

## Principles

- **Ink on paper.** Near-black text on a warm off-white canvas. White surfaces
  carry data; the canvas carries the page.
- **One signal colour.** Cobalt marks the active state, focus, selection and
  primary action. Green, amber and red are reserved for operational outcomes.
- **Rules over shadows.** Borders define structure. Shadows are used only for
  overlays such as the person sheet and modal.
- **Mono for machine data.** Scores, timestamps, IDs, thresholds and counts use
  IBM Plex Mono. Prose and controls use Archivo.
- **Dense, not cramped.** Operator screens favour scan lines, compact rows and
  short labels over large marketing typography.
- **Honest UI.** Values shown in the interface come from the backend or
  `config.yaml`. The UI does not invent endpoints, security properties or
  measured results.

## Tokens

Tokens are defined once in `src/styles/base.css` under `:root`.

| Token | Value | Use |
| :--- | :--- | :--- |
| `--canvas` | `#F7F7F4` | Page background |
| `--surface` | `#FFFFFF` | Panels, tables, sheets |
| `--sunken` | `#EFEFEA` | Inset fields, empty captures |
| `--rule` | `#DCE0DD` | Default borders and dividers |
| `--rule-strong` | `#BFC6C2` | Input borders, stronger separation |
| `--ink` | `#111417` | Primary text and masthead |
| `--ink-2` | `#4C545A` | Secondary text |
| `--ink-3` | `#6B747A` | Labels, metadata, placeholders |
| `--accent` | `#1F4BD8` | Cobalt signal |
| `--accent-hover` | `#173FB8` | Primary hover |
| `--accent-soft` | `#E8EDFC` | Selected or focused surface |
| `--accent-line` | `#C9D5F7` | Accent borders and chart fills |
| `--accent-light` | `#6B8CFF` | Masthead active marker |
| `--success` | `#0E7A4D` | Allow, enrolled, on time |
| `--warning` | `#A86500` | Gating, partial, late |
| `--danger` | `#C02B22` | Deny, destructive actions |
| `--mast` | `#111417` | Top masthead |
| `--r` | `2px` | Default radius |
| `--r-lg` | `4px` | Panels and cards |

Shadows are limited to `--shadow-overlay` for the right-side sheet. The modal
uses the same overlay treatment.

## Typography

- **Archivo** variable (100–900) for UI text and headings. Local files:
  `public/fonts/archivo-latin.woff2` and `archivo-latin-ext.woff2`.
- **IBM Plex Mono** 400 and 600 for data. Local files:
  `public/fonts/ibm-plex-mono-400.woff2` and `ibm-plex-mono-600.woff2`.
- No remote font requests. No Tailwind utility layer is used by the production
  screens; styles are plain CSS in `src/styles/`.
- Micro-labels are uppercase, 8–10px, with letter spacing around `0.08em`–`0.14em`.
- Page titles use 28–40px Archivo with tight tracking. Numbers use mono with
  tabular figures where alignment matters.

## Shell

`src/components/Shell.tsx` is the routed layout. It renders the masthead, status
strip, mobile navigation and `<Outlet />`.

- **Masthead:** 64px, ink background. Brand at left, operator navigation in the
  centre, active-camera count, mode, clock and account controls at right.
- **Navigation labels and routes:**
  - Monitor → `/live`
  - Activity → `/events`
  - People → `/people`
  - Attendance → `/attendance`
  - System → `/settings`
- **Status strip:** 36px, white, rule below. Shows system state, mode, relay,
  cameras live, model, gallery count, check-ins and local time. It scrolls
  horizontally on narrow screens.
- **No sidebar.** The masthead is the only persistent navigation on desktop.
- **Mobile:** below 980px the primary nav is replaced by a menu button and a
  full-width drawer. The status strip remains visible.
- The shell polls `/api/stats` every 8 seconds. The Monitor page polls it every
  5 seconds. Both tolerate a temporarily unavailable backend.

## Page Archetypes

### Monitor (`/live`)

- Page head with kicker, title and mode/voice controls.
- Camera wall: one card per configured camera, each with label, entry badge,
  live state, FPS/face count, power and reconnect controls.
- Each card streams its own 4:3 backend MJPEG feed at `/api/video?camera_id=`.
  The browser never opens a camera directly.
- HUD overlays show camera, mode, model, liveness, margin and stream state.
- Four-stat strip: check-ins, gallery, relay, vision hardware.
- Right rail: current decision panel, simulated turnstile panel and recent
  events. Decision thresholds and auto-lock duration come from `/api/config`.
- WebSocket events update the decision and relay state live. Voice
  announcements are optional and persisted in `localStorage`.

### Activity (`/events`)

- Four mini-stats: allowed, denied, gating and median score for the current
  result set.
- Filter bar: decision chips, person/ID search, mode select and camera select.
- Dense decision log with expandable rows. Each expanded row shows score,
  margin, liveness and a plain-language explanation derived from the fetched
  thresholds.

### People (`/people`)

- Toolbar: search, status chips, role filter and CSV export.
- Directory table: person, role, capture dots, added date, status.
- Right-side sheet for a person record, with a detail mode and an enrollment
  mode. The sheet uses `body.sheet-open` to lock page scroll.
- Enrollment supports the backend live stream or photo upload. Captures are
  counted against the five-sample target.
- The create-person modal uses `body.modal-open` and restores focus behaviour
  through the modal's own controls.

### Attendance (`/attendance`)

- Four-metric band: present, on time, late and attendance rate.
- Hourly check-in distribution and a seven-day SVG trend, both computed from
  attendance records.
- Date picker, search and on-time/late filters.
- Records table with person, date, first-in, last-seen, source camera label and
  status.
- CSV export uses the backend `/api/attendance/export.csv` endpoint.

### System (`/settings`)

- Sticky section nav on desktop: Operating mode, Recognition, Camera, Data,
  Security. It sticks at `top: 112px`, leaving the approved 48px gap below the
  64px masthead. The active item follows a scroll handler: the last section
  whose top is above 150px wins, and Security is selected at the bottom of the
  page.
- Mode cards apply the global mode through `/api/mode`.
- Threshold rows use range controls plus mono value fields. Values are loaded
  from `/api/config` and saved through `/api/config/thresholds`.
- Camera section lists every configured camera with label, ID, source index,
  entry badge, live state and FPS/face count. Each row has an independent power
  control through `/api/cameras/{id}/toggle`; ownership and transport notes
  stay visible below the list.
- Data section shows local database facts and today's counts from `/api/stats`
  plus the embedding audit. It offers a real attendance CSV export.
- Security section documents only implemented facts: salted scrypt password
  hashing, CLI reset, one-hour bearer tokens, 5-failure/60-second lockout and
  localhost binding.
- Danger zone preserves the existing destructive actions with their original
  confirmation prompts: clear embeddings, clear attendance, clear event log and
  reset database.

### Login (`/login`)

- Split layout: ink brand panel and paper form panel.
- Setup mode appears when `/api/auth/status` reports `setup_required`.
- Login and setup preserve the existing error mapping, including 429 lockout
  and 403 setup-required responses.
- The form shows local time, password visibility toggle and the local-only
  security note.

## Components

- **Buttons:** `.btn` with `btn-primary`, `btn-secondary`, `btn-ghost`,
  `btn-danger`; sizes `btn-sm` and default.
- **Chips:** success, danger, warning, neutral, accent and inverse variants for
  the decision panel.
- **Panels:** `.panel`, `.panel-head`, `.panel-note`, `.table-foot`.
- **Tables:** `.data` for standard records, `.log-table` for the activity log.
- **Forms:** `.field`, `.input`, `.select`, `.search`, `.segmented`.
- **Feedback:** `.notice` with success/error/info variants, `.loading-state`,
  `.spinner`, `.empty-state`.
- **Overlays:** `.sheet` with `.sheet-scrim`, `.modal` with `.modal-scrim`.
- **Charts:** CSS bars for hourly distribution and inline SVG for the seven-day
  trend. No chart dependency is used.

## Responsive Rules

Defined in `src/styles/responsive.css`.

| Breakpoint | Behaviour |
| :--- | :--- |
| `1280px` | Tighter nav spacing and masthead actions |
| `1120px` | Monitor rail moves below the camera wall as two columns; charts stack |
| `980px` | Sidebarless nav collapses to a drawer; settings nav hides; login becomes stacked |
| `760px` | Camera wall becomes one column; Monitor rail becomes one column; page heads stack; metric and stat bands become two columns; sheet detail grid compresses; directory tables hide role, added, last-seen, source and action columns; hourly bar labels thin to every other bar |
| `620px` | Clock hides; masthead and mobile drawer shorten; toolbars wrap |
| `430px` | Metric, mini-stat and stat bands become one column; segmented controls fill width |

## Accessibility Practices

- Navigation is a semantic `<nav>`; the routed content is a `<main>`.
- Icon-only controls have `aria-label`; toggles expose `aria-pressed`.
- The person sheet and modal use `role="dialog"` and `aria-modal="true"`.
- The person sheet closes on `Escape`; the account menu closes on outside click
  and `Escape`. The mobile drawer closes on navigation, scrim click and
  `Escape`; its trigger updates `aria-expanded` and switches between
  "Open menu" and "Close menu".
- Page scroll is locked while the sheet, modal or mobile drawer is open.
- Form controls have visible labels or accessible names.
- Focus styles use a cobalt border and soft ring; colour is not the only signal
  for allow/deny because chips also carry text.
- These are implemented practices, not a formal WCAG certification. Any
  compliance claim must be backed by an audit.

## Working With the System

1. Change shared values in `src/styles/base.css` first.
2. Change shared structure and controls in `src/styles/shell.css`.
3. Page-specific rules live in `monitor.css`, `records.css`,
   `activity-system.css` and `login.css`.
4. Add responsive overrides to `responsive.css`, not to page files.
5. Keep `design/` as reference. Do not import `design/` styles into `src/`.
6. Do not add entrance transforms or animations to `.page` or other ancestors of
   the sheet/modal. A transform creates a containing block and stacking context
   that traps fixed overlays under the masthead. The page entrance animation was
   removed for this reason.
7. Verify with `npx tsc --noEmit` and `npm run build`.

## Verification

```bash
npx tsc --noEmit
npm run build
```

Visual checks should cover 1440×900 and a true 390px viewport, including the
person sheet, create-person modal, mobile navigation and login setup state.

The Signal port was verified at 1440×900 and 390×844 with a scripted interaction
pass covering login, all five routes, directory and log filters, the person
sheet, the create-person modal, both CSV exports, settings section navigation,
sign-out, the mobile drawer and mobile table overflow. `pytest -q`,
`npx tsc --noEmit` and `npm run build` also pass.
