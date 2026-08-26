# Reproducibility report — public release candidate v2 validation

- **Date**: 2026-08-26
- **Machine**: the paper's reference host — Intel Core i9-10850K
  (10 physical / 20 logical cores), 31 GiB RAM, Ubuntu Linux, kernel
  6.17.0-29-generic (see `environment/host_baseline.json`, sanitized)
- **Python**: 3.12.3
- **Environments used**: (a) the pinned reference environment matching
  `requirements.lock.txt`; (b) a **freshly created virtualenv with
  only `requirements.txt`** (direct pins) inside a clean copy of this
  repository placed in a temporary directory **whose path contains
  spaces** — the strictest portability configuration this host allows.
- **Predecessor**: the v1 release candidate (`github/`) was validated
  2026-08-16 and re-validated 2026-08-17; this build (`github_v2/`)
  started from that state and re-ran everything from scratch.

## Commands executed and results (reference environment, repo root)

| # | Command | Result |
|---|---|---|
| 1 | `make validate-release` (gates G1–G13) | **13/15 PASS** — the two failures are G6 (missing LICENSE) and G11 (legal gate), both **by design** pending the license authorization; every technical gate passes |
| 2 | `make test` — `tests/test_causal_windows.py` (11), `tests/test_submission_invariants.py` (15), `tests/test_streaming_extras.py` (26: five-tuple isolation, late packets, queue tail-drop/non-blocking/FIFO, schedule-hash determinism, open-loop identities, size/timeout batch triggers, baseline `run_cell` harness, bundle round trip, seed determinism, config round trip, registry existence, invalidated exclusion, checksum spot-check, inventory currency) | PASS — 52 checks, 0 failures |
| 3 | `make smoke` | PASS — all 8 stages, ≈ 4 s, outputs only under `outputs/smoke/` |
| 4 | `make verify-artefacts` | PASS — 20/20 registry checksums; invalidated artefacts absent; 30/30 published tables regenerate **byte-identically**; 297/297 registered full-precision values identical; registry `headline_values` reproduce; 3 data-driven figures regenerate from checksummed source data (PDF bytes deliberately not compared — timestamp metadata); full checksum manifest verified (count auto-recorded in `artefacts/release_manifest.json`, gate G13 cross-checks it) |
| 5 | `python3 scripts/reproduce_paper.py --dry-run` | PASS (exit 0) — plan with stages, prerequisites, blocked reasons printed; nothing executed |
| 6 | `python3 scripts/download_data.py unsw-mg24` / `python3 scripts/prepare_dataset.py mirai` (dataset-free checkout) | exit **2** with printed manual next actions, as designed (AT-08) |
| 7 | `make coverage` (core modules) | measured — see below |
| 8 | `sha256sum -c artefacts/checksums.sha256 --quiet` | PASS — every line OK |

## Clean-copy validation (fresh venv, path with spaces)

Copy at `…/scratchpad/clean clone v2/` (literal spaces). System
`python3 -m venv` is unavailable on this host (no `python3.12-venv`
package) — recorded, and a fresh environment was created with
`virtualenv` instead; then:

| Step | Result |
|---|---|
| `pip install --upgrade pip` + `pip install -r requirements.txt` | exit 0 (network fetch, direct pins only) |
| import of all 27 core modules | PASS (after the two portability fixes below) |
| `make test` | PASS (52 checks) |
| `make smoke` | PASS (all stages) |
| `make verify-artefacts` | PASS |
| `python3 scripts/reproduce_paper.py --dry-run` | PASS |
| `sha256sum -c artefacts/checksums.sha256` | PASS (all lines) |
| `make validate-release` | 13/15 — same two by-design license failures only |
| AT-10 extension scaffold (scratch copies, then discarded) | PASS — `add_metric.py --name at10_probe` imports by name; `add_algorithm.py --name at10_algo` registers as the 15th backend |

## Portability defects found by the fresh-venv run and fixed

1. `iutils/autils.py` eagerly imported all deep-learning backends, so
   the framework core failed to import in a direct-requirements
   environment (`No module named 'keras'`) — undetected in v1 because
   the reference environment has the extras. Fixed with a lazy
   per-algorithm registry: missing optional backends are reported and
   skipped at registry time; in the full environment all 14 backends
   register exactly as before (verified). The `add_algorithm.py`
   scaffold was updated to the new registry and re-tested.
2. `algorithms/decision_tree.py` carried dead imports
   (`IPython.display`, `six`, `export_graphviz` — never used). Removed.

Neither change touches any numeric path; `make verify-artefacts`
passes byte-identically before and after.

## Intermittent native crash (observed, mitigated, reported)

On the **first** heavy generator run in a fresh environment state, a
SIGSEGV (rc=139, empty stderr) occurred once in
`scripts/generate_comnet_tables.py` (matplotlib/BLAS warm-up);
immediately re-running succeeds and output is byte-identical
(reproduced 1-in-5 in a controlled loop, never after warm-up).
`scripts/verify_artefacts.py` now retries a generator **once** iff it
crashed with empty stderr, printing a visible warning; deterministic
generator defects (traceback on stderr) still fail immediately, and
the byte-level table comparison is unaffected either way.

## Core-module line coverage (`make coverage`)

| Module | Coverage |
|---|---|
| `src/streaming/openloop.py` | 92% |
| `src/streaming/pipeline.py` | 78% |
| `scripts/verify_artefacts.py` | 74–76% |
| **Total** | **81%** (target ≥ 80% met) |

Caveats, honestly recorded: child-process coverage collected via
`concurrency=multiprocessing` + `COVERAGE_CORE=sysmon` (the default
tracer segfaults under the smoke's multiprocessing); the remaining
uncovered pipeline lines are error branches and the CPU-monitor
thread; `verify_artefacts.py` under coverage instrumentation shows 2
spurious figure failures (instrumentation-only; plain runs pass).

## Profile results

- **Smoke (Level 1)**: PASS — dataset-free, < 1 min, covers synthetic
  PCAP → decode → causal windows → features → fit + serialization →
  bounded open-loop queue → inference → alerts → accounting, incl.
  half-open membership, no-future/no-phantom windows, five-tuple keys,
  explicit flush, deterministic schedule hash, non-blocking tail-drop,
  schedule-end vs drain separation, deadline denominators,
  timeout-aware micro-batching, preprocessor round trip.
- **Artefact verification (Level 2)**: PASS — all tables, figure
  source data, headline values, accounting identities, schedule
  hashes, registry, map, and manifest verified.
- **Full rerun (Level 3)**: **NOT RUN** as a fresh rerun (needs ~60 GB
  datasets, several manual acquisitions, ≈ 17 h recorded compute).
  Orchestration validated via `--dry-run`; the runners are the exact
  scripts that produced the recorded artefacts on this host. No fresh
  full-rerun claim is made. Hardware-dependent latency/throughput are
  re-measured, not bit-identical, on other hosts.

## Docker / CI status

- **Docker**: `NOT RUN: Docker unavailable` on this host. The image
  has never been built; the Dockerfile encodes the directly-validated
  commands only.
- **GitHub Actions**: `NOT RUN` — repository not created; the workflow
  has never executed; no CI badge is displayed.

## Unresolved blockers

See `reports/UNRESOLVED_BLOCKERS.md` (license authorization,
repository creation/push at the confirmed URL, external artefact
archive, manuscript author items).

## Final decision

**BLOCKED for public release** (license + repository creation are
human decisions); **READY FOR LOCAL REVIEW** — every machine-checkable
technical gate passes on both the reference environment and a fresh
direct-requirements environment in a path with spaces.
