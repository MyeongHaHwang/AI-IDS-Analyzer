"""Two explicitly-separated evaluation views (Phase B).

Multiclass attack classification (view = "multiclass"):
  macro-F1 / macro-precision / macro-recall over the SUPPORT-MASKED
  label set: labels L = {classes with test support > 0} minus the
  bookkeeping label 'unknown'. sklearn average='macro', zero_division=0.
  Weighted-F1 is supplementary. Per-class recall and worst-class recall
  are reported with the class's support. No multiclass FPR/FNR is
  reported anywhere (no one-vs-rest aggregation is defined).

Binary benign-versus-attack detection (view = "binary"):
  positive class = attack = (label != 'benign'). F1, precision,
  recall/TPR, FPR = FP/(FP+TN), FNR = FN/(FN+TP), AUROC, AUPRC,
  TPR at FPR <= {0.1%, 1%, 10%}, Brier score and ECE (15 equal-width
  bins) where an attack-probability score is available
  (score = 1 - P(benign)).

All rates are reported as percentages in [0,100] with '%' in table
headers; probabilities (Brier, ECE) stay in [0,1].
"""
from __future__ import annotations

import numpy as np


def multiclass_view(y_true, y_pred, min_support: int = 1) -> dict:
    from sklearn.metrics import (confusion_matrix, f1_score,
                                 precision_score, recall_score)
    y_true = np.asarray(y_true).astype(str)
    y_pred = np.asarray(y_pred).astype(str)
    support = {}
    for c in np.unique(y_true):
        if c != "unknown":
            support[c] = int((y_true == c).sum())
    labels = sorted(c for c, s in support.items() if s >= min_support)
    kw = dict(labels=labels, average="macro", zero_division=0)
    per_class_recall = {}
    for c in labels:
        m = y_true == c
        per_class_recall[c] = float((y_pred[m] == c).mean() * 100.0)
    worst = min(per_class_recall, key=per_class_recall.get) if labels else None
    return {
        "view": "multiclass",
        "label_policy": "support-masked (test-support>0, 'unknown' excluded)",
        "n_labels": len(labels),
        "macro_f1_pct": float(f1_score(y_true, y_pred, **kw) * 100),
        "macro_precision_pct": float(precision_score(y_true, y_pred, **kw) * 100),
        "macro_recall_pct": float(recall_score(y_true, y_pred, **kw) * 100),
        "weighted_f1_pct": float(f1_score(y_true, y_pred, labels=labels,
                                          average="weighted",
                                          zero_division=0) * 100),
        "per_class_recall_pct": per_class_recall,
        "per_class_support": support,
        "worst_class": worst,
        "worst_class_recall_pct": per_class_recall.get(worst),
        "worst_class_support": support.get(worst),
        "confusion_labels": labels,
        "confusion_matrix": confusion_matrix(
            y_true, y_pred, labels=labels).tolist(),
    }


def _ece(y_bin: np.ndarray, score: np.ndarray, bins: int = 15) -> float:
    edges = np.linspace(0.0, 1.0, bins + 1)
    idx = np.clip(np.digitize(score, edges) - 1, 0, bins - 1)
    ece = 0.0
    n = len(score)
    for b in range(bins):
        m = idx == b
        if m.any():
            ece += m.sum() / n * abs(y_bin[m].mean() - score[m].mean())
    return float(ece)


def binary_view(y_true, y_pred, score=None,
                benign_label: str = "benign") -> dict:
    from sklearn.metrics import (average_precision_score, brier_score_loss,
                                 f1_score, precision_score, recall_score,
                                 roc_auc_score, roc_curve)
    y_true = np.asarray(y_true).astype(str)
    y_pred = np.asarray(y_pred).astype(str)
    t = (y_true != benign_label).astype(int)
    p = (y_pred != benign_label).astype(int)
    tp = int(((t == 1) & (p == 1)).sum())
    tn = int(((t == 0) & (p == 0)).sum())
    fp = int(((t == 0) & (p == 1)).sum())
    fn = int(((t == 1) & (p == 0)).sum())
    n_benign = fp + tn
    n_attack = fn + tp
    # A rate whose denominator is zero is UNDEFINED, never 0: a
    # population with no benign rows cannot yield an FPR, and a
    # population with no attack rows cannot yield an FNR. Reporting 0
    # would fabricate a perfect result on a degenerate population.
    out = {
        "view": "binary",
        "positive_class": "attack (label != 'benign')",
        "tp": tp, "tn": tn, "fp": fp, "fn": fn,
        "n_benign": n_benign, "n_attack": n_attack,
        "degenerate_single_class": bool(n_benign == 0 or n_attack == 0),
        "f1_pct": float(f1_score(t, p, zero_division=0) * 100),
        "precision_pct": float(precision_score(t, p, zero_division=0) * 100),
        "recall_tpr_pct": float(recall_score(t, p, zero_division=0) * 100),
        "fpr_pct": (float(100.0 * fp / n_benign) if n_benign > 0 else None),
        "fnr_pct": (float(100.0 * fn / n_attack) if n_attack > 0 else None),
    }
    if score is not None:
        score = np.asarray(score, dtype=float)
        m = np.isfinite(score)
        if m.sum() > 10 and len(set(t[m])) == 2:
            out["auroc"] = float(roc_auc_score(t[m], score[m]))
            out["auprc"] = float(average_precision_score(t[m], score[m]))
            fpr_c, tpr_c, _ = roc_curve(t[m], score[m])
            for target in (0.001, 0.01, 0.1):
                ok = fpr_c <= target
                out[f"tpr_at_fpr_{target:g}_pct"] = (
                    float(tpr_c[ok].max() * 100) if ok.any() else 0.0)
            sc = np.clip(score[m], 0.0, 1.0)
            out["brier"] = float(brier_score_loss(t[m], sc))
            out["ece_15bin"] = _ece(t[m].astype(float), sc)
    return out
