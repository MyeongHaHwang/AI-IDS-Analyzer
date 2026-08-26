#!/usr/bin/env python3
"""Smoke reproduction profile.

Exercises every major pipeline stage on a synthetic RFC5737 trace, with
no third-party dataset and no recorded artefact required:

  1. synthetic pcap generation;
  2. packet decoding and causal window construction (half-open
     [S, S+L) membership, no future leakage, no empty windows);
  3. flow-feature extraction with the framework feature registry;
  4. fitting a small model plus preprocessor, serialised as a
     ModelBundle (fitted-preprocessor reuse);
  5. open-loop window replay through the bounded tail-drop queue with
     timeout-aware micro-batching, checking the exact accounting
     identities;
  6. a queue-pressure cell that forces tail drops and re-checks the
     identities;
  7. the pcap_full_pipeline mode (live decode -> causal windows ->
     features -> queue -> inference);
  8. table-generation sanity (deterministic related-work table build).

Runs in well under a minute on a laptop-class CPU. Exit code 0 iff all
stages pass. Outputs under outputs/smoke/ (created automatically).
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

import numpy as np  # noqa: E402

OUT = CODE / "outputs" / "smoke"
FAILURES: list[str] = []


def stage(name):
    def deco(fn):
        def wrapper(*a, **k):
            t0 = time.time()
            try:
                r = fn(*a, **k)
                print(f"[smoke] PASS {name} ({time.time()-t0:.1f}s)")
                return r
            except Exception as e:  # noqa: BLE001
                FAILURES.append(f"{name}: {e!r}")
                print(f"[smoke] FAIL {name}: {e!r}")
                return None
        return wrapper
    return deco


@stage("synthetic trace")
def make_trace() -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    pcap = OUT / "synth.pcap"
    subprocess.run([sys.executable, str(CODE / "scripts/make_synth_trace.py"),
                    str(pcap)], check=True, capture_output=True)
    assert pcap.stat().st_size > 1000, "synthetic pcap too small"
    return pcap


@stage("decode + causal windows")
def build_windows(pcap: Path):
    from src.streaming.pipeline import (StreamingWindowManager,
                                        iter_labeled_packets)
    mgr = StreamingWindowManager(causal_v2=True)
    windows = []
    last = None
    for pkt in iter_labeled_packets(pcap, None, fixed_label=("benign", "benign", 0)):
        last = pkt.get_timestamp()
        windows.extend(mgr.add_packet(pkt))
    if last is not None:
        windows.extend(mgr.flush(last))
    assert windows, "no causal windows emitted"
    L = 1.0  # window length (s)
    for w in windows:
        s = w.get_window_start_time()
        ts = [p.get_timestamp() for p in w.get_packets()]
        assert ts, "empty causal window emitted"
        assert all(s <= t < s + L for t in ts), \
            "half-open [S, S+L) membership violated"
    return windows


@stage("feature extraction")
def extract_features(windows):
    from iutils.futils import init_flow_features
    from src.streaming.pipeline import FlowFeatureEncoder

    class Sink:
        def __init__(self):
            self.features = []

        def add_feature(self, f):
            self.features.append(f)

    sink = Sink()
    init_flow_features(sink)
    names = [f.get_name() for f in sink.features][:24]
    assert len(names) >= 8, "flow feature registry too small"
    enc = FlowFeatureEncoder(names)
    X = np.vstack([enc.encode(w) for w in windows]).astype(np.float32)
    assert np.isfinite(X).all(), "non-finite feature values"
    return names, X


@stage("model + fitted preprocessor")
def train_bundle(names, X):
    import joblib
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from src.streaming.pipeline import ModelBundle

    # Synthetic two-class labels derived deterministically from the data
    # (this validates machinery, not detection quality).
    med = np.median(X[:, 0])
    y = np.where(X[:, 0] > med, "attack", "benign")
    if len(set(y)) < 2:
        y[::2] = "attack"
    scaler = StandardScaler().fit(X)
    model = LogisticRegression(max_iter=200, random_state=42)
    model.fit(scaler.transform(X), y)
    bundle = ModelBundle(model_id="smoke-lr", model=model, scaler=scaler,
                         label_encoder=None, feature_names=list(names),
                         benign_label="benign")
    p = OUT / "smoke_bundle.joblib"
    joblib.dump(bundle, p)
    reloaded = joblib.load(p)  # fitted-preprocessor reuse
    a = bundle.predict_batch(X[:16])
    b = reloaded.predict_batch(X[:16])
    assert a == b, "reloaded bundle diverges from fitted bundle"
    return reloaded


def _check_identities(s):
    assert s["scheduled"] == s["admitted"] + s["dropped"], \
        "attempted != admitted + dropped"
    assert s["admitted"] == (s["completed_by_end"] + s["in_service_at_end"]
                             + s["residual_at_end"]), "admission identity"
    assert s["completed_during_drain"] >= 0
    assert s["residual_after_drain"] >= 0
    # drain never improves completion-at-end
    assert s["completion_by_end_ratio"] <= s["final_completion_ratio"] + 1e-12
    for d, v in s["deadline_miss_among_offered"].items():
        assert 0.0 <= v <= 1.0, f"deadline miss ratio out of range at {d}"
    assert s["deadline_miss_among_offered"]["100ms"] >= \
        s["deadline_miss_among_admitted"]["100ms"] * s["admission_ratio"] - 1e-9


@stage("open-loop window replay (micro-batching)")
def replay(bundle, X):
    from src.streaming.openloop import build_rate_schedule, run_open_loop
    sched = build_rate_schedule(n_events=600, rate_wps=1000.0,
                                n_payload=len(X))
    assert sched.hash == build_rate_schedule(600, 1000.0, len(X)).hash, \
        "schedule hash not deterministic"
    r = run_open_loop(bundle=bundle, X=X, labels=None, schedule=sched,
                      queue_capacity=256, mode="window_open_loop_replay",
                      batch_size=8, batch_timeout_ms=5.0,
                      drain_timeout_s=2.0, workdir=OUT / "tmp")
    s = r["summary"]
    _check_identities(s)
    assert s["schedule_hash"] == sched.hash
    assert s["completed_by_end"] > 0, "no events completed"
    assert s["batch"]["n_batches"] > 0
    return s


@stage("queue pressure: bounded capacity + tail drop")
def pressure(bundle, X):
    from src.streaming.openloop import build_rate_schedule, run_open_loop

    class SlowModel:
        def __init__(self, inner):
            self.inner = inner

        def predict(self, x):
            time.sleep(0.004)          # force queue growth
            return self.inner.predict(x)

    import copy
    slow = copy.copy(bundle)
    slow.model = SlowModel(bundle.model)
    sched = build_rate_schedule(n_events=800, rate_wps=4000.0,
                                n_payload=len(X))
    r = run_open_loop(bundle=slow, X=X, labels=None, schedule=sched,
                      queue_capacity=16, mode="window_open_loop_replay",
                      batch_size=1, batch_timeout_ms=None,
                      drain_timeout_s=1.0, workdir=OUT / "tmp")
    s = r["summary"]
    _check_identities(s)
    assert s["dropped"] > 0, "expected tail drops under pressure"
    assert s["admitted"] <= 16 + s["completed_by_end"] + \
        s["completed_during_drain"] + s["in_service_at_end"] + \
        s["residual_after_drain"], "queue bound accounting"
    return s


@stage("pcap_full_pipeline mode")
def full_pipeline(pcap: Path, bundle, n_windows: int):
    from src.streaming.openloop import build_rate_schedule, run_open_loop
    sched = build_rate_schedule(n_events=min(n_windows, 60), rate_wps=200.0,
                                n_payload=max(n_windows, 1))
    r = run_open_loop(bundle=bundle, X=None, labels=None, schedule=sched,
                      queue_capacity=128, mode="pcap_full_pipeline",
                      pcap=pcap, label_file=None, fixed_label=("benign", "benign", 0),
                      feature_names=bundle.feature_names,
                      batch_size=1, batch_timeout_ms=None,
                      drain_timeout_s=2.0, workdir=OUT / "tmp")
    s = r["summary"]
    _check_identities(s)
    assert s["completed_by_end"] + s["completed_during_drain"] > 0, \
        "full pipeline completed nothing"
    return s


@stage("table generation sanity")
def table_sanity():
    env = dict(os.environ, AIIDS_PAPER_DIR=str(OUT / "paper"))
    subprocess.run([sys.executable,
                    str(CODE / "scripts/generate_comnet_relwork_table.py")],
                   check=True, env=env, capture_output=True)
    t = OUT / "paper" / "tables_generated" / "t_relwork.tex"
    assert t.exists() and t.stat().st_size > 200, "t_relwork.tex not built"


def main():
    pcap = make_trace()
    if pcap is None:
        return finish()
    windows = build_windows(pcap)
    if windows is None:
        return finish()
    feats = extract_features(windows)
    if feats is None:
        return finish()
    names, X = feats
    bundle = train_bundle(names, X)
    if bundle is None:
        return finish()
    replay(bundle, X)
    pressure(bundle, X)
    full_pipeline(pcap, bundle, len(windows))
    table_sanity()
    return finish()


def finish():
    print()
    if FAILURES:
        print(f"[smoke] RESULT: FAIL ({len(FAILURES)} stage(s))")
        for f in FAILURES:
            print("  -", f)
        return 1
    print("[smoke] RESULT: PASS (all stages)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
