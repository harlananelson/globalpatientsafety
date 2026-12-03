#!/usr/bin/env python3
"""Weekly check: is newer FAERS, RxNorm or label data available than we use?

Downloads and changes no data. Opens or comments on one GitHub issue when
something is newer, or when a check could not run. --dry-run only prints.
Exit: 0 up to date, 1 something newer, 2 a check failed.
"""
import argparse, datetime as dt, glob, json, os, re, subprocess, sys, urllib.request

HOME = os.path.expanduser("~")
DATA = os.path.join(HOME, "data/faers-pipeline")
REPO = "harlananelson/globalpatientsafety"
TITLE = "Data update available"
LABEL_MAX_AGE_DAYS = 90


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "data-freshness-check/1"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8", "replace")


def newest_quarter(html):
    """Newest ASCII quarter on FDA's page. (FDA answers 200 for files that do not exist.)"""
    found = re.findall(r"faers_ascii_(\d{4})q([1-4])", html, re.I)
    if not found:
        raise ValueError("no quarter found on the FDA page")
    year, quarter = max((int(y), int(q)) for y, q in found)
    return f"{year}Q{quarter}"


def local_quarter(root):
    found = [tuple(map(int, re.search(r"year=(\d+)/quarter=(\d)", p).groups()))
             for p in glob.glob(root + "/year=*/quarter=*")]
    if not found:
        raise ValueError(f"no quarters in {root}")
    return "%dQ%d" % max(found)


def local_rxnorm(folder):
    found = [dt.datetime.strptime(m.group(1), "%m%d%Y").date() for m in
             (re.search(r"RxNorm_full_(\d{8})\.zip$", p) for p in glob.glob(folder + "/*.zip")) if m]
    if not found:
        raise ValueError(f"no RxNorm release in {folder}")
    return max(found)


def check_faers():
    new = newest_quarter(get("https://fis.fda.gov/extensions/FPD-QDE-FAERS/FPD-QDE-FAERS.html"))
    have = local_quarter(DATA + "/contingency/source=faers")
    return new > have, f"FDA reports: newest {new}, this computer {have}"


def check_live():
    new = newest_quarter(get("https://fis.fda.gov/extensions/FPD-QDE-FAERS/FPD-QDE-FAERS.html"))
    live = json.loads(get("https://faers.mobi/signals/export/meta"))["through"]
    return new > live, f"Live site: newest FDA {new}, faers.mobi {live}"


def check_rxnorm():
    version = json.loads(get("https://rxnav.nlm.nih.gov/REST/version.json"))["version"]
    new = dt.datetime.strptime(version, "%d-%b-%Y").date()
    have = local_rxnorm(DATA + "/raw/rxnorm")
    return new > have, f"Drug names (RxNorm): newest {new}, this computer {have}"


def check_labels():
    with open(DATA + "/output/fda_labels_v2.manifest.json") as fh:
        built = dt.datetime.fromisoformat(json.load(fh)["built_at"]).date()
    age = (dt.date.today() - built).days
    return age > LABEL_MAX_AGE_DAYS, f"Drug labels: built {built}, {age} days old (limit {LABEL_MAX_AGE_DAYS})"


def run_checks(checks):
    lines, newer, failed = [], False, False
    for check in checks:
        try:
            is_newer, text = check()
            newer |= is_newer
            lines.append(("UPDATE  " if is_newer else "ok      ") + text)
        except Exception as exc:  # one failed source must not hide the others
            failed = True
            lines.append(f"FAILED  {check.__name__}: {exc}")
    return lines, newer, failed


def report(lines):
    body = "Weekly data check. Nothing was downloaded or published.\n\n```\n" + "\n".join(lines) + "\n```\n"
    out = subprocess.run(["gh", "issue", "list", "--repo", REPO, "--state", "open", "--search",
                          f'"{TITLE}" in:title', "--json", "number,title"],
                         check=True, capture_output=True, text=True).stdout
    hits = [i["number"] for i in json.loads(out) if i["title"] == TITLE]
    if hits:
        cmd = ["gh", "issue", "comment", str(hits[0]), "--repo", REPO, "--body", body]
    else:
        cmd = ["gh", "issue", "create", "--repo", REPO, "--title", TITLE, "--body", body]
    print(subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.strip())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    lines, newer, failed = run_checks([check_faers, check_live, check_rxnorm, check_labels])
    print(dt.datetime.now().isoformat(timespec="seconds"), *lines, sep="\n")
    if (newer or failed) and not args.dry_run:
        report(lines)
    return 2 if failed else 1 if newer else 0


if __name__ == "__main__":
    sys.exit(main())
