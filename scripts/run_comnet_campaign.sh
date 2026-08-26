#!/bin/bash
# Sequential COMNET experiment campaign (resumable at every level).
# Usage: nohup bash scripts/run_comnet_campaign.sh <bundle_pid> &
cd "$(dirname "$0")/.."
PY=${PY:-python3}
LOG=results/comnet/campaign.log
mkdir -p results/comnet
exec >>"$LOG" 2>&1

echo "=== campaign start $(date) ==="
if [ -n "$1" ]; then
  echo "waiting for bundle build pid $1"
  while kill -0 "$1" 2>/dev/null; do sleep 20; done
fi

echo "--- prewarm test extraction caches $(date)"
$PY - <<'EOF'
import sys; sys.path.insert(0,'.')
from src.streaming import train as T
fn = T.mg24_feature_names()
for rel, lab, cap in T.MG24_TEST_CAPTURES:
    X, labels, prov = T.extract_windows_from_pcap(rel, lab, cap, fn)
    print("test-cache", rel, X.shape, flush=True)
EOF

echo "--- parser bench $(date)"
$PY scripts/run_comnet_parser_bench.py --repeats 10 --cold-repeats 3

echo "--- grid: core $(date)"
$PY scripts/run_comnet_grid.py --subset core
echo "--- grid: trace $(date)"
$PY scripts/run_comnet_grid.py --subset trace
echo "--- grid: queue $(date)"
$PY scripts/run_comnet_grid.py --subset queue
echo "--- grid: burst $(date)"
$PY scripts/run_comnet_grid.py --subset burst
echo "--- grid: microbatch $(date)"
$PY scripts/run_comnet_grid.py --subset microbatch

echo "=== campaign done $(date) ==="
