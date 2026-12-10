#!/usr/bin/env python3
"""Build the Tenable Identity Exposure Risk dashboard (standalone HTML).

Usage:
  python build_dashboard.py collection.json [--out OUTDIR] [--ledger identity_exposure_ledger.json] [--lang en|pt]
  python build_dashboard.py collection.json --ledger identity_exposure_ledger.json --recheck-ids

--out defaults to $IE_OUT, else /mnt/user-data/outputs when it exists, else the current folder.

Inputs
  collection.json  data gathered through the Tenable MCP (format: references/collection.md and SKILL.md)
  --ledger         the ledger from earlier runs (optional). The new run is appended to it.

Outputs (in OUTDIR)
  identity_exposure_dashboard_<stamp>.html
  identity_exposure_snapshot_<stamp>.json
  identity_exposure_ledger.json   (all runs, newest last; keep it for the next run)
"""
import argparse
import datetime as dt
import html
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CATALOG = os.path.join(HERE, "..", "references", "catalog.json")
SEV_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
LEDGER_SCHEMA = "ie-ledger/1.0"   # bump only when the ledger fields change (see CHANGELOG)


def default_out():
    if os.environ.get("IE_OUT"):
        return os.environ["IE_OUT"]
    if os.path.isdir("/mnt/user-data/outputs"):
        return "/mnt/user-data/outputs"
    return os.getcwd()


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def classify(name, catalog):
    low = name.lower()
    for cat in catalog["categories"]:
        if any(k in low for k in cat["keywords"]):
            return cat["id"]
    return "other"


def effort_for(name, catalog):
    low = name.lower()
    for kw, eff in catalog["effort_rules"]["rules"]:
        if kw in low:
            return eff
    return 2


def _segment_counts(items, complete, remaining):
    out = []
    for i, item in enumerate(items):
        before = int(item["total_before"])
        if i + 1 < len(items):
            after = int(items[i + 1]["total_before"])
        else:
            after = 0 if complete else int(remaining or 0)
        cnt = before - after
        if cnt < 0:
            raise SystemExit(f"Chain totals go up at '{item['name']}' ({before} -> {after}); check the collection order.")
        out.append({"name": item["name"], "severity": (item.get("severity") or "INFO").upper(), "count": cnt})
    return out


def chain_counts(col):
    """Turn the exclusion chain(s) into per-name counts.

    Accepts either a single chain (col["chain"], col["chain_complete"], col["remaining_after_chain"])
    or several segments (col["chains"] = [{"segment","items","complete","remaining"}]), e.g. one per
    severity. Names that appear in several segments are summed, keeping the highest severity.
    Sets col["chain_complete"] / col["remaining_after_chain"] for the whole run.
    """
    if "chains" in col:
        segs = col["chains"]
    else:
        segs = [{"segment": "all", "items": col.get("chain", []),
                 "complete": col.get("chain_complete", True), "remaining": col.get("remaining_after_chain", 0)}]
    merged, rem, complete = {}, 0, True
    for s in segs:
        if not s.get("complete", True):
            complete = False
            rem += int(s.get("remaining", 0) or 0)
        for w in _segment_counts(s.get("items", []), s.get("complete", True), s.get("remaining", 0)):
            m = merged.get(w["name"])
            if m is None:
                merged[w["name"]] = dict(w)
            else:
                m["count"] += w["count"]
                if SEV_ORDER.index(w["severity"]) < SEV_ORDER.index(m["severity"]):
                    m["severity"] = w["severity"]
    col["chain_complete"] = complete
    col["remaining_after_chain"] = rem
    return list(merged.values())


def build(col, catalog, ledger, tracked_prev=None):
    weights = catalog["severity_weight"]
    cats = {c["id"]: c for c in catalog["categories"]}
    prev = ledger[-1] if ledger else None
    prev_counts = prev["weakness_counts"] if prev else {}

    conc = col.get("concentration", {})
    weaknesses = []
    for w in chain_counts(col):
        c = conc.get(w["name"])
        concentrated = bool(c and w["count"] >= 100 and c.get("distinct_assets_in_sample", 999) <= 5)
        p = prev_counts.get(w["name"])
        weaknesses.append({
            **w,
            "category": classify(w["name"], catalog),
            "effort": effort_for(w["name"], catalog),
            "weight": weights.get(w["severity"], 0),
            "prev": p,
            "delta": None if p is None else w["count"] - p,
            "is_new": prev is not None and p is None,
            "concentrated": concentrated,
            "distinct_sample": c.get("distinct_assets_in_sample") if c else None,
        })
    weaknesses.sort(key=lambda w: (-w["weight"], -w["count"]))

    closed = []
    if prev:
        cur = {w["name"] for w in weaknesses}
        closed = [{"name": n, "prev": v} for n, v in prev_counts.items() if n not in cur]

    if not col.get("chain_complete", True):
        rem = int(col.get("remaining_after_chain", 0))
        if rem:
            weaknesses.append({"name": "(not inventoried: chain stopped early)", "severity": "INFO", "count": rem,
                               "category": "other", "effort": 2, "weight": 0, "prev": None, "delta": None,
                               "is_new": False, "concentrated": False, "distinct_sample": None})

    # weighted risk = count x severity weight; rank, share of total, Pareto grade
    total_risk = sum(w["count"] * w["weight"] for w in weaknesses) or 1
    cum = 0.0
    for r, w in enumerate(sorted([x for x in weaknesses if x["weight"] > 0 and not x["name"].startswith("(")],
                                 key=lambda x: -x["count"] * x["weight"]), 1):
        w["risk"] = w["count"] * w["weight"]
        w["share"] = round(100.0 * w["risk"] / total_risk, 2)
        w["rank"] = r
        # grade by cumulative share of total risk: A = the weaknesses that make up the first 50%,
        # B = up to 80%, C = up to 95%, D = the long tail
        w["grade"] = "A" if cum < 50 else "B" if cum < 80 else "C" if cum < 95 else "D"
        cum += w["share"]
    for w in weaknesses:
        w.setdefault("risk", 0); w.setdefault("share", 0); w.setdefault("rank", None); w.setdefault("grade", None)

    # categories
    categories = []
    for cdef in catalog["categories"]:
        items = [w for w in weaknesses if w["category"] == cdef["id"]]
        if not items:
            continue
        categories.append({
            "id": cdef["id"], "color": cdef["color"], "label": cdef["label"], "why": cdef["why"], "fix": cdef["fix"],
            "count": sum(w["count"] for w in items),
            "types": len(items),
            "risk": sum(w["count"] * w["weight"] for w in items),
            "crit_high": sum(w["count"] for w in items if w["severity"] in ("CRITICAL", "HIGH")),
            "top": [{"name": w["name"], "count": w["count"], "severity": w["severity"], "risk": w["risk"],
                     "share": w["share"], "rank": w["rank"], "grade": w["grade"], "weight": w["weight"]}
                    for w in sorted([x for x in items if not x["name"].startswith("(")], key=lambda x: (-x["risk"], -x["weight"]))],
        })
    for r, c in enumerate(sorted(categories, key=lambda c: -c["risk"]), 1):
        c["rank"] = r
        c["share"] = round(100.0 * c["risk"] / total_risk, 1)
    tier0 = next((c for c in categories if c["id"] == "tier0"), None)
    rest = sorted([c for c in categories if c["id"] != "tier0"], key=lambda c: -c["risk"])
    categories = ([tier0] if tier0 else []) + rest

    # quick wins
    qw = []
    for w in weaknesses:
        if w["weight"] == 0 or w["name"].startswith("("):
            continue
        score = w["weight"] * math.log10(w["count"] + 1) / w["effort"]
        if w["concentrated"]:
            score *= 1.5
        if w["category"] == "tier0":
            score *= 1.5
        qw.append({"name": w["name"], "severity": w["severity"], "count": w["count"], "effort": w["effort"],
                   "category": w["category"], "concentrated": w["concentrated"], "score": round(score, 2)})
    qw.sort(key=lambda q: -q["score"])
    qw = qw[:10]

    # identities: merge ACCOUNT + IDENTITY records of the same person
    people = {}
    for a in col.get("top_identities", []):
        key = a["name"].strip().lower()
        p = people.setdefault(key, {"name": a["name"], "classes": [], "aes": 0, "acr": 0})
        if a.get("class") and a["class"] not in p["classes"]:
            p["classes"].append(a["class"])
        p["aes"] = max(p["aes"], int(a.get("aes") or 0))
        p["acr"] = max(p["acr"], float(a.get("acr") or 0))
    identities = sorted(people.values(), key=lambda p: (-p["aes"], -p["acr"]))[:15]

    sev = col.get("severity", {})
    if not sev:
        for w in weaknesses:
            sev[w["severity"]] = sev.get(w["severity"], 0) + w["count"]
    open_total = int(col["open_total"])
    fixed_total = int(col.get("fixed_total", 0))
    crit_high = int(sev.get("CRITICAL", 0)) + int(sev.get("HIGH", 0))

    snapshot = {
        "run_at": col["run_at"],
        "tenant_label": col.get("tenant_label", ""),
        "scope": col.get("scope", ""),
        "open_total": open_total,
        "fixed_total": fixed_total,
        "crit_high": crit_high,
        "weakness_types": len([w for w in weaknesses if not w["name"].startswith("(")]),
        "category_counts": {c["id"]: c["count"] for c in categories},
        "weakness_counts": {w["name"]: w["count"] for w in weaknesses if not w["name"].startswith("(")},
    }

    ia = col.get("identity_assets", {})
    kpis = {
        "open_total": open_total,
        "fixed_total": fixed_total,
        "fix_rate": round(100.0 * fixed_total / (open_total + fixed_total), 2) if (open_total + fixed_total) else 0,
        "crit_high": crit_high,
        "types": snapshot["weakness_types"],
        "identity_assets": ia.get("total"),
        "acr9plus": ia.get("acr9plus"),
        "classes": {k: ia.get(k) for k in ("ACCOUNT", "IDENTITY", "GROUP") if ia.get(k) is not None},
        "prev_open": prev["open_total"] if prev else None,
        "prev_fixed": prev["fixed_total"] if prev else None,
        "prev_crit_high": prev.get("crit_high") if prev else None,
        "prev_run": prev["run_at"] if prev else None,
    }

    trend = [{"run_at": s["run_at"], "open": s["open_total"], "fixed": s["fixed_total"], "crit_high": s.get("crit_high", 0)}
             for s in (ledger + [snapshot])]

    # ---- affected identities per weakness (step G) + per-finding tracking across runs (step H) ----
    # Row = [asset_index, status, first_seen, last_seen, finding_id, flag]
    #   status: ACTIVE / RESURFACED / FIXED (Tenable state, re-checked by finding_id)
    #   first_seen / last_seen: first and last run of this skill that saw the finding open
    #   flag: "new" (first seen this run, not the baseline), "fixed" (fixed since it was last seen open),
    #         "unchecked" (tracked earlier, outside this run's sample and not re-checked)
    run_at = col["run_at"]
    run_day = run_at[:10]
    baseline = not ledger
    tracked_prev = tracked_prev or {}
    recheck = {k: (v or "").upper() for k, v in col.get("recheck", {}).items()}
    widx = {w["name"]: i for i, w in enumerate(weaknesses)}
    raw_assets = col.get("assets", {})
    asset_list, aidx, details, asset_weak = [], {}, {}, []
    tracked = {}

    def asset_index(aid, meta=None):
        if aid not in aidx:
            a = raw_assets.get(aid) or {}
            if not a and meta:
                a = {"name": meta[0], "class": meta[1], "aes": meta[2], "acr": meta[3]}
            aidx[aid] = len(asset_list)
            asset_list.append([a.get("name") or aid[:8] + "…", a.get("class", ""), int(a.get("aes") or 0), a.get("acr")])
            asset_weak.append([])
        return aidx[aid]

    def add_row(wname, row, aid, open_now):
        d = details.setdefault(wname, {"rows": [], "sampled": 0, "limit": 0})
        d["rows"].append(row)
        if open_now and widx[wname] not in asset_weak[row[0]]:
            asset_weak[row[0]].append(widx[wname])

    # current samples
    for wname, aff in col.get("affected", {}).items():
        if wname not in widx:
            continue
        details.setdefault(wname, {"rows": [], "sampled": 0, "limit": aff.get("limit", 0)})
        for f in aff.get("findings", []):
            if isinstance(f, dict):
                aid, state, fid = f["asset_id"], f.get("state", "ACTIVE"), f.get("finding_id")
            else:
                aid, state, fid = f[0], f[1] if len(f) > 1 else "ACTIVE", f[2] if len(f) > 2 else None
            state = (state or "ACTIVE").upper()
            i = asset_index(aid)
            prev = tracked_prev.get(fid) if fid else None
            first = prev["first"] if prev else run_day
            flag = "new" if (not prev and not baseline) else ""
            if prev and prev.get("state") == "FIXED" and state != "FIXED":
                state = "RESURFACED"
            add_row(wname, [i, state, first, run_day, fid, flag], aid, state != "FIXED")
            details[wname]["sampled"] += 1
            if fid:
                tracked[fid] = {"w": wname, "a": aid, "first": first, "last": run_day, "state": state,
                                "asset": asset_list[i]}

    # findings tracked in earlier runs but not in this run's samples
    for fid, t in tracked_prev.items():
        if fid in tracked or t["w"] not in widx:
            continue
        i = asset_index(t["a"], t.get("asset"))
        if fid in recheck:
            st = recheck[fid] or "FIXED"
            if st == "FIXED":
                flag = "fixed" if t.get("state") != "FIXED" else ""
                row = [i, "FIXED", t["first"], t["last"], fid, flag]
                tracked[fid] = {**t, "state": "FIXED", "fixed_on": t.get("fixed_on") or run_day}
            else:
                row = [i, st, t["first"], run_day, fid, ""]
                tracked[fid] = {**t, "state": st, "last": run_day}
        else:
            row = [i, t.get("state", "ACTIVE"), t["first"], t["last"], fid, "unchecked"]
            tracked[fid] = t
        add_row(t["w"], row, t["a"], row[1] != "FIXED")
    for d in details.values():
        d["limit"] = d["limit"] or d["sampled"]

    grade_counts = {g: sum(1 for w in weaknesses if w["grade"] == g) for g in "ABCD"}
    data = {
        "risk_total": total_risk,
        "grade_counts": grade_counts,
        "meta": {"run_at": col["run_at"], "tenant": col.get("tenant_label", ""), "scope": col.get("scope", ""),
                 "chain_complete": col.get("chain_complete", True)},
        "kpis": kpis,
        "severity": {s: int(sev.get(s, 0)) for s in SEV_ORDER},
        "categories": categories,
        "weaknesses": weaknesses,
        "closed": closed,
        "quick_wins": qw,
        "identities": identities,
        "tier0_objects": col.get("tier0_objects", []),
        "trend": trend,
        "assets": asset_list,
        "details": details,
        "asset_weak": asset_weak,
        "tracking": {"baseline": baseline, "runs": len(ledger) + 1, "rechecked": len(recheck)},
        "cat_labels": {c["id"]: c["label"] for c in catalog["categories"]},
        "cat_colors": {c["id"]: c["color"] for c in catalog["categories"]},
        "cat_fix": {c["id"]: c["fix"] for c in catalog["categories"]},
    }
    return data, snapshot, tracked


def render(data, lang):
    with open(os.path.join(HERE, "template.html"), encoding="utf-8") as f:
        tpl = f.read()
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return (tpl.replace("__DATA__", payload)
               .replace("__LANG__", lang)
               .replace("__TITLE__", html.escape("Identity Exposure Risk Dashboard")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("collection")
    ap.add_argument("--out")
    ap.add_argument("--ledger")
    ap.add_argument("--catalog", default=DEFAULT_CATALOG)
    ap.add_argument("--lang", default="en", choices=["en", "pt"])
    ap.add_argument("--recheck-ids", action="store_true",
                    help="print, in chunks of 100, the tracked finding IDs from --ledger that are not in this "
                         "run's samples (to re-check by finding_id in step H), then exit")
    a = ap.parse_args()
    if a.recheck_ids:
        led = load_json(a.ledger) if a.ledger and os.path.exists(a.ledger) else {}
        tr = led.get("tracked", {}) if isinstance(led, dict) else {}
        col = load_json(a.collection)
        seen = set()
        for aff in col.get("affected", {}).values():
            for f in aff.get("findings", []):
                fid = f.get("finding_id") if isinstance(f, dict) else (f[2] if len(f) > 2 else None)
                if fid:
                    seen.add(fid)
        ids = [k for k in tr if k not in seen]
        chunks = [ids[i:i + 100] for i in range(0, len(ids), 100)]
        print(json.dumps({"to_recheck": len(ids), "chunks": chunks}, indent=1))
        return
    a.out = a.out or default_out()

    col = load_json(a.collection)
    for k in ("run_at", "open_total"):
        if k not in col:
            sys.exit(f"collection.json is missing '{k}'")
    if "chain" not in col and "chains" not in col:
        sys.exit("collection.json needs 'chain' or 'chains'")
    catalog = load_json(a.catalog)
    raw_ledger = load_json(a.ledger) if a.ledger and os.path.exists(a.ledger) else []
    tracked_prev = raw_ledger.get("tracked", {}) if isinstance(raw_ledger, dict) else {}
    ledger = raw_ledger.get("runs", []) if isinstance(raw_ledger, dict) else raw_ledger
    ledger = [s for s in ledger if s.get("run_at") != col["run_at"]]

    data, snap, tracked = build(col, catalog, ledger, tracked_prev)
    os.makedirs(a.out, exist_ok=True)
    stamp = dt.datetime.fromisoformat(col["run_at"].replace("Z", "+00:00")).strftime("%Y%m%d_%H%M")
    html_path = os.path.join(a.out, f"identity_exposure_dashboard_{stamp}.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(render(data, a.lang))
    with open(os.path.join(a.out, f"identity_exposure_snapshot_{stamp}.json"), "w", encoding="utf-8") as f:
        json.dump(snap, f, indent=2, ensure_ascii=False)
    with open(os.path.join(a.out, "identity_exposure_ledger.json"), "w", encoding="utf-8") as f:
        json.dump({"schema": LEDGER_SCHEMA, "runs": ledger + [snap], "tracked": tracked}, f, indent=1, ensure_ascii=False)

    k = data["kpis"]
    print(f"OK {html_path}")
    print(f"open={k['open_total']} fixed={k['fixed_total']} crit_high={k['crit_high']} types={k['types']} "
          f"categories={len(data['categories'])} runs_in_ledger={len(data['trend'])}")
    total_chain = sum(w["count"] for w in data["weaknesses"])
    if total_chain != k["open_total"]:
        print(f"WARNING: weakness counts sum to {total_chain}, open_total is {k['open_total']}")


if __name__ == "__main__":
    main()
