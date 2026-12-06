# Pipeline watchlist on globalpatientsafety.com

Handshake only. Do not merge. Spec only. Linux implements and deploys.

Harlan (2026-12-06): add this kind of financial pipeline analysis as a site
tool, linked at the top of the homepage beside Pipeline analysis and
Portfolio safety.

This is a research screen, not investment advice, not a valuation, and not
a safety conclusion. Every visible claim must be labeled by source type:
primary data analyzed, primary source, or secondary. Do not invent numbers.
Do not publish stock prices, market caps, or return figures from unofficial
or unverified sources.

A one-off screen of 19 sponsors was built on 2026-12-04 from /pipeline NCT
lists, ClinicalTrials.gov dates pulled outside the API, and faers.mobi
signals. That screen is the model, not a table to copy. The live tool must
recompute from site APIs on a stated as-of date.

## Current homepage (checked live 2026-12-06)

Navbar, after Home:

- [Pipeline analysis](/pipeline)
- [Portfolio safety](/portfolio)
- then Articles, Signal & Noise, AEMS, and the off-site tool links

Hero buttons, under the lead: the same two labels and paths, in that order.
Footer / article chrome also links Pipeline analysis and Portfolio safety.
Those labels and paths are already in `scripts/build_static_site.R`,
`scripts/static_site_access.R`, `scripts/gps_pipeline.py`, and
`scripts/gps_portfolio.py`.

## Proposed path and label

- Path: `/watchlist`
- Navbar and hero label: **Pipeline watchlist**
- Place it immediately after Portfolio safety in the navbar, as a third
  hero button, and in the article-chrome / in-page tool nav next to the
  other two.

## Part 1 (prerequisite): dates on GET /pipeline

Live `GET /pipeline` study objects (checked 2026-12-06, sponsor=Sanofi)
have only `nct_id`, `title`, `status`, `phases`, `conditions`,
`interventions`, `lead_sponsor`, `role`, and `url`. They do not have
primary completion, completion, start, or termination dates. The extractor
in `scripts/gps_pipeline.py` (`shape_study`) already reads
`statusModule.overallStatus` and drops the date structs beside it.

`scripts/gps_pipeline.py` already talks to ClinicalTrials.gov API v2.
A live probe of NCT05757869 on 2026-12-06 returned
`statusModule.primaryCompletionDateStruct.date = 2026-12-08`, plus start
and completion structs and `lastUpdatePostDateStruct`. Do not scrape the
HTML UI.

Add these fields to every study object, on JSON, `format=brief`, and HTML:

| Field | ClinicalTrials.gov source | Notes |
|-------|---------------------------|-------|
| `start_date` | `statusModule.startDateStruct.date` | |
| `primary_completion_date` | `statusModule.primaryCompletionDateStruct.date` | The readout date the watchlist uses |
| `completion_date` | `statusModule.completionDateStruct.date` | |
| `last_update_post_date` | `statusModule.lastUpdatePostDateStruct.date` | A registry post date, not a termination date |
| `why_stopped` | `statusModule.whyStopped` | Present for some TERMINATED / WITHDRAWN / SUSPENDED studies |
| `date_precision` for each date | inferred from the struct | `day` or `month` (and `year` if that is all CT.gov sent) |

Rules:

- Omit a field when the registry omitted it. Do not invent a day.
- Month-only values stay month-only, with `date_precision=month`. For
  range comparisons, treat a month-only date as the last day of that
  month and say so in `/api.md`.
- Never label `last_update_post_date` as a termination or withdrawal date.
- Default `/pipeline` status is still ongoing studies. Terminated and
  withdrawn trials are available with `status=TERMINATED`, `WITHDRAWN`,
  or `ALL`, as they are today.
- Existing clients keep working: only new fields are added.
- Document the new fields in `/api`, `/api.md`, and `openapi.json`.

The watchlist job must walk `next_page_token` until the sponsor's studies
are complete. Do not stop at the default `limit=50` (max 200). A full
count that used only the first page would repeat the shortfall already
seen when a sponsor's ongoing Phase 3 total did not match the rows
returned.

## Part 2: the /watchlist tool

A ranked table of a documented sponsor universe, plus a near-term Phase 3
catalyst calendar and the safety flags that fed the score.

### Inputs

1. **Trials.** GET /pipeline (after Part 1), lead-sponsor match, same
   family-name rule as today. Default role is lead only. Collaborator-only
   trials are not counted unless a published `role=any` mode is added later.
   Publish the exact `sponsor` query string used for each row (Janssen for
   J&J, Merck Sharp & Dohme for Merck, and so on).
2. **Safety.** faers.mobi GET /signals, or the Portfolio safety cache
   (GET /portfolio) which already stores per-ingredient top signals for a
   company's current NDA and BLA products. Headline EB05 is the latest
   correctly computed EWMA, not the peak. Show the FAERS through-quarter.
   Note that `n` is the overlapping-window sum, about 1.4× a distinct-case
   count, and that `n_unique` is used when faers.mobi publishes it. If the
   novel / label cache is still stale, do not use `novel` in the score,
   and say so on the page.
3. **Patents.** Orange Book expiry dates from the #115 patents slice
   (`GET /pipeline/patents` or the Patents section on /pipeline) once that
   slice is live. USPTO PatentsView counts are not a cliff input. Do not
   use Patenta.ai, MarketScreener, Schwab, or similar secondary write-ups
   as score inputs. If #115 is not live, set `cliff_status=unavailable`,
   apply no cliff penalty, and show that clearly.

### Default universe

Start with the large listed drugmakers already used in the 2026-12-04
screen, and add GSK (it was dropped then only because market data was
missing, which this tool will not use). Suggested queries, to be confirmed
against /pipeline `matched_sponsors` and published in the response:

AstraZeneca, Pfizer, Sanofi, Eli Lilly, AbbVie, Novartis, Janssen,
Amgen, Merck Sharp & Dohme, Novo Nordisk, Regeneron, Vertex, Biogen,
Gilead, Incyte, Viking Therapeutics, Bristol Myers Squibb, Moderna,
Alnylam, GSK.

A row is omitted only when /pipeline returns an error or `n_studies=0`,
and that omission is listed. The universe can be extended later; the
list and the as-of date are part of the published record.

### Score (transparent and reproducible)

```
Score = Readouts12m × (1 − 0.15 × Drag) × (1 − 0.15 × Cliff)
```

**Readouts12m** (primary data analyzed): count of ongoing Phase 3 trials
whose `primary_completion_date` falls in the closed window from `as_of`
through `as_of + 12 months`. Ongoing means the same default status set
/pipeline already uses (RECRUITING, ENROLLING_BY_INVITATION,
NOT_YET_RECRUITING, ACTIVE_NOT_RECRUITING). Exclude studies whose title
matches a published exclusion list, case-insensitive: continued access,
extension, roll-over, rollover, follow-up, long-term extension,
open-label extension. Publish the list and the excluded NCT ids.

Also publish, but do not put in the score: Readouts6m (same rule, six
months) and TerminatedP3_12m (Phase 3 with status TERMINATED or
WITHDRAWN, dated to the past 12 months using `primary_completion_date`
when present, otherwise `last_update_post_date`, with the field named).

**Drag**, integer 0–3, applied to the sponsor's current lead brands
(Portfolio safety's marketed NDA/BLA ingredient set):

- 0: no lead-brand event with EB05 ≥ 20 and n ≥ 100 that is accelerating
  or new.
- 1: at least one such event.
- 2: at least one such event is also `novel=true` on a lead brand, and
  only when the label cache is current enough to use `novel`. If the
  cache is stale, cap Drag at 1 and say so.
- 3: reserved for a regulator label or safety communication on that
  event in the last 90 days, cited to a primary FDA (or equivalent)
  source with a date. If no such source is wired, do not assign 3.
  Do not hard-code one-off events.

Show the events that produced the drag in a safety table: sponsor, brand
or ingredient, event, n, EB05, trend, FAERS through-quarter. Source type:
primary data analyzed.

**Cliff**, integer 0–3, from Orange Book listings only, and only when
#115 (or an equivalent primary Orange Book load) is live:

- 0: no listed product with a US patent or exclusivity expiry on or
  before 2028-12-31.
- 1: 1–2 such products.
- 2: 3–5 such products.
- 3: 6 or more.

This is a count of listed products, not a sales-weighted patent cliff.
Say that on the page. When patent data is unavailable, `cliff_status=
unavailable`, the cliff multiplier is 1.0 (no penalty), and the row is
marked as such. Do not fill gaps with secondary articles or 10-K sales
shares in v1.

**Leaning**, mechanical, from the score and flags (opinion only in the
sense that the thresholds are a chosen screen, not a valuation):

- Buy: Score ≥ 8 and Drag ≤ 1 and Cliff ≤ 2 and TerminatedP3_12m < 8
  and `cliff_status` is not unavailable.
- Avoid: Score < 2, or (Cliff = 3 and Readouts12m ≤ 5), or Readouts12m = 0.
- Watch: everything else, including rows whose cliff is unavailable.

If `cliff_status=unavailable` would have been the only thing blocking
Buy, still use Watch and say why.

Do not adjust leanings for price run-up, market cap, or "how much is
already priced in." Those were used in the one-off canvas and are out of
scope here.

### Page contents

1. A visible disclaimer: research screen, not investment advice, not a
   valuation, not personalized, not a safety or efficacy conclusion.
   Trial counts do not value a company. FAERS signals are hypotheses,
   not causation, and are per active ingredient, not one company's
   product alone. Registry dates are sponsor estimates and often move.
   A primary completion date is a data cut-off; results usually follow
   later.
2. `as_of` date, FAERS through-quarter, ClinicalTrials.gov `retrieved_at`,
   and the commit or data vintage of any patent file used.
3. Ranked table: rank, sponsor, ticker (optional label only, not a
   price), leaning, score, ongoing Phase 3 count, Readouts6m,
   Readouts12m, TerminatedP3_12m, Drag, Cliff (or "unavailable"),
   main condition areas among ongoing Phase 3, and the sponsor query
   used.
4. The formula and the rules above, in prose.
5. Catalyst calendar: the next dated Phase 3 primary completions in the
   12-month window (sponsor, title, NCT id, date), excluding the same
   extension studies.
6. Safety-flag table as above.
7. Source-type labels on every block.
8. Data gaps actually observed in that run (pagination shortfalls,
   unmatched sponsor names, stale novel cache, unavailable cliffs).

### Update cadence

Recompute at least weekly, and again after a FAERS quarter deploy or a
patent-file refresh. Persist `as_of`. Stale pages must still show the
date they were built.

### API, AI access, accessibility

Parity with Pipeline analysis and Portfolio safety:

- HTML at `/watchlist`; Markdown twin `/watchlist.md` as `text/plain`.
- `GET /watchlist` JSON (and `format=brief`) for the ranked table,
  calendar, safety flags, formula, as-of stamps, and disclaimer.
  Document it in `/api`, `/api.md`, and `openapi.json`.
- `llms.txt` entry, `sitemap.xml` entry, `robots.txt` already allows `/`.
- Head alternate links and the LLM / API access banner on the HTML page.
- Optional MCP tool `get_watchlist` on https://faers.mobi/mcp, next to
  `get_pipeline`.
- WCAG 2.1 AA: skip link, headings, contrast, visible focus, form and
  table labels if any, same standard as the rest of the site.
- Link the new page from homepage nav and hero, article chrome, and the
  /pipeline and /portfolio nav.

JSON must not include market cap, last price, or 1-year return fields.

## Keep

- Push to GitHub before every deploy, and put the commit SHA in the
  deploy note. Live build should match origin/main.
- Pay gate stays parked.
- No PHI. Public registry, FAERS, and Orange Book data only.
- /pipeline and /portfolio behavior for existing clients stays the same
  except for the added date fields in Part 1.
- Do not merge this handshake PR.

## Verify (live, after deploy)

These should pass with curl from this seat:

1. `GET https://globalpatientsafety.com/pipeline?sponsor=Sanofi` is 200
   JSON, and a study object includes `primary_completion_date` when
   ClinicalTrials.gov has one. A month-only value is not padded to a
   fake day without `date_precision`.
2. `GET /pipeline?sponsor=Sanofi&status=TERMINATED` is 200, includes
   `why_stopped` when the registry has it, and does not name
   `last_update_post_date` as a termination date.
3. A known dated trial is echoed correctly. NCT05757869
   (Janssen / milvexian, probed 2026-12-06) had primary completion
   2026-12-08; `/pipeline` for that lead sponsor must report the same
   date unless ClinicalTrials.gov itself has changed it.
4. Homepage HTML has navbar and hero links with the exact label
   "Pipeline watchlist" and `href="/watchlist"`, immediately after
   Portfolio safety.
5. `GET /watchlist` is 200 HTML, includes the disclaimer, an `as_of`
   date, and the formula. `GET /watchlist.md` is 200 `text/plain`.
6. `GET /watchlist?format=json` (or the documented JSON path) is 200,
   lists the universe, and each row has score, Readouts12m, Drag, Cliff
   or `cliff_status`, leaning, and the sponsor query. There are no
   price, market-cap, or return fields. Row counts used in the score
   are from a full pagination, not the first page.
7. `/llms.txt`, `/sitemap.xml`, `/api.md`, and `/openapi.json` mention
   /watchlist. The HTML page has the LLM / API banner and a Markdown
   alternate.
8. If `get_watchlist` is implemented, it appears in MCP `tools/list` on
   https://faers.mobi/mcp.
9. The deploy note on this PR names the pushed commit SHA.

## Out of scope

- Copying the 2026-12-04 canvas numbers, leanings, or unofficial patent
  and price tables onto the site.
- Stock prices, market caps, 1-year returns, or sales-weighted cliffs.
- Replacing /pipeline or /portfolio.
- Paying for market-data feeds.
- Merging this handshake PR.
