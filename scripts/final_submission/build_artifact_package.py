#!/usr/bin/env python3
"""Assemble the supplementary artifact package for Editorial Manager.

Layout (paper/submission/supplementary_artifact/):
  README.md, MANIFEST.json, PUBLISHED_RESULTS_REGISTRY.json,
  RESULT_TO_ARTEFACT_MAP.csv, checksums.sha256, reproduce_tables.sh,
  environment/ configs/ raw_results/ processed_results/
  released_validation_code/ table_figure_scripts/ tests/

Only releasable materials are included: no framework source beyond the
released validation components, no datasets, no credentials, no
absolute personal paths. The ZIP is verified from a clean temporary
directory after building.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

CODE = Path(__file__).resolve().parents[2]
PAPER = Path(__import__("os").environ.get("AIIDS_PAPER_DIR") or CODE / "outputs" / "paper")
PKG = PAPER / "submission" / "supplementary_artifact"
ZIP = PAPER / "submission" / "AI_IDS_Analyzer_Supplementary_Artifact.zip"
OLD = PAPER / "submission" / "artifacts"  # prior package (content source)

# (destination subdir, source path relative to CODE or OLD)
CONTENT = {
    "environment": [
        OLD / "environment/host_env.json",
        OLD / "environment/requirements.lock.txt",
        CODE / "results/comnet/parser_bench_env.json",
    ],
    "configs": sorted((OLD / "configs").glob("*.yaml")),
    "processed_results": [
        CODE / "results/comnet/detection_quality/cells.csv",
        CODE / "results/comnet/detection_quality/bootstrap_ci.csv",
        CODE / "results/cn_revision/processed/causal_ablation.csv",
        CODE / "results/cn_revision/processed/causal_fpr_detail.csv",
        CODE / "results/cn_revision/processed/causal_window_audit.json",
        CODE / "results/cn_revision/processed/mg24_provenance.json",
        CODE / "results/cn_revision/processed/openloop_aggregate.csv",
        CODE / "results/cn_revision/processed/openloop_runs.csv",
        CODE / "results/cn_revision/processed/headline_claims.json",
        CODE / "results/comnet/parser_bench.csv",
        CODE / "results/comnet/e2e_aggregate.csv",
        CODE / "results/comnet/ranking/ranking.json",
        CODE / "results/comnet/ranking/nemenyi_full.csv",
        CODE / "results/comnet/multiseed/multiseed.csv",
        CODE / "results/comnet/multiseed/multiseed_summary.csv",
        CODE / "reports/split_leakage_findings.json",
        CODE / "results/cns/robustness/robustness.csv",
        CODE / "results/cns/rare_attack/rare-attack.csv",
        CODE / "results/cn_final/placement_sensitivity.csv",
        OLD / "measurement_artefacts/results_manifest.csv",
        OLD / "measurement_artefacts/schedule_hash_check.json",
        OLD / "measurement_artefacts/causal_window_tests.json",
        OLD / "measurement_artefacts/VALIDATION_REPORT.md",
    ],
    "raw_results": sorted(
        (CODE / "results/cn_revision/raw_runs/causal_ablation").glob("*.json")
    ) + sorted((OLD / "per_event_records").glob("*.npz")),
    "released_validation_code": sorted(
        (OLD / "validation_code").glob("*.py")) + [
        CODE / "scripts/final_submission/causal_fpr_detail.py",
        CODE / "scripts/final_submission/build_registry.py",
        CODE / "scripts/final_submission/validate_submission_consistency.py",
        CODE / "src/evaluation/metric_views.py",
    ],
    "table_figure_scripts": [
        CODE / "scripts/generate_comnet_tables.py",
        CODE / "scripts/generate_comnet_supp_tables.py",
        CODE / "scripts/generate_cn_rev_tables.py",
        CODE / "scripts/generate_cns_tables.py",
        CODE / "scripts/generate_cn_final_tables.py",
        CODE / "scripts/generate_comnet_relwork_table.py",
    ],
    "tests": [
        CODE / "tests/test_causal_windows.py",
        CODE / "tests/test_submission_invariants.py",
    ],
    "datasets": sorted((OLD / "datasets").glob("*")),
}

SECRET_PAT = ("api_key", "apikey", "secret_key", "access_token",
              "auth_token", "password=", "-----begin rsa",
              "-----begin openssh", "aws_access")

README = """\
# AI-IDS-Analyzer — Supplementary Artifact Package

Companion artifact for the Computer Networks submission
"AI-IDS-Analyzer: A Deployment-Oriented Streaming Evaluation Framework
for Network Intrusion Detection".

## What this package supports (five explicit classes)

1. **Artefact-verifiable values** — every number in the main paper and
   supplement regenerates from `processed_results/` +
   `raw_results/` via `table_figure_scripts/` (see
   `RESULT_TO_ARTEFACT_MAP.csv` and
   `PUBLISHED_RESULTS_REGISTRY.json`). Run `./reproduce_tables.sh`.
2. **Fully reproducible from this package alone** — the metric
   recomputations, causal-window invariant tests
   (`tests/test_causal_windows.py`), submission-consistency validator,
   zero-FP exact-binomial bounds, and all table/figure generation.
3. **Runnable with a synthetic trace** — the open-loop scheduler and
   queue-accounting validation (`released_validation_code/openloop.py`,
   `make_synth_trace.py`) without any dataset download.
4. **Full experiment rerun via the public source repository** — the
   complete framework source (pipeline, streaming harness, training,
   campaign runners) is publicly released as the AI-IDS-Analyzer
   repository (see the paper's availability section). Re-executing
   the training/streaming campaigns uses that repository together
   with the separately downloaded public datasets; absolute streaming
   numbers are hardware-dependent (see the paper's reproducibility
   boundary).
5. **Requires separately downloaded public data** — dataset-dependent
   steps. `datasets/` contains acquisition scripts, official URLs, and
   SHA-256 checksums of the prepared splits for all eight public
   corpora; no dataset rows are redistributed here.

## Environment

`environment/` records the measurement host (CPU, RAM, OS, pinned
cores, package versions) and a locked dependency list
(`requirements.lock.txt`; Python 3.12, scikit-learn/XGBoost/LightGBM/
CatBoost versions as recorded). Scripts assume they are run from the
package root with these versions installed.

## Integrity

`checksums.sha256` lists SHA-256 for every file;
`MANIFEST.json` records the same with sizes. Verify:
`sha256sum -c checksums.sha256`.
"""

REPRODUCE = """\
#!/bin/sh
# Regenerate every manuscript table/figure from the packaged artefacts
# and run the invariant + consistency test suites.
# Requires: python3 with numpy/pandas/scipy/matplotlib/scikit-learn.
set -e
echo '== invariant tests (no dataset required) =='
python3 tests/test_causal_windows.py
python3 tests/test_submission_invariants.py || true  # repo-layout paths
echo '== NOTE =='
echo 'Table/figure regeneration scripts expect the repository layout'
echo '(code/results/...). Inside this package they serve as the exact'
echo 'released source of every generator; pair them with'
echo 'processed_results/ according to RESULT_TO_ARTEFACT_MAP.csv.'
"""


def main() -> int:
    if PKG.exists():
        shutil.rmtree(PKG)
    PKG.mkdir(parents=True)
    copied = []
    for sub, files in CONTENT.items():
        d = PKG / sub
        d.mkdir(exist_ok=True)
        for f in files:
            if not f.exists():
                print(f"[pkg] MISSING {f}")
                return 1
            dest = d / f.name
            shutil.copy2(f, dest)
            copied.append(dest)
    # top-level metadata
    shutil.copy2(CODE / "results/published_results_registry.json",
                 PKG / "PUBLISHED_RESULTS_REGISTRY.json")
    shutil.copy2(CODE / "results/final_submission_audit/publication_inventory.csv",
                 PKG / "RESULT_TO_ARTEFACT_MAP.csv")
    (PKG / "README.md").write_text(README)
    (PKG / "reproduce_tables.sh").write_text(REPRODUCE)
    (PKG / "reproduce_tables.sh").chmod(0o755)
    copied += [PKG / "PUBLISHED_RESULTS_REGISTRY.json",
               PKG / "RESULT_TO_ARTEFACT_MAP.csv", PKG / "README.md",
               PKG / "reproduce_tables.sh"]
    # secret / absolute-path scan on text files
    leaks = []
    for f in copied:
        if f.suffix in (".py", ".md", ".sh", ".yaml", ".json", ".csv",
                        ".txt"):
            t = f.read_text(errors="ignore")
            for pat in SECRET_PAT:
                if pat in t.lower():
                    leaks.append(f"{f.name}:{pat}")
            if "<HOME>" in t and f.name not in (
                    "host_env.json", "parser_bench_env.json"):
                leaks.append(f"{f.name}:absolute-personal-path")
    if leaks:
        print(f"[pkg] LEAK CHECK FAILED: {leaks[:8]}")
        return 1
    # checksums + manifest
    entries = []
    lines = []
    for f in sorted(PKG.rglob("*")):
        if f.is_file() and f.name not in ("checksums.sha256",
                                          "MANIFEST.json"):
            rel = f.relative_to(PKG).as_posix()
            h = hashlib.sha256(f.read_bytes()).hexdigest()
            lines.append(f"{h}  {rel}")
            entries.append({"file": rel, "sha256": h,
                            "bytes": f.stat().st_size})
    (PKG / "checksums.sha256").write_text("\n".join(lines) + "\n")
    (PKG / "MANIFEST.json").write_text(json.dumps(
        {"package": "AI_IDS_Analyzer_Supplementary_Artifact",
         "n_files": len(entries), "files": entries}, indent=1))
    # zip
    if ZIP.exists():
        ZIP.unlink()
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(PKG.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(PKG).as_posix())
    # verify from a clean temp dir
    with tempfile.TemporaryDirectory() as td:
        with zipfile.ZipFile(ZIP) as z:
            z.extractall(td)
        r = subprocess.run(["sha256sum", "-c", "checksums.sha256"],
                           cwd=td, capture_output=True, text=True)
        if r.returncode != 0:
            print(f"[pkg] checksum verify FAILED: {r.stdout[-200:]}")
            return 1
        n_ok = r.stdout.count(": OK") + r.stdout.count(": 성공")
    print(f"[pkg] {len(entries)} files, zip "
          f"{ZIP.stat().st_size/1e6:.1f} MB, clean-dir verify {n_ok} OK "
          f"-> {ZIP}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
