# FRS marketing site

A single static page. No build step, no npm dependency, no JavaScript library:
`index.html`, one stylesheet, two font families, and a 40-line inline script for
the scroll progress bar and the pointer spotlight.

Open `index.html` directly, or serve the folder:

```powershell
.\.venv\Scripts\python -m http.server 5500 --directory site --bind 127.0.0.1
```

## Files

| File | Purpose |
|---|---|
| `index.html` | The page |
| `styles.css` | Tokens, layout, components, responsive rules |
| `fonts/` | Archivo and IBM Plex Mono (SIL OFL, licences included) |

The palette and type come from the dashboard's Signal design system
(`docs/DESIGN_SYSTEM.md`), so the site and the app look like one product.

## Rules for editing

- **Every number on the page must trace to `docs/results.md`.** The latency
  table is E1/E6 with the artifact path printed beside it. Do not round a figure
  into a nicer one.
- **Keep the "Not yet measured" block honest.** Threshold calibration,
  presentation-attack error rates and the quality-gate effect are not measured.
  If that changes, cite the experiment and the dataset, then move the item.
- **No security claim without a test.** Liveness copy says "raises the effort",
  never "prevents spoofing".
- **Never add analytics, cookies or an embedded font CDN.** The page states that
  it collects nothing, so it has to stay true.
- Accessibility target is WCAG 2.2 AA. Lighthouse currently reports 100 for
  accessibility, best practices and SEO; re-run it after a change.

## Before publishing

1. Replace `hello@example.com` in the contact button with a real address.
2. Confirm the claims still match the code — the role model, the 0.55 / 0.65 /
   0.10 thresholds, the seven-day evidence retention and the
   `buffalo_l` / `buffalo_s` licence note.
3. Decide whether the model-licence limitation is acceptable for the audience.
   It is stated plainly on the page, so the site does not promise a commercial
   licence that does not exist.
