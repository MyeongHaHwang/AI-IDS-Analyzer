# End-to-End Streaming Experiment Report (Phase C/E)

Status: protocol section final; results section auto-appended after the
campaign completes (see §5).

## 1. Pipeline under test

Connected chain in one process (src/streaming/pipeline.py):
PCAP/PCAPNG → dpkt full Ethernet/IP/L4 decode (framework Packet
objects) → incremental per-flow sliding-window aggregation (exact
5-tuple keying, 1 s windows, 100 ms slide — byte-compatible with the
framework's batch NetworkWindowManager, including its tail-window
quirks, documented in the P0 audit) → framework flow-feature encoding
(44 features, identical Feature classes as training data) → fitted
preprocessing from the training-time bundle → model inference (single
worker thread) → bounded FIFO queue (tail-drop, no back-pressure) →
alert output. Per-event monotonic timestamps at arrival, enqueue,
dequeue, alert.

Definitions: queue drop = discarded at full queue; deadline miss =
served with e2e latency > {1,5,10,50,100} ms budget (post-hoc; never
called a drop); service ratio = served/arrived; offered vs achieved
rates recorded separately.

## 2. Traces and models

- Trace 1: mirai test trace (pcapng, 17,380 packets/10 s; loopback
  re-emission provenance disclosed; per-packet labels). Models trained
  on data/mirai/training-flow.csv via the standard loader. Detection
  quality on this trace is within-capture (see split audit) — its role
  here is pipeline performance measurement with realistic mixed
  traffic.
- Trace 2: UNSW-MG24 raw captures, capture-grouped: train
  {192.168.6.2, 192.168.3.3 benign; dos1, scan1_nmap, backdoor1,
  hydra_password, sql_injection}, test {192.168.6.3, 192.168.3.4
  benign; ddos1, scan2_nikto, backdoor2, ftp_password, shellshock};
  packet caps 250k on large captures; per-class training cap 150k
  windows (deterministic stride); windows labelled by capture identity.
- Models (canonical bundles, seed 42, fitted scaler serialised):
  logistic_regression, decision_tree, random_forest, xgboost,
  lightgbm, catboost.

## 3. Conditions

| Subset | Grid | Repeats |
|---|---|---|
| core | rate mode (window-replay, deterministic arrivals), rates {500,1k,2k,5k,10k} w/s, queue 1024, batch 1 | 5 |
| queue | rates {2k,10k} × capacities {128, 8192} | 5 |
| trace | trace-timestamp replay, accel {1×,5×,20×} (burst-preserving); mg24: benign 192.168.6.3 + scan2_nikto traces | 5 |
| burst | ON/OFF 400/600 ms, ON rate 2.5× base 2000 w/s | 5 |
| microbatch | B {1,8,32,128,512} × rates {500,2k,5k}, mirai | 3 |

Durations target ≥10^4 measured windows/cell (10^5 at 10k w/s);
warm-up 2 s excluded. Runner: fresh process per cell, cores {2,3},
BLAS/model threads = 1, peak RSS via ru_maxrss, environment + loadavg
recorded per cell (REPRODUCIBILITY_REPORT.md).

Parser modes measured separately (results/comnet/parser_bench.csv):
dpkt_envelope_scan, dpkt_full_parse_l4, scapy_full_parse_l4,
pipeline_parser_dpkt_full_l4; cold (posix_fadvise-evicted) and warm
cache; 10 warm/3 cold repeats; single pinned core. The mid-campaign
parser run is superseded by the post-campaign clean rerun
(parser_bench_midload.csv retained for comparison).

## 4. Artefacts

- results/comnet/e2e/<cell>.json — per-run summary + environment
- results/comnet/events/<cell>.npz — per-event records (selected cells)
- results/comnet/e2e_runs.csv, e2e_aggregate.csv — flattened/aggregated
- runs/comnet_models/*.joblib + .meta.json — model bundles w/ provenance
- results/comnet/extracted/*.npz — cached window extractions

## 5. Results

(Automatically summarised after campaign completion — see
FINAL_EXPERIMENT_REPORT.md and the generated tables t_e2e_trace,
t_rate_sweep, t_queue_capacity, t_microbatch.)
