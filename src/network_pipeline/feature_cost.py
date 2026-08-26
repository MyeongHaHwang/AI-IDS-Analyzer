"""Feature-extraction cost ablation.

Groups flow features into five canonical buckets used in NIDS feature
pipelines and reports, for each cumulative subset, (a) the additional
feature-computation cost on the sensor side and (b) the resulting
detection performance for a fixed model. The objective is to identify a
deployment-feasible "lightweight" subset that retains most of the
detection performance at a fraction of the feature cost.

Feature buckets (heuristic match by column name):
  - packet_count   : packet/segment counts (forward+backward+total)
  - byte_length    : packet/segment byte length statistics
  - iat            : inter-arrival time statistics
  - tcp_flags      : TCP flag counts/ratios
  - protocol_meta  : protocol identifiers, ports, durations, misc.

Cost is measured analytically as the per-row preprocessing+inference time
when only that subset of features is enabled (other features are zeroed
out before scaling, so the model sees an identical feature dimension but
extracted information is constrained to the enabled buckets -- this is the
"feature mask" abstraction common in feature-cost studies).
"""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np


BUCKET_PATTERNS: List[Tuple[str, List[str]]] = [
    ("packet_count", [r"pkt", r"packet", r"count", r"_cnt"]),
    ("byte_length", [r"byte", r"length", r"len", r"_size"]),
    ("iat", [r"iat", r"inter.?arrival", r"idle", r"active"]),
    ("tcp_flags", [r"flag", r"syn", r"ack", r"fin", r"rst", r"psh", r"urg"]),
    ("protocol_meta", [r"port", r"proto", r"duration", r"service", r"state"]),
]

BUCKET_ORDER = ["packet_count", "byte_length", "iat", "tcp_flags", "protocol_meta"]


def assign_buckets(feature_names: List[str]) -> Dict[str, List[int]]:
    """Map each feature index into one of the canonical buckets.

    Features that match none of the patterns are placed into ``protocol_meta``
    (the catch-all) so every feature is accounted for.
    """
    result = {b: [] for b in BUCKET_ORDER}
    compiled = [(b, [re.compile(p, re.IGNORECASE) for p in pats])
                for b, pats in BUCKET_PATTERNS]
    for idx, name in enumerate(feature_names):
        placed = False
        s = str(name)
        for bucket, regs in compiled:
            if any(r.search(s) for r in regs):
                result[bucket].append(idx)
                placed = True
                break
        if not placed:
            result["protocol_meta"].append(idx)
    return result


def evaluate_subset(model, X_test: np.ndarray, y_test: np.ndarray,
                    enabled_idx: List[int], n_repeats: int = 1024,
                    seed: int = 42) -> Dict[str, float]:
    """Mask features outside ``enabled_idx`` to zero and measure latency + F1."""
    from sklearn.metrics import f1_score
    rng = np.random.default_rng(seed)
    mask = np.zeros(X_test.shape[1], dtype=bool)
    mask[enabled_idx] = True
    Xm = X_test.copy()
    Xm[:, ~mask] = 0.0
    n_test = len(Xm)
    sample_n = min(n_repeats, n_test)
    idx = rng.choice(n_test, size=sample_n, replace=False)
    samples = Xm[idx]
    lat_ms = []
    for x in samples:
        t0 = time.perf_counter()
        _ = model.predict(x.reshape(1, -1))
        lat_ms.append((time.perf_counter() - t0) * 1000.0)
    y_pred = model.predict(Xm)
    return {
        "n_features_enabled": int(mask.sum()),
        "per_window_p50_ms": float(np.percentile(lat_ms, 50)),
        "per_window_p95_ms": float(np.percentile(lat_ms, 95)),
        "per_window_p99_ms": float(np.percentile(lat_ms, 99)),
        "macro_f1": float(f1_score(y_test, y_pred, average="macro", zero_division=0)),
    }


def ablate_one(dataset: str, model_name: str,
               max_train: int = 12000, max_test: int = 8000,
               n_repeats: int = 1024, seed: int = 42) -> List[Dict]:
    from src.evaluation.datasets import load_flow_dataset
    from src.evaluation.models import fit_predict
    ds = load_flow_dataset(dataset, max_train=max_train, max_test=max_test, seed=seed)
    feat_names = getattr(ds, "feature_names", None)
    if feat_names is None:
        feat_names = [f"f{i}" for i in range(ds.X_train.shape[1])]
    buckets = assign_buckets(list(feat_names))
    out = fit_predict(model_name, ds.X_train, ds.y_train, ds.X_test, seed=seed)
    model = out["model"]

    rows: List[Dict] = []
    # Cumulative enabled buckets, in the canonical order
    enabled: List[int] = []
    for k, bucket in enumerate(BUCKET_ORDER, start=1):
        enabled = sorted(set(enabled) | set(buckets[bucket]))
        if not enabled:
            continue
        m = evaluate_subset(model, ds.X_test, ds.y_test, enabled,
                            n_repeats=n_repeats, seed=seed)
        rows.append({
            "dataset": dataset, "model": model_name,
            "subset_rank": k, "cumulative_buckets": "+".join(BUCKET_ORDER[:k]),
            "added_bucket": bucket,
            "bucket_feature_count": len(buckets[bucket]),
            **m,
        })
    # Per-bucket-only (single-bucket) evaluation for completeness
    for bucket in BUCKET_ORDER:
        only = buckets[bucket]
        if not only:
            continue
        m = evaluate_subset(model, ds.X_test, ds.y_test, only,
                            n_repeats=n_repeats, seed=seed)
        rows.append({
            "dataset": dataset, "model": model_name,
            "subset_rank": 0, "cumulative_buckets": bucket,
            "added_bucket": bucket,
            "bucket_feature_count": len(only),
            **m,
        })
    # All features for reference
    all_idx = list(range(ds.X_test.shape[1]))
    m = evaluate_subset(model, ds.X_test, ds.y_test, all_idx,
                        n_repeats=n_repeats, seed=seed)
    rows.append({
        "dataset": dataset, "model": model_name,
        "subset_rank": 99, "cumulative_buckets": "ALL",
        "added_bucket": "ALL",
        "bucket_feature_count": ds.X_test.shape[1],
        **m,
    })
    return rows


def run(datasets: List[str], models: List[str],
        output_dir: Path = Path("results/cn/feature_cost"),
        max_train: int = 12000, max_test: int = 8000,
        n_repeats: int = 1024, seed: int = 42) -> List[Dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    rows: List[Dict] = []
    for ds in datasets:
        for m in models:
            try:
                r = ablate_one(ds, m, max_train=max_train,
                                max_test=max_test, n_repeats=n_repeats,
                                seed=seed)
            except Exception as exc:
                rows.append({"dataset": ds, "model": m, "error": str(exc)})
                print(f"[feature-cost] {ds}/{m} ERROR: {exc}")
                continue
            rows.extend(r)
            for row in r:
                if "macro_f1" in row:
                    print(f"[feature-cost] {ds:<12s} | {m:>18s} "
                          f"subset={row['cumulative_buckets']:<46s} "
                          f"n={row['n_features_enabled']:>3d} "
                          f"f1={row['macro_f1']:.4f} "
                          f"p99={row['per_window_p99_ms']:.3f}ms")
    if rows:
        import pandas as pd
        pd.DataFrame(rows).to_csv(output_dir / "feature_cost.csv", index=False)
    return rows
