#!/usr/bin/env bash
# Run the remaining datasets (cicids2018, unsw-nb15, ciciot2023) plus the
# retries (nsl-kdd, ton-iot) sequentially WITHOUT --realtime.
# Streaming p99 numbers are already on disk from the previous runs; replaying
# every (algorithm, window) pair under the comprehensive configurations is
# the wall-clock cost driver and we skip it.
set -uo pipefail

CODE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$CODE_DIR"
PYTHON="${PYTHON:-python3}"

DATASETS=(cicids2018 unsw-nb15 ciciot2023 nsl-kdd ton-iot)

for ds in "${DATASETS[@]}"; do
    yaml="runs/${ds}-paper.yaml"
    sub_log="runs/${ds}-paper.log"
    if [[ ! -f "$yaml" ]]; then
        echo "[$(date -Is)] [$ds] missing $yaml -- skip"
        continue
    fi
    echo "[$(date -Is)] [$ds] starting"
    cmd=("$PYTHON" -u multi-tester.py -c "$yaml")
    "${cmd[@]}" > "$sub_log" 2>&1
    rc=$?
    echo "[$(date -Is)] [$ds] done rc=$rc"
done
