#!/bin/bash
# Phase-2 campaign: statistics + aggregation after the measurement grid.
# Usage: nohup bash scripts/run_comnet_campaign2.sh <campaign1_pid> &
cd "$(dirname "$0")/.."
PY=${PY:-python3}
LOG=results/comnet/campaign2.log
exec >>"$LOG" 2>&1

echo "=== campaign2 start $(date) ==="
if [ -n "$1" ]; then
  while kill -0 "$1" 2>/dev/null; do sleep 30; done
fi
echo "--- grid resume check (rerun any failed cells once) $(date)"
$PY scripts/run_comnet_grid.py --subset all

echo "--- clean parser bench rerun $(date)"
mv results/comnet/parser_bench.csv results/comnet/parser_bench_midload.csv 2>/dev/null
$PY scripts/run_comnet_parser_bench.py --repeats 10 --cold-repeats 3

echo "--- aggregate $(date)"
$PY scripts/aggregate_comnet_e2e.py

echo "--- bootstrap $(date)"
$PY scripts/run_comnet_bootstrap.py
echo "--- multiseed $(date)"
$PY scripts/run_comnet_multiseed.py
echo "--- ranking $(date)"
$PY scripts/run_comnet_ranking.py
echo "--- tuning $(date)"
$PY scripts/run_comnet_tuning.py

echo "--- regenerate manifest + tables $(date)"
$PY scripts/build_results_manifest.py
$PY scripts/generate_comnet_tables.py
$PY scripts/generate_comnet_supp_tables.py
$PY scripts/generate_comnet_relwork_table.py

echo "=== campaign2 done $(date) ==="
