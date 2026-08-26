# Artefact schemas

## e2e cell JSON (results/comnet/e2e/<cell>.json)
One measured streaming run. Keys: dataset, model, mode
(trace|rate|onoff), parser_mode, offered_rate_target_wps, accel,
queue_capacity, batch_size, workers, duration_sec, warmup_sec, arrived,
served, alerts, service_ratio, queue{capacity, queue_drops, enqueued,
max_backlog, mean_backlog, residual_backlog}, queue_drop_ratio,
latency_ms{e2e_p50/p95/p99/p999/mean, queue_wait_p50/p99,
infer_p50/p99, feature_p50/p99}, deadline_miss_ratio{1/5/10/50/100ms},
measured_events, cpu_percent_mean/max, peak_rss_bytes, thread_state,
model_bundle, environment{...}, seed, repeat.
Queue drops and deadline misses are distinct by construction.

## events NPZ (results/comnet/events/<cell>.npz)
Per-event arrays: window_id, arrival_wall, enqueue_wall, dequeue_wall,
alert_wall, feature_ms, queue_wait_ms, preprocess_infer_ms, e2e_ms,
batch_size, true_label, pred_label, is_alert, in_warmup, dropped.

## detection_quality/cells.csv
One row per (dataset, model, view flattened): support-masked multiclass
metrics (pct) + binary benign-vs-attack metrics (pct) + provenance
(status canonical|standalone, raw_artefact).
