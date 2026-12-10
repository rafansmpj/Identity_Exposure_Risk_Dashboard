#!/usr/bin/env python3
"""Write a synthetic tenant as two collection.json files (baseline + follow-up). No Tenable access needed.

Usage: python make_fixture.py OUTDIR
"""
import json
import os
import random
import sys

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
rnd = random.Random(7)

# (name, severity, count) — names follow Tenable One Identity Exposure weaknesses
W = [
    ("Unsafe permissions on AdminSDHolder", "CRITICAL", 1),
    ("Too many privileged accounts", "CRITICAL", 900),
    ("Privileged Account Not Protected Against Delegation", "CRITICAL", 400),
    ("Blank password allowed", "HIGH", 600),
    ("Unsafe permissions on account", "HIGH", 350),
    ("Missing MFA for Privileged Account", "HIGH", 12),
    ("Kerberos pre-authentication misconfiguration", "MEDIUM", 500),
    ("Account never used", "MEDIUM", 120),
    ("Dormant account", "MEDIUM", 40),
    ("Never Used Non-Privileged User", "LOW", 300),
    ("Empty Group", "LOW", 9),
]


def chains(weak):
    segs = []
    for sev in ("CRITICAL", "HIGH", "MEDIUM", "LOW"):
        items = sorted([w for w in weak if w[1] == sev], key=lambda w: w[0].lower())
        total = sum(c for _, _, c in items)
        rows = []
        for name, s, c in items:
            rows.append({"name": name, "severity": s, "total_before": total})
            total -= c
        segs.append({"segment": sev, "complete": True, "remaining": 0, "items": rows})
    return segs


assets = {f"asset-{i:04d}": {"name": f"User {i:04d}", "class": "ACCOUNT",
                             "aes": rnd.choice([215, 287, 316, 754, 832]), "acr": rnd.choice([2, 2, 2, 9, 10])}
          for i in range(120)}
assets["asset-sdh"] = {"name": "AdminSDHolder", "class": "RESOURCE", "aes": 0, "acr": None}
for g in range(4):
    assets[f"asset-grp{g}"] = {"name": f"Privileged Group {g}", "class": "GROUP", "aes": 0, "acr": None}

affected, fid = {}, 0
for name, sev, cnt in W:
    if name == "Unsafe permissions on AdminSDHolder":
        pool = ["asset-sdh"]
    elif name == "Too many privileged accounts":
        pool = [f"asset-grp{g}" for g in range(4)]
    else:
        pool = [f"asset-{i:04d}" for i in range(120)]
    n = min(cnt, 30)
    rows = []
    for k in range(n):
        fid += 1
        rows.append([pool[k % len(pool)] if len(pool) < 10 else rnd.choice(pool), "ACTIVE", f"f-{fid:05d}"])
    affected[name] = {"limit": 30, "findings": rows}

base = {
    "run_at": "2026-12-01T12:00:00Z", "tenant_label": "Synthetic test tenant", "scope": "",
    "open_total": sum(c for _, _, c in W), "fixed_total": 0,
    "severity": {s: sum(c for _, sv, c in W if sv == s) for s in ("CRITICAL", "HIGH", "MEDIUM", "LOW")},
    "chains": chains(W),
    "concentration": {"Too many privileged accounts": {"distinct_assets_in_sample": 4, "sample": 30}},
    "identity_assets": {"total": 120, "ACCOUNT": 120, "IDENTITY": 0, "GROUP": 4, "acr9plus": 40},
    "top_identities": [{"id": k, **{x: v[x] for x in ("name", "class", "aes", "acr")}}
                       for k, v in list(assets.items())[:10]],
    "tier0_objects": [{"name": "Unsafe permissions on AdminSDHolder", "severity": "CRITICAL",
                       "asset_id": "asset-sdh", "asset_name": "AdminSDHolder"}],
    "affected": affected, "assets": assets,
}
json.dump(base, open(os.path.join(out, "collection_base.json"), "w"), indent=1)

# follow-up: 300 blank-password findings fixed (5 sampled ones re-check as FIXED), one resurfaced, one new finding,
# Empty Group fully closed
W2 = [(n, s, c - 300 if n == "Blank password allowed" else c) for n, s, c in W if n != "Empty Group"]
fu = json.loads(json.dumps(base))
fu.update({"run_at": "2026-12-08T12:00:00Z", "open_total": sum(c for _, _, c in W2), "fixed_total": 309,
           "severity": {s: sum(c for _, sv, c in W2 if sv == s) for s in ("CRITICAL", "HIGH", "MEDIUM", "LOW")},
           "chains": chains(W2)})
fu["affected"].pop("Empty Group")
bp = fu["affected"]["Blank password allowed"]["findings"]
fixed_ids = [r[2] for r in bp[:5]]
fu["affected"]["Blank password allowed"]["findings"] = bp[5:]
fu["affected"]["Kerberos pre-authentication misconfiguration"]["findings"][0][1] = "RESURFACED"
fu["affected"]["Dormant account"]["findings"].append(["asset-0001", "ACTIVE", "f-new01"])
empty_ids = [r[2] for r in base["affected"]["Empty Group"]["findings"]]
fu["recheck"] = {**{i: "FIXED" for i in fixed_ids}, **{i: "FIXED" for i in empty_ids}}
json.dump(fu, open(os.path.join(out, "collection_followup.json"), "w"), indent=1)
json.dump({"fixed_ids": fixed_ids, "empty_ids": empty_ids}, open(os.path.join(out, "expect.json"), "w"))
print("fixture written to", out)
