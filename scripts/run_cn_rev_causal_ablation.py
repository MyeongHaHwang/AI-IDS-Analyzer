#!/usr/bin/env python3
"""P0-1: causal-window reconstruction and L-L / L-C / C-C (/C-L) ablation.

Datasets
  Legacy (L): data/mirai/{training,test}-flow.csv via load_flow_dataset
              (batch builder output incl. phantom windows; audited).
  Causal (C): windows rebuilt from data/mirai/{training,test}.pcap +
              .label by the causal_v2 builder (half-open [S,S+L),
              no empty windows, no future information).

Protocols: train->test = L-L, L-C, C-C, and C-L (diagnostic only).
Models: the six deployment families, first-round hyperparameters
(src/evaluation/models.py defaults), seed 42, preprocessing fitted on
the respective TRAINING set only.

Uncertainty: time-block bootstrap on the test set (block = 1 s of
trace time on window_start; legacy phantom rows carry window_start so
they join blocks too), 2,000 resamples, 95% percentile CIs for binary
F1 (and support-masked macro-F1). Block definition recorded in output.

Outputs (results/cn_revision/):
  raw_runs/causal_ablation/<protocol>-<model>.json
  processed/causal_ablation.csv
  processed/causal_window_audit.json     (§5.4 quantities)
  tables/t_causal_ablation.tex
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from src.streaming.pipeline import (FlowFeatureEncoder,  # noqa: E402
                                    StreamingWindowManager,
                                    iter_labeled_packets)
from src.evaluation.metric_views import binary_view, multiclass_view  # noqa: E402

REV = CODE / "results" / "cn_revision"
SEED = 42
N_BOOT = 2000
MODELS = ["logistic_regression", "decision_tree", "random_forest",
          "xgboost", "lightgbm", "catboost"]


def extract_causal(split: str, feature_names):
    """v2 causal extraction with window_start times; cached."""
    cache = REV / "raw_runs" / f"causal_windows_{split}_v2.npz"
    cache.parent.mkdir(parents=True, exist_ok=True)
    if cache.exists():
        z = np.load(cache, allow_pickle=True)
        return z["X"], z["y"].astype(str), z["ts"].astype(float)
    enc = FlowFeatureEncoder(list(feature_names))
    mgr = StreamingWindowManager(causal_v2=True)
    X, y, ts = [], [], []
    last = None

    def lab(w):
        names = w.get_attack_name()
        return (str(names[0]).lower() if w.get_attack_flag() and names
                else "benign")

    for pkt in iter_labeled_packets(CODE / f"data/mirai/{split}.pcap",
                                    CODE / f"data/mirai/{split}.label"):
        last = pkt.get_timestamp()
        for w in mgr.add_packet(pkt):
            X.append(enc.encode(w))
            y.append(lab(w))
            ts.append(w.get_window_start_time())
    for w in mgr.flush(last):
        X.append(enc.encode(w))
        y.append(lab(w))
        ts.append(w.get_window_start_time())
    Xa = np.vstack(X)
    np.savez_compressed(cache, X=Xa, y=np.array(y, dtype=object),
                        ts=np.array(ts, float))
    return Xa, np.array(y, dtype=str), np.array(ts, float)


def block_bootstrap_ci(y, p, ts, n_boot=N_BOOT, seed=20260814):
    """Time-block bootstrap: resample 1-s blocks of window_start."""
    blocks = np.floor(ts).astype(np.int64)
    uniq = np.unique(blocks)
    idx_by_block = {b: np.flatnonzero(blocks == b) for b in uniq}
    rng = np.random.default_rng(seed)
    t_attack = (y != "benign")
    p_attack = (p != "benign")
    f1s = np.empty(n_boot)
    fprs = np.empty(n_boot)
    for i in range(n_boot):
        bs = rng.choice(uniq, size=len(uniq), replace=True)
        idx = np.concatenate([idx_by_block[b] for b in bs])
        ta, pa = t_attack[idx], p_attack[idx]
        tp = int((ta & pa).sum()); fp = int((~ta & pa).sum())
        fn = int((ta & ~pa).sum()); tn = int((~ta & ~pa).sum())
        prec = tp / max(tp + fp, 1); rec = tp / max(tp + fn, 1)
        f1s[i] = 200 * prec * rec / max(prec + rec, 1e-12)
        fprs[i] = 100 * fp / max(fp + tn, 1)
    return (float(np.percentile(f1s, 2.5)), float(np.percentile(f1s, 97.5)),
            int(len(uniq)),
            float(np.percentile(fprs, 2.5)),
            float(np.percentile(fprs, 97.5)))


def audit(Xl_tr, yl_tr, tl_tr, Xl_te, yl_te, tl_te,
          Xc_tr, yc_tr, tc_tr, Xc_te, yc_te, tc_te, feature_names):
    def phantoms(X, names):
        fi = {n: i for i, n in enumerate(names)}
        tf = X[:, fi["total_forward_packets"]]
        tb = X[:, fi["total_backward_packets"]]
        return int(((tf <= 0) & (tb <= 0)).sum())

    def dup_rate(A, B):
        ka = set(map(tuple, np.round(A.astype(np.float64), 2)))
        kb = list(map(tuple, np.round(B.astype(np.float64), 2)))
        hit = sum(1 for k in kb if k in ka)
        return round(100.0 * hit / max(len(kb), 1), 2)

    def dist(y):
        u, c = np.unique(y, return_counts=True)
        return {str(a): int(b) for a, b in zip(u, c)}

    return {
        "legacy": {
            "train_windows": int(len(yl_tr)), "test_windows": int(len(yl_te)),
            "train_phantom": phantoms(Xl_tr, feature_names),
            "test_phantom": phantoms(Xl_te, feature_names),
            "test_class_dist": dist(yl_te),
            "train_test_exact_dup_pct": dup_rate(Xl_tr, Xl_te),
            "train_time_range": [float(tl_tr.min()), float(tl_tr.max())],
            "test_time_range": [float(tl_te.min()), float(tl_te.max())],
        },
        "causal_v2": {
            "train_windows": int(len(yc_tr)), "test_windows": int(len(yc_te)),
            "train_phantom": phantoms(Xc_tr, feature_names),
            "test_phantom": phantoms(Xc_te, feature_names),
            "test_class_dist": dist(yc_te),
            "train_test_exact_dup_pct": dup_rate(Xc_tr, Xc_te),
            "train_time_range": [float(tc_tr.min()), float(tc_tr.max())],
            "test_time_range": [float(tc_te.min()), float(tc_te.max())],
        },
        "legacy_test_windows_removed_vs_causal_pct":
            round(100.0 * (len(yl_te) - len(yc_te)) / len(yl_te), 2),
        "temporal_overlap_note": "causal uses replay-clock pcap timestamps; "
            "legacy uses original epoch window_start — ranges reported "
            "per convention, overlap assessed within each convention",
    }


def main() -> int:
    from src.evaluation.datasets import load_flow_dataset
    from src.evaluation.models import fit_predict
    import pandas as pd

    t_all = time.time()
    ds = load_flow_dataset("mirai")
    names = ds.feature_names
    # legacy window_start times for block bootstrap
    df_te = pd.read_csv(CODE / "data/mirai/test-flow.csv", low_memory=False)
    df_te = df_te[pd.to_numeric(df_te["attack_flag"], errors="coerce")
                  .notna()]
    tl_te = pd.to_numeric(df_te["window_start"]).to_numpy(float)
    df_tr = pd.read_csv(CODE / "data/mirai/training-flow.csv",
                        low_memory=False)
    tl_tr = pd.to_numeric(df_tr["window_start"]).to_numpy(float)

    Xc_tr, yc_tr, tc_tr = extract_causal("training", names)
    Xc_te, yc_te, tc_te = extract_causal("test", names)
    print(f"[causal] train {Xc_tr.shape}, test {Xc_te.shape}")

    aud = audit(ds.X_train, ds.y_train, tl_tr, ds.X_test, ds.y_test, tl_te,
                Xc_tr, yc_tr, tc_tr, Xc_te, yc_te, tc_te, names)
    (REV / "processed").mkdir(exist_ok=True)
    (REV / "processed/causal_window_audit.json").write_text(
        json.dumps(aud, indent=1))
    print(json.dumps({k: v for k, v in aud.items() if k != "temporal_overlap_note"},
                     indent=1)[:800])

    sets = {"L": (ds.X_train, ds.y_train, ds.X_test, ds.y_test, tl_te),
            "C": (Xc_tr, yc_tr, Xc_te, yc_te, tc_te)}
    rows = []
    (REV / "raw_runs/causal_ablation").mkdir(parents=True, exist_ok=True)
    for tr_key in ("L", "C"):
        for te_key in ("L", "C"):
            proto = f"{tr_key}-{te_key}"
            Xtr, ytr = sets[tr_key][0], sets[tr_key][1]
            Xte, yte, tste = sets[te_key][2], sets[te_key][3], sets[te_key][4]
            for m in MODELS:
                t0 = time.time()
                out = fit_predict(m, Xtr, ytr, Xte, seed=SEED)
                yp = out["y_pred"]
                bi = binary_view(yte, yp, out["scores"])
                mc = multiclass_view(yte, yp)
                lo, hi, nblocks, fpr_lo, fpr_hi = block_bootstrap_ci(
                    np.asarray(yte, str), np.asarray(yp, str), tste)
                rec = {
                    "protocol": proto, "model": m, "seed": SEED,
                    "n_train": int(len(ytr)), "n_test": int(len(yte)),
                    "bin_f1_pct": bi["f1_pct"],
                    "bin_f1_ci95": [lo, hi],
                    "bin_fpr_ci95": [fpr_lo, fpr_hi],
                    "n_time_blocks": nblocks,
                    "bin_precision_pct": bi["precision_pct"],
                    "bin_recall_pct": bi["recall_tpr_pct"],
                    "bin_fpr_pct": bi["fpr_pct"], "bin_fnr_pct": bi["fnr_pct"],
                    "auroc": bi.get("auroc"), "auprc": bi.get("auprc"),
                    "macro_f1_pct": mc["macro_f1_pct"],
                    "n_supported_classes": mc["n_labels"],
                    "confusion_labels": mc["confusion_labels"],
                    "confusion_matrix": mc["confusion_matrix"],
                    "block_def": "1-s time blocks on window_start",
                    "n_boot": N_BOOT,
                    "wall_sec": time.time() - t0,
                    "source_checksum": hashlib.sha256(
                        (CODE / "src/streaming/pipeline.py")
                        .read_bytes()).hexdigest()[:16],
                }
                (REV / f"raw_runs/causal_ablation/{proto}-{m}.json"
                 ).write_text(json.dumps(rec, indent=1))
                rows.append({k: rec[k] for k in
                             ("protocol", "model", "n_train", "n_test",
                              "bin_f1_pct", "bin_fpr_pct", "bin_fnr_pct",
                              "macro_f1_pct", "n_supported_classes")}
                            | {"bin_f1_lo": lo, "bin_f1_hi": hi,
                               "bin_fpr_lo": fpr_lo, "bin_fpr_hi": fpr_hi,
                               "n_time_blocks": nblocks})
                print(f"[abl] {proto} {m:20s} bF1={bi['f1_pct']:6.2f} "
                      f"[{lo:.2f},{hi:.2f}] FPR={bi['fpr_pct']:5.2f}",
                      flush=True)
    pd.DataFrame(rows).to_csv(REV / "processed/causal_ablation.csv",
                              index=False)
    print(f"[abl] done in {(time.time()-t_all)/60:.1f} min")
    return 0


if __name__ == "__main__":
    sys.exit(main())
