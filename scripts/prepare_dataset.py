#!/usr/bin/env python3
"""Dataset preparation dispatcher (raw data -> framework flow schema).

Runs the per-dataset preparation entry point after raw acquisition
(``scripts/download_data.py``), then verifies every produced prepared
split against the recorded SHA-256 checksums in
``data/dataset_checksums.json``. Preparation is deterministic given
raw data + configuration + seed, so a checksum mismatch means the raw
input or the code differs from the record — never ignore it.

Preparation entry points (see docs/DATASETS.md):
  cicids2017 / cicids2018 / ciciot2023 / ton-iot
      -> python3 data/<ds>/download.py   (combine, normalise headers,
         label, subsample with the documented bucket caps, write
         training/test flow CSVs)
  unsw-mg24
      -> python3 data/unsw-mg24/prepare.py   (CICFlowMeter v4 column
         mapping, capture-grouped file-disjoint splits)
  mirai
      -> produced by the causal window pipeline
         (src/streaming/pipeline.py) from the pinned raw capture;
         this dispatcher only verifies the produced splits
  nsl-kdd / unsw-nb15
      -> official provider splits; verification only

Usage:
  python3 scripts/prepare_dataset.py --list
  python3 scripts/prepare_dataset.py <dataset> [--verify-only]

Exit codes: 0 = prepared splits present and checksums match;
2 = raw input missing (acquisition instructions printed);
1 = preparation ran but a checksum diverged.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CHECKS = {k: v for k, v in json.loads(
    (REPO / "data" / "dataset_checksums.json").read_text()).items()
    if not k.startswith("_")}

PREPARE = {
    "cicids2017": ["python3", "data/cicids2017/download.py"],
    "cicids2018": ["python3", "data/cicids2018/download.py"],
    "ciciot2023": ["python3", "data/ciciot2023/download.py"],
    "ton-iot": ["python3", "data/ton-iot/download.py"],
    "unsw-mg24": ["python3", "data/unsw-mg24/prepare.py"],
    "mirai": None,      # produced by the causal window pipeline
    "nsl-kdd": None,    # official split, verification only
    "unsw-nb15": None,  # official split, verification only
}


def expected_files(ds: str) -> list[str]:
    return sorted(k for k in CHECKS if f"/{ds}-" in k or f"/{ds}/" in k)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(ds: str) -> int:
    exp = expected_files(ds)
    if not exp:
        print(f"[prepare] no recorded prepared splits for '{ds}'")
        return 0
    missing, bad, ok = [], [], 0
    for rel in exp:
        p = REPO / rel
        if not p.exists():
            missing.append(rel)
        elif sha256(p) != CHECKS[rel]:
            bad.append(rel)
        else:
            ok += 1
    print(f"[prepare] {ds}: {ok} verified, {len(missing)} missing, "
          f"{len(bad)} mismatched")
    if bad:
        for rel in bad:
            print(f"[prepare]   CHECKSUM MISMATCH: {rel}", file=sys.stderr)
        return 1
    if missing:
        for rel in missing:
            print(f"[prepare]   missing: {rel}")
        print(f"[prepare] next action: acquire raw data via "
              f"'python3 scripts/download_data.py {ds}', then re-run "
              f"this script")
        return 2
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset", nargs="?", choices=sorted(PREPARE))
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--verify-only", action="store_true")
    args = ap.parse_args()
    if args.list or not args.dataset:
        for ds, cmd in sorted(PREPARE.items()):
            how = " ".join(cmd) if cmd else "verification only (see docstring)"
            print(f"  {ds:12s} {how}  [{len(expected_files(ds))} recorded "
                  f"split files]")
        return 0
    ds = args.dataset
    cmd = PREPARE[ds]
    if cmd and not args.verify_only:
        rc = verify(ds)
        if rc == 0:
            print(f"[prepare] {ds}: already prepared and verified; skipping")
            return 0
        print(f"[prepare] running: {' '.join(cmd)}")
        r = subprocess.run(cmd, cwd=REPO)
        if r.returncode != 0:
            print(f"[prepare] preparation entry exited {r.returncode}; "
                  f"raw input likely missing — run "
                  f"'python3 scripts/download_data.py {ds}' first",
                  file=sys.stderr)
            return 2
    return verify(ds)


if __name__ == "__main__":
    sys.exit(main())
