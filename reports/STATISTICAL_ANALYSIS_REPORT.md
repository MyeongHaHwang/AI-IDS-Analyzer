# Statistical Analysis Report (Phase F)

Date: 2026-08-14. All artefacts under `results/comnet/`.

## 1. Detection-quality uncertainty (bootstrap)

`scripts/run_comnet_bootstrap.py` → `detection_quality/bootstrap_ci.csv`
(104 cells). Protocol: 2,000 row-level percentile-bootstrap resamples,
seed 20260813, computed from the SAME per-window prediction artefacts
as the point estimates; support-masked macro-F1 and binary
F1/FPR/FNR intervals. Grouping caveat recorded per cell: no usable
session/capture grouping metadata exists for the shipped test
partitions, so rows are resampled i.i.d. and intervals are labelled
optimistic under temporal correlation (stated in the paper §4 and in
each table caption). Representative widths: mirai XGB macro-F1 98.77
[98.16, 99.28]; cicids2017 LR 69.91 [66.50, 72.50].

## 2. Retraining variance (five seeds, fixed data)

`scripts/run_comnet_multiseed.py` → `multiseed/multiseed_summary.csv`.
Five deterministic seeds (42–46), training data fixed — explicitly
distinct from bootstrap resampling of training rows (which changes the
sample); the report and table say so. Deterministic learners (LR, XGB,
LGBM at these settings) show exactly 0 std; stochastic learners are
small: mirai RF ±0.59 macro-F1, CB ±0.07, DT ±0.15; nsl-kdd CB ±1.05,
DT ±0.68. Scope: mirai + NSL-KDD × six deployment models. UNSW-MG24
per-seed retraining of the streaming bundles was excluded (hours of
650k-window RF/CatBoost refits for a supplementary table); the
five-seed requirement is met on the two offline corpora and the
exclusion is documented here and in the supplement.

## 3. Cross-dataset ranking (eligibility-controlled)

`scripts/run_comnet_ranking.py` → `ranking/ranking.json`,
`nemenyi_full.csv`. Eligibility: identical implementation, canonical
framework path, present on all 8 datasets → 8 eligible models
(LR, DT, NB, RF, XGB, LGBM, CB, MLP). Excluded with reasons:
CNN/RNN/LSTM (standalone capped backfill), svm_rbf/linear_svc (neither
covers all datasets canonically), extratrees (unsw-nb15 cell is
backfill), anomaly_transformer_modified (extension case study).
Friedman χ²=44.0, p=2.1e-7; average ranks XGB 1.75, RF 1.88, DT 3.50,
CB 4.12, LGBM 5.00, LR 5.12, NB 6.62, MLP 8.00. Nemenyi CD₀.₀₅=3.71
(wide at n=8 datasets): only NB and MLP separate from the best; the
paper reports the compact top group and defers the full pairwise
matrix (28 pairs) to the supplement. No claim of LightGBM top-group
consistency (mean rank 5.0; macro-F1 6.6–15.2 on four corpora).

## 4. Equal-budget hyperparameter search

`scripts/run_comnet_tuning.py` → `tuning/tuning_log.csv` (84 records:
72 config evaluations + 12 test refits). Budget: 6 configurations per
model family (1 default + 5 fixed alternatives), selection on
validation macro-F1 over a 20% split of the training partition (split
seed 20260813), test touched once per (dataset, model) after
selection. Every tested configuration and its validation score is
recorded. Notable: tuning lifts mirai DT 91.9→97.3 (depth-limited
config) and mirai LGBM 99.0→99.2; nsl-kdd remains dominated by its 17
zero-shot test classes for every configuration (macro-F1 ≤19.9).

## 5. Latency/throughput uncertainty

Across-run mean ± 95% CI (t-approximation, n=5 repeats) reported for
every streaming metric in `e2e_aggregate.csv` (columns `*_ci95`);
within-run percentiles (p50/p95/p99/p99.9 over ≥10⁴ events) are
aggregated as mean-of-percentile ± CI and never mixed with the
across-run level (paper §4.3). No claim that relative model ordering
is invariant to hardware or parallelism is made anywhere; the
discussion states the single-worker scope explicitly.

## 6. Files

- detection_quality/bootstrap_ci.csv (104 rows)
- multiseed/multiseed{,_summary}.csv (60 runs / 12 summaries)
- ranking/ranking.json + ranks.csv + nemenyi_full.csv
- tuning/tuning_log.csv (84 records)
- e2e_aggregate.csv (246 cells with CI columns)
