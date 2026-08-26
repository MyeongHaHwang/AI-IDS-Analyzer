#!/usr/bin/env bash
# Retry the datasets that failed in the first sequential pass:
# - nsl-kdd: SVM was too slow on 125k training rows; disabled in yaml
# - ton-iot: segfault during inference; DL/SVM disabled in yaml
set -uo pipefail

CODE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$CODE_DIR"
PYTHON="${PYTHON:-python3}"

DATASETS=(unsw-nb15)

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
