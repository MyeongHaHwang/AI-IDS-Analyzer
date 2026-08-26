#!/usr/bin/env python3
"""Feature-extraction cost ablation runner."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.network_pipeline.feature_cost import run

DEFAULT_DATASETS = ["cicids2017", "ton-iot", "unsw-mg24", "mirai", "ciciot2023"]
DEFAULT_MODELS = ["logistic_regression", "random_forest", "xgboost",
                  "lightgbm", "catboost"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", nargs="*", default=DEFAULT_DATASETS)
    ap.add_argument("--models", nargs="*", default=DEFAULT_MODELS)
    ap.add_argument("--max-train", type=int, default=12000)
    ap.add_argument("--max-test", type=int, default=8000)
    ap.add_argument("--n-repeats", type=int, default=512)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--output-dir", default="results/cn/feature_cost")
    args = ap.parse_args()
    rows = run(args.datasets, args.models,
               output_dir=Path(args.output_dir),
               max_train=args.max_train, max_test=args.max_test,
               n_repeats=args.n_repeats, seed=args.seed)
    out = Path(args.output_dir) / "summary.json"
    with out.open("w") as f:
        json.dump(rows, f, indent=2, default=str)
    print(f"[feature-cost] wrote {out} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
