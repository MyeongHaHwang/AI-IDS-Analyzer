#!/usr/bin/env python3
"""Deployment placement analytical study.

Reads the measured per-stage latencies from
results/cn/pipeline_latency/pipeline_latency.csv and produces a per-placement
end-to-end latency budget for each (dataset, model) cell.

Placements considered: edge_probe, sdn_controller, nfv_security_function,
central_soc, pdp_prefilter (with residual_fraction sweep).
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.network_pipeline.placement_model import run


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pipeline-latency",
                    default="results/cn/pipeline_latency/pipeline_latency.csv")
    ap.add_argument("--output-dir", default="results/cn/deployment_placement")
    ap.add_argument("--residual-fractions", nargs="*", type=float,
                    default=[0.1, 0.2, 0.5])
    args = ap.parse_args()
    rows = run(Path(args.pipeline_latency), Path(args.output_dir),
               residual_fractions=args.residual_fractions)
    out = Path(args.output_dir) / "summary.json"
    with out.open("w") as f:
        json.dump(rows, f, indent=2, default=str)
    print(f"[placement] wrote {out} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
