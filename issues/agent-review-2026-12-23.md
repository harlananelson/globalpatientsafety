# Agent review — 2026-12-23

Weekly reflection for globalpatientsafety.com. Top 3 proposed improvements this
week, each anchored to specific files/lines or DECISION_LOG entries.
**Report-only** — nothing here is deployed, and no file other than this one is
modified.

## Scope and what changed since the last review

The repo has moved well past the July agent reviews (`issues/agent-review-2026-07-*.md`).
The Rhino/Shiny portal those reviews critiqued was archived on 2026-07-30
(`DECISION_LOG.md:2008`, "Retired Rhino app archived to `archive/rhino-app/`").
What remains under `app/` is static-site input only (`app/logic/{articles,tools}.R`,
`app/static/*.html`), read by `scripts/build_static_site.R`. The production surface
today is the static site **plus** two machine-access services served at runtime on the
VPS — `/pipeline` (`scripts/gps_pipeline.py`, 51 KB) and `/portfolio`
(`scripts/gps_portfolio.py`, 69 KB) — and the generated machine-access files
(`llms.txt`, `openapi.json`, `/api`, `/mcp`, `/setup`, the `.md` twins) built by
`scripts/static_site_access.R`.

**Status of prior findings (not re-proposed):**

- July 2026-07-22 #1 / 2026-07-29 #1 (dead `carbidopa`/`glp1` links on the live AEMS
  page): **resolved.** `app/static/aems.html` now links only to `/christine_cotton` and
  `/methods`, both live (verified by grep). `scripts/check_site_consistency.R:127-145`
  now hard-fails CI on any draft-article href in `aems.html`/`methods.html`.
- July #2 ("Signal methods — Coming soon" card): **resolved.** `app/logic/tools.R:24-25`
  is now `status = "live", url = "/methods"`.
- July #3 (reconcile CLAUDE.md / CI with the static site; decide the Rhino app's fate):
  **mostly resolved** — app archived, CLAUDE.md rewritten. The "give production a test"
  sub-point is *not* resolved and is re-raised with new, now-stronger reasoning in
  proposal #1 below (the production surface has since shifted to the Python services,
  which now ship their own passing test suites that CI still never runs).
- The novelty/search roadmaps (`NOVELTY_FILTER_ROADMAP.md`, `SEARCH_REDESIGN.md`) target
  the sibling `faers-mobi` / `aers-mobi` / `signal-compute` repos, not this clearing-house
  repo, so they are out of scope here.

---

## 1. The production machine-access services ship 61 passing tests that CI never runs; the builder and its machine-access validation never execute in CI either

**Type:** correctness / maintainability. **Severity:** the two most complex,
runtime-facing pieces of the site have zero automated coverage on push/PR.

### Evidence

CI is a single job:

- `.github/workflows/site-checks.yml` has one job, `static-site-consistency`, whose only
  run step is `Rscript --vanilla scripts/check_site_consistency.R`. That drop to a single
  base-R job was a deliberate reduction when `rhino-test.yml` was renamed on 2026-07-30
  (`DECISION_LOG.md:2008`, "`rhino-test.yml` → `site-checks.yml` with the `main` … job
  dropped; only the base-R consistency check remains"). The Python services were built
  *after* that, and their tests were never wired in.

Three Python test suites exist in `scripts/` and all pass locally (verified this run):

- `scripts/test_gps_pipeline.py` — `Ran 18 tests … OK`
- `scripts/test_gps_portfolio.py` — `Ran 39 tests … OK`
- `scripts/test_check_data_freshness.py` — `Ran 4 tests … OK`

That is 61 passing tests covering the `/pipeline` and `/portfolio` request handlers
(query parsing, the 400/502/503 contract, brief/JSON/HTML formatting, the portfolio cache
states) and the weekly data-freshness cron — none of which runs on any push or PR.

The consistency check that *does* run also does not exercise the machine-access surface in
CI. `scripts/check_site_consistency.R:153-157` short-circuits (`static_site/ not present …`
then `quit(status = 0)`) whenever `static_site/index.html` is absent — which it always is in
a fresh CI checkout, since `static_site/` is gitignored build output and
`build_static_site.R` is **not** run in CI. So the entire machine-access validation block
(`check_site_consistency.R:158-199`: the homepage machine-access markers, the portfolio
link/`portfolio.md` gating, the required `openapi.json`/`llms.txt`/`api.md`/`mcp.md`/… file
set, and the "openapi.json must describe `/pipeline`" assertion) is dead code in CI. And
because the builder never runs, the `openapi.json` merge — which shells out to
`gps_pipeline.openapi_spec()` + `gps_portfolio.openapi_path()`
(`scripts/static_site_access.R:130-146`) — is never exercised anywhere automated. A syntax
error or signature change in either Python module would pass CI green and only surface on
the VPS at deploy/serve time.

### Proposed change

Add a second CI job (and, ideally, a build step) to `site-checks.yml`:

1. **`python-tests`** — `actions/setup-python`, then
   `cd scripts && python3 -m unittest test_gps_pipeline test_gps_portfolio test_check_data_freshness`.
   The suites are self-contained ("No ClinicalTrials.gov calls" / "No openFDA or faers.mobi
   calls" per their docstrings), so they need no network and no secrets.
2. **Build-and-validate** (optional, higher value) — install the builder's R deps
   (`tibble`, `dplyr`, `stringr`) + `python3`, run `Rscript scripts/build_static_site.R`,
   then `Rscript --vanilla scripts/check_site_consistency.R` again **with `static_site/`
   present**, so the 158-199 block actually fires and the `openapi.json` merge is exercised.
   If the R toolchain is too heavy for CI, at minimum run a `python3 -c "import gps_pipeline,
   gps_portfolio; gps_pipeline.openapi_spec(); gps_portfolio.openapi_path()"` smoke step.

### Effort estimate

~30 min for job #1 (the tests already exist and pass). ~1–1.5 hr for job #2 if the R deps
are added to CI; ~15 min for the import-smoke fallback.

### Risk

Very low. Additive CI only; no runtime or deploy change. Worst case is a newly-added job
exposing a pre-existing failure — which is the point. Job #2 is the only one that needs an R
install in CI; the import-smoke fallback avoids that entirely.

---

## 2. The Portfolio weekly refresh is still wired to the retired ~1,800-call serial path, and its timer stays disabled — even though the bulk export built to unblock it is live and its consumer is already implemented

**Type:** stalled roadmap item with a clear next step. **Severity:** the weekly
auto-refresh of the live `/portfolio` cache is effectively off, so the data silently ages.

### Evidence

The bulk `/signals/export` was requested precisely so Portfolio could stop making one
faers.mobi call per ingredient: "That is about 1,800 serial calls with a 2 s pause … A
weekly refresh would repeat the full load on faers.mobi every Sunday, so the timer stays
disabled until this export exists" (`issues/signals-bulk-export-2026-11-18.md`). It shipped
and merged (faers-mobi #119, `DECISION_LOG.md:3141` "#119 verified and merged"), the switch
was decided (`DECISION_LOG.md:3230`, "D5 decided: switch Portfolio to the bulk export"), and
an export has since been downloaded successfully (`DECISION_LOG.md`, 2026-12-06 entry:
`export-2026-12-06/`, sha256 `75699f2f…`, 337,533 rows).

The consumer side is **already implemented** in this repo:

- `scripts/gps_portfolio.py:1022` `refresh_export()` — "Fill every drug from one export
  download. A bad export changes nothing."
- `scripts/gps_portfolio.py:799` `fetch_export()` — validates meta, `min_n`, sha256 and row
  count before use; raises `UpstreamError` (and changes nothing) if the export is
  rebuilding/partial/stale.
- `scripts/gps_portfolio.py:1564-1565` the `--export` flag ("With `--refresh`: fill from one
  faers.mobi bulk export download") and `:1581-1586` the `--refresh --export` dispatch.

But the deployed unit still runs the **old serial path**:

- `deploy/gps-portfolio-refresh.service` `ExecStart=… gps_portfolio.py --refresh
  --cache-dir /var/cache/gps-portfolio --pause 2 --max-age-days 30` — no `--export`, so it
  calls `refresh()` (`gps_portfolio.py:756`), i.e. one faers.mobi call per ingredient. Its
  comment still reads "Serial, 2 s between calls … A full first fill is ~1,800 ingredient
  sets, roughly 3 hours."
- `deploy/gps-portfolio-refresh.timer` is **not** enabled, its comment still citing exactly
  the load the export removed: "Not enabled by default: the first full fill is ~3 hours of
  serial load on faers.mobi."

So the one blocker named in the handshake ("the timer stays disabled until this export
exists") has been cleared in code and on faers.mobi, but the deploy units were never updated
to use it, and the cache's weekly refresh is still off.

### Proposed change

1. In `deploy/gps-portfolio-refresh.service`, change `ExecStart` to use the export fill:
   `… gps_portfolio.py --refresh --export --cache-dir /var/cache/gps-portfolio` (drop
   `--pause`/`--max-age-days`, which are serial-mode knobs irrelevant to a one-download
   fill), and update the `[Service]` comment from "Serial, 2 s between calls … ~3 hours" to
   describe a single validated download.
2. Update the `deploy/gps-portfolio-refresh.timer` comment and enable it (the deploy step:
   `systemctl enable --now gps-portfolio-refresh.timer` on the VPS).

### Effort estimate

~20 min to edit the two unit files and comments. Enabling the timer and a first live
run are a deploy action (out of scope for this report; Harlan runs it).

### Risk

Low-to-moderate, and self-limiting. `fetch_export()` already fails safe — a rebuilding or
stale export raises `UpstreamError` and "changes nothing" rather than writing a bad cache.
The real caveat is export reliability: `/signals/export` returned 503 during rebuilds on
2026-12-06 (`DECISION_LOG.md`, 2026-12-06 entry, "/signals/export still 503; rebuilds
exceeded the memory cap") before the memory fix landed. So: confirm `/signals/export` is
reliably current, run one manual `--refresh --export` against the live cache and diff it
against the current cache, then enable the timer.

---

## 3. REDESIGN_FRONTEND.md is a stalled roadmap that now actively misdirects contributors — it is built on the archived Rhino app and a superseded monetization plan

**Type:** stalled roadmap item / doc correctness. **Severity:** a documented trap for the
next contributor — and this repo runs *weekly agent reviews*, so stale roadmaps mislead
agents specifically, which has already happened here.

### Evidence

`REDESIGN_FRONTEND.md` is still labelled "**Status:** Draft — 2026-05-03"
(`REDESIGN_FRONTEND.md:3`) and reads as a live product spec, but every pillar has since been
overtaken:

- **It targets the archived Shiny app.** The patient medication-input tool — the "Build
  First" centerpiece (`REDESIGN_FRONTEND.md:32`) — is specified as "a new tab in the
  globalpatientsafety Rhino app or as a standalone Shiny module"
  (`REDESIGN_FRONTEND.md:282`), with Shiny `textInput`/`renderUI`/`downloadHandler`
  implementations (`REDESIGN_FRONTEND.md:269-283`). That app was retired and archived on
  2026-07-30 (`DECISION_LOG.md:2008`); `CLAUDE.md` now states "There is no
  `shiny::runApp()` / `rhino::app()` path any more."
- **Its monetization sequence is superseded.** `REDESIGN_FRONTEND.md:230-265` lays out a
  Stripe "~$4.99" one-time AI report (Phase 2) and a later subscription tier. The actual
  plan since 2026-09-10 is a "**$750 signal brief** (not a $5 PDF)" with public search free
  (`DECISION_LOG.md:2488`, "Monetization plan (Commercial Level 0 is in force)").
- **Its three-audience `/for/patients|researchers|pharma` nav never shipped.** The live site
  pivoted to a machine/LLM-access model instead (`/pipeline`, `/portfolio`, `/api`, `/mcp`,
  `/setup`, `llms.txt`, `openapi.json` — `scripts/static_site_access.R`), which
  `REDESIGN_FRONTEND.md` does not mention at all.

This is not hypothetical drift. The 2026-07-30 archive entry records that "Four consecutive
agent reviews … spent their findings on a surface that serves no traffic"
(`DECISION_LOG.md:2008`), and the most recent prior review's closing note treated this very
file as a live roadmap and recommended "adopt the spec's tagline and add the patient landing
hero" (`issues/agent-review-2026-07-22.md:196-205`) — i.e. an agent was one step from
proposing work against the now-archived app. A 14 KB "Draft" spec with no superseded marker
is the mechanism that keeps producing those wasted findings.

### Proposed change

Add a short status banner at the top of `REDESIGN_FRONTEND.md` marking it **Superseded —
<date>**, with one or two lines pointing to what replaced it: the machine-access direction
(`scripts/static_site_access.R` / `/api` / `/mcp` / `llms.txt`) and the current monetization
entry (`DECISION_LOG.md` 2026-09-10 and the private business plan it names). Keep the body as
historical context, or move the file under a `docs/archive/` (or `archive/`) path the way the
Rhino app was archived. Either way the first screen must tell a reader it is not current.
(Note: this is a product-direction judgment — if the three-audience / patient-tool vision is
genuinely still intended, the right fix is instead to re-date it and re-scope it onto the
static + machine-access architecture, not the archived Shiny app.)

### Effort estimate

~15 min for the superseded banner + pointers; ~30 min if the file is relocated and
back-references are updated.

### Risk

Very low. Documentation only; no code, build, or deploy impact. The only judgment call is
confirming with Harlan that the redesign is in fact abandoned rather than merely paused.

---

## Smaller fix noted in passing (not one of the three)

On the homepage the featured article is also rendered as the first "Recent articles" card,
so the current featured piece (`aems`) appears twice within one screen. `featured` is
`published |> filter(featured == TRUE) |> slice(1)` (`scripts/build_static_site.R:77`,
rendered at `:325-338`), while `recent_articles <- published |> arrange(desc(date)) |>
head(3)` (`:345`) does not exclude it, and `aems` (2026-07-14) is the newest published row.
One-line fix: drop the featured id from `recent_articles` (e.g. `published |>
filter(id != featured$id[1]) |> arrange(desc(date)) |> head(3)`, guarded for the
no-featured case). ~5 min, very low risk; flagged here so it isn't lost.

---

### Summary

| # | Proposal | Type | Effort | Risk |
|---|----------|------|--------|------|
| 1 | Run the 61 passing Python service tests in CI; build + validate the machine-access surface | Correctness / maintainability | ~30 min–1.5 hr | Very low |
| 2 | Switch the Portfolio refresh unit to `--refresh --export` and enable the (currently disabled) weekly timer | Stalled roadmap item | ~20 min + deploy | Low–moderate (confirm export is current) |
| 3 | Mark REDESIGN_FRONTEND.md superseded — it is built on the archived Rhino app + a superseded monetization plan | Stalled roadmap / doc correctness | ~15–30 min | Very low |
