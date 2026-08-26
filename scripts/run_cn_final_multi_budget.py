#!/usr/bin/env python3
"""Multi-budget streaming sensitivity (F1).

Re-computes the per-(dataset, model, offered rate) drop ratio and the
implied "viable budget" at five operationally meaningful per-window
latency budgets:

  1 ms  - inline / edge blocking decision
  5 ms  - SDN / NFV near-real-time decision
  10 ms - low-latency alerting
  50 ms - SOC monitoring workflow (relaxed)
  100 ms - batch/SOC monitoring workflow (very relaxed)

Reuses the streaming-stress per-window latency distribution from
src/network_pipeline/throughput_profiler.py but reports, for every cell,
the achieved sustained rate and drop ratio at each budget. Random Forest
should appear viable at 50/100 ms but not at 1/5/10 ms; the gradient-
boosted families should be viable at all budgets.

Output:
  results/cn_final/multi_budget_streaming.csv
"""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def stress_at_budgets(dataset: str, model_name: str, target_rate_wps: float,
                      duration_sec: float, budgets_ms: List[float],
                      max_train: int, max_test: int,
                      seed: int) -> Dict:
    """Single sensor replay; report drop ratio for each budget retroactively."""
    from src.evaluation.datasets import load_flow_dataset
    from src.evaluation.models import fit_predict

    ds = load_flow_dataset(dataset, max_train=max_train, max_test=max_test, seed=seed)
    out = fit_predict(model_name, ds.X_train, ds.y_train, ds.X_test, seed=seed)
    model = out["model"]
    rng = np.random.default_rng(seed)
    n_test = len(ds.X_test)

    arrived = served = dropped_overflow = 0
    backlog: List[float] = []
    latencies_ms: List[float] = []
    inter_arrival = 1.0 / target_rate_wps
    t_start = time.perf_counter()
    next_arrival = t_start
    end = t_start + duration_sec
    drain_budget_sec = max(2.0, duration_sec)  # cap drain phase to avoid hours-long runs
    max_backlog = 5000  # if backlog exceeds this we mark overflow drops and stop accepting
    drain_deadline = end + drain_budget_sec

    while time.perf_counter() < end or (backlog and time.perf_counter() < drain_deadline):
        now = time.perf_counter()
        # generate any arrivals that have come due (only during the arrival window)
        while next_arrival <= now and now < end:
            if len(backlog) < max_backlog:
                backlog.append(next_arrival)
                arrived += 1
            else:
                dropped_overflow += 1
                arrived += 1
            next_arrival += inter_arrival
        if not backlog:
            if now >= end:
                break
            time.sleep(min(0.0005, max(0.0, next_arrival - now)))
            continue
        # serve next
        arr_t = backlog.pop(0)
        idx = rng.integers(0, n_test)
        sample = ds.X_test[idx:idx + 1]
        t0 = time.perf_counter()
        _ = model.predict(sample)
        finish = time.perf_counter()
        served += 1
        latencies_ms.append((finish - arr_t) * 1000.0)
    wall = time.perf_counter() - t_start
    remaining_backlog = len(backlog)

    lat = np.asarray(latencies_ms, dtype=np.float64) if latencies_ms else np.array([])
    out_row = {
        "dataset": dataset,
        "model": model_name,
        "target_rate_wps": float(target_rate_wps),
        "duration_sec": float(wall),
        "arrived": int(arrived),
        "served": int(served),
        "dropped_overflow": int(dropped_overflow),
        "backlog_remaining": int(remaining_backlog),
        "achieved_rate_wps": float(served / wall) if wall > 0 else float("nan"),
        "p50_ms": float(np.percentile(lat, 50)) if lat.size else float("nan"),
        "p95_ms": float(np.percentile(lat, 95)) if lat.size else float("nan"),
        "p99_ms": float(np.percentile(lat, 99)) if lat.size else float("nan"),
        "p999_ms": float(np.percentile(lat, 99.9)) if lat.size else float("nan"),
    }
    # drop ratio at each budget
    if lat.size:
        for b in budgets_ms:
            out_row[f"drop_ratio_at_{b}ms"] = float((lat > b).mean())
    else:
        for b in budgets_ms:
            out_row[f"drop_ratio_at_{b}ms"] = float("nan")
    return out_row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datasets", nargs="*",
                    default=["cicids2017", "ton-iot", "mirai"])
    ap.add_argument("--models", nargs="*",
                    default=["logistic_regression", "decision_tree",
                             "random_forest", "xgboost", "lightgbm",
                             "catboost"])
    ap.add_argument("--rates", nargs="*", type=float,
                    default=[500.0, 2000.0, 10000.0])
    ap.add_argument("--duration", type=float, default=3.0)
    ap.add_argument("--budgets", nargs="*", type=float,
                    default=[1.0, 5.0, 10.0, 50.0, 100.0])
    ap.add_argument("--max-train", type=int, default=8000)
    ap.add_argument("--max-test", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--output-dir", default=str(ROOT / "results/cn_final"))
    args = ap.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows: List[Dict] = []
    for ds in args.datasets:
        for m in args.models:
            for r in args.rates:
                print(f"[multi-budget] {ds:<12s} | {m:>20s} | rate={r:>6.0f} wps")
                try:
                    row = stress_at_budgets(ds, m, r, args.duration, args.budgets,
                                              args.max_train, args.max_test, args.seed)
                except Exception as exc:
                    rows.append({"dataset": ds, "model": m,
                                  "target_rate_wps": r, "error": str(exc)})
                    print(f"  ERROR: {exc}")
                    continue
                rows.append(row)
                viable = ", ".join(f"{b}ms<{row[f'drop_ratio_at_{b}ms']*100:.0f}%"
                                    for b in args.budgets)
                print(f"  achieved={row['achieved_rate_wps']:.0f}wps  "
                      f"p99={row['p99_ms']:.3f}ms  drop@{viable}")
    import csv
    out_csv = out_dir / "multi_budget_streaming.csv"
    if rows:
        keys = sorted({k for r in rows for k in r.keys()})
        with out_csv.open("w") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            for r in rows:
                w.writerow(r)
    print(f"[multi-budget] wrote {out_csv} ({len(rows)} rows)")
    with (out_dir / "multi_budget_streaming.json").open("w") as f:
        json.dump(rows, f, indent=2, default=str)
    return 0


if __name__ == "__main__":
    sys.exit(main())
