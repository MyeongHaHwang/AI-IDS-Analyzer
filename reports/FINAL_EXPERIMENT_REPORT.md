# Final Experiment Report — Computer Networks revision campaign

Date: 2026-08-14. Campaign window: 2026-08-13 22:11 → 2026-08-14 09:11 KST.

## 1. What was executed

| Campaign stage | Scale | Artefacts |
|---|---|---|
| Model bundles | 2 corpora × 6 models (seed 42; fitted scalers serialised) | runs/comnet_models/ (12 + meta) |
| Window extraction (capture-grouped UNSW-MG24 + mirai) | 17 cached extractions, up to 1.25M windows/capture | results/comnet/extracted/ |
| Measured end-to-end streaming grid | 1,140 instrumented runs = (2 traces × 6 models) × {5 offered rates, 3 queue capacities, 3 trace accelerations (+2 extra mg24 traces), ON/OFF burst, 15 micro-batch cells} × 5 repeats (3 for micro-batch) | results/comnet/e2e/ (per-run JSON + env), events/ (12 per-event NPZ) |
| Parser benchmark | 4 modes × 4 traces × cold/warm × 10 repeats (clean rerun post-grid; mid-load run kept as parser_bench_midload.csv) | results/comnet/parser_bench.csv |
| Detection-quality recomputation | 110 cells, 2 metric views | detection_quality/cells.csv |
| Bootstrap CIs | 104 cells × 2,000 resamples | detection_quality/bootstrap_ci.csv |
| Multi-seed retraining variance | 2 corpora × 6 models × 5 seeds | multiseed/ |
| Eligibility-controlled ranking | 8 models × 8 datasets | ranking/ |
| Equal-budget tuning | 6 configs × 6 models × 2 corpora | tuning/tuning_log.csv |
| Streaming detection quality | 6 models on served Mirai windows | streaming_detection_quality.json |

Quality control during the campaign: 7 cells discarded and re-run for
load contamination (loadavg > 5, recorded per cell), 1 transient cell
failure re-run, 2 CatBoost event cells re-run after fixing the (n,1)
prediction-shape defect (pre-fix CatBoost alert counts/event labels
invalid; latency/drop measurements unaffected). Zero unresolved
failures; final grid has 1,140/1,140 valid cells.

## 2. Main verified findings

1. **Connected-pipeline capacity ≪ component capacity.** Boosted
   ensembles that sustain 1–2k windows/s in window-replay drop 36–40%
   of windows at 490 w/s in the live chain (decode+window+features
   share the process); the causal ingest chain caps at ≈2.5k w/s per
   core (accelerated replay). RF: 29% service at 490 w/s, p50 11 s.
2. **Queue capacity trades drops for lateness.** DT @10k w/s: cap 128
   → 21.8% drops, 0% misses@100ms; cap 8,192 → ≈0% drops, 19.8%
   misses, 2,400-window backlog. Reported as separate quantities.
3. **Burstiness dominates mean rate.** ON/OFF at mean 2k w/s (peaks
   5k) drives every model far below its constant-2k behaviour (LR/DT
   53–61% service; boosted trees 19–24%).
4. **Micro-batching is family-specific.** At 5k w/s: CatBoost 100%
   service from B≥32 (p99 16 ms), LightGBM B≥128 (123 ms), XGBoost
   B=512 (118 ms), RF never (≤28%).
5. **Quality/sustainability inversion under causal streaming.** On
   served Mirai windows: LGBM 99.5 / XGB 98.9 / CB 97.9 binary-F1
   (FPR ≤1.2%) vs DT 71.4 / LR 81.4 (FPR 15–16%) — a train/serve skew
   traced to non-causal phantom windows (82–89% of the batch-built
   CSVs) that a causal pipeline cannot produce.
6. **Offline ranking ≠ deployability.** RF ranks 1.88/8 offline yet is
   undeployable unbatched at every measured rate; LightGBM is among
   the best on 2 corpora and collapses (macro-F1 6.6–15.2) on 4.

## 3. Corrections to previously reported results

See COMNET_P0_RESULT_AUDIT.md (11 contradictions resolved; invalidated
artefact list) and REVISION_CHANGELOG.md (deleted/revised claims).
Headline invalidations: legacy realtime JSONs (3-model combined
latency), legacy streaming stress/multi-budget "drops" (budget misses),
old Figure 14, "five offered rates" claim, "~22 ms RF p99 on CIC"
claims, single "SVM" identity, negative RSS as memory consumption.

## 4. Data-quality discoveries made during the campaign

- Mirai CSVs: 82.1%/88.5% (test/train) non-causal phantom windows;
  test nested in train time-range with 91.8% exact duplicates.
- 4 malformed 50-field rows in mirai test CSV (loader now drops+logs).
- CIC-IDS-2017 mojibake label vocabulary (645 test rows, structural
  zero recall); prepared-split class-prior distortion (TV ≤0.74).
- Shipped mirai "pcap" files are pcapng loopback re-emissions.

## 5. Residual limitations

- Streaming scope: 2 traces × 6 models; no raw traces exist on disk
  for the other six corpora.
- Trace-mode cells bounded by trace length (~4.9k windows per replay
  for Mirai; ≥10⁴ events guaranteed only in rate mode).
- Shared-host environment (load recorded per cell; CIs over repeats).
- Placement analysis remains analytical; no SDN/NFV/P4 hardware.
- CNN/RNN/LSTM remain untuned capped supplementary cells; UNSW-MG24
  multiseed excluded (documented).
- No git on host → null revision ids in artefacts.
