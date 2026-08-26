# Paper–repository crosswalk (2026-08-26)

Latest submission of record: *"AI-IDS-Analyzer: A Deployment-Oriented
Streaming Evaluation Framework for Network Intrusion Detection"*,
Elsevier *Computer Networks* (research article), submission build of
2026-08-16 (33 pp main + 29 pp supplement), six authors (Hwang, Joo,
Kang, Jin, Kwon, Lee).

The per-table/figure mapping is machine-generated from the registry:
`CLAIM_EVIDENCE_MATRIX.csv` / `.json` (30 publication items). This
document crosswalks the paper's *prose* claims to repository evidence.

| Paper claim (verified quote/paraphrase) | Repository evidence | Status |
|---|---|---|
| "13 framework classifiers … plus a modified Anomaly Transformer integrated as an extension case study" (§3) | `algorithms/` = 13 + 1 (auto-counted, `metadata/component_inventory.json`) | MATCH |
| 14 implemented model backends in total | `total_model_backends: 14` in the inventory | MATCH |
| "computes 44 flow features per window" (§3) | `features/flow/` = 44 modules (auto-counted) | MATCH |
| window length 1 s, sliding interval 100 ms | `StreamingWindowManager` defaults (`src/streaming/pipeline.py`); asserted in tests | MATCH |
| eight public IDS corpora | 8 dataset YAMLs; docs/DATASETS.md table | MATCH |
| producer process pinned to its own physical core; worker on a different pinned core; model and BLAS thread counts fixed to one (§3.2) | `environment/canonical_run_example.json`: observed `thread_env` all "1", `cpu_affinity=[2]`, distinct producer/worker cores; recorded per run | MATCH (verified from in-run observation, not host default) |
| schedules hashed and verified identical across all models of a comparable cell | `schedule_hash` per run record; equality asserted in `tests/test_submission_invariants.py`; determinism in `tests/test_streaming_extras.py` (S1/S2) | MATCH |
| exact per-event state machine; accounting identities; drain reported separately, never improving the real-time ratio | `run_open_loop` accounting; identities asserted in smoke + extras suites (O1–O3) | MATCH |
| canonical open-loop campaign of 1,626 runs | `results/cn_revision/processed/openloop_runs.csv` (n=1,626, asserted by invariant test) | MATCH |
| producer-coupled baseline grid of 1,140 cells (supplement) | `results/comnet/e2e_aggregate.csv` | MATCH |
| offered rates {500…} w/s, queue capacities 128–8192, dual-trigger micro-batching | campaign configs + `openloop_runs.csv` columns (`target_rate_wps`, `queue_capacity`, `batch_size`, `batch_timeout_ms`) | MATCH |
| hardware: Intel i9-10850K, 10/20 cores, 31 GiB, CPU-only, Python 3.12.3 | `environment/host_baseline.json` | MATCH |
| Mirai counts: 9,335 raw = 9,331 eligible + 4 malformed | invariant test "9,335 = 9,331 + 4" over recorded artefacts | MATCH |
| Code and Data Availability: complete source publicly released; datasets from original providers; oversized artefacts regenerable + on request | this repository; `artefacts/external_artifacts_manifest.json`; **repository URL confirmed** (github.com/MyeongHaHwang/AI-IDS-Analyzer) but repo not yet created/pushed; manuscript still needs the URL inserted at submission | PARTIAL — blocked on repo creation + license |

## Discrepancies found and their resolution

1. **README (v1) said "43 flow features"** while the paper and the
   registry say 44 → README rewritten; counts now auto-derived
   (G12 gate re-checks; hand-maintained counts removed).
2. **README (v1) hardcoded "3,161-file checksum manifest"** (stale —
   the manifest of record has grown) → removed; G13 gate now fails on
   any hand-written "N,NNN files" in prose and cross-checks
   `checksums.sha256` line count against `release_manifest.json`.
3. **`docs/DATASETS.md` referenced `scripts/prepare_dataset.py`, which
   did not exist** → implemented as a preparation dispatcher with
   checksum verification.
4. No numerical claim divergence: all 30 publication items regenerate
   byte-identically and all 297 registered full-precision values match
   (`make verify-artefacts`, re-run in this build).

## Unresolved (author-side) items

Repository creation/push at the confirmed URL; authorized LICENSE;
external artefact archive; corresponding author/CRediT/declarations
(manuscript side). See `UNRESOLVED_BLOCKERS.md`.
