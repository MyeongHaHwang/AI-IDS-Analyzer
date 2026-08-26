# Metric definitions

## Deployment (streaming) metrics

Defined in `src/streaming/openloop.py`; schema in
`docs/ARTEFACT_SCHEMA.md`; protocol in `docs/STREAMING_PROTOCOL.md`.

- **Admission ratio** = admitted / scheduled; **drop ratio** =
  dropped / scheduled (tail-drops at the bounded queue).
- **Completion-at-end ratio** = completed_by_end / scheduled — the
  headline serving metric; completions during the bounded drain are
  reported separately and never folded in.
- **End-to-end latency** (per completed-by-end event) = completion −
  intended arrival; reported p50/p95/p99/p999/mean. In the legacy
  producer-coupled grid the components (queue wait, feature,
  preprocess+infer) are recorded per event.
- **Deadline-miss ratios** at 1/5/10/50/100 ms with two explicit
  denominators (among-admitted vs among-offered; the latter counts
  drops as misses). Queue drops and deadline misses are distinct by
  construction.
- **Producer lateness** = attempt − intended per event
  (p50/p95/p99/p999, % > 5 ms) plus an achieved-rate gate (±0.5%).
- **Batching**: effective batch size mean/p50/p95, number of batches,
  partial-batch percentage, terminal-partial-batch classification.

## Detection-quality metrics

Defined in `src/evaluation/metric_views.py` and the framework
`metrics/` package; recorded in
`results/comnet/detection_quality/cells.csv` (percentages).

- **Multiclass view**: support-masked macro precision/recall/F1
  (classes below the support threshold are masked, recorded per
  cell), accuracy.
- **Binary benign-vs-attack view**: FPR/FNR with explicit
  undefined-rate handling — when a run contains no benign (or no
  attack) rows, FPR (FNR) is `None`/blank, **never 0**, and the cell
  is flagged `degenerate_single_class`. UNSW-NB15's benign label
  vocabulary (`normal`) is canonicalised to `benign` at metric time.
- **Provenance**: every cell carries `status`
  (`canonical` | `standalone`) and the raw artefact path; standalone
  backfill cells are excluded from the cross-dataset ranking.

## Uncertainty

Recorded per experiment group in
`results/published_results_registry.json`:

- detection quality: row-level percentile bootstrap, n=2000,
  seed 20260813 (optimistic under temporal dependence — stated);
- causal ablation: time-block bootstrap (1-second blocks, 11 blocks)
  plus **one-sided 95% exact binomial (Clopper–Pearson) upper bounds**
  for zero-false-positive cells, where the bootstrap is degenerate;
- open-loop campaign: across-repeat t-based 95% CIs (5 repeats
  unbatched/burst, 3 for the batch grid);
- multiseed retraining: 5 seeds, fixed data;
- cross-dataset comparison: Friedman test + Nemenyi post-hoc
  (`results/comnet/ranking/`).

## Scale conventions

Detection metrics are stored in **percent** in `cells.csv` and
formatted by the table generators; streaming ratios are stored as
fractions in run JSONs and formatted at generation time. The
generators are the single formatting point, and
`scripts/verify_artefacts.py` compares both the formatted tables and
the full-precision `values.json`, so a scale mix-up cannot pass
verification.
