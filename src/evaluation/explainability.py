"""Permutation-importance based explainability (B4).

We do not depend on the optional ``shap`` package because installation is
restricted in this environment. Instead we use sklearn's
``permutation_importance`` on the trained classifier, which gives a
model-agnostic importance score that is comparable across the tree
ensembles, the linear baseline, and the gradient-boosted families.

We additionally diagnose the worst per-class recall and, for each
trained classifier, list the top-5 permutation-important features under
both (i) the full test set and (ii) only the worst-recall class. The
delta between the two is the basis for the "why this class is missed"
analysis in the manuscript.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
from sklearn.inspection import permutation_importance
from sklearn.preprocessing import StandardScaler

from src.evaluation.datasets import load_flow_dataset
from src.evaluation.models import SCALED_MODELS, fit_predict, make_model
from src.metrics.security_metrics import per_class_recall, worst_class_recall


def evaluate_explainability(dataset_name: str, model_name: str, seed: int = 42,
                             max_train: Optional[int] = None,
                             max_test: Optional[int] = None,
                             n_repeats: int = 5,
                             top_k: int = 5) -> Dict:
    ds = load_flow_dataset(dataset_name, max_train=max_train, max_test=max_test, seed=seed)
    out = fit_predict(model_name, ds.X_train, ds.y_train, ds.X_test, seed=seed)
    model = out["model"]
    feature_names = ds.feature_names

    # Run sklearn permutation_importance on a manageable subset of the test
    # partition so the per-feature shuffle does not dominate runtime.
    rng = np.random.default_rng(seed)
    sub_n = min(2000, len(ds.X_test))
    sub_idx = rng.choice(len(ds.X_test), size=sub_n, replace=False)
    X_sub = ds.X_test[sub_idx]
    y_sub = ds.y_test[sub_idx]

    if model_name == "xgboost":
        # XGBoost requires numeric labels; replicate its training-time encoding.
        # Unseen labels (rare classes only in test) are mapped to a sentinel
        # which we mask out before scoring.
        from sklearn.preprocessing import LabelEncoder
        le = LabelEncoder().fit(ds.y_train)
        seen_mask = np.isin(y_sub, le.classes_)
        if seen_mask.sum() < 5:
            return {"dataset": dataset_name, "model": model_name,
                    "error": "no_seen_test_labels_for_xgboost"}
        X_sub = X_sub[seen_mask]
        y_sub = y_sub[seen_mask]
        y_sub_int = le.transform(y_sub)
        try:
            t0 = time.perf_counter()
            r = permutation_importance(model, X_sub, y_sub_int,
                                        n_repeats=n_repeats, random_state=seed,
                                        scoring="accuracy", n_jobs=2)
            elapsed = time.perf_counter() - t0
        except Exception as exc:
            return {"dataset": dataset_name, "model": model_name,
                    "error": str(exc)}
    else:
        t0 = time.perf_counter()
        r = permutation_importance(model, X_sub, y_sub,
                                    n_repeats=n_repeats, random_state=seed,
                                    scoring="accuracy", n_jobs=2)
        elapsed = time.perf_counter() - t0

    means = r.importances_mean
    order = np.argsort(-means)
    top = [(feature_names[i], float(means[i]), float(r.importances_std[i]))
           for i in order[:top_k]]
    bottom = [(feature_names[i], float(means[i]), float(r.importances_std[i]))
              for i in order[-top_k:]]

    # Worst-class permutation importance: recompute on the rows belonging to
    # the worst-recall class (binary indicator: misclassified vs correct).
    worst_class, worst_rec, worst_sup = worst_class_recall(ds.y_test, out["y_pred"])
    worst_top: List = []
    if worst_class is not None:
        wc_mask = ds.y_test == worst_class
        wc_idx = np.where(wc_mask)[0]
        if 5 <= len(wc_idx):
            wc_X = ds.X_test[wc_idx]
            wc_y = ds.y_test[wc_idx]
            try:
                if model_name == "xgboost":
                    if not np.isin(wc_y, le.classes_).all():
                        worst_top = []
                        raise StopIteration
                    wc_y_int = le.transform(wc_y)
                    wr = permutation_importance(model, wc_X, wc_y_int,
                                                 n_repeats=n_repeats, random_state=seed,
                                                 scoring="accuracy", n_jobs=2)
                else:
                    wr = permutation_importance(model, wc_X, wc_y,
                                                 n_repeats=n_repeats, random_state=seed,
                                                 scoring="accuracy", n_jobs=2)
                w_means = wr.importances_mean
                w_order = np.argsort(-w_means)
                worst_top = [(feature_names[i], float(w_means[i]), float(wr.importances_std[i]))
                             for i in w_order[:top_k]]
            except StopIteration:
                pass
            except Exception:
                worst_top = []
    return {
        "dataset": dataset_name,
        "model": model_name,
        "seed": seed,
        "elapsed_sec": float(elapsed),
        "top_features": top,
        "bottom_features": bottom,
        "worst_class": worst_class,
        "worst_class_recall": float(worst_rec),
        "worst_class_support": int(worst_sup),
        "worst_class_top_features": worst_top,
    }


def run(datasets: List[str], models: List[str],
        output_dir: Path = Path("results/cns/explainability"),
        seed: int = 42, max_train: Optional[int] = None,
        max_test: Optional[int] = None,
        n_repeats: int = 5, top_k: int = 5) -> List[Dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for ds in datasets:
        for m in models:
            try:
                res = evaluate_explainability(ds, m, seed=seed,
                                               max_train=max_train,
                                               max_test=max_test,
                                               n_repeats=n_repeats,
                                               top_k=top_k)
            except FileNotFoundError as exc:
                rows.append({"dataset": ds, "model": m, "error": str(exc)})
                continue
            rows.append(res)
            err = res.get("error")
            if err:
                print(f"[explain] {ds} | {m}: {err}")
            else:
                top1 = res["top_features"][0] if res["top_features"] else ("--", 0, 0)
                worst = res.get("worst_class") or "--"
                print(f"[explain] {ds:<12s} | {m:>20s} top1={top1[0]:>30s}  "
                      f"worst={worst}")
    return rows
