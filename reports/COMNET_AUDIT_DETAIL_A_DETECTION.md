# Audit A — Result-Integrity Report (IDS paper)

Read-only audit; no CODE/PAPER file modified.
CODE = <REPO>
PAPER = <PAPER>
Working artefacts in this directory: task1_recompute.py, task1_results.json, task2_fpr_fnr.py, task2_fpr_fnr_check.csv, findings_A.json.

---

## Finding 1 — A.15 vs A.18/A.19 macro-F1 mismatch (VERIFIED; definitional, not stale, not fabricated)

Paper numbers (CICIDS2017):

| algo | A.15 F1 (tables/metrics-summary.tex:98-103) | A.18 bootstrap mean (tables/bootstrap_ci.tex:93-98) |
|---|---|---|
| LR  | 61.68 | 69.75 (66.52-72.74) |
| DT  | 61.34 | 73.67 (70.45-76.86) |
| RF  | 63.98 | 76.76 (74.48-78.82) |
| XGB | 64.23 | 77.04 (74.86-78.80) |

Recomputation from raw per-window predictions (CODE/cicids2017-paper-<algo>.csv; truth = column `label`, prediction = `attack_name_labeled`; 23,741 rows; all values percent):

| algo | sklearn macro-F1 (union labels, zero_division=0) | support-masked macro (point) | bootstrap mean B=1000 seed=20260506 | B=2000 |
|---|---|---|---|---|
| LR  | 61.68 | 69.91 | 69.75 | 69.73 |
| DT  | 61.34 | 73.61 | 73.67 | 73.63 |
| RF  | 63.98 | 76.78 | 76.76 | 76.72 |
| XGB | 64.23 | 77.08 | 77.04 | 77.00 |

Both paper numbers reproduce EXACTLY from the same prediction files:

- A.15 equals sklearn f1_score(average="macro") over the UNION of true+predicted labels. Predicted-only classes get F1=0 and dilute the macro. CICIDS2017's union has 17-18 classes of which 2-3 have zero true support because the corpus carries duplicate class-name variants: truth uses `web attack <?> brute force / xss / sql injection` while the models emit short names `brute force / xss / sql injection` (see CODE/cicids2017-paper-xgboost-confusion.csv: rows `brute force`, `sql injection`, `xss` are all-zero). This is exactly what CODE/metrics/f1_score.py computes; the result reporter wrote it into CODE/output-cicids2017.csv (f1_score row: XGB 64.23, LR 61.68, DT 61.34, RF 63.98), and scripts/build_paper_tables.py copies it verbatim into A.15.
- A.18 equals scripts/build_topical_analysis.py::bootstrap_ci (B=1000, seed=20260506; metrics_from_indices masks classes with support>0; load_predictions drops label "unknown"). Seed-exact replication matches all four cells to +-0.02. B=2000 moves means by <=0.04, so resample count is immaterial.

Cheap extension: across all 82 confusion-matrix cells (Task 2 sweep) reported f1_score == sklearn union-macro recomputed from the confusion matrix with delta 0.00 in every cell, and the support-masked variant reproduces A.18 point estimates (cicids2017 NB 52.86 vs 52.82; CB 75.45 vs 75.40; ET 77.05 vs 77.04). 19/82 cells have zero-support union labels; worst dilution on cicids2017 (3 zero-support labels, up to 12.9 pp gap).

Stale-table hypothesis: REJECTED. metrics-summary.tex and bootstrap_ci.tex share mtime 2026-07-05 21:57:00 (same regeneration batch) from raw artefacts dated 2026-05-08/09 (cicids2017-paper-*.csv 05-08 16:57; output-cicids2017.csv 05-09 17:50, last touched by scripts/fill_missing_algos.py which appended cnn/rnn/lstm/svm columns without altering classic-algo columns).

Secondary: fill_missing cells (cnn/rnn/lstm/svm) were evaluated on a smaller test partition (cicids2017-paper-svm.csv = 15,000 rows vs 23,741), i.e. A.15 mixes two evaluation pipelines without saying so.

Verdict: root cause = two different macro-F1 definitions on the same predictions + CICIDS2017 label-vocabulary defect. Authoritative artefact: CODE/cicids2017-paper-<algo>.csv. Neither table is numerically wrong under its own definition; published together without a definition note they are contradictory, and A.15 additionally understates quality due to the data-prep label bug.

---

## Finding 2 — FPR/FNR consistency (contradiction 9): numerically exact, definitionally mixed

Framework definitions (from source):
- CODE/metrics/false_positive_rate.py: FPR = FP/(FP+TN), BINARY benign-vs-attack (true/pred label in ['benign', 0]); multiclass confusions among attack classes ignored.
- CODE/metrics/false_negative_rate.py: FNR = FN/(FN+TP), same binarisation.
- precision/recall/f1_score: sklearn MACRO multiclass. No one-vs-rest multiclass FPR exists anywhere.

Sweep (task2_fpr_fnr_check.csv; 82 dataset x algo cells with both output-<ds>.csv metrics and <ds>-paper-<algo>-confusion.csv):
- reported FPR vs confusion binary FPR: max |delta| = 0.00 (82/82)
- reported FNR vs confusion binary FNR: max |delta| = 0.00
- reported TP/FP/TN/FN vs confusion-derived counts: sum abs diff = 0 in all cells
- reported f1_score / accuracy vs confusion recomputation: max |delta| = 0.00

So reported values are internally consistent with the framework's definitions. The real contradiction is that A.15/A.16 print macro recall beside binary FNR, so FNR != 100 - Rec. Worst 10 cells (gap in percentage points):

| dataset | algo | FNR | macro-Rec | gap |
|---|---|---|---|---|
| cicids2017 | lightgbm | 1.52 | 16.10 | 82.38 |
| unsw-mg24 | cnn | 10.59 | 13.03 | 76.38 |
| cicids2018 | lightgbm | 2.50 | 21.35 | 76.15 |
| nsl-kdd | lightgbm | 18.30 | 13.36 | 68.34 |
| nsl-kdd | naive_bayes | 20.22 | 12.78 | 67.00 |
| unsw-nb15 | naive_bayes | 0.08 | 35.45 | 64.47 |
| ton-iot | logistic_regression | 1.05 | 36.91 | 62.04 |
| ciciot2023 | naive_bayes | 7.82 | 31.15 | 61.03 |
| unsw-nb15 | logistic_regression | 7.65 | 31.73 | 60.62 |
| ton-iot | naive_bayes | 0.07 | 41.14 | 58.79 |

Example: cicids2017 LGBM has FNR 1.52 (binary: misses almost no attack) yet macro recall 16.10 (attribution near-random) and binary FPR 99.33 (flags nearly all benign). Each number is correct under its own definition. Verdict: presentation/definition mixing, not numeric error; captions must state binary vs macro. (A.18/A.19 uses the same binary FPR/FNR, so the two appendix tables agree on those columns, e.g. cicids2017 LR FPR 32.83 in both.)

---

## Finding 3 — Random Forest p99 (contradiction 8): four quantities, two genuine contradictions

Distinct RF p99 values:

| # | value(s) | quantity | source |
|---|---|---|---|
| V1 | 21.96-22.19 ms (6 corpora); 31.138 ms (unsw-mg24); 31.863 ms (cicids2017) | batch=1 inference p99 (n_samples_measured=512) | CODE/results/cn/pipeline_latency/pipeline_latency.csv -> PAPER/cn/tables/table_pipeline_latency.tex:13-55 (CIC-IDS-2017 RF row 37) |
| V2 | 21.841-21.943 ms; cicids2017/2018/ciciot2023 ABSENT | per-window predict p99, data in memory | CODE/results/cns/end_to_end_latency/end-to-end.csv -> PAPER/cn_final/tables/table_end_to_end_latency.tex:12-28 |
| V3 | 21.88-22.40 ms (cicids2017: 22.054/22.086/22.400/21.899), drop_ratio=1.0, achieved 46 wps | streaming service p99 | CODE/results/cn/streaming_stress/streaming_stress.csv -> PAPER/cn/tables/table_streaming_stress.tex (NOT \input in main.tex) |
| V4 | 3598.76 / 3887.17 / 3931.61 ms (cicids2017); 3609.28-3927.43 (ton-iot) | queue-inclusive streaming p99 | CODE/results/cn_final/multi_budget_streaming.csv -> PAPER/cn_final/tables/table_multi_budget_streaming.tex:24-26 |

Textual claims and verdicts:
- 5-experiment-result.tex:16 "Random Forest and ExtraTrees pay ~5-25 ms p99 on the CIC and ToN-IoT corpora": CONTRADICTED by its own cited table (cicids2017 RF p99 = 31.863, outside 5-25); ExtraTrees has NO rows in pipeline_latency.csv (only CB/DT/LGBM/LR/RF/XGB measured) — the ET half of the claim is unmeasured.
- 5-experiment-result.tex:32,128,148,171 and 6-conclusion.tex:11 "~22 ms per-window p99 ... on the CIC and ToN-IoT corpora": true for ToN-IoT (22.051) and CIC-IDS-2018 (22.101), FALSE for CIC-IDS-2017 under the cited tab:cn_pipeline_latency (31.863; the 21.5/21.9 figures are p50/p95). Lines 128/148 explicitly cite that table.
- Abstract: no numeric 22 ms claim (only qualitative "cannot meet a 1 ms budget"). Not a contradiction.
- V4 (3.6-3.9 s) is a different quantity (queueing included); the text's "queue grows unbounded" is consistent, but "streaming p99 rises to hundreds of milliseconds" (about GBMs, line 32) sits next to an RF value of ~3,900 ms that is never quoted.
- Bonus: table caption + text (line 12) say "1024 individually predicted windows"; the CSV records n_samples_measured = 512.

Authoritative: the four raw CSVs. Invalidated: prose at 5-experiment-result.tex:16 (range + ET), the "~22 ms p99 (CIC)" statements where tab:cn_pipeline_latency is the citation, and the 1024-vs-512 caption.

---

## Finding 4 — Five offered rates (contradiction 4): 10,000 w/s never measured; included table has only 3 rates

Claim (5-experiment-result.tex:30): "stress every (dataset, detector) cell ... at five offered rates (500, 1,000, 2,000, 5,000, 10,000 windows/s)", immediately followed by \input{cn_final/tables/table_multi_budget_streaming.tex} (line 34).

Measured reality:
- CODE/results/cn/streaming_stress/streaming_stress.csv (2026-05-11): {cicids2017, ton-iot, unsw-mg24} x {LR,DT,RF,XGB,LGBM,CB} x rates {500,1000,2000,5000} = 72 rows. Zero rows at 10,000 w/s. Its table (cn/tables/table_streaming_stress.tex) is not included anywhere in the paper.
- CODE/results/cn_final/multi_budget_streaming.csv (2026-05-12): {cicids2017, ton-iot} x same 6 models x rates {500, 2000, 5000} = 36 rows. No 1,000, no 10,000. This is the source of the only streaming table in the paper.

Missing-cell quantification:
- vs the five-rate claim on the included table's own scope (2 x 6 x 5 = 60): 36 present, 24 missing (40%) — every 1,000 and 10,000 cell.
- vs the literal "every (dataset, detector) cell" (8 datasets x 14 detectors x 5 rates = 560): 524 missing (93.6%); pooling both CSVs still leaves 476 missing (85%).
- Internal contradiction: line 32 of the same section says "up to 5,000 wps in our sweep".

Authoritative: the two CSVs. Invalidated: sections/5-experiment-result.tex:30.

---

## Finding 5 — Unit/scale mixing

No table mixes scales within one column set, but the same metric names appear on two scales across table families, and three macro-F1 conventions coexist:
- Percent (0-100): tables/metrics-summary.tex, tables/bootstrap_ci.tex, tables/worst_class.tex, tables/algorithm_ranking.tex, tables/anomaly_transformer.tex; CODE/output-<ds>.csv and <ds>-paper-diagnostics.json.
- Fraction [0,1]: cn/tables/table_domain_shift.tex (macro-F1 0.688/0.445...), cn/tables/table_scale_sensitivity.tex (0.573...), cn_final/tables/table_rare_attack_mitigation.tex (F1 0.173), table_zero_day_detection.tex (BinF1 0.791), table_cross_dataset_generalization.tex (BinF1 0.645), table_adversarial_robustness.tex (recall 0.989).
- Raw results CSVs store fractions (drop_ratio_at_1.0ms = 0.0010) that table_multi_budget_streaming.tex prints as unit-less integer "percent" (0/1/16/100) with no % in the header.
- Net effect: CICIDS2017 RF "macro-F1" is published as 63.98 (A.15, %, union macro), 76.76 (A.18, %, support-masked), and 0.573-0.674 (scale-sensitivity table, fraction, CnS pipeline at various caps).

---

## Verdict table

| Contradiction | Verdict | Authoritative artefact | Invalidated |
|---|---|---|---|
| A.15 vs A.18/A.19 | Both reproduce exactly from same predictions; mismatch = macro-definition difference + CICIDS2017 label-vocabulary defect; not stale | CODE/<ds>-paper-<algo>.csv | joint publication of A.15+A.18 without definition note; CICIDS2017 label prep |
| FPR/FNR (9) | Numerically exact (82/82, delta 0.00); binary-vs-macro column mixing | confusion CSVs + CODE/metrics/*.py | captions of A.15/A.16 and A.18/A.19 |
| RF p99 (8) | CSVs consistent; prose "5-25 ms"/"~22 ms p99" contradicts cited table's 31.863 ms (cicids2017), 31.138 (unsw-mg24); ET claim unmeasured; 1024-vs-512 caption | CODE/results/cn/pipeline_latency/pipeline_latency.csv (+3 CSVs) | 5-experiment-result.tex:16,128,148,171; 6-conclusion.tex:11; pipeline-latency caption |
| Five rates (4) | 10,000 w/s measured nowhere; included table has 3 rates x 2 datasets; 24/60 cells missing vs claim (524/560 literal) | streaming_stress.csv + multi_budget_streaming.csv | 5-experiment-result.tex:30 |
| Unit mixing (5) | Percent vs fraction for same metric names across families; 3 macro-F1 conventions | raw results CSVs | cross-table presentation; multi-budget drop columns lack % unit |
