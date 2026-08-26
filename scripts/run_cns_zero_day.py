#!/usr/bin/env python3
"""Run zero-day / open-set evaluation across the configured datasets.

Usage:
    python scripts/run_cns_zero_day.py --smoke
    python scripts/run_cns_zero_day.py --datasets nsl-kdd ton-iot --models random_forest xgboost
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Make src importable when run from code/
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evaluation.zero_day import run_dataset


DEFAULT_DATASETS = ["nsl-kdd", "ton-iot", "unsw-nb15", "unsw-mg24",
                    "cicids2017", "mirai"]
DEFAULT_MODELS = [
    "logistic_regression",
    "decision_tree",
    "random_forest",
    "extratrees",
    "xgboost",
    "lightgbm",
    "catboost",
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", nargs="*", default=DEFAULT_DATASETS)
    ap.add_argument("--models", nargs="*", default=DEFAULT_MODELS)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-train", type=int, default=None,
                    help="optional cap on training samples (for smoke runs)")
    ap.add_argument("--max-test", type=int, default=None)
    ap.add_argument("--smoke", action="store_true",
                    help="small-scale smoke test")
    ap.add_argument("--output-dir", default="results/cns/zero_day")
    args = ap.parse_args()

    if args.smoke:
        args.datasets = args.datasets[:1] or ["nsl-kdd"]
        args.models = args.models[:2] or ["logistic_regression", "random_forest"]
        if args.max_train is None:
            args.max_train = 5000
        if args.max_test is None:
            args.max_test = 5000

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    aggregate = []
    for ds in args.datasets:
        try:
            rows = run_dataset(ds, args.models, output_dir=out_dir,
                               seed=args.seed,
                               max_train=args.max_train,
                               max_test=args.max_test)
        except FileNotFoundError as exc:
            print(f"[skip] {ds}: {exc}", file=sys.stderr)
            continue
        aggregate.extend(rows)
    summary_path = out_dir / "summary.json"
    with summary_path.open("w") as f:
        json.dump(aggregate, f, indent=2)
    print(f"[zero-day] wrote {summary_path} ({len(aggregate)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
