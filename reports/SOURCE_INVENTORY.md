# Source inventory (Phase A audit, 2026-08-26)

Read-only audit of the project tree before building this release
candidate (`github_v2/`, this repository).

## Project locations audited

| Location | Role | Treatment |
|---|---|---|
| `github/` (v1 release candidate) | sanitized public release built and gate-validated 2026-08-16, re-validated 2026-08-17 (10/11 gates; LICENSE blocker) | **baseline: copied verbatim as the starting point of this repository** |
| `code/` | authoritative development tree (~50 GB incl. raw datasets, oversized artefacts) | source of record for artefacts NOT distributable in-repo; nothing copied except checksums of oversized artefacts |
| `paper/` | manuscript tree; submission build of record (`main_submission_build.pdf`, 33 pp; `supplementary.pdf`, 29 pp; 34/34 consistency checks, built 2026-08-16) | read-only reference for claims; not modified by this build |

## Authoritative-source decisions

- **Framework + harness code**: `github/` copies were already verified
  standalone (imports without `code/`; smoke/verify/invariant suites
  pass) and byte-equivalent to the development versions used for the
  recorded artefacts (v1 audit). No same-name conflicts requiring
  arbitration were found: `scripts/` in `github/` is the sanitized
  superset actually used by the verification pipeline, and the
  packaged copies inside `paper/submission/artifacts/` are snapshots
  *of* these scripts (v1 checksum-verified), not divergent versions.
- **Recorded artefacts**: `results/`, `reports/`, `runs/`, `configs/`
  as shipped in `github/` — identical hashes to the development tree's
  artefacts of record (registry-verified, 20 artefact hashes; full
  manifest re-verified in this build).
- **Oversized artefacts** (127 per-window prediction CSVs, 1.26 GB;
  18 fitted model bundles, 137 MB): live only in `code/`; recorded
  with per-file SHA-256 in `artefacts/external_artifacts_manifest.json`.
- **Environment records**: derived from recorded data only —
  `environment/host_environment.json` (host baseline) and the
  canonical open-loop run artefact
  `results/cn_revision/raw_runs/openloop/mirai-decision_tree-r5000-q1024-b1-rep1.json`
  (in-run pinned environment). Generator:
  `scripts/build_environment_records.py`.

## Key entry points identified

- Manuscript: `paper/main_submission_build.tex` (+
  `sections_comnet/*.tex`, `tables_generated/*.tex`); supplement:
  `paper/supplementary.tex`; build/validation:
  `code/scripts/final_submission/build_and_validate.py`.
- Experiments: `scripts/run_comnet_grid.py` (detection),
  `scripts/run_cn_rev_*` (open-loop campaign, via
  `scripts/reproduce_paper.py` orchestration),
  `scripts/run_comnet_e2e_streaming.py` (baseline grid),
  `scripts/run_comnet_parser_bench.py`, ranking/bootstrap/multiseed
  scripts.
- Table/figure generators: `scripts/generate_comnet_tables.py`,
  `generate_comnet_supp_tables.py`, `generate_cn_rev_tables.py`,
  `generate_comnet_relwork_table.py` (+ standalone-supplement
  generators).
- Registry of record: `results/published_results_registry.json`
  (30 publication items, 12 experiment groups, 297 headline values).

## Hygiene state at audit time

`github/` was clean (no caches, no private paths — v1 gates G4/G5
PASS); Git is not installed on this host, so no Git metadata exists in
any tree and Git status could not apply (recorded, not assumed).

## Conflicts

None requiring arbitration; no unresolved same-name divergent
implementations were found. (Recorded here because the build
instructions require explicit conflict reporting.)
