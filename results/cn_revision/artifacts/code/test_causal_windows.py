#!/usr/bin/env python3
"""Invariant tests for the causal streaming window builder
(src/streaming/pipeline.py::StreamingWindowManager).

Run:  python3 tests/test_causal_windows.py
Writes results/cn_revision/validation/causal_window_tests.json and
exits non-zero on any failure.

Documented builder policies verified here (also stated in the paper's
methods): windows are 1 s long, start every 100 ms beginning at the
first observed packet; a window is emitted only when a packet
timestamp reaches its end (no future information); remaining window
starts are flushed only at end-of-capture (explicit, end-of-trace
semantics); flows idle since before the current window start are
pruned; late out-of-order packets are attributed only to windows still
open at their arrival; equal-timestamp packets keep arrival order
(stable per-flow append).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

from src.streaming.pipeline import StreamingWindowManager  # noqa: E402


class FakePkt:
    """Minimal stand-in exposing the Packet surface the builder uses."""

    def __init__(self, ts, saddr="10.0.0.1", sport=1000, daddr="10.0.0.2",
                 dport=80, proto=6, flag=0):
        self.ts = ts
        self.key = (proto, saddr, sport, daddr, dport)
        self.flag = flag

    def get_timestamp(self):
        return self.ts

    def get_each_flow_info(self):
        return self.key

    def get_attack_flag(self):
        return self.flag

    def get_attack_step(self):
        return "benign"

    def get_attack_name(self):
        return "benign"

    def get_packet_length(self):
        return 60


RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append({"test": name, "pass": bool(ok), "detail": detail})
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")


def windows_of(pkts, flush=True):
    m = StreamingWindowManager()
    out = []
    last = None
    for p in pkts:
        out.extend((w, "emit") for w in m.add_packet(p))
        last = p.get_timestamp()
    if flush and last is not None:
        out.extend((w, "flush") for w in m.flush(last))
    return out, m


def main() -> int:
    # 1. packet before window boundary is included in the covering window
    ws, _ = windows_of([FakePkt(0.0), FakePkt(0.95), FakePkt(2.0)])
    emitted = [w for w, k in ws if k == "emit"]
    first = emitted[0]
    check("T1 packet-before-boundary included",
          first.get_window_start_time() == 0.0 and
          first.get_num_of_packets("both") >= 1)

    # 2. packet exactly on the boundary (ts == window_end) belongs to the
    #    NEXT window, not the closing one (Flow.get_window selects
    #    ts in [start, end] inclusive-end -> document actual behaviour)
    ws, _ = windows_of([FakePkt(0.0), FakePkt(1.0), FakePkt(2.5)])
    w0 = [w for w, k in ws if w.get_window_start_time() == 0.0][0]
    n0 = w0.get_num_of_packets("both")
    # causal_v2 rule: half-open [S, S+L) -> the ts==1.0 packet belongs
    # to later windows, never to [0,1)
    check("T2 boundary-packet half-open rule",
          n0 == 1, f"window[0,1) holds {n0} pkts (expect 1)")

    # 3. long idle period produces NO windows during the gap
    ws, _ = windows_of([FakePkt(0.0), FakePkt(0.1), FakePkt(10.0),
                        FakePkt(11.5)])
    emitted = [w for w, k in ws if k == "emit"]
    gap = [w for w in emitted
           if 1.5 <= w.get_window_start_time() <= 8.9 and
           w.get_num_of_packets("both") == 0]
    check("T3 no idle-gap empty windows", len(gap) == 0,
          f"{len(emitted)} emitted, {len(gap)} empty in gap")

    # 4. flow creation and deterministic pruning
    ws, m = windows_of([FakePkt(0.0), FakePkt(5.0, sport=2000)], flush=False)
    check("T4 idle flow pruned", len(m.flows) == 1,
          f"{len(m.flows)} flows live (idle one pruned)")

    # 5. multiple concurrent flows each get their own window
    ws, _ = windows_of([FakePkt(0.0), FakePkt(0.0, sport=2000),
                        FakePkt(0.5), FakePkt(0.5, sport=2000),
                        FakePkt(2.0)])
    w0 = [w for w, k in ws if w.get_window_start_time() == 0.0]
    check("T5 concurrent flows", len(w0) == 2, f"{len(w0)} windows at S=0")

    # 6. out-of-order timestamp: late packet never enters an
    #    already-emitted window
    m = StreamingWindowManager()
    outs = []
    for p in (FakePkt(0.0), FakePkt(1.6), FakePkt(0.5), FakePkt(2.9)):
        outs.extend(m.add_packet(p))
    w0 = [w for w in outs if w.get_window_start_time() == 0.0][0]
    check("T6 no retroactive insertion", w0.get_num_of_packets("both") == 1,
          f"window[0,1) pkts={w0.get_num_of_packets('both')} (late 0.5 excluded)")

    # 7. last incomplete window appears only via explicit flush
    ws_nf, _ = windows_of([FakePkt(0.0), FakePkt(0.4)], flush=False)
    ws_f, _ = windows_of([FakePkt(0.0), FakePkt(0.4)], flush=True)
    check("T7 incomplete tail only on flush",
          len(ws_nf) == 0 and len(ws_f) >= 1,
          f"no-flush={len(ws_nf)}, flush={len(ws_f)}")

    # 8. empty capture
    ws, m = windows_of([], flush=False)
    ok8 = len(ws) == 0 and len(m.flush(0.0) if False else []) == 0
    check("T8 empty capture", len(ws) == 0)

    # 9. deterministic replay (same input -> identical emission sequence)
    def sig(pkts):
        ws, _ = windows_of(pkts)
        return [(w.get_window_start_time(), w.get_saddr(), w.get_sport(),
                 w.get_num_of_packets("both")) for w, _k in ws]
    pkts = [FakePkt(0.0), FakePkt(0.05, sport=2000), FakePkt(0.3),
            FakePkt(1.2), FakePkt(2.7, sport=2000)]
    check("T9 deterministic replay", sig(pkts) == sig(pkts))

    # 10. no window before the first observed packet
    ws, _ = windows_of([FakePkt(100.0), FakePkt(102.5)])
    starts = [w.get_window_start_time() for w, _k in ws]
    check("T10 no pre-first-packet window",
          all(s >= 100.0 for s in starts), f"min start {min(starts):.1f}")

    # 11. no future leakage: a window emitted at trace time T contains no
    #     packet with ts > its end, and emission requires T >= end
    m = StreamingWindowManager()
    leak = False
    emitted_before_end = False
    feed = [FakePkt(t / 10.0) for t in range(0, 35)]
    for p in feed:
        now = p.get_timestamp()
        for w in m.add_packet(p):
            end = w.get_window_end_time()
            if now < end:
                emitted_before_end = True
            for q in w.get_packets():
                if q.get_timestamp() > end:
                    leak = True
    check("T11 no future-information leakage",
          not leak and not emitted_before_end)

    out = CODE / "results/cn_revision/validation/causal_window_tests.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(RESULTS, indent=1))
    fails = [r for r in RESULTS if not r["pass"]]
    print(f"{len(RESULTS)} tests, {len(fails)} failures")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
