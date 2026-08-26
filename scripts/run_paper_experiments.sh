#!/usr/bin/env bash
# Launch the four paper-run experiments (ToN-IoT, CIC-IDS-2017, CIC-IDS-2018,
# CIC-IoT-2023) in the background.
#
# Usage:
#   scripts/run_paper_experiments.sh nohup [dataset ...]   # nohup launcher
#   scripts/run_paper_experiments.sh tmux  [dataset ...]   # tmux launcher
#   scripts/run_paper_experiments.sh seq   [dataset ...]   # one-shot sequential launcher (still nohup)
#
# Without datasets, all four are launched. Datasets must match a YAML in
# runs/<dataset>-paper.yaml. Logs are written to runs/<dataset>-paper.log,
# PIDs to runs/<dataset>-paper.pid (nohup/seq mode).
#
# Run from the code/ directory.
set -euo pipefail

CODE_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$CODE_DIR"

ALL_DATASETS=(ton-iot cicids2017 cicids2018 ciciot2023)
PYTHON="${PYTHON:-python3}"

mode="${1:-nohup}"
shift || true
datasets=("$@")
if [[ ${#datasets[@]} -eq 0 ]]; then
  datasets=("${ALL_DATASETS[@]}")
fi

for ds in "${datasets[@]}"; do
  yaml="runs/${ds}-paper.yaml"
  test_csv="runs/${ds}-test.csv"
  if [[ ! -f "$yaml" ]]; then
    echo "ERROR: missing $yaml" >&2
    exit 1
  fi
done

run_one_nohup() {
  local ds="$1"
  local yaml="runs/${ds}-paper.yaml"
  local test_csv="runs/${ds}-test.csv"
  local log="runs/${ds}-paper.log"
  local pidfile="runs/${ds}-paper.pid"
  local cmd=("$PYTHON" -u multi-tester.py -c "$yaml")
  [[ -f "$test_csv" ]] && cmd+=(--realtime "$test_csv")
  : > "$log"
  nohup "${cmd[@]}" >> "$log" 2>&1 &
  echo $! > "$pidfile"
  echo "[$ds] nohup pid=$(cat "$pidfile") log=$log"
}

run_one_tmux() {
  local ds="$1"
  local yaml="runs/${ds}-paper.yaml"
  local test_csv="runs/${ds}-test.csv"
  local log="runs/${ds}-paper.log"
  local session="aiids-${ds}"
  local cmd="$PYTHON -u multi-tester.py -c $yaml"
  [[ -f "$test_csv" ]] && cmd+=" --realtime $test_csv"
  if tmux has-session -t "$session" 2>/dev/null; then
    echo "[$ds] tmux session $session already running -- skip"
    return
  fi
  tmux new-session -d -s "$session" -c "$CODE_DIR" \
    "$cmd 2>&1 | tee $log"
  echo "[$ds] tmux session=$session log=$log"
}

run_seq_nohup() {
  # Launch all requested datasets sequentially under one nohup wrapper so the
  # GPU/CPU is not contended.
  local log="runs/all-paper.log"
  local pidfile="runs/all-paper.pid"
  : > "$log"
  (
    for ds in "${datasets[@]}"; do
      local yaml="runs/${ds}-paper.yaml"
      local test_csv="runs/${ds}-test.csv"
      local sub_log="runs/${ds}-paper.log"
      local cmd=("$PYTHON" -u multi-tester.py -c "$yaml")
      [[ -f "$test_csv" ]] && cmd+=(--realtime "$test_csv")
      echo "==== $(date -Is) [$ds] starting ====" | tee -a "$log" "$sub_log"
      "${cmd[@]}" >> "$sub_log" 2>&1
      echo "==== $(date -Is) [$ds] done rc=$? ====" | tee -a "$log" "$sub_log"
    done
  ) >> "$log" 2>&1 &
  echo $! > "$pidfile"
  echo "[seq] pid=$(cat "$pidfile") log=$log per-dataset=runs/<ds>-paper.log"
}

case "$mode" in
  nohup)
    for ds in "${datasets[@]}"; do run_one_nohup "$ds"; done
    ;;
  tmux)
    command -v tmux >/dev/null || { echo "tmux not installed" >&2; exit 1; }
    for ds in "${datasets[@]}"; do run_one_tmux "$ds"; done
    ;;
  seq)
    run_seq_nohup
    ;;
  *)
    echo "Usage: $0 {nohup|tmux|seq} [dataset ...]" >&2
    exit 2
    ;;
esac
