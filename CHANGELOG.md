# Identity Exposure Risk Dashboard — Changelog & Release Tracker

All notable changes to the `tenable-identity-exposure-dashboard` skill. Format: [Keep a Changelog](https://keepachangelog.com),
versioning: [SemVer](https://semver.org).

- **MAJOR** — breaks existing ledgers (required fields) or the collection.json contract
- **MINOR** — new sections, views, customizations or collection steps; old ledgers still load
- **PATCH** — wording, layout/CSS fixes, bug fixes, catalog keyword tuning, description tuning

Two versions are tracked independently:
- **Skill version** — `VERSION`, `SKILL.md` frontmatter `metadata.version`, `listing.yaml` `version`
- **Ledger schema** — `LEDGER_SCHEMA` in `scripts/build_dashboard.py` (only bumps when ledger fields change)

Use `python scripts/bump_version.py <major|minor|patch> "summary"` to bump all three files and open a new entry.

## Release history

| Version | Date | Ledger schema | Status | Summary |
|---------|------|---------------|--------|---------|
| 1.0.0 | 2026-12-10 | ie-ledger/1.0 | Released | Initial release: exact per-weakness counts, Tier 0 panel, risk grades, identity drill-down with status and first/last seen |

---

## [Unreleased]

### Added
- README "Sample Report" section with six screenshots of a real run (`docs/samples/`); identity, object and
  domain names blurred.
### Changed
### Fixed

---

## [1.0.0] — 2026-12-10

### Added
- Exact count for every Identity Exposure weakness type through an exclusion chain (`finding_name != [list]`,
  `limit=1`), with one chain per severity on tenants above ~20,000 findings and an incomplete-chain fallback.
- Dashboard sections: KPIs with deltas, severity mix, Tier 0 / control plane, attack-technique groups, quick wins,
  top risky identities, trend and the full weakness inventory. EN/PT toggle; dark Tenable design system.
- Weighted risk per weakness (findings × severity weight 10/7/4/1), share of total risk, overall rank and an A–D
  grade by cumulative share (A = first 50%, B = next 30%, C = next 15%, D = the rest); group rank and share.
- Click-through detail panel for any weakness: affected identities (AES, ACR, object type), stats, why it matters,
  how to fix, cross-reference to the other weaknesses each identity has, filter, sort and CSV export. Hide/show
  with a button, Esc or a click outside.
- Per-finding tracking in the ledger (`ie-ledger/1.0`): current status (ACTIVE / RESURFACED / FIXED) re-checked
  by finding ID on follow-up runs (`--recheck-ids`), first and last seen tracked by run, NEW and
  "fixed since last run" flags.
- `references/catalog.json` keyword mapping of weakness names to groups, with fix guidance and effort rules.
- "Where it runs" section in SKILL.md (`$SKILL_DIR`, `$IE_IN`, `$IE_OUT`) for Claude Desktop / claude.ai and
  Claude Code; `--out` defaults to `$IE_OUT`, then `/mnt/user-data/outputs`, then the current folder.
- Offline test (`tests/run_test.sh`) on a synthetic tenant: baseline + follow-up run, count reconciliation,
  status tracking.

### Known MCP behaviour (tested Dec 2026)
- Date filters on `first_observed_at` / `last_observed_at` are ignored, and findings search and exports return no
  dates, so first/last seen are tracked by the skill across runs.
- No attack-path counts for identity-class assets.
- A single long exclusion chain timed out the device bridge after ~50 names on a 41k-finding tenant.
