#!/usr/bin/env python3
"""Compare Portfolio filled from the export with the saved per-drug cache.

Usage: portfolio_export_compare.py <baseline dir> <report path>
Reads only the saved baseline; never the network.
"""
import collections, json, os, resource, sys, tempfile, time, io
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gps_portfolio as gp

base, report = os.path.expanduser(sys.argv[1]), sys.argv[2]
idx = json.load(open(base + "/vps_cache/drugsfda_index.json"))
def opener(req, timeout=0):
    return open(base + ("/meta.json" if req.full_url.endswith("/meta") else "/export.jsonl.gz"), "rb")
new = gp.SignalCache(tempfile.mkdtemp()); old = gp.SignalCache(base + "/vps_cache/signals")
t = time.time(); print(gp.refresh_export(idx, new, opener=opener))
print(f"seconds {time.time()-t:.1f}  peak MB {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024}")
c = collections.Counter(); out = []; removed = []
for d in gp.group_products(idx["applications"]):
    o, n = old.get(d["key"]), new.get(d["key"])
    if not o or not o.get("ok"): c["no old entry"] += 1; continue
    al = gp.ingredient_aliases(o["rows"], d)
    k = lambda r: (r["drug"], r["event"])
    ok = {k(r): r for r in o["rows"] if gp.row_belongs(r, d, al) and (r.get("n") or 0) >= gp.MIN_N}
    nk = {k(r): r for r in n["rows"]}
    lost = collections.Counter(a for a, _ in ok.keys() - nk.keys())
    gain = collections.Counter(a for a, _ in nk.keys() - ok.keys())
    c["old kept"] += len(ok); c["new kept"] += len(nk); c["lost rows"] += sum(lost.values())
    cap = len(o["rows"]) >= gp.FAERS_ROWS
    c["drugs with lost rows"] += bool(lost)
    c["gained rows, " + ("capped" if cap else "not capped")] += sum(gain.values())
    c["drugs gaining, " + ("capped" if cap else "not capped")] += bool(gain)
    for key in ok.keys() & nk.keys():
        for f in ("eb05", "n", "novel", "trend"):
            a, b = ok[key].get(f) or "", nk[key].get(f) or ""
            if a != b: c[f"{f} differs, old " + ("blank" if a == "" else "filled")] += 1
    so, sn = gp.resolve(d, old), gp.resolve(d, new)
    if so["state"] != sn["state"]: c[f"state {so['state']} -> {sn['state']}"] += 1
    tops = [[(x["event"], x["eb05"]) for x in s["top_signals"]] for s in (so, sn)]
    if tops[0] != tops[1]: c["top-5 differs, " + ("capped" if cap else "not capped")] += 1
    if lost: removed.append((d["label"], lost))
    if lost: out.append(f"LOST  {d['label']} {d['ingredients']} aliases {sorted(al)} -> {n['aliases']}: {dict(lost)}")
    if gain and not cap: out.append(f"GAIN  {d['label']} {d['ingredients']} aliases {sorted(al)} -> {n['aliases']}: {dict(gain)}")
    if so["state"] != sn["state"]: out.append(f"STATE {d['label']} {so['state']} -> {sn['state']}")
    if tops[0] != tops[1]: out.append(f"TOP5  {'cap' if cap else 'nocap'} {d['label']}: {tops[0]} -> {tops[1]}")
with open(report + ".removed.md", "w") as fh:
    fh.write("# Every row the export switch removes\n\nEach line: name in the FAERS report, number of rows removed.\n")
    for label, names in removed:
        fh.write(f"\n## {label}\n\n" + "".join(f"- {a}: {m}\n" for a, m in sorted(names.items())))
open(report, "w").write("\n".join(out) + "\n")
for key in sorted(c): print(f"{c[key]:8d}  {key}")
