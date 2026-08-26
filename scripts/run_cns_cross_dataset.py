#!/usr/bin/env python3
"""Cross-dataset binary IDS generalization runner."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evaluation.cross_dataset import DEFAULT_PAIRS, run_pairs


DEFAULT_MODELS = [
    "logistic_regression",
    "random_forest",
    "xgboost",
    "lightgbm",
    "catboost",
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", nargs="*", default=None,
                    help="explicit src:dst pairs (e.g. cicids2017:cicids2018)")
    ap.add_argument("--models", nargs="*", default=DEFAULT_MODELS)
    ap.add_argument("--max-train", type=int, default=20000)
    ap.add_argument("--max-test", type=int, default=20000)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--output-dir", default="results/cns/cross_dataset")
    args = ap.parse_args()

    if args.pairs:
        pairs = [tuple(p.split(":", 1)) for p in args.pairs]
    else:
        pairs = DEFAULT_PAIRS
    if args.smoke:
        pairs = pairs[:2]
        args.models = args.models[:2]
        args.max_train = 5000
        args.max_test = 5000

    rows = run_pairs(pairs, args.models,
                     output_dir=Path(args.output_dir),
                     max_train=args.max_train,
                     max_test=args.max_test)
    out = Path(args.output_dir) / "summary.json"
    with out.open("w") as f:
        json.dump(rows, f, indent=2, default=str)
    print(f"[cross-dataset] wrote {out} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
