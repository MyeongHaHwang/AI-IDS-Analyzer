#!/usr/bin/env python3
"""CIC-IoT-2023 scale sensitivity for selected deployment-relevant detectors (J2).

Re-runs LR, DT, RF, XGB, LGBM, CB at training caps {3k, 10k, 30k, 50k}
on CIC-IoT-2023 and reports macro-F1, binary-F1, wall-clock train+test.

Output:
  results/cn_final/scale_sensitivity_ciciot2023.csv
"""
from __future__ import annotations
import argparse, sys, time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def evaluate(model_name: str, ds, seed: int):
    from src.evaluation.models import fit_predict
    from sklearn.metrics import f1_score
    out = fit_predict(model_name, ds.X_train, ds.y_train, ds.X_test, seed=seed)
    y_pred = np.asarray(out["y_pred"])
    macro = f1_score(np.asarray(ds.y_test).astype(str), y_pred.astype(str),
                      average="macro", zero_division=0)
    binary_pred = (y_pred.astype(str) != str(ds.benign_label)).astype(int)
    binary = f1_score(np.asarray(ds.binary_test).astype(int), binary_pred,
                       zero_division=0)
    return macro, binary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="ciciot2023")
    ap.add_argument("--models", nargs="*",
                    default=["logistic_regression", "decision_tree",
                             "random_forest", "xgboost", "lightgbm",
                             "catboost"])
    ap.add_argument("--caps", nargs="*", type=int,
                    default=[3000, 10000, 30000, 50000])
    ap.add_argument("--max-test", type=int, default=12000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--output-dir", default=str(ROOT / "results/cn_final"))
    args = ap.parse_args()

    from src.evaluation.datasets import load_flow_dataset

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for cap in args.caps:
        for m in args.models:
            t0 = time.perf_counter()
            try:
                ds = load_flow_dataset(args.dataset, max_train=cap,
                                        max_test=args.max_test, seed=args.seed)
                macro, binary = evaluate(m, ds, args.seed)
                actual_n_train = len(ds.X_train)
                err = None
            except Exception as exc:
                macro, binary, actual_n_train = float("nan"), float("nan"), 0
                err = str(exc)
            wall = time.perf_counter() - t0
            row = {"dataset": args.dataset, "model": m,
                   "cap": cap, "actual_n_train": actual_n_train,
                   "macro_f1": macro, "binary_f1": binary,
                   "wallclock_train_test_sec": wall, "error": err}
            rows.append(row)
            print(f"[scale-ciciot] cap={cap:>6d}  {m:>20s}  "
                  f"macro={macro:.4f}  bin={binary:.4f}  wall={wall:.1f}s"
                  + (f"  ERR={err}" if err else ""))
    pd.DataFrame(rows).to_csv(out_dir / "scale_sensitivity_ciciot2023.csv", index=False)
    print(f"[scale-ciciot] wrote {out_dir/'scale_sensitivity_ciciot2023.csv'} "
          f"({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
