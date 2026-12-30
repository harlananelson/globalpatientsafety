# Agent review — 2026-12-30

Weekly reflection for globalpatientsafety.com. Top 3 proposed improvements this
week, each anchored to specific files/lines. **Report-only** — nothing here is
deployed, and no files other than this one are modified.

## Scope and what has already shipped since the last review

Production is the static site (`scripts/build_static_site.R` → `static_site/` →
nginx), per `CLAUDE.md` and `articles/DEPLOY-christine-cotton.md`. The
novelty/search roadmaps (`NOVELTY_FILTER_ROADMAP.md`, `SEARCH_REDESIGN.md`) and
almost all of the recent `DECISION_LOG.md` entries target the **sibling**
`faers-mobi` repo (eb05/EWMA change, memory fix, bulk export, fatal-outcome
indication rule), which is not checked out here — not portal work, so not
re-proposed.

The three proposals in the last reflection (`issues/agent-review-2026-07-29.md`)
are **substantially resolved**, so they are not re-proposed:

- **#2 (Signal methods card)** — done. `app/logic/tools.R:24-25` now ships
  `"Signal methods", "live", "/methods"`.
- **#1 (dead draft links on AEMS) + #3 doc half** — done. No `app/static/*.html`
  links to any `draft` id (`carbidopa_levodopa_b6`, `glp1_alopecia`,
  `aav_gene_therapy_liver`) remain; `CLAUDE.md` is now static-site-first and lists
  `build_static_site.R`; VAERS is in the tool suite.

What did **not** land from #1/#3 is the automated guard that was supposed to keep
them fixed. That is Proposal 1 below, with new specifics.

---

## 1. The production artifact has no CI coverage, and the one dead-link guard that was added is a no-op

**Severity:** correctness/regression-prevention on the deployed surface. The exact
class of bug the July review found (a live page linking a `draft` id → 404) can
recur today and nothing would fail.

### Evidence

CI runs **only** the base-R consistency script and never builds the site:

- `.github/workflows/site-checks.yml` — the single job's only step is
  `Rscript --vanilla scripts/check_site_consistency.R`. `build_static_site.R` is
  never invoked in CI.

The dead-link check that was added to the builder since July **only warns** — it
never fails the build, contradicting its own header comment:

- `scripts/build_static_site.R:541-542` (header) claims: *"Fails hard on zero
  targets that look like article/standalone slugs (not anchors or assets)."*
- `scripts/build_static_site.R:576-585` (implementation) calls `warning(...)` and
  `cat("WARNING: ...")` only. There is no `stop()` and no non-zero exit. A dead
  internal link is printed and then **shipped**. The comment is inaccurate.

The second half of the consistency script — the machine-access marker checks — is
**dead code in CI**:

- `scripts/check_site_consistency.R:153-157` — if `static_site/index.html` does
  not exist, it prints `OK` and `quit(status = 0)` *before* reaching any of the
  marker checks at lines 159-199 (`Machine path:`, `LLM / API access`,
  `href="/pipeline"`, the `robots.txt`/`sitemap.xml`/`llms.txt`/`openapi.json`/
  `*.md` presence loop, the `/portfolio` ↔ `deploy/portfolio.live` coupling, etc.).
- `static_site/` is gitignored build output (see the comment at
  `check_site_consistency.R:149-152`), so in a fresh CI checkout `index.html` never
  exists and the early `quit(0)` **always** fires. Those ~40 lines of checks have
  never run on a push or PR; they only run after a developer builds locally.

Net: the registry ↔ `app/static` drift check is the *only* thing CI actually
enforces. The deployed bytes (dead links, missing machine-access files, a
`/portfolio` link shipped before `portfolio.live`) are validated by nobody.

This is the unfinished part of `issues/agent-review-2026-07-29.md` #3 ("give
production a test"). Status: **not done** — and now there is a guard present that
*looks* like coverage but isn't, which is worse than an obvious gap.

### Proposed change

1. Make the guard real: in `build_static_site.R:576-585`, keep the warning for
   local runs but `stop()` (non-zero exit) when `broken` is non-empty, or gate it
   on an env var (`GPS_STRICT_LINKS=1`) that CI sets.
2. Add a CI job to `site-checks.yml` that actually builds: install `tibble`,
   `dplyr`, `stringr` + `python3` (polish step), run
   `Rscript scripts/build_static_site.R`, then re-run
   `check_site_consistency.R` so the lines 159-199 marker block executes against a
   real `static_site/index.html`. The builder already fails on a broken
   `polish_html.py` (`build_static_site.R:490-492`), so the only new wiring is the
   toolchain + the strict-link flag.
3. Cheapest interim if the full build is too heavy for CI: port the `href="/id"`
   scan from `check_internal_links()` into `check_site_consistency.R` (base R, no
   build needed) so draft/dead links fail on PR without the Quarto/R package stack.

### Effort estimate

- Strict-link `stop()`: ~15 min.
- Interim base-R link scan in the consistency script: ~45 min.
- Full build job in CI (package install + run + re-check): ~1.5–2 hr incl. caching.

### Risk

Low. Changes are build/CI-time only; no runtime or deploy impact. The only risk is
a strict check failing a legitimate build — mitigated by keeping warn-only locally
and strict only under the CI flag.

---

## 2. The weekly article cadence has been stalled for ~5.5 months, frozen by the queue's own rule

**Severity:** the site's stated distinctive lane (a methodology article series) has
produced nothing new in almost half a year; a Friday idea-generation routine keeps
running into a frozen queue.

### Evidence

`articles/proposals/ARTICLE_QUEUE.md:6-8` locks the cadence: *"one article every
week, published on MONDAY (locked 2026-07-13). First publish: Monday 2026-07-20."*

The published set has not grown since then. From `app/logic/articles.R:17-49`, the
four `published` rows are `aems` (2026-07-14), `christine_cotton` (2026-06-13),
`shingles` (2026-05-12), `covid_vaccine` (2026-05-04). Today is 2026-12-30 — ~23
Mondays past the first-publish date, with **zero** additional published articles.

Three articles are drafted and stuck:

- `app/logic/articles.R:26-36` — `aav_gene_therapy_liver`, `glp1_alopecia`,
  `carbidopa_levodopa_b6` are all `status = "draft"`.
- `ARTICLE_QUEUE.md:56-58` marks all three *"Drafted — pending review +
  render/deploy"* since July.
- Their Quarto sources exist (`articles/aav-gene-therapy-liver.qmd`,
  `articles/glp1-alopecia.qmd`, `articles/carbidopa-levodopa-b6-seizures.qmd`) but
  **none has ever been rendered** to `app/static/<id>.html` — `app/static/` holds
  only `aems`, `christine_cotton`, `covid_vaccine`, `methods`, `shingles`.

The queue froze *itself*: `ARTICLE_QUEUE.md:12-15` says *"do NOT draft new articles
until this clears."* Meanwhile the Friday `gps-weekly-research` routine kept
producing idea batches (`articles/proposals/2026-07-03/-10/-17/-24-ideas.md`) that
pile up unused. The gate is a human one — Harlan's reMarkable approval
(`ARTICLE_QUEUE.md:16-18, 121-129`) — which a scheduled agent cannot and should not
bypass (publishing to a public-health site is deliberately human-gated).

### Proposed change

This is a flag, not a code fix, plus one in-scope, low-risk unblock:

1. **Decouple the freeze from the approval state.** The *"do not draft"* rule in
   `ARTICLE_QUEUE.md:12-15` was meant to avoid piling up drafts, but it has instead
   frozen the whole pipeline for 5.5 months behind one unresolved approval. Either
   lift it, or move the three stuck drafts to a separate "awaiting approval" bucket
   so new drafting can resume.
2. **Pre-render the three drafts now (safe).** Render each `.qmd` →
   `app/static/<id>.html` while leaving `status = "draft"`. The builder skips drafts
   (`build_static_site.R:76, 496`) and the consistency check rejects links to them
   (`check_site_consistency.R:127-145`), so nothing goes live. Publication then
   becomes a one-line `status` flip + rebuild on approval, instead of a Quarto
   render that needs the `nix develop` toolchain at approval time.
3. Surface the decision to Harlan: the cadence is the stalled item; the top of the
   live queue is the shingles live-vs-recombinant piece (`ARTICLE_QUEUE.md:70-78`).

### Effort estimate

- Flag + queue-doc restructuring recommendation: already captured here.
- Pre-rendering three drafts: ~30–45 min *if* a Quarto/R toolchain is available
  (not present in this cloud session — needs the local `nix develop` path).

### Risk

Low. Pre-rendering with `status = "draft"` cannot publish anything (builder +
consistency check both gate on `published`). The freeze change is editorial
process, not code.

---

## 3. Self-contained article pages are heavy (covid_vaccine.html = 4.8 MB) for a mobile-first audience

**Severity:** user-facing performance on public pages, on a brand whose own tools
are `*.mobi` (mobile-first). Not a correctness bug, but a concrete, measurable gap.

### Evidence

Built article pages embed every figure as base64, producing large single
documents (`app/static/`, measured today):

| Page | Size |
|---|---|
| `covid_vaccine.html` | 4.80 MB |
| `shingles.html` | 2.74 MB |
| `christine_cotton.html` | 1.56 MB |
| `aems.html` | 1.54 MB |
| `methods.html` | 1.51 MB |

`covid_vaccine.html` carries 9 `data:...;base64` URIs; the three largest decode to
~743 KB, ~665 KB and ~498 KB of embedded raster PNG — i.e. the plots alone are the
bulk of the 4.8 MB. There are no plotly/htmlwidget blobs (0 `plotly` refs), so this
is purely high-DPI static images inlined by Quarto's `embed-resources`. The page is
served whole by nginx on first paint with no lazy-loading.

`scripts/polish_html.py` already post-processes each page (alt text, header ids,
focusable code) but does nothing about image weight.

### Proposed change

Pick one; all are report-only recommendations:

1. **Cheapest, in the source:** lower `fig-dpi` and/or set `fig-format: png` with
   compression (or `webp`) in the article `.qmd` front matter / a shared
   `_quarto.yml`, then re-render. Dropping plot DPI from the Quarto default (300) to
   ~150 typically cuts embedded-PNG weight by 3–4× with no visible loss at screen
   size.
2. **Post-process:** extend `polish_html.py` to detect oversized base64 PNGs, decode,
   downscale/recompress (Pillow), and re-inline — keeps the self-contained model
   while capping per-image bytes. More code, touches the build path.
3. **Externalize:** render with `embed-resources: false` so figures become separate
   files under `static_site/` and the browser can cache/lazy-load them. Changes the
   deploy shape (more files to rsync) and the single-file-portability property, so
   this is the most invasive.

Recommend #1 (covid_vaccine first, as the worst offender). Re-rendering needs the
Quarto toolchain, which is not in this cloud session — hence report-only.

### Effort estimate

- #1 (DPI/format + re-render the heaviest 2 pages): ~30–45 min on a machine with
  the `nix develop` + Quarto path.
- #2 (Pillow pass in `polish_html.py`): ~2–3 hr incl. testing.

### Risk

Low–medium. #1 risks slightly softer plot text if DPI is set too low — verify the
re-rendered page visually before deploy. #2/#3 change the build output and want a
careful diff of `static_site/` before the next rsync.

---

### Summary

| # | Proposal | Type | Effort | Risk |
|---|----------|------|--------|------|
| 1 | Make the dead-link guard fail (not warn) and give the static site real CI coverage | Correctness / regression-prevention | 15 min–2 hr | Low |
| 2 | Unfreeze the stalled weekly article cadence; pre-render the 3 stuck drafts | Stalled roadmap / editorial | ~45 min (needs Quarto) | Low |
| 3 | Shrink heavy article pages (covid_vaccine.html 4.8 MB) for mobile | User-facing performance | 45 min–3 hr (needs Quarto) | Low–Med |
