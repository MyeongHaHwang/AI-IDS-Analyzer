"""Analytical deployment-placement study.

Maps the measured per-stage latencies (packet decode, flow aggregation,
preprocessing, model inference, reporting) onto five canonical NIDS
placement strategies and reports the end-to-end budget at each:

1. Edge probe co-located with the sensor (full pipeline on the probe).
2. SDN controller (sensor decodes, controller runs inference).
3. NFV security function (mid-network VNF).
4. Central SOC server (per-batch ship to the SOC).
5. Programmable data-plane prefilter (PDP filters obvious benign /
   simple-feature attack; remaining traffic goes to a controller-side
   ML model).

Network transport overheads are modelled with a configurable RTT per
hop, not measured -- this is the standard analytical-model abstraction
of a deployment-feasibility study.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

PLACEMENT_DESCRIPTIONS = {
    "edge_probe": "Sensor + ML inference co-located on an edge probe",
    "sdn_controller": "Sensor sends flow features to the SDN controller; controller runs ML",
    "nfv_security_function": "Mid-network VNF receives flow records and runs ML",
    "central_soc": "Sensor ships flows in batches to the central SOC server",
    "pdp_prefilter": "Programmable data-plane prefilter handles trivial decisions; controller runs ML on residual flows",
}


# Per-hop one-way latency assumptions (ms). Values are conservative
# illustrative numbers consistent with public WAN / campus / DC measurements.
HOP_LATENCY_MS = {
    "edge_probe": 0.0,            # no extra hop
    "sdn_controller": 0.5,        # campus controller
    "nfv_security_function": 1.0, # mid-network VNF
    "central_soc": 5.0,           # WAN to SOC
    "pdp_prefilter": 0.1,         # on-switch, but with controller failover for residual
    "pdp_residual_to_controller": 0.5,
}


def _coerce(v) -> float:
    """Coerce numbers / NaN / None to a float; NaN -> 0.0.

    The previous implementation used ``row.get(key) or 0.0`` which is
    incorrect because ``float('nan') or 0.0`` evaluates to NaN (NaN is
    truthy under Python's ``__bool__``). For datasets that lack a raw
    PCAP capture, ``pcap_ns_per_packet`` is NaN; that NaN then
    contaminated every per-stage and end-to-end calculation downstream.
    """
    try:
        x = float(v)
    except (TypeError, ValueError):
        return 0.0
    if x != x:  # NaN check
        return 0.0
    return x


def per_stage_latency_ms(row: Dict) -> Dict[str, float]:
    """Translate a pipeline_latency CSV row into per-stage ms numbers.

    All returned values are already in milliseconds. The source CSV
    holds ``pcap_ns_per_packet`` (nanoseconds), ``csv_us_per_flow``
    (microseconds), ``preprocess_us_per_sample`` (microseconds), and
    ``inference_p99_ms`` (milliseconds); we unify them on the ms unit.
    Missing inputs are treated as zero so the composed budget is a
    lower bound for the stages whose direct measurement is unavailable
    (typically packet decode on datasets distributed as flow-level CSV
    rather than raw PCAP).
    """
    packet_ns = _coerce(row.get("pcap_ns_per_packet"))
    flow_us = _coerce(row.get("csv_us_per_flow"))
    pre_us = _coerce(row.get("preprocess_us_per_sample"))
    inf_ms = _coerce(row.get("inference_p99_ms"))
    return {
        "packet_decode_ms": packet_ns / 1e6,   # ns -> ms
        "flow_aggregate_ms": flow_us / 1e3,    # us -> ms
        "preprocess_ms": pre_us / 1e3,         # us -> ms
        "inference_ms": inf_ms,                 # already ms
    }


def placement_budget(stage_ms: Dict[str, float], placement: str,
                     residual_fraction: float = 0.2) -> Dict[str, float]:
    """End-to-end p99 latency budget for a given placement.

    residual_fraction is only used for the PDP prefilter scenario; it is the
    fraction of flows that the PDP cannot decide and must forward to a
    controller-side ML model.
    """
    decode = stage_ms["packet_decode_ms"]
    flow = stage_ms["flow_aggregate_ms"]
    pre = stage_ms["preprocess_ms"]
    inf = stage_ms["inference_ms"]
    transport = HOP_LATENCY_MS[placement]
    if placement == "edge_probe":
        e2e = decode + flow + pre + inf
        return {"transport_ms": 0.0, "compute_ms": decode + flow + pre + inf, "e2e_ms": e2e}
    if placement == "pdp_prefilter":
        # PDP handles 1 - residual_fraction of flows in ~transport_ms (data-plane filter).
        # Residual fraction hits controller, paying flow+pre+inf there.
        prefilter_only = transport + decode  # decode trivial; pre and inf are skipped
        controller_path = HOP_LATENCY_MS["pdp_residual_to_controller"] + flow + pre + inf
        e2e = (1 - residual_fraction) * prefilter_only + residual_fraction * controller_path
        return {
            "transport_ms": transport,
            "compute_ms": (1 - residual_fraction) * decode + residual_fraction * (flow + pre + inf),
            "e2e_ms": float(e2e),
            "residual_fraction": float(residual_fraction),
        }
    # SDN / NFV / SOC: sensor decodes locally, ships flow, server runs flow+pre+inf
    sensor_side = decode
    server_side = flow + pre + inf
    e2e = sensor_side + transport + server_side
    return {"transport_ms": transport, "compute_ms": sensor_side + server_side, "e2e_ms": e2e}


def run(pipeline_latency_csv: Path = Path("results/cn/pipeline_latency/pipeline_latency.csv"),
        output_dir: Path = Path("results/cn/deployment_placement"),
        residual_fractions: List[float] = [0.1, 0.2, 0.5]) -> List[Dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    if not pipeline_latency_csv.exists():
        print(f"[placement] missing {pipeline_latency_csv}; run pipeline latency first")
        return []
    import pandas as pd
    df = pd.read_csv(pipeline_latency_csv)
    rows: List[Dict] = []
    for _, row in df.iterrows():
        if "error" in row and isinstance(row.get("error"), str):
            continue
        ssm = per_stage_latency_ms(row.to_dict())
        for placement in HOP_LATENCY_MS:
            if placement == "pdp_residual_to_controller":
                continue
            if placement == "pdp_prefilter":
                for rf in residual_fractions:
                    b = placement_budget(ssm, placement, residual_fraction=rf)
                    rows.append({
                        "dataset": row["dataset"], "model": row["model"],
                        "placement": placement,
                        "residual_fraction": rf,
                        "packet_decode_ms": ssm["packet_decode_ms"],
                        "flow_aggregate_ms": ssm["flow_aggregate_ms"],
                        "preprocess_ms": ssm["preprocess_ms"],
                        "inference_ms": ssm["inference_ms"],
                        "transport_ms": b["transport_ms"],
                        "compute_ms": b["compute_ms"],
                        "e2e_ms": b["e2e_ms"],
                    })
            else:
                b = placement_budget(ssm, placement)
                rows.append({
                    "dataset": row["dataset"], "model": row["model"],
                    "placement": placement,
                    "residual_fraction": float("nan"),
                    "packet_decode_ms": ssm["packet_decode_ms"],
                    "flow_aggregate_ms": ssm["flow_aggregate_ms"],
                    "preprocess_ms": ssm["preprocess_ms"],
                    "inference_ms": ssm["inference_ms"],
                    "transport_ms": b["transport_ms"],
                    "compute_ms": b["compute_ms"],
                    "e2e_ms": b["e2e_ms"],
                })
    pd.DataFrame(rows).to_csv(output_dir / "placement_budget.csv", index=False)
    print(f"[placement] wrote {output_dir/'placement_budget.csv'} ({len(rows)} rows)")
    return rows
