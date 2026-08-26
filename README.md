# AI-IDS-Analyzer

![AI-IDS-Analyzer](./AI-IDS-Analyzer_Logo.png)

**Status: public release candidate — licensed under Apache-2.0**
(see [License](#license)). Intended home:
<https://github.com/MyeongHaHwang/AI-IDS-Analyzer>.

Deployment-oriented streaming evaluation framework for network
intrusion detection (NIDS).

## Relation to the paper

This repository is the source and artefact release accompanying the
Computer Networks submission *"AI-IDS-Analyzer: A Deployment-Oriented
Streaming Evaluation Framework for Network Intrusion Detection"*. It
contains the complete framework source, the streaming measurement
harness, the recorded measurement artefacts behind every table and
figure of the paper, and validators that regenerate and check all of
them (`reports/CLAIM_EVIDENCE_MATRIX.csv` links each publication item
to its evidence).

## Scope and non-goals

In scope: reproducing and auditing the paper's measurements, running
the framework on the eight documented public corpora, and extending it
with new algorithms/features/metrics/datasets
([docs/EXTENDING.md](docs/EXTENDING.md)).

Non-goals: this is a **measurement and evaluation framework, not a
hardened production IDS**. It parses untrusted network captures and
loads serialized model bundles — see
[Security warning](#security-warning). Bit-identical latency/throughput
on different hardware is explicitly not a goal (see
[Hardware dependence](#hardware-dependence)).

The release supports dataset-free smoke validation, exact verification
of the published outputs from checksummed recorded artefacts, and
protocol-level rerunning from legally obtainable public datasets.
Hardware-dependent latency and throughput are re-measured rather than
expected to match bit for bit on a different host.

## Key contributions

- A **causal window builder**: sliding windows over packet streams with
  strict half-open `[S, S+L)` membership, emission only when the trace
  clock passes the window end (no future information), idle-flow
  pruning, and a legacy mode used for the causal-vs-legacy ablation.
- An **open-loop streaming harness**: exogenous precomputed arrival
  schedules (deterministic, SHA-256-hashed, identical across models), a
  producer in its own pinned process that never blocks on inference, a
  **bounded FIFO queue with tail-drop admission**, timeout-aware
  micro-batching, and an exact per-event state machine
  (`scheduled → attempted → {dropped | admitted} → {completed-by-end |
  in-service-at-end | residual-at-end} → drain`), with accounting
  identities asserted to close exactly.
- **Deployment-relevant metrics**: completion-at-end, deadline-miss
  ratios over documented denominators (admitted vs offered), producer
  lateness, queue backlog/drops — kept strictly distinct from
  detection-quality metrics.
- **Detection quality across eight public corpora** with row-level
  bootstrap CIs, multiseed retraining variance, Friedman + Nemenyi
  cross-dataset ranking, and support-masked per-class views.
- A **published-results registry** with SHA-256-checksummed artefacts
  and tooling that fails when a published number and its artefact
  disagree.

## Architecture

Component counts below are auto-derived from the registries by
`scripts/build_component_inventory.py`
(→ `metadata/component_inventory.json`): 13 framework classifiers plus
one modified Anomaly Transformer extension (14 model backends total),
18 packet + 44 flow features, 18 metrics, 8 dataset configurations.
Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

```
multi-tester.py                 framework entry point (YAML-configured)
├── modules/                    dataset handler, feature extractor,
│                               model manager, result reporter,
│                               preprocessing, diagnostics, realtime
├── algorithms/                 13 classifiers + Anomaly Transformer
│                               extension (LR, DT, NB, RF, ET, XGB,
│                               LGBM, CatBoost, SVM, FFNN, CNN, RNN,
│                               LSTM + AT)
├── metrics/                    18 metrics (F1, FPR, FNR, per-class, …)
├── features/                   18 packet + 44 flow features
├── definitions/, helpers/      packets, flows, windows, readers
├── extensibility/              add_{algorithm,metric,feature,dataset}.py
└── src/
    ├── streaming/pipeline.py   causal windows, bounded queue, decode
    ├── streaming/openloop.py   open-loop producer, schedules, batching
    ├── streaming/train.py      deterministic model bundles (seed 42)
    ├── streaming/envcap.py     environment capture, thread pinning
    └── evaluation/             metric views, bootstrap, ranking, …
```

## The two streaming modes

- **`window_open_loop_replay`** — window feature vectors are
  precomputed and placed in shared memory; the timed path is
  *queue → preprocessing → inference → alert*. This isolates the
  serving path from feature extraction and is the canonical mode of
  the 1,626-run campaign.
- **`pcap_full_pipeline`** — the producer live-decodes the PCAP,
  builds causal windows, and extracts features on its own core; events
  are enqueued at `max(scheduled, feature_ready)` and producer
  lateness is recorded per event. This measures the full
  packets-to-alert path.

## Repository structure

```
algorithms/ features/ metrics/ modules/ …   framework registries
src/streaming/, src/evaluation/             measured harness + analysis
scripts/                                    reproduction, validation,
                                            derived-metadata builders
tests/                                      invariant test suites
results/, reports/, runs/, configs/         recorded artefacts of record
artefacts/                                  checksums, manifests,
                                            result-to-artefact map
paper_outputs/                              published tables/figures/
                                            values of record
metadata/, environment/                     auto-derived inventory,
                                            host/run provenance
docs/                                       full documentation set
outputs/                                    (generated; git-ignored)
```

## Installation

Python ≥ 3.12. From the repository root:

```bash
make setup                                # pip install -r requirements.txt
# exact environment of record (pinned lock):
python3 -m pip install -r requirements.lock.txt
```

`requirements.txt` covers the verification and streaming paths;
TensorFlow/PyTorch extras are only needed for the deep-learning
algorithms (see the file's header). A reference `Dockerfile` is
provided (not yet CI-validated — see `REPRODUCIBILITY_REPORT.md`).

## Five-minute smoke test

```bash
make test    # invariant suites: causal windows, recorded-artefact
             # identities, streaming/queue/reproducibility extras
make smoke   # synthetic end-to-end pipeline exercise (< 1 minute)
```

The smoke profile generates a synthetic RFC5737 trace and runs decode
→ causal windows → features → training + fitted-preprocessor bundle →
open-loop replay (micro-batched) → forced tail-drop pressure cell →
full-pipeline mode → table-generation sanity, asserting the accounting
identities at each step. No dataset needed. Outputs stay under
`outputs/smoke/`, never under `results/`.

## Dataset acquisition

Raw third-party datasets are **not redistributed**. See
[docs/DATASETS.md](docs/DATASETS.md) and run:

```bash
python3 scripts/download_data.py --list
python3 scripts/download_data.py cicids2017     # automated (kagglehub)
python3 scripts/download_data.py unsw-mg24      # prints manual steps
python3 scripts/prepare_dataset.py --list       # preparation dispatch
```

Every acquired/prepared file is verified against recorded SHA-256
checksums (`data/dataset_checksums.json`,
`data/raw_input_checksums.json`); the scripts refuse to proceed on a
checksum mismatch, so a silently different dataset version is
impossible.

## Artefact verification

```bash
make verify-artefacts   # ~2 min
```

Checks: registry checksums, absence of invalidated artefacts,
byte-identical regeneration of every published table, numerical
identity of every registered full-precision value (so display rounding
cannot hide a divergence), registry recomputation, figure regeneration
from checksummed source data (figure PDFs are regenerated and checked
for success; PDF bytes carry timestamp metadata and are deliberately
not byte-compared), and the full checksum manifest.

## Full reproduction

```bash
make reproduce-paper    # SAFE DRY-RUN by default: prints stages,
                        # required datasets, prerequisite status,
                        # time/disk estimates, exact commands, and
                        # blocked reasons
python3 scripts/reproduce_paper.py --allow-overwrite   # real execution
```

Requires the datasets (~60 GB) and roughly 17 h of recorded campaign
compute on the reference host. New runs write under
`outputs/reproduce/`; recorded artefacts under `results/` are never
overwritten by default. Details:
[docs/REPRODUCIBILITY.md](docs/REPRODUCIBILITY.md),
[docs/EXPERIMENTS.md](docs/EXPERIMENTS.md).

## Expected outputs

- `make smoke` → `[smoke] RESULT: PASS (all stages)`, outputs under
  `outputs/smoke/`.
- `make verify-artefacts` → `[verify] RESULT: PASS — all published
  tables and figures regenerate from the recorded artefacts`;
  regenerated tables/figures under `outputs/verify/paper/`.
- `make validate-release` → per-gate PASS/FAIL summary (15/15 with
  the authorized Apache-2.0 LICENSE in place).

## Hardware dependence

All published measurements: one host, CPU-only — Intel Core
i9-10850K @ 3.60 GHz (10 physical / 20 logical cores), 31 GiB RAM,
Linux kernel 6.17 (Ubuntu), Python 3.12.3, single pinned worker core +
separate pinned producer core, BLAS/OpenMP forced single-threaded
inside runs (`src/streaming/envcap.py`).

Two provenance records are shipped and must not be confused:
`environment/host_baseline.json` (host defaults: 20-thread pools, no
pinning) and `environment/canonical_run_example.json` (observed inside
a canonical run: one pinned core, all thread knobs = 1, schedule hash,
seed). Absolute latency/throughput re-measured on other hardware will
differ; workload semantics, state accounting, schedule hashes,
detection metrics, and output schemas reproduce exactly.

| Task | Time (reference host) | Disk |
|---|---|---|
| `make test` + `make smoke` | ≈ 1 min | MBs |
| `make verify-artefacts` | ≈ 2 min | ≈ 50 MB under `outputs/` |
| Dataset acquisition | hours (network-bound) | ≈ 60 GB raw |
| Canonical open-loop campaign (1,626 cells) | ≈ 10 h (recorded span) | ≈ 13 MB results |
| Producer-coupled e2e grid (1,140 cells) | ≈ 7 h (recorded span) | ≈ 9 MB results |
| Model bundles (Mirai + UNSW-MG24 × 6 models) | tens of minutes | ≈ 140 MB |

## Result-to-artefact traceability

Every published table/figure maps to its generating script and
checksummed source artefacts:
[artefacts/RESULT_TO_ARTEFACT_MAP.md](artefacts/RESULT_TO_ARTEFACT_MAP.md)
and [reports/CLAIM_EVIDENCE_MATRIX.csv](reports/CLAIM_EVIDENCE_MATRIX.csv),
both generated from
[results/published_results_registry.json](results/published_results_registry.json).
`scripts/verify_artefacts.py` enforces the mapping. Oversized artefacts
(per-window predictions, fitted bundles) are recorded with checksums in
[artefacts/external_artifacts_manifest.json](artefacts/external_artifacts_manifest.json)
(archive hosting pending — no URL/DOI invented).

## Known limitations

See [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md). Highlights:
single-host CPU-only measurement, single-worker serving, within-trace
Mirai causal ablation, UNSW-MG24 capture-level label granularity,
dataset duplicate/near-duplicate rates audited in the supplement
(S11), invalidated artefacts excluded (validator fails if they
reappear).

## Security warning

This framework **parses untrusted PCAP/PCAPNG input and loads
joblib/pickle model bundles, which can execute arbitrary code when
loaded**. Only process captures and bundles you trust, in an isolated
environment. Threat model and mitigations:
[SECURITY.md](SECURITY.md), [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

## Citation

See [CITATION.cff](CITATION.cff) and
[docs/CITATION_AND_CONTRIBUTORS.md](docs/CITATION_AND_CONTRIBUTORS.md).
The associated article is under submission at *Computer Networks*;
citation metadata will be updated with the article DOI upon acceptance.
No article or archive DOI exists yet.

## License

Licensed under the **Apache License, Version 2.0** — see
[LICENSE](LICENSE). The license was authorized by the authors'
institutions on 2026-08-26 (decision record:
`reports/LICENSING_DECISION_REQUIRED.md`). Third-party dependencies
retain their upstream licenses (`reports/DEPENDENCY_LICENSES.csv`);
datasets are never redistributed here and remain under their
providers' licenses.

## Contact

Please use the repository issue tracker at
<https://github.com/MyeongHaHwang/AI-IDS-Analyzer/issues> once the
repository is published. (Author contact details will be added
together with the manuscript's corresponding-author designation.)
