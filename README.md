# Identity Exposure Risk Dashboard - Claude Skill for Claude Desktop and Claude Code

A Claude skill for Claude Desktop / claude.ai and Claude Code. It uses the Tenable Hexa AI MCP to build an interactive Identity Exposure (Active Directory + Entra ID) risk dashboard. Follow-up runs show which weaknesses were actually fixed.

**Version 1.0.0** · ledger schema `ie-ledger/1.0` · see [CHANGELOG](CHANGELOG.md)

## What it does

The skill turns Tenable One Identity Exposure findings into a ranked, clickable view of where identity risk lives and what to fix first.

- **Exact counts per weakness.** An exclusion chain (`finding_name != [names seen so far]`, `limit=1`) returns every weakness type with its exact finding count, using about one MCP call per type. Large tenants run one chain per severity, so a timeout loses only one segment.
- **Tier 0 first.** Weaknesses on the objects that govern the domain or tenant (AdminSDHolder, domain root, DC containers, GPO files) get their own panel at the top, whatever their count.
- **Attack-technique groups.** Kerberos & delegation, ACL abuse, credentials & passwords, stale & dormant accounts, privileged access sprawl, Entra ID. Each group has why it matters and how to fix it, in English and Portuguese.
- **Risk score and grade.** Each weakness gets a weighted risk (findings × severity weight: Critical 10, High 7, Medium 4, Low 1), its share of total risk, an overall rank and an **A–D grade**. A = the weaknesses that make up the first 50% of the risk, B = the next 30%, C = the next 15%, D = the long tail.
- **Identity drill-down.** Click any weakness to see the affected identities with AES, ACR, object type, **status** (Active, Resurfaced, Fixed), **first and last seen**, and the other weaknesses each identity has. You can filter, sort and export to CSV. Hide the panel with one click or Esc.
- **Follow-up tracking.** A ledger remembers every sampled finding by ID. On the next run the skill re-checks those IDs in Tenable, so you see what was fixed, what resurfaced and what is new. The trend line builds up run by run.
- **Quick wins.** Weaknesses ranked by risk closed per unit of effort, with bonuses for Tier 0 and for weaknesses concentrated on a few objects (fix once, close many).
- **Read-only.** The skill never creates, changes or deletes anything in Tenable.

Audience: CISO and security leadership, identity / AD teams, SOC, remediation owners, MSSP partners and Channel SEs.

### Sample Report

Screenshots from a real baseline run against a Tenable One demo tenant (41,384 open findings, 65 weakness types). Identity names, object names and domain names are blurred.

**Overview: KPIs, severity mix and the Tier 0 / control-plane panel**

![Overview: KPIs, severity mix and Tier 0 panel](docs/samples/01_overview.png)

**Attack-technique groups, with the weighted-risk score, share of total risk, rank and A–D grade for each weakness**

![Attack-technique groups with risk grades](docs/samples/02_attack_groups.png)

**Quick wins ranked by risk closed per effort, and the top risky identities by AES / ACR**

![Quick wins and top risky identities](docs/samples/03_quick_wins_identities.png)

**Detail panel for one weakness: exact count, risk calculation, identity stats, why it matters and how to fix**

![Weakness detail panel](docs/samples/04_detail_panel.png)

**Affected identities with status and first / last seen; each row expands to the other weaknesses that identity has**

![Affected identities with status, first/last seen and cross-reference](docs/samples/05_detail_identities.png)

**Full weakness inventory: searchable and sortable, with risk grade, change since the last run and effort**

![Full weakness inventory](docs/samples/06_inventory.png)

## Quick Start (5 minutes)

### 1. Prerequisites

- Claude Desktop (or Claude Code, or another Claude environment with skills support).
- A Tenable One MCP server (Tenable Hexa AI MCP), connected and authenticated, with read access to Tenable One inventory findings and assets (`tenable_one_search_findings`, `tenable_one_search_assets`).
- Tenable Identity Exposure data in Tenable One (product `TENABLE:IE`).
- Python 3 in the skill's environment (standard library only).

### 2. Installation

Pick one:

- **Claude Desktop:** download [`tenable-identity-exposure-dashboard.skill`](tenable-identity-exposure-dashboard.skill), then upload it in Claude Desktop's Skills settings.
- **Claude Code:** clone this repository into your skills directory. The skill is then available in every project:

```
git clone https://github.com/rafansmpj/Identity_Exposure_Risk_Dashboard.git ~/.claude/skills/tenable-identity-exposure-dashboard
```

  For a single project, clone it into `.claude/skills/tenable-identity-exposure-dashboard` inside that project instead. Invoke it with `/tenable-identity-exposure-dashboard` or by asking for an identity exposure dashboard.

The repository root is the skill: `SKILL.md`, `references/` (MCP collection steps, weakness catalog), `scripts/build_dashboard.py` + `scripts/template.html` (renderer) and `scripts/bump_version.py` (version bump).

### 3. Configure

- Make sure the Tenable One MCP connector is active in the same Claude environment.
- Optional: scope a run to one tag (`Category:Value`) and set a tenant label for the header.
- Optional: edit `references/catalog.json` to re-map weakness names to groups, change fix guidance or effort rules.

### 4. Where files go

| | Claude Desktop / claude.ai | Claude Code |
|---|---|---|
| Ledger from a previous run | upload it in the chat | put it in the working folder (or give its path) |
| Dashboard and ledger | delivered as downloads | written to the working folder (`$IE_OUT`, else the current folder) |
| Scratch (`collection.json`) | `ie_work/` in the outputs folder | `ie_work/` in the working folder |

## Usage

Each run asks four questions up front: first run or follow-up (attach the previous ledger), default language (EN/PT), scope (whole tenant or one tag) and an optional tenant label. After that it runs to the end without stopping.

```
"Build the identity exposure dashboard"
"Which AD weaknesses should we fix first?"
"Show me who is exposed to Kerberoasting / AS-REP roasting"
"Here is last week's identity_exposure_ledger.json — what did we fix?"
"Painel de Identity Exposure em português"
```

**The cycle**

1. **Baseline run:** the skill counts every weakness, samples the affected identities and delivers the dashboard plus `identity_exposure_ledger.json`.
2. **Remediation:** teams fix the Tier 0 items and the grade A quick wins.
3. **Follow-up runs:** give the ledger back. The skill re-checks each tracked finding by ID, so statuses, first/last seen, NEW and "fixed since last run" flags and the trend line update.

## Outputs

- `identity_exposure_dashboard_<YYYYMMDD_HHMM>.html` — standalone interactive dashboard (English/Portuguese toggle).
- `identity_exposure_ledger.json` — run history plus per-finding tracking; keep it for the next run.
- `identity_exposure_snapshot_<YYYYMMDD_HHMM>.json` — this run's snapshot.

## Data flows

All data is read through the Tenable One MCP connected to your Claude environment. The renderer runs locally in Python and makes no network calls. No API keys are used or stored by the skill.

## Known limitations

- **First / last seen are tracked by the skill.** The MCP does not return Tenable's own first/last-seen dates and ignores date filters (tested Dec 2026). The dashboard's dates are the first and last run that saw each finding open, starting at the baseline run.
- **Identity lists are samples.** Counts are exact, but each weakness's identity list is a sample (30 findings for Tier 0, Critical and High by default). The panel says when it shows a sample.
- **No attack paths for identities.** The MCP returns no attack-path counts for identity assets. Use the Identity Exposure console for paths to Domain Admin.
- **Large tenants.** Long exclusion chains can time out the device bridge. The skill runs one chain per severity and flags any part it could not inventory.
- **Verification depends on Tenable.** A fix shows as FIXED only once Identity Exposure re-evaluates the object.

## Testing

`tests/run_test.sh` builds a baseline and a follow-up run from a synthetic tenant (no Tenable access needed), then checks count reconciliation, grades and status tracking:

```
bash tests/run_test.sh
```

## Repository layout

```
Identity_Exposure_Risk_Dashboard/
├── README.md                 this file
├── LICENSE                   MIT
├── SKILL.md                  skill instructions
├── CHANGELOG.md
├── VERSION
├── listing.yaml
├── references/               collection.md (MCP calls), catalog.json (weakness → group, fixes, effort)
├── scripts/                  build_dashboard.py, template.html, bump_version.py
├── tests/                    synthetic tenant + offline test
├── docs/samples/             sample report screenshots (names blurred)
└── tenable-identity-exposure-dashboard.skill   packaged skill for Claude Desktop
```

## License

MIT — see [LICENSE](LICENSE).
