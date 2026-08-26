#!/usr/bin/env python3
"""DL fairness audit (compact random search over MLP hyper-parameters)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evaluation.dl_fairness import run

DEFAULT_DATASETS = ["nsl-kdd", "ton-iot", "unsw-mg24"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", nargs="*", default=DEFAULT_DATASETS)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-train", type=int, default=10000)
    ap.add_argument("--max-test", type=int, default=6000)
    ap.add_argument("--output-dir", default="results/cns/dl_fairness")
    args = ap.parse_args()
    run(args.datasets,
        output_dir=Path(args.output_dir),
        seed=args.seed,
        max_train=args.max_train,
        max_test=args.max_test)
    return 0


if __name__ == "__main__":
    sys.exit(main())
