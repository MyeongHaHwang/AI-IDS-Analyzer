# Numerical consistency report
- Mirai populations: 9,335 raw = 9,331 eligible + 4 malformed 50-field rows (verified by field-count scan); ablation tables use the eligible population, the historical framework table (Supp. S1) the raw population; both captions state the accounting.
- Table 4 vs Table S1: distinct fitted artefacts (fresh evaluation-harness fits, defaults, n=9,331 vs historical YAML-configured framework runs, n=9,335). Deltas (RF 97.3/96.7, LGBM 99.7/98.9, CB 98.9/97.6) are attributable to hyperparameters + preprocessing + population; captions declare non-identity; no values merged.
- Figure 3: Mirai points artefact-identical (C-C bundle quality + same bundle's full-pipeline latency); MG24 points contrast offline framework quality with streaming-configuration latency, disclosed in caption.
- Ablation rerun with FPR CIs reproduced all prior F1/FPR values bit-identically (max diff 0.0; ci_recomputation/causal_ablation_before.csv).
- Terminal-batch classification verified against per-event records (tb_verify.*): post-end completions -> drain; identities close.
