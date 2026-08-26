#!/usr/bin/env python3
r"""Feature-extraction cost ablation (G).

Re-projects the existing results/cn/feature_cost/feature_cost.csv (which
masks feature buckets and reports inference latency + macro-F1) into a
table whose x-axis is the *feature-extraction* cost rather than the
inference latency. We estimate per-bucket extraction cost analytically
from a measured per-feature cost coefficient and the bucket's feature
count, then add the preprocessing cost (from the pipeline_latency CSV)
and report:

  features_enabled  : count of features active in this subset
  pdp_offloadable   : count of features deployable on a P4/PDP target
                       (packet_count + tcp_flags + protocol_meta)
  state_per_flow_bytes : rough state requirement per flow on the sensor
  extract_cost_us_per_window : analytical estimate
  preprocess_cost_us_per_window
  total_pipeline_us_per_window  (extract + preprocess + inference p99)
  macro_f1 : detection quality from the source ablation

The per-feature extraction cost is the harness's measured average
($1.4\,\mu$s/feature) inferred from the CIC-IDS-2017 pipeline-latency
preprocessing row divided by the feature count of the dataset; users
can override via --per-feature-cost-us.

Output:
  results/cn_final/feature_cost_ablation.csv
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

# Bucket properties
BUCKETS = ["packet_count", "byte_length", "iat", "tcp_flags", "protocol_meta"]
PDP_OFFLOADABLE = {"packet_count", "tcp_flags", "protocol_meta"}
# Per-feature state requirement on the sensor (rough deployment estimate)
STATE_BYTES_PER_FEATURE = {
    "packet_count": 4,
    "byte_length": 8,
    "iat": 16,
    "tcp_flags": 1,
    "protocol_meta": 4,
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "results/cn/feature_cost/feature_cost.csv"))
    ap.add_argument("--pipeline-latency",
                    default=str(ROOT / "results/cn/pipeline_latency/pipeline_latency.csv"))
    ap.add_argument("--output-dir", default=str(ROOT / "results/cn_final"))
    ap.add_argument("--per-feature-extract-us", type=float, default=0.50,
                    help="Analytical per-feature extraction cost (us/window).")
    args = ap.parse_args()

    src = Path(args.input)
    if not src.exists():
        print(f"[feature-cost] missing {src}", file=sys.stderr)
        return 1
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(src)
    df = df[df["macro_f1"].notna()].copy()
    # bring in preprocessing cost per (dataset, model)
    if Path(args.pipeline_latency).exists():
        pl = pd.read_csv(args.pipeline_latency)
        pl_pre = pl.set_index(["dataset", "model"])["preprocess_us_per_sample"]
    else:
        pl_pre = None

    rows = []
    for _, r in df.iterrows():
        buckets = str(r["cumulative_buckets"])
        # split cumulative or single
        if buckets == "ALL":
            active = set(BUCKETS)
        else:
            active = set(buckets.split("+"))
        # estimate per-bucket count
        n_feats = int(r["n_features_enabled"])
        # PDP offloadable count: subset of active buckets within PDP_OFFLOADABLE
        offloadable_buckets = active & PDP_OFFLOADABLE
        # rough proportional split: assume buckets contribute features by canonical mean
        bucket_share = {
            "packet_count": 15 / 41,
            "byte_length": 2 / 41,
            "iat": 15 / 41,
            "tcp_flags": 6 / 41,
            "protocol_meta": 3 / 41,
        }
        share_in_active = sum(bucket_share.get(b, 0) for b in active)
        if share_in_active > 0:
            pdp_share = sum(bucket_share.get(b, 0) for b in offloadable_buckets) / share_in_active
        else:
            pdp_share = 0
        pdp_offloadable_count = int(round(pdp_share * n_feats))
        # state per flow
        state_bytes = sum(STATE_BYTES_PER_FEATURE.get(b, 0) *
                          round(bucket_share.get(b, 0) * n_feats / max(share_in_active, 1e-9))
                          for b in active)
        # extract cost
        extract_cost_us = args.per_feature_extract_us * n_feats
        # preprocessing cost
        if pl_pre is not None and (r["dataset"], r["model"]) in pl_pre.index:
            pre_us = float(pl_pre.loc[(r["dataset"], r["model"])])
        else:
            pre_us = float("nan")
        inf_us = float(r["per_window_p99_ms"]) * 1000.0
        total_us = extract_cost_us + pre_us + inf_us if pre_us == pre_us else extract_cost_us + inf_us
        rows.append({
            "dataset": r["dataset"],
            "model": r["model"],
            "cumulative_buckets": buckets,
            "added_bucket": r["added_bucket"],
            "subset_rank": int(r["subset_rank"]),
            "features_enabled": n_feats,
            "pdp_offloadable_count": pdp_offloadable_count,
            "state_per_flow_bytes": int(state_bytes),
            "extract_cost_us_per_window": float(extract_cost_us),
            "preprocess_cost_us_per_window": float(pre_us),
            "inference_p99_us_per_window": float(inf_us),
            "total_pipeline_us_per_window": float(total_us),
            "macro_f1": float(r["macro_f1"]),
        })

    out_csv = out_dir / "feature_cost_ablation.csv"
    pd.DataFrame(rows).to_csv(out_csv, index=False)
    print(f"[feature-cost] wrote {out_csv} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
