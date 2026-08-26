#!/usr/bin/env bash
# Sequentially run multi-tester on every dataset's *-paper.yaml.
# Each dataset's stdout/stderr is captured into runs/<ds>-paper.log.
#
# Usage:
#   nohup scripts/run_all_datasets.sh > runs/all-paper.log 2>&1 &
#
# Datasets run in increasing order of typical wall time so that quick wins
# land first.
set -uo pipefail

CODE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$CODE_DIR"
PYTHON="${PYTHON:-python3}"

DATASETS=(ton-iot unsw-mg24 nsl-kdd cicids2017 cicids2018 unsw-nb15 ciciot2023)

for ds in "${DATASETS[@]}"; do
    yaml="runs/${ds}-paper.yaml"
    sub_log="runs/${ds}-paper.log"
    if [[ ! -f "$yaml" ]]; then
        echo "[$(date -Is)] [$ds] missing $yaml -- skip"
        continue
    fi
    echo "[$(date -Is)] [$ds] starting"
    # Skip realtime replay -- the streaming p99 numbers are already on disk
    # from the previous paper-subset runs and the wall-clock cost of
    # replaying every (algorithm, window) pair through the model manager
    # under the comprehensive 9- to 13-algorithm configurations dominates
    # the rest of the pipeline.
    cmd=("$PYTHON" -u multi-tester.py -c "$yaml")
    "${cmd[@]}" > "$sub_log" 2>&1
    rc=$?
    echo "[$(date -Is)] [$ds] done rc=$rc"
done
