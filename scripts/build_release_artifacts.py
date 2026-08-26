#!/usr/bin/env python3
"""Assemble the local reproducibility package (Phase I) under
code/release_artifacts/. Nothing is uploaded anywhere; this collects the
artefacts that institutional policy permits sharing with the paper.

Contents: README, environment records, dependency lock, configuration
templates, dataset acquisition pointers + checksums, artefact schemas,
anonymised measurement artefacts, generation/validation scripts, and
the result-to-artefact command map. Framework source code is EXCLUDED
(institutional IP restriction) and listed as such.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))
REL = CODE / "release_artifacts"


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def copy(src: Path, dst_rel: str):
    dst = REL / dst_rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    elif src.exists():
        shutil.copy2(src, dst)


def main() -> int:
    REL.mkdir(exist_ok=True)

    # 1. Environment + dependency lock
    env = subprocess.run([sys.executable, "-m", "pip", "freeze"],
                         capture_output=True, text=True)
    (REL / "environment").mkdir(exist_ok=True)
    (REL / "environment/requirements.lock.txt").write_text(env.stdout)
    (REL / "environment/host_environment.json").write_text(json.dumps(
        __import__("src.streaming.envcap", fromlist=["capture_environment"])
        .capture_environment(), indent=1, default=str))

    # 2. Configuration templates (run YAMLs)
    for y in sorted(CODE.glob("*.yaml")) + sorted((CODE / "runs").glob("*-paper.yaml")):
        copy(y, f"configs/{y.name}")

    # 3. Measurement artefacts (anonymised: none contain PII by design)
    for rel in ("results/comnet/e2e_runs.csv",
                "results/comnet/e2e_aggregate.csv",
                "results/comnet/parser_bench.csv",
                "results/comnet/parser_bench_env.json",
                "results/comnet/detection_quality/cells.csv",
                "results/comnet/detection_quality/bootstrap_ci.csv",
                "results/comnet/multiseed/multiseed.csv",
                "results/comnet/multiseed/multiseed_summary.csv",
                "results/comnet/ranking/ranking.json",
                "results/comnet/ranking/nemenyi_full.csv",
                "results/comnet/tuning/tuning_log.csv",
                "results_manifest.json", "results_manifest.csv"):
        copy(CODE / rel, f"artefacts/{Path(rel).name}")

    # 4. Scripts: generation + validation (these ARE releasable)
    for s in ("scripts/generate_comnet_tables.py",
              "scripts/generate_comnet_supp_tables.py",
              "scripts/generate_comnet_relwork_table.py",
              "scripts/aggregate_comnet_e2e.py",
              "scripts/consistency_checks.py",
              "scripts/scan_stale_numbers.py",
              "scripts/build_results_manifest.py",
              "scripts/rebuild_detection_quality.py",
              "src/evaluation/metric_views.py"):
        copy(CODE / s, f"scripts/{Path(s).name}")

    # 5. Reports (audits double as documentation)
    for r in sorted((CODE / "reports").glob("*.md")):
        copy(r, f"reports/{r.name}")

    # 6. Dataset checksums for the prepared splits
    sums = {}
    for ds in ("mirai", "nsl-kdd", "unsw-nb15", "unsw-mg24", "ton-iot"):
        for split in ("training-flow.csv", "test-flow.csv"):
            p = CODE / "data" / ds / split
            if p.exists():
                sums[f"data/{ds}/{split}"] = sha256(p)
    for f in sorted((CODE / "runs").glob("*-t*.csv")):
        sums[f"runs/{f.name}"] = sha256(f)
    (REL / "dataset_checksums.json").write_text(json.dumps(sums, indent=1))

    # 7. Artefact schema
    (REL / "artefact_schema.md").write_text("""\
# Artefact schemas

## e2e cell JSON (results/comnet/e2e/<cell>.json)
One measured streaming run. Keys: dataset, model, mode
(trace|rate|onoff), parser_mode, offered_rate_target_wps, accel,
queue_capacity, batch_size, workers, duration_sec, warmup_sec, arrived,
served, alerts, service_ratio, queue{capacity, queue_drops, enqueued,
max_backlog, mean_backlog, residual_backlog}, queue_drop_ratio,
latency_ms{e2e_p50/p95/p99/p999/mean, queue_wait_p50/p99,
infer_p50/p99, feature_p50/p99}, deadline_miss_ratio{1/5/10/50/100ms},
measured_events, cpu_percent_mean/max, peak_rss_bytes, thread_state,
model_bundle, environment{...}, seed, repeat.
Queue drops and deadline misses are distinct by construction.

## events NPZ (results/comnet/events/<cell>.npz)
Per-event arrays: window_id, arrival_wall, enqueue_wall, dequeue_wall,
alert_wall, feature_ms, queue_wait_ms, preprocess_infer_ms, e2e_ms,
batch_size, true_label, pred_label, is_alert, in_warmup, dropped.

## detection_quality/cells.csv
One row per (dataset, model, view flattened): support-masked multiclass
metrics (pct) + binary benign-vs-attack metrics (pct) + provenance
(status canonical|standalone, raw_artefact).
""")

    # 8. Excluded components
    (REL / "EXCLUDED.md").write_text("""\
# Components not included in this artefact package

- Framework source code (multi-tester.py, modules/, algorithms/,
  features/, src/streaming pipeline implementation): publicly
  released as the AI-IDS-Analyzer source repository (see the paper's
  availability section); not duplicated inside this measurement
  package.
- Raw dataset payloads (48 GB): available from their official sources;
  see dataset_checksums.json for the prepared-split checksums and the
  per-dataset download scripts referenced in configs/.
- Per-event NPZ logs above 100 MB: available on request; summary JSONs
  included.
""")

    # 9. README
    (REL / "README.md").write_text(f"""\
# AI-IDS-Analyzer — release artefacts (Computer Networks revision)

Generated {time.strftime('%Y-%m-%d')}. This package accompanies the
manuscript and contains everything needed to VERIFY the published
results from recorded artefacts (see EXCLUDED.md for what is withheld
and why; the paper's availability statement matches this package).

- environment/    host environment + dependency lock
- configs/        the YAML configuration of every experiment
- artefacts/      raw/aggregated measurement artefacts (CSV/JSON)
- scripts/        table/figure generation + consistency validation
- reports/        audit and methodology reports
- dataset_checksums.json, artefact_schema.md

To regenerate every paper table/figure from artefacts:
    python3 scripts/generate_comnet_tables.py
    python3 scripts/generate_comnet_supp_tables.py
To validate manuscript-vs-artefact consistency:
    python3 scripts/consistency_checks.py
Result-to-artefact mapping: ../paper/RESULT_TO_ARTEFACT_MAP.md
""")
    n = sum(1 for _ in REL.rglob("*") if _.is_file())
    print(f"[release] {n} files under {REL}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
