# Automatic data updates, with Harlan's approval before publishing

Handshake only. Do not merge. Part 1 belongs to faers-pipeline, part 2 to signal-compute,
parts 3 and 4 to faers-mobi. Start after the July-to-October EB05 change is explained (D3).

This repo already has the weekly check (`scripts/check_data_freshness.py`). It only reports.

## Ask

1. **Download and build (faers-pipeline).** One command that takes a quarter, downloads FDA
   reports, the current RxNorm release and labels, and builds into a new dated folder.
   It must not overwrite the last good build. Use FAERS_FROM_QUARTER=2018Q1.
2. **Score (signal-compute).** One command that scores that build into a separate output root,
   never `~/data/signal-compute/` itself, because deploy_to_vps.sh uploads the newest file there.
   Record the settings, package version and fitted prior beside the output.
3. **Compare and stop (faers-mobi).** Compare with the live scores: flagged pairs, median raw
   EB05 on pairs with the same observed count, quarter range, rows per quarter. Write a
   pass/fail report. Propose the limits; Harlan sets them. The October build
   (1.72M to 568k flagged pairs) must fail.
4. **Publish only after Harlan approves (faers-mobi).** Approval names one exact build by its
   sha256. Notify globalpatientsafety first and wait for its baseline. Keep the previous
   build so it can be restored with one command.

## Keep

- Any failed step leaves the live data unchanged and reports the failure.
- No scheduled job publishes.

## Verify

- A dry run on an existing quarter writes only to its own folders.
- The October build fails part 3.
- Publishing without a matching approval is refused.
- A restore of the previous build is tested.
