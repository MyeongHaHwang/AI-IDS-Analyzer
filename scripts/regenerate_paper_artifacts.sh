#!/usr/bin/env bash
# Regenerate every auto-generated figure and table from the latest
# output-*.csv / runs/*.json artefacts. Idempotent and safe to run while
# multi-tester runs are completing in parallel; missing inputs simply
# produce empty rows (the underlying scripts never invent numbers).
set -uo pipefail

CODE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$CODE_DIR"
PYTHON="${PYTHON:-python3}"

DATASETS=(mirai nsl-kdd unsw-nb15 unsw-mg24 ton-iot cicids2017 cicids2018 ciciot2023)

echo "[regen] per-dataset bar charts"
"$PYTHON" scripts/build_paper_figures.py --datasets "${DATASETS[@]}" || true

echo "[regen] anomaly-transformer figures"
"$PYTHON" scripts/build_at_figures.py || true

echo "[regen] paper tables"
"$PYTHON" scripts/build_paper_tables.py --datasets "${DATASETS[@]}" || true

echo "[regen] topical analysis (bootstrap, Friedman, worst-class, pareto)"
"$PYTHON" scripts/build_topical_analysis.py || true

echo "[regen] anomaly-transformer table"
"$PYTHON" scripts/build_anomtransf_table.py || true
