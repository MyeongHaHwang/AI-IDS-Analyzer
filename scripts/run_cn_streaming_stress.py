#!/usr/bin/env python3
"""Streaming throughput stress test under increasing flow rate."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.network_pipeline.throughput_profiler import run

DEFAULT_DATASETS = ["cicids2017", "cicids2018", "ton-iot", "unsw-mg24",
                    "mirai", "ciciot2023"]
DEFAULT_MODELS = ["logistic_regression", "decision_tree", "random_forest",
                  "xgboost", "lightgbm", "catboost"]
DEFAULT_RATES = [500.0, 1000.0, 2000.0, 5000.0, 10000.0]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", nargs="*", default=DEFAULT_DATASETS)
    ap.add_argument("--models", nargs="*", default=DEFAULT_MODELS)
    ap.add_argument("--rates", nargs="*", type=float, default=DEFAULT_RATES)
    ap.add_argument("--max-train", type=int, default=12000)
    ap.add_argument("--max-test", type=int, default=8000)
    ap.add_argument("--duration", type=float, default=4.0)
    ap.add_argument("--budget-ms", type=float, default=1.0)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--output-dir", default="results/cn/streaming_stress")
    args = ap.parse_args()
    if args.smoke:
        args.datasets = args.datasets[:1]
        args.models = args.models[:2]
        args.rates = [500.0, 2000.0]
        args.duration = 2.0
    rows = run(args.datasets, args.models, args.rates,
               output_dir=Path(args.output_dir),
               max_train=args.max_train, max_test=args.max_test,
               duration_sec=args.duration, seed=args.seed,
               budget_ms=args.budget_ms)
    out = Path(args.output_dir) / "summary.json"
    with out.open("w") as f:
        json.dump(rows, f, indent=2, default=str)
    print(f"[stress] wrote {out} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
