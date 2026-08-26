# Changelog

## 1.1.0 — 2026-08-26 (release candidate v2)

Reproducibility-audit build; no scientific result changed (all
published tables/values verified byte-/value-identical before and
after).

- Auto-derived component inventory
  (`scripts/build_component_inventory.py` →
  `metadata/component_inventory.json`), checked against the
  manuscript's stated counts (13 classifiers + 1 Anomaly Transformer
  extension = 14 backends; 44 flow features). Corrected two stale
  hand-written counts in prose (README "43 flow features", CHANGELOG
  "61 features" — actual registries: 44 flow + 18 packet).
- Claim-evidence matrix generated from the published-results registry
  (`reports/CLAIM_EVIDENCE_MATRIX.{csv,json}`).
- Environment provenance split into `environment/host_baseline.json`
  vs `environment/canonical_run_example.json` (derived from recorded
  run artefacts; "threads fixed to one" verified from in-run data).
- External-artifact manifest with per-file SHA-256 for the 145
  oversized artefacts of record (predictions + model bundles;
  archive pending, no URL/DOI invented).
- `paper_outputs/` view of the published tables/figures/values;
  `scripts/prepare_dataset.py` preparation dispatcher; SBOM +
  dependency-license inventory; tech-transfer, deployment, threat
  model, architecture, extending docs.
- New invariant suite `tests/test_streaming_extras.py` (five-tuple
  isolation, late packets, queue semantics, schedule hashing,
  micro-batch triggers, baseline harness, reproducibility checks);
  core-module coverage measurement (`make coverage`).
- Release gates extended: G11 legal, G12 derived-metadata currency,
  G13 manifest-count consistency (no hand-maintained counts).
- Repository URL confirmed and recorded in `CITATION.cff`/README
  (github.com/MyeongHaHwang/AI-IDS-Analyzer). License still pending
  authorization (release blocker).

## 1.0.0 — 2026-08-16

First public source release, accompanying the Computer Networks
submission "AI-IDS-Analyzer: A Deployment-Oriented Streaming Evaluation
Framework for Network Intrusion Detection".

- Framework source: configurable IDS evaluation pipeline
  (`multi-tester.py`) with 14 algorithms, 18 metrics, 62 packet/flow
  features (18 packet + 44 flow; auto-counted since 1.1.0), YAML-driven
  configuration, per-run diagnostics.
- Streaming evaluation layer (`src/streaming/`): causal window
  builder, open-loop workload generator with deterministic hashed
  schedules, bounded FIFO tail-drop queue, timeout-aware
  micro-batching, exact per-event state accounting, environment
  capture.
- Recorded measurement artefacts of the submission: 1,626-cell
  canonical open-loop campaign, 1,140-cell producer-coupled baseline
  grid, 24-cell causal ablation, parser benchmarks, detection-quality
  cells with bootstrap CIs, multiseed variance, Friedman/Nemenyi
  ranking.
- Published-results registry, result-to-artefact map, checksum
  manifest, and validators (`scripts/verify_artefacts.py`).
- Reproduction profiles: smoke (synthetic, dataset-free),
  artefact verification, full reproduction orchestration.

Sanitization relative to the internal research tree: machine-specific
absolute paths and the measurement host's name were replaced by
neutral placeholders (`<VENV>`, `<REPO>`, "measurement-host") in
environment metadata; no measured value was altered (verified — all
registry checksums and all 297 registered full-precision values are
byte-identical to the records; see REPRODUCIBILITY_REPORT.md).
