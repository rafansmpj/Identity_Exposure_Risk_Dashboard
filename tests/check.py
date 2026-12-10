#!/usr/bin/env python3
"""Check the baseline + follow-up outputs built by run_test.sh. Prints PASS/FAIL lines; exits 1 on any FAIL."""
import glob
import json
import os
import re
import sys

work = sys.argv[1]
fails = 0


def check(cond, msg):
    global fails
    print(("PASS " if cond else "FAIL ") + msg)
    fails += 0 if cond else 1


def data(html_path):
    h = open(html_path, encoding="utf-8").read()
    return json.loads(re.search(r"const D = (.*?);\nlet L", h, re.S).group(1))


b = data(glob.glob(os.path.join(work, "base", "*.html"))[0])
f = data(glob.glob(os.path.join(work, "followup", "*.html"))[0])
exp = json.load(open(os.path.join(work, "expect.json")))
led = json.load(open(os.path.join(work, "followup", "identity_exposure_ledger.json")))

check(sum(w["count"] for w in b["weaknesses"]) == b["kpis"]["open_total"], "baseline: weakness counts sum to open_total")
check(sum(w["count"] for w in f["weaknesses"]) == f["kpis"]["open_total"], "follow-up: weakness counts sum to open_total")
check(b["kpis"]["types"] == 11 and f["kpis"]["types"] == 10, "weakness types 11 -> 10")
check(any(c["id"] == "tier0" for c in b["categories"]) and b["categories"][0]["id"] == "tier0", "Tier 0 group listed first")
grades = [w["grade"] for w in sorted(b["weaknesses"], key=lambda w: w["rank"] or 999) if w["grade"]]
check(grades[0] == "A" and set(grades) <= set("ABCD") and grades == sorted(grades), "grades A..D follow rank order")
check(abs(sum(w["share"] for w in b["weaknesses"]) - 100) < 0.5, "risk shares sum to ~100%")
bp = next(w for w in f["weaknesses"] if w["name"] == "Blank password allowed")
check(bp["delta"] == -300, "Blank password allowed delta = -300")
check(any(c["name"] == "Empty Group" for c in f["closed"]), "Empty Group listed as closed since previous run")

rows = f["details"]["Blank password allowed"]["rows"]
fixed = [r for r in rows if r[4] in exp["fixed_ids"]]
check(len(fixed) == 5 and all(r[1] == "FIXED" and r[5] == "fixed" for r in fixed), "5 re-checked findings shown FIXED, flagged fixed")
check(all(r[2] == "2026-12-01" and r[3] == "2026-12-01" for r in fixed), "fixed findings keep first/last seen of the baseline")
open_rows = [r for r in rows if r[1] != "FIXED"]
check(all(r[2] == "2026-12-01" and r[3] == "2026-12-08" for r in open_rows), "open findings: first seen baseline, last seen follow-up")
kp = f["details"]["Kerberos pre-authentication misconfiguration"]["rows"]
check(any(r[1] == "RESURFACED" for r in kp), "resurfaced finding shown RESURFACED")
dn = f["details"]["Dormant account"]["rows"]
check(any(r[4] == "f-new01" and r[5] == "new" and r[2] == "2026-12-08" for r in dn), "new finding flagged NEW, first seen follow-up")
check(led.get("schema", "").startswith("ie-ledger/") and len(led["runs"]) == 2, "ledger has schema and 2 runs")
check(all(led["tracked"][i]["state"] == "FIXED" for i in exp["fixed_ids"]), "ledger tracks the fixed findings as FIXED")
check(len(f["trend"]) == 2 and f["trend"][1]["open"] < f["trend"][0]["open"], "trend shows open findings going down")

print(f"\n{fails} failure(s)")
sys.exit(1 if fails else 0)
