#!/usr/bin/env python3
"""Microbatch trade-off with batch-accumulation delay (F2).

Reads the existing microbatch sweep at results/cn/microbatch/microbatch.csv
and re-projects each row through the accumulation-delay model:

  accumulation_avg_ms     = 1000 * (B - 1) / (2 * R)
  accumulation_worst_ms   = 1000 * (B - 1) / R
  total_avg_ms            = accumulation_avg_ms + per_window_p99_ms
  total_worst_ms          = accumulation_worst_ms + per_window_p99_ms

For each (dataset, model, batch_size) cell we sweep offered rate R over
{500, 2000, 5000, 10000} windows/s and report:
  - inference-only p99 (already in source CSV)
  - accumulation avg / worst delay
  - total avg / worst-case streaming p99
  - throughput gain over batch=1 on the same row
  - viability at 1/5/10/50/100 ms budgets

Output:
  results/cn_final/microbatch_with_accumulation.csv
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

OFFERED_RATES = [500.0, 2000.0, 5000.0, 10000.0]
BUDGETS_MS = [1.0, 5.0, 10.0, 50.0, 100.0]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "results/cn/microbatch/microbatch.csv"))
    ap.add_argument("--output-dir", default=str(ROOT / "results/cn_final"))
    ap.add_argument("--rates", nargs="*", type=float, default=OFFERED_RATES)
    ap.add_argument("--budgets", nargs="*", type=float, default=BUDGETS_MS)
    args = ap.parse_args()

    src = Path(args.input)
    if not src.exists():
        print(f"[microbatch-accumulation] missing {src}", file=sys.stderr)
        return 1
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(src)
    df = df[df["model"].notna() & df.get("batch_size").notna()].copy()
    df["batch_size"] = df["batch_size"].astype(int)

    # batch=1 baseline per (dataset, model)
    base = (df[df["batch_size"] == 1]
            .set_index(["dataset", "model"])["throughput_wps"]
            .rename("throughput_wps_at_b1"))
    df = df.join(base, on=["dataset", "model"])

    rows = []
    for _, r in df.iterrows():
        B = int(r["batch_size"])
        inf_p99 = float(r["per_window_p99_ms"])
        inf_p50 = float(r["per_window_p50_ms"])
        thr = float(r["throughput_wps"])
        thr_b1 = float(r["throughput_wps_at_b1"]) if not pd.isna(r["throughput_wps_at_b1"]) else float("nan")
        gain = (thr / thr_b1) if thr_b1 and thr_b1 > 0 else float("nan")
        for R in args.rates:
            if R <= 0:
                continue
            acc_avg_ms = 1000.0 * (B - 1) / (2.0 * R) if B > 1 else 0.0
            acc_worst_ms = 1000.0 * (B - 1) / R if B > 1 else 0.0
            total_avg_ms = acc_avg_ms + inf_p50
            total_worst_ms = acc_worst_ms + inf_p99
            row = {
                "dataset": r["dataset"],
                "model": r["model"],
                "batch_size": B,
                "offered_rate_wps": R,
                "inference_p50_ms": inf_p50,
                "inference_p99_ms": inf_p99,
                "accumulation_avg_ms": acc_avg_ms,
                "accumulation_worst_ms": acc_worst_ms,
                "total_avg_ms": total_avg_ms,
                "total_worst_ms": total_worst_ms,
                "throughput_wps": thr,
                "throughput_gain_over_b1": gain,
            }
            for b in args.budgets:
                row[f"viable_at_{b}ms"] = bool(total_worst_ms <= b)
            rows.append(row)

    out_csv = out_dir / "microbatch_with_accumulation.csv"
    pd.DataFrame(rows).to_csv(out_csv, index=False)
    print(f"[microbatch-accumulation] wrote {out_csv} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
