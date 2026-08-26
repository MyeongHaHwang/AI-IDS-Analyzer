#!/usr/bin/env python3
"""Run ONE open-loop cell (revision 2) in a fresh process.

Model/BLAS threads forced to 1 BEFORE numpy import; worker pinned to
core 2, producer process pinned to core 4 (distinct physical cores on
the i9-10850K). Payloads: mirai = causal_v2 windows with C-C-trained
bundles; unsw-mg24 = v1 windows with their v1-trained bundles
(train/serve consistent within each corpus; documented).
"""
import argparse
import json
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from src.streaming.envcap import set_single_thread  # noqa: E402

STATE = set_single_thread(pin_cores=[2])

import time  # noqa: E402
import numpy as np  # noqa: E402
import joblib  # noqa: E402

from src.streaming.envcap import capture_environment  # noqa: E402
from src.streaming.openloop import (build_rate_schedule,  # noqa: E402
                                    build_trace_schedule, run_open_loop)

REV = CODE / "results" / "cn_revision"


def mirai_causal_bundle(model_name: str, seed: int = 42):
    """Train (once, cached) on causal_v2 training windows (C-C)."""
    out = CODE / "runs/comnet_models" / f"mirai_causal-{model_name}-s{seed}.joblib"
    if out.exists():
        return joblib.load(out)
    from src.evaluation.models import make_model, SCALED_MODELS
    from src.evaluation.datasets import load_flow_dataset
    from src.streaming.pipeline import ModelBundle
    z = np.load(REV / "raw_runs/causal_windows_training_v2.npz",
                allow_pickle=True)
    X, y = z["X"], z["y"].astype(str)
    names = load_flow_dataset("mirai").feature_names
    scaler = None
    Xt = X
    if model_name in SCALED_MODELS:
        from sklearn.preprocessing import StandardScaler
        scaler = StandardScaler().fit(X)
        Xt = scaler.transform(X)
    model = make_model(model_name, seed=seed)
    le = None
    if model_name == "xgboost":
        from sklearn.preprocessing import LabelEncoder
        le = LabelEncoder()
        model.fit(Xt, le.fit_transform(y))
    else:
        model.fit(Xt, y)
    b = ModelBundle(model_id=model_name, model=model, scaler=scaler,
                    label_encoder=le, feature_names=list(names),
                    meta={"train": "causal_v2 mirai training windows",
                          "n_train": int(len(y)), "seed": seed})
    tmp = out.with_suffix(f".tmp{time.time_ns()}")
    joblib.dump(b, tmp)
    tmp.replace(out)
    return b


def load_payload(dataset: str):
    if dataset == "mirai":
        z = np.load(REV / "raw_runs/causal_windows_test_v2.npz",
                    allow_pickle=True)
        return z["X"], z["y"].astype(str), z["ts"].astype(float)
    from src.streaming import train as T
    import hashlib
    fn = T.mg24_feature_names()
    X, labels = T.extract_test_stream("unsw-mg24", fn)
    return X, np.array(labels, dtype=str), None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--events", default=None)
    args = ap.parse_args()
    spec = json.loads(args.spec)
    ds = spec["dataset"]
    model = spec["model"]
    seed = spec.get("seed", 42)

    for attr in ("n_jobs",):
        pass

    if ds == "mirai":
        bundle = mirai_causal_bundle(model, 42)
    else:
        from src.streaming import train as T
        bundle = joblib.load(T.build_bundle(ds, model, seed=42))
    if hasattr(bundle.model, "set_params"):
        try:
            bundle.model.set_params(n_jobs=1)
        except Exception:
            pass

    t_setup = time.time()
    mode = spec.get("mode", "window_open_loop_replay")
    if mode == "window_open_loop_replay":
        X, y, ts = load_payload(ds)
        if spec.get("onoff"):
            from src.streaming.openloop import build_onoff_schedule
            sched = build_onoff_schedule(
                int(spec.get("n_events", 20_000)),
                float(spec["on_rate"]), float(spec.get("on_ms", 400)),
                float(spec.get("off_ms", 600)), len(X))
        else:
            n_events = int(spec.get("n_events") or
                           max(10_000, int(spec["rate"] * 10)))
            sched = build_rate_schedule(n_events, float(spec["rate"]),
                                        len(X))
        kw = dict(X=X, labels=y)
    else:
        # pcap_full_pipeline: schedule from a prior causal extraction pass
        from src.evaluation.datasets import load_flow_dataset
        names = load_flow_dataset("mirai").feature_names \
            if ds == "mirai" else None
        if ds == "mirai":
            z = np.load(REV / "raw_runs/causal_windows_test_v2.npz",
                        allow_pickle=True)
            ts = z["ts"].astype(float)
            pcap = CODE / "data/mirai/test.pcap"
            label = CODE / "data/mirai/test.label"
            fixed = None
        else:
            z = np.load(REV / f"raw_runs/{spec['trace_cache']}",
                        allow_pickle=True)
            ts = z["ts"].astype(float)
            from src.streaming import train as T
            names = T.mg24_feature_names()
            pcap = T.MG24 / spec["trace"]
            label = None
            fixed = (spec["trace_label"],
                     spec.get("trace_step", "attack"),
                     0 if spec["trace_label"] == "benign" else 1)
        max_span = float(spec.get("max_span_s", 60.0))
        keep = ts <= (ts.min() + max_span)
        ts = ts[keep]
        sched = build_trace_schedule(ts, accel=spec.get("accel", 1.0))
        sched.meta["max_span_s"] = max_span
        kw = dict(X=None, labels=None, pcap=pcap, label_file=label,
                  fixed_label=fixed, feature_names=names)

    res = run_open_loop(
        bundle=bundle, schedule=sched, mode=mode,
        queue_capacity=int(spec.get("queue_capacity", 1024)),
        batch_size=int(spec.get("batch_size", 1)),
        batch_timeout_ms=spec.get("batch_timeout_ms"),
        drain_timeout_s=float(spec.get("drain_timeout_s", 5.0)),
        producer_core=4, worker_core=2,
        workdir=REV / "raw_runs/tmp", **kw)

    s = res["summary"]
    s.update({
        "experiment_id": spec.get("name"),
        "dataset": ds, "model": model, "seed": seed,
        "repeat": spec.get("repeat", 0),
        "queue_capacity": int(spec.get("queue_capacity", 1024)),
        "setup_sec": time.time() - t_setup,
        "thread_state": STATE,
        "status": "ok",
        "environment": capture_environment(),
        "started": spec.get("_start", time.strftime("%FT%T")),
        "ended": time.strftime("%FT%T"),
    })
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(s, indent=1, default=str))
    if args.events:
        np.savez_compressed(args.events, **res["events"])
    print(json.dumps({k: s[k] for k in
                      ("dataset", "model", "mode", "target_rate_wps",
                       "admission_ratio", "completion_by_end_ratio",
                       "drop_ratio", "producer_rate_ok", "schedule_hash")},
                     default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
