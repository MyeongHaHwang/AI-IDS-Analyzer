"""Measured end-to-end streaming NIDS pipeline.

Connected chain:  PCAP/PCAPNG -> packet decode (dpkt full L4 parse)
  -> per-flow sliding-window aggregation (framework semantics)
  -> flow-feature extraction (framework Feature classes)
  -> preprocessing (the SAME fitted objects used at training time)
  -> model inference -> bounded FIFO queue -> alert output.

Terminology (used consistently in artefacts and the paper):
  offered rate       arrivals presented to the pipeline per second
  achieved rate      windows actually serviced per second
  queue drop         window discarded because the bounded queue was full
  deadline miss      serviced window whose end-to-end latency exceeded a
                     budget (computed post-hoc; never called a drop)
  service ratio      served / arrived
  component latency  per-stage cost measured inside this pipeline
  end-to-end latency alert_emit_wall - window_arrival_wall

Replay modes
  trace   original packet timestamps, optional acceleration factor
          (accelerated replay preserves the trace's burst structure)
  rate    controlled offered-rate replay of pipeline-pre-extracted
          windows (Poisson or deterministic arrivals) -- labelled
          'window-replay' because packet decode / windowing / feature
          extraction are NOT on the timed path in this mode
  onoff   documented ON/OFF arrival model calibrated from the trace

Every event is recorded individually; summaries are derived from the
event log, never hand-entered.
"""
from __future__ import annotations

import json
import os
import socket as _socket
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

CODE_DIR = Path(__file__).resolve().parents[2]
import sys
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import dpkt

from definitions.packet import Packet
from definitions.flow import Flow

DEADLINE_BUDGETS_MS = (1.0, 5.0, 10.0, 50.0, 100.0)


# --------------------------------------------------------------------------
# Packet decode (parser mode: dpkt_full_parse_l4 — the pipeline parser)
# --------------------------------------------------------------------------

def open_pcap_reader(path: Path):
    """Return (reader, container_format). Handles pcap and pcapng."""
    f = path.open("rb")
    magic = f.read(4)
    f.seek(0)
    if magic == b"\x0a\x0d\x0d\x0a":
        return dpkt.pcapng.Reader(f), "pcapng"
    return dpkt.pcap.Reader(f), "pcap"


def decode_packet(ts: float, buf: bytes):
    """dpkt full Ethernet/IP/L4 parse -> framework Packet, or None."""
    try:
        eth = dpkt.ethernet.Ethernet(buf)
    except Exception:
        return None
    ip = eth.data
    if not isinstance(ip, dpkt.ip.IP):
        return None
    proto = ip.p
    if proto == 6:
        if not isinstance(ip.data, dpkt.tcp.TCP):
            return None
        trans = ip.data
    elif proto == 17:
        if not isinstance(ip.data, dpkt.udp.UDP):
            return None
        trans = ip.data
    elif proto == 1:
        trans = None
    else:
        return None
    return Packet(float(ts), eth, ip, trans, len(buf))


def parse_label_file(lname: Path) -> dict:
    """Mirai-style .label: idx,...,attack_name,attack_step,attack_flag."""
    out = {}
    with lname.open() as f:
        for line in f:
            parts = line.strip().split(",")
            try:
                out[int(parts[0])] = (parts[-3], parts[-2], int(parts[-1]))
            except (ValueError, IndexError):
                continue
    return out


def iter_labeled_packets(pcap_path: Path, label_path: Path | None,
                         fixed_label: tuple | None = None,
                         max_packets: int | None = None):
    """Yield framework Packet objects with attack labels attached.

    fixed_label=(name, step, flag) labels every packet identically
    (per-trace labelling, e.g. UNSW-MG24 attack captures).
    """
    labels = parse_label_file(label_path) if label_path else None
    reader, _fmt = open_pcap_reader(pcap_path)
    num = 0
    yielded = 0
    for ts, buf in reader:
        num += 1
        pkt = decode_packet(ts, buf)
        if pkt is None:
            continue
        if labels is not None:
            name, step, flag = labels.get(num, ("benign", "benign", 0))
        elif fixed_label is not None:
            name, step, flag = fixed_label
        else:
            name, step, flag = ("benign", "benign", 0)
        pkt.set_attack_flag(flag)
        pkt.set_attack_step(step)
        pkt.set_attack_name(name)
        yield pkt
        yielded += 1
        if max_packets and yielded >= max_packets:
            break


# --------------------------------------------------------------------------
# Incremental sliding-window manager (framework semantics, streamed)
# --------------------------------------------------------------------------

class StreamingWindowManager:
    """Incremental re-implementation of NetworkWindowManager.

    Semantics preserved exactly: flows keyed by the *exact* 5-tuple (no
    direction normalisation — replies form their own flow, as in the
    batch manager); a window for flow F at window_start S is
    Flow.get_window(S, L); S advances by the sliding interval from the
    first packet timestamp. A window is emitted once the trace clock
    passes S+L (complete windows). Remaining window starts are flushed
    at end-of-trace (mirrors the batch manager's tail windows).

    Windows are timeout-bounded: a flow idle since before S can never
    contribute again and is pruned (documented idle timeout = window
    length; equivalent to the batch semantics because get_window returns
    None for such flows).
    """

    def __init__(self, window_length_ms: int = 1000,
                 sliding_interval_ms: int = 100, causal_v2: bool = True):
        """causal_v2=True (default, revision 2): windows contain exactly
        the packets with ts in the half-open interval [S, S+L); empty
        windows are not emitted. This fixes two legacy defects of
        Flow.get_window (end-inclusive selection combined with an
        end_idx=-1 sentinel that silently drops the final packet of a
        slice, which can emit empty windows). causal_v2=False
        reproduces the legacy slicing byte-for-byte for audit runs."""
        self.window_length = window_length_ms / 1000.0
        self.interval = sliding_interval_ms / 1000.0
        self.causal_v2 = causal_v2
        self.flows: dict[tuple, Flow] = {}
        self.next_window_start: float | None = None
        self.packet_to_flow = 0  # packets successfully mapped to a flow

    def add_packet(self, pkt) -> list:
        """Feed one packet (trace order); return windows completed
        strictly before this packet's timestamp."""
        ts = pkt.get_timestamp()
        if self.next_window_start is None:
            self.next_window_start = ts
        emitted = []
        # Emit every window whose [S, S+L) fully precedes ts.
        while self.next_window_start + self.window_length <= ts:
            emitted.extend(self._emit(self.next_window_start))
            self._prune(self.next_window_start)
            self.next_window_start += self.interval
        key = pkt.get_each_flow_info()
        flow = self.flows.get(key)
        if flow is None:
            protocol, saddr, sport, daddr, dport = key
            flow = Flow(protocol, saddr, sport, daddr, dport)
            self.flows[key] = flow
        flow.add_packet(pkt)
        self.packet_to_flow += 1
        return emitted

    def flush(self, last_ts: float) -> list:
        emitted = []
        if self.next_window_start is None:
            return emitted
        while self.next_window_start < last_ts:
            emitted.extend(self._emit(self.next_window_start))
            self.next_window_start += self.interval
        return emitted

    def _emit(self, window_start: float) -> list:
        out = []
        if not self.causal_v2:
            for flow in self.flows.values():
                w = flow.get_window(window_start, self.window_length)
                if w is not None:
                    out.append(w)
            return out
        from definitions.network_window import NetworkWindow
        end = window_start + self.window_length
        for flow in self.flows.values():
            sel = [p for p in flow.packets["forward"]
                   if window_start <= p.get_timestamp() < end]
            selb = [p for p in flow.packets["backward"]
                    if window_start <= p.get_timestamp() < end]
            if not sel and not selb:
                continue  # never emit empty windows
            w = NetworkWindow(flow.protocol, flow.saddr, flow.sport,
                              flow.daddr, flow.dport, self.window_length)
            w.set_packets("forward", sorted(sel, key=lambda p: p.get_timestamp()))
            w.set_packets("backward", sorted(selb, key=lambda p: p.get_timestamp()))
            w.set_times(window_start, end)
            out.append(w)
        return out

    def _prune(self, before: float) -> None:
        dead = [k for k, fl in self.flows.items() if fl.last_timestamp < before]
        for k in dead:
            del self.flows[k]
        # Old packets can never appear in a future window.
        for fl in self.flows.values():
            fl.packets["forward"] = [p for p in fl.packets["forward"]
                                     if p.get_timestamp() >= before]
            fl.packets["backward"] = [p for p in fl.packets["backward"]
                                      if p.get_timestamp() >= before]


# --------------------------------------------------------------------------
# Flow-feature encoding (framework Feature classes, exact fidelity)
# --------------------------------------------------------------------------

class FlowFeatureEncoder:
    """Compute the framework's flow features on a NetworkWindow and emit
    the vector in the exact column order the model was trained on."""

    def __init__(self, feature_names: list[str]):
        from iutils.futils import init_flow_features

        class _Sink:
            def __init__(self):
                self.features = []

            def add_feature(self, feature):
                self.features.append(feature)

        sink = _Sink()
        # init_flow_features consults a conf dict via add_feature in the
        # framework; here we accept every registered feature and select
        # by name below.
        try:
            init_flow_features(sink)
        except Exception:
            # Registry variant that expects .conf: provide permissive conf
            class _ConfSink(_Sink):
                def __init__(self):
                    super().__init__()

                def add_feature(self, feature):  # noqa: D401
                    self.features.append(feature)
            sink = _ConfSink()
            init_flow_features(sink)
        by_name = {f.get_name(): f for f in sink.features}
        missing = [n for n in feature_names if n not in by_name]
        if missing:
            raise KeyError(f"Features not in registry: {missing}")
        self.ordered = [(n, by_name[n]) for n in feature_names]
        self.feature_names = list(feature_names)

    def encode(self, window) -> np.ndarray:
        for _n, f in self.ordered:
            f.extract_feature(window)
        stat = window.stat
        vec = np.empty(len(self.ordered), dtype=np.float32)
        for i, (n, _f) in enumerate(self.ordered):
            v = stat.get(n, 0.0)
            try:
                fv = float(v)
            except (TypeError, ValueError):
                fv = 0.0
            if not np.isfinite(fv):
                fv = 0.0
            vec[i] = fv
        return vec


# --------------------------------------------------------------------------
# Bounded queue
# --------------------------------------------------------------------------

class BoundedQueue:
    """Finite FIFO queue, tail-drop, single lock.

    capacity      maximum queued items (documented per experiment)
    discipline    FCFS
    drop policy   tail-drop (arriving item discarded when full)
    back-pressure none — the sensor never blocks the network
    """

    def __init__(self, capacity: int):
        self.capacity = capacity
        self._q = deque()
        self._lock = threading.Lock()
        self._not_empty = threading.Condition(self._lock)
        self.drops = 0
        self.enqueued = 0
        self.max_backlog = 0
        self._backlog_sum = 0
        self._backlog_samples = 0
        self.closed = False

    def put(self, item) -> bool:
        with self._lock:
            depth = len(self._q)
            self._backlog_sum += depth
            self._backlog_samples += 1
            if depth >= self.capacity:
                self.drops += 1
                return False
            self._q.append(item)
            self.enqueued += 1
            if depth + 1 > self.max_backlog:
                self.max_backlog = depth + 1
            self._not_empty.notify()
            return True

    def get(self, timeout: float = 0.1):
        with self._not_empty:
            if not self._q:
                self._not_empty.wait(timeout)
            if self._q:
                return self._q.popleft()
            return None

    def close(self):
        with self._lock:
            self.closed = True
            self._not_empty.notify_all()

    def stats(self) -> dict:
        with self._lock:
            return {
                "capacity": self.capacity,
                "queue_drops": self.drops,
                "enqueued": self.enqueued,
                "max_backlog": self.max_backlog,
                "mean_backlog": (self._backlog_sum / self._backlog_samples
                                 if self._backlog_samples else 0.0),
                "residual_backlog": len(self._q),
            }


# --------------------------------------------------------------------------
# Model bundle
# --------------------------------------------------------------------------

@dataclass
class ModelBundle:
    model_id: str
    model: object
    scaler: object | None
    label_encoder: object | None
    feature_names: list[str]
    benign_label: str = "benign"
    meta: dict = field(default_factory=dict)

    def predict_one(self, vec: np.ndarray):
        x = vec.reshape(1, -1)
        if self.scaler is not None:
            x = self.scaler.transform(x)
        y = self.model.predict(x)
        if self.label_encoder is not None:
            y = self.label_encoder.inverse_transform(y.astype(int))
        return str(y[0])

    def predict_batch(self, mat: np.ndarray):
        x = mat
        if self.scaler is not None:
            x = self.scaler.transform(x)
        y = self.model.predict(x)
        if self.label_encoder is not None:
            y = self.label_encoder.inverse_transform(
                np.asarray(y).astype(int).ravel())
        # CatBoost returns shape (n, 1); flatten before stringifying.
        return [str(v) for v in np.asarray(y).reshape(-1)]


# --------------------------------------------------------------------------
# Event record
# --------------------------------------------------------------------------

EVENT_FIELDS = [
    "window_id", "arrival_wall", "enqueue_wall", "dequeue_wall",
    "alert_wall", "feature_ms", "queue_wait_ms", "preprocess_infer_ms",
    "e2e_ms", "batch_size", "true_label", "pred_label", "is_alert",
    "in_warmup", "dropped",
]


class Recorder:
    def __init__(self):
        self.rows: list[tuple] = []
        self._lock = threading.Lock()

    def add(self, *row):
        with self._lock:
            self.rows.append(row)


# --------------------------------------------------------------------------
# End-to-end run (one cell)
# --------------------------------------------------------------------------

def run_cell(*, bundle: ModelBundle, windows_source, mode: str,
             offered_rate: float | None, accel: float,
             queue_capacity: int, duration_sec: float, warmup_sec: float,
             batch_size: int = 1, workers: int = 1,
             arrival_process: str = "deterministic",
             onoff_on_ms: float = 400.0, onoff_off_ms: float = 600.0,
             onoff_scale: float = 2.5,
             seed: int = 42) -> dict:
    """Run one measured streaming cell and return its summary dict.

    windows_source:
      mode 'trace'  -> callable yielding (trace_ts, window, true_label)
                       in trace order (live pcap chain, features timed
                       inside the producer)
      mode 'rate'/'onoff' -> (X matrix, labels list) pre-extracted by
                       the same pipeline (window-replay)
    """
    import psutil

    q = BoundedQueue(queue_capacity)
    rec = Recorder()
    stop_flag = threading.Event()
    proc = psutil.Process()
    cpu_samples: list[float] = []

    def cpu_monitor():
        proc.cpu_percent(None)
        while not stop_flag.is_set():
            time.sleep(0.5)
            cpu_samples.append(proc.cpu_percent(None))

    served = 0
    alerts = 0

    def worker_loop():
        # Micro-batch semantics: the worker accumulates up to batch_size
        # windows with NO batch timeout (so the measured accumulation
        # delay is directly comparable to the analytical (B-1)/R term);
        # a partial batch is flushed only when the run stops.
        nonlocal served, alerts
        pending: list = []
        while True:
            item = q.get(timeout=0.05)
            if item is not None:
                pending.append(item)
                while len(pending) < batch_size:
                    nxt = q.get(timeout=0.0)
                    if nxt is None:
                        break
                    pending.append(nxt)
            if not pending:
                if stop_flag.is_set() and q.stats()["residual_backlog"] == 0:
                    break
                continue
            if len(pending) < batch_size and not stop_flag.is_set():
                continue  # keep accumulating (no batch timeout)
            batch = pending
            pending = []
            t_dq = time.perf_counter()
            mat = np.vstack([b[2] for b in batch])
            preds = bundle.predict_batch(mat)
            t_done = time.perf_counter()
            infer_ms = (t_done - t_dq) * 1000.0
            for (wid, arr_w, vec, feat_ms, enq_w, tlab, warm), pred in zip(batch, preds):
                is_alert = pred != bundle.benign_label
                served += 1
                if is_alert:
                    alerts += 1
                rec.add(wid, arr_w, enq_w, t_dq, t_done, feat_ms,
                        (t_dq - enq_w) * 1000.0, infer_ms / len(batch),
                        (t_done - arr_w) * 1000.0, len(batch), tlab, pred,
                        is_alert, warm, False)

    workers_t = [threading.Thread(target=worker_loop, daemon=True)
                 for _ in range(workers)]
    mon = threading.Thread(target=cpu_monitor, daemon=True)
    mon.start()
    for w in workers_t:
        w.start()

    arrived = 0
    t_start = time.perf_counter()
    t_end = t_start + warmup_sec + duration_sec
    rng = np.random.default_rng(seed)

    def label_of(window) -> str:
        names = window.get_attack_name()
        if window.get_attack_flag() and names:
            return str(names[0]).lower()
        return "benign"

    if mode == "trace":
        gen = windows_source()
        first_ts = None
        wid = 0
        for trace_ts, window, feat_ms, tlab in gen:
            now = time.perf_counter()
            if now >= t_end:
                break
            if first_ts is None:
                first_ts = trace_ts
            sched = t_start + (trace_ts - first_ts) / accel
            delay = sched - now
            if delay > 0:
                time.sleep(delay)
            arr_wall = max(sched, now)
            warm = (arr_wall - t_start) < warmup_sec
            arrived += 1
            ok = q.put((wid, arr_wall, window, feat_ms, time.perf_counter(),
                        tlab, warm))
            if not ok:
                rec.add(wid, arr_wall, np.nan, np.nan, np.nan, feat_ms,
                        np.nan, np.nan, np.nan, 0, tlab, "", False, warm, True)
            wid += 1
    else:
        X, labels = windows_source
        n = len(labels)
        period = 1.0 / offered_rate
        wid = 0
        next_arr = t_start
        on_phase = True
        phase_end = t_start + onoff_on_ms / 1000.0
        while True:
            now = time.perf_counter()
            if now >= t_end:
                break
            if mode == "onoff":
                if now >= phase_end:
                    on_phase = not on_phase
                    phase_end = now + (onoff_on_ms if on_phase
                                       else onoff_off_ms) / 1000.0
                cur_rate = offered_rate * onoff_scale if on_phase else 0.0
                if cur_rate <= 0:
                    time.sleep(min(0.001, phase_end - now))
                    continue
                cur_period = 1.0 / cur_rate
            else:
                cur_period = (rng.exponential(period)
                              if arrival_process == "poisson" else period)
            if now < next_arr:
                dt = next_arr - now
                if dt > 0.0002:
                    time.sleep(dt - 0.0001)
                continue
            i = wid % n
            arr_wall = next_arr
            warm = (arr_wall - t_start) < warmup_sec
            arrived += 1
            ok = q.put((wid, arr_wall, X[i], 0.0, time.perf_counter(),
                        labels[i], warm))
            if not ok:
                rec.add(wid, arr_wall, np.nan, np.nan, np.nan, 0.0, np.nan,
                        np.nan, np.nan, 0, labels[i], "", False, warm, True)
            wid += 1
            next_arr = arr_wall + cur_period

    t_prod_done = time.perf_counter()
    stop_flag.set()
    # Give workers a bounded drain opportunity, then snapshot residual.
    deadline = time.perf_counter() + 2.0
    while time.perf_counter() < deadline and q.stats()["residual_backlog"] > 0:
        time.sleep(0.05)
    q.close()
    for w in workers_t:
        w.join(timeout=2.0)
    run_wall = time.perf_counter() - t_start

    qs = q.stats()
    rows = rec.rows
    import numpy as _np
    dropped_rows = [r for r in rows if r[14]]
    ok_rows = [r for r in rows if not r[14] and not r[13]]  # measured, post-warmup
    e2e = _np.array([r[8] for r in ok_rows], dtype=float)
    qwait = _np.array([r[6] for r in ok_rows], dtype=float)
    infer = _np.array([r[7] for r in ok_rows], dtype=float)
    feat = _np.array([r[5] for r in ok_rows], dtype=float)

    def pct(a, p):
        return float(_np.percentile(a, p)) if a.size else float("nan")

    meas_dur = duration_sec
    summary = {
        "mode": mode,
        "arrival_process": arrival_process if mode == "rate" else mode,
        "offered_rate_target_wps": offered_rate,
        "accel": accel,
        "queue_capacity": queue_capacity,
        "batch_size": batch_size,
        "workers": workers,
        "duration_sec": duration_sec,
        "warmup_sec": warmup_sec,
        "run_wall_sec": run_wall,
        "arrived": arrived,
        "offered_rate_achieved_wps": arrived / max(run_wall, 1e-9),
        "served": served,
        "achieved_rate_wps": served / max(run_wall, 1e-9),
        "service_ratio": served / max(arrived, 1),
        "alerts": alerts,
        "predictions": served,
        "queue": qs,
        "queue_drop_ratio": qs["queue_drops"] / max(arrived, 1),
        "measured_events": int(e2e.size),
        "latency_ms": {
            "e2e_p50": pct(e2e, 50), "e2e_p95": pct(e2e, 95),
            "e2e_p99": pct(e2e, 99), "e2e_p999": pct(e2e, 99.9),
            "e2e_mean": float(e2e.mean()) if e2e.size else float("nan"),
            "queue_wait_p50": pct(qwait, 50), "queue_wait_p99": pct(qwait, 99),
            "infer_p50": pct(infer, 50), "infer_p99": pct(infer, 99),
            "feature_p50": pct(feat, 50), "feature_p99": pct(feat, 99),
        },
        "deadline_miss_ratio": {
            f"{b:g}ms": float((e2e > b).mean()) if e2e.size else float("nan")
            for b in DEADLINE_BUDGETS_MS
        },
        "cpu_percent_mean": float(_np.mean(cpu_samples)) if cpu_samples else None,
        "cpu_percent_max": float(_np.max(cpu_samples)) if cpu_samples else None,
        "seed": seed,
    }
    return {"summary": summary, "rows": rows}


def peak_rss_bytes() -> int:
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
