# Technology-transfer readiness (2026-08-26)

Companion to `docs/TECH_TRANSFER.md`. Readiness summary, then the
acceptance-test suite a receiving organisation runs.

## Readiness assessment

| Dimension | State |
|---|---|
| Code completeness | complete; imports and runs standalone (no dependency on the development tree) |
| Documentation | full set under `docs/` (architecture, datasets, experiments, metrics, streaming protocol, reproducibility, deployment, extending, threat model, troubleshooting, tech transfer) |
| Test/validation | invariant suites + smoke + artefact verification + release gates; core-module line coverage 81% (openloop 92%, pipeline 78%, verify 74–76%) |
| Provenance | published-results registry, claim-evidence matrix, checksummed artefacts, external-artifact manifest with per-file SHA-256 |
| Environment | pinned lock (158 pkgs), SBOM, dependency-license inventory, host-baseline vs canonical-run records |
| Legal | READY — Apache-2.0 authorized 2026-08-26 (`LICENSING_DECISION_REQUIRED.md`); IP review checklist in docs/TECH_TRANSFER.md §14 |
| Distribution | GitHub-ready; oversized artefacts pending external archive |

Overall: **transfer-ready** — the license/IP blocker was resolved on
2026-08-26 (Apache-2.0 authorized).

## Acceptance tests

Run from a clean clone, Python ≥ 3.12, after
`pip install -r requirements.txt`. All are dataset-free except where
noted. Each criterion is the command's exit code (0 = pass) plus the
stated output.

| ID | What | Command | Input | Expected output / pass criterion |
|---|---|---|---|---|
| AT-01 | clean installation | `make setup` | requirements.txt | exit 0; subsequent imports succeed (`python3 -c "import src.streaming.pipeline"`) |
| AT-02 | synthetic smoke pipeline | `make smoke` | none (synthetic) | exit 0; final line `[smoke] RESULT: PASS (all stages)` |
| AT-03 | causal-window invariants | `python3 tests/test_causal_windows.py` | none | exit 0; `ALL PASS` (11 checks) |
| AT-04 | bounded-queue accounting | `python3 tests/test_streaming_extras.py` | none | exit 0; `ALL PASS`; includes Q1–Q3, O1–O8 identity checks |
| AT-05 | model-bundle round trip | included in AT-04 (R1/R2) and smoke stage 4 | none | reloaded bundle predictions identical to fitted bundle |
| AT-06 | artifact integrity | `python3 scripts/verify_artefacts.py` (first two steps) or `sha256sum -c artefacts/checksums.sha256` | shipped artefacts | exit 0; every manifest line OK; invalidated artefacts absent |
| AT-07 | table regeneration | `make verify-artefacts` | shipped artefacts | exit 0; `RESULT: PASS`; all published tables byte-identical, all registered values identical |
| AT-08 | external dataset prerequisite detection | `python3 scripts/download_data.py unsw-mg24` and `python3 scripts/prepare_dataset.py mirai` in a dataset-free checkout | none | exit 2 (not 0, not 1) with printed manual-acquisition / next-action instructions |
| AT-09 | sanitized environment report | `python3 scripts/build_environment_records.py` then inspect `environment/*.json` | shipped records | exit 0; canonical run shows all thread knobs "1" and single-core affinity; no real hostname/user path anywhere (`grep -rE "/home/[a-z]" environment/` finds nothing) |
| AT-10 | extension scaffold | in a scratch copy: `python3 extensibility/add_metric.py --name at10_probe` then `python3 -c "import metrics.at10_probe"`; discard the copy | none | exit 0 on both; module imports by name |

Verification status on the reference host (2026-08-26): AT-01–AT-09
executed and passing (AT-01 as pip dry-run resolution + import check
against the pinned environment of record; AT-06 via
`verify_artefacts`; AT-08 exit codes confirmed). AT-10 executed in a
temporary copy. See `../REPRODUCIBILITY_REPORT.md` for the full log.
