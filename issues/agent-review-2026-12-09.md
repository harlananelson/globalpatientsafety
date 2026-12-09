# Agent review — 2026-12-09

Weekly reflection for globalpatientsafety.com. Top 3 proposed improvements this
week, each anchored to specific files/lines. **Report-only** — nothing here is
deployed, and no files other than this one are modified.

### Scope and what is already resolved

Production is the static site (`scripts/build_static_site.R` → `static_site/` →
nginx); `app/` is static-site input and the Rhino portal is archived
(`archive/rhino-app/`, CLAUDE.md). The July review cycle
(`issues/agent-review-2026-07-{08,15,22,29}.md`) is now **largely resolved**, so
none of it is re-proposed:

- `christine_cotton` reachability / dead "Read" links — the AEMS page now links
  only to published/standalone targets (`/christine_cotton`, `/methods`); verified
  no draft hrefs in `app/static/{aems,methods}.html`.
- "Signal methods" card stuck on *Coming soon* — fixed; `app/logic/tools.R:24-25`
  is now `status = "live"`, `url = "/methods"`.
- CLAUDE.md architecture drift — fixed; CLAUDE.md now leads with "Production front
  end is the static site" and documents the builder.
- Rhino CI testing the retired app — fixed; `.github/workflows/rhino-test.yml` is
  gone, replaced by `site-checks.yml`.
- Nav coupling to built pages — fixed; `build_static_site.R:88-96,186-196` emit
  `/methods` and `/aems` nav links only when the HTML exists.

The two large roadmaps the prompt names (`SEARCH_REDESIGN.md`,
`NOVELTY_FILTER_ROADMAP.md`) target the **sibling** `faers.mobi`/`aers.mobi`
repos, not this portal (`SEARCH_REDESIGN.md:1` "faers.mobi Signal Search
Redesign"; `NOVELTY_FILTER_ROADMAP.md:1` "aers.mobi / faers.mobi"). They cannot
be actioned from this repo, so they are out of scope here, consistent with prior
weeks. `REDESIGN_FRONTEND.md` (the May 2026 three-audience patient-tool spec) is a
this-repo roadmap but has been effectively superseded: the site evolved toward a
machine/LLM-access surface (`/pipeline`, `/portfolio`, `llms.txt`, `mcp.md`,
`openapi.json`) rather than the `/for/{patients,researchers,pharma}` structure. It
is noted below, not proposed, because resurrecting it is a product-direction
decision for Harlan, not a small high-leverage fix.

The three picks below are all new this cycle.

---

## 1. The "Machine path:" sentence pollutes every page's `<meta name="description">`; article pages get a description that is *only* the machine sentence

**Severity:** user-facing (search-result snippets on the public marketing face);
site-wide; a regression introduced by the 2026-10 machine-access handshake.

### Evidence

The human-visible SEO description of every page now leads with (or consists
entirely of) an API-syntax sentence.

- **Builder pages (index, articles index).** `scripts/build_static_site.R:112-117`
  defines `MACHINE_SENTENCE` = `"Machine path: GET /pipeline?sponsor= on this
  site, and GET https://faers.mobi/signals for FAERS signals."`. `site_head()` then
  prepends it to the real description:
  - `build_static_site.R:120-121` — `desc <- paste(MACHINE_SENTENCE, description)`
  - `build_static_site.R:129` — `<meta name="description" content="%s">` using `desc`

  So the homepage's Google snippet begins `"Machine path: GET /pipeline?sponsor=
  on this site, and GET https://faers.mobi/signals for FAERS signals. Open tools
  for pharmacovigilance..."` — the human description (`build_static_site.R:337`) is
  pushed past the ~155-char snippet cutoff.

- **Article and standalone pages (worse).** `scripts/polish_html.py:26` injects a
  **second** `<meta name="description">` whose content is *only* the machine
  sentence — with no article title or subtitle:
  ```python
  HEAD_LINKS = """<meta name="description" content="Machine path: """ + MACHINE_PATHS + """ on this site, and GET https://faers.mobi/signals for FAERS signals.">
  ```
  `inject_head()` (`polish_html.py:106-111`) appends this block just before
  `</head>` on every page run through `finish_quarto()`
  (`build_static_site.R:466-475`, i.e. all published articles + `aems`/`methods`).
  Its only idempotency guard is `if 'rel="service-desc"' in text` — it does not
  check whether a description already exists, so a page can end up with two
  description tags (any Quarto-emitted one plus this one), and a page with no
  Quarto description is left with the machine sentence as its sole description.

- **The human copy that should be there already exists and is unused for this.**
  Every article carries a rich one-paragraph `subtitle` in `app/logic/articles.R`
  (e.g. `articles.R:38-39` christine_cotton; `:22-23` aems). That text is the
  natural meta description and the articles grid already renders it
  (`build_static_site.R:262`), but it never reaches the article page's own
  `<meta name="description">`.

Machines are already served by dedicated, non-`description` channels that remain
untouched by this proposal: `llms.txt`, the on-page LLM banner
(`build_static_site.R:169-181`), the `/api` and `/mcp` pages, `openapi.json`, and
`rel="alternate" type="text/markdown"` twins. The `<meta name="description">` tag
is the one place that is specifically the *human* search snippet, and it is the
one being overwritten.

### Proposed change

1. Make `<meta name="description">` human-first everywhere:
   - `build_static_site.R:120-121` — stop prepending `MACHINE_SENTENCE`; use the
     human `description` alone.
   - `polish_html.py` — pass the article's `subtitle` into the script (it already
     takes `page` as `argv[2]`; add an optional description arg from
     `build_static_site.R:466-490`, defaulting to the site tagline for standalone
     pages) and emit that as the description instead of the machine sentence; skip
     injecting a description if one already exists.
2. Keep machine discoverability without stealing the description tag: if the
   handshake still wants an in-`<head>` machine pointer, emit it as a distinct tag
   (e.g. `<meta name="x-machine-access" content="...">`) rather than
   `name="description"`. The llms.txt / banner / openapi paths already cover the
   documented 2026-10-10 handshake, so this may be droppable entirely — confirm
   against the handshake decision in `DECISION_LOG.md` before removing.

### Effort estimate

~45-60 min: a one-line change in `site_head()`, a small signature change in
`polish_html.py` + its two call sites in `build_static_site.R`, rebuild, and a
`grep '<meta name="description"' static_site/*.html` spot-check. Pure build-time;
no deploy in this PR.

### Risk

Low. Build-time only, reversible. The one thing to verify on rebuild is that
articles end up with exactly one description tag and that it is the human subtitle
(the current double-tag ambiguity is itself part of what this fixes). Confirm the
handshake decision does not contractually require the sentence to live in
`name="description"` specifically before deleting it from there.

---

## 2. CI never builds the static site, so the link guard and half of the consistency check never run in CI — and the link guard only warns even locally

**Severity:** correctness/consistency; the production artifact's integrity gate is
mostly inert.

### Evidence

- **CI runs only the registry check, never the builder.**
  `.github/workflows/site-checks.yml` has a single step:
  `Rscript --vanilla scripts/check_site_consistency.R`. It never runs
  `scripts/build_static_site.R`.

- **So the builder's own dead-link guard never runs in CI.**
  `check_internal_links()` (`build_static_site.R:525-568`) scans built HTML for
  same-site `href="/slug"` targets that were not emitted. Because CI doesn't build,
  it is never exercised on PRs. Worse, even when it does run (local build) it is
  **warn-only** — `build_static_site.R:558-564` calls `warning()` and prints
  `"WARNING: ... dead internal link(s)"` but never `stop()`s, so a dead link ships
  if the human running the build doesn't read the scrollback. (The July review
  proposed this check; it landed, but as a soft warning outside CI.)

- **Half of `check_site_consistency.R` is also dead in CI.** Lines 147-199 validate
  the built artifact — that `index.html` carries the pipeline link and
  machine-access head (`:159-172`), that `/portfolio` links match
  `deploy/portfolio.live` (`:175-184`), and that the machine-access files exist and
  `openapi.json` describes `/pipeline` (`:185-198`). But `:153-157` short-circuits
  with `quit(status = 0)` when `static_site/index.html` is absent, and the comment
  at `:150-152` states plainly that "static_site/ is gitignored build output. CI
  ... does not run the builder." So on every CI run this entire block is skipped;
  it only ever fires on a local build. CI effectively verifies only: published
  articles have HTML, featured is published, live-tool slugs resolve, and the two
  standalone pages have no draft hrefs (`:72-145`).

Net: the thing CI actually guards is the registry↔`app/static` relationship. The
built site that nginx serves — including link integrity and the machine-access
contract — has **no CI gate**, by design, and relies on a human remembering to
build locally and read warnings.

### Proposed change

Two independent, stackable fixes:

1. **Cheap, no new CI deps:** make `check_internal_links()` fail hard
   (`build_static_site.R:558-564` → `stop()` instead of `warning()`, or set a
   non-zero exit) so a local build cannot silently ship a dead link. ~15 min.
2. **Close the CI hole:** add a job (or step) to `site-checks.yml` that runs
   `Rscript scripts/build_static_site.R` and then re-runs
   `check_site_consistency.R`, so the `static_site/*` block (`:147-199`) and the
   link guard both execute on every PR. This costs more than the current base-R job
   — the builder needs `tibble`/`dplyr`/`stringr` and `python3` for
   `polish_html.py` — which is exactly why CI was kept base-R-only. If that cost is
   unwanted, a middle option is to port the pure-string `check_internal_links()`
   scan into `check_site_consistency.R` so it runs against `app/static` + the
   registries without a full build.

### Effort estimate

Fix 1: ~15 min. Fix 2 (CI build job): ~1-1.5 hr including getting the R/Python deps
installed in the workflow and confirming a green run. The middle option (port the
scan into the base-R check): ~45 min.

### Risk

Low. Fix 1 only turns an existing ignored warning into a hard stop (any currently
dead link would surface immediately — a feature, not a regression). Fix 2 adds CI
time/deps but no runtime or deploy impact. Recommend Fix 1 now; decide Fix 2 vs the
port with Harlan based on how much CI weight is acceptable.

---

## 3. `aems` is registered as both a published article and a standalone page — it renders twice and is surfaced three ways, with a dedup guard in only one of the three paths

**Severity:** consistency/maintainability; a latent trap, not a visitor-facing
break.

### Evidence

The id `aems` lives in **both** registries:

- `app/logic/articles.R:21-24` — `aems`, `status = "published"`, `featured = TRUE`.
- `scripts/build_static_site.R:82-86` — `STANDALONE_PAGES` includes the `aems` row.

Consequences at build time:

- **Double render of the same file.** `build_article_pages()`
  (`build_static_site.R:477-491`) writes `static_site/aems.html` from
  `app/static/aems.html`, then `build_standalone_pages()`
  (`build_static_site.R:496-510`) writes `static_site/aems.html` **again** from the
  same source. Both call `finish_quarto()` → `polish_html.py`, so the Quarto polish
  runs twice on the same page (`build_static_site.R:575-576` ordering). Output is
  identical (last write wins), so it is wasteful rather than wrong — but the two
  paths are separate code and can drift.

- **Triple surfacing.** The same page appears as the featured "★ Start here" card
  (`build_static_site.R:303-321`, whose special-case label keys on
  `featured$id %in% c("aems","methods")`), as a card in the articles grid (it is
  `published`, so `build_articles_index()` lists it, `:402-429`), and as the "AEMS"
  item in the top nav (`:189-195`). A visitor meets "AEMS" as a nav item and as a
  featured article for the same content.

- **The authors already dedup this — but only in the machine-page path.**
  `scripts/static_site_access.R` `page_rows()` explicitly guards
  `if (id %in% published$id) next` when adding standalone rows, so the `.md`/machine
  listing does not double-count `aems`. That guard proves the overlap is recognized
  as something to collapse; it simply is not applied to the HTML-render or nav
  paths.

### Proposed change

Pick one canonical home for `aems` and remove the other registration:

- **If `aems` is conceptually a standalone primer** (its featured label — "how we
  read the data" — and its nav placement alongside `/methods` suggest this): drop
  the `aems` row from `app/logic/articles.R`, and give the index a non-article way
  to feature it (or feature a real article). This removes it from the articles grid
  and stops the double render.
- **If `aems` is conceptually an article** (it has a date and subtitle like the
  others): remove the `aems` row from `STANDALONE_PAGES`
  (`build_static_site.R:82-86`) and let the featured card + grid carry it; keep a
  nav entry only if desired, pointing at `/aems` the article.

Either way, align the featured-label special-case (`build_static_site.R:303`) and
the `page_rows()` dedup so all paths agree on `aems`'s single identity.

### Effort estimate

~20-30 min (one registry-row deletion plus the small label/featuring adjustment),
rebuild, and confirm `aems.html` renders once and appears in exactly the intended
surfaces. The consistency check passes either way (`aems` has
`app/static/aems.html` regardless).

### Risk

Low, but it is a genuine either/or product call about where `aems` belongs, so it
should be Harlan's choice rather than a silent edit — hence report-only. The URL
`/aems` keeps working under either option, so no inbound links break.

---

### Summary

| # | Proposal | Type | Effort | Risk |
|---|----------|------|--------|------|
| 1 | Stop the "Machine path:" sentence from occupying `<meta name="description">`; give article pages their human subtitle as description | User-facing / SEO correctness | ~45-60 min | Low |
| 2 | CI never builds the site, so the link guard + the `static_site/*` half of the consistency check never run in CI; link guard is warn-only even locally | Correctness / consistency | 15 min–1.5 hr | Low |
| 3 | `aems` double-registered (article + standalone) → double render, triple surfacing, dedup in only one path | Consistency / maintainability | ~20-30 min | Low |

Note (not proposed): `REDESIGN_FRONTEND.md`'s three-audience/patient-tool plan
appears superseded by the machine-access direction; `SEARCH_REDESIGN.md` and
`NOVELTY_FILTER_ROADMAP.md` target the sibling faers/aers repos and cannot be
actioned here.
