# FINAL EXPERIMENT REPORT — Computer Networks revision 2

Date: 2026-08-15. Campaign window: 2026-08-14 10:20 → 2026-08-15 00:50 KST.

## 1. Executive summary

All P0 and P1 experiments completed. The revision (a) rebuilt Mirai
windows causally and showed by ablation that the legacy phantom-window
defect inflates benign FPR by up to 28.8 pp under causal serving and is
fully repaired by causal retraining; (b) replaced the coupled
in-process load generator with a model-independent open-loop scheduler
in a separate pinned process, which eliminated the earlier
non-monotonic capacity artefacts; (c) introduced exact per-event queue
accounting whose identities close in all 1,626 runs; (d) showed that
timeout-aware micro-batching makes every ensemble — including Random
Forest — sustain up to 5,000 w/s within 100 ms budgets; and (e)
regenerated every manuscript number from validated files with
automated claim checks. Validation: 10/10 checks PASS
(validation/VALIDATION_REPORT.md), consistency 12/12, stale-scan 0.

## 2. Experiments completed

| ID | Description | Cells/runs | Raw outputs |
|---|---|---|---|
| P0-1 | Causal builder v2 + 11 invariant tests + L-L/L-C/C-C/C-L ablation (6 models, seed 42, time-block bootstrap 2,000×) | 24 model-evals | raw_runs/causal_ablation/, processed/causal_ablation.csv, causal_window_audit.json |
| P0-2/3 | Open-loop grid: rates {500,1k,2k,5k,10k} × caps {128,1024,8192} × 6 models × 2 corpora × 5 reps (900) + full-pipeline 3 traces × 6 × 5 (90) + burst 2×6×5 (60) + dual-trigger batching 4 models × 3 rates × 4B × 4T × 3 reps (576) | 1,626 runs | raw_runs/openloop/, processed/openloop_{runs,aggregate}.csv |
| P0-4 | Automated claim derivation + manuscript checks | — | processed/headline_claims.json, validation/claims_check.md |
| P1 | Block/capture bootstrap; MG24 provenance audit; sanitized artifact; presentation fixes | — | processed/mg24_provenance.*, artifacts/ (24 files), MANIFEST.json |

## 3. Experiments not completed / deviations

- latexmk unavailable on host → tectonic used (0 errors, 0 undefined refs).
- UNSW-MG24 open-loop cells use its v1-extracted windows with their
  v1-trained bundles (train/serve internally consistent); v2 re-extraction
  + retraining of the 650k-window corpus was out of time budget. Mirai
  uses v2 + C-C bundles throughout. Documented in §4 of the paper.
- Capture-group bootstrap for MG24 quality is inherited from revision 1
  artifacts; the new block bootstrap applies to the Mirai ablation.

## 4. Causal-window audit
See processed/causal_window_audit.json: legacy 40,893/9,331 windows
(88.5%/82.1% phantom); causal 11,468/4,870 (0 phantom); causal test
47.8% smaller with inverted priors; causal train/test exact-dup 84.6%
(time-nested capture → Mirai stays diagnostic).

## 5. Open-loop scheduler validation
Producer deviation ≤0.010% (max) from target; lateness p50 ~0.1 µs
replay / 16–24 ms full-pipeline (Mirai, honestly reported); severely
late ≤0.001%; schedule hashes identical across models in all 15
groups; 0 producer-limited cells.

## 6. Queue-accounting validation
attempted = admitted+dropped and admitted = completed_by_end +
in_service_at_end + residual_at_end hold exactly in 1,626/1,626 runs;
drain completions reported separately (never merged). Deadline misses
reported among admitted AND among offered.

## 7. Detection results (causal ablation, binary view)
L-L: F1 91.7–99.7, FPR ≤0.15%. L-C: FPR LR 28.83%, DT 23.25%, RF
5.92%, XGB/LGBM 1.75%, CB 5.92%. C-C: F1 98.41–98.79, FPR ≤1.08%,
families indistinguishable within block-bootstrap CIs (11 blocks).
C-L diagnostic in supplement (LR 15.9, DT 42.7 — phantom rows are OOD
for causal models, as expected).

## 8. Streaming results (open-loop)
Unbatched sustainable rates (completion ≥99%, cap 1,024): DT 10,000;
LR 5,000; CB 2,000; XGB 2,000 (Mirai)/1,000 (MG24); LGBM 1,000;
RF <500 w/s on both corpora (service ≈103 w/s constant; completion
falls as 1/rate — fully monotone). Queue capacity trades admission
drops for lateness+backlog (RF@2k: 94.4% drops @128 vs 53.9% @8,192
with p99 9.4 s). Full pipeline: Mirai ingest lateness p99 89–111 ms
dominates e2e even for models that complete 100%; MG24 low-rate traces
lateness p99 ≤3.1 ms. Burst (mean 2k, peak 5k): LR/DT/CB ≥99.2%;
XGB/LGBM 64–85%; RF 4.9%.

## 9. Batching results (dual trigger)
With T_max=1–10 ms, all four heavy models reach ≥99.7% completion at
500–5,000 w/s: RF p99 20.1–31.5 ms (eff. batch 6–77), XGB/LGBM/CB p99
1.8–8.3 ms. Partial batches dominate at low rates (up to 100%) —
the timeout trigger, not batch size, delivers the benefit. Full grid:
tables_generated/s_batch_full.tex.

## 10. Statistical results
Time-block bootstrap (Mirai, 1-s blocks, n=11, 2,000 resamples) for
ablation CIs; across-run 95% CIs for all streaming metrics; Friedman
χ²=44.0 p=2.1e-7 with Nemenyi CD 3.71 retained (assumptions and
limits stated; compact CD figure).

## 11. Negative / unexpected findings
- Revision-1 non-monotonic service ratios were measurement artefacts
  of producer/inference coupling (absent under open-loop).
- Revision-1 "18–28 F1-point loss" conflated the v1 slicing defect and
  served-window selection bias; superseded by the FPR-inflation result.
- RF completion variance widens at cap 8,192 (13.3–20.9% vs stable
  20.3–21.0% at smaller caps); recorded load does not explain it;
  reported as measured, mechanism unresolved.
- mp.Queue feeder deadlock at deep queues (residual > pipe buffer)
  found and fixed (cancel_join_thread + terminal drain); 1 cell
  affected and re-run.
- Legacy batch builder can emit EMPTY windows via its end_idx=-1
  sentinel (beyond the known phantom classes) — found by invariant
  test T2/T6.

## 12. Limitations
Two trace corpora; Mirai within-trace (nested time ranges, 84.6%
causal dup); MG24 label granularity heuristic 8–28% background in
attack captures and 79.9% cross-role feature duplicates; single host,
single worker; shared workstation (load recorded per cell); MG24
v1-window consistency choice (above); no SDN/NFV/P4 hardware;
framework core not releasable.

## 13. Output files
- results/cn_revision/{AUDIT_REPORT.md, MANIFEST.json,
  FINAL_EXPERIMENT_REPORT.md}
- processed/: causal_ablation.csv, causal_window_audit.json,
  openloop_runs.csv (1,626), openloop_aggregate.csv (396 cells),
  headline_claims.json, mg24_provenance.{json,md}
- validation/: VALIDATION_REPORT.md, causal_window_tests.json,
  schedule_hash_check.json, claims_check.md
- raw_runs/: causal_ablation/ (24), openloop/ (1,626 JSON),
  openloop_events/ (34 NPZ), causal_windows_{training,test}_v2.npz
- artifacts/ (24-file sanitized validation artifact)
- paper/: main_computer_networks_revised.pdf (33 pp; prior PDF kept at
  main_pre_rev2.pdf), supplementary.pdf (20 pp),
  REVISION_CHANGELOG.md, RESULT_TRACEABILITY.md

## 14. Reproduction commands
```
python3 tests/test_causal_windows.py
python3 scripts/run_cn_rev_causal_ablation.py
python3 scripts/run_cn_rev_grid.py --subset all   # resumable
python3 scripts/run_cn_rev_grid.py --subset burst
python3 scripts/aggregate_cn_rev.py
python3 scripts/derive_cn_rev_claims.py
python3 scripts/generate_cn_rev_tables.py
python3 scripts/validate_cn_rev.py
tectonic paper/main.tex && tectonic paper/supplementary.tex
```

## 15. Readiness estimate for Computer Networks
The two P0 methodological objections a systems reviewer would raise
against revision 1 (model-dependent workload; inexact accounting) are
now closed with per-run machine-checked evidence, and the paper's
strongest finding (causal-construction bias, repairable by retraining)
is novel and defensible. Remaining accept-risks: two-corpus scope,
single-host absolute numbers, no source release. Estimated acceptance
probability after one major-revision round: 30–45% (up from 25–40%),
conditional on author approval of the corrected narrative.
