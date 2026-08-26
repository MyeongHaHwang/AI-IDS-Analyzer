#!/usr/bin/env python3
"""Fill in (algorithm, dataset) cells the original multi-tester pipeline skipped.

Reads the existing ``output-<dataset>.csv`` summary for every dataset,
identifies which algorithms are still missing, and trains them via the
lightweight CnS pipeline. The new metric column is appended in place.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evaluation.fill_missing import fill_one


# Per-dataset target algorithm list. We only fill in cells that are missing
# from the existing output-<dataset>.csv.
TARGET_ALGOS = {
    "mirai": [],  # already complete
    "nsl-kdd": ["svm"],
    "ton-iot": ["cnn", "rnn", "lstm", "svm"],
    "unsw-mg24": [],  # already complete
    "cicids2017": ["cnn", "rnn", "lstm", "svm"],
    "cicids2018": ["cnn", "rnn", "lstm", "svm"],
    "unsw-nb15": ["cnn", "rnn", "lstm", "svm", "extratrees"],
    "ciciot2023": ["cnn", "rnn", "lstm", "svm"],
}


def _existing_algos(path: Path):
    if not path.exists():
        return []
    with path.open() as f:
        header = next(csv.reader(f))
    return header[1:]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", nargs="*",
                    default=list(TARGET_ALGOS.keys()))
    ap.add_argument("--max-train", type=int, default=20000)
    ap.add_argument("--max-test", type=int, default=15000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--algorithms", nargs="*", default=None,
                    help="optional whitelist of algorithms to fill")
    ap.add_argument("--force", action="store_true",
                    help="re-run cells even if they already exist in output-csv")
    args = ap.parse_args()

    summary = []
    for ds in args.datasets:
        wanted = TARGET_ALGOS.get(ds, [])
        if args.algorithms is not None:
            wanted = list(args.algorithms)
        # If forcing rerun (e.g. to also write prediction CSVs), keep all wanted.
        # Otherwise only fill cells absent from output-*.csv.
        out_csv = ROOT / f"output-{ds}.csv"
        existing = set(_existing_algos(out_csv))
        if args.force or args.algorithms is not None:
            missing = wanted
        else:
            missing = [a for a in wanted if a not in existing]
        if not missing:
            print(f"[fill] {ds}: nothing to fill (existing={sorted(existing)})")
            continue
        # Per-dataset training cap to keep wall-clock bounded.
        max_train = min(args.max_train,
                        {"cicids2018": 20000,
                         "unsw-nb15": 25000,
                         "ciciot2023": 25000,
                         "cicids2017": 20000}.get(ds, args.max_train))
        max_test = min(args.max_test,
                       {"cicids2018": 15000,
                        "unsw-nb15": 15000,
                        "ciciot2023": 20000,
                        "cicids2017": 15000}.get(ds, args.max_test))
        for algo in missing:
            t0 = time.perf_counter()
            print(f"[fill] {ds} | {algo}: starting (train={max_train}, test={max_test})...",
                  flush=True)
            try:
                row = fill_one(ds, algo, max_train=max_train,
                                 max_test=max_test, seed=args.seed)
            except Exception as exc:
                print(f"[fill] {ds} | {algo}: FAILED {exc}")
                summary.append({"dataset": ds, "algorithm": algo,
                                  "error": str(exc)})
                continue
            elapsed = time.perf_counter() - t0
            row["wall_sec"] = elapsed
            summary.append(row)
            print(f"[fill] {ds} | {algo}: F1={row['f1_score']:.2f} "
                  f"learning_time={row['learning_time']:.1f}s "
                  f"detection_time={row['detection_time']:.1f}s "
                  f"wall={elapsed:.1f}s")
    out_path = ROOT / "results/cns/fill_missing_summary.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w") as f:
        json.dump(summary, f, indent=2, default=str)
    print(f"[fill] wrote summary to {out_path} ({len(summary)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
