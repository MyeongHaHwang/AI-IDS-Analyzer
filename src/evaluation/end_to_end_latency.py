"""End-to-end deployment-oriented latency analysis (B2).

Measures the wall-clock time of each stage in the IDS pipeline:
1. PCAP packet decode (dpkt) -- where available.
2. Flow record CSV load.
3. Preprocessing (scaler fit / transform).
4. Model inference (per-window predict).

We deliberately do *not* implement a full PCAP -> CICFlowMeter
extraction here; instead we measure the *raw packet decode* throughput
and the *flow CSV* throughput as bookend numbers, which is what the
deployment-readiness section needs to honestly bound.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

CODE_DIR = Path(__file__).resolve().parents[2]


def _decode_pcap(path: Path, max_packets: Optional[int] = None) -> Dict:
    if not path.exists():
        return {"error": f"pcap missing: {path}"}
    # Try dpkt first (legacy pcap), then fall back to scapy (pcapng).
    try:
        import dpkt
        n = 0
        t0 = time.perf_counter()
        with path.open("rb") as f:
            for ts, buf in dpkt.pcap.Reader(f):
                n += 1
                if max_packets and n >= max_packets:
                    break
        elapsed = time.perf_counter() - t0
        if n > 0:
            pps = n / elapsed if elapsed > 0 else float("inf")
            return {"backend": "dpkt", "packets": int(n),
                    "wall_sec": float(elapsed),
                    "packets_per_sec": float(pps),
                    "ns_per_packet": float(1e9 * elapsed / max(n, 1))}
    except Exception:
        pass
    try:
        from scapy.utils import PcapNgReader
        n = 0
        t0 = time.perf_counter()
        reader = PcapNgReader(str(path))
        for _ in reader:
            n += 1
            if max_packets and n >= max_packets:
                break
        reader.close()
        elapsed = time.perf_counter() - t0
        pps = n / elapsed if elapsed > 0 else float("inf")
        return {"backend": "scapy_pcapng", "packets": int(n),
                "wall_sec": float(elapsed),
                "packets_per_sec": float(pps),
                "ns_per_packet": float(1e9 * elapsed / max(n, 1))}
    except Exception as exc:
        return {"error": f"pcap decode failed: {exc}", "packets": 0}


def _load_flow_csv(path: Path, max_rows: Optional[int] = None) -> Dict:
    import pandas as pd
    if not path.exists():
        return {"error": f"csv missing: {path}"}
    t0 = time.perf_counter()
    df = pd.read_csv(path, low_memory=False, nrows=max_rows)
    elapsed = time.perf_counter() - t0
    n = len(df)
    fps = n / elapsed if elapsed > 0 else float("inf")
    return {"flows": int(n), "wall_sec": float(elapsed),
            "flows_per_sec": float(fps),
            "us_per_flow": float(1e6 * elapsed / max(n, 1))}


def _preprocess_and_infer(dataset: str, model_name: str,
                          max_train: int, max_test: int,
                          seed: int = 42) -> Dict:
    from src.evaluation.datasets import load_flow_dataset
    from src.evaluation.models import fit_predict
    t0 = time.perf_counter()
    ds = load_flow_dataset(dataset, max_train=max_train, max_test=max_test, seed=seed)
    load_sec = time.perf_counter() - t0
    t0 = time.perf_counter()
    out = fit_predict(model_name, ds.X_train, ds.y_train, ds.X_test, seed=seed)
    fit_predict_sec = time.perf_counter() - t0
    n_test = len(ds.X_test)
    # Per-window latency: 1024 random windows, each predicted singly.
    rng = np.random.default_rng(seed)
    sample_idx = rng.choice(n_test, size=min(1024, n_test), replace=False)
    samples = ds.X_test[sample_idx]
    model = out["model"]
    per_window_lats = []
    for i in range(len(samples)):
        x = samples[i:i + 1]
        t = time.perf_counter()
        if model_name == "xgboost":
            _ = model.predict(x)
        else:
            _ = model.predict(x)
        per_window_lats.append(time.perf_counter() - t)
    arr = np.asarray(per_window_lats) * 1000.0  # ms
    return {
        "dataset_load_sec": float(load_sec),
        "fit_predict_sec": float(fit_predict_sec),
        "per_window_p50_ms": float(np.percentile(arr, 50)),
        "per_window_p95_ms": float(np.percentile(arr, 95)),
        "per_window_p99_ms": float(np.percentile(arr, 99)),
        "per_window_mean_ms": float(arr.mean()),
        "n_train": int(len(ds.X_train)),
        "n_test": int(n_test),
    }


def evaluate_pipeline(dataset_name: str, model_name: str,
                      pcap_path: Optional[Path] = None,
                      flow_csv: Optional[Path] = None,
                      max_packets: Optional[int] = 50000,
                      max_train: int = 10000,
                      max_test: int = 6000,
                      seed: int = 42) -> Dict:
    out: Dict = {"dataset": dataset_name, "model": model_name, "seed": seed}
    if pcap_path is not None:
        out["pcap"] = _decode_pcap(Path(pcap_path), max_packets=max_packets)
    if flow_csv is not None:
        out["flow_csv"] = _load_flow_csv(Path(flow_csv))
    out["pipeline"] = _preprocess_and_infer(dataset_name, model_name,
                                             max_train, max_test, seed=seed)
    return out


PCAP_REGISTRY = {
    "mirai": CODE_DIR / "data/mirai/test.pcap",
}
FLOW_CSV_REGISTRY = {
    "mirai": CODE_DIR / "data/mirai/test-flow.csv",
    "nsl-kdd": CODE_DIR / "data/nsl-kdd/test-flow.csv",
    "ton-iot": CODE_DIR / "data/ton-iot/test-flow.csv",
    "unsw-nb15": CODE_DIR / "data/unsw-nb15/test-flow.csv",
    "unsw-mg24": CODE_DIR / "data/unsw-mg24/test-flow.csv",
}


def run(datasets: List[str], models: List[str],
        output_dir: Path = Path("results/cns/end_to_end_latency"),
        seed: int = 42) -> List[Dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for ds in datasets:
        for m in models:
            try:
                res = evaluate_pipeline(ds, m,
                                         pcap_path=PCAP_REGISTRY.get(ds),
                                         flow_csv=FLOW_CSV_REGISTRY.get(ds),
                                         seed=seed)
            except FileNotFoundError as exc:
                rows.append({"dataset": ds, "model": m, "error": str(exc)})
                continue
            row = {"dataset": ds, "model": m}
            if "pcap" in res:
                p = res["pcap"]
                row["pcap_packets"] = p.get("packets")
                row["pcap_pps"] = p.get("packets_per_sec")
                row["pcap_ns_per_packet"] = p.get("ns_per_packet")
                if "error" in p:
                    row["pcap_error"] = p["error"]
            if "flow_csv" in res:
                f = res["flow_csv"]
                row["csv_flows"] = f.get("flows")
                row["csv_fps"] = f.get("flows_per_sec")
                row["csv_us_per_flow"] = f.get("us_per_flow")
                if "error" in f:
                    row["csv_error"] = f["error"]
            row.update(res["pipeline"])
            rows.append(row)
            pcap_pps = row.get("pcap_pps") or float("nan")
            csv_fps = row.get("csv_fps") or float("nan")
            p99 = row.get("per_window_p99_ms") or float("nan")
            print(f"[latency] {ds:<12s} | {m:>20s} "
                  f"pcap_pps={pcap_pps:.0f} "
                  f"csv_fps={csv_fps:.0f} "
                  f"p99={p99:.3f}ms")
    if rows:
        import pandas as pd
        pd.DataFrame(rows).to_csv(output_dir / "end-to-end.csv", index=False)
    return rows
