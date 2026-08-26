# Technology-transfer guide

This public repository contains no trade secrets and no
institution-internal information; it is the complete public research
release. This document maps what a receiving organisation gets, what
the boundaries are, and what a transfer beyond the public release
would additionally require. Readiness assessment:
`reports/TECH_TRANSFER_READINESS.md`.

## 1. Technology overview and problem solved

AI-IDS-Analyzer evaluates network-intrusion-detection models under
*deployment* conditions rather than offline test sets: causal
(no-future-information) windowing, open-loop offered load with bounded
tail-drop queues and exact per-event accounting, timeout-aware
micro-batching, and detection quality across eight public corpora with
statistical comparison. It answers "will this model survive its
offered load on this hardware, and what does it actually detect?"

## 2. Core modules and ownership boundary

| Module | Contents | Origin |
|---|---|---|
| framework (`modules/`, `algorithms/`, `features/`, `metrics/`) | configuration-driven evaluation | this project |
| streaming harness (`src/streaming/`) | causal windows, open-loop, queue, accounting | this project |
| analysis (`src/evaluation/`, `src/network_pipeline/`) | bootstrap, ranking, analytical models | this project |
| third-party deps | numpy/sklearn/xgboost/… | upstream licenses — `reports/DEPENDENCY_LICENSES.csv`, `reports/SBOM.json` |
| datasets | eight public corpora | original providers' licenses; never redistributed here |

The public code's own license is **Apache-2.0** (authorized
2026-08-26; decision record `reports/LICENSING_DECISION_REQUIRED.md`).

## 3. Public API and configuration schema

- Framework: `multi-tester.py` + one YAML per dataset (schema by
  example: `mirai.yaml`; sections `dataset_handler`,
  `feature_extractor`, `model_manager`, `result_reporter`).
- Harness: `src/streaming/openloop.py::run_open_loop` and
  `src/streaming/pipeline.py::run_cell` (keyword-only arguments are
  the contract), schedules via `build_{rate,onoff,trace}_schedule`.
- Derived-metadata builders: `scripts/build_*.py` (each is
  self-documenting and exits non-zero on inconsistency).

## 4. Input/output contracts

- Inputs: PCAP/PCAPNG + per-packet label file, or flow-record CSV
  (schema: docs/DATASETS.md); prepared splits checksummed in
  `data/dataset_checksums.json`.
- Outputs: per-run JSON with the full state-machine accounting and
  sanitized environment record (schema: docs/ARTEFACT_SCHEMA.md);
  per-window prediction CSVs; aggregated campaign CSVs
  (`results/cn_revision/processed/openloop_runs.csv` header is the
  canonical column list).

## 5. Extension procedure

docs/EXTENDING.md (algorithms, features, metrics, datasets; scaffolds
in `extensibility/`).

## 6. Model bundle format

`joblib` archive of `ModelBundle` (model, fitted scaler, label
encoder, feature-name list, benign label; `.meta.json` sidecar with
seed and data identity). Security caveat: joblib load executes pickle
— checksum before load (docs/THREAT_MODEL.md).

## 7. Deployment assumptions, scaling, benchmark contract

docs/DEPLOYMENT.md. The benchmark contract (pinning, clocking, queue
discipline, accounting identities) defines a *valid measurement*; the
acceptance tests below verify a receiving environment honours it.

## 8. Acceptance-test procedure

AT-01…AT-10 in `reports/TECH_TRANSFER_READINESS.md`, all runnable
without third-party data except AT-08 (which verifies the *detection*
of missing data prerequisites).

## 9. Security constraints

SECURITY.md + docs/THREAT_MODEL.md (untrusted capture parsing, pickle
deserialization, resource exhaustion, dependency pins).

## 10. Maintenance and versioning

Semantic-ish versioning starting at 1.0.0 (CITATION.cff); CHANGELOG.md
per release; the published-results registry is append-only — a changed
published number requires a registry update with a documented reason
(scripts/verify_artefacts.py enforces agreement).

## 11. Known technical debt

- `run_cell` (producer-coupled baseline) and `run_open_loop` share
  concepts but not code; unification would simplify maintenance.
- Deep-learning backends (TensorFlow/PyTorch) are optional and their
  training loops are less hardened than the classical path.
- nsl-kdd/unsw-nb15 prepared-split conversion scripts predate the
  release (splits are checksum-pinned; see KNOWN_LIMITATIONS.md).
- Docker/CI not yet executed (host lacks Docker/Actions).

## 12. Boundary between public code and transfer-only items

Everything scientific is public. Not in the public repository, and
subject to a separate transfer decision: oversized artefacts of record
(`artefacts/external_artifacts_manifest.json`, checksummed, archive
pending), and any future institution-specific deployment
configurations. There are no hidden code components.

## 13. Commercialisation gaps (future work for a product)

Multi-worker/service-mesh serving, online model updates, hardened
parsers (fuzzing campaign), operator UI/alert routing, long-horizon
drift monitoring, and a supported-hardware qualification matrix.

## 14. Legal / IP review checklist before transfer

1. Authorized license decision for this code: **resolved — Apache-2.0**
   (authorized 2026-08-26).
2. Institutional IP position (KEPRI) on derivative/commercial use.
3. Third-party dependency license compatibility for the intended use
   (`reports/DEPENDENCY_LICENSES.csv`).
4. Dataset licenses: recipients must acquire the corpora themselves;
   no redistribution rights transfer with this code.
5. Export-control/affiliation review as required by the institutions.
