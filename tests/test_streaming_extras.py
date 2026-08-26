#!/usr/bin/env python3
"""Additional invariant tests: five-tuple isolation, late packets,
bounded-queue semantics, schedule hashing, micro-batch triggers, and
reproducibility checks (bundle round trip, seed determinism, registry
integrity, invalidated-artefact exclusion).

Run:  python3 tests/test_streaming_extras.py
Complements tests/test_causal_windows.py (causal builder invariants)
and tests/test_submission_invariants.py (recorded-artefact identities).
Exits non-zero on any failure. Dataset-free.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
import time
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

import numpy as np  # noqa: E402

from src.streaming.pipeline import (BoundedQueue, ModelBundle,  # noqa: E402
                                    StreamingWindowManager)
from src.streaming.openloop import (build_onoff_schedule,  # noqa: E402
                                    build_rate_schedule,
                                    build_trace_schedule, run_open_loop)
from tests.test_causal_windows import FakePkt  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append({"test": name, "pass": bool(ok), "detail": str(detail)})
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")


# ----- causal extras -------------------------------------------------

def causal_extras():
    # X1: exact five-tuple isolation — varying any single element of
    # (proto, saddr, sport, daddr, dport) must create a distinct flow.
    variants = [
        dict(), dict(saddr="10.0.0.9"), dict(sport=1001),
        dict(daddr="10.0.0.8"), dict(dport=443), dict(proto=17),
    ]
    m = StreamingWindowManager()
    ws = []
    for v in variants:
        ws += m.add_packet(FakePkt(0.0, **v))
    ws += m.add_packet(FakePkt(2.0))          # crossing emits S=0 windows
    ws += m.flush(2.0)
    at0 = [w for w in ws if abs(w.get_window_start_time() - 0.0) < 1e-9]
    check("X1 exact five-tuple isolation", len(at0) == len(variants),
          f"{len(at0)} windows at S=0 for {len(variants)} distinct tuples")

    # X2: a late out-of-order packet never lands in an already-emitted
    # window (emission is final; late packets go only to open windows).
    m = StreamingWindowManager()
    emitted = list(m.add_packet(FakePkt(0.0)))
    emitted += m.add_packet(FakePkt(2.0))     # S=0 windows emitted here
    before = [(id(w), w.get_num_of_packets("both")) for w in emitted]
    m.add_packet(FakePkt(0.05))               # late arrival
    after = [(id(w), w.get_num_of_packets("both")) for w in emitted]
    check("X2 late packet not retroactively inserted", before == after)


# ----- bounded queue -------------------------------------------------

def queue_tests():
    q = BoundedQueue(capacity=8)
    oks = [q.put(i) for i in range(20)]
    check("Q1 tail-drop admission at capacity",
          sum(oks) == 8 and not any(oks[8:]),
          f"{sum(oks)} admitted of 20 (capacity 8)")
    t0 = time.perf_counter()
    for _ in range(50):
        q.put(None)
    dt = time.perf_counter() - t0
    check("Q2 non-blocking put on full queue", dt < 0.5,
          f"50 rejected puts in {dt*1e3:.1f} ms")
    got = [q.get() for _ in range(8)]
    check("Q3 FIFO order preserved", [g[0] if isinstance(g, tuple) else g
                                      for g in got] == list(range(8))
          or got == list(range(8)), f"got {got[:4]}...")
    q.close()


# ----- schedules -----------------------------------------------------

def schedule_tests():
    a = build_rate_schedule(500, 1000.0, n_payload=100)
    b = build_rate_schedule(500, 1000.0, n_payload=100)
    c = build_rate_schedule(500, 2000.0, n_payload=100)
    check("S1 deterministic rate-schedule hash",
          a.hash == b.hash and a.hash != c.hash,
          f"{a.hash[:12]} vs {c.hash[:12]}")
    # model-independence: the schedule (and hence its hash) is built
    # before and independent of any model — the equality across model
    # cells in the campaign follows from S1 determinism.
    o1 = build_onoff_schedule(400, 2000.0, 50.0, 50.0, 100)
    o2 = build_onoff_schedule(400, 2000.0, 50.0, 50.0, 100)
    check("S2 deterministic ON/OFF schedule hash", o1.hash == o2.hash)
    ts = np.cumsum(np.full(200, 0.001))
    t1 = build_trace_schedule(ts, accel=1.0)
    t2 = build_trace_schedule(ts, accel=2.0)
    check("S3 trace schedule accel compresses span",
          0.4 < t2.span_ns / t1.span_ns < 0.6,
          f"ratio {t2.span_ns / t1.span_ns:.3f}")


# ----- open-loop micro-batch triggers --------------------------------

def _tiny_bundle(n_features=6, seed=42):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(256, n_features)).astype(np.float32)
    y = np.where(X[:, 0] > 0, "attack", "benign")
    sc = StandardScaler().fit(X)
    lr = LogisticRegression(max_iter=200, random_state=seed)
    lr.fit(sc.transform(X), y)
    return ModelBundle(model_id="test-lr", model=lr, scaler=sc,
                       label_encoder=None,
                       feature_names=[f"f{i}" for i in range(n_features)],
                       benign_label="benign"), X


def openloop_tests(workdir: Path):
    bundle, X = _tiny_bundle()
    sched = build_rate_schedule(400, 2000.0, n_payload=len(X))
    r = run_open_loop(bundle=bundle, X=X, labels=None, schedule=sched,
                      queue_capacity=64, mode="window_open_loop_replay",
                      batch_size=4, batch_timeout_ms=5.0,
                      drain_timeout_s=2.0, workdir=workdir)
    s = r["summary"]
    check("O1 attempted = admitted + dropped",
          s["scheduled"] == s["admitted"] + s["dropped"])
    check("O2 admitted = completed+in-service+residual",
          s["admitted"] == s["completed_by_end"] + s["in_service_at_end"]
          + s["residual_at_end"])
    check("O3 drain never improves completion-by-end",
          s["completion_by_end_ratio"] <= s["final_completion_ratio"] + 1e-12)
    check("O4 schedule hash recorded and matches",
          s["schedule_hash"] == sched.hash)
    check("O5 size trigger produces multi-event batches",
          s["batch"]["eff_batch_mean"] > 1.0,
          f"eff mean {s['batch']['eff_batch_mean']:.2f}")
    miss_a = s["deadline_miss_among_admitted"]["100ms"]
    miss_o = s["deadline_miss_among_offered"]["100ms"]
    check("O6 deadline denominators ordered",
          0.0 <= miss_a <= 1.0 and 0.0 <= miss_o <= 1.0
          and miss_o >= miss_a * s["admission_ratio"] - 1e-9)

    # timeout trigger: large batch size, slow trickle rate — batches
    # must flush on the 3 ms timer (partial batches dominate).
    sched2 = build_rate_schedule(120, 300.0, n_payload=len(X))
    r2 = run_open_loop(bundle=bundle, X=X, labels=None, schedule=sched2,
                       queue_capacity=64, mode="window_open_loop_replay",
                       batch_size=64, batch_timeout_ms=3.0,
                       drain_timeout_s=2.0, workdir=workdir)
    s2 = r2["summary"]
    check("O7 timeout trigger flushes partial batches",
          s2["batch"]["n_batches"] > 2
          and s2["batch"]["partial_batch_pct"] > 50.0,
          f"{s2['batch']['n_batches']} batches, "
          f"{s2['batch']['partial_batch_pct']:.0f}% partial")
    check("O8 terminal partial batch accounted",
          s2["admitted"] == s2["completed_by_end"]
          + s2["in_service_at_end"] + s2["residual_at_end"])


# ----- producer-coupled baseline harness (run_cell) ------------------

def run_cell_tests():
    from src.streaming.pipeline import run_cell
    bundle, X = _tiny_bundle()
    labels = ["benign"] * len(X)
    for arrival, extra in (("deterministic", {}),
                           ("onoff", {"onoff_on_ms": 100.0,
                                      "onoff_off_ms": 100.0,
                                      "onoff_scale": 2.0})):
        r = run_cell(bundle=bundle, windows_source=(X, labels),
                     mode="rate", offered_rate=800.0, accel=1.0,
                     queue_capacity=64, duration_sec=1.2,
                     warmup_sec=0.2, batch_size=4,
                     arrival_process=arrival, **extra)
        s = r["summary"]
        ok = (s["served"] <= s["arrived"]
              and 0.0 <= s["service_ratio"] <= 1.0
              and s["queue"]["queue_drops"] >= 0
              and all(0.0 <= v <= 1.0
                      for v in s["deadline_miss_ratio"].values()
                      if v == v))
        check(f"B1 baseline harness accounting ({arrival})", ok,
              f"served {s['served']}/{s['arrived']}")


# ----- reproducibility ----------------------------------------------

def repro_tests(workdir: Path):
    import joblib
    bundle, X = _tiny_bundle()
    p = workdir / "bundle_roundtrip.joblib"
    joblib.dump(bundle, p)
    re = joblib.load(p)
    check("R1 model-bundle serialisation round trip",
          bundle.predict_batch(X[:32]) == re.predict_batch(X[:32]))
    check("R2 fitted scaler reused (stats identical)",
          np.allclose(bundle.scaler.mean_, re.scaler.mean_)
          and np.allclose(bundle.scaler.scale_, re.scaler.scale_))
    b2, _ = _tiny_bundle(seed=42)
    check("R3 seed determinism (same seed, same fit)",
          np.allclose(bundle.model.coef_, b2.model.coef_))
    import yaml
    cfg = yaml.safe_load((CODE / "mirai.yaml").read_text())
    check("R4 config round trip",
          yaml.safe_load(yaml.safe_dump(cfg)) == cfg)

    reg = json.loads((CODE / "results" /
                      "published_results_registry.json").read_text())
    missing = [a["path"] for g in reg["experiment_groups"].values()
               for a in g.get("artifacts", [])
               if a.get("exists") and not (CODE / a["path"]).exists()]
    check("R5 registry artefact paths all exist", not missing,
          missing[:3] if missing else "")

    forbidden = ["streaming_stress.csv", "multi_budget_streaming.csv"]
    present = [f for f in forbidden if list(CODE.rglob(f))]
    present += [str(p) for p in CODE.rglob("*-paper-realtime.json")]
    check("R6 invalidated artefacts excluded", not present, present[:3])

    lines = (CODE / "artefacts" /
             "checksums.sha256").read_text().splitlines()
    bad = 0
    for line in lines[:10]:
        digest, rel = line.split(maxsplit=1)
        rel = rel.lstrip("*")
        h = hashlib.sha256((CODE / rel).read_bytes()).hexdigest()
        if h != digest:
            bad += 1
    check("R7 checksum manifest spot-check (first 10)", bad == 0,
          f"{len(lines)} lines total")

    sys.path.insert(0, str(CODE / "scripts"))
    import build_component_inventory as bci
    disk = json.loads((CODE / "metadata" /
                       "component_inventory.json").read_text())
    fresh = bci.build()
    same = all(disk[k] == fresh[k] for k in
               ("framework_classifiers", "extension_models",
                "total_model_backends", "packet_features",
                "flow_features", "metrics", "datasets"))
    check("R8 component inventory current", same)


def main() -> int:
    workdir = CODE / "outputs" / "tests"
    workdir.mkdir(parents=True, exist_ok=True)
    causal_extras()
    queue_tests()
    schedule_tests()
    openloop_tests(workdir)
    run_cell_tests()
    repro_tests(workdir)
    n_fail = sum(1 for r in RESULTS if not r["pass"])
    out = workdir / "streaming_extras_results.json"
    out.write_text(json.dumps(RESULTS, indent=1))
    print(f"\n{'ALL PASS' if n_fail == 0 else f'{n_fail} FAILURES'} "
          f"({len(RESULTS)} checks)")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
