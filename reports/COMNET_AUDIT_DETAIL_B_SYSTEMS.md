# Audit B — Systems-Measurement Integrity Report

CODE = <REPO>
PAPER = <PAPER>

## Task 1 — PCAP throughput reconciliation (contradiction 2)

| Artefact | What was measured | ns/packet | pkt/s |
|---|---|---|---|
| results/cn_final/pcap_decode_validation.csv dpkt/scan | dpkt.pcapng.Reader envelope iterate | 2,501.8 / 2,832.2 | 399,717 / 353,083 |
| same, dpkt/parse_l4 | dpkt full Eth->IP->L4 parse | 10,517.9 / 11,159.2 | 95,076 / 89,612 |
| same, scapy/parse_l4 | scapy PcapReader + field touch | 149,774.5 / 160,864.0 | 6,677 / 6,216 |
| results/cn/pipeline_latency/pipeline_latency.csv (mirai) | scapy PcapNgReader plain iterate, pcap_backend=scapy_pcapng | 19,767.9 | 50,587 |
| results/cns/end_to_end_latency/end-to-end.csv (mirai) | same fallback path (no backend column) | 18,955-20,262 | 49,353-52,755 |
| PAPER Table 2 (cn_final/tables/table_pcap_decode_validation.tex) | copies validation CSV | exact match | exact match |
| PAPER Table 3 (cn/tables/table_pipeline_latency.tex) | PCAP col, Mirai=19768, no backend named | 19,768 | - |
| PAPER Table A.25 (cn_final/tables/table_end_to_end_latency.tex) | PCAP pps, no backend named | - | 49,352-52,755 |

dpkt-on-pcapng: data/mirai/{test,training}.pcap are pcapng (confirmed with `file`).
- scripts/run_cn_final_pcap_validation.py lines 53-61 (_open_pcap_reader) catches the dpkt.pcap.Reader failure and falls back to dpkt.pcapng.Reader -> Table 2's "dpkt" labels are legitimate dpkt measurements.
- src/network_pipeline/latency_profiler.py::_decode_pcap (28-66) silently falls back to scapy PcapNgReader (plain iterate, no L4 parse; max_packets=50000 cap not binding) and honestly records backend=scapy_pcapng. Same in src/evaluation/end_to_end_latency.py::_decode_pcap (25-64), whose docstring line 4 still says "PCAP packet decode (dpkt)" — stale/wrong for the shipped captures.
- Table 3's .tex carries no backend label; the mislabeling is in the PROSE.

Contradictions, quantified:
1. sections/5-experiment-result.tex:14 claims Table 3's PCAP column is "the framework's frame-buffer scan cost" (i.e. the dpkt scan, ~2.5 us/pkt, ~400k pkt/s). Artefact: scapy_pcapng iterate at 19.77 us/pkt (50,587 pkt/s) — 7.0-7.9x slower and a different library. Central contradiction.
2. Table 2 scapy row (149.8-160.9 us/pkt) vs Table 3 PCAP col (19.8 us/pkt): both scapy, 7.6-8.1x apart (full field-touch dissection vs plain iterate); neither table names the profiler backend, so the two scapy numbers cannot be reconciled by a reader.
3. sections/5-experiment-result.tex:234 is CORRECT ("scapy PCAPNG reader ... ~52,000 packets/sec"), consistent with Tables 3 and A.25 — and directly contradicts line 14 about the same measurement.
4. Line 14 rounding favors the best pcap only ("~2.5 us / ~400k" hides 2.83 us / 353k on training.pcap); "~10.5 us/~95k" and "~155 us/~6.5k" are fair.

Authoritative: pcap_decode_validation.csv for parser costs; pipeline_latency.csv (pcap_backend col) + end-to-end.csv for what Tables 3/A.25 show. Invalidated: 5-experiment-result.tex:14 "scan cost" sentence; end_to_end_latency.py:4 docstring.

## Task 2 — Negative RSS deltas (contradiction 10)

Scan of all *framework-diagnostics.json (CODE root + runs/): exactly two negatives:
- CODE/ton-iot-paper-framework-diagnostics.json records[3] model_inference rss_delta_mb = -124.75
- CODE/unsw-mg24-paper-framework-diagnostics.json records[3] model_inference rss_delta_mb = -9.09

runs/ copies have no negatives but come from a later 3-algorithm realtime rerun (ton-iot inference 34.66 s vs table's 2234.21 s). scripts/build_paper_tables.py:79-80 prefers the CODE-root JSONs, so the paper table's values (incl. both negatives) come from the root files even though the generated comment says "Source: runs/...".

Mechanism (modules/framework_diagnostics.py:47-72): rss_delta_mb = end_rss - start_rss of the WHOLE PROCESS across the stage. During inference, memory allocated in training (+1,565.9 MB ton-iot, +1,768.9 MB unsw-mg24) is freed/returned to the OS, so process RSS shrinks -> negative delta. It is process-RSS drift, not stage memory consumption.

Paper: tables/diagnostics.tex prints -124.8 and -9.1 under "dRSS infer (MB)" (caption: "RSS memory delta per pipeline stage" — literally true); sections/5-experiment-result.tex:190 claims the record "lets us attribute observed costs to specific stages" — invalid for the RSS column, since a negative cost cannot be a stage's memory cost. Severity: medium (misleading semantics, not fabrication).

## Task 3 — "Full streaming pipeline" overclaims (contradiction 11)

Actual coverage:
- Realtime replay (<ds>-paper-realtime.json, all 8 datasets, root+runs): per_algorithm_accuracy keys = {logistic_regression, decision_tree, naive_bayes} everywhere; runs/mirai.log confirms only those 3 were trained in the producing run.
- results/cn/streaming_stress/streaming_stress.csv: 6 models (LR,DT,RF,XGB,LGBM,CB) x 3 datasets (cicids2017, ton-iot, unsw-mg24), 72 rows.
- results/cn_final/multi_budget_streaming.csv: 6 models x 2 datasets (cicids2017, ton-iot).
- results/cn/pipeline_latency.csv: 6 models x 8 datasets.
- runs/*-paper.yaml toggles: mirai, unsw-mg24 = all 13 true; nsl-kdd = svm false; ton-iot/cicids2017/cicids2018/ciciot2023 = lstm,rnn,cnn,svm false; unsw-nb15 = also extratrees false.

Overclaims (file:line -> actual):
1. sections/1-introduction.tex:23 "streaming-replay path exercises every detector row-by-row at increasing offered rates" -> rate sweep = 6 detectors on 3 (stress) / 2 (multi-budget) datasets; row-by-row replay = 3 detectors.
2. sections/5-experiment-result.tex:12 Table 3 "for every evaluated (dataset, detector) cell" -> 6 of 13-14 detectors (48 cells).
3. sections/5-experiment-result.tex:30 "stress every (dataset, detector) cell ... at five offered rates" -> 3x6 (stress), 2x6 (cited multi-budget table).
4. sections/6-conclusion.tex:8 "per-stage pipeline latency ... on every (dataset, detector) cell" -> 6x8.
5. sections/5-experiment-result.tex:8, :100 and sections/4-implementation.tex:12 caption: "four small corpora ... full per-window streaming pipeline [for all 13 algorithms]" -> true only for Mirai, UNSW-MG24; ToN-IoT ran 9 (4 backfilled), NSL-KDD ran 12 (svm backfilled).
6. sections/a-further.tex:3 "small corpora exercise all 14 detectors (incl. RBF SVM)" (false for ToN-IoT/NSL-KDD) AND "larger corpora drop the recurrent/convolutional networks" — contradicted by Table A.15 (tables/metrics-summary.tex Part 2) printing CNN/RNN/LSTM/SVM rows for ToN-IoT/CICIDS2017/CICIDS2018/CICIOT2023; "LinearSVC reported as a distinct cell" — no distinct cell exists (single "SVM" row captioned "SVM = RBF SVM" holds the LinearSVC backfill value).
7. sections/5-experiment-result.tex:176 (fig pareto_f1_p99 caption) "streaming tail latency for every (dataset, algorithm) configuration ... p99 axis is the streaming-replay measurement" -> scripts/build_at_figures.py:91-120 assigns the SAME dataset-level p99 (from the LR/DT/NB-only replay) to all 14 algorithms. scripts/build_results_manifest.py:227-235 marks this "INVALID model-level use ... root cause of the Figure 14 defect", status "invalidated".

## Task 4 — CNN/RNN/LSTM on large datasets (contradiction 5)

| Dataset | yaml cnn/rnn/lstm | per-window rows | confusion files | provenance |
|---|---|---|---|---|
| mirai | true | 9,336 (full test) | yes | canonical streaming |
| nsl-kdd | true (svm false) | 22,545 full; svm 15,001 | cnn/rnn/lstm yes; svm no | svm BACKFILLED |
| unsw-mg24 | true | 8,261 full | yes | canonical |
| ton-iot | false | 15,001 | none | BACKFILLED |
| cicids2017 | false | 15,001 | none | BACKFILLED |
| cicids2018 | false | 15,001 | none | BACKFILLED |
| ciciot2023 | false | 15,001 | none | BACKFILLED |
| unsw-nb15 | false (+extratrees false) | 15,001 (also et, svm) | none | BACKFILLED |

15,001 = 15,000 eval windows + header = fill_missing_algos.py --max-test 15000, --max-train 20000. scripts/fill_missing_algos.py TARGET_ALGOS: ton-iot/cicids2017/cicids2018/ciciot2023 -> cnn,rnn,lstm,svm; unsw-nb15 -> +extratrees; nsl-kdd -> svm.

Provenance proof (exact f1 match, results/cns/fill_missing_summary.json vs output-<ds>.csv f1_score row):
- cicids2018: cnn 38.92, rnn 57.66, lstm 54.11, svm 63.17 — all exact.
- ciciot2023: cnn 16.13, rnn 36.02, lstm 28.86, svm 34.81 — all exact.
- unsw-nb15: cnn 17.09, rnn 31.62, lstm 24.82, svm 26.33, extratrees 43.76 — all exact.
- cicids2017 (35.18/59.39/33.52/72.18), ton-iot (22.55/34.73/33.55/32.61), nsl-kdd svm (20.93) are NOT in the current summary (it retains only the last invocation) — backfill provenance established instead by TARGET_ALGOS + 15,001-row files + missing confusion CSVs + yaml=false; build_results_manifest.py annotates such cells "cell present although YAML toggle is false — provenance outside canonical run".

Affected paper statements: 5-experiment-result.tex:8, :100; 4-implementation.tex:12; a-further.tex:3; tables/metrics-summary.tex presents the capped backfill values with no cap disclosure at the table.

## Task 5 — Realtime JSON semantics

modules/realtime_inference.py (read fully): run() times ONE call model_manager.detection(window) per row (lines 113-116); that call routes the window through EVERY trained algorithm sequentially. Timed span excludes CSV parsing and NetworkWindow construction. latency_p50/p95/p99_ms are percentiles of the per-window COMBINED latency of all enabled algorithms — which in every produced <ds>-paper-realtime.json was only LR+DT+NB (per_algorithm_accuracy keys; runs/mirai.log).
- As per-model latency: WRONG (3-model sum; mirai p50 1.249 ms ~= 3 x ~0.42 ms).
- As end-to-end latency: WRONG (no decode/parse/window-build in the timed span).
- As full-catalogue streaming latency: WRONG (RF alone would be ~20 ms/window). This is the pareto figure defect; the repo manifest itself marks the model-level use "invalidated".
PAPER/tables/realtime.tex reports these numbers without stating the 3-algorithm composition; 5-experiment-result.tex:198 "through the trained model" (singular) is ambiguous. Throughput (e.g. 771 wps Mirai) is the 3-model-bundle service rate.
