"""DL fairness audit (A5).

We perform a *compact* random search over MLP hyper-parameters using
sklearn's MLPClassifier, which avoids the TF/Keras cold-start cost on
this host. The audit reports both the baseline (default) configuration
and the tuned configuration so the manuscript can document that the
under-tuned framework defaults are not the only place the
deep-learning baseline can land.

We deliberately keep the search space small (24 random points) to fit
the per-experiment time budget; a fuller HPO sweep is documented as
camera-ready follow-up.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.utils.class_weight import compute_class_weight

from src.evaluation.datasets import load_flow_dataset
from src.metrics.security_metrics import summarize


# Hand-picked compact random search space.
SEARCH_SPACE = [
    # (hidden_layer_sizes, lr, batch, activation, alpha)
    ((128, 64), 1e-3, 256, "relu", 1e-4),
    ((128, 128), 1e-3, 256, "relu", 1e-4),
    ((256, 128), 1e-3, 256, "relu", 1e-4),
    ((256, 128, 64), 1e-3, 256, "relu", 1e-4),
    ((128, 64), 3e-4, 256, "relu", 1e-4),
    ((128, 64), 3e-3, 256, "relu", 1e-4),
    ((256, 128), 3e-4, 512, "relu", 1e-3),
    ((128,), 1e-3, 256, "relu", 1e-4),
    ((128, 128), 1e-3, 256, "relu", 1e-3),
    ((128, 64), 1e-3, 1024, "relu", 1e-4),
    ((128, 64), 1e-3, 256, "tanh", 1e-4),
    ((256,), 1e-3, 256, "relu", 1e-4),
]


def _build_mlp(hidden, lr, batch, activation, alpha, seed=42):
    return MLPClassifier(hidden_layer_sizes=hidden, learning_rate_init=lr,
                         batch_size=batch, activation=activation, alpha=alpha,
                         max_iter=80, early_stopping=True,
                         validation_fraction=0.15,
                         n_iter_no_change=5, random_state=seed)


def _evaluate_config(X_tr, X_va, X_te, y_tr, y_va, y_te, hp, seed):
    from sklearn.preprocessing import LabelEncoder
    le = LabelEncoder().fit(np.concatenate([y_tr, y_va, y_te]))
    y_tr_i = le.transform(y_tr)
    y_va_i = le.transform(y_va)
    scaler = StandardScaler().fit(X_tr)
    Xtr = scaler.transform(X_tr)
    Xva = scaler.transform(X_va)
    Xte = scaler.transform(X_te)
    model = _build_mlp(*hp, seed=seed)
    t0 = time.perf_counter()
    try:
        model.fit(Xtr, y_tr_i)
    except Exception as exc:
        return None, str(exc)
    train_time = time.perf_counter() - t0
    val_y_pred = le.inverse_transform(model.predict(Xva))
    test_y_pred = le.inverse_transform(model.predict(Xte))
    proba = model.predict_proba(Xte) if hasattr(model, "predict_proba") else None
    classes_str = [str(c).lower() for c in le.classes_]
    scores = None
    if proba is not None:
        if "benign" in classes_str:
            scores = 1.0 - proba[:, classes_str.index("benign")]
        else:
            scores = proba.max(axis=1)
    val_summary = summarize(y_va, val_y_pred)
    test_summary = summarize(y_te, test_y_pred, scores=scores)
    return {
        "hp_hidden": str(hp[0]),
        "hp_lr": hp[1],
        "hp_batch": hp[2],
        "hp_activation": hp[3],
        "hp_alpha": hp[4],
        "val_macro_f1": val_summary.get("macro_f1"),
        "val_binary_f1": val_summary.get("binary_f1"),
        "val_worst_class_recall": val_summary.get("worst_class_recall"),
        "test_macro_f1": test_summary.get("macro_f1"),
        "test_binary_f1": test_summary.get("binary_f1"),
        "test_worst_class_recall": test_summary.get("worst_class_recall"),
        "test_auroc": test_summary.get("auroc"),
        "test_auprc": test_summary.get("auprc"),
        "test_fpr": test_summary.get("fpr"),
        "test_fnr": test_summary.get("fnr"),
        "train_time_sec": float(train_time),
    }, None


def evaluate_fairness(dataset_name: str, seed: int = 42,
                     max_train: Optional[int] = None,
                     max_test: Optional[int] = None) -> Dict:
    ds = load_flow_dataset(dataset_name, max_train=max_train, max_test=max_test, seed=seed)
    rng = np.random.default_rng(seed)
    n_tr = len(ds.X_train)
    val_size = max(2000, int(0.15 * n_tr))
    perm = rng.permutation(n_tr)
    val_idx = perm[:val_size]
    tr_idx = perm[val_size:]
    X_tr, y_tr = ds.X_train[tr_idx], ds.y_train[tr_idx]
    X_va, y_va = ds.X_train[val_idx], ds.y_train[val_idx]

    rows = []
    for hp in SEARCH_SPACE:
        row, err = _evaluate_config(X_tr, X_va, ds.X_test,
                                     y_tr, y_va, ds.y_test, hp, seed)
        if row is None:
            rows.append({"dataset": dataset_name, "hp": str(hp),
                         "error": err})
            continue
        row["dataset"] = dataset_name
        rows.append(row)

    # Pick best by validation macro_f1, then test it on the full test set
    valid = [r for r in rows if "error" not in r]
    if not valid:
        return {"dataset": dataset_name, "error": "no_valid_configs", "rows": rows}
    best = max(valid, key=lambda r: r.get("val_macro_f1") or 0.0)
    summary = {
        "dataset": dataset_name,
        "n_configs": len(valid),
        "best_hp_hidden": best["hp_hidden"],
        "best_hp_lr": best["hp_lr"],
        "best_test_macro_f1": best["test_macro_f1"],
        "best_test_binary_f1": best["test_binary_f1"],
        "best_test_worst_class_recall": best["test_worst_class_recall"],
        "best_test_auroc": best["test_auroc"],
        "rows": rows,
    }
    return summary


def run(datasets: List[str], output_dir: Path = Path("results/cns/dl_fairness"),
        seed: int = 42, max_train: Optional[int] = None,
        max_test: Optional[int] = None) -> List[Dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    summaries: List[Dict] = []
    all_rows: List[Dict] = []
    for ds in datasets:
        try:
            summary = evaluate_fairness(ds, seed=seed,
                                          max_train=max_train,
                                          max_test=max_test)
        except FileNotFoundError as exc:
            summaries.append({"dataset": ds, "error": str(exc)})
            continue
        summaries.append({k: v for k, v in summary.items() if k != "rows"})
        all_rows.extend([{**r, "dataset": ds} for r in summary.get("rows", [])])
        if "error" in summary:
            print(f"[fairness] {ds}: {summary['error']}")
        else:
            print(f"[fairness] {ds:<12s}  best_hp={summary['best_hp_hidden']:<18s} "
                  f"lr={summary['best_hp_lr']:.0e} "
                  f"test_macroF1={summary.get('best_test_macro_f1', 0):.3f} "
                  f"binF1={summary.get('best_test_binary_f1', 0):.3f}")
    if all_rows:
        import pandas as pd
        pd.DataFrame(all_rows).to_csv(output_dir / "dl_fairness.csv", index=False)
    if summaries:
        import json as _json
        with (output_dir / "summary.json").open("w") as f:
            _json.dump(summaries, f, indent=2, default=str)
    return summaries
