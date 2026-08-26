#!/usr/bin/env python3
"""Revision-2 open-loop grid orchestrator (resumable).

Subsets
  core   rates {500,1k,2k,5k,10k} x caps {128,1024,8192} x 6 models x
         {mirai, unsw-mg24}, batch 1, 5 repeats
  pipe   pcap_full_pipeline: mirai test trace + 2 mg24 traces x 6 models,
         accel 1x, 5 repeats
  batch  dual-trigger micro-batching: B {8,32,128,512} x T {1,5,10,50} ms
         x rates {500,2000,5000} x {RF,XGB,LGBM,CB}, mirai, 3 repeats
         (plus B=1 baseline from core)

Schedule hashes are recorded per cell; a post-pass asserts identical
hashes across models within each (dataset, rate/trace, n_events) cell.
"""
from __future__ import annotations

import argparse
import itertools
import json
import subprocess
import sys
import time
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
REV = CODE / "results" / "cn_revision"
OUT = REV / "raw_runs" / "openloop"
EVENTS = REV / "raw_runs" / "openloop_events"
PY = sys.executable

MODELS = ["logistic_regression", "decision_tree", "random_forest",
          "xgboost", "lightgbm", "catboost"]
BATCH_MODELS = ["random_forest", "xgboost", "lightgbm", "catboost"]
RATES = [500, 1000, 2000, 5000, 10000]
CAPS = [128, 1024, 8192]


def build_specs(subset: str):
    specs = []

    def add(name, spec, keep_events=False):
        specs.append((name, spec, keep_events))

    if subset in ("all", "core"):
        for ds, m, r, c in itertools.product(("mirai", "unsw-mg24"),
                                             MODELS, RATES, CAPS):
            for rep in range(5):
                add(f"{ds}-{m}-r{r}-q{c}-b1-rep{rep}",
                    dict(name=f"{ds}-{m}-r{r}-q{c}-b1-rep{rep}",
                         dataset=ds, model=m, rate=r, queue_capacity=c,
                         batch_size=1, repeat=rep, seed=42),
                    keep_events=(r == 2000 and c == 1024 and rep == 0))
    if subset in ("all", "pipe"):
        traces = [("mirai", None, None, None)]
        traces += [("unsw-mg24",
                    "Malicious network traffic/scan2_nikto.pcap",
                    "scanning", "mg24_scan2_v2_ts.npz"),
                   ("unsw-mg24",
                    "Synthetic benign network traffic/Admin department "
                    "network traffic/192.168.6.3.pcap",
                    "benign", "mg24_benign63_v2_ts.npz")]
        for (ds, tr, lab, cache), m in itertools.product(traces, MODELS):
            for rep in range(5):
                tag = "test" if tr is None else Path(tr).stem.replace(".", "_")
                spec = dict(name=f"pipe-{ds}-{tag}-{m}-rep{rep}",
                            dataset=ds, model=m, mode="pcap_full_pipeline",
                            accel=1.0, queue_capacity=1024, batch_size=1,
                            repeat=rep, seed=42)
                if tr:
                    spec.update(trace=tr, trace_label=lab, trace_cache=cache)
                add(spec["name"], spec, keep_events=(rep == 0))
    if subset in ("burst",):
        for ds, m in itertools.product(("mirai", "unsw-mg24"), MODELS):
            for rep in range(5):
                add(f"burst-{ds}-{m}-rep{rep}",
                    dict(name=f"burst-{ds}-{m}-rep{rep}", dataset=ds,
                         model=m, onoff=True, on_rate=5000, on_ms=400,
                         off_ms=600, n_events=20000, rate=None,
                         queue_capacity=1024, batch_size=1, repeat=rep,
                         seed=42))
    if subset in ("all", "batch"):
        for m, r, B, T in itertools.product(BATCH_MODELS, (500, 2000, 5000),
                                            (8, 32, 128, 512),
                                            (1, 5, 10, 50)):
            for rep in range(3):
                add(f"mb-mirai-{m}-r{r}-B{B}-T{T}-rep{rep}",
                    dict(name=f"mb-mirai-{m}-r{r}-B{B}-T{T}-rep{rep}",
                         dataset="mirai", model=m, rate=r,
                         queue_capacity=1024, batch_size=B,
                         batch_timeout_ms=float(T), repeat=rep, seed=42))
    return specs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--subset", default="all",
                    choices=["all", "core", "pipe", "batch", "burst"])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()
    specs = build_specs(args.subset)
    OUT.mkdir(parents=True, exist_ok=True)
    EVENTS.mkdir(parents=True, exist_ok=True)
    todo = []
    for name, spec, keep in specs:
        f = OUT / f"{name}.json"
        if f.exists():
            try:
                json.loads(f.read_text())
                continue
            except Exception:
                pass
        todo.append((name, spec, keep, f))
    print(f"[grid2] {len(specs)} cells, {len(todo)} to run", flush=True)
    if args.dry_run:
        return 0
    if args.limit:
        todo = todo[: args.limit]
    t0 = time.time()
    fails = 0
    for i, (name, spec, keep, f) in enumerate(todo):
        spec["_start"] = time.strftime("%FT%T")
        cmd = [PY, str(CODE / "scripts/run_cn_rev_cell.py"),
               "--spec", json.dumps(spec), "--out", str(f)]
        if keep:
            cmd += ["--events", str(EVENTS / f"{name}.npz")]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            fails += 1
            (OUT / f"{name}.err").write_text(r.stdout[-1500:] + "\n" +
                                             r.stderr[-3000:])
            print(f"[{i+1}/{len(todo)}] FAIL {name}", flush=True)
        else:
            print(f"[{i+1}/{len(todo)}] ok {name} "
                  f"({(time.time()-t0)/60:.1f}m)", flush=True)
    print(f"[grid2] done, {fails} failures", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
