#!/usr/bin/env python3
"""Run constrained feature-level adversarial robustness evaluation."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evaluation.robustness import run


DEFAULT_DATASETS = ["nsl-kdd", "unsw-nb15", "ton-iot", "unsw-mg24", "mirai"]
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
    ap.add_argument("--epsilons", nargs="*", type=float,
                    default=[0.0, 0.01, 0.03, 0.05, 0.10])
    ap.add_argument("--n-perturb-seeds", type=int, default=3)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-train", type=int, default=20000)
    ap.add_argument("--max-test", type=int, default=15000)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--output-dir", default="results/cns/robustness")
    args = ap.parse_args()

    if args.smoke:
        args.datasets = args.datasets[:1]
        args.models = args.models[:2]
        args.max_train = 5000
        args.max_test = 3000
        args.epsilons = [0.0, 0.05]
        args.n_perturb_seeds = 1

    rows = run(args.datasets, args.models,
               output_dir=Path(args.output_dir),
               seed=args.seed,
               max_train=args.max_train,
               max_test=args.max_test,
               epsilons=tuple(args.epsilons),
               n_perturb_seeds=args.n_perturb_seeds)
    out = Path(args.output_dir) / "summary.json"
    with out.open("w") as f:
        json.dump(rows, f, indent=2, default=str)
    print(f"[robustness] wrote {out} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
