"""Security-oriented evaluation metrics for the AI-IDS-Analyzer CnS extension.

These metrics complement the framework's existing macro-F1 / accuracy /
precision / recall reporting with the views Computers & Security reviewers
typically expect: AUROC, AUPRC, TPR @ fixed FPR, worst-class recall,
rare-class recall, MCC, and bootstrap confidence intervals.

All functions are pure NumPy/scikit-learn so they can be invoked offline on
the per-algorithm prediction CSVs that ``multi-tester.py`` already emits.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from sklearn import metrics as skm


def _to_binary_labels(y_true: np.ndarray, y_pred: np.ndarray,
                      benign_label: str = "benign") -> Tuple[np.ndarray, np.ndarray]:
    """Convert string labels to binary attack/benign indicators.

    Returns (y_true_bin, y_pred_bin) with 1 = attack, 0 = benign/unknown.
    """
    yt = np.asarray(y_true).astype(str)
    yp = np.asarray(y_pred).astype(str)
    y_true_bin = (yt != benign_label).astype(np.int32)
    y_pred_bin = (yp != benign_label).astype(np.int32)
    return y_true_bin, y_pred_bin


def binary_f1(y_true, y_pred, benign_label: str = "benign") -> float:
    yt, yp = _to_binary_labels(y_true, y_pred, benign_label)
    return float(skm.f1_score(yt, yp, zero_division=0))


def binary_precision_recall(y_true, y_pred, benign_label: str = "benign") -> Dict[str, float]:
    yt, yp = _to_binary_labels(y_true, y_pred, benign_label)
    p = float(skm.precision_score(yt, yp, zero_division=0))
    r = float(skm.recall_score(yt, yp, zero_division=0))
    return {"precision": p, "recall": r}


def macro_f1(y_true, y_pred) -> float:
    yt = np.asarray(y_true).astype(str)
    yp = np.asarray(y_pred).astype(str)
    labels = sorted(set(yt) | set(yp))
    labels = [c for c in labels if c not in {"unknown", ""}]
    return float(skm.f1_score(yt, yp, labels=labels, average="macro", zero_division=0))


def balanced_accuracy(y_true, y_pred) -> float:
    yt = np.asarray(y_true).astype(str)
    yp = np.asarray(y_pred).astype(str)
    return float(skm.balanced_accuracy_score(yt, yp))


def mcc(y_true, y_pred, benign_label: str = "benign") -> float:
    yt, yp = _to_binary_labels(y_true, y_pred, benign_label)
    return float(skm.matthews_corrcoef(yt, yp)) if len(set(yt)) > 1 else 0.0


def auroc(y_true, scores, benign_label: str = "benign") -> float:
    """Binary AUROC. ``scores`` is the model's attack-probability."""
    yt = np.asarray(y_true).astype(str)
    s = np.asarray(scores, dtype=np.float64)
    yt_bin = (yt != benign_label).astype(np.int32)
    if len(set(yt_bin)) < 2:
        return float("nan")
    return float(skm.roc_auc_score(yt_bin, s))


def auprc(y_true, scores, benign_label: str = "benign") -> float:
    yt = np.asarray(y_true).astype(str)
    s = np.asarray(scores, dtype=np.float64)
    yt_bin = (yt != benign_label).astype(np.int32)
    if yt_bin.sum() == 0:
        return float("nan")
    return float(skm.average_precision_score(yt_bin, s))


def tpr_at_fpr(y_true, scores, target_fpr: float = 0.01,
               benign_label: str = "benign") -> Tuple[float, float]:
    """Return (TPR, threshold) at the largest threshold where FPR<=target.

    If no threshold meets the constraint, returns the smallest-FPR achievable
    point and that FPR.
    """
    yt = np.asarray(y_true).astype(str)
    s = np.asarray(scores, dtype=np.float64)
    yt_bin = (yt != benign_label).astype(np.int32)
    if yt_bin.sum() == 0 or yt_bin.sum() == len(yt_bin):
        return float("nan"), float("nan")
    fpr, tpr, thr = skm.roc_curve(yt_bin, s)
    mask = fpr <= target_fpr
    if mask.any():
        idx = int(np.argmax(tpr[mask]))
        sub_thr = thr[mask][idx]
        sub_tpr = tpr[mask][idx]
        return float(sub_tpr), float(sub_thr)
    # otherwise return min-FPR point
    idx = int(np.argmin(fpr))
    return float(tpr[idx]), float(thr[idx])


def fnr_at_tpr(y_true, scores, target_tpr: float = 0.95,
               benign_label: str = "benign") -> Tuple[float, float]:
    yt = np.asarray(y_true).astype(str)
    s = np.asarray(scores, dtype=np.float64)
    yt_bin = (yt != benign_label).astype(np.int32)
    if yt_bin.sum() == 0 or yt_bin.sum() == len(yt_bin):
        return float("nan"), float("nan")
    fpr, tpr, thr = skm.roc_curve(yt_bin, s)
    mask = tpr >= target_tpr
    if mask.any():
        idx = int(np.argmin(fpr[mask]))
        sub_fpr = fpr[mask][idx]
        sub_thr = thr[mask][idx]
        return float(sub_fpr), float(sub_thr)
    return float("nan"), float("nan")


def per_class_recall(y_true, y_pred, min_support: int = 5) -> Dict[str, Dict[str, float]]:
    """Return per-class {recall, support} for classes with enough examples."""
    yt = np.asarray(y_true).astype(str)
    yp = np.asarray(y_pred).astype(str)
    classes = sorted(set(yt) | set(yp))
    out: Dict[str, Dict[str, float]] = {}
    for c in classes:
        mask = yt == c
        sup = int(mask.sum())
        if sup < min_support:
            continue
        rec = float((yp[mask] == c).mean()) if sup > 0 else 0.0
        out[c] = {"recall": rec, "support": sup}
    return out


def worst_class_recall(y_true, y_pred, min_support: int = 5,
                       exclude: Iterable[str] = ("benign", "unknown", ""),
                       ) -> Tuple[Optional[str], float, int]:
    pcr = per_class_recall(y_true, y_pred, min_support=min_support)
    excluded = set(exclude)
    filtered = {c: v for c, v in pcr.items() if c not in excluded}
    if not filtered:
        return None, float("nan"), 0
    worst = min(filtered, key=lambda c: filtered[c]["recall"])
    return worst, filtered[worst]["recall"], int(filtered[worst]["support"])


def rare_class_recall(y_true, y_pred, max_support_pct: float = 0.05,
                      min_support: int = 5,
                      exclude: Iterable[str] = ("benign", "unknown", ""),
                      ) -> Dict[str, float]:
    """Return mean and median recall over rare classes (by support quantile)."""
    pcr = per_class_recall(y_true, y_pred, min_support=min_support)
    excluded = set(exclude)
    filtered = {c: v for c, v in pcr.items() if c not in excluded}
    if not filtered:
        return {"mean": float("nan"), "median": float("nan"), "count": 0}
    supports = np.array([v["support"] for v in filtered.values()])
    threshold = max(min_support, int(np.quantile(supports, max_support_pct)))
    rare_recalls = [v["recall"] for v in filtered.values() if v["support"] <= threshold]
    if not rare_recalls:
        return {"mean": float("nan"), "median": float("nan"), "count": 0}
    return {
        "mean": float(np.mean(rare_recalls)),
        "median": float(np.median(rare_recalls)),
        "count": len(rare_recalls),
    }


def bootstrap_ci(y_true, y_pred,
                 metric_fn,
                 n_boot: int = 1000,
                 seed: int = 42,
                 alpha: float = 0.05,
                 **kwargs) -> Dict[str, float]:
    """Generic bootstrap CI for any metric_fn(y_true, y_pred, **kwargs)."""
    yt = np.asarray(y_true)
    yp = np.asarray(y_pred)
    n = len(yt)
    rng = np.random.default_rng(seed)
    samples = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        try:
            samples.append(metric_fn(yt[idx], yp[idx], **kwargs))
        except Exception:
            continue
    if not samples:
        return {"mean": float("nan"), "lo": float("nan"), "hi": float("nan")}
    arr = np.asarray(samples, dtype=np.float64)
    lo = float(np.quantile(arr, alpha / 2))
    hi = float(np.quantile(arr, 1 - alpha / 2))
    return {"mean": float(arr.mean()), "lo": lo, "hi": hi}


def fpr_fnr(y_true, y_pred, benign_label: str = "benign") -> Dict[str, float]:
    yt, yp = _to_binary_labels(y_true, y_pred, benign_label)
    if yt.sum() == 0:
        fnr = 0.0
    else:
        fnr = float(((yt == 1) & (yp == 0)).sum() / max(yt.sum(), 1))
    n_benign = (yt == 0).sum()
    if n_benign == 0:
        fpr = 0.0
    else:
        fpr = float(((yt == 0) & (yp == 1)).sum() / max(n_benign, 1))
    return {"fpr": fpr, "fnr": fnr}


def confusion_summary(y_true, y_pred, benign_label: str = "benign") -> Dict[str, int]:
    yt, yp = _to_binary_labels(y_true, y_pred, benign_label)
    tp = int(((yt == 1) & (yp == 1)).sum())
    fp = int(((yt == 0) & (yp == 1)).sum())
    tn = int(((yt == 0) & (yp == 0)).sum())
    fn = int(((yt == 1) & (yp == 0)).sum())
    return {"tp": tp, "fp": fp, "tn": tn, "fn": fn}


def summarize(y_true, y_pred, scores: Optional[np.ndarray] = None,
              benign_label: str = "benign") -> Dict[str, float]:
    """One-shot summary used by all CnS scripts."""
    out: Dict[str, float] = {}
    out["binary_f1"] = binary_f1(y_true, y_pred, benign_label)
    out["macro_f1"] = macro_f1(y_true, y_pred)
    out["balanced_accuracy"] = balanced_accuracy(y_true, y_pred)
    out["mcc"] = mcc(y_true, y_pred, benign_label)
    pr = binary_precision_recall(y_true, y_pred, benign_label)
    out.update(pr)
    fr = fpr_fnr(y_true, y_pred, benign_label)
    out.update(fr)
    cm = confusion_summary(y_true, y_pred, benign_label)
    out.update({f"cm_{k}": v for k, v in cm.items()})
    worst_class, worst_rec, worst_sup = worst_class_recall(y_true, y_pred)
    out["worst_class"] = worst_class or ""
    out["worst_class_recall"] = worst_rec
    out["worst_class_support"] = worst_sup
    rcr = rare_class_recall(y_true, y_pred)
    out["rare_class_recall_mean"] = rcr["mean"]
    out["rare_class_recall_median"] = rcr["median"]
    out["rare_class_count"] = rcr["count"]
    if scores is not None:
        out["auroc"] = auroc(y_true, scores, benign_label)
        out["auprc"] = auprc(y_true, scores, benign_label)
        for fpr in (0.001, 0.01, 0.05):
            tpr, thr = tpr_at_fpr(y_true, scores, target_fpr=fpr,
                                  benign_label=benign_label)
            out[f"tpr_at_fpr_{fpr:g}"] = tpr
    return out
