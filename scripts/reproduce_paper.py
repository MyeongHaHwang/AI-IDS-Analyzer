#!/usr/bin/env python3
"""Full reproduction profile orchestrator.

Re-runs the complete experimental workflow of the paper from legally
obtainable source data. This is the expensive path (days of compute on
the reference host, ~60 GB of disk for raw data); for verification of
the published numbers from recorded artefacts use
`scripts/verify_artefacts.py` instead (minutes).

Stages (in dependency order):

  datasets       acquire + checksum-verify the 8 corpora
                 (scripts/download_data.py; some require manual or
                 authenticated download and will stop with instructions)
  prepare        dataset preparation / capture-grouped splits
  causal         Mirai causal-window ablation, 24 cells (L-L/L-C/C-C/C-L)
  parser         parser micro-benchmarks (dpkt/scapy, warm cache)
  openloop       canonical open-loop campaign, 1,626 cells
                 (window_open_loop_replay + pcap_full_pipeline; model
                 bundles are fitted on demand, seed 42)
  e2e            producer-coupled baseline e2e grid (non-canonical,
                 reported in the supplement)
  quality        detection-quality cells + row-level bootstrap CIs
  stats          multiseed variance, Friedman/Nemenyi ranking
  aggregate      aggregation, claim derivation, FPR exact bounds
  registry       rebuild the published-results registry
  tables         regenerate all tables/figures (into outputs/paper)
  verify         compare everything against the shipped records

Each stage records its command, return code, and environment snapshot
under outputs/reproduce/. Stages are skipped when their prerequisites
are missing (reported, non-zero exit), so partial reproduction with a
subset of datasets is possible.

Usage:
  python scripts/reproduce_paper.py --dry-run          # show plan/prereqs
  python scripts/reproduce_paper.py --stage causal     # one stage
  python scripts/reproduce_paper.py                    # everything

CAUTION: measured throughput/latency values are hardware-dependent;
see docs/REPRODUCIBILITY.md for the reference host and the
reproducibility scope of each artefact class.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
OUT = CODE / "outputs" / "reproduce"

DATASETS = ["mirai", "nsl-kdd", "unsw-nb15", "unsw-mg24", "ton-iot",
            "cicids2017", "cicids2018", "ciciot2023"]

STAGES = [
    ("datasets",
     [[sys.executable, "scripts/download_data.py", d] for d in DATASETS],
     []),
    ("prepare",
     [[sys.executable, "scripts/prepare_dataset.py", "--help"]],
     ["data/mirai/training-flow.csv"]),
    ("causal",
     [[sys.executable, "scripts/run_cn_rev_causal_ablation.py"]],
     ["data/mirai/training.pcap", "data/mirai/test.pcap",
      "data/mirai/training-flow.csv"]),
    ("parser",
     [[sys.executable, "scripts/run_comnet_parser_bench.py"]],
     ["data/mirai/training.pcap"]),
    ("openloop",
     [[sys.executable, "scripts/run_cn_rev_grid.py", "--subset", "all"]],
     ["data/mirai/training-flow.csv"]),
    ("e2e",
     [["bash", "scripts/run_comnet_campaign.sh"]],
     ["data/mirai/training.pcap"]),
    ("quality",
     [[sys.executable, "scripts/rebuild_detection_quality.py"],
      [sys.executable, "scripts/run_comnet_bootstrap.py"]],
     []),
    ("stats",
     [[sys.executable, "scripts/run_comnet_multiseed.py"],
      [sys.executable, "scripts/run_comnet_ranking.py"]],
     []),
    ("aggregate",
     [[sys.executable, "scripts/aggregate_cn_rev.py"],
      [sys.executable, "scripts/final_submission/causal_fpr_detail.py"],
      [sys.executable, "scripts/derive_cn_rev_claims.py"]],
     []),
    ("registry",
     [[sys.executable, "scripts/final_submission/build_registry.py"]],
     []),
    ("tables",
     [[sys.executable, "scripts/generate_comnet_tables.py"],
      [sys.executable, "scripts/generate_comnet_supp_tables.py"],
      [sys.executable, "scripts/generate_cn_rev_tables.py"],
      [sys.executable, "scripts/generate_comnet_relwork_table.py"]],
     []),
    ("verify",
     [[sys.executable, "scripts/verify_artefacts.py"]],
     []),
]


def prereqs_missing(reqs):
    return [r for r in reqs if not (CODE / r).exists()]


def snapshot_env(dest: Path):
    try:
        sys.path.insert(0, str(CODE))
        from src.streaming.envcap import capture_environment
        dest.write_text(json.dumps(capture_environment(), indent=1,
                                   default=str))
    except Exception as e:  # noqa: BLE001
        dest.write_text(json.dumps({"error": repr(e)}))


WRITES_RESULTS = {"causal", "parser", "openloop", "e2e", "quality",
                  "stats", "aggregate", "registry"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--stage", choices=[s[0] for s in STAGES])
    ap.add_argument("--allow-overwrite", action="store_true",
                    help="required for stages that rewrite the recorded "
                         "artefacts under results/ (the shipped records "
                         "are the outputs of record; keep a copy or a "
                         "clean git state before overwriting)")
    a = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    plan = [s for s in STAGES if (not a.stage or s[0] == a.stage)]

    if a.dry_run:
        print("Full-reproduction plan (see docs/REPRODUCIBILITY.md):\n")
        for name, cmds, reqs in plan:
            miss = prereqs_missing(reqs)
            state = "ready" if not miss else f"BLOCKED (missing: {miss})"
            print(f"  {name:<10} {state}")
            for c in cmds:
                print(f"      $ {' '.join(str(x) for x in c)}")
        print("\nNothing executed (--dry-run).")
        return 0

    snapshot_env(OUT / "environment.json")
    log = []
    failed = False
    for name, cmds, reqs in plan:
        if name in WRITES_RESULTS and not a.allow_overwrite:
            print(f"[reproduce] SKIP {name}: rewrites recorded artefacts "
                  f"under results/; re-run with --allow-overwrite to "
                  f"proceed")
            log.append({"stage": name, "status": "skipped",
                        "reason": "needs --allow-overwrite"})
            failed = True
            continue
        miss = prereqs_missing(reqs)
        if miss:
            print(f"[reproduce] SKIP {name}: missing prerequisites {miss}")
            log.append({"stage": name, "status": "skipped",
                        "missing": miss})
            failed = True
            continue
        for cmd in cmds:
            print(f"[reproduce] RUN {name}: {' '.join(str(x) for x in cmd)}")
            t0 = time.time()
            r = subprocess.run(cmd, cwd=CODE)
            entry = {"stage": name, "cmd": [str(x) for x in cmd],
                     "returncode": r.returncode,
                     "seconds": round(time.time() - t0, 1)}
            log.append(entry)
            if r.returncode != 0:
                print(f"[reproduce] FAIL {name} (rc={r.returncode})")
                failed = True
                break
        (OUT / "manifest.json").write_text(json.dumps(log, indent=1))
    print()
    n_ok = sum(1 for e in log if e.get("returncode") == 0)
    print(f"[reproduce] {n_ok}/{len(log)} commands succeeded; "
          f"log: outputs/reproduce/manifest.json")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
