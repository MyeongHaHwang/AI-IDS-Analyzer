#!/bin/bash
# Revision-2 post-grid chain: burst subset -> aggregate -> claims -> tables
cd "$(dirname "$0")/.."
PY=${PY:-python3}
LOG=results/cn_revision/logs/campaign2.log
exec >>"$LOG" 2>&1
echo "=== rev2 chain start $(date) ==="
while pgrep -f "run_cn_rev_grid.py --subset all" >/dev/null; do sleep 60; done
echo "--- resume pass for any failed/killed cells $(date)"
$PY -u scripts/run_cn_rev_grid.py --subset all
echo "--- burst subset $(date)"
$PY -u scripts/run_cn_rev_grid.py --subset burst
echo "--- aggregate $(date)"
$PY scripts/aggregate_cn_rev.py
echo "--- claims $(date)"
$PY scripts/derive_cn_rev_claims.py || true
echo "--- tables $(date)"
$PY scripts/generate_cn_rev_tables.py
echo "=== rev2 chain done $(date) ==="
