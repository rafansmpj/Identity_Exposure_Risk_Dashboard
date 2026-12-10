# Data collection: exact MCP calls

All calls are read-only. Tool prefix: `mcp__remote-devices__tenable__` (or whatever prefix the
Tenable MCP has in the session; the tool names after the prefix are the same).

Base filter used everywhere below (call it `BASE`):

```json
{"property":"product","operator":"=","value":["TENABLE:IE"]},
{"property":"state","operator":"!=","value":["FIXED"]}
```

If the user scoped the run to a tag, also pass `tag="Category:Value"` on every
`tenable_one_search_findings` call.

## Step A: headline totals (3 calls, limit=1, only `total` matters)

| Field | Call |
|---|---|
| `open_total` | `tenable_one_search_findings(filters=[BASE], limit=1)` |
| `fixed_total` | `tenable_one_search_findings(filters=[product=TENABLE:IE, state=FIXED], limit=1)` |
| `severity.<SEV>` | `tenable_one_search_findings(filters=[BASE], severity="<SEV>", limit=1)` for CRITICAL, HIGH, MEDIUM, LOW |

## Step B: weakness inventory by exclusion chain (1 call per weakness name)

This gives an exact count for every weakness type, using about one call per type and
no paging.

```
excluded = []
loop:
  tenable_one_search_findings(
      filters = [BASE] + ([{"property":"finding_name","operator":"!=","value": excluded}] if excluded else []),
      sort    = "finding_name:asc",
      limit   = 1)
  if total == 0: stop
  name = the single result's Name; sev = its Severity
  record {"name": name, "severity": sev, "total_before": total}
  excluded.append(name)
```

- The first call has no exclusion, so its `total` equals `open_total`.
- Record `total_before` = the `total` the call returned **before** `name` was excluded.
  The script derives each count as `total_before[i] - total_before[i+1]`, and uses
  `total_before[last]` alone for the last name, which is correct because the next call
  would return 0.
- Stop when a call returns 0 findings. Record that the chain completed (`"chain_complete": true`).
- Guard: if the chain passes 150 names, stop and set `"chain_complete": false`. The script then
  reports the remainder as "unmapped" using `remaining_after_chain` (the `total` of one more call
  with everything excluded).
- `!=` with a list behaves as NOT IN. It was verified on a live tenant (Dec 2026).
- Sorting is case-insensitive ("Privileged account having…" comes before "Privileged Account Naming…").

### Large tenants: one chain per severity (recommended above ~20k findings)

The NOT IN list grows with every call, and on a 41k-finding tenant calls past about 50 names
became slow enough to time out the device bridge. To avoid that, run **one chain per severity**:
add `severity="CRITICAL"` (then HIGH, MEDIUM, LOW, INFO) to every call in the chain. Each
segment is smaller, its exclusion list is shorter, and a failure loses only one segment.
Record it as:

```json
"chains": [
  {"segment": "CRITICAL", "complete": true,  "remaining": 0,    "items": [{"name": "…", "severity": "CRITICAL", "total_before": 7543}]},
  {"segment": "HIGH",     "complete": false, "remaining": 2897, "items": [ … ]}
]
```

The script merges names that appear in several segments and keeps the highest severity.

### If a call times out or the bridge drops

- These calls are read-only, so retrying once is safe.
- If the connection is gone, stop the segment. Set `complete: false`, and set `remaining` to the
  `total_before` of the **first name you could not finish**. Drop that name from `items`,
  unless you counted it separately with an exact `finding_name = [name]` query. In that case keep
  it and use `remaining = its total_before − its count`.
- The dashboard then shows the remainder as "not inventoried" and warns about it. Never guess
  the split.

## Step C: concentration check (only for names with count >= 500)

For each such name, call it once with `limit=200`:
`tenable_one_search_findings(filters=[BASE, {"property":"finding_name","operator":"=","value":[name]}], limit=200)`
and count distinct `Asset ID` values in the 200 results. Record
`"concentration": {name: {"distinct_assets_in_sample": n, "sample": 200}}`.

If the 200-finding sample covers 5 or fewer assets, the weakness lives on a handful of objects
(e.g. "Too many privileged accounts" produces one finding per member on the domain object).
The dashboard then counts it by asset instead of inflating the picture.

The output is long, so only do this for the few high-volume names.

## Step D: identity assets (5 calls)

| Field | Call |
|---|---|
| `identity_assets.total` | `tenable_one_search_assets(filters='[{"property":"exposure_classes","operator":"=","value":["IDENTITY"]}]', limit=1)` |
| `identity_assets.ACCOUNT` / `IDENTITY` / `GROUP` | same filter plus `asset_class="ACCOUNT"` (then IDENTITY, GROUP), `limit=1` |
| `identity_assets.acr9plus` | same filter plus `{"property":"acr","operator":">=","value":[9]}`, `limit=1` |

## Step E: top risky identities (1 call)

`tenable_one_search_assets(filters='[{"property":"exposure_classes","operator":"=","value":["IDENTITY"]}]', sort="aes:desc", limit=25)`

Record each as `{"id","name","class","aes","acr"}`. The same person often appears twice, as
an ACCOUNT and as an IDENTITY (person) record. Keep both, because the script groups them by name.

## Step F: Tier 0 objects (optional, 1 call per Tier 0 name, limit=20)

For every chain name the catalog maps to `tier0`, list its findings (`limit=20`) and record
`{"name","severity","asset_id"}`. Resolve up to 20 asset IDs to names with
`tenable_one_search_assets(filters='[{"property":"asset_id","operator":"=","value":[ids...]}]')`.

## Step G: affected identities per weakness (powers the click-through detail panel)

For each weakness from step B, sample the objects that have it:

`tenable_one_search_findings(filters=[BASE, {"property":"finding_name","operator":"=","value":[name]}], limit=30)`

Record each result's `Asset ID`, `State` (ACTIVE / RESURFACED) **and the finding `ID`**.
The finding ID is what lets later runs track status and first/last seen. If the weakness has 30
findings or fewer, the sample is the full list.

Then resolve every unique asset ID collected, in chunks of up to 100:

`tenable_one_search_assets(filters='[{"property":"asset_id","operator":"=","value":[ids…]}]', limit=100, sort="aes:desc")`

That returns name, class, AES and ACR. 71 IDs in one call was verified in Dec 2026.

Budget: one call per weakness, plus one call per 100 unique assets. If time is short, cover
in this order: every Tier 0, Critical and High weakness first, then the others by count. A
weakness without a sample still opens in the dashboard, with a "not collected" note.

Because the same identities appear across samples, the dashboard cross-references them.
Each identity row shows the **other weaknesses** it has within the collected samples, and
clicking one jumps to that weakness. Bigger samples (`limit=50` or `100`) give a richer
cross-reference at the cost of longer output.

Record in collection.json:

```json
"affected": {
  "Kerberos pre-authentication misconfiguration": {"limit": 30, "findings": [["07b4a535-… (asset)", "ACTIVE", "62fd2dd9-… (finding id)"], ["765281e6-…", "RESURFACED", "ae16ed38-…"]]}
},
"assets": {
  "07b4a535-…": {"name": "Norbert Mendyka", "class": "ACCOUNT", "aes": 215, "acr": 2}
}
```

## Step H: re-check tracked findings (follow-up runs only)

The ledger (`identity_exposure_ledger.json`) remembers every finding the dashboard has shown,
by finding ID: its weakness, identity, first seen, last seen and state. On a follow-up run, some
of those findings won't be in this run's samples, because they were fixed or simply sampled
differently. Re-check them by ID so their **current status** is known:

1. After writing collection.json, list the IDs to re-check:
   `python scripts/build_dashboard.py collection.json --ledger <previous ledger> --recheck-ids`
   This prints them in chunks of 100.
2. For each chunk, query **without** a state filter, so FIXED findings come back too:
   `tenable_one_search_findings(filters='[{"property":"finding_id","operator":"=","value":[ids…]}]', limit=100)`
   (Verified Dec 2026: returns ACTIVE, RESURFACED and FIXED.)
3. Add `"recheck": {"<finding id>": "<State>"}` to collection.json. An ID that comes back
   with no result can be recorded as `"FIXED"`.

How the dashboard uses this:
- **Status:** Tenable's current state. A finding re-checked as FIXED shows as FIXED, flagged
  "since last run". A finding that was FIXED before and is open again shows as RESURFACED.
- **First seen:** the first run that saw the finding open (kept from the ledger).
- **Last seen:** the latest run that confirmed it open. For a FIXED finding, it's the last run it was still open.
- **NEW:** a finding seen for the first time on a follow-up run.
- **"not re-checked":** a tracked finding that wasn't in this run's sample and wasn't re-checked.

**Why tracked dates:** the MCP doesn't expose Tenable's native `first_observed_at` /
`last_observed_at`. Search results and inventory exports return only asset, name, ID, severity
and state, and date filters are ignored (tested Dec 2026). So the dates are the dashboard's own,
counted from the first run. The panel says so.

## Known MCP behaviour (tested Dec 2026)

- Date filters on `first_observed_at` / `last_observed_at` (`>`, `within last`) are **ignored**
  by the MCP: a future date still returns every finding. Do not build trends from them. Use the
  snapshot ledger instead.
- `apa_asset_*_paths_count` filters return nothing for IDENTITY-class assets, so attack-path
  counts are not available for identities through the MCP.
- `tenable_one_export_inventory` exists, but the chain above is faster and needs no export.
