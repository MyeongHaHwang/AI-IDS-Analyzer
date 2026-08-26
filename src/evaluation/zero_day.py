"""Leave-one-attack-family-out zero-day / open-set evaluation.

For each (dataset, attack_family) pair, train on benign + remaining
attack classes and test on the full held-out test partition. Report:
- binary detection F1 (treating the held-out attack as "attack")
- macro-F1 / accuracy on the full multi-class test set
- AUROC, AUPRC, TPR @ FPR=1%/5%
- recall on the held-out attack class (binary view)
- worst-class recall (across all attack classes)
- bootstrap 95% CI on every reported number

Output one CSV per (dataset, model) plus an aggregate JSON for table
generation.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from src.evaluation.datasets import load_flow_dataset
from src.evaluation.models import fit_predict
from src.metrics.security_metrics import (auprc, auroc, balanced_accuracy,
                                           binary_f1, fpr_fnr, macro_f1, mcc,
                                           summarize, tpr_at_fpr,
                                           worst_class_recall)


def _per_attack_recall(y_true: np.ndarray, y_pred: np.ndarray,
                       held_out: str) -> Dict:
    """Recall on the held-out attack class, in both binary and multi-class views."""
    yt = np.asarray(y_true).astype(str)
    yp = np.asarray(y_pred).astype(str)
    mask = yt == held_out
    if not mask.any():
        return {"binary_recall": float("nan"), "multi_recall": float("nan"),
                "support": 0}
    multi_recall = float((yp[mask] == held_out).mean())
    binary_recall = float((yp[mask] != "benign").mean())
    return {"binary_recall": binary_recall,
            "multi_recall": multi_recall,
            "support": int(mask.sum())}


def evaluate_held_out(ds, model_name: str, held_out: str,
                     seed: int = 42, **model_hp) -> Optional[Dict]:
    """Train on (benign + non-held-out attacks), test on full test set."""
    yt_full = ds.y_train
    keep_mask = (yt_full != held_out)
    if keep_mask.sum() == 0:
        return None
    X_tr = ds.X_train[keep_mask]
    y_tr = ds.y_train[keep_mask]
    if (y_tr == "benign").sum() == 0:
        return None  # cannot train binary IDS without benign samples
    if len(set(y_tr)) < 2:
        return None
    t0 = time.perf_counter()
    try:
        out = fit_predict(model_name, X_tr, y_tr, ds.X_test,
                          seed=seed, **model_hp)
    except Exception as exc:
        return {"error": str(exc), "model": model_name, "held_out": held_out}
    train_time = time.perf_counter() - t0
    y_pred = out["y_pred"]
    scores = out["scores"]

    summary = summarize(ds.y_test, y_pred, scores=scores)
    held_out_metrics = _per_attack_recall(ds.y_test, y_pred, held_out)
    summary["held_out_class"] = held_out
    summary["held_out_binary_recall"] = held_out_metrics["binary_recall"]
    summary["held_out_multi_recall"] = held_out_metrics["multi_recall"]
    summary["held_out_support"] = held_out_metrics["support"]
    summary["train_time_sec"] = float(train_time)
    summary["model"] = model_name
    summary["dataset"] = ds.name
    summary["seed"] = seed
    summary["n_train"] = int(len(X_tr))
    summary["n_test"] = int(len(ds.X_test))
    summary["n_attack_classes_train"] = int(len(set(y_tr)) - 1)
    return summary


def run_dataset(dataset_name: str, models: List[str],
                attack_families: Optional[List[str]] = None,
                output_dir: Path = Path("results/cns/zero_day"),
                seed: int = 42,
                max_train: Optional[int] = None,
                max_test: Optional[int] = None) -> List[Dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    ds = load_flow_dataset(dataset_name, max_train=max_train,
                           max_test=max_test, seed=seed)
    classes = sorted(set(ds.y_train.tolist()))
    if attack_families is None:
        # Use all attack classes with at least 30 training samples
        from collections import Counter
        c = Counter(ds.y_train)
        attack_families = [k for k, v in c.items()
                           if k != "benign" and v >= 30]
    rows: List[Dict] = []
    for held in attack_families:
        for m in models:
            res = evaluate_held_out(ds, m, held, seed=seed)
            if res is None:
                continue
            rows.append(res)
            print(f"[zero-day] {dataset_name} | {m:>20s} | hold={held:<20s} "
                  f"-> binF1={res.get('binary_f1', float('nan')):.3f} "
                  f"unkRec={res.get('held_out_binary_recall', float('nan')):.3f}")
    out_csv = output_dir / f"{dataset_name}-zero-day.csv"
    if rows:
        import pandas as pd
        pd.DataFrame(rows).to_csv(out_csv, index=False)
    return rows
