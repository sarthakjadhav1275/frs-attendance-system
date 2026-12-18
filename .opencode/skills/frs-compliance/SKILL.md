---
name: FRS Compliance Gate
description: Guard licence and biometric-compliance claims for the FRS project. Use when a change touches README.md, site/, src/ UI copy, LICENSE, NOTICE, or says the system is commercial, secure, production-ready or liveness-tested; before any public release or push to GitHub; and when asked whether FRS can be sold or deployed on a real door.
---

# FRS Compliance Gate

This is an engineering checklist, not legal advice. It stops the repo from
claiming a licence, security or compliance property it does not have. The
authoritative sources are `LICENSE`, `NOTICE`, `docs/PRIVACY_AND_CONSENT.md`
and the tested results in `docs/results.md`.

## Current blockers (re-check before relying on them)

These are the reasons FRS cannot be launched commercially yet:

1. **Model licence.** InsightFace pretrained weights (`buffalo_l`,
   `buffalo_s`) and the liveness addon are non-commercial research use only.
   `LICENSE` is source-available and non-commercial; `NOTICE` records that
   the weights are not redistributed. A commercial launch needs replacement
   weights with a commercial licence, plus updated `LICENSE`, `NOTICE` and
   the README licence section together.
2. **Biometric attendance compliance.** `docs/PRIVACY_AND_CONSENT.md`
   currently covers only India's DPDP Act. Any commercial deployment in the
   UK needs a DPIA, an Article 9 condition for processing biometric data for
   attendance, a genuine non-biometric alternative and clear notice to
   people. None of that exists in the repo yet.
3. **Door safety.** The physical exit must never depend on this software.
   Entry mode denies on a failed or uncertain match, and the door is
   simulated (`frs/service/door.py`). No claim of controlling real hardware
   unless real hardware was tested.
4. **Liveness.** Liveness is only as strong as the E5 results in
   `docs/results.md`. T4 (PAD evaluation) has no consented data yet, so no
   liveness claim beyond the recorded E5 rows is allowed.

If the request is an ordinary code change that touches none of the above,
report "no compliance surface touched" and skip this gate.

## 1. Identify the surfaces touched

Compliance surfaces are: `README.md`, `site/`, `src/` (UI copy), `LICENSE`,
`NOTICE`, `docs/PRIVACY_AND_CONSENT.md`, and any text that tells a reader
what the system may be used for.

## 2. Scan for claims

Run from the repo root:

```powershell
rg -n -i "commercial|enterprise|production-ready|sell|selling|pricing|paid|deploy to customers" README.md site src NOTICE
rg -n -i "liveness|anti-spoof|spoof-proof|replay-proof|certified|tamper-proof|100% secure" README.md site src docs --glob "!docs/results.md"
git ls-files | rg --crlf -i "\.(db|sqlite3?|npz|onnx|jpe?g|mp4|avi)$"
git ls-files | rg --crlf "^(data|models|results)/"
```

`--crlf` matters on Windows: `git ls-files` emits CRLF here, so a pattern
ending in `$` silently matches nothing without it. A scan that prints nothing
because of line endings is a false pass.

Reading the results:

- **Licence wording** in `README.md` must stay consistent with `LICENSE`:
  source-available, non-commercial, not open source, commercial use requires
  a separate written licence. A "commercial use requires a licence" sentence
  is fine; "free for commercial use", "MIT", "Apache", "open source" or a
  sales pitch is a **blocker**.
- **Every liveness or security sentence** must point to an E5/T4 row in
  `docs/results.md`. If no row exists, the wording must be "not yet measured"
  or a stated limit. Remove or reword anything stronger.
- **The two `git ls-files` scans** must print nothing. A hit is face data, an
  embedding database, model weights or a recording staged for commit: unstage
  it and confirm `.gitignore` still covers `data/`, `models/`, `results/`,
  `*.db`, `*.npz`, `*.onnx`. The three banner PNGs under
  `assets/banners/frs-studio/` are marketing art, not face data; any other
  image is a finding.

## 3. Check the code boundaries the claims rely on

Only for touched code:

- Access levels are `viewer` < `admin` < `superadmin`; every new route uses
  `require_role` and has a matrix row in `tests/test_access_control.py`.
- The API binds to `127.0.0.1` and requires a session; no claim of network
  deployment without auth.
- Audit records the account label, never a human name.
- Evidence capture (`evidence.enabled`, `evidence.denied_enabled`) is off by
  default and only served to admins.
- Outbound dispatch is off until `endpoint_url` is set; secret is read from
  `FRS_WEBHOOK_HMAC_SECRET`, never stored in `config.yaml`.

## 4. Verdict

Return one of three verdicts with evidence:

- **ALLOWED** — no claim exceeds `LICENSE`, the privacy policy or the tested
  results. List the files checked.
- **REWORD** — a sentence overstates a property. Quote it with `file:line`,
  give the accurate replacement, and point to the E5 row or limit.
- **BLOCKED** — the change asserts commercial availability, real-door
  control, certified security, or liveness beyond the data. Name which of
  the four blockers applies and what would unblock it. Do not "fix" this by
  editing `LICENSE` or the compliance docs without the user's explicit
  decision; changing a licence is a legal choice for the copyright holder
  (Sarthak Jadhav), not a code edit.

## Output format

```text
Verdict:    ALLOWED | REWORD | BLOCKED
Checked:    <surfaces>
Evidence:   <file:line hits and how each was resolved>
Blocker:    <which of 1-4 applies, or none>
Unblocks:   <what must happen, or n/a>
```
