#!/usr/bin/env python3
"""PCAP parser-mode benchmark (explicitly labelled modes, never mixed).

Modes
  dpkt_envelope_scan   iterate (ts, buf) records only — no header parse
  dpkt_full_parse_l4   dpkt Ethernet/IP/L4 parse with field access
  scapy_full_parse_l4  scapy per-packet parse with L3/L4 field access
  pipeline_parser      the decode actually used by the end-to-end
                       pipeline (dpkt full parse -> framework Packet)

Both container formats are handled per file (the shipped mirai traces
are pcapng despite the .pcap suffix). Cold-cache repeats evict the file
from the page cache with posix_fadvise(DONTNEED) before reading.

Output: results/comnet/parser_bench.csv + environment.json.
Single-thread, pinned to one core (component-benchmark discipline).
"""
import sys
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE_DIR))

from src.streaming.envcap import set_single_thread  # noqa: E402

THREAD_STATE = set_single_thread(pin_cores=[2])

import argparse  # noqa: E402
import csv  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import time  # noqa: E402

import numpy as np  # noqa: E402

from src.streaming.envcap import capture_environment  # noqa: E402
from src.streaming.pipeline import open_pcap_reader, decode_packet  # noqa: E402

TRACES = [
    ("mirai_training", CODE_DIR / "data/mirai/training.pcap", None),
    ("mirai_test", CODE_DIR / "data/mirai/test.pcap", None),
    ("mg24_scan1_nmap", CODE_DIR / "data/unsw-mg24/Malicious network traffic/scan1_nmap.pcap", 100_000),
    ("mg24_admin_benign", CODE_DIR / "data/unsw-mg24/Synthetic benign network traffic/Admin department network traffic/192.168.6.2.pcap", 100_000),
]


def evict_page_cache(path: Path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    finally:
        os.close(fd)


def bench_dpkt_envelope(path: Path, cap):
    reader, fmt = open_pcap_reader(path)
    n = 0
    t0 = time.perf_counter()
    for _ts, _buf in reader:
        n += 1
        if cap and n >= cap:
            break
    return n, time.perf_counter() - t0, fmt


def bench_dpkt_full(path: Path, cap):
    import dpkt
    reader, fmt = open_pcap_reader(path)
    n = 0
    fields = 0
    t0 = time.perf_counter()
    for _ts, buf in reader:
        n += 1
        try:
            eth = dpkt.ethernet.Ethernet(buf)
            ip = eth.data
            if isinstance(ip, dpkt.ip.IP):
                l4 = ip.data
                if isinstance(l4, (dpkt.tcp.TCP, dpkt.udp.UDP)):
                    fields += l4.sport + l4.dport
        except Exception:
            pass
        if cap and n >= cap:
            break
    return n, time.perf_counter() - t0, fmt


def bench_scapy_full(path: Path, cap):
    from scapy.utils import PcapReader
    from scapy.layers.inet import IP, TCP, UDP
    n = 0
    fields = 0
    t0 = time.perf_counter()
    with PcapReader(str(path)) as rd:  # scapy autodetects pcapng
        for pkt in rd:
            n += 1
            if IP in pkt:
                if TCP in pkt:
                    fields += pkt[TCP].sport
                elif UDP in pkt:
                    fields += pkt[UDP].sport
            if cap and n >= cap:
                break
    return n, time.perf_counter() - t0, "scapy_auto"


def bench_pipeline(path: Path, cap):
    reader, fmt = open_pcap_reader(path)
    n = 0
    kept = 0
    t0 = time.perf_counter()
    for ts, buf in reader:
        n += 1
        if decode_packet(ts, buf) is not None:
            kept += 1
        if cap and n >= cap:
            break
    return n, time.perf_counter() - t0, fmt


MODES = {
    "dpkt_envelope_scan": bench_dpkt_envelope,
    "dpkt_full_parse_l4": bench_dpkt_full,
    "scapy_full_parse_l4": bench_scapy_full,
    "pipeline_parser_dpkt_full_l4": bench_pipeline,
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=10)
    ap.add_argument("--cold-repeats", type=int, default=3)
    args = ap.parse_args()

    out_dir = CODE_DIR / "results" / "comnet"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for trace_id, path, cap in TRACES:
        if not path.exists():
            rows.append({"trace": trace_id, "error": "missing"})
            continue
        for mode, fn in MODES.items():
            for cache_state, reps in (("cold", args.cold_repeats),
                                      ("warm", args.repeats)):
                times, counts = [], []
                fmt = None
                for r in range(reps):
                    if cache_state == "cold":
                        evict_page_cache(path)
                    n, dt, fmt = fn(path, cap)
                    times.append(dt)
                    counts.append(n)
                arr = np.array(times)
                n = counts[-1]
                rows.append({
                    "trace": trace_id, "pcap": str(path.relative_to(CODE_DIR)),
                    "container": fmt, "mode": mode, "cache": cache_state,
                    "repeats": reps, "packets": n,
                    "mean_wall_sec": float(arr.mean()),
                    "std_wall_sec": float(arr.std(ddof=1)) if reps > 1 else 0.0,
                    "mean_ns_per_packet": float(arr.mean() / n * 1e9),
                    "throughput_pkts_per_sec_mean": float(n / arr.mean()),
                    "throughput_pkts_per_sec_ci95_lo": float(n / (arr.mean() + 1.96 * arr.std(ddof=1) / max(np.sqrt(reps), 1))) if reps > 1 else None,
                    "throughput_pkts_per_sec_ci95_hi": float(n / max(arr.mean() - 1.96 * arr.std(ddof=1) / max(np.sqrt(reps), 1), 1e-12)) if reps > 1 else None,
                })
                print(f"[parser] {trace_id:18s} {mode:30s} {cache_state:4s} "
                      f"{rows[-1]['mean_ns_per_packet']:10.0f} ns/pkt", flush=True)
    with (out_dir / "parser_bench.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[-1].keys()))
        w.writeheader()
        w.writerows(rows)
    (out_dir / "parser_bench_env.json").write_text(json.dumps(
        {"thread_state": THREAD_STATE, "environment": capture_environment()},
        indent=1, default=str))
    print(f"[parser] {len(rows)} rows -> results/comnet/parser_bench.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
