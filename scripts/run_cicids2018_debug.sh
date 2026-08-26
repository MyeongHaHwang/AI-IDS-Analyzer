#!/usr/bin/env bash
# Standalone cicids2018 debug launcher.
#
# Goal: surface the segfault that hit the seq runner at 15:31 today. Forces
# single-threaded BLAS / OpenMP / NumExpr so a fork-after-threads or BLAS
# threadpool double-init can be ruled out, and enables Python's faulthandler
# so any C-extension crash dumps a Python traceback to the log instead of
# leaving us with just a SIGSEGV.
#
# Important: this script does NOT touch ton-iot / cicids2017 / ciciot2023
# artefacts. It only re-runs cicids2018.
#
# Usage (from code/):
#   nohup scripts/run_cicids2018_debug.sh > /dev/null 2>&1 &
# or:
#   tmux new-session -d -s aiids-cicids2018-debug -c $PWD scripts/run_cicids2018_debug.sh
set -u

CODE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$CODE_DIR"

LOG="runs/cicids2018-debug.log"
PIDFILE="runs/cicids2018-debug.pid"
YAML="runs/cicids2018-paper.yaml"
TEST_CSV="runs/cicids2018-test.csv"

export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1
export PYTHONFAULTHANDLER=1
# Disable joblib parallelism so a worker-process crash cannot mask the
# faulthandler traceback in the parent.
export JOBLIB_MULTIPROCESSING=0
export PYTHONUNBUFFERED=1

# Echo the environment and Python/library versions so the log is self-contained.
{
  echo "==== $(date -Is) cicids2018 debug start ===="
  echo "host=$(hostname) pid=$$ pwd=$PWD"
  env | grep -E '^(OMP|MKL|OPENBLAS|NUMEXPR|VECLIB|PYTHONFAULTHANDLER|JOBLIB)_' | sort
  python3 -V
  python3 - <<'PY' 2>&1
import sys
mods = ["numpy","pandas","sklearn","scipy","xgboost","lightgbm","catboost","numba","torch","tensorflow"]
for m in mods:
    try:
        mod = __import__(m)
        print(f"{m}={getattr(mod,'__version__','?')}")
    except Exception as e:
        print(f"{m}=NOTLOADED({type(e).__name__})")
PY
  echo "----"
} > "$LOG" 2>&1

exec python3 -X faulthandler -X dev -u multi-tester.py \
    -c "$YAML" \
    --realtime "$TEST_CSV" \
    -l DEBUG \
    >> "$LOG" 2>&1
