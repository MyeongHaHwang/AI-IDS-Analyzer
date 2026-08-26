# Architecture

Companion to the paper's Section 3; file references are to this
repository. Component counts are auto-derived
(`metadata/component_inventory.json`, regenerate with
`python3 scripts/build_component_inventory.py`).

## Framework (configuration-driven evaluation)

Entry point `multi-tester.py`, configured by one YAML per dataset
(`mirai.yaml`, `nsl-kdd.yaml`, …). Four pluggable modules
(`modules/`):

1. **Dataset handler** — raw captures (PCAP/PCAPNG + per-packet label
   file) or pre-extracted flow-record CSVs.
2. **Feature manager** — packets → per-flow sliding windows (1 s
   length, 100 ms stride in all experiments) → 44 flow features from
   the registry `features/flow/` (18 packet features in
   `features/packet/` serve the packet-level path). Features are added
   by dropping a module into the registry (docs/EXTENDING.md).
3. **Model manager** — 13 framework classifiers + the modified
   Anomaly Transformer extension case study (`algorithms/`, common
   interface `algorithms/algorithm.py`); hyperparameters come from the
   configuration.
4. **Result reporter** — enabled metrics (`metrics/`), per-window
   predictions, per-class probabilities, confusion matrices, per-stage
   diagnostics, all machine-readable.

## Measured streaming harness (`src/streaming/`)

- `pipeline.py` — PCAP decode (`iter_labeled_packets`), the causal
  `StreamingWindowManager` (half-open [S, S+L) membership, emission
  only when the trace clock passes the window end, idle-flow pruning,
  explicit end-of-trace flush), `FlowFeatureEncoder`, `BoundedQueue`
  (non-blocking tail-drop FIFO), `ModelBundle` (model + fitted
  preprocessor), and `run_cell` (producer-coupled baseline harness
  used for the supplementary e2e grid).
- `openloop.py` — deterministic arrival schedules (constant-rate,
  ON/OFF burst, trace-timestamp) with SHA-256 schedule hashes; the
  open-loop producer *process* (own pinned core, monotonic ns clock,
  never blocks on inference); `run_open_loop` with the per-event state
  machine, completion-at-end vs bounded-drain accounting,
  deadline-miss ratios over both documented denominators, and
  timeout-aware dual-trigger micro-batching.
- `train.py` — deterministic (seed 42) model-bundle training with
  fitted-preprocessor serialization.
- `envcap.py` — environment capture (CPU, BLAS/OpenMP pools, thread
  env, affinity, governor/turbo, load, command line) recorded into
  every run artefact; see `environment/host_baseline.json` vs
  `environment/canonical_run_example.json`.

### The two measured modes

| | `window_open_loop_replay` | `pcap_full_pipeline` |
|---|---|---|
| features | precomputed, shared memory | live-extracted by the producer |
| timed path | queue → preprocess → infer → alert | decode → windows → features → queue → infer → alert |
| role | canonical serving-path campaign (1,626 runs) | full packets-to-alert path |
| producer lateness | n/a (schedule-paced) | recorded per event |

## Analysis layer (`src/evaluation/`, `src/network_pipeline/`)

Metric views (support-masked per-class), bootstrap CIs, Friedman +
Nemenyi ranking, calibration/robustness/zero-day standalone studies,
micro-batch analytical model, feature-cost and placement analyses.

## Artefact and validation layer

`results/published_results_registry.json` (single source of truth) →
generated `artefacts/RESULT_TO_ARTEFACT_MAP.md`,
`reports/CLAIM_EVIDENCE_MATRIX.{csv,json}`, `artefacts/checksums.sha256`,
`artefacts/release_manifest.json`, `paper_outputs/`.
`scripts/verify_artefacts.py` regenerates every published table/figure
and fails on divergence; `scripts/validate_release.py` runs the
release gates (G1–G13).
