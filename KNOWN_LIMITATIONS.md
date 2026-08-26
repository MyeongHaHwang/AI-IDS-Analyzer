# Known limitations

(Resolved 2026-08-26: the former license blocker — the repository is
now licensed under Apache-2.0 by authorized institutional decision;
see `reports/LICENSING_DECISION_REQUIRED.md`.)

## Release blockers requiring human decisions

1. **Repository creation and push (author action).** The public URL is
   confirmed as <https://github.com/MyeongHaHwang/AI-IDS-Analyzer> and
   is recorded in `CITATION.cff` (`repository-code`) and the README.
   The repository has not been created/pushed yet, and the manuscript's
   availability statement still needs the URL inserted at submission
   (tracked on the manuscript side).
2. **External artefact archive (BLOCKING for two artefact classes).**
   Per-window prediction CSVs (~600 MB) and fitted model bundles
   (up to 113 MB) exceed GitHub limits and need an external archive
   (e.g., Zenodo) or Git LFS. Every such file is enumerated with its
   SHA-256 and regeneration command in
   `artefacts/external_artifacts_manifest.json`
   (`availability_status: pending`); their derived, registered
   artefacts (detection-quality cells, bootstrap CIs) ship in
   `results/` and are checksum-verified. No archive URL or DOI is
   invented.

## Scientific limitations (carried over from the paper — public code
## availability does not remove them)

- **Single-host, single-worker measurement.** All streaming numbers
  come from one CPU host (Intel i9-10850K, 31 GiB RAM, Linux 6.17,
  Python 3.12.3, CPU-only) with a pinned single worker; absolute
  throughput/latency values are hardware-dependent. Full reproduction
  reproduces the protocol; matching absolute numbers requires
  comparable hardware.
- **Within-trace Mirai evaluation.** The Mirai causal ablation trains
  and evaluates within one capture (temporal split); temporal
  dependence limits the bootstrap (11 one-second blocks for the causal
  protocol), and zero-FP cells carry exact one-sided binomial bounds
  instead of bootstrap CIs.
- **Dataset duplication and label caveats.** Split-provenance and
  duplicate audits (supplement S11, `reports/`,
  `results/cn_revision/processed/mg24_provenance.json`) document
  duplicate rates and label-granularity limits, including UNSW-MG24
  kill-chain label granularity derived from capture filenames.
- **Producer-coupled baseline grid is non-canonical.** The 1,140-cell
  e2e grid (results/comnet/e2e) couples the producer to the service
  path; it is reported in the supplement as a labelled baseline. The
  canonical numbers are the 1,626-cell open-loop campaign.
- **Analytical placement study.** Placement sensitivity composes
  measured per-stage latencies with assumed per-hop transport
  overheads; it is not a hardware-in-the-loop SDN/NFV/P4 deployment.
- **Deep-learning variance.** The Anomaly Transformer results are
  sensitive to initialisation; standalone retraining cells are
  labelled `standalone` in the detection-quality artefacts and are
  excluded from the cross-dataset ranking.

## Operational notes

- Deep-learning algorithms (CNN/RNN/LSTM/FFNN via TensorFlow,
  Anomaly Transformer via PyTorch) need the optional extras from
  `requirements.lock.txt`; the verification profiles do not need them.
- `data/nsl-kdd` and `data/unsw-nb15` prepared splits are pinned by
  SHA-256 but their original conversion scripts predate this release;
  acquisition of the originals is documented in docs/DATASETS.md.
- The Dockerfile and CI workflow are provided but were not executed on
  the reference host (no Docker/Actions there); the identical commands
  are validated directly on the host (see REPRODUCIBILITY_REPORT.md).
