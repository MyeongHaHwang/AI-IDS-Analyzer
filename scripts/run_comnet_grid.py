#!/usr/bin/env python3
"""Resumable orchestrator for the COMNET end-to-end streaming grid.

Each cell = (trace/dataset, model, mode, rate/accel, queue capacity,
batch size, repeat) runs in a fresh pinned single-thread subprocess via
run_comnet_e2e_streaming.py. A cell whose summary JSON already exists
and parses is skipped, so interrupted campaigns resume cleanly.

Grids (see build_specs):
  core rate sweep   rate mode, rates 500/1k/2k/5k/10k, queue 1024, 5 repeats
  queue sweep       rates {2k, 10k} x capacities {128, 8192}, 5 repeats
  trace replay      accel {1, 5, 20}, queue 1024, 5 repeats  (burst-preserving)
  onoff burst       base rate 2k, ON/OFF 400/600 ms, scale 2.5, 5 repeats
  micro-batch       batch {1,8,32,128,512} x rates {500,2k,5k}, 3 repeats
"""
from __future__ import annotations

import argparse
import itertools
import json
import subprocess
import sys
import time
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parents[1]
OUT = CODE_DIR / "results" / "comnet" / "e2e"
EVENTS = CODE_DIR / "results" / "comnet" / "events"
PY = sys.executable

MODELS = ["logistic_regression", "decision_tree", "random_forest",
          "xgboost", "lightgbm", "catboost"]
DATASETS = ["mirai", "unsw-mg24"]
RATES = [500, 1000, 2000, 5000, 10000]


def duration_for(rate: float | None) -> float:
    if rate is None:
        return 30.0
    return float(min(30.0, max(10.0, 10000.0 / rate)))


def build_specs(subset: str) -> list[dict]:
    specs = []

    def add(ds, model, mode, *, rate=None, accel=1.0, qcap=1024, batch=1,
            repeats=5, tag="", keep_events=False, **kw):
        for r in range(repeats):
            spec = dict(dataset=ds, model=model, mode=mode, rate=rate,
                        accel=accel, queue_capacity=qcap, batch_size=batch,
                        duration_sec=duration_for(rate), warmup_sec=2.0,
                        repeat=r, seed=42 + r, **kw)
            name = (f"{ds}-{model}-{mode}{tag}"
                    f"-r{int(rate) if rate else 0}-a{accel:g}-q{qcap}"
                    f"-b{batch}-rep{r}")
            specs.append((name, spec, keep_events))

    for ds, m in itertools.product(DATASETS, MODELS):
        if subset in ("all", "core"):
            for rate in RATES:
                add(ds, m, "rate", rate=rate, keep_events=(rate == 2000))
        if subset in ("all", "queue"):
            for rate, qcap in itertools.product((2000, 10000), (128, 8192)):
                add(ds, m, "rate", rate=rate, qcap=qcap)
        if subset in ("all", "trace"):
            for accel in (1.0, 5.0, 20.0):
                if ds == "mirai":
                    add(ds, m, "trace", accel=accel, keep_events=(accel == 1.0))
                else:
                    for trace, lab in (
                        ("Synthetic benign network traffic/Admin department network traffic/192.168.6.3.pcap", "benign"),
                        ("Malicious network traffic/scan2_nikto.pcap", "scanning"),
                    ):
                        add(ds, m, "trace", accel=accel, trace=trace,
                            trace_label=lab, max_packets=200_000,
                            tag="-" + Path(trace).stem.replace(".", "_"))
        if subset in ("all", "burst"):
            add(ds, m, "onoff", rate=2000, tag="-onoff")
        if subset in ("all", "microbatch") and ds == "mirai":
            for batch, rate in itertools.product((1, 8, 32, 128, 512),
                                                 (500, 2000, 5000)):
                add(ds, m, "rate", rate=rate, batch=batch, repeats=3,
                    tag="-mb")
    return specs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--subset", default="all",
                    choices=["all", "core", "queue", "trace", "burst",
                             "microbatch"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()

    specs = build_specs(args.subset)
    OUT.mkdir(parents=True, exist_ok=True)
    EVENTS.mkdir(parents=True, exist_ok=True)
    todo = []
    for name, spec, keep in specs:
        out = OUT / f"{name}.json"
        if out.exists():
            try:
                json.loads(out.read_text())
                continue
            except Exception:
                pass
        todo.append((name, spec, keep, out))
    print(f"[grid] {len(specs)} cells total, {len(todo)} to run")
    if args.dry_run:
        for name, *_ in todo[:40]:
            print(" ", name)
        return 0
    if args.limit:
        todo = todo[: args.limit]

    t0 = time.time()
    fails = 0
    for i, (name, spec, keep, out) in enumerate(todo):
        cmd = [PY, str(CODE_DIR / "scripts/run_comnet_e2e_streaming.py"),
               "--spec", json.dumps(spec), "--out", str(out)]
        if keep and spec.get("repeat", 0) == 0:
            cmd += ["--events", str(EVENTS / f"{name}.npz")]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            fails += 1
            (OUT / f"{name}.err").write_text(r.stdout[-2000:] + "\n" +
                                             r.stderr[-4000:])
            print(f"[{i+1}/{len(todo)}] FAIL {name}")
        else:
            print(f"[{i+1}/{len(todo)}] ok {name} "
                  f"({(time.time()-t0)/60:.1f} min elapsed)")
    print(f"[grid] done, {fails} failures")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
