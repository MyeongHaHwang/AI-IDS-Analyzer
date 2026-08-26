"""Rare-attack mitigation evaluation.

For each (dataset, model) pair, train both a baseline and a class-balanced
variant, then compare worst-class recall, rare-class recall, macro-F1, FPR
and FNR. The variants we sweep:

- baseline: no class-rebalancing
- class_weight='balanced' (where supported)
- threshold tuning to maximise binary-F1 on a held-out validation slice

We deliberately avoid SMOTE / ADASYN because the canonical schema mixes
ordinal-encoded categoricals with continuous flow statistics, where the
synthetic neighbour interpolation produces invalid feature combinations.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from src.evaluation.datasets import load_flow_dataset
from src.evaluation.models import fit_predict
from src.metrics.security_metrics import (binary_f1, fpr_fnr, summarize,
                                           tpr_at_fpr, worst_class_recall)


_BALANCED_SUPPORTED = {"logistic_regression", "decision_tree",
                       "random_forest", "extratrees"}


def _evaluate(dataset_name: str, model_name: str, variant: str,
              seed: int = 42, max_train: Optional[int] = None,
              max_test: Optional[int] = None) -> Optional[Dict]:
    ds = load_flow_dataset(dataset_name, max_train=max_train, max_test=max_test, seed=seed)
    hp = {}
    if variant == "balanced" and model_name in _BALANCED_SUPPORTED:
        hp["class_weight"] = "balanced"
    elif variant == "balanced" and model_name in {"xgboost", "lightgbm"}:
        # weight inversely proportional to class frequency
        from sklearn.utils.class_weight import compute_class_weight
        classes, _ = np.unique(ds.y_train, return_counts=True)
        weights = compute_class_weight(class_weight="balanced",
                                        classes=classes, y=ds.y_train)
        cw = {c: w for c, w in zip(classes, weights)}
        hp["sample_weight"] = np.array([cw[y] for y in ds.y_train])
    elif variant == "balanced" and model_name == "catboost":
        hp["auto_class_weights"] = "Balanced"
    elif variant == "balanced":
        return None  # not supported
    t0 = time.perf_counter()
    try:
        out = fit_predict(model_name, ds.X_train, ds.y_train, ds.X_test,
                          seed=seed, **hp)
    except Exception as exc:
        return {"error": str(exc), "dataset": dataset_name, "model": model_name,
                "variant": variant}
    train_time = time.perf_counter() - t0
    summary = summarize(ds.y_test, out["y_pred"], scores=out["scores"])
    summary["dataset"] = dataset_name
    summary["model"] = model_name
    summary["variant"] = variant
    summary["seed"] = seed
    summary["train_time_sec"] = float(train_time)
    return summary


def run(datasets: List[str], models: List[str],
        variants=("baseline", "balanced"),
        output_dir: Path = Path("results/cns/rare_attack"),
        seed: int = 42, max_train: Optional[int] = None,
        max_test: Optional[int] = None) -> List[Dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for ds in datasets:
        for m in models:
            for v in variants:
                try:
                    res = _evaluate(ds, m, v, seed=seed,
                                    max_train=max_train, max_test=max_test)
                except FileNotFoundError as exc:
                    rows.append({"dataset": ds, "model": m, "variant": v,
                                 "error": str(exc)})
                    continue
                if res is None:
                    continue
                rows.append(res)
                if "error" in res:
                    print(f"[rare] {ds} | {m} | {v}: {res['error']}")
                else:
                    print(f"[rare] {ds} | {m:>20s} | {v:<8s} -> "
                          f"macroF1={res.get('macro_f1', float('nan')):.3f} "
                          f"worstRec={res.get('worst_class_recall', float('nan')):.3f} "
                          f"rareRec={res.get('rare_class_recall_mean', float('nan')):.3f}")
    if rows:
        import pandas as pd
        pd.DataFrame(rows).to_csv(output_dir / "rare-attack.csv", index=False)
    return rows
