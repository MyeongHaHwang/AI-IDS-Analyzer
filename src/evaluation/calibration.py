"""Model calibration and security threshold analysis (B3).

For each (dataset, model) pair we:
* compute Brier score and Expected Calibration Error (ECE) on the
  binary attack/benign decision,
* sweep decision thresholds and report TPR at FPR=0.1%/1%/5% plus
  binary-F1 at the F1-optimal threshold,
* fit Platt scaling (sigmoid) and isotonic regression on a held-out
  calibration split and re-evaluate the calibration metrics.

Inputs are the score+label arrays produced by ``fit_predict``; we never
need to retrain the underlying classifier here.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn import metrics as skm

from src.evaluation.datasets import load_flow_dataset
from src.evaluation.models import fit_predict
from src.metrics.security_metrics import auprc, auroc, tpr_at_fpr


def _ece(y_true: np.ndarray, scores: np.ndarray, n_bins: int = 15) -> float:
    """Expected Calibration Error: mean over bins of |conf - acc| * weight."""
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    if n == 0:
        return 0.0
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (scores > lo) & (scores <= hi) if i > 0 else (scores >= lo) & (scores <= hi)
        if not mask.any():
            continue
        acc = float(y_true[mask].mean())
        conf = float(scores[mask].mean())
        ece += abs(acc - conf) * mask.sum() / n
    return float(ece)


def _binary_threshold_sweep(y_true: np.ndarray, scores: np.ndarray) -> Dict:
    """Return F1-optimal threshold + TPR@fixed FPR points."""
    out: Dict[str, float] = {}
    if len(set(y_true.tolist())) < 2:
        return {k: float("nan") for k in
                ["best_threshold", "best_f1",
                 "tpr_at_fpr_0.001", "tpr_at_fpr_0.01", "tpr_at_fpr_0.05"]}
    p, r, thr = skm.precision_recall_curve(y_true, scores)
    if len(thr) == 0:
        return {}
    f1 = 2 * p * r / np.maximum(p + r, 1e-12)
    idx = int(np.argmax(f1[:-1])) if len(f1) > 1 else 0
    out["best_threshold"] = float(thr[idx])
    out["best_f1"] = float(f1[idx])
    for f in (0.001, 0.01, 0.05):
        tp, _ = tpr_at_fpr(np.where(y_true == 1, "attack", "benign"),
                            scores, target_fpr=f)
        out[f"tpr_at_fpr_{f:g}"] = float(tp)
    return out


def evaluate_calibration(dataset_name: str, model_name: str, seed: int = 42,
                         max_train: Optional[int] = None,
                         max_test: Optional[int] = None) -> Optional[Dict]:
    ds = load_flow_dataset(dataset_name, max_train=max_train, max_test=max_test, seed=seed)
    out = fit_predict(model_name, ds.X_train, ds.y_train, ds.X_test,
                      seed=seed)
    scores = out["scores"]
    if scores is None:
        return None
    y_true_bin = (ds.y_test != "benign").astype(np.int32)
    if len(set(y_true_bin.tolist())) < 2:
        return None
    base = {
        "dataset": dataset_name,
        "model": model_name,
        "seed": seed,
        "n_test": int(len(y_true_bin)),
        "auroc": float(auroc(ds.y_test, scores)),
        "auprc": float(auprc(ds.y_test, scores)),
        "brier_raw": float(np.mean((scores - y_true_bin) ** 2)),
        "ece_raw": _ece(y_true_bin, np.clip(scores, 0.0, 1.0)),
    }
    base.update(_binary_threshold_sweep(y_true_bin, scores))

    # Platt scaling: fit a logistic on the (score, label) pairs from a
    # bootstrap sample (uses 50% of test as calibration, 50% as final eval)
    rng = np.random.default_rng(seed)
    idx = np.arange(len(scores))
    rng.shuffle(idx)
    half = len(idx) // 2
    cal_idx, eval_idx = idx[:half], idx[half:]
    s_cal, s_eval = scores[cal_idx].reshape(-1, 1), scores[eval_idx]
    y_cal, y_eval = y_true_bin[cal_idx], y_true_bin[eval_idx]
    if len(set(y_cal.tolist())) >= 2:
        try:
            platt = LogisticRegression(max_iter=500).fit(s_cal, y_cal)
            s_platt = platt.predict_proba(s_eval.reshape(-1, 1))[:, 1]
            base["brier_platt"] = float(np.mean((s_platt - y_eval) ** 2))
            base["ece_platt"] = _ece(y_eval, s_platt)
        except Exception as exc:
            base["brier_platt"] = float("nan")
            base["ece_platt"] = float("nan")
            base["platt_error"] = str(exc)
        try:
            iso = IsotonicRegression(out_of_bounds="clip").fit(s_cal.reshape(-1), y_cal)
            s_iso = iso.predict(s_eval)
            base["brier_iso"] = float(np.mean((s_iso - y_eval) ** 2))
            base["ece_iso"] = _ece(y_eval, np.clip(s_iso, 0.0, 1.0))
        except Exception as exc:
            base["brier_iso"] = float("nan")
            base["ece_iso"] = float("nan")
            base["iso_error"] = str(exc)
    return base


def run(datasets: List[str], models: List[str],
        output_dir: Path = Path("results/cns/calibration"),
        seed: int = 42, max_train: Optional[int] = None,
        max_test: Optional[int] = None) -> List[Dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    rows: List[Dict] = []
    for ds in datasets:
        for m in models:
            try:
                res = evaluate_calibration(ds, m, seed=seed,
                                           max_train=max_train, max_test=max_test)
            except FileNotFoundError as exc:
                rows.append({"dataset": ds, "model": m, "error": str(exc)})
                continue
            if res is None:
                continue
            rows.append(res)
            print(f"[calib] {ds:<12s} | {m:>20s} brier_raw={res.get('brier_raw', float('nan')):.4f} "
                  f"ece_raw={res.get('ece_raw', float('nan')):.4f} "
                  f"brier_platt={res.get('brier_platt', float('nan')):.4f} "
                  f"ece_platt={res.get('ece_platt', float('nan')):.4f}")
    if rows:
        import pandas as pd
        pd.DataFrame(rows).to_csv(output_dir / "calibration.csv", index=False)
    return rows
