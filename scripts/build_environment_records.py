#!/usr/bin/env python3
"""Derive the two environment-provenance records from recorded data.

- ``environment/host_baseline.json`` — the host's *default* state
  (full 20-thread BLAS/OpenMP pools, no thread-count environment
  variables, full CPU affinity, governor/turbo, package versions).
  Source: the recorded host capture ``environment/host_environment.json``
  (itself produced by ``src/streaming/envcap.py`` on the measurement
  host and sanitized of private paths/hostname).

- ``environment/canonical_run_example.json`` — the environment *as
  observed inside one canonical open-loop run of record*: worker pinned
  to one physical core, OMP/OpenBLAS/MKL/NUMEXPR fixed to "1", the
  in-process observed thread state, seed, schedule hash, sanitized
  command line, and load average. Source: the run artefact named in
  ``source_run`` below, copied verbatim (no field is invented).

The distinction matters: the paper's "threads fixed to one" claim
refers to the worker process inside a run, NOT the host baseline,
which idles at 20-thread pools. This script makes both records
regenerable and auditable. Exit 1 if the canonical run's observed
thread environment is not pinned to one.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# A representative canonical open-loop cell (seed 42, queue 1024,
# 5000 w/s, batch 1); any canonical cell would do — all record the
# same pinning contract. The file is part of the checksummed record.
SOURCE_RUN = ("results/cn_revision/raw_runs/openloop/"
              "mirai-decision_tree-r5000-q1024-b1-rep1.json")
SOURCE_BASELINE = "environment/host_environment.json"


def main() -> int:
    base_src = REPO / SOURCE_BASELINE
    run_src = REPO / SOURCE_RUN
    for p in (base_src, run_src):
        if not p.exists():
            print(f"[env] FAIL missing source: {p}", file=sys.stderr)
            return 1

    baseline = json.loads(base_src.read_text())
    baseline_out = {
        "record_kind": "host_baseline",
        "description": ("Default host state before any run-level thread "
                        "pinning; BLAS/OpenMP pools at their full "
                        "defaults. Distinct from canonical_run_example."),
        "derived_from": SOURCE_BASELINE,
        **baseline,
    }

    run = json.loads(run_src.read_text())
    env = run["environment"]
    canonical = {
        "record_kind": "canonical_run_example",
        "description": ("Environment observed INSIDE one canonical "
                        "open-loop run of record; copied verbatim from "
                        "the recorded artefact (no field invented)."),
        "source_run": SOURCE_RUN,
        "experiment_id": run.get("experiment_id"),
        "dataset": run.get("dataset"),
        "model": run.get("model"),
        "seed": run.get("seed"),
        "schedule_hash": run.get("schedule_hash"),
        "queue_capacity": run.get("queue_capacity"),
        "producer_core": run.get("producer_core"),
        "worker_core": run.get("worker_core"),
        "thread_state_observed_in_process": run.get("thread_state"),
        "environment": env,
        "started": run.get("started"),
        "ended": run.get("ended"),
    }

    te = env.get("thread_env", {})
    pinned = all(te.get(k) == "1" for k in
                 ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                  "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"))
    aff = env.get("cpu_affinity", [])
    if not pinned or len(aff) != 1:
        print("[env] FAIL: canonical run is not single-thread pinned "
              f"(thread_env={te}, affinity={aff})", file=sys.stderr)
        return 1

    outdir = REPO / "environment"
    (outdir / "host_baseline.json").write_text(
        json.dumps(baseline_out, indent=1) + "\n")
    (outdir / "canonical_run_example.json").write_text(
        json.dumps(canonical, indent=1) + "\n")
    print("[env] wrote environment/host_baseline.json "
          "(default pools; no pinning)")
    print(f"[env] wrote environment/canonical_run_example.json "
          f"(affinity={aff}, threads fixed to one, "
          f"schedule_hash={run.get('schedule_hash', '')[:12]})")
    print("[env] PASS: 'threads fixed to one' verified from the "
          "in-run observed thread environment")
    return 0


if __name__ == "__main__":
    sys.exit(main())
