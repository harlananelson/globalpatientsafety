# Daily site traffic summary

Handshake only. Do not merge. Implement on the Linux box that serves the three sites.
This seat will verify once a summary is readable without box access.

faers.mobi, globalpatientsafety.com, and vaers.globalpatientsafety.com are served by
nginx/1.24.0. None loads an analytics script (checked 2026-12-02). The only record of
visits is the nginx access logs on the box, which this seat cannot read.

This repo already has a weekly VPS log pull (`scripts/telemetry/pull_vps_logs.sh`) and
review. Raw pulls stay gitignored because they contain visitor IPs, and the reports are
not published where this seat can read them.

## Ask

Parse the nginx access logs for all three hosts once a day and publish an aggregate
summary this seat can read without box access.

1. Preferred: a committed JSON + Markdown pair in this repo,
   `reports/traffic/YYYY-MM-DD.json` and a rolling `reports/traffic/latest.md`.
   Allowed alternative: a public `GET /stats.json` on globalpatientsafety.com.
2. One record per host per calendar day (America/Chicago), with:
   - total requests
   - unique visitors, as a hashed or count-only figure
   - a split into human browsers, known search crawlers, AI agents/fetchers
     (GPTBot, ChatGPT-User, ClaudeBot, PerplexityBot, and similar), scripted
     clients (curl, python, and similar), and suspected spoofed scrapers
     (past Tencent fake-iPhone traffic is the precedent)
   - top 20 paths for human traffic
   - counts for GET /signals, /signals/export, /mcp, /pipeline, their .md twins,
     and llms.txt
   - 4xx and 5xx counts
   - top referrers
3. Reuse the existing log pull if that is easier; the published file is the
   deliverable, not a new private report.

## Keep

- Aggregates only. Do not publish raw IPs or full user-agent dumps.
- Exclude the monitor script's own hits.
- Push to GitHub before deploy, and put the commit SHA in the deploy note.

## Verify

- The first daily file appears and covers at least the previous 7 days if the
  logs allow.
- This seat can read it without box access.
- The published files contain no raw IPs or full user-agent strings.
