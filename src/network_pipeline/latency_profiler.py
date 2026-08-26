"""Per-stage PCAP/flow pipeline latency profiler.

Measures the wall-clock cost of each stage in the streaming NIDS path:

1. Packet decode (PCAP -> packets) -- where a PCAP is shipped.
2. Flow / window aggregation (packets -> per-window feature vector).
3. CSV ingestion (flow -> dataframe) -- for datasets shipped only as
   flow records.
4. Preprocessing (StandardScaler / imputation / clipping).
5. Model inference (model.predict on individual windows).

The output is one CSV row per (dataset, model) plus a per-window
latency distribution sample for the streaming-stress experiment.
"""
from __future__ import annotations

import json
import socket
import time
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

CODE_DIR = Path(__file__).resolve().parents[2]


def _decode_pcap(path: Path, max_packets: Optional[int] = 50000) -> Dict:
    """Decode a PCAP / PCAPNG with dpkt or scapy and report packet rate."""
    if not path.exists():
        return {"error": "pcap_missing", "path": str(path)}
    # Prefer dpkt (legacy pcap)
    try:
        import dpkt
        with path.open("rb") as f:
            n = 0
            t0 = time.perf_counter()
            for _ in dpkt.pcap.Reader(f):
                n += 1
                if max_packets and n >= max_packets:
                    break
            elapsed = time.perf_counter() - t0
            if n > 0:
                return {"backend": "dpkt", "packets": n,
                        "elapsed_sec": float(elapsed),
                        "packets_per_sec": float(n / elapsed) if elapsed > 0 else float("inf"),
                        "ns_per_packet": float(1e9 * elapsed / max(n, 1))}
    except Exception:
        pass
    try:
        from scapy.utils import PcapNgReader
        n = 0
        reader = PcapNgReader(str(path))
        t0 = time.perf_counter()
        for _ in reader:
            n += 1
            if max_packets and n >= max_packets:
                break
        reader.close()
        elapsed = time.perf_counter() - t0
        return {"backend": "scapy_pcapng", "packets": n,
                "elapsed_sec": float(elapsed),
                "packets_per_sec": float(n / elapsed) if elapsed > 0 else float("inf"),
                "ns_per_packet": float(1e9 * elapsed / max(n, 1))}
    except Exception as exc:
        return {"error": str(exc), "path": str(path)}


def _load_flow_csv(path: Path, max_rows: Optional[int] = None) -> Dict:
    import pandas as pd
    if not path.exists():
        return {"error": "csv_missing", "path": str(path)}
    t0 = time.perf_counter()
    df = pd.read_csv(path, low_memory=False, nrows=max_rows)
    elapsed = time.perf_counter() - t0
    n = len(df)
    return {"flows": n, "elapsed_sec": float(elapsed),
            "flows_per_sec": float(n / elapsed) if elapsed > 0 else float("inf"),
            "us_per_flow": float(1e6 * elapsed / max(n, 1))}


def _preprocess_features(ds, scaler_kind: str = "standard") -> Dict:
    import numpy as np
    from sklearn.preprocessing import StandardScaler, MinMaxScaler
    t0 = time.perf_counter()
    if scaler_kind == "minmax":
        sc = MinMaxScaler().fit(ds.X_train)
    else:
        sc = StandardScaler().fit(ds.X_train)
    Xtr = sc.transform(ds.X_train)
    Xte = sc.transform(ds.X_test)
    elapsed = time.perf_counter() - t0
    n = len(ds.X_train) + len(ds.X_test)
    return {"preprocess_sec": float(elapsed),
            "samples": n,
            "us_per_sample": float(1e6 * elapsed / max(n, 1)),
            "X_train_scaled": Xtr, "X_test_scaled": Xte}


def _model_inference(model_name: str, ds, n_repeats: int = 1024,
                     batch_size: int = 1, seed: int = 42) -> Dict:
    from src.evaluation.models import fit_predict, SCALED_MODELS
    out = fit_predict(model_name, ds.X_train, ds.y_train, ds.X_test, seed=seed)
    model = out["model"]
    # Sample per-window inference latency
    rng = np.random.default_rng(seed)
    n_test = len(ds.X_test)
    sample_n = min(n_repeats, n_test)
    idx = rng.choice(n_test, size=sample_n, replace=False)
    samples = ds.X_test[idx]
    lats = []
    if batch_size <= 1:
        for i in range(sample_n):
            x = samples[i:i + 1]
            t0 = time.perf_counter()
            _ = model.predict(x)
            lats.append((time.perf_counter() - t0) * 1000.0)
    else:
        for i in range(0, sample_n, batch_size):
            x = samples[i:i + batch_size]
            t0 = time.perf_counter()
            _ = model.predict(x)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            for _ in range(len(x)):
                lats.append(elapsed_ms / len(x))
    arr = np.asarray(lats, dtype=np.float64)
    return {
        "n_samples": int(arr.size),
        "p50_ms": float(np.percentile(arr, 50)),
        "p95_ms": float(np.percentile(arr, 95)),
        "p99_ms": float(np.percentile(arr, 99)),
        "p999_ms": float(np.percentile(arr, 99.9)) if arr.size > 100 else float("nan"),
        "mean_ms": float(arr.mean()),
        "samples_ms": arr.tolist() if arr.size <= 4096 else arr[:4096].tolist(),
    }


PCAP_REGISTRY = {
    "mirai": CODE_DIR / "data/mirai/test.pcap",
}


def profile(dataset: str, models: List[str],
            max_train: int = 12000, max_test: int = 8000,
            n_repeats: int = 1024, seed: int = 42,
            batch_size: int = 1) -> List[Dict]:
    from src.evaluation.datasets import load_flow_dataset, DATASET_REGISTRY
    rows = []
    spec = DATASET_REGISTRY.get(dataset, {})
    ds = load_flow_dataset(dataset, max_train=max_train, max_test=max_test, seed=seed)

    # 1. Packet decode (only where PCAP available)
    pcap_path = PCAP_REGISTRY.get(dataset)
    pcap_info = _decode_pcap(pcap_path) if pcap_path else {"error": "no_pcap_shipped"}

    # 2. CSV ingestion
    csv_test = Path(spec.get("test")) if spec else None
    csv_info = _load_flow_csv(csv_test) if csv_test else {"error": "no_test_csv"}

    # 3. Preprocessing
    pp = _preprocess_features(ds)
    pp_per_sample_us = pp["us_per_sample"]

    for m in models:
        try:
            inf = _model_inference(m, ds, n_repeats=n_repeats,
                                    batch_size=batch_size, seed=seed)
        except Exception as exc:
            rows.append({"dataset": dataset, "model": m, "error": str(exc)})
            continue
        row = {
            "dataset": dataset,
            "model": m,
            "pcap_packets_per_sec": pcap_info.get("packets_per_sec"),
            "pcap_ns_per_packet": pcap_info.get("ns_per_packet"),
            "pcap_backend": pcap_info.get("backend", pcap_info.get("error", "n/a")),
            "csv_flows_per_sec": csv_info.get("flows_per_sec"),
            "csv_us_per_flow": csv_info.get("us_per_flow"),
            "preprocess_us_per_sample": pp_per_sample_us,
            "inference_p50_ms": inf["p50_ms"],
            "inference_p95_ms": inf["p95_ms"],
            "inference_p99_ms": inf["p99_ms"],
            "inference_p999_ms": inf["p999_ms"],
            "inference_mean_ms": inf["mean_ms"],
            "batch_size": batch_size,
            "n_samples_measured": inf["n_samples"],
            "n_train": int(len(ds.X_train)),
            "n_test": int(len(ds.X_test)),
            "host": socket.gethostname(),
            "seed": seed,
        }
        rows.append(row)
    return rows


def run(datasets: List[str], models: List[str],
        output_dir: Path = Path("results/cn/pipeline_latency"),
        max_train: int = 12000, max_test: int = 8000,
        n_repeats: int = 1024, batch_size: int = 1,
        seed: int = 42) -> List[Dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    rows: List[Dict] = []
    for ds in datasets:
        try:
            r = profile(ds, models, max_train=max_train, max_test=max_test,
                         n_repeats=n_repeats, batch_size=batch_size, seed=seed)
        except FileNotFoundError as exc:
            print(f"[latency] skip {ds}: {exc}")
            continue
        rows.extend(r)
        for row in r:
            err = row.get("error")
            if err:
                print(f"[latency] {ds} | {row['model']}: {err}")
            else:
                print(f"[latency] {ds:<12s} | {row['model']:>20s} "
                      f"p50={row['inference_p50_ms']:.3f}ms "
                      f"p95={row['inference_p95_ms']:.3f}ms "
                      f"p99={row['inference_p99_ms']:.3f}ms")
    if rows:
        import pandas as pd
        pd.DataFrame(rows).to_csv(output_dir / "pipeline_latency.csv", index=False)
    return rows
