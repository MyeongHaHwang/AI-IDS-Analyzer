# Deployment notes

This framework is a *measurement instrument*. These notes describe how
to run it credibly on new hardware or as part of an evaluation
pipeline — not how to deploy it as a production IDS (it is not one;
see docs/THREAT_MODEL.md).

## Reference execution contract

The paper's numbers were measured under this contract; reproduce it
for comparable measurements (see
`environment/canonical_run_example.json` for a real recorded example):

- **Process placement**: producer process pinned to one physical core,
  inference worker pinned to a *different* physical core.
- **Thread pinning inside runs**: `OMP_NUM_THREADS`,
  `OPENBLAS_NUM_THREADS`, `MKL_NUM_THREADS`, `NUMEXPR_NUM_THREADS` all
  `1`; model/backend thread counts forced to one
  (`src/streaming/envcap.py` records the observed values — verify
  them, do not assume).
- **Clocking**: monotonic nanosecond clock; arrival schedules
  precomputed and hashed before the run.
- **Queue discipline**: bounded FIFO, tail-drop admission, no
  back-pressure to the producer.
- **Accounting**: completion measured at schedule end; bounded drain
  reported separately, never improving the at-end ratio.

Deviating from any of these invalidates comparison with the published
tables — record your own environment via `envcap.capture_environment`
and report it alongside results.

## Hardware scaling considerations

- Absolute latency/throughput are hardware-dependent by design;
  re-measure rather than transfer.
- The single-worker configuration is a deliberate measurement choice
  (isolates per-model service time). Multi-worker serving changes the
  queueing regime; the bounded-queue and accounting code support it
  structurally, but no published number covers it.
- BLAS pools default to all cores (`environment/host_baseline.json`);
  forgetting run-level pinning silently changes service times.

## Running campaigns

- Use `scripts/reproduce_paper.py` (dry-run first) for the documented
  experiment order and prerequisites.
- New results always land under `outputs/`; recorded artefacts under
  `results/` are never overwritten by default.
- Long campaigns: run under a resource-limited scope (cgroups/ulimit),
  keep the host otherwise idle, and record load averages (envcap does).

## Containerized execution

The reference `Dockerfile` builds a minimal CPU environment and runs
the dataset-free profiles. It contains no datasets, credentials, or
host paths. Docker execution has not yet been validated on the
reference host (Docker absent there) — see REPRODUCIBILITY_REPORT.md;
treat the image as a convenience, not the environment of record.
