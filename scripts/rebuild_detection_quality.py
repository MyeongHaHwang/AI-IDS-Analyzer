#!/usr/bin/env python3
"""Recompute detection quality for every (dataset, model) cell from the
raw per-window prediction CSVs, under the Phase B metric definitions
(multiclass view + binary view, explicitly separated).

Outputs
  results/comnet/detection_quality/cells.csv          one row per cell/view
  results/comnet/detection_quality/<ds>-<model>.json  full detail
  (bootstrap CIs are added by scripts/run_comnet_bootstrap.py, Phase F)

Provenance columns carry the canonical model id (svm_rbf vs linear_svc
never merged), the execution path, and the manifest status
(canonical/standalone), so every consumer can filter appropriately.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from src.evaluation.metric_views import binary_view, multiclass_view  # noqa: E402
from scripts.build_results_manifest import (FILL_MISSING_CELLS,  # noqa: E402
                                            canonical_model_id)

DATASETS = ["mirai", "nsl-kdd", "unsw-nb15", "unsw-mg24", "ton-iot",
            "cicids2017", "cicids2018", "ciciot2023"]
ALGOS = ["logistic_regression", "decision_tree", "naive_bayes",
         "random_forest", "extratrees", "xgboost", "lightgbm", "catboost",
         "feedforward", "cnn", "rnn", "lstm", "svm"]

OUT = CODE / "results" / "comnet" / "detection_quality"


# Benign-class vocabulary per dataset. The standalone (capped backfill)
# UNSW-NB15 artefacts carry the dataset's original benign label
# 'normal', while the binary view keys on 'benign'; without this map the
# whole population degenerates to single-class "attack" and FPR/FNR
# become undefined-reported-as-perfect. Pure 1:1 rename: multiclass
# metrics are invariant, only the binary benign/attack split changes.
BENIGN_SYNONYMS = {"unsw-nb15": {"normal": "benign"}}


def load_cell(ds: str, algo: str, variant: str = "paper"):
    p = CODE / f"{ds}-{variant}-{algo}.csv"
    if not p.exists():
        return None
    df = pd.read_csv(p, low_memory=False)
    if "label" not in df.columns or "attack_name_labeled" not in df.columns:
        return None
    y = df["label"].astype(str).str.lower().str.strip().to_numpy()
    yp = df["attack_name_labeled"].astype(str).str.lower().str.strip().to_numpy()
    syn = BENIGN_SYNONYMS.get(ds)
    if syn:
        y = np.array([syn.get(v, v) for v in y])
        yp = np.array([syn.get(v, v) for v in yp])
    score = None
    if "benign" in df.columns:
        pb = pd.to_numeric(df["benign"], errors="coerce").to_numpy(float)
        if np.isfinite(pb).mean() > 0.5:
            score = 1.0 - pb
    return y, yp, score, p


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for ds in DATASETS:
        for algo in ALGOS + ["anomaly_transformer"]:
            variant = "anomtransf" if algo == "anomaly_transformer" else "paper"
            cell = load_cell(ds, algo, variant)
            if cell is None:
                continue
            y, yp, score, path = cell
            mc = multiclass_view(y, yp)
            bi = binary_view(y, yp, score)
            mid = canonical_model_id(ds, algo)
            status = ("standalone" if (ds, algo) in FILL_MISSING_CELLS
                      or algo == "anomaly_transformer" else "canonical")
            detail = {
                "dataset": ds, "model_id": mid, "framework_algo": algo,
                "status": status,
                "raw_artefact": str(path.relative_to(CODE)),
                "n_test_windows": int(len(y)),
                "multiclass": mc, "binary": bi,
            }
            (OUT / f"{ds}-{mid}.json").write_text(
                json.dumps(detail, indent=1))
            flat = {
                "dataset": ds, "model_id": mid, "status": status,
                "n_test_windows": len(y),
                "macro_f1_pct": mc["macro_f1_pct"],
                "macro_precision_pct": mc["macro_precision_pct"],
                "macro_recall_pct": mc["macro_recall_pct"],
                "weighted_f1_pct": mc["weighted_f1_pct"],
                "worst_class": mc["worst_class"],
                "worst_class_recall_pct": mc["worst_class_recall_pct"],
                "worst_class_support": mc["worst_class_support"],
                "n_benign": bi["n_benign"],
                "n_attack": bi["n_attack"],
                "degenerate_single_class": bi["degenerate_single_class"],
                "bin_f1_pct": bi["f1_pct"],
                "bin_precision_pct": bi["precision_pct"],
                "bin_recall_tpr_pct": bi["recall_tpr_pct"],
                "bin_fpr_pct": bi["fpr_pct"],
                "bin_fnr_pct": bi["fnr_pct"],
                "auroc": bi.get("auroc"), "auprc": bi.get("auprc"),
                "tpr_at_fpr_0.01_pct": bi.get("tpr_at_fpr_0.01_pct"),
                "brier": bi.get("brier"), "ece_15bin": bi.get("ece_15bin"),
                "raw_artefact": str(path.relative_to(CODE)),
            }
            rows.append(flat)
            print(f"[dq] {ds:12s} {mid:28s} {status:10s} "
                  f"mF1={flat['macro_f1_pct']:6.2f} bF1={flat['bin_f1_pct']:6.2f}")
    pd.DataFrame(rows).to_csv(OUT / "cells.csv", index=False)
    print(f"[dq] {len(rows)} cells -> {OUT/'cells.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
