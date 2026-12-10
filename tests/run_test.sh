#!/usr/bin/env bash
# Offline test: synthetic tenant -> baseline run -> follow-up run with re-checks -> assertions.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
WORK="${1:-$(mktemp -d)}"
python3 "$HERE/make_fixture.py" "$WORK"
python3 "$ROOT/scripts/build_dashboard.py" "$WORK/collection_base.json" --out "$WORK/base" --lang en
python3 "$ROOT/scripts/build_dashboard.py" "$WORK/collection_followup.json" --out "$WORK/followup" --lang pt \
        --ledger "$WORK/base/identity_exposure_ledger.json"
python3 "$HERE/check.py" "$WORK"
echo "outputs in $WORK"
