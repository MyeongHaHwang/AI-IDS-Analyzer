# Streaming measurement protocol

Authoritative implementation: `src/streaming/openloop.py` (revision-2
open-loop harness) and `src/streaming/pipeline.py` (causal windows,
bounded queue, decode, model bundles). This page states the protocol
that every published streaming number follows.

## Offered load is exogenous

Arrival schedules are precomputed before the run:

- `build_rate_schedule` — deterministic periodic arrivals at a target
  rate;
- `build_onoff_schedule` — deterministic ON/OFF bursts (e.g. 5,000
  wps for 400 ms ON, 600 ms OFF);
- `build_trace_schedule` — causal window emission times of a real
  trace, optionally accelerated.

Each schedule's SHA-256 (over offsets and payload indices, truncated
to 16 hex) is recorded in the run artefact; comparable cells across
models must carry the identical hash
(`results/cn_revision/validation/schedule_hash_check.json`).

## Producer never waits (no back-pressure)

The producer runs in a separate OS process pinned to its own physical
core, paces the schedule with hybrid sleep/spin, and enqueues
**non-blockingly**: `put_nowait` into a bounded
`multiprocessing.Queue`; on `Full` the event is recorded as a
**tail-drop at admission**. Producer lateness
(attempt − intended) is recorded per event and reported
(p50/p95/p99/p999, % > 5 ms); a run is flagged if the achieved attempt
rate deviates > 0.5% from the target.

## Two modes

- `window_open_loop_replay`: precomputed feature vectors in shared
  memory; timed path = queue → preprocessing → inference → alert.
- `pcap_full_pipeline`: the producer live-decodes the PCAP, builds
  causal windows and features on its own core; events are enqueued at
  `max(scheduled, feature_ready)`.

## Causal windows

`StreamingWindowManager` (causal_v2): a window starting at S with
length L contains exactly the packets with timestamp in the half-open
interval `[S, S+L)`; windows are emitted only when the trace clock
passes `S+L` (no future information); flows idle before S are pruned;
no empty windows are emitted; the trace tail is flushed explicitly.
The legacy (`causal_v2=False`) mode reproduces the pre-revision
slicing byte-for-byte and exists only for the published
causal-vs-legacy ablation (protocols L-L / L-C / C-C / C-L).
Invariants: `tests/test_causal_windows.py` (11 tests).

## Micro-batching (dual trigger)

The worker flushes a pending batch when `len(pending) >= batch_size`
OR the oldest queued item has waited `batch_timeout_ms` — whichever
comes first; a terminal partial batch is flushed and classified as
such. Effective batch statistics (mean/p50/p95, partial-batch %) are
reported.

## Exact per-event accounting

```
scheduled → enqueue_attempted → { dropped | admitted }
admitted  → { completed_by_end | in_service_at_end | residual_at_end }
residual_at_end → { completed_during_drain | residual_after_drain }
```

Identities asserted on every run:

- `scheduled = admitted + dropped`
- `admitted = completed_by_end + in_service_at_end + residual_at_end`
- `residual_after_drain = admitted − completed_total`

The measurement window ends at the schedule span; a bounded drain
(default 5 s) then runs and is accounted separately — **drain
completions never improve completion-at-end**, and queue drops are
distinct from deadline misses by construction.

## Deadline misses

Budgets: 1/5/10/50/100 ms. Two documented denominators:

- `deadline_miss_among_admitted` — misses + in-service + residual over
  admitted events;
- `deadline_miss_among_offered` — additionally counts drops, over all
  scheduled events.

Every published deadline-miss number names its denominator.

## Recorded outputs

Per-run summary JSON (schema: `docs/ARTEFACT_SCHEMA.md`) and optional
per-event NPZ (intended/attempt/dequeue/complete offsets, admission,
batch id, prediction). Every run embeds an environment snapshot
(`src/streaming/envcap.py`) with BLAS single-threading and core
pinning recorded.
