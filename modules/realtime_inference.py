"""Real-time / streaming inference path.

Reviewer 2 (R2-6) asked for a production-style evaluation in which the
pipeline is exercised under live traffic conditions. This module offers
a streaming inference loop that:

* Iterates over a flow CSV row by row (or any iterable producing
  feature dicts), simulating a packet capture feed.
* Builds a NetworkWindow per row and routes it through every trained
  algorithm via ``ModelManager.detection``.
* Records per-window detection latency so the manuscript can report
  inference throughput (windows/sec) and tail latency.

The expected use is two-stage: train once with the regular CSV mode,
then re-run with ``--realtime <flow.csv>`` to replay the same data as a
stream and capture latency statistics. Because the only difference from
batch mode is the iteration pattern, the same model artifacts and
preprocessing pipeline are reused — there is no risk of train/test
divergence.
"""

from __future__ import annotations

import csv
import json
import logging
import os
import time
from typing import Iterable, Iterator, Optional

from definitions.network_window import NetworkWindow


def _coerce_value(key: str, raw: str):
    if raw is None or raw == "":
        return 0.0
    if key in {"src_ip_addr", "dst_ip_addr", "attack_step", "attack_name"}:
        return raw
    if key == "protocol":
        if raw == "tcp":
            return 6
        if raw == "udp":
            return 17
        if raw == "icmp":
            return 1
    try:
        return float(raw)
    except (TypeError, ValueError):
        return 0.0


def stream_flow_csv(path: str) -> Iterator[NetworkWindow]:
    """Yield NetworkWindow instances row by row from a flow CSV."""
    with open(path, "r", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            window = NetworkWindow()
            for key, raw in row.items():
                value = _coerce_value(key, raw)
                if key == "window_start":
                    window.set_window_start_time(float(value))
                elif key == "window_end":
                    window.set_window_end_time(float(value))
                elif key == "protocol":
                    window.set_protocol(value)
                elif key == "src_ip_addr":
                    window.set_saddr(value)
                elif key == "src_port":
                    try:
                        window.set_sport(int(float(value)))
                    except Exception:
                        window.set_sport(-1)
                elif key == "dst_ip_addr":
                    window.set_daddr(value)
                elif key == "dst_port":
                    try:
                        window.set_dport(int(float(value)))
                    except Exception:
                        window.set_dport(-1)
                elif key == "attack_flag":
                    try:
                        window.set_attack_flag(int(float(value)))
                    except Exception:
                        window.set_attack_flag(0)
                elif key == "attack_step":
                    window.set_attack_step(value)
                elif key == "attack_name":
                    window.set_attack_name(value)
                else:
                    window.add_feature_value(key, float(value) if not isinstance(value, str) else 0.0)
            yield window


class RealtimeInferenceRunner:
    """Replay a flow CSV through a trained ModelManager."""

    def __init__(self, model_manager, prefix: str = "realtime"):
        self.model_manager = model_manager
        self.prefix = prefix
        self.records = []

    def run(self, source: Iterable[NetworkWindow]) -> dict:
        latencies = []
        per_algo_correct = {}
        per_algo_total = {}
        anames = list(self.model_manager.names)
        for aname in anames:
            per_algo_correct[aname] = 0
            per_algo_total[aname] = 0
        n = 0
        wallclock_start = time.time()
        for window in source:
            t0 = time.perf_counter()
            self.model_manager.detection(window=window)
            t1 = time.perf_counter()
            latencies.append(t1 - t0)
            n += 1
            for aname in anames:
                per_algo_total[aname] += 1
                truth = window.get_attack_name() or window.get_attack_step() or window.get_attack_flag()
                pred = window.get_attack_name_labeled(aname) if hasattr(window, "get_attack_name_labeled") else None
                if pred is not None and pred == truth:
                    per_algo_correct[aname] += 1
        wallclock = time.time() - wallclock_start
        if not latencies:
            return {"windows": 0, "wallclock_sec": 0.0, "throughput_wps": 0.0}
        latencies_sorted = sorted(latencies)
        result = {
            "windows": n,
            "wallclock_sec": round(wallclock, 4),
            "throughput_wps": round(n / wallclock, 2) if wallclock > 0 else 0.0,
            "latency_mean_ms": round(sum(latencies) / len(latencies) * 1000, 3),
            "latency_p50_ms": round(latencies_sorted[len(latencies) // 2] * 1000, 3),
            "latency_p95_ms": round(latencies_sorted[int(len(latencies) * 0.95)] * 1000, 3),
            "latency_p99_ms": round(latencies_sorted[int(len(latencies) * 0.99)] * 1000, 3),
            "per_algorithm_accuracy": {
                aname: (round(per_algo_correct[aname] / per_algo_total[aname] * 100.0, 2)
                        if per_algo_total[aname] else 0.0)
                for aname in anames
            },
        }
        out = "{}-realtime.json".format(self.prefix)
        try:
            with open(out, "w") as of:
                json.dump(result, of, indent=2, default=str)
            logging.info("[realtime] wrote %s", out)
        except Exception as exc:
            logging.warning("[realtime] failed to write report: %s", exc)
        return result
