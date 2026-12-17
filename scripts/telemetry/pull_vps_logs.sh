#!/usr/bin/env bash
# Pull nginx + recent shiny-server logs from the Hetzner VPS and pre-aggregate
# them for the weekly telemetry review (see weekly_telemetry_review.sh).
#
# Raw logs contain visitor IPs — they stay local and are gitignored
# (logs/telemetry/). Only the LLM-written report is reviewable/commitable.
#
# Optional self-IP filtering (separates this workstation's monitor/baseline
# traffic from external visitors without ever printing the IP):
#   - Set SELF_IP in the environment, OR
#   - Put one IP per line in logs/telemetry/.self_ip (gitignored), OR
#   - Auto-detects via https://api.ipify.org when reachable.
set -euo pipefail

VPS="root@5.78.69.136"
BASE_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
STAMP="$(date +%Y-%m-%d)"
RAW_DIR="$BASE_DIR/logs/telemetry/raw/$STAMP"
SUMMARY="$BASE_DIR/logs/telemetry/summary-$STAMP.txt"
SELF_IP_FILE="$BASE_DIR/logs/telemetry/.self_ip"
SHINY_WINDOW_DAYS="${SHINY_WINDOW_DAYS:-16}"

mkdir -p "$RAW_DIR/nginx" "$RAW_DIR/shiny-server"

# Cron has no SSH_AUTH_SOCK; load keychain's ssh-agent env if present.
if [ -z "${SSH_AUTH_SOCK:-}" ] && [ -r "$HOME/.keychain/$(hostname)-sh" ]; then
  # shellcheck disable=SC1090
  . "$HOME/.keychain/$(hostname)-sh"
fi

# Resolve workstation IP(s) to split self/monitor traffic from external visitors.
SELF_IPS=""
if [ -n "${SELF_IP:-}" ]; then
  SELF_IPS="$SELF_IP"
elif [ -r "$SELF_IP_FILE" ]; then
  SELF_IPS="$(grep -vE '^\s*(#|$)' "$SELF_IP_FILE" | tr '\n' ' ' || true)"
else
  detected_ip="$(curl -fsS --max-time 4 https://api.ipify.org 2>/dev/null || true)"
  if [[ "$detected_ip" =~ ^[0-9a-fA-F:.]+$ ]]; then
    SELF_IPS="$detected_ip"
  fi
fi

# Grab all nginx logs (~15 days rotated) plus only recent shiny-server logs
# (last SHINY_WINDOW_DAYS days) so pulls stay fast and small.
ssh -o BatchMode=yes "$VPS" \
  "tar czf - --ignore-failed-read /var/log/nginx 2>/dev/null" \
  | tar xzf - -C "$RAW_DIR" --strip-components=2
gunzip -f "$RAW_DIR"/nginx/*.gz 2>/dev/null || true

ssh -o BatchMode=yes "$VPS" \
  "cd /var/log/shiny-server && find . -maxdepth 1 -type f -name '*.log' -mtime -${SHINY_WINDOW_DAYS} -print0 | tar --null -T - -czf - --ignore-failed-read 2>/dev/null" \
  | tar xzf - -C "$RAW_DIR/shiny-server"

# ---- Aggregate nginx access logs & recent shiny-server logs --------------
python3 - "$RAW_DIR" "$SUMMARY" "$STAMP" "$SELF_IPS" "$SHINY_WINDOW_DAYS" <<'PY'
import sys, re, glob
from pathlib import Path
from collections import Counter, defaultdict

raw_dir = Path(sys.argv[1])
summary_path = Path(sys.argv[2])
stamp = sys.argv[3]
self_ips = set(sys.argv[4].split())
shiny_days = int(sys.argv[5])

MONTHS = {
    "Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04",
    "May": "05", "Jun": "06", "Jul": "07", "Aug": "08",
    "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12",
}
STATIC_RE = re.compile(r"\.(?:css|js|png|jpg|jpeg|gif|svg|ico|woff2?|ttf|map)(?:\?|$)", re.I)
INTERNAL_REF_RE = re.compile(r"globalpatientsafety|faers\.mobi|aers\.mobi", re.I)
LOG_RE = re.compile(
    r'^(?P<ip>\S+) \S+ \S+ \[(?P<day>\d{2})/(?P<mon>[A-Za-z]{3})/(?P<yr>\d{4}):[^\]]+\] '
    r'"(?P<req>[^"]*)" (?P<status>\d{3}) (?P<size>\S+) "(?P<ref>[^"]*)" "(?P<ua>[^"]*)"'
)

nginx_dir = raw_dir / "nginx"
access_files = sorted(glob.glob(str(nginx_dir / "*access*log*")))

total_req = 0
self_req = 0
ext_req = 0
req_per_day_all = Counter()
req_per_day_self = Counter()
req_per_day_ext = Counter()
unique_ips_ext = defaultdict(set)
top_paths_ext = Counter()
top_404_ext = Counter()
status_ext = Counter()
referrers_ext = Counter()
uas_ext = Counter()
ws_upgrades_ext = Counter()
ws_ips_ext = set()

for fpath in access_files:
    with open(fpath, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = LOG_RE.match(line)
            if not m:
                continue
            total_req += 1
            ip = m.group("ip")
            mon = MONTHS.get(m.group("mon"), "00")
            iso_day = f"{m.group('yr')}-{mon}-{m.group('day')}"
            req_per_day_all[iso_day] += 1

            if ip in self_ips:
                self_req += 1
                req_per_day_self[iso_day] += 1
                continue

            ext_req += 1
            req_per_day_ext[iso_day] += 1
            unique_ips_ext[iso_day].add(ip)

            status = m.group("status")
            status_ext[status] += 1

            req_parts = m.group("req").split()
            path = req_parts[1] if len(req_parts) >= 2 else (req_parts[0] if req_parts else "-")

            if not STATIC_RE.search(path):
                top_paths_ext[path] += 1
            if status == "404":
                top_404_ext[path] += 1
            if status == "101" and "/__sockjs__/" in path:
                ws_upgrades_ext[iso_day] += 1
                ws_ips_ext.add(ip)

            ref = m.group("ref")
            if ref and ref != "-" and not INTERNAL_REF_RE.search(ref):
                referrers_ext[ref] += 1

            ua = m.group("ua")
            if ua:
                uas_ext[ua] += 1

# ---- Aggregate shiny-server logs safely (no ARG_MAX shell globs) ---------
shiny_dir = raw_dir / "shiny-server"
worker_counts = Counter()
killed_counts = Counter()
perm_denied_counts = Counter()
error_lines = []

BOILERPLATE_RE = re.compile(
    r"^(?:Execution halted|Listening on http|Attaching package:|The following objects? (?:are|is) masked|"
    r"Loading required package:|Warning: package .* was built under|arrow cpu threads|"
    r"Using .* as value column|.*Use the conflicted package.*|\s*$)"
)
INTERESTING_RE = re.compile(r"error|warning|killed|permission denied|fatal|panic|oom", re.I)

for log_path in sorted(shiny_dir.glob("*.log")):
    name = log_path.name
    # App name is prefix before -shiny-YYYYMMDD-...
    app = name.split("-shiny-")[0] if "-shiny-" in name else name.split("-")[0]
    worker_counts[app] += 1
    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        continue
    for ln in text.splitlines():
        s = ln.strip()
        if not s or BOILERPLATE_RE.match(s):
            continue
        if s == "Killed" or "Killed" in s:
            killed_counts[app] += 1
        if "permission denied" in s.lower():
            perm_denied_counts[app] += 1
        if INTERESTING_RE.search(s):
            error_lines.append(f"{name}: {s}")

out = []
out.append(f"# VPS telemetry summary — pulled {stamp}")
out.append(f"# Raw nginx files: {' '.join(sorted(p.name for p in nginx_dir.iterdir()))}")
out.append(
    f"# Traffic split: total={total_req:,} | self/workstation={self_req:,} "
    f"({(100.0 * self_req / total_req) if total_req else 0:.1f}%) | external={ext_req:,} "
    f"(self_ip_configured={'yes' if self_ips else 'no'})"
)
out.append("")

if access_files:
    days = sorted(req_per_day_all.keys())[-15:]
    out.append("## Requests per day (chronological; external vs self/monitor)")
    out.append(f"{'Day':10s}  {'Total':>7s}  {'Self':>7s}  {'External':>8s}  {'Ext IPs':>7s}  {'Shiny WS':>8s}")
    for d in days:
        out.append(
            f"{d:10s}  {req_per_day_all[d]:7d}  {req_per_day_self[d]:7d}  "
            f"{req_per_day_ext[d]:8d}  {len(unique_ips_ext[d]):7d}  {ws_upgrades_ext[d]:8d}"
        )
    out.append(f"Total external Shiny WebSocket upgrades: {sum(ws_upgrades_ext.values())} from {len(ws_ips_ext)} unique addresses")
    out.append("")

    out.append("## Top 50 external request paths (excluding static assets & self/monitor)")
    for path, cnt in top_paths_ext.most_common(50):
        out.append(f"{cnt:7d} {path}")
    out.append("")

    out.append("## Top 30 external 404 paths")
    for path, cnt in top_404_ext.most_common(30):
        out.append(f"{cnt:7d} {path}")
    out.append("")

    out.append("## External status code distribution")
    for code, cnt in status_ext.most_common():
        out.append(f"{cnt:7d} {code}")
    out.append("")

    out.append("## Top 30 external referrers")
    for ref, cnt in referrers_ext.most_common(30):
        out.append(f"{cnt:7d} {ref}")
    out.append("")

    out.append("## Top 20 external user agents")
    for ua, cnt in uas_ext.most_common(20):
        out.append(f"{cnt:7d} {ua}")
    out.append("")
else:
    out.append("!! No nginx access logs found — check log paths on the VPS.")
    out.append("")

out.append(f"## Shiny-server worker summary (last {shiny_days} days)")
if worker_counts:
    out.append(f"{'App':24s}  {'Workers':>7s}  {'Killed':>7s}  {'PermDenied':>10s}")
    for app, cnt in worker_counts.most_common():
        out.append(f"{app:24s}  {cnt:7d}  {killed_counts[app]:7d}  {perm_denied_counts[app]:10d}")
else:
    out.append("(no shiny-server logs found)")
out.append("")

out.append("## Recent shiny-server app errors/warnings/kills (last 200 non-boilerplate lines)")
if error_lines:
    out.extend(error_lines[-200:])
else:
    out.append("(none found)")

summary_path.write_text("\n".join(out) + "\n", encoding="utf-8")
PY

echo "$SUMMARY"
