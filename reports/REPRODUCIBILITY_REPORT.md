# Reproducibility Report (Phase D)

Date: 2026-08-13.

## 1. Environment capture

`src/streaming/envcap.py::capture_environment()` is stored with EVERY
measurement artefact (streaming cells, parser benchmark) and records:

- OS/kernel (Linux 6.17.0-29-generic), hostname.
- Exact CPU model (Intel Core i9-10850K @ 3.60GHz), physical/logical
  core counts (10/20), RAM (31 GiB).
- Python version and executable (3.12.3, project venv).
- Package versions: numpy 2.4.3, pandas 3.0.2, scikit-learn 1.8.0,
  xgboost 3.2.0, lightgbm 4.6.0, catboost 1.2.10, dpkt 1.9.8,
  scapy 2.7.0, psutil 7.2.2, joblib 1.5.3, torch 2.6.0+cu124.
- BLAS/OpenMP pool configuration (threadpoolctl inventory) and the
  OMP/OPENBLAS/MKL/NUMEXPR thread environment variables.
- CPU affinity of the process, frequency governor
  (/sys cpufreq scaling_governor), intel_pstate no_turbo state.
- GPU inventory (RTX 3080 present, unused by the streaming experiments).
- Random seeds, full command line, and the 1/5/15-min load average at
  measurement time.
- git revision: null — git is not installed on this host; recorded as a
  known limitation (COMNET_INITIAL_STATE.md).

## 2. Single-thread baseline discipline

- `set_single_thread()` forces OMP/BLAS/MKL/NUMEXPR to 1 thread BEFORE
  numpy/sklearn import (runner scripts call it first).
- Model objects additionally get `n_jobs=1` where applicable.
- Component benchmarks (parser) pin to one documented core (core 2).
- Pipeline cells pin to two documented cores (2,3) so the replay
  producer and the single inference worker do not time-share one core;
  the model/BLAS thread count remains 1. This is disclosed in every
  artefact's `thread_state`.
- Warm-up (2 s default) is excluded from all measured events.
- Every cell runs in a FRESH process; peak memory is the fresh-process
  high-water mark `ru_maxrss`, not a start-to-end RSS delta (the legacy
  signed RSS deltas were invalidated in the P0 audit, finding B2).

## 3. Background-process control

The host is a shared workstation (IDE, browser, and an unrelated
experiment loop were observed during the campaign; load average 2–5 of
20 logical cores). Full quiescence could not be guaranteed. Controls:
core pinning, per-cell load-average recording (cells measured under
load are identifiable in the artefacts), five repeats per cell with
across-run 95% CIs, and re-runs of any cell whose recorded load was
anomalous. This is disclosed in the paper's threats-to-validity section.

## 4. Determinism

- Model seeds fixed (42) for all streaming bundles; run seeds 42–46
  vary only the arrival-process RNG across repeats (retraining variance
  is measured separately with seeds 42–46 and fixed data).
- Extraction caches (`results/comnet/extracted/*.npz`) are keyed by
  (pcap, label, cap, feature list) so replays consume byte-identical
  window matrices.
- Date/randomness discipline: bootstrap seed 20260813, B=2,000;
  tuning split seed 20260813.

## 5. Command provenance

Every artefact stores its exact invocation. Campaign entry points:

```
python3 scripts/run_comnet_parser_bench.py --repeats 10 --cold-repeats 3
python3 scripts/run_comnet_grid.py --subset {core,queue,trace,burst,microbatch}
python3 scripts/run_comnet_bootstrap.py
python3 scripts/run_comnet_multiseed.py
python3 scripts/run_comnet_ranking.py
python3 scripts/run_comnet_tuning.py
python3 scripts/aggregate_comnet_e2e.py
python3 scripts/generate_comnet_tables.py && python3 scripts/generate_comnet_supp_tables.py
```

All are resumable: completed cells (valid JSON present) are skipped.

## 6. Known reproducibility limitations

- No git → no revision hashes in artefacts.
- Shared-host background load (mitigated, not eliminated; §3).
- The framework source is not publicly released (institutional IP);
  external reproduction relies on the released configurations,
  artefacts, and protocol documents, not on our code. The paper's
  availability statement is scoped accordingly.
- Historical (pre-revision) artefacts were produced without this
  environment capture; they are marked legacy/standalone in the
  manifest and are not used for any measured-pipeline claim.
