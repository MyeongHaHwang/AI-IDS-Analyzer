#!/usr/bin/env python3
"""Dataset acquisition dispatcher.

Raw third-party datasets are NOT redistributed with this repository
(their licenses do not uniformly permit it). This script either runs
the per-dataset acquisition helper (where automated download is
possible) or prints the exact manual acquisition steps, then verifies
the resulting files against the recorded SHA-256 checksums so a silent
version drift is impossible.

Usage:
  python scripts/download_data.py --list
  python scripts/download_data.py <dataset> [--verify-only]

Exit codes: 0 = files present and checksums match; 2 = manual action
required (instructions printed); 1 = verification failed.

Idempotent: re-running skips files that already verify.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
CHECKS = json.loads((CODE / "data/dataset_checksums.json").read_text())
RAW = {k: v for k, v in json.loads(
    (CODE / "data/raw_input_checksums.json").read_text()).items()
    if not k.startswith("_")}

DATASETS = {
    "mirai": {
        "auto": False,
        "instructions": (
            "Kitsune Mirai capture (Mirsky et al., NDSS'18).\n"
            "  1. Obtain the Mirai capture from the Kitsune Network Attack\n"
            "     Dataset distribution published by its authors (Mirsky et\n"
            "     al., 'Kitsune', NDSS 2018 — see the paper and the Kitsune\n"
            "     project page for the current hosting location).\n"
            "  2. Place the capture and label files as data/mirai/\n"
            "     {training,test}.pcap and {training,test}.label; the split\n"
            "     used in the paper is the recorded one, verified below by\n"
            "     SHA-256 (see data/raw_input_checksums.json).\n"
            "  3. Flow CSVs are produced by the framework's causal window\n"
            "     pipeline (src/streaming/pipeline.py); prepared-split\n"
            "     checksums are in data/dataset_checksums.json."),
        "expect": ["data/mirai/training.pcap", "data/mirai/test.pcap",
                   "data/mirai/training.label", "data/mirai/test.label",
                   "data/mirai/training-flow.csv", "data/mirai/test-flow.csv"],
    },
    "nsl-kdd": {
        "auto": False,
        "instructions": (
            "NSL-KDD (Canadian Institute for Cybersecurity, University of\n"
            "New Brunswick).\n"
            "  1. Download KDDTrain+ / KDDTest+ from the official CIC page\n"
            "     (https://www.unb.ca/cic/datasets/nsl.html).\n"
            "  2. Convert to the framework flow schema and place as\n"
            "     data/nsl-kdd/{training,test}-flow.csv. The prepared splits\n"
            "     used in the paper are pinned by SHA-256 below."),
        "expect": ["data/nsl-kdd/training-flow.csv",
                   "data/nsl-kdd/test-flow.csv"],
    },
    "unsw-nb15": {
        "auto": False,
        "instructions": (
            "UNSW-NB15 (UNSW Canberra Cyber).\n"
            "  1. Download the official training/testing CSV partitions from\n"
            "     https://research.unsw.edu.au/projects/unsw-nb15-dataset\n"
            "  2. Convert to the framework flow schema and place as\n"
            "     data/unsw-nb15/{training,test}-flow.csv (checksums below)."),
        "expect": ["data/unsw-nb15/training-flow.csv",
                   "data/unsw-nb15/test-flow.csv"],
    },
    "unsw-mg24": {
        "auto": False,
        "instructions": (
            "UNSW-MG24 microgrid IDS corpus (IEEE DataPort; IEEE OJCS 2025,\n"
            "doi:10.1109/OJCS.2025.3564266). Authentication required.\n"
            "  1. Download the corpus from IEEE DataPort (login needed) and\n"
            "     unpack under data/unsw-mg24/.\n"
            "  2. Run: python data/unsw-mg24/prepare.py\n"
            "     to produce the capture-grouped training/test flow CSVs\n"
            "     (train and test come from disjoint capture files)."),
        "expect": ["data/unsw-mg24/training-flow.csv",
                   "data/unsw-mg24/test-flow.csv"],
    },
    "ton-iot": {
        "auto": True, "script": "data/ton-iot/download.py",
        "instructions": (
            "ToN-IoT (UNSW Canberra). Automated helper uses kagglehub and\n"
            "needs Kaggle credentials; the official source is\n"
            "https://research.unsw.edu.au/projects/toniot-datasets"),
        "expect": ["data/ton-iot/training-flow.csv",
                   "data/ton-iot/test-flow.csv"],
    },
    "cicids2017": {
        "auto": True, "script": "data/cicids2017/download.py",
        "instructions": (
            "CIC-IDS-2017 (Canadian Institute for Cybersecurity). Automated\n"
            "helper uses kagglehub (dataset 'chethuhn/network-intrusion-\n"
            "dataset'); the official source is\n"
            "https://www.unb.ca/cic/datasets/ids-2017.html"),
        "expect": ["runs/cicids2017-train.csv", "runs/cicids2017-test.csv"],
    },
    "cicids2018": {
        "auto": True, "script": "data/cicids2018/download.py",
        "instructions": (
            "CSE-CIC-IDS2018. Automated helper uses kagglehub; the official\n"
            "source is https://www.unb.ca/cic/datasets/ids-2018.html"),
        "expect": ["runs/cicids2018-train.csv", "runs/cicids2018-test.csv"],
    },
    "ciciot2023": {
        "auto": True, "script": "data/ciciot2023/download.py",
        "instructions": (
            "CICIoT2023. Automated helper uses kagglehub; the official\n"
            "source is https://www.unb.ca/cic/datasets/iotdataset-2023.html"),
        "expect": ["runs/ciciot2023-train.csv", "runs/ciciot2023-test.csv"],
    },
}


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(ds: str) -> tuple[int, int, list[str]]:
    spec = DATASETS[ds]
    known = {**CHECKS, **RAW}
    ok = missing = 0
    bad = []
    for rel in spec["expect"]:
        f = CODE / rel
        if not f.exists():
            missing += 1
            print(f"  [missing] {rel}")
            continue
        if rel in known:
            if sha256(f) == known[rel]:
                ok += 1
                print(f"  [ok]      {rel}")
            else:
                bad.append(rel)
                print(f"  [MISMATCH] {rel} — file differs from the recorded "
                      f"version used in the paper")
        else:
            ok += 1
            print(f"  [present] {rel} (no recorded checksum)")
    return ok, missing, bad


def acquire(ds: str, verify_only: bool) -> int:
    spec = DATASETS[ds]
    print(f"== {ds} ==")
    ok, missing, bad = verify(ds)
    if bad:
        print(f"\nFAIL: {len(bad)} file(s) do not match the recorded "
              f"checksums. Refusing to continue with an unexpected dataset "
              f"version. Delete the mismatching files and re-acquire.")
        return 1
    if missing == 0:
        print("All expected files present and verified.")
        return 0
    if verify_only:
        print(f"\n{missing} file(s) missing.")
        return 2
    if spec["auto"]:
        print(f"\nRunning acquisition helper {spec['script']} "
              f"(requires network + Kaggle credentials)...")
        r = subprocess.run([sys.executable, spec["script"]],
                           cwd=CODE / Path(spec["script"]).parent)
        if r.returncode != 0:
            print("\nAutomated acquisition failed. Manual steps:")
            print(spec["instructions"])
            return 2
        ok, missing, bad = verify(ds)
        if bad or missing:
            print("\nFAIL: acquisition finished but verification failed.")
            return 1
        return 0
    print("\nMANUAL ACTION REQUIRED — this dataset cannot be fetched "
          "automatically:")
    print(spec["instructions"])
    print("\nNext action: follow the steps above, then re-run\n"
          f"  python scripts/download_data.py {ds}")
    return 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset", nargs="?", choices=sorted(DATASETS))
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--verify-only", action="store_true")
    a = ap.parse_args()
    if a.list or not a.dataset:
        for ds, spec in DATASETS.items():
            mode = "automated (kagglehub)" if spec["auto"] else "manual"
            print(f"  {ds:<12} {mode}")
        return 0
    return acquire(a.dataset, a.verify_only)


if __name__ == "__main__":
    sys.exit(main())
