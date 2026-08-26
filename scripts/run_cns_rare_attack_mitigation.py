#!/usr/bin/env python3
"""Compare baseline and class-balanced models on rare-attack recall."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evaluation.imbalance import run


DEFAULT_DATASETS = ["nsl-kdd", "unsw-nb15", "ton-iot", "unsw-mg24"]
DEFAULT_MODELS = [
    "logistic_regression",
    "decision_tree",
    "random_forest",
    "xgboost",
    "lightgbm",
    "catboost",
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", nargs="*", default=DEFAULT_DATASETS)
    ap.add_argument("--models", nargs="*", default=DEFAULT_MODELS)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-train", type=int, default=15000)
    ap.add_argument("--max-test", type=int, default=10000)
    ap.add_argument("--output-dir", default="results/cns/rare_attack")
    args = ap.parse_args()
    rows = run(args.datasets, args.models,
               output_dir=Path(args.output_dir),
               seed=args.seed,
               max_train=args.max_train,
               max_test=args.max_test)
    out = Path(args.output_dir) / "summary.json"
    with out.open("w") as f:
        json.dump(rows, f, indent=2, default=str)
    print(f"[rare-attack] wrote {out} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
