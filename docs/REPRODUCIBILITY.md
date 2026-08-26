# Reproducibility

## Three profiles

### 1. Smoke (`make smoke`, < 1 minute, dataset-free)

`scripts/reproduce_smoke.py` exercises every pipeline stage on a
synthetic RFC5737 trace: decode → causal windows (membership and
no-future-leakage asserted) → feature extraction → model + fitted
preprocessor bundle (serialisation round-trip checked) → open-loop
replay with micro-batching → forced tail-drop pressure cell →
`pcap_full_pipeline` mode → table-generation sanity. The exact
accounting identities (`attempted = admitted + dropped`;
`admitted = completed-by-end + in-service-at-end + residual-at-end`;
drain never improves completion-at-end) are asserted on every cell.

### 2. Artefact verification (`make verify-artefacts`, ≈ 2 minutes)

`scripts/verify_artefacts.py` regenerates every published table and
figure from the recorded artefacts shipped under `results/` and fails
on any divergence:

- 20 registry artefacts exist and match their recorded SHA-256;
- invalidated artefacts are absent;
- all 30 published `.tex` tables regenerate **byte-identically**;
- all 297 registered full-precision values regenerate **numerically
  identically** (display rounding is checked separately from full
  precision via `values.json`);
- `build_registry.py` recomputation reproduces the shipped
  `headline_values`;
- figures regenerate (PDF bytes are not stable across matplotlib
  runs, so figures are checked for successful regeneration, not byte
  equality);
- the full checksum manifest verifies (`artefacts/checksums.sha256`;
  the file count is recorded automatically in
  `artefacts/release_manifest.json`, never hand-maintained).

### 3. Full reproduction (`scripts/reproduce_paper.py`, day-scale)

Re-runs the complete workflow from legally obtainable data:
acquisition → preparation → causal ablation → parser benchmarks →
1,626-cell open-loop campaign → producer-coupled e2e grid →
detection quality + bootstrap → multiseed + ranking → aggregation →
registry → tables → verification. `--dry-run` prints the plan with
per-stage prerequisite status; stages that rewrite the recorded
artefacts require `--allow-overwrite`. Recorded campaign spans on the
reference host: ≈ 10 h (open-loop), ≈ 7 h (e2e grid).

## Determinism

- **Seeds**: model fitting uses seed 42 (recorded per bundle
  metadata); bootstrap/uncertainty procedures use seed 20260813 with
  n=2000 resamples (recorded in the registry per experiment group).
- **Schedules**: open-loop arrival schedules are precomputed and
  SHA-256-hashed; the hash is recorded in every run artefact and
  checked to be identical across models of the same cell
  (`results/cn_revision/validation/schedule_hash_check.json`).
- **Threads**: BLAS/OpenMP forced to one thread; producer and worker
  pinned to separate physical cores (`src/streaming/envcap.py`).
- **Windows**: causal window emission is deterministic and covered by
  `tests/test_causal_windows.py` (T9 deterministic replay).

## Unavoidable nondeterminism

- Wall-clock latency/throughput values vary with hardware, kernel,
  thermal state, and background load: full reproduction reproduces
  the protocol and orderings, not the exact milliseconds.
- Deep-learning training (Anomaly Transformer, Keras models) is
  sensitive to backend/initialisation despite seeding; the affected
  cells are labelled `standalone` in the artefacts and excluded from
  the cross-dataset ranking.
- PDF figure bytes differ across matplotlib runs (timestamps); table
  `.tex` bytes are stable and compared exactly.

## Environment of record

`environment/host_environment.json` (sanitized): Intel i9-10850K,
10/20 cores, 31 GiB RAM, Ubuntu Linux kernel 6.17, Python 3.12.3,
CPU-only, governor `powersave`, turbo on. Exact package pins:
`requirements.lock.txt` (158 packages). Every streaming run artefact
embeds its own environment snapshot.

## Verification vs. rerun — the boundary

Artefact verification proves that every published number is generated
by the released scripts from the recorded, checksummed measurement
artefacts — it does not re-measure. Full reproduction re-measures;
absolute streaming numbers then depend on hardware. Both paths are
provided and clearly separated; neither is claimed to be the other.
