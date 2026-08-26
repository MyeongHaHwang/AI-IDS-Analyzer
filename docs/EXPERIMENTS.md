# Experiment catalog

The authoritative mapping from every published table/figure to its
generator and artefacts is `artefacts/RESULT_TO_ARTEFACT_MAP.md`
(generated from the registry). This page explains the experiment
families and which scripts run them.

## Canonical experiments (main paper)

| Family | Runner | Artefacts | Tables/figures |
|---|---|---|---|
| Parser benchmarks (dpkt envelope / full-L4, scapy; warm+cold cache) | `scripts/run_comnet_parser_bench.py` | `results/comnet/parser_bench.csv` (+ env) | t_parser_bench, S10 |
| Causal-window audit + causal-vs-legacy ablation (Mirai, 24 cells, protocols L-L/L-C/C-C/C-L) | `scripts/run_cn_rev_causal_ablation.py` | `results/cn_revision/raw_runs/causal_ablation/`, `processed/causal_ablation.csv`, `processed/causal_fpr_detail.csv` | t_causal_audit, t_causal_ablation, S12 |
| Canonical open-loop campaign (1,626 cells: rate sweeps, capacity sweeps, pipe mode, burst, batch grid) | `scripts/run_cn_rev_grid.py --subset all` (per-cell: `run_cn_rev_cell.py`) | `raw_runs/openloop/*.json`, `processed/openloop_{runs,aggregate}.csv` | t_openloop_workload, t_capacity, t_queue_accounting, t_pipe, t_burst, t_batch_timeout, S7, S8, fig_producer_lateness |
| Detection quality (8 corpora, canonical framework runs + labelled standalone backfills) | `scripts/rebuild_detection_quality.py`, `scripts/run_comnet_bootstrap.py` | `results/comnet/detection_quality/{cells,bootstrap_ci}.csv` | t_detection_quality, S2–S4 |
| Multiseed retraining variance | `scripts/run_comnet_multiseed.py` | `results/comnet/multiseed/` | S5 |
| Cross-dataset ranking (Friedman + Nemenyi) | `scripts/run_comnet_ranking.py` | `results/comnet/ranking/` | t_ranking, fig_cd_ranks, S6 |
| Aggregation, headline claims, exact FPR bounds | `scripts/aggregate_cn_rev.py`, `scripts/derive_cn_rev_claims.py`, `scripts/final_submission/causal_fpr_detail.py` | `processed/headline_claims.json`, `validation/` | (validators) |
| Registry + tables | `scripts/final_submission/build_registry.py`, `scripts/generate_comnet_tables.py`, `generate_comnet_supp_tables.py`, `generate_cn_rev_tables.py`, `generate_comnet_relwork_table.py` | `results/published_results_registry.json` | all `t_*`/`s_*` |

## Supplement-only baseline (labelled non-canonical)

The producer-coupled e2e grid (1,140 cells,
`scripts/run_comnet_e2e_streaming.py` orchestrated by
`scripts/run_comnet_campaign.sh`; artefacts `results/comnet/e2e/`,
aggregates via `scripts/aggregate_comnet_e2e.py`) couples the
producer to the service path. It is reported in the supplement (S9)
as a baseline; the canonical streaming numbers are the open-loop
campaign.

## Earlier-round experiments retained for the supplement

Security-supplementary analyses reused from earlier revision rounds,
with their artefacts and generators shipped:

- zero-day, cross-dataset generalisation, adversarial robustness,
  rare-attack mitigation, calibration, explainability
  (`scripts/run_cns_*.py` → `results/cns/` →
  `scripts/generate_cns_tables.py`; supplement S14);
- domain shift (`results/cn/domain_shift/`, supplement) and
  analytical placement sensitivity
  (`results/cn_final/placement_sensitivity.csv`, supplement S15).

Superseded runners from those rounds (`run_cn_*.py`,
`run_cn_final_*.py`, remaining `run_cns_*.py`, `build_*` one-offs)
are retained under `scripts/` as provenance for the artefacts they
produced; the invalidated artefacts they once wrote
(streaming_stress, multi_budget_streaming, `*-paper-realtime.json`)
are excluded from this repository and the validator fails if they
reappear.

## Framework usage (outside the paper campaigns)

```bash
python3 multi-tester.py -c nsl-kdd.yaml          # classic batch run
python3 multi-tester.py -c mirai.yaml --realtime data/mirai/test-flow.csv
python3 renew.py                                  # regenerate registries
python3 extensibility/add_algorithm.py MyAlgo     # scaffolds
```

Per-dataset YAMLs at the repository root (8 corpora); paper-run
variants under `runs/`. Configuration schema: 4 blocks (`common`,
`feature_extractor`, `model_manager`, `result_reporter`) — see any
dataset YAML.
