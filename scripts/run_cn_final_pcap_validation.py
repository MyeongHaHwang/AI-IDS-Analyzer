#!/usr/bin/env python3
"""PCAP decode validation (E1) — cold/warm, dpkt vs scapy, with parsing.

This re-measures the per-packet decode rate that the manuscript reports
in Section 5.2. It addresses the reviewer's natural concern that a
20 ns/packet figure is implausible for a Python pcap reader: the script
explicitly distinguishes
  - file-size / packet-count amortised scan (lower-bound "scan rate")
  - dpkt full parse (eth -> ip -> tcp/udp header field access)
  - scapy full parse (object materialisation)
  - cold run (drop page cache between repeats) vs warm run

For every (pcap, library, mode) cell we run N repeats (default 5),
discard the first as warm-up, and record mean / std / p50 / p95 / p99
of the per-packet wall-clock cost in nanoseconds.

Output: results/cn_final/pcap_decode_validation.csv
"""
from __future__ import annotations
import argparse
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List

import dpkt

ROOT = Path(__file__).resolve().parents[1]


def drop_page_cache() -> bool:
    """Attempt cache drop without root. Fails silently if not permitted."""
    try:
        subprocess.run(["sync"], check=False)
        with open("/proc/sys/vm/drop_caches", "w") as f:
            f.write("3\n")
        return True
    except (PermissionError, FileNotFoundError, OSError):
        return False


def count_packets(pcap_path: Path) -> int:
    n = 0
    with open(pcap_path, "rb") as f:
        for _ in dpkt.pcap.Reader(f):
            n += 1
    return n


def _open_pcap_reader(f):
    """Try classic pcap, fall back to pcapng. Returns an iterator of (ts, buf)."""
    pos = f.tell()
    try:
        return dpkt.pcap.Reader(f)
    except (ValueError, dpkt.dpkt.UnpackError):
        f.seek(pos)
        return dpkt.pcapng.Reader(f)


def scan_dpkt(pcap_path: Path) -> int:
    """Iterate the dpkt reader without parsing past the layer 2 buffer.

    This is the "scan rate" baseline: it only forces the pcap-format
    header to be parsed and the raw frame buffer to be read.
    """
    n = 0
    with open(pcap_path, "rb") as f:
        for _ts, _buf in _open_pcap_reader(f):
            n += 1
    return n


def parse_dpkt(pcap_path: Path) -> int:
    """Full dpkt parse: Ethernet -> IP -> {TCP/UDP/ICMP} header touch."""
    n = 0
    n_tcp = n_udp = n_icmp = 0
    with open(pcap_path, "rb") as f:
        for _ts, buf in _open_pcap_reader(f):
            n += 1
            try:
                eth = dpkt.ethernet.Ethernet(buf)
            except Exception:
                continue
            ip = eth.data
            if not isinstance(ip, (dpkt.ip.IP, dpkt.ip6.IP6)):
                continue
            # touch addresses to ensure parsing happens
            _src = ip.src
            _dst = ip.dst
            l4 = ip.data
            if isinstance(l4, dpkt.tcp.TCP):
                _ = (l4.sport, l4.dport, l4.flags)
                n_tcp += 1
            elif isinstance(l4, dpkt.udp.UDP):
                _ = (l4.sport, l4.dport, l4.ulen)
                n_udp += 1
            elif isinstance(l4, dpkt.icmp.ICMP):
                _ = (l4.type, l4.code)
                n_icmp += 1
    return n


def parse_scapy(pcap_path: Path) -> int:
    """Full scapy parse using PcapReader for streaming."""
    from scapy.utils import PcapReader
    from scapy.layers.l2 import Ether
    from scapy.layers.inet import IP, TCP, UDP, ICMP
    n = 0
    with PcapReader(str(pcap_path)) as rdr:
        for pkt in rdr:
            n += 1
            if IP in pkt:
                _ = pkt[IP].src
                _ = pkt[IP].dst
                if TCP in pkt:
                    _ = (pkt[TCP].sport, pkt[TCP].dport, pkt[TCP].flags)
                elif UDP in pkt:
                    _ = (pkt[UDP].sport, pkt[UDP].dport)
                elif ICMP in pkt:
                    _ = (pkt[ICMP].type, pkt[ICMP].code)
    return n


VARIANTS = [
    ("dpkt", "scan", scan_dpkt),
    ("dpkt", "parse_l4", parse_dpkt),
    ("scapy", "parse_l4", parse_scapy),
]


def measure(pcap_path: Path, library: str, mode: str, fn, n_repeats: int,
            cold: bool) -> Dict:
    durations_s = []
    packet_count = None
    for r in range(n_repeats):
        if cold:
            drop_page_cache()
        t0 = time.perf_counter()
        pc = fn(pcap_path)
        d = time.perf_counter() - t0
        if packet_count is None:
            packet_count = pc
        durations_s.append(d)
    # discard warm-up
    if n_repeats > 1:
        body = durations_s[1:]
    else:
        body = durations_s
    arr = sorted(body)
    n = max(packet_count, 1)
    per_pkt_ns = [d / n * 1e9 for d in body]
    arr_pp = sorted(per_pkt_ns)
    def pct(a, p):
        if not a:
            return float("nan")
        k = max(0, min(len(a) - 1, int(round(p / 100 * (len(a) - 1)))))
        return a[k]
    return {
        "pcap": pcap_path.name,
        "library": library,
        "mode": mode,
        "cold_cache": bool(cold),
        "n_repeats": n_repeats,
        "n_repeats_kept": len(body),
        "packet_count": int(packet_count or 0),
        "mean_per_packet_ns": statistics.mean(per_pkt_ns) if per_pkt_ns else float("nan"),
        "std_per_packet_ns": statistics.pstdev(per_pkt_ns) if len(per_pkt_ns) > 1 else 0.0,
        "p50_per_packet_ns": pct(arr_pp, 50),
        "p95_per_packet_ns": pct(arr_pp, 95),
        "p99_per_packet_ns": pct(arr_pp, 99),
        "mean_wall_sec": statistics.mean(body) if body else float("nan"),
        "throughput_packets_per_sec_mean": (n / statistics.mean(body)) if body and statistics.mean(body) > 0 else float("nan"),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pcaps", nargs="*",
                    default=[str(ROOT / "data/mirai/test.pcap"),
                              str(ROOT / "data/mirai/training.pcap")])
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--cold", action="store_true",
                    help="Attempt cold-cache measurements (needs root for /proc/sys/vm/drop_caches)")
    ap.add_argument("--output-dir", default=str(ROOT / "results/cn_final"))
    args = ap.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows: List[Dict] = []
    for path_str in args.pcaps:
        pcap = Path(path_str)
        if not pcap.exists():
            print(f"[pcap-validation] missing {pcap}, skipping")
            continue
        for lib, mode, fn in VARIANTS:
            for cold in ([False, True] if args.cold else [False]):
                print(f"[pcap-validation] {pcap.name:>18s} | {lib:>5s} | "
                      f"{mode:>10s} | cold={cold} | repeats={args.repeats}")
                try:
                    r = measure(pcap, lib, mode, fn, args.repeats, cold)
                except Exception as exc:
                    rows.append({"pcap": pcap.name, "library": lib, "mode": mode,
                                  "cold_cache": cold, "error": str(exc)})
                    print(f"  ERROR: {exc}")
                    continue
                rows.append(r)
                print(f"  packets={r['packet_count']:>7d} "
                      f"per_pkt mean={r['mean_per_packet_ns']:>9.1f} ns  "
                      f"p99={r['p99_per_packet_ns']:>9.1f} ns  "
                      f"thr={r['throughput_packets_per_sec_mean']:>11.0f} pkt/s")

    import csv
    out_csv = out_dir / "pcap_decode_validation.csv"
    if rows:
        keys = sorted({k for r in rows for k in r.keys()})
        with out_csv.open("w") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            for r in rows:
                w.writerow(r)
    print(f"[pcap-validation] wrote {out_csv} ({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
