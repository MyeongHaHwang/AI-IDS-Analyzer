#!/usr/bin/env python3
"""End-to-end deployment-oriented latency runner."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evaluation.end_to_end_latency import run

DEFAULT_DATASETS = ["mirai", "nsl-kdd", "ton-iot", "unsw-mg24", "unsw-nb15"]
DEFAULT_MODELS = ["random_forest", "xgboost", "lightgbm",
                  "logistic_regression"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", nargs="*", default=DEFAULT_DATASETS)
    ap.add_argument("--models", nargs="*", default=DEFAULT_MODELS)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--output-dir", default="results/cns/end_to_end_latency")
    args = ap.parse_args()
    rows = run(args.datasets, args.models,
               output_dir=Path(args.output_dir),
               seed=args.seed)
    out = Path(args.output_dir) / "summary.json"
    with out.open("w") as f:
        json.dump(rows, f, indent=2, default=str)
    print(f"[latency] wrote {out} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
