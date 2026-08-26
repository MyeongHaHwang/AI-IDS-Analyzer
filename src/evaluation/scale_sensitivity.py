"""Dataset scale sensitivity (B1).

We re-train each model on progressively larger training subsets and
measure the macro-F1, training time, and rank ordering across models.
The Spearman rank correlation between cap sizes is the headline metric:
if the rank ordering is preserved, the bucket subsampling does not
change which algorithm the manuscript should recommend.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from scipy import stats

from src.evaluation.datasets import load_flow_dataset
from src.evaluation.models import fit_predict
from src.metrics.security_metrics import summarize


def evaluate_scale(dataset_name: str, models: List[str],
                   caps: List[int], seed: int = 42,
                   max_test: Optional[int] = None) -> List[Dict]:
    rows = []
    for cap in caps:
        ds = load_flow_dataset(dataset_name, max_train=cap, max_test=max_test, seed=seed)
        for m in models:
            t0 = time.perf_counter()
            try:
                out = fit_predict(m, ds.X_train, ds.y_train, ds.X_test, seed=seed)
            except Exception as exc:
                rows.append({"dataset": dataset_name, "model": m, "cap": cap,
                             "error": str(exc)})
                continue
            elapsed = time.perf_counter() - t0
            summ = summarize(ds.y_test, out["y_pred"], scores=out["scores"])
            summ["dataset"] = dataset_name
            summ["model"] = m
            summ["cap"] = int(cap)
            summ["actual_n_train"] = int(len(ds.X_train))
            summ["wallclock_train_test_sec"] = float(elapsed)
            rows.append(summ)
            print(f"[scale] {dataset_name} cap={cap:>6d} | {m:>20s} "
                  f"macroF1={summ.get('macro_f1', float('nan')):.3f} "
                  f"binF1={summ.get('binary_f1', float('nan')):.3f}")
    return rows


def rank_correlation(rows: List[Dict]) -> Dict:
    df = pd.DataFrame([r for r in rows if "error" not in r])
    if df.empty:
        return {}
    pivot = df.pivot_table(index="model", columns="cap", values="macro_f1")
    if pivot.shape[1] < 2:
        return {}
    caps = sorted(pivot.columns)
    rho_pairs = {}
    for i in range(len(caps) - 1):
        a, b = caps[i], caps[i + 1]
        ranks_a = pivot[a].rank(ascending=False)
        ranks_b = pivot[b].rank(ascending=False)
        rho, p = stats.spearmanr(ranks_a, ranks_b)
        rho_pairs[f"{a}_vs_{b}"] = {"rho": float(rho), "p": float(p)}
    return rho_pairs


def run(datasets: List[str], models: List[str], caps: List[int],
        output_dir: Path = Path("results/cns/scale_sensitivity"),
        seed: int = 42, max_test: Optional[int] = None) -> Dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    all_rows: List[Dict] = []
    rank_summary: Dict[str, Dict] = {}
    for ds in datasets:
        try:
            rows = evaluate_scale(ds, models, caps, seed=seed, max_test=max_test)
        except FileNotFoundError as exc:
            print(f"[scale] skip {ds}: {exc}")
            continue
        all_rows.extend(rows)
        rank_summary[ds] = rank_correlation(rows)
    if all_rows:
        pd.DataFrame(all_rows).to_csv(output_dir / "scale-sensitivity.csv", index=False)
    return {"rows": all_rows, "rank_correlation": rank_summary}
