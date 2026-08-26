"""Streaming throughput / sustained-rate stress test.

We replay the trained model row by row at a target rate and measure:
* sustained throughput (windows/sec actually processed),
* queue backlog (number of queued windows at the end of the run),
* drop ratio (windows that exceed a per-window latency budget),
* p50/p95/p99 latency.

The replay is single-threaded. Multi-worker queue is left to future work
because Python's GIL makes the comparison unfair without rewriting in C.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

CODE_DIR = Path(__file__).resolve().parents[2]


def _budget_lookup(model_name: str) -> float:
    """Default per-window latency budget (ms) for SLO calculations."""
    return 1.0  # 1 ms per window is the canonical NIDS data-plane budget


def stress_one(dataset: str, model_name: str, target_rate_wps: float,
               max_train: int = 12000, max_test: int = 8000,
               duration_sec: float = 8.0, seed: int = 42,
               budget_ms: Optional[float] = None) -> Dict:
    from src.evaluation.datasets import load_flow_dataset
    from src.evaluation.models import fit_predict
    ds = load_flow_dataset(dataset, max_train=max_train, max_test=max_test, seed=seed)
    out = fit_predict(model_name, ds.X_train, ds.y_train, ds.X_test, seed=seed)
    model = out["model"]
    classes = out["classes"]

    rng = np.random.default_rng(seed)
    # Cycle through the test set as the synthetic flow stream.
    period = 1.0 / target_rate_wps if target_rate_wps > 0 else 0.0
    if budget_ms is None:
        budget_ms = _budget_lookup(model_name)
    budget_sec = budget_ms / 1000.0

    start = time.perf_counter()
    deadline = start + duration_sec
    latencies = []
    arrived = 0
    served = 0
    dropped = 0
    backlog = 0
    next_arrival = start
    i = 0
    n_test = len(ds.X_test)

    while time.perf_counter() < deadline:
        now = time.perf_counter()
        if now >= next_arrival:
            arrived += 1
            backlog += 1
            next_arrival += period
        # Service one window if any backlog.
        if backlog > 0:
            x = ds.X_test[i % n_test:i % n_test + 1]
            i += 1
            t0 = time.perf_counter()
            if model_name == "xgboost":
                _ = model.predict(x)
            else:
                _ = model.predict(x)
            t1 = time.perf_counter()
            elapsed = t1 - t0
            latencies.append(elapsed * 1000.0)
            backlog -= 1
            served += 1
            if elapsed > budget_sec:
                dropped += 1
        else:
            # No backlog: sleep a tiny moment to avoid busy loop.
            time.sleep(min(period / 2.0, 0.0005) if period > 0 else 0.0005)

    end = time.perf_counter()
    real_duration = end - start
    arr = np.asarray(latencies, dtype=np.float64) if latencies else np.array([0.0])
    return {
        "dataset": dataset,
        "model": model_name,
        "target_rate_wps": float(target_rate_wps),
        "duration_sec": float(real_duration),
        "arrived": int(arrived),
        "served": int(served),
        "dropped_over_budget": int(dropped),
        "backlog_remaining": int(backlog),
        "achieved_rate_wps": float(served / real_duration),
        "drop_ratio": float(dropped / max(served, 1)),
        "p50_ms": float(np.percentile(arr, 50)),
        "p95_ms": float(np.percentile(arr, 95)),
        "p99_ms": float(np.percentile(arr, 99)),
        "p999_ms": float(np.percentile(arr, 99.9)) if arr.size > 100 else float("nan"),
        "budget_ms": float(budget_ms),
        "n_train": int(len(ds.X_train)),
    }


def run(datasets: List[str], models: List[str], rates_wps: List[float],
        output_dir: Path = Path("results/cn/streaming_stress"),
        max_train: int = 12000, max_test: int = 8000,
        duration_sec: float = 6.0, seed: int = 42,
        budget_ms: float = 1.0) -> List[Dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    rows: List[Dict] = []
    for ds in datasets:
        for m in models:
            for r in rates_wps:
                try:
                    row = stress_one(ds, m, r, max_train=max_train,
                                       max_test=max_test, duration_sec=duration_sec,
                                       seed=seed, budget_ms=budget_ms)
                except Exception as exc:
                    rows.append({"dataset": ds, "model": m,
                                  "target_rate_wps": r, "error": str(exc)})
                    continue
                rows.append(row)
                print(f"[stress] {ds:<12s} | {m:>18s} rate={r:>6.0f}wps "
                      f"served={row['achieved_rate_wps']:>7.1f}wps "
                      f"p99={row['p99_ms']:.3f}ms drop={row['drop_ratio']:.2%}")
    if rows:
        import pandas as pd
        pd.DataFrame(rows).to_csv(output_dir / "streaming_stress.csv", index=False)
    return rows
