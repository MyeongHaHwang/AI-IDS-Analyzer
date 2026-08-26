# CN Revision-2 Audit Report

Date: 2026-08-14. Baseline manuscript: paper/main.tex → main.pdf
(30 pp, compiled clean; page count and environment recorded in
environment/host_env.json). Prior-round audits remain in
code/reports/ (COMNET_P0_RESULT_AUDIT.md etc.); this audit covers the
defects this second revision round must fix in the FIRST round's own
implementation and manuscript.

## Code locations (verified)

| Concern | Location |
|---|---|
| Legacy batch window builder | helpers/network_data/network_window_manager.py + definitions/flow.py (Flow.get_window) |
| Causal streaming builder | src/streaming/pipeline.py::StreamingWindowManager |
| Mirai feature generation | src/streaming/pipeline.py::FlowFeatureEncoder over features/flow/* (41 features per load_flow_dataset) |
| UNSW-MG24 feature generation | src/streaming/train.py::extract_windows_from_pcap (44 features) |
| Producer/worker scheduling | src/streaming/pipeline.py::run_cell (threads, shared process) |
| Tail-drop queue | src/streaming/pipeline.py::BoundedQueue |
| Micro-batching | run_cell worker_loop (size-only trigger, flush at stop) |
| Metrics | src/evaluation/metric_views.py |

## Inconsistencies found (to be fixed by this round)

### A1. Trace-mode offered load is model-dependent (P0-2 target)
`run_cell` trace mode paces arrivals with `sched = t_start + (ts-t0)/accel`
computed inline in the SAME process/threads as inference; the producer
pulls the next window only after finishing the previous iteration, and
GIL contention with the inference worker throttles the producer. Direct
evidence in first-round artefacts (e2e_aggregate.csv, trace accel=1):
offered_rate_achieved 489–491 w/s for LR/DT/XGB/LGBM/CB but 315 w/s
for RF — the workload was NOT exogenous; slower models received fewer
arrivals. First-round trace-mode cross-model comparisons are therefore
confounded and are demoted to diagnostics; rate-mode cells (windows
pre-extracted, pacing loop still shares the process but sleeps
dominantly) show ≤0.5% deviation from target at ≤2k w/s but are also
in-process. Fix: precomputed exogenous schedules + producer in a
separate pinned process + admission-time tail-drop (P0-2), schedule
hash identical across models.

### A2. No per-event state machine / accounting identities (P0-3)
BoundedQueue counts drops/enqueued and the recorder logs events, but
there is no unique event-ID lifecycle, no in-service-at-end category,
no closure assertion, and drain completions (2 s grace in run_cell) are
merged into `served` rather than reported separately. The first-round
"service_ratio" therefore mixes completed-by-end with
completed-during-drain (small at low rates; material under overload).
Fix: full state machine {scheduled, enqueue_attempted, admitted,
dropped, dequeued, inference_started, completed_by_end,
completed_during_drain, residual_after_drain, in_service_at_end} with
exact-closure assertions.

### A3. Non-monotonic service ratios not explained (P0-3)
First-round rate sweep shows e.g. mirai LR service 100% @2k, 72–100%
@5k, 60–91% @10k with overlapping CIs across repeats, and DT 10k >
5k in some repeats. Candidate causes (to be tested with the new
scheduler): producer self-throttling under GIL (A1), warmup-window
interaction with queue ramp, duration differences (10 s at both but
different arrival counts), background load. Must be diagnosed, not
smoothed.

### A4. Mirai quality comparison lacks causal retraining (P0-1)
First round evaluated legacy-trained models on causal streams (L-C)
and correctly identified the phantom-window skew, but did NOT retrain
on causal windows (C-C). data/mirai/training.pcap + training.label ARE
available, so C-C is feasible and must become the primary Mirai
streaming-quality protocol; L-C becomes the train/serve-mismatch
ablation. Note the known corpus caveats stand: test time-range nested
in training range, high duplicate rate — quantified per protocol in
the ablation table; Mirai stays a diagnostic case study, with
capture-grouped UNSW-MG24 as the cleaner corpus.

### A5. Batching has no timeout trigger (P1-1)
worker_loop flushes only when B accumulates (or at stop). Real systems
use dual triggers (size OR timeout). First-round batching latencies at
low rates are therefore worst-case accumulation, and partial-batch
behaviour was unmeasured. Fix: dual-trigger (B or T_max ∈ {1,5,10,50}
ms), effective-batch-size distribution, partial-batch accounting.

### A6. IID row bootstrap on overlapping sliding windows (P1-2)
First-round bootstrap resamples windows i.i.d. despite 1 s windows
sliding at 100 ms (10× overlap) — intervals optimistic (was disclosed
in captions, but a block bootstrap is required). Fix: time-block
bootstrap (block = 1 s of trace time, ≥2,000 resamples) for Mirai;
capture-group resampling for UNSW-MG24.

### A7. Manuscript claims typed from inspection, not derived (P0-4)
"lose 18–28 binary-F1 points", "undeployable unbatched at every
measured rate" (RF serves 100% on the 12 w/s benign MG24 trace —
claim as written is falsified by our own Table 3; the intended scope
was controlled rates ≥500 w/s), "caps at ≈2.5k windows/s" — all must
be derived by script from validated files and re-checked; bounded
phrasing required.

### A8. Presentation
- hyperref had visible link boxes (fixed → hidelinks; verify in PDF).
- Table 8 (detection quality, scriptsize, 48 rows) borderline at
  normal zoom → restructure (six-model deployment subset only per
  corpus group, or split).
- Sub-ms values printed as "0.2 ms" → µs or added precision.
- Ranking presented as a table; a compact CD-style figure preferred.

### A9. UNSW-MG24 capture-label granularity (P1)
Windows in attack captures are labelled by capture identity; benign
background inside attack captures is mislabelled by construction.
First round disclosed this in prose; this round must quantify it
(flow-level heuristic sample: e.g. share of windows in attack captures
whose 5-tuples involve non-attack services/hosts) and produce the
provenance table (§11).

## Baseline state snapshot

- Git: unavailable on host (no VCS); source checksums recorded in
  MANIFEST.json per artefact.
- Python 3.12.3 (project venv); packages in environment/host_env.json;
  i9-10850K 10C/20T, 31 GiB, Linux 6.17.0-29-generic.
- Manuscript: 30 pages main + 17 pages supplement, compiles clean
  under tectonic (latexmk/pdflatex unavailable on host — documented
  deviation from the requested workflow).
- First-round result base: results/comnet/ (1,140-run grid,
  detection_quality, bootstrap, ranking, tuning) — retained; this
  round ADDS results/cn_revision/ and supersedes the trace-mode
  cross-model comparisons and the batching table.
