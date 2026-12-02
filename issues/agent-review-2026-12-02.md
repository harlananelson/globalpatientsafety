# Agent review — 2026-12-02

Weekly reflection for globalpatientsafety.com. Top 3 proposed improvements this
week, each anchored to specific files/lines or DECISION_LOG entries.
**Report-only** — nothing here is deployed, and no file other than this one is
modified.

Scope note that shaped the picks: production is the **static site**
(`scripts/build_static_site.R` → `static_site/` → nginx) plus the two Python
services proxied at `/pipeline` and `/portfolio`; the Rhino/Shiny app was archived
to `archive/rhino-app/` (DECISION_LOG `2026-07-30`). The novelty-filter rounds in
`NOVELTY_FILTER_ROADMAP.md` and the EB05 *math* fix all live in the sibling
`signal-compute` / `faers-mobi` repos, not here — they are out of scope except
where their output changes what **this** repo publishes.

### Status of prior reviews (not re-proposed)

- `agent-review-2026-07-29.md` #1 (dead `carbidopa`/`glp1` links on the AEMS page)
  — **resolved.** `grep` finds no draft-article hrefs in `app/static/aems.html` or
  `methods.html`, and `check_site_consistency.R:127-145` now fails the build if any
  reappear.
- `agent-review-2026-07-29.md` #2 ("Signal methods" card stuck on *Coming soon*)
  — **resolved.** `app/logic/tools.R:24-25` is now `status = "live"`, `url =
  "/methods"`.
- `agent-review-2026-07-29.md` #3 (reconcile CLAUDE.md + CI with the static site)
  — **partly resolved.** CLAUDE.md now documents the static build as production and
  lists VAERS; the app is archived. The **CI half is still open** — see proposal 3,
  which adds materially new evidence rather than restating the old ask.
- `brief-eb05-class-honesty-2026-09-16.md` (peak-EB05 vs EWMA mislabel) — scoped to
  `/projects/faers-mobi/`, about the brief endpoint. It assumes the EWMA value is
  the *correct* one; DECISION_LOG `2026-11-19` later found the EWMA itself is
  mis-computed. Proposal 1 is that newer, repo-local consequence, not this ticket.

---

## 1. Every EB05 the site publishes is inflated ~1.43×, the correction is decided but unshipped, and the articles don't disclose it

**Severity:** correctness on user-facing numbers across the flagship content. A
decided roadmap item (`DECISION_LOG 2026-11-28`, D1) with a concrete next step that
is now blocked only on one open data decision.

### Evidence

The project's own investigation found the smoothing that produces the published
`eb05` column is wrong:

- `DECISION_LOG.md:3162` — signal-compute applies `stats::filter(method =
  "recursive")` with 0.3, i.e. `y[t] = x[t] + 0.3·y[t-1]`, **not** an EWMA. A
  steady series `c` converges to `c/0.7 ≈ 1.43c`, and faers.mobi then publishes the
  **max** of that series over flagged quarters.
- `DECISION_LOG.md:3171` — "Consequence here: **every EB05 this site shows
  (Portfolio, pipeline, articles that quote faers.mobi) currently carries the 1/0.7
  inflation.**"
- `DECISION_LOG.md:3184-3192` (2026-11-28) — Harlan decided **D1**: headline EB05 =
  the correctly-computed EWMA at the *latest* flagged quarter, not the peak.
  Measured impact: "median EB05 × 0.49, rankings within a drug change (ivosidenib
  ρ 0.57), 195 of 571 published pairs fall below 2." The entry closes: "Consequence:
  **step 24 (articles quoting EB05 values or rankings) is required, not optional.**"
- `docs/faers-data-refresh-steps-2026-11-19.md:205` — "☐ 24. List the articles that
  quote EB05 values whose numbers changed." Still unchecked.

This repo's published, FAERS-derived content quotes those numbers live:

- `articles/aems-analysis.qmd:58` and `:125-134` — the featured homepage primer
  (`featured = TRUE`, `app/logic/articles.R:21-24`) renders a table of "the four
  strongest 'signals' this quarter" with an `EB05` column pulled live
  (`round(r$eb05, 0)`), sorted `arrange(desc(eb05))`. Both the displayed integers
  and the ordering move under D1.
- `articles/aems-analysis.qmd:183-185` — the methodology footer says scores are
  "GPS/EBGM (EB05 posterior lower bound) … computed live from the current processed
  dataset" and describes "four-quarter rolling windows," but **never mentions the
  across-quarter smoothing at all** — so even the method description is silent on
  the step that is currently broken.

The numbers are baked into the shipped `app/static/*.html` at render time against
the live July parquet (`v2026-07-08`, which carries the bug — `DECISION_LOG.md:3150,
3154`). So the inflation is live on the site today, not merely latent.

### Proposed change

Two tracks:

1. **Interim, unblocked, cheap:** add one honest sentence to the shipped FAERS
   articles' methodology footer (start with `articles/aems-analysis.qmd:183-185`)
   stating that EB05 values currently reflect a known smoothing artifact that
   inflates the estimate and that corrected values are pending. Re-render → rebuild.
   This is report-only and costs a sentence; it removes the "the site's own primer
   on *not* trusting raw scores quotes inflated scores without saying so" problem.
2. **Full, the actual step 24:** once D3 is settled (`docs/faers-data-refresh-steps-2026-11-19.md:36`
   — discard-and-rebuild vs keep the Oct-17 parquet is still open) and the corrected
   parquet is live, re-render all FAERS-derived published articles and audit every
   quoted EB05 value and ranking claim against the new numbers. The first sub-task of
   step 24 — *listing* which published articles quote FAERS EB05 — can be done now:
   the AEMS primer is confirmed; `shingles` / `covid_vaccine` / `christine_cotton`
   are VAERS analyses and need a one-pass check of whether their pipeline shares the
   same recursive-filter smoothing before they are cleared or included.

### Effort estimate

- Interim sentence + re-render + rebuild: ~30 min (needs the `nix develop` + Quarto
  path in `articles/DEPLOY-christine-cotton.md`).
- Full step-24 audit: ~2–3 h, but gated on the D3 decision and the signal-compute
  rebuild (external).

### Risk

Low for the interim note (prose only). The full audit is only as risky as the
parquet swap it follows, which is already governed by
`issues/inbound-change-protocol.md`. Main failure mode: re-rendering the `.qmd` but
forgetting to rebuild `static_site/` from the new `app/static/*.html`.

---

## 2. No published article carries an author-written chart description, and the site's own accessibility statement admits it

**Severity:** user-facing accessibility gap against a stated WCAG 2.1 AA target;
concrete and fixable with a pattern that already exists in the repo.

### Evidence

The site publishes an accessibility statement that targets WCAG 2.1 AA and lists
its own failures:

- `scripts/static_site_access.R:302-304` (rendered into `static_site/accessibility.html`
  at `:407-409`) — "Chart text alternatives are taken from the heading above the
  figure, **rather than from an author-written fig-alt**," "some article heat-map
  cells sit just under 4.5:1," and "there has not been a screen-reader pass."

The generated-from-heading fallback is exactly what you get when a figure has no
`fig-alt`, and none of the article sources set one:

- `grep -ci fig-alt` returns **0** for `articles/aems-analysis.qmd`,
  `articles/christine-cotton-vaers.qmd`, `shingles_vaccine_analysis.qmd`, and
  `covid_vaccine_vaers_analysis.qmd` — i.e. every currently-published article,
  including the featured AEMS primer.

The fix pattern is already demonstrated in the repo, so this is "apply the known
pattern," not new design:

- `articles/carbidopa-levodopa-b6-seizures.qmd:197` — a draft that already writes a
  real `#| fig-alt:` describing its line plot ("…sustained well above the signal
  threshold from 2022 through the latest quarter"). That is the template to copy
  into the shipped articles' figures.

### Proposed change

1. Add an author-written `#| fig-alt:` to each figure chunk in the four published
   article `.qmd` sources (model it on `carbidopa-levodopa-b6-seizures.qmd:197`),
   then re-render → rebuild. Clears the first known exception outright.
2. For the contrast exception, bump the failing heat-map cell palette in the
   offending article(s) to clear 4.5:1 (the statement scopes this to "older
   articles," so `shingles` / `covid_vaccine` are the likely culprits).
3. After both, update the corresponding lines in `scripts/static_site_access.R` so
   the accessibility statement no longer advertises a gap that has been closed.

Bundle this with the proposal-1 re-render so the articles are only re-rendered once.

### Effort estimate

~1–2 h: `fig-alt` text is mechanical per figure; the contrast change is a palette
tweak; both ride the same re-render. The screen-reader pass is a larger, separate
effort and is not proposed here.

### Risk

Low. `fig-alt` and palette edits touch rendering metadata and prose only, no data
or logic. Same re-render discipline as proposal 1.

---

## 3. CI never builds the production artifact, so the deployed link graph is still unvalidated — the builder's own guard can't fail a build

**Severity:** maintainability / consistency. This is the still-open half of
`agent-review-2026-07-29.md` #1/#3, re-raised with new evidence: the guard that was
added since then is non-fatal and CI does not invoke it.

### Evidence

- `.github/workflows/site-checks.yml:30` — the only CI step is `Rscript --vanilla
  scripts/check_site_consistency.R`. **CI never runs `build_static_site.R`.**
- `scripts/check_site_consistency.R` validates the registries against `app/static`
  and, for internal links, checks **only** `aems.html` and `methods.html` for
  draft-article hrefs (`:127-145`). The three large shipped article bodies
  (`christine_cotton.html`, `shingles.html`, `covid_vaccine.html`) are never
  scanned for dead same-site links, and neither is the full built link graph. The
  machine-access assertions in the same file (`:153-199`) are explicitly gated
  behind "after a local build" and are **skipped in CI** because `static_site/` is
  gitignored (`:153-157`).
- `scripts/build_static_site.R:525-568` — a `check_internal_links()` *was* added
  (the 2026-07-29 ask), but it emits `warning()` (`:559`), **not `stop()`** — a dead
  internal link never fails a build. And it runs only at the end of a local build
  (`:579`), which CI never performs.

Net: more than four months after the July review, the production artifact's internal
links have **zero fail-closed coverage** — the one guard that exists warns on a
developer's terminal and is invisible to CI.

### Proposed change

1. Add a second CI job to `site-checks.yml` that runs `build_static_site.R` (it
   needs `tibble`/`dplyr`/`stringr` + `python3` for the openapi/polish steps) so the
   machine-access assertions in `check_site_consistency.R:153-199` actually execute
   in CI, and the full built tree is link-checked.
2. Make `check_internal_links()` fail closed: `stop()` on genuinely dead slugs
   (`build_static_site.R:558-560`). Keep `warning()` only for ambiguous matches if
   needed. A build that ships a 404 to nginx should not exit 0.

If the Quarto/Python toolchain is too heavy for CI, the cheaper fallback is to port
the link scan into the base-R `check_site_consistency.R` so it covers all shipped
`app/static/*.html`, not just the two standalone pages.

### Effort estimate

- CI build job: ~1–1.5 h (R package + python setup in the workflow).
- `stop()` on dead links: ~15 min.
- Base-R fallback scan over all `app/static/*.html`: ~45 min.

### Risk

Low. Build-time/CI-only; no runtime or deploy-path change. The one caveat is that a
stricter check could surface pre-existing dead links on first run — which is the
point, and is report-only until someone acts on it.

---

### Summary

| # | Proposal | Type | Effort | Risk |
|---|----------|------|--------|------|
| 1 | Disclose/correct the ~1.43× EB05 inflation in published articles (step 24) | Correctness / user-facing | 30 min interim; 2–3 h full (gated on D3) | Low |
| 2 | Add author-written `fig-alt` + fix sub-4.5:1 heat-map cells on shipped articles | Accessibility / user-facing | 1–2 h | Low |
| 3 | Make CI build + fail-closed link-check the production static site | Maintainability / consistency | ~1.5 h | Low |
