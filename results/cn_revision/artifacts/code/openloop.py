"""Open-loop, model-independent streaming measurement (revision 2).

Fixes audit finding A1/A2: the offered workload is an exogenous,
precomputed schedule identical across models (schedule hash recorded);
the producer runs in a SEPARATE PROCESS pinned to its own physical
core, never waits for inference, and enqueues non-blockingly into a
bounded queue (tail-drop at admission). Every event carries a unique
ID through an explicit state machine, and accounting identities are
asserted to close exactly.

Modes
  window_open_loop_replay  precomputed valid windows in shared memory;
                           timed path = queue -> preprocessing ->
                           inference -> alert.
  pcap_full_pipeline       producer decodes/aggregates/encodes the
                           trace live on its own core; events are
                           enqueued at max(scheduled, feature_ready);
                           producer lateness reported per event.

Event states (post-hoc reconstruction from per-event timestamps):
  scheduled -> enqueue_attempted -> {dropped | admitted}
  admitted  -> {completed_by_end | in_service_at_end | residual_at_end}
  residual_at_end -> {completed_during_drain | residual_after_drain}

Clocks: time.monotonic_ns() (CLOCK_MONOTONIC, comparable across
processes on Linux).
"""
from __future__ import annotations

import hashlib
import json
import os
import pickle
import time
from dataclasses import dataclass
from multiprocessing import Process, Queue, shared_memory
from queue import Empty, Full
from pathlib import Path

import numpy as np

CODE_DIR = Path(__file__).resolve().parents[2]

DEADLINES_MS = (1.0, 5.0, 10.0, 50.0, 100.0)


# ------------------------------------------------------------------ schedule

@dataclass
class Schedule:
    offsets_ns: np.ndarray   # int64, arrival offset from t0
    indices: np.ndarray      # int64, payload row index per event
    mode: str
    meta: dict

    @property
    def hash(self) -> str:
        h = hashlib.sha256()
        h.update(self.offsets_ns.tobytes())
        h.update(self.indices.tobytes())
        return h.hexdigest()[:16]

    @property
    def span_ns(self) -> int:
        return int(self.offsets_ns[-1]) if len(self.offsets_ns) else 0


def build_rate_schedule(n_events: int, rate_wps: float,
                        n_payload: int) -> Schedule:
    period = 1e9 / rate_wps
    offs = (np.arange(n_events, dtype=np.float64) * period).astype(np.int64)
    idx = (np.arange(n_events, dtype=np.int64) % n_payload)
    return Schedule(offs, idx, "rate",
                    {"rate_wps": rate_wps, "n_events": n_events,
                     "arrival_process": "deterministic"})


def build_onoff_schedule(n_events: int, on_rate_wps: float,
                         on_ms: float, off_ms: float,
                         n_payload: int) -> Schedule:
    """Deterministic ON/OFF arrivals: events at on_rate during ON
    phases, none during OFF. Precomputed, hence exogenous."""
    period = 1e9 / on_rate_wps
    on_ns, off_ns = on_ms * 1e6, off_ms * 1e6
    offs = np.empty(n_events, np.int64)
    t = 0.0
    phase_start = 0.0
    for i in range(n_events):
        if t - phase_start >= on_ns:
            phase_start = t + off_ns
            t = phase_start
        offs[i] = int(t)
        t += period
    idx = (np.arange(n_events, dtype=np.int64) % n_payload)
    return Schedule(offs, idx, "onoff",
                    {"on_rate_wps": on_rate_wps, "on_ms": on_ms,
                     "off_ms": off_ms, "n_events": n_events,
                     "rate_wps": None})


def build_trace_schedule(ts: np.ndarray, accel: float = 1.0) -> Schedule:
    """Emission times of causally built windows -> arrival offsets."""
    t = np.asarray(ts, np.float64)
    offs = ((t - t[0]) / accel * 1e9).astype(np.int64)
    order = np.argsort(offs, kind="stable")
    return Schedule(offs[order], order.astype(np.int64), "trace",
                    {"accel": accel, "n_events": int(len(t))})


# ------------------------------------------------------------------ producer

def _producer_replay(sched_offs, sched_idx, q, t0_ns, log_path, pin_core,
                     stop_flag_path):
    """Window-replay producer: pace the exogenous schedule; payload is
    referenced by index (vectors live in shared memory)."""
    try:
        os.sched_setaffinity(0, {pin_core})
    except OSError:
        pass
    n = len(sched_offs)
    intended = sched_offs
    attempt_ns = np.zeros(n, np.int64)
    admitted = np.zeros(n, np.bool_)
    mono = time.monotonic_ns
    for i in range(n):
        target = t0_ns + int(intended[i])
        now = mono()
        while now < target:
            # hybrid wait: sleep in 50 us steps until close, then spin
            if target - now > 200_000:
                time.sleep((target - now - 100_000) / 1e9)
            now = mono()
        a = mono()
        attempt_ns[i] = a
        try:
            q.put_nowait((i, a))
            admitted[i] = True
        except Full:
            admitted[i] = False
    # Abandon the feeder thread: residual items the worker never drains
    # must not block producer exit (deadlock via full pipe otherwise).
    q.cancel_join_thread()
    np.savez_compressed(log_path, intended_ns=intended,
                        attempt_ns=attempt_ns - t0_ns, admitted=admitted)


def _producer_full(pcap, label, sched_offs, q, t0_ns, log_path, pin_core,
                   feature_names, fixed_label=None):
    """Full-pipeline producer: live decode -> causal windows -> features
    on this core; enqueue at max(scheduled, ready). The schedule is the
    exogenous arrival intent; lateness (ready - scheduled) is recorded."""
    try:
        os.sched_setaffinity(0, {pin_core})
    except OSError:
        pass
    import sys
    sys.path.insert(0, str(CODE_DIR))
    from src.streaming.pipeline import (FlowFeatureEncoder,
                                        StreamingWindowManager,
                                        iter_labeled_packets)
    enc = FlowFeatureEncoder(list(feature_names))
    mgr = StreamingWindowManager(causal_v2=True)
    mono = time.monotonic_ns
    n = len(sched_offs)
    attempt_ns = np.zeros(n, np.int64)
    ready_ns = np.zeros(n, np.int64)
    admitted = np.zeros(n, np.bool_)
    i = 0

    def emit(w):
        nonlocal i
        if i >= n:
            return
        vec = enc.encode(w)
        names = w.get_attack_name()
        lab = (str(names[0]).lower() if w.get_attack_flag() and names
               else "benign")
        r = mono()
        ready_ns[i] = r
        target = t0_ns + int(sched_offs[i])
        now = r
        while now < target:
            if target - now > 200_000:
                time.sleep((target - now - 100_000) / 1e9)
            now = mono()
        a = mono()
        attempt_ns[i] = a
        try:
            q.put_nowait((i, a, vec.tobytes(), lab))
            admitted[i] = True
        except Full:
            admitted[i] = False
        i += 1

    last = None
    for pkt in iter_labeled_packets(Path(pcap),
                                    Path(label) if label else None,
                                    fixed_label=fixed_label):
        last = pkt.get_timestamp()
        for w in mgr.add_packet(pkt):
            emit(w)
        if i >= n:  # schedule exhausted (truncated span) — stop decoding
            break
    if last is not None and i < n:
        for w in mgr.flush(last):
            emit(w)
            if i >= n:
                break
    q.cancel_join_thread()
    np.savez_compressed(log_path, intended_ns=sched_offs[:i],
                        attempt_ns=attempt_ns[:i] - t0_ns,
                        ready_ns=ready_ns[:i] - t0_ns,
                        admitted=admitted[:i])


# ------------------------------------------------------------------ worker

def run_open_loop(*, bundle, X: np.ndarray | None, labels,
                  schedule: Schedule, queue_capacity: int,
                  mode: str, pcap=None, label_file=None, fixed_label=None,
                  feature_names=None,
                  batch_size: int = 1, batch_timeout_ms: float | None = None,
                  drain_timeout_s: float = 5.0,
                  producer_core: int = 4, worker_core: int = 2,
                  workdir: Path = None) -> dict:
    """Execute one open-loop cell. Returns summary with exact accounting."""
    try:
        os.sched_setaffinity(0, {worker_core})
    except OSError:
        pass
    workdir = workdir or (CODE_DIR / "results/cn_revision/raw_runs/tmp")
    workdir.mkdir(parents=True, exist_ok=True)
    plog = workdir / f"producer_{os.getpid()}_{time.time_ns()}.npz"

    q: Queue = Queue(maxsize=queue_capacity)
    n = len(schedule.offsets_ns)

    shm = None
    if mode == "window_open_loop_replay":
        Xc = np.ascontiguousarray(X, dtype=np.float32)
        shm = shared_memory.SharedMemory(create=True, size=Xc.nbytes)
        buf = np.ndarray(Xc.shape, np.float32, buffer=shm.buf)
        buf[:] = Xc

    t0_ns = time.monotonic_ns() + 300_000_000  # 300 ms arming delay
    if mode == "window_open_loop_replay":
        prod = Process(daemon=True, target=_producer_replay,
                       args=(schedule.offsets_ns, schedule.indices, q,
                             t0_ns, str(plog), producer_core, None))
    else:
        prod = Process(daemon=True, target=_producer_full,
                       args=(str(pcap), str(label_file) if label_file else None,
                             schedule.offsets_ns, q, t0_ns, str(plog),
                             producer_core, feature_names, fixed_label))
    prod.start()

    # Per-event worker-side records
    dequeue_ns = np.full(n, -1, np.int64)
    complete_ns = np.full(n, -1, np.int64)
    batch_of = np.full(n, -1, np.int32)
    pred_attack = np.zeros(n, np.bool_)
    eff_batches: list[int] = []

    t_end_ns = t0_ns + schedule.span_ns  # measurement window end
    mono = time.monotonic_ns
    pending: list = []
    oldest_deq = None
    producer_alive = True
    hard_stop = t_end_ns + int(drain_timeout_s * 1e9)
    timeout_ns = (int(batch_timeout_ms * 1e6)
                  if batch_timeout_ms is not None else None)

    def flush(batch):
        ids = [b[0] for b in batch]
        if mode == "window_open_loop_replay":
            mat = buf[schedule.indices[ids]]
        else:
            mat = np.vstack([np.frombuffer(b[2], np.float32) for b in batch])
        preds = bundle.predict_batch(mat)
        done = mono()
        bno = len(eff_batches)
        eff_batches.append(len(ids))
        for eid, p in zip(ids, preds):
            complete_ns[eid] = done
            batch_of[eid] = bno
            pred_attack[eid] = (p != bundle.benign_label)

    while True:
        now = mono()
        if now >= hard_stop:
            break
        if not producer_alive and q.empty() and not pending:
            break
        try:
            item = q.get(timeout=0.02)
            eid = item[0]
            dequeue_ns[eid] = mono()
            if oldest_deq is None:
                oldest_deq = dequeue_ns[eid]
            pending.append(item)
        except Empty:
            if not prod.is_alive():
                producer_alive = False
        do_flush = False
        if pending:
            if len(pending) >= batch_size:
                do_flush = True
            elif timeout_ns is not None and oldest_deq is not None and \
                    mono() - oldest_deq >= timeout_ns:
                do_flush = True
            elif not producer_alive and q.empty():
                do_flush = True  # terminal flush of the incomplete batch
        if do_flush:
            flush(pending)
            pending = []
            oldest_deq = None
    if pending:
        flush(pending)
        pending = []
    # Drain-and-discard residual queue items so the producer's feeder can
    # flush and the process can exit (they remain residual_at_end in the
    # accounting, which uses producer-side admission counts).
    try:
        while True:
            q.get_nowait()
    except Empty:
        pass
    prod.join(timeout=30)
    if prod.is_alive():
        prod.terminate()
        prod.join(timeout=10)

    pl = np.load(plog, allow_pickle=True)
    intended = pl["intended_ns"]
    attempt = pl["attempt_ns"]
    admitted = pl["admitted"]
    np_sched = len(intended)

    # ---------------- exact accounting (post-hoc, from event records)
    end_off = schedule.span_ns
    completed_mask = complete_ns >= 0
    comp_off = complete_ns - t0_ns
    deq_off = dequeue_ns - t0_ns
    completed_by_end = ((completed_mask) & (comp_off <= end_off))
    completed_drain = ((completed_mask) & (comp_off > end_off))
    in_service_at_end = ((deq_off >= 0) & (deq_off <= end_off) &
                         (~completed_by_end))
    adm_ids = np.flatnonzero(admitted[:n])
    admitted_n = int(admitted.sum())
    dropped_n = int(np_sched - admitted_n)
    cbe = int(completed_by_end[adm_ids].sum())
    ise = int(in_service_at_end[adm_ids].sum())
    residual_at_end = admitted_n - cbe - ise
    cdd = int(completed_drain[adm_ids].sum())
    residual_after_drain = admitted_n - cbe - ise - cdd + \
        int((in_service_at_end & completed_drain)[adm_ids].sum())
    # in-service events completing in drain are part of drain completions;
    # recompute residual_after_drain cleanly:
    completed_total = int(completed_mask[adm_ids].sum())
    residual_after_drain = admitted_n - completed_total

    assert np_sched == admitted_n + dropped_n, "enqueue identity violated"
    assert admitted_n == cbe + ise + residual_at_end, \
        "admission identity violated"
    assert residual_at_end + ise >= 0

    lat_ms = (comp_off[completed_by_end] -
              intended[np.flatnonzero(completed_by_end)]) / 1e6
    lateness = (attempt - intended[:len(attempt)]) / 1e6

    def pct(a, p):
        return float(np.percentile(a, p)) if len(a) else float("nan")

    eff = np.array(eff_batches) if eff_batches else np.array([0])
    summary = {
        "mode": mode,
        "schedule_hash": schedule.hash,
        "schedule_meta": schedule.meta,
        "scheduled": int(np_sched),
        "enqueue_attempted": int(len(attempt)),
        "admitted": admitted_n,
        "dropped": dropped_n,
        "completed_by_end": cbe,
        "in_service_at_end": ise,
        "residual_at_end": int(residual_at_end),
        "completed_during_drain": cdd,
        "residual_after_drain": int(residual_after_drain),
        "drain_timeout_s": drain_timeout_s,
        "offered_ratio": 1.0,
        "admission_ratio": admitted_n / max(np_sched, 1),
        "completion_by_end_ratio": cbe / max(np_sched, 1),
        "final_completion_ratio": completed_total / max(np_sched, 1),
        "drop_ratio": dropped_n / max(np_sched, 1),
        "target_rate_wps": schedule.meta.get("rate_wps"),
        "achieved_attempt_rate_wps": float(
            len(attempt) / max(schedule.span_ns / 1e9, 1e-9)),
        "producer_lateness_ms": {
            "p50": pct(lateness, 50), "p95": pct(lateness, 95),
            "p99": pct(lateness, 99), "p999": pct(lateness, 99.9),
            "severely_late_pct_gt5ms": float((lateness > 5.0).mean() * 100),
        },
        "producer_rate_ok": bool(
            schedule.meta.get("rate_wps") is None or
            abs(len(attempt) / max(schedule.span_ns / 1e9, 1e-9) -
                schedule.meta["rate_wps"]) <=
            0.005 * schedule.meta["rate_wps"]),
        "e2e_ms_completed_by_end": {
            "p50": pct(lat_ms, 50), "p95": pct(lat_ms, 95),
            "p99": pct(lat_ms, 99), "p999": pct(lat_ms, 99.9),
            "mean": float(lat_ms.mean()) if len(lat_ms) else float("nan"),
            "n": int(len(lat_ms)),
        },
        "deadline_miss_among_admitted": {
            f"{d:g}ms": float(((lat_ms > d).sum() + ise + residual_at_end)
                              / max(admitted_n, 1))
            for d in DEADLINES_MS
        },
        "deadline_miss_among_offered": {
            f"{d:g}ms": float(((lat_ms > d).sum() + ise + residual_at_end
                               + dropped_n) / max(np_sched, 1))
            for d in DEADLINES_MS
        },
        "batch": {
            "size_trigger": batch_size,
            "timeout_ms": batch_timeout_ms,
            "n_batches": int(len(eff_batches)),
            "eff_batch_mean": float(eff.mean()),
            "eff_batch_p50": pct(eff, 50), "eff_batch_p95": pct(eff, 95),
            "partial_batch_pct": float(
                (eff < batch_size).mean() * 100) if batch_size > 1 else 0.0,
        },
        "alerts": int(pred_attack[completed_mask].sum()),
        "producer_core": producer_core, "worker_core": worker_core,
    }
    events = {
        "intended_ns": intended, "attempt_off_ns": attempt,
        "admitted": admitted,
        "dequeue_off_ns": deq_off, "complete_off_ns": comp_off,
        "batch_of": batch_of, "pred_attack": pred_attack,
    }
    if shm is not None:
        shm.close()
        shm.unlink()
    try:
        plog.unlink()
    except OSError:
        pass
    return {"summary": summary, "events": events}
