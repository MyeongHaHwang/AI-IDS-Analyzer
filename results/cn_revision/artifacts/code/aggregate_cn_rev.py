#!/usr/bin/env python3
"""Aggregate revision-2 open-loop cells; enforce cross-model schedule
identity; flag producer-limited cells.

Outputs: results/cn_revision/processed/openloop_runs.csv
         results/cn_revision/processed/openloop_aggregate.csv
         results/cn_revision/validation/schedule_hash_check.json
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parents[1]
REV = CODE / "results" / "cn_revision"
OUT = REV / "raw_runs" / "openloop"


def flatten(d, fname):
    r = {k: d.get(k) for k in
         ("experiment_id", "dataset", "model", "mode", "seed", "repeat",
          "queue_capacity", "schedule_hash", "scheduled",
          "enqueue_attempted", "admitted", "dropped", "completed_by_end",
          "in_service_at_end", "residual_at_end", "completed_during_drain",
          "residual_after_drain", "admission_ratio",
          "completion_by_end_ratio", "final_completion_ratio", "drop_ratio",
          "target_rate_wps", "achieved_attempt_rate_wps",
          "producer_rate_ok", "setup_sec", "alerts", "status")}
    r["accel"] = (d.get("schedule_meta") or {}).get("accel")
    r["n_events"] = (d.get("schedule_meta") or {}).get("n_events")
    b = d.get("batch", {})
    r.update({"batch_size": b.get("size_trigger"),
              "batch_timeout_ms": b.get("timeout_ms"),
              "eff_batch_mean": b.get("eff_batch_mean"),
              "eff_batch_p50": b.get("eff_batch_p50"),
              "partial_batch_pct": b.get("partial_batch_pct"),
              "n_batches": b.get("n_batches")})
    for k, v in (d.get("e2e_ms_completed_by_end") or {}).items():
        r[f"e2e_{k}_ms"] = v
    for k, v in (d.get("producer_lateness_ms") or {}).items():
        r[f"late_{k}"] = v
    for k, v in (d.get("deadline_miss_among_admitted") or {}).items():
        r[f"missA_{k}"] = v
    for k, v in (d.get("deadline_miss_among_offered") or {}).items():
        r[f"missO_{k}"] = v
    env = d.get("environment") or {}
    r["loadavg_1m"] = (env.get("loadavg_1_5_15") or [None])[0]
    r["file"] = fname
    return r


def main() -> int:
    rows = []
    for f in sorted(OUT.glob("*.json")):
        try:
            rows.append(flatten(json.loads(f.read_text()), f.name))
        except Exception as exc:
            print("skip", f.name, exc)
    if not rows:
        print("no cells")
        return 1
    df = pd.DataFrame(rows)
    (REV / "processed").mkdir(exist_ok=True)
    df.to_csv(REV / "processed/openloop_runs.csv", index=False)

    # schedule-hash identity across models within a comparable cell
    hash_groups = defaultdict(set)
    for _, r in df.iterrows():
        key = (r["dataset"], r["mode"], r.get("target_rate_wps"),
               r.get("accel"), r.get("n_events"))
        hash_groups[str(key)].add(r["schedule_hash"])
    bad = {k: sorted(v) for k, v in hash_groups.items() if len(v) > 1}
    (REV / "validation").mkdir(exist_ok=True)
    (REV / "validation/schedule_hash_check.json").write_text(json.dumps(
        {"groups": {k: sorted(v) for k, v in hash_groups.items()},
         "violations": bad}, indent=1))
    print(f"[hash] {len(hash_groups)} schedule groups, "
          f"{len(bad)} violations")

    keys = ["dataset", "model", "mode", "target_rate_wps", "accel",
            "queue_capacity", "batch_size", "batch_timeout_ms"]
    for k in keys:
        if df[k].dtype == object:
            df[k] = df[k].fillna("-")
        else:
            df[k] = df[k].fillna(-1)
    metrics = [c for c in df.columns if c.startswith(("admission_",
               "completion_", "final_", "drop_", "achieved_", "e2e_",
               "late_", "missA_", "missO_", "eff_batch", "partial_",
               "alerts", "loadavg"))]
    aggs = []
    for key, g in df.groupby(keys, dropna=False):
        rec = dict(zip(keys, key))
        rec["n_repeats"] = len(g)
        rec["producer_ok_all"] = bool(g["producer_rate_ok"].all())
        for m in metrics:
            v = pd.to_numeric(g[m], errors="coerce").dropna()
            if v.empty:
                continue
            rec[f"{m}_mean"] = float(v.mean())
            if len(v) > 1:
                rec[f"{m}_ci95"] = float(1.96 * v.std(ddof=1) /
                                         np.sqrt(len(v)))
        aggs.append(rec)
    pd.DataFrame(aggs).to_csv(REV / "processed/openloop_aggregate.csv",
                              index=False)
    print(f"[agg2] {len(df)} runs -> {len(aggs)} cells; "
          f"producer-limited runs: "
          f"{int((~df['producer_rate_ok'].astype(bool)).sum())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
