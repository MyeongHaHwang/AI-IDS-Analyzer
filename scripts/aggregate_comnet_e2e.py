#!/usr/bin/env python3
"""Aggregate the per-cell end-to-end streaming JSONs into analysis CSVs.

Input : results/comnet/e2e/*.json  (one file per run)
Output: results/comnet/e2e_runs.csv        every run flattened
        results/comnet/e2e_aggregate.csv   mean / 95% CI across repeats
                                           per (dataset, model, mode, rate,
                                           accel, queue_capacity, batch)

Within-run tail percentiles (p99 etc.) are aggregated as
across-run mean ± CI of the within-run percentile — the two levels are
never mixed (Phase F.4).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parents[1]
E2E = CODE / "results" / "comnet" / "e2e"


def flatten(d: dict, fname: str) -> dict:
    r = {k: d.get(k) for k in
         ("dataset", "model", "mode", "arrival_process",
          "offered_rate_target_wps", "accel", "queue_capacity", "batch_size",
          "workers", "duration_sec", "warmup_sec", "run_wall_sec", "arrived",
          "offered_rate_achieved_wps", "served", "achieved_rate_wps",
          "service_ratio", "alerts", "predictions", "queue_drop_ratio",
          "measured_events", "repeat", "seed", "trace", "parser_mode",
          "peak_rss_bytes", "cpu_percent_mean", "cpu_percent_max",
          "setup_sec")}
    q = d.get("queue", {})
    r.update({f"queue_{k}": v for k, v in q.items()})
    r.update({f"lat_{k}_ms": v for k, v in d.get("latency_ms", {}).items()})
    for k, v in d.get("deadline_miss_ratio", {}).items():
        r[f"miss_{k}"] = v
    env = d.get("environment", {})
    r["loadavg_1m"] = (env.get("loadavg_1_5_15") or [None])[0]
    r["file"] = fname
    return r


def main() -> int:
    rows = []
    for f in sorted(E2E.glob("*.json")):
        try:
            rows.append(flatten(json.loads(f.read_text()), f.name))
        except Exception as exc:
            print(f"[agg] skip {f.name}: {exc}")
    if not rows:
        print("[agg] no cells yet")
        return 1
    df = pd.DataFrame(rows)
    df.to_csv(CODE / "results/comnet/e2e_runs.csv", index=False)

    keys = ["dataset", "model", "mode", "offered_rate_target_wps", "accel",
            "queue_capacity", "batch_size", "trace"]
    df[keys] = df[keys].fillna("-")
    metrics = ["offered_rate_achieved_wps", "achieved_rate_wps",
               "service_ratio", "queue_drop_ratio", "lat_e2e_p50_ms",
               "lat_e2e_p95_ms", "lat_e2e_p99_ms", "lat_e2e_p999_ms",
               "lat_queue_wait_p99_ms", "lat_infer_p50_ms", "lat_infer_p99_ms",
               "lat_feature_p50_ms", "miss_1ms", "miss_5ms", "miss_10ms",
               "miss_50ms", "miss_100ms", "queue_max_backlog",
               "queue_mean_backlog", "queue_residual_backlog",
               "measured_events", "peak_rss_bytes", "cpu_percent_mean"]
    agg_rows = []
    for key, g in df.groupby(keys, dropna=False):
        rec = dict(zip(keys, key))
        rec["n_repeats"] = len(g)
        for m in metrics:
            v = pd.to_numeric(g[m], errors="coerce").dropna().to_numpy(float)
            if v.size == 0:
                continue
            rec[f"{m}_mean"] = float(v.mean())
            if v.size > 1:
                se = v.std(ddof=1) / np.sqrt(v.size)
                rec[f"{m}_ci95"] = float(1.96 * se)
        agg_rows.append(rec)
    out = pd.DataFrame(agg_rows)
    out.to_csv(CODE / "results/comnet/e2e_aggregate.csv", index=False)
    print(f"[agg] {len(df)} runs -> {len(out)} cells "
          f"(results/comnet/e2e_aggregate.csv)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
