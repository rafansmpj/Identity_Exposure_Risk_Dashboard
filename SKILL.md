---
name: "tenable-identity-exposure-dashboard"
metadata:
  version: "1.0.0"
description: "Standalone-HTML Identity Exposure Risk dashboard (dark, EN/PT) built live from Tenable One via the Tenable MCP (product TENABLE:IE). Gives an exact count for every AD and Entra ID weakness type through an exclusion chain. Shows a Tier 0 / control-plane panel, attack-technique groups (Kerberos & delegation, ACL abuse, credentials, stale accounts, privileged sprawl, Entra ID) with fix guidance, quick wins ranked by risk per effort, top risky identities by AES/ACR, and new vs. fixed trend from a snapshot ledger. Use for identity exposure dashboard, Identity Exposure risks, AD or Entra ID weaknesses, IoE, Kerberoasting or AS-REP exposure, dormant or privileged accounts, identity hygiene, Tier 0 exposure, or a re-run or follow-up, or when given an identity_exposure_ledger.json. PT - painel de Identity Exposure, riscos de identidade, fraquezas do AD, contas inativas. Read-only."
---

# Tenable Identity Exposure Risk Dashboard

Builds a standalone HTML dashboard of the Identity Exposure (AD + Entra ID) risk in a
Tenable One tenant. All data comes live from the Tenable MCP, read-only. Each run saves
a snapshot to a ledger, so the next run can show what was fixed, what is new and the trend.

Files in this skill:
- `references/collection.md`: the exact MCP calls, in order. **Read it before collecting.**
- `references/catalog.json`: maps weakness names to attack-technique groups, with
  fix guidance (EN/PT), severity weights and effort rules. Edit it to re-map weaknesses.
- `scripts/build_dashboard.py` + `scripts/template.html`: render the dashboard (Python 3 stdlib only).
- `scripts/bump_version.py`: maintainer tool to bump the version in `VERSION`, this file and `listing.yaml`.
- `tests/`: offline test with a synthetic tenant. No Tenable access needed.

## Where it runs: paths and tools by environment

The skill works in **Claude Desktop / claude.ai** (uploaded as `tenable-identity-exposure-dashboard.skill`)
and in **Claude Code** (this repository cloned into `~/.claude/skills/tenable-identity-exposure-dashboard` or
`<project>/.claude/skills/tenable-identity-exposure-dashboard`). The flow is the same; only file locations and
a few tools differ. Resolve these placeholders once, before step 1:

| Placeholder | Claude Desktop / claude.ai (sandbox) | Claude Code |
|-------------|--------------------------------------|-------------|
| `$SKILL_DIR`: this skill's files | the folder holding this `SKILL.md` | the folder holding this `SKILL.md` |
| `$IE_IN`: files from the user (previous ledger) | `/mnt/user-data/uploads/` | the current working directory, plus any path the user names |
| `$IE_OUT`: files for the user (dashboard, ledger) | `/mnt/user-data/outputs/` | the current working directory |

To tell which applies: if `/mnt/user-data/uploads` exists, use the Desktop/claude.ai column, otherwise the Claude Code
column. Keep scratch files (`collection.json`) in `$IE_OUT/ie_work/`. `build_dashboard.py` defaults `--out` to
`$IE_OUT` from the environment, else `/mnt/user-data/outputs` when it exists, else the current folder.

| Need | Claude Desktop / claude.ai | Claude Code |
|------|----------------------------|-------------|
| Start-of-run questions | `AskUserQuestion` | `AskUserQuestion` |
| Tenable data | Tenable One MCP connector (`tenable_one_search_findings`, `tenable_one_search_assets`) | the same Tenable One MCP server added to Claude Code (same tool names, prefix may differ) |
| Hand a file to the user | `SendUserFile` (or `present_files`) | write it to `$IE_OUT` and give its path; also `SendUserFile` if present |
| Previous ledger | uploaded file in `$IE_IN` | a path in the working folder or one the user gives |

Skip any tool that isn't in the session, and never stop a run because a Desktop-only tool is missing.

## 1. Ask first (one round, AskUserQuestion if available)

1. **First run or follow-up?** For a follow-up, ask for the previous `identity_exposure_ledger.json`.
2. **Default language** of the dashboard: EN or PT. The page has a toggle either way.
3. **Scope**: whole tenant (default) or one tag (`Category:Value`).
4. **Tenant label** for the header, e.g. the customer name (optional).

If no one answers, use: first run, EN, whole tenant, no label. Say which defaults you used.

## 2. Collect (follow references/collection.md)

Do steps A to E, then G (affected identities per weakness, sampled at 30, keeping each
finding ID; asset IDs resolved in chunks of 100), plus F if there are Tier 0 weaknesses.
**On a follow-up run, also do step H:** run `build_dashboard.py collection.json --ledger
<previous ledger> --recheck-ids` (from `$SKILL_DIR/scripts/`), query those finding IDs with no state filter, and add the
`recheck` map. That gives each tracked finding its current status (ACTIVE / RESURFACED /
FIXED) and its first/last seen. Use `limit=1` for every count
call. Only `total` and the first result matter, so don't page and don't print large result sets.

The core is **step B, the exclusion chain**. Query open IE findings sorted by
`finding_name:asc` with `limit=1`, excluding all names seen so far
(`finding_name != [list]`), until the total reaches 0. Each call returns the next
weakness name, its severity and the total before excluding it. About one call per
weakness type gives exact counts. Typical tenants have 30–80 types.

Work through the chain without commentary between calls. If it passes 150 names, stop
and record `chain_complete: false`.

**If `open_total` is above ~20,000, run one chain per severity** (the `chains` format in
collection.md). A single long chain timed out the device bridge on a 41k-finding tenant
after about 50 names. If a call times out, retry it once; the calls are read-only. If the
bridge drops, close the segment as incomplete as collection.md describes and build anyway.
The dashboard will flag the part that wasn't inventoried.

## 3. Write collection.json

```json
{
  "run_at": "2026-12-10T13:00:00Z",
  "tenant_label": "Acme",
  "scope": "",
  "open_total": 41388,
  "fixed_total": 4,
  "severity": {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0},
  "chain_complete": true,
  "chain": [
    {"name": "Ability of Standard Accounts to Register Applications", "severity": "LOW", "total_before": 41388},
    {"name": "Account never used", "severity": "MEDIUM", "total_before": 41386}
  ],
  "remaining_after_chain": 0,
  "concentration": {"Too many privileged accounts": {"distinct_assets_in_sample": 5, "sample": 200}},
  "identity_assets": {"total": 12598, "ACCOUNT": 0, "IDENTITY": 0, "GROUP": 0, "acr9plus": 6008},
  "top_identities": [{"id": "…", "name": "Mammie Trezvant", "class": "ACCOUNT", "aes": 867, "acr": 10}],
  "tier0_objects": [{"name": "Unsafe permissions on AdminSDHolder", "severity": "CRITICAL", "asset_id": "…", "asset_name": "corp.local"}],
  "affected": {"Kerberos pre-authentication misconfiguration": {"limit": 30, "findings": [["07b4a535-…", "ACTIVE"]]}},
  "assets": {"07b4a535-…": {"name": "Norbert Mendyka", "class": "ACCOUNT", "aes": 215, "acr": 2}}
}
```

`run_at` is the UTC time of collection. `severity` may be omitted; the script then sums it
from the chain. Every number must come from an MCP result. Never estimate.

## 4. Build

```bash
python "$SKILL_DIR/scripts/build_dashboard.py" "$IE_OUT/ie_work/collection.json" --out "$IE_OUT" --lang en \
       [--ledger "$IE_IN/identity_exposure_ledger.json"]
```

The script prints a check line. If it warns that the chain sum differs from `open_total`,
findings changed during collection or a step was skipped. Re-run the chain or say so in the reply.

Outputs: `identity_exposure_dashboard_<stamp>.html`, `identity_exposure_snapshot_<stamp>.json`
and `identity_exposure_ledger.json`. The ledger holds both the run history and per-finding
tracking. Deliver the HTML and the ledger. Tell the user to
keep the ledger and bring it to the next run.

## 5. Dashboard sections

1. KPIs: open findings, Critical+High, weakness types, fixed and fix rate, identity assets,
   ACR ≥ 9. Each shows the change vs. the previous run. A severity mix bar sits below.
   A warning appears when almost nothing is FIXED.
2. **Tier 0 / control plane**: AdminSDHolder, DC container, root partition, GPO and similar.
   These come first regardless of count.
3. **Attack-technique groups**: count, type count, Critical+High, why it matters, top
   weaknesses and how to fix. Ranked by weighted risk (count × severity weight: Critical 10,
   High 7, Medium 4, Low 1). Each group shows its rank, its risk score and its % of total risk.
   Each weakness shows its count, risk score, % of total risk, overall rank and a **grade**
   based on cumulative share of total risk. A = the weaknesses that make up the first 50%,
   B = the next 30%, C = the next 15%, D = the long tail. A legend above the cards explains
   it, and hovering shows the full calculation. The inventory table has a sortable Risk column
   and the detail panel repeats the score. Each card
   shows its top 4 weaknesses; "Show all (N)" expands one card, and "Show all weaknesses"
   expands every card.
   **Click any weakness** (here, in Tier 0, Quick wins or the inventory table) to open a
   detail panel. It shows the exact count and Δ, identities in the sample, how many have
   ACR ≥ 9, max/avg AES, object types, RESURFACED count, why it matters and how to fix.
   It lists the affected identities (filterable, sortable, CSV export), each with its
   **Status** (ACTIVE / RESURFACED / FIXED, plus NEW or "since last run" flags), **First seen**
   and **Last seen**, and a status filter (All / Active / Resurfaced / Fixed). The dates are
   the first and last run of this skill that saw the finding open, tracked by finding ID in
   the ledger, because the MCP doesn't expose Tenable's own first/last-seen dates; the panel
   states this. On the baseline run, First seen = Last seen = today. Each identity row
   expands to the other weaknesses that identity has, and clicking one opens that weakness.
   Hide the panel with "Hide details", Esc or a click outside it; "Show details" reopens
   the last weakness viewed.
4. **Quick wins**: weight × log10(count+1) ÷ effort, with a bonus for Tier 0 and for
   weaknesses concentrated on few objects (fix once, close many).
5. **Top risky identities**: AES/ACR, with person and account records merged by name.
6. **Trend**: open vs. fixed across ledger runs.
7. **Full inventory**: searchable and sortable table with Δ vs. previous, new and closed weaknesses.

## 6. In the reply

Give 3–5 lines: the headline number, the top Tier 0 item, the top 3 quick wins and any
data caveat (chain incomplete, fixed ≈ 0). Don't describe the dashboard section by section.

## Rules

- Read-only. Never call any create, update, delete, launch or tag tool.
- Keep technical terms in English in the PT copy (findings, weakness, Tier 0, AES, ACR).
- Don't trust MCP date filters. They are ignored, as tested Dec 2026. The trend comes only
  from the ledger.
- The MCP has no attack-path counts for identity assets. Don't invent them. Point the user
  to the Identity Exposure console for paths to Domain Admin.
