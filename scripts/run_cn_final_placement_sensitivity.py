#!/usr/bin/env python3
"""Deployment-placement sensitivity (H2).

Sweeps the per-hop transport overhead for each canonical placement and
re-derives the end-to-end p99 budget per (dataset, model, placement,
overhead) cell. The PDP-prefilter scenario additionally sweeps the
residual fraction (the share of flows that the data-plane prefilter
cannot decide and forwards to the controller-side ML).

Overhead grids:
  SDN controller     : 0.1 / 0.5 / 1.0 / 5.0 ms
  NFV VNF            : 0.5 / 1.0 / 2.0 / 5.0 ms
  Central SOC        : 5.0 / 10.0 / 20.0 / 50.0 ms
  PDP residual share : 10% / 20% / 50% / 80%

Output:
  results/cn_final/placement_sensitivity.csv
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.network_pipeline.placement_model import (
    per_stage_latency_ms, PLACEMENT_DESCRIPTIONS, HOP_LATENCY_MS,
)


def budget_with_overhead(stage_ms, placement, transport_ms, residual_fraction=0.2,
                          pdp_residual_hop_ms=0.5):
    decode = stage_ms["packet_decode_ms"]
    flow = stage_ms["flow_aggregate_ms"]
    pre = stage_ms["preprocess_ms"]
    inf = stage_ms["inference_ms"]
    if placement == "edge_probe":
        e2e = decode + flow + pre + inf
        return {"transport_ms": 0.0,
                "compute_ms": decode + flow + pre + inf, "e2e_ms": e2e}
    if placement == "pdp_prefilter":
        prefilter_only = transport_ms + decode
        controller_path = pdp_residual_hop_ms + flow + pre + inf
        e2e = (1 - residual_fraction) * prefilter_only + residual_fraction * controller_path
        return {"transport_ms": transport_ms,
                "compute_ms": (1 - residual_fraction) * decode +
                                residual_fraction * (flow + pre + inf),
                "e2e_ms": float(e2e)}
    sensor_side = decode
    server_side = flow + pre + inf
    e2e = sensor_side + transport_ms + server_side
    return {"transport_ms": transport_ms,
            "compute_ms": sensor_side + server_side, "e2e_ms": e2e}


SWEEPS = {
    "sdn_controller": [0.1, 0.5, 1.0, 5.0],
    "nfv_security_function": [0.5, 1.0, 2.0, 5.0],
    "central_soc": [5.0, 10.0, 20.0, 50.0],
}
PDP_OVERHEAD = 0.1
PDP_RESIDUAL = [0.1, 0.2, 0.5, 0.8]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pipeline-latency",
                    default=str(ROOT / "results/cn/pipeline_latency/pipeline_latency.csv"))
    ap.add_argument("--output-dir", default=str(ROOT / "results/cn_final"))
    args = ap.parse_args()

    csv_in = Path(args.pipeline_latency)
    if not csv_in.exists():
        print(f"[placement-sensitivity] missing {csv_in}", file=sys.stderr)
        return 1
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(csv_in)
    df = df[df["model"].notna()].copy()
    rows = []
    for _, r in df.iterrows():
        ssm = per_stage_latency_ms(r.to_dict())
        # edge_probe: independent of transport overhead
        b = budget_with_overhead(ssm, "edge_probe", 0.0)
        rows.append({"dataset": r["dataset"], "model": r["model"],
                      "placement": "edge_probe", "overhead_ms": 0.0,
                      "residual_fraction": float("nan"),
                      **b})
        # SDN / NFV / SOC: sweep overhead
        for placement, sweep in SWEEPS.items():
            for ovr in sweep:
                b = budget_with_overhead(ssm, placement, ovr)
                rows.append({"dataset": r["dataset"], "model": r["model"],
                              "placement": placement, "overhead_ms": ovr,
                              "residual_fraction": float("nan"),
                              **b})
        # PDP: sweep residual fraction
        for resf in PDP_RESIDUAL:
            b = budget_with_overhead(ssm, "pdp_prefilter", PDP_OVERHEAD,
                                       residual_fraction=resf)
            rows.append({"dataset": r["dataset"], "model": r["model"],
                          "placement": "pdp_prefilter", "overhead_ms": PDP_OVERHEAD,
                          "residual_fraction": resf,
                          **b})
    out_csv = out_dir / "placement_sensitivity.csv"
    pd.DataFrame(rows).to_csv(out_csv, index=False)
    print(f"[placement-sensitivity] wrote {out_csv} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
