"""Cross-dataset binary IDS generalization.

Trains a model on dataset A's train partition (using only the features
shared with dataset B's schema) and tests it on dataset B's test partition,
collapsing labels to binary benign/attack on both ends.

Pairs are skipped when the schemas have no overlapping numeric features.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from src.evaluation.datasets import load_flow_dataset
from src.evaluation.models import fit_predict
from src.metrics.security_metrics import (auprc, auroc, binary_f1,
                                           fpr_fnr, mcc, summarize, tpr_at_fpr)


def _align_schemas(ds_a, ds_b) -> Tuple[np.ndarray, np.ndarray, List[str]]:
    """Project both feature matrices onto shared feature columns."""
    common = [f for f in ds_a.feature_names if f in ds_b.feature_names]
    if not common:
        return None, None, []
    idx_a = [ds_a.feature_names.index(f) for f in common]
    idx_b = [ds_b.feature_names.index(f) for f in common]
    X_train = ds_a.X_train[:, idx_a]
    X_test = ds_b.X_test[:, idx_b]
    return X_train, X_test, common


def evaluate_pair(src: str, dst: str, model_name: str, seed: int = 42,
                  max_train: Optional[int] = None,
                  max_test: Optional[int] = None,
                  **model_hp) -> Optional[Dict]:
    ds_a = load_flow_dataset(src, max_train=max_train, max_test=max_test, seed=seed)
    ds_b = load_flow_dataset(dst, max_train=max_train, max_test=max_test, seed=seed)
    X_train, X_test, common = _align_schemas(ds_a, ds_b)
    if X_train is None or len(common) == 0:
        return {"src": src, "dst": dst, "model": model_name,
                "error": "no_shared_features"}
    # Binary labels for both training and testing
    y_train_bin = np.where(ds_a.y_train == "benign", "benign", "attack")
    y_test_bin = np.where(ds_b.y_test == "benign", "benign", "attack")
    if len(set(y_train_bin)) < 2:
        return None
    t0 = time.perf_counter()
    try:
        out = fit_predict(model_name, X_train, y_train_bin, X_test,
                          seed=seed, **model_hp)
    except Exception as exc:
        return {"src": src, "dst": dst, "model": model_name,
                "error": str(exc)}
    train_time = time.perf_counter() - t0
    summary = summarize(y_test_bin, out["y_pred"], scores=out["scores"])
    summary["src"] = src
    summary["dst"] = dst
    summary["model"] = model_name
    summary["seed"] = seed
    summary["n_shared_features"] = len(common)
    summary["n_train"] = int(len(X_train))
    summary["n_test"] = int(len(X_test))
    summary["train_time_sec"] = float(train_time)
    return summary


DEFAULT_PAIRS = [
    ("cicids2017", "cicids2018"),
    ("cicids2018", "cicids2017"),
    ("ton-iot", "mirai"),
    ("mirai", "ton-iot"),
    ("unsw-nb15", "cicids2017"),
    ("cicids2017", "unsw-nb15"),
    ("ciciot2023", "ton-iot"),
    ("ton-iot", "ciciot2023"),
    ("mirai", "unsw-mg24"),
    ("unsw-mg24", "mirai"),
]


def run_pairs(pairs: List[Tuple[str, str]], models: List[str],
              output_dir: Path = Path("results/cns/cross_dataset"),
              seed: int = 42, max_train: Optional[int] = None,
              max_test: Optional[int] = None) -> List[Dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for src, dst in pairs:
        for m in models:
            try:
                res = evaluate_pair(src, dst, m, seed=seed,
                                    max_train=max_train,
                                    max_test=max_test)
            except FileNotFoundError as exc:
                rows.append({"src": src, "dst": dst, "model": m,
                             "error": str(exc)})
                continue
            if res is None:
                continue
            rows.append(res)
            err = res.get("error")
            if err:
                print(f"[cross] {src} -> {dst} | {m}: {err}")
            else:
                print(f"[cross] {src} -> {dst} | {m:>20s} "
                      f"binF1={res.get('binary_f1', float('nan')):.3f} "
                      f"AUROC={res.get('auroc', float('nan')):.3f} "
                      f"feat={res.get('n_shared_features')}")
    if rows:
        import pandas as pd
        pd.DataFrame(rows).to_csv(output_dir / "cross-dataset.csv", index=False)
    return rows
