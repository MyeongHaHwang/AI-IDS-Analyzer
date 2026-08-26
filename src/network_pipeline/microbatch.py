"""Micro-batch trade-off: throughput / tail-latency vs batch size.

The framework's default streaming path predicts on individual windows
(batch=1). Real NIDS deployments often accumulate a small batch to
amortise model overhead, at the cost of an additional batch-accumulation
delay. This module sweeps batch_size and reports the achieved throughput
and tail latency for each (dataset, model, batch) cell.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, List

import numpy as np


def sweep_one(dataset: str, model_name: str, batch_sizes: List[int],
              max_train: int = 12000, max_test: int = 8000,
              n_repeats: int = 1024, seed: int = 42) -> List[Dict]:
    from src.evaluation.datasets import load_flow_dataset
    from src.evaluation.models import fit_predict
    ds = load_flow_dataset(dataset, max_train=max_train, max_test=max_test, seed=seed)
    out = fit_predict(model_name, ds.X_train, ds.y_train, ds.X_test, seed=seed)
    model = out["model"]
    rng = np.random.default_rng(seed)
    n_test = len(ds.X_test)

    rows: List[Dict] = []
    for B in batch_sizes:
        sample_n = min(n_repeats, n_test) // max(B, 1) * max(B, 1)
        if sample_n == 0:
            continue
        idx = rng.choice(n_test, size=sample_n, replace=False)
        samples = ds.X_test[idx]
        per_window_latencies = []
        t_start = time.perf_counter()
        for i in range(0, sample_n, B):
            x = samples[i:i + B]
            t0 = time.perf_counter()
            _ = model.predict(x)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            for _ in range(len(x)):
                per_window_latencies.append(elapsed_ms / max(len(x), 1))
        t_end = time.perf_counter()
        wall = t_end - t_start
        arr = np.asarray(per_window_latencies, dtype=np.float64)
        rows.append({
            "dataset": dataset,
            "model": model_name,
            "batch_size": int(B),
            "windows_processed": int(sample_n),
            "wall_sec": float(wall),
            "throughput_wps": float(sample_n / wall) if wall > 0 else float("inf"),
            "per_window_p50_ms": float(np.percentile(arr, 50)),
            "per_window_p95_ms": float(np.percentile(arr, 95)),
            "per_window_p99_ms": float(np.percentile(arr, 99)),
            "per_window_mean_ms": float(arr.mean()),
        })
    return rows


def run(datasets: List[str], models: List[str], batch_sizes: List[int],
        output_dir: Path = Path("results/cn/microbatch"),
        max_train: int = 12000, max_test: int = 8000,
        n_repeats: int = 1024, seed: int = 42) -> List[Dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    rows: List[Dict] = []
    for ds in datasets:
        for m in models:
            try:
                r = sweep_one(ds, m, batch_sizes, max_train=max_train,
                               max_test=max_test, n_repeats=n_repeats, seed=seed)
            except Exception as exc:
                rows.append({"dataset": ds, "model": m, "error": str(exc)})
                continue
            rows.extend(r)
            for row in r:
                print(f"[microbatch] {ds:<12s} | {m:>18s} B={row['batch_size']:>4d} "
                      f"tput={row['throughput_wps']:>9.1f}wps "
                      f"p99={row['per_window_p99_ms']:.3f}ms")
    if rows:
        import pandas as pd
        pd.DataFrame(rows).to_csv(output_dir / "microbatch.csv", index=False)
    return rows
