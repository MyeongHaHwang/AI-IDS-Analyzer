#!/usr/bin/env python3
"""Scale sensitivity runner."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evaluation.scale_sensitivity import run


DEFAULT_DATASETS = ["cicids2017", "cicids2018", "ciciot2023"]
DEFAULT_MODELS = ["random_forest", "xgboost", "lightgbm",
                  "catboost", "logistic_regression"]
DEFAULT_CAPS = [3000, 8000, 15000, 25000]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", nargs="*", default=DEFAULT_DATASETS)
    ap.add_argument("--models", nargs="*", default=DEFAULT_MODELS)
    ap.add_argument("--caps", nargs="*", type=int, default=DEFAULT_CAPS)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-test", type=int, default=10000)
    ap.add_argument("--output-dir", default="results/cns/scale_sensitivity")
    args = ap.parse_args()
    res = run(args.datasets, args.models, args.caps,
              output_dir=Path(args.output_dir),
              seed=args.seed,
              max_test=args.max_test)
    out = Path(args.output_dir) / "summary.json"
    with out.open("w") as f:
        json.dump({"rank_correlation": res["rank_correlation"]}, f, indent=2,
                  default=str)
    print(f"[scale] wrote {out}")
    print(f"[scale] rank corr: {res['rank_correlation']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
