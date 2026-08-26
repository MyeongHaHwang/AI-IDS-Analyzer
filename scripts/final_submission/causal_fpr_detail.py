#!/usr/bin/env python3
"""Derive exact false-positive accounting for the causal-ablation cells
from the recorded per-run confusion matrices (no rerun, no new data).

For every (protocol, model) cell:
  fp_count, n_benign  -- read off the stored confusion matrix
                         (benign row: FP = row sum minus diagonal)
  fpr_pct             -- fp_count / n_benign * 100 (must equal the
                         recorded bin_fpr_pct; validated here)
  fpr_exact_upper95_pct
      one-sided 95% exact (Clopper-Pearson) upper bound
      = (1 - alpha^(1/n)) * 100 for fp_count == 0, else the standard
        Beta-quantile upper bound. This is an INDEPENDENCE-BASED
        SENSITIVITY BOUND, not a dependence-aware interval: overlapping
        1-s windows within a 10-s trace are temporally correlated, so
        the effective sample size is smaller than n_benign and the
        bound is optimistic. It is reported separately from the
        time-block bootstrap CI, which is retained for nonzero-FP cells
        and which degenerates to [0,0] whenever every observed block
        contains zero false positives (a resample of all-zero blocks is
        always zero -- the percentile interval carries no information
        at zero).

Output: results/cn_revision/processed/causal_fpr_detail.csv
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
from scipy import stats

CODE = Path(__file__).resolve().parents[2]
RAW = CODE / "results/cn_revision/raw_runs/causal_ablation"
OUT = CODE / "results/cn_revision/processed/causal_fpr_detail.csv"

ALPHA = 0.05  # one-sided 95%


def exact_upper95_pct(fp: int, n: int) -> float:
    """One-sided 95% Clopper-Pearson upper bound on the FP rate, %."""
    if n <= 0:
        raise ValueError("empty benign population")
    if fp >= n:
        return 100.0
    return float(stats.beta.ppf(1.0 - ALPHA, fp + 1, n - fp) * 100.0)


def main() -> int:
    rows = []
    for f in sorted(RAW.glob("*.json")):
        d = json.loads(f.read_text())
        labels = d["confusion_labels"]
        cm = d["confusion_matrix"]
        bi = labels.index("benign")
        n_benign = int(sum(cm[bi]))
        fp = int(n_benign - cm[bi][bi])
        fpr_pct = 100.0 * fp / n_benign
        rec = d["bin_fpr_pct"]
        if abs(fpr_pct - rec) > 1e-9:
            raise SystemExit(
                f"{f.name}: confusion-matrix FPR {fpr_pct} != recorded {rec}")
        lo, hi = d["bin_fpr_ci95"]
        rows.append({
            "protocol": d["protocol"], "model": d["model"],
            "seed": d["seed"], "n_test": d["n_test"],
            "n_benign": n_benign, "fp_count": fp,
            "fpr_pct": fpr_pct,
            "block_bootstrap_lo_pct": lo, "block_bootstrap_hi_pct": hi,
            "block_bootstrap_degenerate": bool(fp == 0),
            "fpr_exact_upper95_pct": exact_upper95_pct(fp, n_benign),
            "n_time_blocks": d["n_time_blocks"],
            "source_run": f.name,
        })
    df = pd.DataFrame(rows).sort_values(["protocol", "model"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    print(f"[fpr-detail] {len(df)} cells -> {OUT}")
    print(df[["protocol", "model", "fp_count", "n_benign",
              "fpr_exact_upper95_pct"]].to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
