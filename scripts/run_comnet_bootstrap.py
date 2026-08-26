#!/usr/bin/env python3
"""Bootstrap uncertainty for detection metrics (Phase F.1).

2,000 row-level bootstrap resamples per (dataset, model) cell computed
from the SAME per-window prediction artefact as the point estimates
(support-masked multiclass macro-F1 and binary F1/FPR/FNR). Point
estimate and 95% percentile CI come from the same artefact.

Grouping caveat (documented in the paper): except for UNSW-MG24
(capture-grouped by construction) the shipped test partitions carry no
usable session/capture grouping metadata, so rows are resampled i.i.d.;
temporally correlated windows make these intervals optimistic and they
are labelled accordingly.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from scripts.rebuild_detection_quality import DATASETS, ALGOS, load_cell  # noqa: E402
from scripts.build_results_manifest import (FILL_MISSING_CELLS,  # noqa: E402
                                            canonical_model_id)

N_BOOT = 2000
SEED = 20260813
OUT = CODE / "results" / "comnet" / "detection_quality"


def masked_macro_f1(y, p, labels) -> float:
    from sklearn.metrics import f1_score
    return float(f1_score(y, p, labels=labels, average="macro",
                          zero_division=0) * 100)


def main() -> int:
    # Optional cell filter: --only ds:algo[,ds:algo...] recomputes the
    # named cells and merges them into the existing bootstrap_ci.csv
    # (used for targeted post-correction recomputation; identical seed
    # and resample count, so untouched cells stay bit-identical).
    only = None
    if len(sys.argv) > 2 and sys.argv[1] == "--only":
        only = {tuple(x.split(":")) for x in sys.argv[2].split(",")}
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for ds in DATASETS:
        for algo in ALGOS:
            if only is not None and (ds, algo) not in only:
                continue
            cell = load_cell(ds, algo)
            if cell is None:
                continue
            y, p, score, path = cell
            labels = sorted(c for c in np.unique(y) if c != "unknown")
            n = len(y)
            rng = np.random.default_rng(SEED)
            t0 = time.time()
            mf1 = np.empty(N_BOOT)
            bf1 = np.empty(N_BOOT)
            fpr = np.empty(N_BOOT)
            fnr = np.empty(N_BOOT)
            t_attack = (y != "benign")
            p_attack = (p != "benign")
            for b in range(N_BOOT):
                idx = rng.integers(0, n, n)
                yy, pp = y[idx], p[idx]
                lab_b = [l for l in labels if (yy == l).any()]
                mf1[b] = masked_macro_f1(yy, pp, lab_b)
                ta, pa = t_attack[idx], p_attack[idx]
                tp = int((ta & pa).sum()); tn = int((~ta & ~pa).sum())
                fp = int((~ta & pa).sum()); fn = int((ta & ~pa).sum())
                prec = tp / max(tp + fp, 1); rec = tp / max(tp + fn, 1)
                bf1[b] = 200 * prec * rec / max(prec + rec, 1e-12)
                fpr[b] = 100 * fp / max(fp + tn, 1)
                fnr[b] = 100 * fn / max(fn + tp, 1)
            point_mf1 = masked_macro_f1(y, p, labels)
            mid = canonical_model_id(ds, algo)
            rows.append({
                "dataset": ds, "model_id": mid,
                "status": ("standalone" if (ds, algo) in FILL_MISSING_CELLS
                           else "canonical"),
                "n_rows": n, "n_boot": N_BOOT, "seed": SEED,
                "grouping": ("capture-grouped source; rows i.i.d. resampled"
                             if ds == "unsw-mg24" else
                             "i.i.d. rows (no grouping metadata; optimistic)"),
                "macro_f1_point_pct": point_mf1,
                "macro_f1_boot_mean_pct": float(mf1.mean()),
                "macro_f1_ci95_lo_pct": float(np.percentile(mf1, 2.5)),
                "macro_f1_ci95_hi_pct": float(np.percentile(mf1, 97.5)),
                "bin_f1_boot_mean_pct": float(bf1.mean()),
                "bin_f1_ci95_lo_pct": float(np.percentile(bf1, 2.5)),
                "bin_f1_ci95_hi_pct": float(np.percentile(bf1, 97.5)),
                "bin_fpr_boot_mean_pct": float(fpr.mean()),
                "bin_fpr_ci95_lo_pct": float(np.percentile(fpr, 2.5)),
                "bin_fpr_ci95_hi_pct": float(np.percentile(fpr, 97.5)),
                "bin_fnr_boot_mean_pct": float(fnr.mean()),
                "bin_fnr_ci95_lo_pct": float(np.percentile(fnr, 2.5)),
                "bin_fnr_ci95_hi_pct": float(np.percentile(fnr, 97.5)),
                "raw_artefact": str(path.relative_to(CODE)),
                "wall_sec": time.time() - t0,
            })
            print(f"[boot] {ds:12s} {mid:26s} mF1 {point_mf1:6.2f} "
                  f"[{rows[-1]['macro_f1_ci95_lo_pct']:.2f},"
                  f"{rows[-1]['macro_f1_ci95_hi_pct']:.2f}] "
                  f"({rows[-1]['wall_sec']:.0f}s)", flush=True)
    df = pd.DataFrame(rows)
    out_p = OUT / "bootstrap_ci.csv"
    if only is not None and out_p.exists():
        base = pd.read_csv(out_p)
        keep = ~base.set_index(["dataset", "model_id"]).index.isin(
            df.set_index(["dataset", "model_id"]).index)
        df = pd.concat([base[keep.tolist()], df], ignore_index=True)
        df = df.sort_values(["dataset", "model_id"]).reset_index(drop=True)
    df.to_csv(out_p, index=False)
    print(f"[boot] {len(rows)} cells computed -> {out_p} ({len(df)} total)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
