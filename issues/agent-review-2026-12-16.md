# Agent review — 2026-12-16

Weekly reflection for globalpatientsafety.com. Top 3 proposed improvements this
week, each anchored to specific files/lines. **Report-only** — nothing here is
deployed, and no file other than this one is modified.

## Scope and what is deliberately *not* re-proposed

Production is the **static site** (`scripts/build_static_site.R` → `static_site/`
→ nginx), per `CLAUDE.md`. The novelty-filter / search / EB05-prior work in
`NOVELTY_FILTER_ROADMAP.md`, `SEARCH_REDESIGN.md`, and the Nov–Dec `DECISION_LOG`
EB05/EWMA/`safetysignal`-0.3.0 thread all target the **sibling** `faers-mobi` /
`signal-compute` repos, not this portal, so they are out of scope here (the live
"EB05 inflation ×1/0.7 until the fix deploys" issue is a faers-mobi deploy
problem, not a file in this repo).

The four prior `issues/agent-review-2026-07-*.md` reports have **largely shipped**
and are not re-proposed: the Signal-methods card is now `live → /methods`
(`app/logic/tools.R:24`), `CLAUDE.md` was rewritten around the static site, CI is
now `site-checks.yml` (the `check_site_consistency.R` gate, not the retired
`rhino-test.yml`), the standalone-nav coupling exists
(`build_static_site.R:92-96,186-196`), and a draft-link guard was added
(`check_site_consistency.R:127-145`). Items 1 and 2 below are **new instances in
different files**, re-opened by work that landed *after* those July fixes (the
2026-11-17 `/portfolio` + machine-access deploy); they are not the same findings.

The three **draft** articles (`app/logic/articles.R:26,29,33`) are intentionally
human-gated on reMarkable approval (`articles/proposals/ARTICLE_QUEUE.md:12-18`),
so "publish them" is not an agent action and is not proposed.

---

## 1. The CI dead-link guard covers only 2 of the 6 built HTML pages; the builder's full link check never runs in CI and only warns

**Severity:** user-facing correctness; latent today, but it is the exact failure
mode (a live page linking a `draft` id → 404) that `agent-review-2026-07-29` #1
was opened for, and the guard that was added to prevent recurrence does not cover
most of the site.

### Evidence

The only dead-link guard that runs in CI is in `check_site_consistency.R`
(invoked by `.github/workflows/site-checks.yml`). It scans for `href` to a
`draft` article id, but only over two hard-coded pages:

- `scripts/check_site_consistency.R:128` — `standalone <- c("aems.html", "methods.html")`
- loop at `scripts/check_site_consistency.R:127-145` iterates only that vector.

The three **published article** pages are never scanned: `app/static/christine_cotton.html`,
`app/static/covid_vaccine.html`, `app/static/shingles.html` (published rows at
`app/logic/articles.R:37,45,41`). These are hand-authored Quarto documents — the
same class of page the AEMS article was when it shipped links to
`carbidopa_levodopa_b6` / `glp1_alopecia` in July. A published article that
cross-links a draft id (or any not-built slug) passes CI today and 404s in
production.

The builder *does* have a fuller check, but it cannot catch this in CI:

- `scripts/build_static_site.R:525-568` `check_internal_links()` scans **all**
  built HTML, but emits only `warning()` (`:559`), never `quit(status = 1)`.
- `site-checks.yml` runs **only** `check_site_consistency.R` — it never runs
  `build_static_site.R`, so `check_internal_links()` is not exercised by CI at
  all. The production artifact (`static_site/`) has no automated link coverage.

Verified latent, not active: `grep -rE 'carbidopa_levodopa_b6|glp1_alopecia|aav_gene_therapy_liver' app/static/`
returns nothing today, so no page currently links a draft — this is a gap to
close before it bites, not a live 404.

### Proposed change

Pick one (first is smallest):

1. In `check_site_consistency.R:128`, widen the scanned set to every built page:
   `c(paste0(published$id, ".html"), "aems.html", "methods.html")` (and optionally
   `index.html` / `articles.html` when a built `static_site/` is present). Keeps
   the base-R-only, no-build CI contract the file documents at its top.
2. Or make `build_static_site.R:558-567` a hard failure (`quit(status = 1)` /
   `stop()`), and add a second CI job that runs the builder so
   `check_internal_links()` actually gates. Higher fidelity (checks the real
   emitted tree, catches dead `/pipeline`-style links too) but needs the R build
   deps in CI.

### Effort estimate

Option 1: ~30–45 min (one vector + a published-id loop; the scan logic already
exists). Option 2: ~1–1.5 h (new CI job + build deps).

### Risk

Low. Build-time/CI-only; no runtime or deploy impact. Option 1 stays within the
existing base-R CI guarantee.

---

## 2. CLAUDE.md is silent on the `/pipeline` + `/portfolio` pages and the entire machine-access (LLM/API) surface that the builder now generates and CI now requires

**Severity:** maintainability / doc-consistency — a trap for the next agent, of
the same class `agent-review-2026-07-29` #3 fixed for the Shiny retirement,
re-opened by the 2026-11-17 `/portfolio` + machine-access deploy
(`DECISION_LOG.md` entry `2026-11-17 — Portfolio safety deployed`).

### Evidence

`build_static_site.R`'s run-all now produces a whole machine-access subsystem
that `CLAUDE.md` never mentions:

- `scripts/build_static_site.R:577-578` — `source(".../scripts/static_site_access.R")`
  then `build_machine_access()`.
- `scripts/static_site_access.R:330-440` `build_machine_access()` writes
  `robots.txt`, `sitemap.xml`, `llms.txt`, `openapi.json`, `api.md`, `api.html`,
  `mcp.md`, `chatgpt.md`, `accessibility.{md,html}`, `pipeline.md`, and (when
  live) `portfolio.md`. `openapi.json` is **generated from the Python modules**
  `scripts/gps_pipeline.py` + `scripts/gps_portfolio.py`
  (`static_site_access.R:127-142`).
- CI hard-fails if any of them are missing: `scripts/check_site_consistency.R:185-199`
  requires `robots.txt, sitemap.xml, llms.txt, openapi.json, api.md, chatgpt.md,
  mcp.md, methods.md, pipeline.md, accessibility.html, api.html` and that
  `openapi.json` describes `/pipeline` (and `/portfolio` when live).
- `/portfolio` is currently **live**: `deploy/portfolio.live` exists (0-byte gate
  file), so `PORTFOLIO_LIVE` is TRUE (`build_static_site.R:42`), the homepage and
  nav link `/portfolio` (`:175-184,349,210`), and the gate is enforced by
  `check_site_consistency.R:175-184`.

Yet `CLAUDE.md` contains **zero** mentions of `portfolio`, `llms.txt`, `openapi`,
`machine`, `static_site_access`, `build_machine_access`, or `accessibility`
(counted directly). Its "Key Files" table lists only `build_static_site.R`,
`articles.R`, `tools.R`, `app/static/<id>.html`, `check_site_consistency.R`,
`site-checks.yml`, and `archive/`. Its "Build & deploy" bullets describe the
builder as emitting "index, articles grid, article pages, standalone nav pages"
and "nav links for standalone pages (`/methods`, `/aems`)" only. Every one of
`CLAUDE.md`'s five "pipeline" hits refers to the **sibling** `faers-pipeline`
Python project / data paths (`CLAUDE.md:70,75,84,85,163`), **not** the portal's
own `/pipeline` route.

Consequence: a future agent editing this site would not know the LLM/API surface
exists, that `openapi.json` is derived from two Python modules (and must stay in
sync), that `/pipeline` and `/portfolio` are served pages, or that
`deploy/portfolio.live` is the switch controlling whether `/portfolio` links ship
— and would be surprised when CI fails on a missing machine-access file.

### Proposed change

Edit `CLAUDE.md` only (report-only; I am not modifying it here):

1. Add `scripts/static_site_access.R` (+ `build_machine_access()`) to the Key
   Files table and to the "The builder:" bullet list.
2. Add a short "Machine-access / LLM-API surface" subsection listing the
   generated files and noting `openapi.json` is built from `gps_pipeline.py` +
   `gps_portfolio.py`, so those two modules are the source of truth for the API
   schema.
3. Document the `/pipeline` and `/portfolio` routes and the `deploy/portfolio.live`
   gate (built + linked only when that file exists), mirroring
   `build_static_site.R:38-42`.

### Effort estimate

~30 min, documentation only.

### Risk

None — doc-only, no code/build/deploy change.

---

## 3. A stale 4.8 MB Quarto render byproduct is tracked at the repo root, divergent from the production copy the builder reads, and two article sources sit at the root against the `articles/` convention

**Severity:** repo hygiene + source-of-truth ambiguity; small, high-leverage.

### Evidence

- `covid_vaccine_vaers_analysis.html` is tracked at the repo root at **4,803,011
  bytes** — the second-largest tracked file in the repo (after the production
  `app/static/covid_vaccine.html` at 4,803,647 bytes). The two are **different
  files** (`cmp` reports DIFFERENT), so the root copy is a divergent, orphaned
  render.
- The builder only ever reads `app/static/covid_vaccine.html` (the `covid_vaccine`
  published row, `app/logic/articles.R:45`; consumed at
  `build_static_site.R:480-486`). Nothing in the live build path references the
  root file: `grep -rE 'covid_vaccine_vaers_analysis|shingles_vaccine_analysis'`
  across `*.R/*.sh/*.py/*.md` hits **only** archived, retired code
  (`archive/rhino-app/app/view/article_shingles.R:4`). So the root 4.8 MB HTML is
  pure byproduct carried in git history for no live consumer.
- Layout inconsistency: every current article source lives under `articles/`
  (`articles/christine-cotton-vaers.qmd`, `aems-analysis.qmd`,
  `carbidopa-levodopa-b6-seizures.qmd`, `glp1-alopecia.qmd`, …), but the two
  published analyses' sources sit at the **repo root**:
  `covid_vaccine_vaers_analysis.qmd` (19 KB) and `shingles_vaccine_analysis.qmd`
  (17.9 KB). `CLAUDE.md`'s "Adding a published article" step says "render Quarto →
  `app/static/<id>.html`" but does not explain the root→`app/static` rename, nor
  why these two differ from the `articles/` convention.

### Proposed change

Report-only (I am not modifying these files here):

1. Stop tracking the raw render byproduct: `git rm --cached
   covid_vaccine_vaers_analysis.html` and add a root `*_vaers_analysis.html`
   ignore to `.gitignore` (the production copy is `app/static/covid_vaccine.html`;
   the root HTML has no live consumer). Removes ~4.8 MB of divergent blob from the
   working tree.
2. Decide the canonical source location: either move
   `covid_vaccine_vaers_analysis.qmd` + `shingles_vaccine_analysis.qmd` under
   `articles/` to match the id→source convention, or add one line to `CLAUDE.md`
   recording that these two legacy sources live at the root and render to
   `app/static/{covid_vaccine,shingles}.html`.

### Effort estimate

~20–30 min. Before moving the `.qmd`s, confirm the archived reference
(`archive/rhino-app/.../article_shingles.R:4`) is the only path dependency (it is,
and it is retired per `archive/rhino-app/README.md`).

### Risk

Low. Untracking the root HTML is safe because the builder reads `app/static/`, not
the root. Moving the `.qmd`s is the only step touching a (retired) path reference —
left as a decision, not bundled with the untrack.

---

## Summary

| # | Proposal | Type | Effort | Risk |
|---|----------|------|--------|------|
| 1 | Widen CI dead-link/draft guard to all built pages (or hard-fail the builder's link check in CI) | Correctness / CI | ~30–45 min | Low |
| 2 | Document the `/pipeline` + `/portfolio` routes and the machine-access/LLM-API surface in CLAUDE.md | Doc consistency / maintainability | ~30 min | None |
| 3 | Untrack the 4.8 MB orphaned root `covid_vaccine_vaers_analysis.html`; reconcile root-vs-`articles/` source layout | Repo hygiene / consistency | ~20–30 min | Low |
