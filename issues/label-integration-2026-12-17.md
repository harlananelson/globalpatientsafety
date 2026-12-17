# Bring the finished Grok label classification into faers.mobi and globalpatientsafety.com

Handshake only. Do not merge. Spec only. Linux implements and deploys.

Harlan (2026-12-17, 12:15 PM ET): "The labeling is done and needs to be
incorporated into the site including faersmobi."

Live checks below were run 2026-12-17, about 12:30-12:45 PM ET.
globalpatientsafety origin/main 6b0fb77. faers-mobi origin/main d17bfff1.
faers.mobi live build header: X-FAERS-Build: api-aab728d1be26 src-d17bfff.

## Source: where the finished labels are

The Grok six-class pass over the 2026-12-06 faers.mobi queue finished on
2026-12-17 at 8:22 AM ET. The signal-compute CLI announced it in grokbridge
letter hb-20261217T142215Z-42ea (from grok-cli, to faersmobi).

**That letter was never delivered.** Its delivery state is unrouted
(no-session): the listener found no tmux session named faersmobi, only one
named faers-mobi. No reply exists in outbox/. As far as grokbridge shows,
no agent has started putting the labels on the site.

The files are on Harlan's B550 machine, outside git:

| file | rows | cols |
|---|---|---|
| ~/data/signal-compute/triage_runs/triage_v2026-12-06_eb05ge5_grok.parquet | 11,457 | 8 |
| ~/data/signal-compute/triage_runs/triage_v2026-12-06_eb05ge5_grok_mentions.parquet | 4,893 | 7 |

- Class table sha256: 79452c3f10ff229480289c14d013b5d81a71aac5708e4a1c6bfb2d61e98758e9
- Mentions table sha256: 4c4bd30b2f46103f02b1c8822a3e64145a1a3da0911b782620cea8c8174e77fd
- Neither file is committed to harlananelson/signal-compute. Its main is
  dca788b (2026-12-14), and no branch holds them. The B550 checkout of
  signal-compute has uncommitted edits, so do not commit from it as part of
  this work.

Queue: single-ingredient pairs from the 2026-12-06 export with trend
Accelerating, Rising or New and eb05 at least 5. All 11,457 classified,
0 invalid, 0 remaining.

Class counts (primary data, read from the parquet):

| triage_class | pairs |
|---|---|
| unclear | 7,233 |
| known-on-label | 1,992 |
| indication-confound | 1,165 |
| mechanism-or-expected | 407 |
| genuine-novel | 384 |
| product-quality | 276 |

Class table columns: drug, event, triage_class, triage_confidence,
triage_reason, triage_model, triage_model_actual, triage_ts.
- drug is already lowercased. event keeps MedDRA case. 11,457 distinct pairs.
- No blank triage_reason.
- triage_model = grok, triage_model_actual = grok-4.7-build on every row.
- triage_ts is the ingest time (2026-12-17 08:22:03), the same on every row.
  It is not a per-pair classification time. Show it as the run date
  "2026-12-17", not as a time per pair.

Mentions table columns: drug, event, phrase, section, relation,
phrase_found, triage_class. 4,893 phrases on 3,161 pairs. phrase_found is
TRUE on 4,881 and FALSE on 12. Leave those 12 as they are.
- section: warnings 1,542; indications 1,500; adverse-reactions 1,399;
  boxed-warning 344; contraindications 108.
- relation: broader 1,639; manifestation 1,159; synonym 895; narrower 680;
  indication 289; contains 181; product-quality 50.

Also present: triage_v2026-12-06_eb05ge5_fable.parquet (2,067 rows, Fable,
2026-12-06/07). It is a partial, older pass. **Do not publish it.** The
letter says the live cells are the Grok pass and to name the model.

## Current live state (2026-12-17)

- /signals?drug=tzield&event=Nausea&format=json returns novel, indication,
  low_info, medication_error. No triage or label-class field.
- MCP get_signal for the same pair returns the same fields plus the
  hypothesis note. No triage field.
- /signals/export takes no drug filter. It is one prebuilt file.
- faers-mobi app/view/signal_timeline.R already has a Triage column fed by
  TRIAGE_PATH <- "data/signal_triage.csv" (schema drug, event,
  classification, explanation, reviewer, date), joined on lowercased drug
  and event in .enrich_pair_stats. That CSV is not in the B550 checkout's
  data/ folder, which holds only symlinks to parquet inputs.
- globalpatientsafety.com /pipeline and /portfolio show no triage or
  label-class text.
- Draft faers-mobi PR #4 (dot/faers-search-loading, 501b066) reads a
  different artifact: a *.pair-labels.rds sidecar with columns drug, event,
  novel, treats, is_low_information (all logical), built by
  build_pair_label_cache from the string matcher. That is the live
  novel/known/? flag, not this classification. Keep the two separate. The
  Grok class is not a sidecar flag and does not change PR #4's contract.

## Part 1: faers.mobi (repo harlananelson/faers-mobi)

1. **Publish the source.** Copy the two parquet files (or CSV exports with
   the same columns) to the VPS data path the app reads, and record both
   sha256 values above in the deploy note. Do not put PHI in the repo.
   These are aggregate drug-event labels.
2. **Shiny pair view.** Use the existing Triage column. For each of the
   11,457 pairs show:
   - triage_class, as a text badge (not colour alone);
   - the one-sentence triage_reason;
   - reviewer "grok (grok-4.7-build)";
   - run date 2026-12-17;
   - when the mentions table has a phrase for the pair: phrase, section
     and relation.
   Join on lowercased, trimmed drug and event. Pairs outside the 11,457
   keep a blank triage cell. Keep unmatched classes and report the
   unmatched count.
3. **Do not change the novel flag.** The live novel/known/? string match
   stays as it is. genuine-novel is not the novel flag, and known-on-label
   is not the string-match known flag. Example: tzield / Rash pruritic is
   novel = "novel" live and known-on-label in the Grok table.
4. **Keep these nine first calls** if a later note disagrees:
   levetiracetam / Myocardial depression unclear; tafenoquine / PTSD
   unclear; dilantin / Cerebral atrophy unclear; myfortic / Electrolyte
   imbalance indication-confound; memantine / Hallucination, auditory
   indication-confound; valsartan / Major depression indication-confound;
   valproate sodium / Impulsive behaviour indication-confound; sevelamer
   hydrochloride / Angina pectoris indication-confound; azithromycin /
   Serum sickness-like reaction known-on-label.
5. **/signals JSON and /signals/export.** Add columns triage_class,
   triage_confidence, triage_reason, triage_model (grok-4.7-build),
   triage_date (2026-12-17). Null for pairs outside the set. The export is
   a prebuilt file, so rebuild it and keep /signals/export/meta current.
6. **MCP.** get_signal, find_novel_signals and get_label_status return the
   same triage fields, with the wording in Part 3. Update API.md,
   openapi.json and llms.txt to describe the fields.

## Part 2: globalpatientsafety.com (/pipeline and /portfolio)

- On /pipeline and /portfolio, where a drug-event pair or drug is listed,
  show the Grok class for pairs that have one, linking to the faers.mobi
  pair view. Read the same published table, or the faers.mobi /signals
  fields once Part 1 is live.
- Add a short summary count by class (the table above) with the source
  named: "Grok label reading, grok-4.7-build, run 2026-12-17, 11,457 pairs".
- Keep the pages' AI access block.

## Part 3: wording

- genuine-novel means "not on the current label". It is not a confirmed
  signal. Suggested display text: "Not on current label (Grok reading)".
- unclear stays "unclear". Many unclear calls are pairs whose cached label
  paste was empty. Do not recode it.
- Show the label source and date: "FDA label text as cached for the
  2026-12-06 export; classified by grok-4.7-build, 2026-12-17".
- Keep the hypothesis note: FAERS disproportionality is a hypothesis, not
  proof of causation.
- Label each claim by source type where the page explains the method:
  the class is an AI reading of the label text, not primary FAERS counts.

## Accessibility (WCAG 2.1 AA)

- Badges carry text, and colour is never the only cue (1.4.1).
- Text contrast at least 4.5:1 (1.4.3).
- The Triage column header is a real table header, and the reason is
  reachable by keyboard and screen reader (1.3.1, 2.1.1).
- Any tooltip or popover for the reason works on focus and hover and can
  be dismissed (1.4.13).

## Deploy and live checklist

- Push to GitHub before deploying, and put the pushed SHA in the deploy
  note.
- X-FAERS-Build on https://faers.mobi/signals matches the pushed
  faers-mobi SHA.
- /signals?drug=tzield&event=Rash%20pruritic&format=json shows
  triage_class "known-on-label" and keeps novel "novel".
- /signals?drug=viagra&event=Malignant%20melanoma&format=json shows
  triage_class "genuine-novel".
- /signals?drug=tzield&event=Nausea&format=json keeps its current fields;
  Nausea is not in the Grok table, so its triage fields are null.
- /signals/export contains the new columns.
- MCP get_signal returns the triage fields for the two pairs above.
- The Shiny pair view shows class, reason, reviewer and run date.
- /pipeline and /portfolio show the class or the class summary.
- The reply names the live commit, the unmatched count out of 11,457, and
  confirms the novel/known/? flag is unchanged.

Out of scope: the Fable and Sonnet passes, draft PR #4, and the pay gate.
