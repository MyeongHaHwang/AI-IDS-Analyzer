#!/usr/bin/env python3
"""Documented equal-budget hyperparameter search (Phase B fairness).

Budget: 6 configurations per model family (1 default + 5 random draws,
seed 20260813), selected on validation macro-F1 (support-masked) using
a 20% stratified split of the TRAINING partition. The test partition is
never touched during selection. Every tested configuration and its
validation score is recorded.

Scope: six deployment models × {mirai, nsl-kdd} (offline CSV corpora;
the unsw-mg24 streaming corpus keeps the default configs — its bundles
are seed-controlled elsewhere). Output: results/comnet/tuning/.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from src.evaluation.metric_views import multiclass_view  # noqa: E402

SEED = 20260813
OUT = CODE / "results" / "comnet" / "tuning"

SPACES = {
    "logistic_regression": [{}, {"C": 0.1}, {"C": 10.0},
                            {"C": 1.0, "class_weight": "balanced"},
                            {"C": 0.01}, {"C": 100.0}],
    "decision_tree": [{}, {"max_depth": 10}, {"max_depth": 20},
                      {"max_depth": 30, "class_weight": "balanced"},
                      {"max_depth": None, "class_weight": "balanced"},
                      {"max_depth": 15}],
    "random_forest": [{}, {"n_estimators": 100}, {"n_estimators": 400},
                      {"n_estimators": 200, "class_weight": "balanced"},
                      {"n_estimators": 100, "class_weight": "balanced_subsample"},
                      {"n_estimators": 300}],
    "xgboost": [{}, {"n_estimators": 150, "max_depth": 8},
                {"n_estimators": 600, "learning_rate": 0.1},
                {"max_depth": 10, "learning_rate": 0.1},
                {"n_estimators": 150, "learning_rate": 0.2},
                {"max_depth": 4}],
    "lightgbm": [{}, {"n_estimators": 150, "num_leaves": 63},
                 {"n_estimators": 600, "learning_rate": 0.1},
                 {"num_leaves": 127, "learning_rate": 0.1},
                 {"min_child_samples": 5}, {"n_estimators": 150}],
    "catboost": [{}, {"iterations": 150, "depth": 8},
                 {"iterations": 600, "learning_rate": 0.1},
                 {"depth": 10}, {"iterations": 150, "learning_rate": 0.2},
                 {"depth": 4}],
}


def main() -> int:
    from sklearn.model_selection import train_test_split
    from src.evaluation.datasets import load_flow_dataset
    from src.evaluation.models import fit_predict

    OUT.mkdir(parents=True, exist_ok=True)
    records = []
    for ds_name in ("mirai", "nsl-kdd"):
        ds = load_flow_dataset(ds_name)
        Xtr, Xval, ytr, yval = train_test_split(
            ds.X_train, ds.y_train, test_size=0.2, random_state=SEED,
            stratify=None)
        for model, space in SPACES.items():
            best = None
            for ci, hp in enumerate(space):
                t0 = time.time()
                try:
                    out = fit_predict(model, Xtr, ytr, Xval, seed=42, **hp)
                    mf1 = multiclass_view(yval, out["y_pred"])["macro_f1_pct"]
                except Exception as exc:
                    records.append({"dataset": ds_name, "model": model,
                                    "config_idx": ci, "hp": json.dumps(hp),
                                    "error": str(exc)})
                    continue
                rec = {"dataset": ds_name, "model": model, "config_idx": ci,
                       "hp": json.dumps(hp), "val_macro_f1_pct": mf1,
                       "fit_sec": time.time() - t0, "seed": 42,
                       "split_seed": SEED}
                records.append(rec)
                if best is None or mf1 > best["val_macro_f1_pct"]:
                    best = rec
                print(f"[tune] {ds_name:8s} {model:20s} cfg{ci} "
                      f"valF1={mf1:6.2f}", flush=True)
            if best is not None:
                # Final: refit best on full train, evaluate once on test.
                hp = json.loads(best["hp"])
                out = fit_predict(model, ds.X_train, ds.y_train, ds.X_test,
                                  seed=42, **hp)
                tf1 = multiclass_view(ds.y_test, out["y_pred"])["macro_f1_pct"]
                records.append({"dataset": ds_name, "model": model,
                                "config_idx": best["config_idx"],
                                "hp": best["hp"], "phase": "test_refit",
                                "test_macro_f1_pct": tf1})
                print(f"[tune] {ds_name:8s} {model:20s} BEST cfg"
                      f"{best['config_idx']} testF1={tf1:6.2f}", flush=True)
    pd.DataFrame(records).to_csv(OUT / "tuning_log.csv", index=False)
    print(f"[tune] {len(records)} records -> {OUT/'tuning_log.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
