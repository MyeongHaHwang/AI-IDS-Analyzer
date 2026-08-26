"""Reusable model factory for the CnS evaluation extension.

The framework's algorithm hierarchy is wired into a per-window pipeline.
For the new offline experiments (zero-day, cross-dataset, robustness, etc.)
we need direct ``fit/predict/predict_proba`` access on a feature matrix, so
we ship a small parallel factory that builds the same scikit-learn /
XGBoost / LightGBM / CatBoost classifiers used in the paper-run YAMLs.
"""
from __future__ import annotations

from typing import Dict

import numpy as np
from sklearn.ensemble import (ExtraTreesClassifier, IsolationForest,
                              RandomForestClassifier)
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import GaussianNB
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier


def _make_xgb(seed: int = 42, **hp):
    try:
        from xgboost import XGBClassifier
    except Exception:
        return None
    defaults = dict(n_estimators=300, learning_rate=0.05, max_depth=6,
                    objective="multi:softprob", random_state=seed,
                    tree_method="hist", n_jobs=2, verbosity=0)
    defaults.update(hp)
    return XGBClassifier(**defaults)


def _make_lgbm(seed: int = 42, **hp):
    try:
        from lightgbm import LGBMClassifier
    except Exception:
        return None
    defaults = dict(n_estimators=300, learning_rate=0.05, random_state=seed,
                    n_jobs=2, verbose=-1)
    defaults.update(hp)
    return LGBMClassifier(**defaults)


def _make_cat(seed: int = 42, **hp):
    try:
        from catboost import CatBoostClassifier
    except Exception:
        return None
    defaults = dict(iterations=300, learning_rate=0.05, random_seed=seed,
                    verbose=0, allow_writing_files=False)
    defaults.update(hp)
    return CatBoostClassifier(**defaults)


def make_model(name: str, seed: int = 42, **hp):
    """Build a fresh classifier ready for ``fit(X, y)``.

    ``hp`` is forwarded as constructor kwargs (e.g. class_weight, sample_weight).
    """
    name = name.lower()
    if name == "logistic_regression":
        return LogisticRegression(max_iter=hp.get("max_iter", 1000),
                                  C=hp.get("C", 1.0),
                                  class_weight=hp.get("class_weight"),
                                  solver=hp.get("solver", "lbfgs"),
                                  n_jobs=2, random_state=seed)
    if name == "decision_tree":
        return DecisionTreeClassifier(random_state=seed,
                                      class_weight=hp.get("class_weight"),
                                      max_depth=hp.get("max_depth"))
    if name == "naive_bayes":
        return GaussianNB(var_smoothing=hp.get("var_smoothing", 1e-9))
    if name == "random_forest":
        return RandomForestClassifier(n_estimators=hp.get("n_estimators", 200),
                                      random_state=seed, n_jobs=2,
                                      class_weight=hp.get("class_weight"))
    if name == "extratrees":
        return ExtraTreesClassifier(n_estimators=hp.get("n_estimators", 200),
                                    random_state=seed, n_jobs=2,
                                    class_weight=hp.get("class_weight"))
    if name == "xgboost":
        return _make_xgb(seed=seed, **hp)
    if name == "lightgbm":
        return _make_lgbm(seed=seed, **hp)
    if name == "catboost":
        return _make_cat(seed=seed, **hp)
    if name == "isolation_forest":
        return IsolationForest(n_estimators=hp.get("n_estimators", 200),
                               contamination=hp.get("contamination", "auto"),
                               random_state=seed, n_jobs=2)
    raise KeyError(f"Unknown model: {name}")


SCALED_MODELS = {"logistic_regression", "naive_bayes"}


def fit_predict(name: str, X_train: np.ndarray, y_train: np.ndarray,
                X_test: np.ndarray, seed: int = 42, **hp) -> Dict:
    """Train ``name`` on (X_train, y_train) and return predictions on X_test.

    Returns dict with keys: y_pred, scores (attack-prob, optional), classes.
    """
    model = make_model(name, seed=seed, **hp)
    if model is None:
        raise RuntimeError(f"Model {name} not available -- missing optional dependency")
    if name in SCALED_MODELS:
        scaler = StandardScaler().fit(X_train)
        X_train = scaler.transform(X_train)
        X_test = scaler.transform(X_test)
    if name == "xgboost":
        # XGBoost requires integer-encoded labels
        from sklearn.preprocessing import LabelEncoder
        le = LabelEncoder()
        y_int = le.fit_transform(y_train)
        sw = hp.get("sample_weight")
        if sw is not None:
            model.fit(X_train, y_int, sample_weight=sw)
        else:
            model.fit(X_train, y_int)
        y_pred_int = model.predict(X_test)
        y_pred = le.inverse_transform(y_pred_int)
        if hasattr(model, "predict_proba"):
            proba = model.predict_proba(X_test)
        else:
            proba = None
        classes = le.classes_.tolist()
    else:
        sw = hp.get("sample_weight")
        if sw is not None and "sample_weight" in model.fit.__code__.co_varnames:
            model.fit(X_train, y_train, sample_weight=sw)
        else:
            model.fit(X_train, y_train)
        y_pred = model.predict(X_test)
        proba = model.predict_proba(X_test) if hasattr(model, "predict_proba") else None
        classes = model.classes_.tolist() if hasattr(model, "classes_") else None
    # Attack-probability = 1 - P(benign) when "benign" exists in classes, else max non-benign
    scores = None
    if proba is not None and classes is not None:
        classes_str = [str(c).lower() for c in classes]
        if "benign" in classes_str:
            benign_idx = classes_str.index("benign")
            scores = 1.0 - proba[:, benign_idx]
        else:
            scores = proba.max(axis=1)
    y_pred_arr = np.asarray(y_pred).astype(str)
    if y_pred_arr.ndim > 1:
        y_pred_arr = y_pred_arr.reshape(-1)
    return {
        "y_pred": y_pred_arr,
        "scores": scores,
        "classes": classes,
        "model": model,
    }
