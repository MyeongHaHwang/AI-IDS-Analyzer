#!/usr/bin/env python3
"""Run ONE measured end-to-end streaming cell in a fresh process.

Usage:
  run_comnet_e2e_streaming.py --spec '<json>' --out <summary.json> \
      [--events <events.npz>]

The single-thread baseline is enforced BEFORE numpy/sklearn import:
OMP/BLAS threads = 1 and the process pinned to one core (documented in
the stored environment record). Peak RSS is the fresh-process high-water
mark (ru_maxrss), not an RSS delta.
"""
import argparse
import json
import sys
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE_DIR))

from src.streaming.envcap import set_single_thread  # noqa: E402  (no numpy yet)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--events", default=None)
    ap.add_argument("--pin-cores", default="2,3",
                    help="comma-separated core list (producer+worker)")
    args = ap.parse_args()
    spec = json.loads(args.spec)

    cores = [int(c) for c in str(args.pin_cores).split(",") if c != ""]
    thread_state = set_single_thread(pin_cores=cores)

    import numpy as np  # after thread env
    from src.streaming.envcap import capture_environment
    from src.streaming import train as T
    from src.streaming.pipeline import (FlowFeatureEncoder,
                                        StreamingWindowManager,
                                        iter_labeled_packets, run_cell,
                                        peak_rss_bytes, EVENT_FIELDS)
    import joblib
    import time

    dataset = spec["dataset"]
    model_name = spec["model"]
    seed = spec.get("seed", 42)          # run seed (arrival process RNG)
    model_seed = spec.get("model_seed", 42)  # fixed across repeats so run
    # variance is not conflated with retraining variance

    bundle_path = T.build_bundle(dataset, model_name, seed=model_seed)
    bundle = joblib.load(bundle_path)
    # Force single-thread inference regardless of pickled n_jobs.
    for attr in ("n_jobs",):
        if hasattr(bundle.model, attr):
            try:
                bundle.model.set_params(**{attr: 1})
            except Exception:
                pass

    mode = spec["mode"]
    t_setup = time.time()
    if mode == "trace":
        if dataset == "mirai":
            pcap = CODE_DIR / "data/mirai/test.pcap"
            label = CODE_DIR / "data/mirai/test.label"
            fixed = None
            base = None
        else:
            pcap = T.MG24 / spec["trace"]
            label = None
            fixed = (spec["trace_label"],
                     T.ATTACK_STEP.get(spec["trace_label"], "attack"),
                     0 if spec["trace_label"] == "benign" else 1)
        enc = FlowFeatureEncoder(bundle.feature_names)

        def source():
            import time as _t
            mgr = StreamingWindowManager()
            last = [None]
            for pkt in iter_labeled_packets(pcap, label, fixed_label=fixed,
                                            max_packets=spec.get("max_packets")):
                last[0] = pkt.get_timestamp()
                for w in mgr.add_packet(pkt):
                    t0 = _t.perf_counter()
                    vec = enc.encode(w)
                    feat_ms = (_t.perf_counter() - t0) * 1000.0
                    names = w.get_attack_name()
                    lab = (str(names[0]).lower()
                           if w.get_attack_flag() and names else "benign")
                    yield w.get_window_start_time(), vec, feat_ms, lab
            if last[0] is not None:
                for w in mgr.flush(last[0]):
                    t0 = _t.perf_counter()
                    vec = enc.encode(w)
                    feat_ms = (_t.perf_counter() - t0) * 1000.0
                    names = w.get_attack_name()
                    lab = (str(names[0]).lower()
                           if w.get_attack_flag() and names else "benign")
                    yield w.get_window_start_time(), vec, feat_ms, lab
        windows_source = source
    else:
        X, labels = T.extract_test_stream(dataset, bundle.feature_names)
        windows_source = (X, labels)
    setup_sec = time.time() - t_setup

    result = run_cell(
        bundle=bundle, windows_source=windows_source, mode=mode,
        offered_rate=spec.get("rate"), accel=spec.get("accel", 1.0),
        queue_capacity=spec.get("queue_capacity", 1024),
        duration_sec=spec.get("duration_sec", 15.0),
        warmup_sec=spec.get("warmup_sec", 2.0),
        batch_size=spec.get("batch_size", 1),
        workers=spec.get("workers", 1),
        arrival_process=spec.get("arrival_process", "deterministic"),
        onoff_scale=spec.get("onoff_scale", 2.5),
        seed=seed)

    summary = result["summary"]
    summary.update({
        "dataset": dataset, "model": model_name,
        "parser_mode": ("dpkt_full_parse_l4 (pipeline parser)"
                        if mode == "trace" else
                        "window-replay (features pre-extracted by the same pipeline)"),
        "trace": spec.get("trace", "data/mirai/test.pcap" if dataset == "mirai" else None),
        "repeat": spec.get("repeat", 0),
        "setup_sec": setup_sec,
        "peak_rss_bytes": peak_rss_bytes(),
        "thread_state": thread_state,
        "model_bundle": str(bundle_path.relative_to(CODE_DIR)),
        "environment": capture_environment(),
    })
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=1, default=str))

    if args.events:
        rows = result["rows"]
        cols = {}
        for i, name in enumerate(EVENT_FIELDS):
            vals = [r[i] for r in rows]
            if name in ("true_label", "pred_label"):
                cols[name] = np.array(vals, dtype=object)
            else:
                cols[name] = np.array(vals)
        np.savez_compressed(args.events, **cols)
    print(json.dumps({k: summary[k] for k in
                      ("dataset", "model", "mode", "offered_rate_target_wps",
                       "achieved_rate_wps", "service_ratio",
                       "queue_drop_ratio", "measured_events")}, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
