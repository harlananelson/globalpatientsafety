# /pipeline: full-set by_phase / by_status counts, and drug search

Handshake only. Do not merge. Spec only. Linux implements and deploys.

Harlan (2026-12-12): review the Sanofi pipeline story against the site's
/pipeline data, then "Yes" to filing a handshake for the /pipeline
by_phase / by_status count bug and drug search.

Code referenced: `scripts/gps_pipeline.py` on origin/main at 8f4e0b2.
Live checks below were run 2026-12-12, 5:21-5:23 PM ET.

## Not in this slice

Trial dates (start, primary completion, completion, last update post) and
stopped-trial fields (`why_stopped`) are already requested in
`issues/pipeline-watchlist-2026-12-06.md` (PR #137, Part 1). They are not
repeated here. If both land together, keep both; they do not conflict.

## Current live behavior

GET /pipeline parameters today: `sponsor`, `role` (lead, collaborator,
any), `status`, `phase`, `limit` (default 50, max 200), `pageToken`,
`format` (json, brief, html). There is no drug or intervention parameter.
`drug=` and `intervention=` are accepted and ignored: `sponsor=Sanofi&
drug=isatuximab&limit=3` returns the same n_studies 180 and the same three
studies as `sponsor=Sanofi&limit=3`. `GET /pipeline?format=json` with no
sponsor is HTTP 400 `{"error": "sponsor is required", ...}`.

The HTML form has Sponsor (required), Sponsor role, Status, and Phase.
The HTML page labels the breakdowns "By phase (shown)" and
"By status (shown)".

`shape_payload` counts by_phase and by_status over the studies in the
current response only, and sets `"counts_of": "returned"`. /api.md says:
"by_phase and by_status count only the studies in this response". So the
behavior is documented, but it reads as a pipeline breakdown and changes
with `limit` and the page, which is why it was treated as a bug in the
review.

### Live repro (2026-12-12, about 5:22 PM ET)

```
GET /pipeline?sponsor=Sanofi&limit=3
  n_studies 180, n_returned 3, counts_of "returned"
  by_phase  {"PHASE2": 3, "PHASE3": 1}                  (sums to 4)
  by_status {"ACTIVE_NOT_RECRUITING": 3}               (sums to 3)

GET /pipeline?sponsor=Sanofi            (default limit 50)
  n_studies 180, n_returned 50, counts_of "returned"
  by_phase  {"PHASE4": 3, "PHASE3": 17, "PHASE2": 20, "PHASE1": 5, "NA": 9}   (sums to 54)
  by_status {"RECRUITING": 20, "ENROLLING_BY_INVITATION": 3,
             "NOT_YET_RECRUITING": 4, "ACTIVE_NOT_RECRUITING": 23}             (sums to 50)

GET /pipeline?sponsor=Sanofi&limit=200  (whole lead set on one page)
  n_studies 180, n_returned 180
  by_phase  {"PHASE4": 13, "PHASE2": 55, "PHASE3": 61, "PHASE1": 28, "NA": 43} (sums to 200)
  by_status {"RECRUITING": 87, "ENROLLING_BY_INVITATION": 5,
             "NOT_YET_RECRUITING": 10, "ACTIVE_NOT_RECRUITING": 78}            (sums to 180)
```

by_phase can sum to more than the number of studies because a study with
two phases (for example PHASE1, PHASE2) is counted once per phase. Keep
that rule and say so in the docs.

Related count bug on later pages: ClinicalTrials.gov returns totalCount
only on the first page (checked directly: page 1 totalCount 180, page 2
with pageToken has no totalCount). `shape_payload` then falls back to
`len(studies)`, so n_studies shrinks on page 2 and later:

```
GET /pipeline?sponsor=Sanofi&limit=100&pageToken=<page 2>       n_studies 80,  n_returned 80
GET /pipeline?sponsor=Sanofi&limit=3&pageToken=<page 2>         n_studies 3,   n_returned 3
GET /pipeline?sponsor=Sanofi&role=any&limit=200                n_studies 291, n_returned 200
GET /pipeline?sponsor=Sanofi&role=any&limit=200&pageToken=<p2>  n_studies 91,  n_returned 91
```

role=collaborator for Sanofi: n_studies 111 on the first page.
role=any for Sanofi, all pages walked: 291 unique studies,
by_phase NA 93, PHASE1 38, PHASE2 95, PHASE3 70, PHASE4 20;
by_status ACTIVE_NOT_RECRUITING 116, ENROLLING_BY_INVITATION 8,
NOT_YET_RECRUITING 17, RECRUITING 150.

## Part 1: fix by_phase and by_status

1. Compute `by_phase` and `by_status` over the full matching result set
   for the query (same sponsor, role, status, phase, and the new drug
   filter), not over the `studies` slice of the current page. After the
   fix, `sum(by_status)` equals `n_studies`, and `sum(by_phase)` is at
   least `n_studies`.
2. Set `counts_of` to `"matching"` (or another clear value) and document
   it. The counts must not change with `limit` or `pageToken`.
3. If per-page counts are wanted, add them under separate names such as
   `page_by_phase` and `page_by_status`. Do not reuse `by_phase` or
   `by_status` for page counts.
4. Fix `n_studies` on page 2 and later so it stays the full matching
   total (for example, carry the first-page total in the page token, or
   cache it per query). Do not report the page size as n_studies.
5. Apply the same filters to the counts as to the studies. With
   `role=lead`, collaborator-only rows must not be counted, as n_studies
   already does.
6. HTML: change "By phase (shown)" / "By status (shown)" to say the counts
   cover all matching studies, and remove "Phase and status counts below
   are for the studies shown." `format=brief` must match.
7. Keep the response fast and gentle on ClinicalTrials.gov: walking every
   page to count is acceptable if results are cached per query (the
   service already caches upstream responses for 600 s). If the full
   count cannot be computed (upstream error partway), do not fall back to
   page counts silently; either return the error or mark the counts as
   unavailable.

Existing fields stay. Only `counts_of` changes value, and optional
page-level fields may be added.

## Part 2: drug / intervention search

Add `drug=`, the same parameter name faers.mobi uses
(`GET /signals?drug=`). Accept `intervention=` as an alias.

1. Match against the trial's interventions using ClinicalTrials.gov
   intervention search (`query.intr`), case-insensitive. That search also
   matches registry synonyms and brand names, which a plain substring of
   the returned intervention names does not: direct ClinicalTrials.gov
   `query.intr=sarclisa` returned 26 ongoing studies, but only 1 of them
   lists "sarclisa" in an intervention name; `query.intr=darzalex`
   returned the same 237 studies as `query.intr=daratumumab`, while only
   12 list "darzalex" by name. If a different match rule is used, document
   it and say whether synonyms are included.
2. Standalone: `drug=` without `sponsor=` searches all sponsors. This is
   the comparison the review needed (isatuximab vs daratumumab across all
   sponsors). Today that request is HTTP 400.
3. Combined with `sponsor=`, `role=`, `status=`, and `phase=`, as AND
   filters. `role` only has meaning with `sponsor`; with `drug` alone,
   ignore `role` or reject it with 400, and document which.
4. Default status stays ongoing studies; `status=ALL` works as today.
5. `limit`, `pageToken`, `format=brief`, and `format=html` work as today.
   `n_studies` is the registry total for the full query, and Part 1
   counts apply to the drug-filtered set.
6. Echo the query in the response: add `drug_query` (null when absent).
   `sponsor_query` may be empty for a drug-only search.
7. Each study already lists `interventions`, `lead_sponsor`, and
   `role`. For drug-only searches, `role` has no sponsor to compare
   against; set it to a documented value (for example empty or null)
   rather than inventing "lead".
8. Neither sponsor nor drug: keep HTTP 400, with the message saying that
   sponsor or drug is required.
9. Unknown drug: HTTP 200 with n_studies 0 and studies [], like an
   unknown sponsor.

Reference counts from ClinicalTrials.gov API v2 directly, ongoing
statuses, 2026-12-12 about 5:22 PM ET (they will drift as the registry
changes; compare on the day of verification):

| query.intr | ongoing studies | PHASE3 |
|------------|-----------------|--------|
| isatuximab | 69 | 17 |
| daratumumab | 237 | 63 |

isatuximab ongoing studies with Sanofi as lead sponsor: 7; Sanofi as lead
or collaborator: 36.

### HTML UI

- Add a labeled "Drug or intervention" text input (`name="drug"`) to the
  /pipeline form, next to Sponsor.
- Sponsor must no longer be `required` on its own; the form submits when
  sponsor or drug is filled, with a clear message if both are empty.
- Keep drug, role, status, and phase values filled in after submit.
- Show the drug query in the results summary and table caption.
- WCAG 2.1 AA: a `<label for>` tied to the input, visible focus, error
  text announced (for example `role="alert"` or linked with
  `aria-describedby`), and no keyboard trap. Same standard as the rest
  of the site.

## AI access parity

- `/pipeline.md`, `/api`, `/api.md`: document `drug` (and the
  `intervention` alias), drug-only searches, the new "sponsor or drug is
  required" rule, `drug_query`, and the corrected count semantics
  (counts cover all matching studies; by_phase counts a multi-phase study
  once per phase; n_studies is stable across pages).
- `openapi.json`: add the `drug` parameter to `/pipeline`, make
  `sponsor` not unconditionally required, describe `counts_of`.
- `llms.txt`: add a drug search example, for example
  `GET /pipeline?drug=isatuximab`.
- MCP `get_pipeline(sponsor, status, phase, limit, role)` on
  https://faers.mobi/mcp: add optional `drug` so agents can run the same
  search, and update `/mcp.md` on both hosts. If MCP is left for later,
  say so in the deploy note.
- HTML head alternate links and the AI access banner stay as they are.

## Keep

- Push to GitHub before every deploy, and put the commit SHA in the
  deploy note. The live build should match origin/main.
- Existing sponsor queries keep working with the same study list and
  order.
- Pay gate stays parked. No PHI; public registry data only.
- Do not merge this handshake PR.

## Verify (live, after deploy)

Run with curl; registry totals drift, so compare with ClinicalTrials.gov
on the same day.

1. `GET /pipeline?sponsor=Sanofi&limit=3`: `by_status` sums to
   `n_studies` (180 on 2026-12-12), `by_phase` equals the full-set
   breakdown (on 2026-12-12: PHASE1 28, PHASE2 55, PHASE3 61, PHASE4 13,
   NA 43), and `counts_of` is not `"returned"`.
2. The same query with default limit and with `limit=200` returns the
   same `by_phase` and `by_status`.
3. Page 2 (`pageToken` from check 1) reports the same `n_studies`,
   `by_phase`, and `by_status` as page 1. Same for
   `sponsor=Sanofi&role=any`.
4. `GET /pipeline?drug=isatuximab` is 200 JSON without a sponsor, and
   `n_studies` matches ClinicalTrials.gov `query.intr=isatuximab` with
   the ongoing status filter. Same for `drug=daratumumab`.
5. `GET /pipeline?intervention=isatuximab` returns the same result as
   `drug=isatuximab`.
6. `GET /pipeline?drug=sarclisa` returns more than the studies whose
   intervention names contain "sarclisa", if synonym matching is used.
7. `GET /pipeline?sponsor=Sanofi&drug=isatuximab` and the same with
   `role=any` return only studies matching both; compare with
   ClinicalTrials.gov.
8. `GET /pipeline?sponsor=Sanofi&drug=isatuximab&phase=PHASE3` respects
   the phase filter in studies and counts.
9. `GET /pipeline?format=json` with neither sponsor nor drug is 400.
10. `GET /pipeline?drug=isatuximab` with `Accept: text/html` shows the
    drug input filled in, labeled, and the full-set counts.
    `GET /pipeline?sponsor=Sanofi&format=brief` no longer says counts are
    for the studies shown.
11. `/pipeline.md`, `/api.md`, `/openapi.json`, and `/llms.txt`
    mention `drug` and the corrected count semantics.
12. The deploy note on this PR names the pushed commit SHA.

## Out of scope

- Trial dates and stopped-trial fields (PR #137).
- Therapeutic-area tagging.
- Merging this handshake PR.
