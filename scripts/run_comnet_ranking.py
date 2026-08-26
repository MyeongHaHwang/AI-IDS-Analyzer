#!/usr/bin/env python3
"""Cross-dataset ranking with eligibility rules (Phase F.3).

A model enters the Friedman test only if the SAME implementation was
evaluated on EVERY included dataset through the canonical framework
path with the same metric definition (manifest status == canonical).
svm_rbf / linear_svc are distinct and both fail eligibility (neither
covers all datasets canonically). CNN/RNN/LSTM cells are standalone
(capped backfill) and excluded. anomaly_transformer_modified is an
extension case study and excluded.

Outputs results/comnet/ranking/{ranking.json, ranks.csv,
nemenyi_full.csv}: Friedman statistic + p, average ranks, compact
significant-group summary (main paper), full pairwise Nemenyi matrix
(supplementary only).
"""
from __future__ import annotations

import json
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parents[1]
OUT = CODE / "results" / "comnet" / "ranking"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    cells = pd.read_csv(CODE / "results/comnet/detection_quality/cells.csv")
    canon = cells[cells.status == "canonical"]
    mat = canon.pivot_table(index="dataset", columns="model_id",
                            values="macro_f1_pct")
    eligible = [c for c in mat.columns if mat[c].notna().all()]
    dropped = sorted(set(mat.columns) - set(eligible))
    M = mat[eligible].dropna()
    k, n = len(eligible), len(M)

    ranks = M.rank(axis=1, ascending=False)
    avg_rank = ranks.mean().sort_values()

    from scipy.stats import friedmanchisquare
    stat, pval = friedmanchisquare(*[M[c].to_numpy() for c in eligible])

    q_alpha = {2: 1.960, 3: 2.344, 4: 2.569, 5: 2.728, 6: 2.850, 7: 2.949,
               8: 3.031, 9: 3.102, 10: 3.164}[min(k, 10)]
    cd = q_alpha * np.sqrt(k * (k + 1) / (6.0 * n))

    pairs = []
    for a, b in combinations(eligible, 2):
        diff = abs(avg_rank[a] - avg_rank[b])
        pairs.append({"model_a": a, "model_b": b,
                      "rank_diff": float(diff),
                      "significant_nemenyi_0.05": bool(diff > cd)})

    # Compact significant groups: models within CD of the best
    best = avg_rank.index[0]
    top_group = [m for m in avg_rank.index
                 if avg_rank[m] - avg_rank[best] <= cd]

    out = {
        "metric": "support-masked macro-F1 (pct)",
        "eligible_models": eligible,
        "excluded_models_with_reason": {
            **{m: "not canonical on every dataset" for m in dropped},
            "cnn/rnn/lstm": "standalone capped backfill (fairness policy)",
            "svm_rbf/linear_svc": "neither covers all datasets canonically",
            "anomaly_transformer_modified": "extension case study",
        },
        "datasets": M.index.tolist(),
        "n_datasets": n, "n_models": k,
        "friedman_chi2": float(stat), "friedman_p": float(pval),
        "average_ranks": {m: float(avg_rank[m]) for m in avg_rank.index},
        "nemenyi_critical_difference_0.05": float(cd),
        "top_group_within_cd_of_best": top_group,
    }
    (OUT / "ranking.json").write_text(json.dumps(out, indent=1))
    ranks.to_csv(OUT / "ranks.csv")
    pd.DataFrame(pairs).to_csv(OUT / "nemenyi_full.csv", index=False)
    print(json.dumps(out, indent=1)[:1500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
