# Scan design: architecture, data, and tests

Design for the visit-prep scan on globalpatientsafety.com. Purpose and
phasing are in [PURPOSE_AND_PLAN.md](PURPOSE_AND_PLAN.md). This document
records the 28 Dec 2026 spec, checked against the repo and against live
public APIs on 29 Dec 2026.

Implementation is a later PR, after the owner approves these docs. A
partial start (extraction prompt/schema and the interactions module)
sits on branch `cursor/scan-implementation-e15d` and is not part of the
docs PR.

## Architecture as it fits this repo

Verified in the repo on 29 Dec 2026:

- Production is a static site built by `scripts/build_static_site.R`
  into `static_site/`, then rsynced to `/var/www/globalpatientsafety/`
  behind nginx. This domain is not a Netlify site and has no serverless
  functions. `CLAUDE.md` is the source of truth.
- `/pipeline` and `/portfolio` are Python stdlib HTTP services under
  systemd, bound to localhost, with nginx snippets in `deploy/`.
- `scripts/gps_pipeline.py` serves ClinicalTrials.gov. The unit file
  runs it on **3845**. The script's own default and docstring still say
  3843; the unit file is what production uses.
- `scripts/gps_portfolio.py` serves `/portfolio` on **3847**. Its
  `fetch_faers()` calls `https://faers.mobi/signals` with urllib.
- Public `/portfolio` links appear only when `deploy/portfolio.live`
  exists. `scripts/check_site_consistency.R` fails if a built page links
  to `/portfolio` while that file is absent.
- `DECISION_LOG.md` (17 Nov 2026): ports 3841–3846 were listening on
  the VPS; portfolio took 3847.

The scan feature follows that pattern:

| Piece | Role |
| --- | --- |
| Static `/scan` page | Built by the R builder, gated on `deploy/scan.live` |
| Homepage button | Same gate. Copy: "Scan your medicines for your next doctor visit" |
| `scripts/gps_scan.py` | New stdlib service on `127.0.0.1`, proposed port **3848** |
| `scripts/gps_scan_prompt.py` | System prompt and JSON schema |
| `scripts/gps_interactions.py` | openFDA label-mention and duplicate-ingredient checks |
| `deploy/gps-scan.service` | systemd unit, `EnvironmentFile=/etc/gps-scan/env` |
| `deploy/nginx-scan.snippet` | `/scan` headers and `/api/scan` proxy |

Port 3848 is unverified on the VPS. Confirm with `ss` before install.
Do not deploy from the docs PR or from the later implementation PR
unless the owner asks.

The scan page is HTML/JS from the static build. The Python service
answers the API. nginx serves `/scan` as a static file (or `/scan.html`)
and proxies `/api/scan`, `/api/scan/profile`, and `/api/scan/interactions`
to the service.

`SCAN_ENABLED` in the env file is a second switch. Missing
`deploy/scan.live` hides links. `SCAN_ENABLED` off makes the API refuse
work even if the process is running.

## Data sources and limits

### FAERS via faers.mobi

`GET https://faers.mobi/signals?drug=<ingredient>&sort=eb05&indication=hide&low_info=hide&limit=50`

Checked 29 Dec 2026:

- `drug=ketoconazole` returns rows. Each row has `drug`, `event`, `n`,
  `eb05`, `eb05_quarter`, `novel` (`known` / `novel` / `?`), `ingredient`.
- `drug=Ketoconazole 1%` returns `[]`.
- `drug=nizoral` returns rows whose `ingredient` is ketoconazole, with
  mixed reported names (`nizoral`, `ketoconazole`). Query the lowercase
  US generic `faers_name`, not the brand and not a strength string.

Rules:

- At most 2 concurrent faers.mobi requests, global queue.
- Do not use `format=profile` for cabinet scans. The spec records that
  profile is heavy, about 1 request/second, and 504s under parallel
  load. Prefer the list endpoint for every scan.
- Show `novel` as "not found in the cached label", not as a new risk.
- FAERS covers every form of an ingredient. Oral and topical products
  can share rows. Say so on the card.
- Never sum `n` across rows. Rolling windows overlap.
- faers.mobi has no drug-drug query. Co-report analysis stays out.

### Trials via this site's pipeline

`GET https://globalpatientsafety.com/pipeline?drug=<ingredient>&format=json&limit=10`

Checked 29 Dec 2026:

- Default status is ongoing studies. `drug=ketoconazole&limit=2` returned
  `n_studies` 16 and `status_default` true.
- `&status=ALL` returned `n_studies` 220.

If the ongoing list is empty, retry with `status=ALL`. A failed source
is shown as "unavailable", not as an empty list. ClinicalTrials.gov v2
`query.intr` is the same registry the pipeline already calls; using
`/pipeline` keeps one trials path on this domain.

### Labels via openFDA

`GET https://api.fda.gov/drug/label.json`

Checked 29 Dec 2026: `openfda.generic_name:ketoconazole` returned
current labels. The simvastatin label's drug-interactions section names
ketoconazole among strong CYP3A4 inhibitors. That pair is the
interactions test case.

NLM retired the RxNav interaction API in January 2024. RxNav name
lookup still answers: `rxcui.json?name=ketoconazole` returned RxCUI
6135 on 29 Dec 2026. Use it only to normalize names.

openFDA: CC0, 120,000 requests/day with a key. Cache labels 7 days.
Cache FAERS and trials 24 hours. Caches are shared and keyed by
ingredient (and brand/route when used), never by user. Deduplicate
in-flight requests.

## Model and prompt

Primary: Anthropic Claude Haiku 5.5, `claude-haiku-5-5`.

- Messages API, `thinking: {"type": "disabled"}` (Haiku 5.5 accepts
  this at effort high or lower).
- Structured JSON via `output_config.format` with `type: json_schema`.
- Images inline as base64. Do not use the Files API.
- Timeout 20 seconds.

Fallback: OpenAI GPT-6 Luna, `gpt-6-luna`.

- Responses API, `reasoning.effort: none`, image `detail: high`,
  `store: false`.
- Structured JSON via `text.format` JSON schema, `strict: true`.
- Timeout 20 seconds.

Fall back on timeout, 429, 5xx, refusal, invalid JSON, or status
`unclear` / no products. Keep the fallback result only if it is better
(detected over unclear, then more products, then higher mean
confidence). nginx read timeout about 50 seconds.

Provider layer is pluggable. Do not use AskSage.

Env, loaded from `/etc/gps-scan/env` (mode 600), never committed:

- `ANTHROPIC_API_KEY`
- `OPENAI_API_KEY`
- `OPENFDA_API_KEY`
- `SCAN_PRIMARY_MODEL` (default `claude-haiku-5-5`)
- `SCAN_FALLBACK_MODEL` (default `gpt-6-luna`)
- `SCAN_ENABLED`
- `SCAN_DAILY_BUDGET_USD` (default 10)

Keys never go to the browser.

### Extraction prompt

User content: a text label `Image 0`, `Image 1`, … before each image,
then `Identify every drug product in these images.`

The system prompt tells the model to read packages, list every visible
drug product, normalize `faers_name` to a lowercase US generic, refuse
to guess from pill color, omit personal information printed on pharmacy
labels, and return JSON only. It must not give medical advice, side
effects, or interaction conclusions. Full prompt text belongs in
`scripts/gps_scan_prompt.py` in the implementation PR.

### Schema

Top level, all fields required, `additionalProperties` false:

- `status`: `detected` | `unclear` | `no_drug`
- `truncated`: boolean
- `images[]`: `image_index`, `quality` (`good` | `partially_readable` |
  `unreadable`), `issue` string or null
- `products[]`: at most 20

Each product:

- `product_type`: `drug` | `vaccine` | `supplement` | `unknown`
- `brand`, `strength`, `dosage_form`, `manufacturer`, `note`: string or null
- `active_ingredients[]`: `name`, `faers_name`, `strength`, `source`
  (`label` | `brand_inference`), `confidence`
- `ingredients_complete`: boolean
- `route`: oral, topical, transdermal, ophthalmic, otic, nasal,
  inhalation, injection, rectal, vaginal, other, unknown
- `availability`: `otc` | `rx` | `unknown`
- `confidence`: 0–1
- `locations[]`: `image_index`, `box` `[x1,y1,x2,y2]` 0–100 or null,
  `position`
- `alternatives[]`: up to 3, `brand`, `faers_names`

The server enforces ranges, box length, and array caps. Haiku 5.5 can
change enum capitalization; compare enums case-insensitively. Inline
`$ref`s if a provider rejects them.

A card auto-loads public information when product confidence ≥ 0.70,
every ingredient confidence ≥ 0.70, and `ingredients_complete` is true.
Otherwise that card asks the person to confirm or edit.

## Interactions approach

For each unique ingredient, fetch a few current openFDA labels,
preferring the detected brand and route. For every product pair, search
both directions across `drug_interactions`, `boxed_warning`,
`contraindications`, `warnings_and_cautions`, `warnings`,
`ask_doctor_or_pharmacist`, and `do_not_use`. OTC labels often lack
`drug_interactions`.

Match generic names, brand names, and a maintained class list (CYP3A4
inhibitors, NSAIDs, sedatives, opioids, SSRIs, anticoagulants, statins,
and similar). Flag duplicate ingredients across products.

Show the quoted passage and a DailyMed link. Three states only:

- label mentions this combination
- no mention found
- could not check

Never say a combination is safe. "No mention found" is not a finding
that there is no interaction.

## Privacy

- Photos exist to identify products for visit prep. The site does not
  store them.
- Copy next to the button: "Your photos are sent to an AI provider to
  identify the products. This site does not store your photos."
- Client: long edge ≤ 2048 px, keep orientation, re-encode JPEG quality
  0.85 (drops EXIF/GPS), stay under 1.5 MB. If HEIC decode fails, offer
  manual entry.
- Server: reject bodies over 2 MB; check magic bytes and dimensions;
  413 / 415 as appropriate. JPEG and WebP only.
- Process in memory. Send inline base64 to the provider. Never log
  images, product lists, or bodies.
- nginx: `client_max_body_size 2m` and `client_body_buffer_size 2m` so a
  2 MB body stays in memory. If a future limit grows past the buffer,
  document that nginx may spool to a temp file.
- Scan pages: `Cache-Control: no-store`, `Referrer-Policy: no-referrer`,
  strict CSP, no analytics.
- Profile and interactions use POST so medicine names stay out of URL
  logs.
- Render model and user text with `textContent`.

The appointment note is built in the browser from the cards on screen.
Print, copy, and share stay on the person's device. Nothing is sent
automatically.

## Rate limits and budget

Per IP, vision requests only:

- 5 / minute
- 30 / hour
- 60 / day

Each photo counts. A fallback call counts. nginx `limit_req` /
`limit_conn` plus the same limits in the service. Trust `X-Real-IP`
only from local nginx. Hash IPs with a rotating in-memory salt. 429
with `Retry-After`. Same-origin only.

Global daily dollar budget with a kill switch. Keep aggregate counters
only.

## UX flows

1. Homepage button (only if `deploy/scan.live`) opens `/scan`.
2. Camera input: `accept="image/*" capture="environment"`. Choosing a
   photo starts the scan.
3. Separate "Add photos" input, multiple, no capture, at most 5 photos,
   merged into one result.
4. One card per product: detected brand and ingredients, plus "wrong
   product? edit". Edit, remove, or manual add rebuilds information and
   the appointment note without another vision call.
5. **Prepare for your appointment** sits at the top of the results. The
   note is the central output. Product cards are the supporting
   information to bring to the visit.
6. If nothing is detected, offer a retake or manual entry.
7. Results always show the disclaimer in PURPOSE_AND_PLAN.md.

Suggested page title: "Prepare for your next doctor visit". Avoid
"safety check", "safe", and "diagnose" in titles and buttons.

### Appointment note (phase 1.5)

Deterministic, no LLM:

- date
- medicine table
- label-mention and duplicate flags with quotes and sources
- top FAERS findings labeled as hypotheses, with sources
- "Symptoms, in my words" text area
- generic questions for the visit
- print (`window.print`), copy, `navigator.share` with mailto/sms
  fallbacks

Footer sources: FAERS via faers.mobi with data-through quarter,
openFDA/DailyMed, ClinicalTrials.gov. Plus: "FAERS reports are
voluntary and do not prove that a medicine caused an event. This note
is for discussion with a clinician and is not a diagnosis."

## Endpoints

- `POST /api/scan` — image in, validated extraction JSON out. The first
  spec said one binary JPEG/WebP per request. Cabinet overlap may need
  several images in one model call; that choice is an open question in
  the purpose doc. Either way, each photo counts toward the rate limit.
- `POST /api/scan/profile` — one ingredient; FAERS rows, label status,
  trials.
- `POST /api/scan/interactions` — the product/ingredient list.

## Phase 2 chat design (not in the first implementation)

Leave a seam only: a no-op hook on the scan page, no QR, no chat UI.

When phase 2 is approved, the chat is visit prep:

- Opened by QR from the appointment note.
- Grounded in the medicine list and public sources already on the note.
- Helps the person organize questions and symptoms, in their words, for
  their clinician.
- Does not interpret symptoms, triage, diagnose, or advise starting,
  stopping, or combining medicines.
- Does not say a combination is safe.
- Discloses that AI is used.
- Stores no transcript on the server unless counsel later requires a
  different design.
- Same disclaimers as the results page.

Guardrails: refuse requests for a diagnosis or a treatment change;
redirect to the clinician; keep answers tied to the note and the cited
public sources; log neither photos nor chat text.

Provider policies treat symptom interpretation as high-risk. Phase 2
does not ship until the lawyer review in PURPOSE_AND_PLAN.md is done.

## Test plan

Mocked providers and data. Files: `scripts/test_gps_scan.py`,
`scripts/test_gps_interactions.py`.

- Single OTC product
- Rx label
- TV advertisement
- Combination product
- Unreadable image
- Non-drug image
- Cabinet with 10+ products
- Overlapping photos
- Low-confidence card asks for confirmation
- Edit / remove / manual add without a second vision call
- Duplicate ingredients
- Simvastatin + ketoconazole: label mentions the combination
- Rate limits and 429
- Provider failure and fallback
- Partial data-source failure shown as unavailable
- Images rejected when over 2 MB or wrong type
- Logs contain no image bytes and no product list
- UI strings include the disclaimer and do not include "safe to" or
  "diagnose"
- Appointment note is deterministic and includes the medicine table
- Public homepage has no `/scan` link while `deploy/scan.live` is absent

Also run `Rscript --vanilla scripts/check_site_consistency.R` after a
local build.

Live provider calls, real API keys, VPS port 3848, and nginx body
buffering cannot be verified from this docs PR.

## What was verified for this document

| Claim | Result on 29 Dec 2026 |
| --- | --- |
| Static site + Python services, not Netlify | Confirmed in repo and `CLAUDE.md` |
| `deploy/portfolio.live` gates `/portfolio` | Confirmed |
| Pipeline unit port 3845, portfolio 3847 | Confirmed in `deploy/` |
| faers.mobi `ketoconazole` | Returns rows with `novel` and `eb05_quarter` 2026Q2 |
| faers.mobi `Ketoconazole 1%` | Empty list |
| `/pipeline?drug=ketoconazole` | Works; `status=ALL` widens the set |
| openFDA ketoconazole labels | Works |
| Simvastatin label names ketoconazole | Confirmed in openFDA label text |
| RxNav name lookup | `ketoconazole` → 6135 |
| Haiku 5.5 / Luna IDs and list prices | Confirmed on provider docs |
| Haiku thinking disabled | `thinking.type: disabled` is documented for Haiku 5.5 |
| Scan cost $0.71 / $1.63 per 1,000 | Not re-measured |
| Port 3848 free on the VPS | Not checked; no VPS access in this pass |
