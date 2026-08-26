"""Local consolidation of CIC-IoT-2023 raw part files into training-flow.csv /
test-flow.csv with attack_flag and attack_step columns.

This bypasses kagglehub-based download.py (data is already present locally) and
streams the 169 part-*.csv files directly into the two output CSVs in a single
pass, saving the intermediate train/test files. Logic mirrors
download.label_attack_step but with the substring scan rewritten to prefer the
longest matching key (avoids "dos-tcp_flood" matching "ddos-tcp_flood" rows).
"""
from __future__ import annotations

import logging
import os
import random
import sys


STEP = {
    "benign": "benign",
    "benigntraffic": "benign",
    "ddos-tcp_flood": "action",
    "ddos-icmp_flood": "action",
    "ddos-syn_flood": "action",
    "ddos-pshack_flood": "action",
    "ddos-udp_flood": "action",
    "dos-udp_flood": "action",
    "ddos-ack_fragmentation": "action",
    "ddos-synonymousip_flood": "action",
    "ddos-rstfin_flood": "action",
    "mirai-greeth_flood": "action",
    "dos-tcp_flood": "action",
    "dos-syn_flood": "action",
    "mitm-arpspoofing": "infection",
    "mirai-greip_flood": "action",
    "ddos-icmp_fragmentation": "action",
    "recon-osscan": "reconnaissance",
    "ddos-udp_fragmentation": "action",
    "recon-hostdiscovery": "reconnaissance",
    "mirai-udpplain": "action",
    "ddos-http_flood": "action",
    "vulnerabilityscan": "reconnaissance",
    "sqlinjection": "infection",
    "dos-http_flood": "action",
    "recon-portscan": "reconnaissance",
    "dictionarybruteforce": "infection",
    "dns_spoofing": "infection",
    "ddos-slowloris": "action",
    "xss": "infection",
    "browserhijacking": "infection",
    "uploading_attack": "infection",
    "commandinjection": "infection",
    "recon-pingsweep": "reconnaissance",
    "backdoor_malware": "persistence",
}
STEP_KEYS = sorted(STEP.keys(), key=len, reverse=True)


def label(name_lower: str) -> str:
    for k in STEP_KEYS:
        if k in name_lower:
            return STEP[k]
    return "unknown"


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    here = os.path.dirname(os.path.abspath(__file__))
    os.chdir(here)
    random.seed(42)

    parts = sorted(f for f in os.listdir(".")
                   if f.startswith("part-") and f.endswith(".csv"))
    logging.info("found %d part files", len(parts))

    header_path = "header"
    if not os.path.isfile(header_path):
        raise SystemExit("header file missing -- run extract_header first")
    with open(header_path) as fh:
        header = fh.readline().strip()

    train_path = "training-flow.csv"
    test_path = "test-flow.csv"
    train_n = test_n = 0
    with open(train_path, "w") as ftr, open(test_path, "w") as fte:
        ftr.write(header + "\n")
        fte.write(header + "\n")
        for i, p in enumerate(parts):
            with open(p) as f:
                f.readline()
                for line in f:
                    if "NaN" in line or "Infinity" in line:
                        continue
                    line = line.rstrip("\n")
                    tmp = line.split(",")
                    aname = tmp[-1].strip().lower()
                    flag = "0" if "benign" in aname else "1"
                    step = label(aname)
                    out = ",".join(tmp[:-1] + [aname, flag, step]) + "\n"
                    if random.random() < 0.7:
                        ftr.write(out)
                        train_n += 1
                    else:
                        fte.write(out)
                        test_n += 1
            if (i + 1) % 20 == 0:
                logging.info("  processed %d/%d files (train=%d test=%d)",
                             i + 1, len(parts), train_n, test_n)
    logging.info("done: train=%d test=%d", train_n, test_n)


if __name__ == "__main__":
    sys.exit(main())
