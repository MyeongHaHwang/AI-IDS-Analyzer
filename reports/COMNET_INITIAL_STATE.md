# COMNET Initial State Report

Recorded: 2026-08-13 (before any modification by the Computer Networks revision pass).
Author of record: automated revision assistant (Claude Code session).

## 1. Version control

- **git is NOT installed on this host** (`git: command not found`); the tree is **not a git repository**
  (a stale `code/.gitignore` exists). No commit hash can be recorded.
- Preservation strategy in lieu of VCS: pre-edit archive of all paper sources at
  `code/reports/paper_backup_20260813_preedit.tar.gz` (3.7 MB). Code files are edited additively;
  no existing artefact is deleted, only marked invalidated in the results manifest.
- "Dirty files": not determinable without VCS. Directory mtimes indicate the last human pass was
  2026-07-05 23:12 (IP-strategy-A submission pass).

## 2. Directory structure (summary)

```
2026_AI-IDS-Analyzer/
├── code/    50 GB   framework + experiments + results
│   ├── data/            48 GB  8 datasets (see §4)
│   ├── runs/           191 MB  per-experiment configs, prepared splits, logs, JSON outputs
│   ├── results/        1.5 MB  cn/ cn_final/ cns/ experiment artefacts (3 generations)
│   ├── algorithms/     15 model implementations (framework path)
│   ├── src/            evaluation + network_pipeline extension packages (CnS/CN rounds)
│   ├── modules/        pipeline modules incl. realtime_inference, framework_diagnostics
│   ├── metrics/ features/ definitions/ iutils/ helpers/ extensibility/ configs/ scripts/
│   └── ~250 loose result files at top level (output-*.csv, <ds>-paper-<algo>*.csv, *.json)
└── paper/   31 MB
    ├── main.tex + sections/ (10 files)   ← CURRENT Computer Networks manuscript (81-page PDF)
    ├── tables/  cn/  cn_final/  cns/     table+figure artefact dirs from 3 revision rounds
    ├── bibliography/bibliography.bib     96 entries, 62 cited
    └── SUBMISSION_CHECKLIST.md + ~15 revision-note/log md files
```

## 3. Paper entry point and build

- Entry point: `paper/main.tex` (elsarticle, `\journal{Computer Networks}`), inputs `pkgs.tex`,
  `cmds.tex`, `sections/{0-abstract,1-introduction,2-motivation,3-ids_tester,4-implementation,
  5-experiment-result,6-conclusion,code-data-availability,ack,a-further}.tex`.
- Last successful build (recorded in SUBMISSION_CHECKLIST.md): pdflatex+bibtex+pdflatex×2,
  TeX Live 2026, 81 pages, 0 undefined refs. Local host has **no pdflatex/latexmk/bibtex**;
  only `tectonic` (~/.local/bin/tectonic) is available. Build for this pass will use tectonic.
- Existing PDF: `paper/main.pdf` (2026-07-05, 81 pages).
- Body word count (wc -w on sections, markup included): 12,815; Section 5 alone 6,335.
- Current title: "AI-IDS-Analyzer: A Reproducible Streaming Evaluation Framework for Network
  Intrusion Detection". NOTE: the 2026-07-05 pass simultaneously declares that source code will
  NOT be released (institutional IP restrictions) — per this revision's rules the title must drop
  "Reproducible" unless a runnable artefact is supplied.

## 4. Datasets and PCAP availability

| Dataset | Processed flow CSVs | Raw | PCAP |
|---|---|---|---|
| mirai | training/test-flow.csv + reduced | packet CSVs + .label | `data/mirai/{training,test}.pcap` — **actually pcapng**, 20,127 / 17,380 packets, 30 s / 10 s, loopback 127.0.0.x addresses, zero MACs → locally re-emitted replay capture, NOT the original Mirai capture. Per-packet labels in `.label` (4 classes). |
| nsl-kdd | yes | none | none |
| unsw-nb15 | yes | none | none |
| unsw-mg24 | yes | full download (8.4 GB) | **39 real PCAP/PCAPNG traces**: 16 benign (`Synthetic benign network traffic/*/192.168.*.pcap`, 29 MB–586 MB) + 23 attack traces (`Malicious network traffic/*.pcap[ng]`, dos1 367 MB, ddos1 324 MB, scans, backdoors, ransomware, MITM, …) with per-file attack identity + CICFlowMeter flow CSVs (`*.pcap_Flow.csv`) |
| ton-iot | yes | NF-ToN-IoT.parquet | none |
| cicids2017 | yes + runs/ subsample | 8 day CSVs (`*.pcap_ISCX.csv`) | none (CSV names reference upstream PCAPs not shipped) |
| cicids2018 | yes + runs/ subsample | 10 day CSVs (12 GB) | none |
| ciciot2023 | yes + runs/ subsample | ~168 CSV shards (27 GB) | none |

→ Two independently sourced PCAP corpora exist on disk (mirai replay trace; unsw-mg24 original
traces). Phase C can satisfy the two-trace requirement without external downloads, with the
mirai trace's replay provenance explicitly documented.

## 5. Experiment entry points (as found)

- Framework: `python3 multi-tester.py -c <dataset>.yaml [--realtime <flow.csv>]`
  (venv `<VENV>`, Python 3.12.3).
- Shell: `scripts/run_paper_experiments.sh`, `run_all_datasets.sh`, `regenerate_paper_artifacts.sh`.
- CnS round: `scripts/run_cns_{zero_day,cross_dataset,robustness,rare_attack_mitigation,
  calibration,explainability,dl_fairness,scale_sensitivity,end_to_end_latency}.py` → `results/cns/`.
- CN round: `scripts/run_cn_{pipeline_latency,streaming_stress,microbatch,feature_cost,
  deployment_placement}.py` → `results/cn/`.
- CN-final round: `scripts/run_cn_final_{pcap_validation,multi_budget,microbatch_accumulation,
  feature_cost,placement_sensitivity,scale_ciciot}.py` → `results/cn_final/`.
- Table/figure generation: `scripts/build_paper_tables.py`, `generate_cn{,_final,s}_tables.py`,
  `build_paper_figures.py`, `render_cn_final_*.py` → write directly into `paper/*`.

## 6. Environment

- Host: Intel i9-10850K (10C/20T), 31 GiB RAM, RTX 3080, Linux 6.17.0-29-generic, 683 GB free disk.
- Python: 3.12.3 in `<VENV>` with numpy 2.4.3, pandas 3.0.2,
  scikit-learn 1.8.0, xgboost 3.2.0, lightgbm 4.6.0, catboost 1.2.10, torch 2.6.0+cu124,
  dpkt 1.9.8, scapy 2.7.0, matplotlib 3.10.9, psutil 7.2.2.
- `code/requirements.txt` lists tensorflow/keras/cuml which are NOT importable in the active venv
  (legacy list); pandas/matplotlib used everywhere but absent from requirements.txt.
- Missing tools: git, pdflatex/latexmk/bibtex (tectonic available), tshark (tcpdump available).
- Internet: reachable (second-trace acquisition would be possible if needed).

## 7. Known contradiction surface (to be audited in Phase A)

Recorded verbatim from the task brief; initial code-level corroboration already found:

1. `src/evaluation/fill_missing.py` backfilled `svm` cells with **LinearSVC on capped (20k/15k)
   partitions** for large datasets while `algorithms/svm.py` is RBF SVC — mixed identities in
   `output-*.csv` single `svm` column. Manuscript discloses the substitution but tables still
   carry one `SVM` label in `tables/metrics-summary.tex`, `bootstrap_ci.tex`, `worst_class.tex`.
2. CNN/RNN/LSTM cells for large datasets also came from `fill_missing.py` (capped budgets),
   while `runs/<ds>-paper.yaml` show them disabled in the canonical framework runs.
3. `throughput_profiler.py` labels **budget-exceeding service times as "dropped"** — no bounded
   queue exists anywhere; queue drop vs deadline miss are conflated by construction.
4. Tail latency from ≤1,024 sampled windows (`latency_profiler._model_inference n_repeats=1024`).
5. LightGBM macro-F1 collapse observed directly (`output-cicids2017.csv`: lightgbm 11.66 vs
   catboost 70.74) — contradicts any "LightGBM consistently top-group" claim.
6. `data/mirai/*.pcap` are pcapng (dpkt.pcap.Reader fails; code silently falls back) —
   parser-mode labelling required.
7. Figure 14 (`figures/pareto_f1_p99.png`) — provenance script to be identified; suspected
   dataset-level latency copied across models.
8. Five offered rates claimed (`sections/5-experiment-result.tex:30`) vs table coverage — to verify.
9. Negative RSS deltas in `<ds>-paper-framework-diagnostics.json` — to verify.
10. Point-estimate vs bootstrap-mean mismatches (Tables A.15 vs A.18/A.19) — to verify from
    per-window prediction CSVs.

## 8. Existing result artefact inventory (pre-audit status)

- `output-<ds>[-anomtransf].csv` × 8 datasets — scalar metrics, 13-14 algorithm columns; mixed
  provenance (framework runs + fill_missing backfill). Status: candidate legacy/mixed.
- `<ds>-paper-<algo>.csv` per-window predictions + probabilities (up to 88 MB) — raw artefacts
  usable for metric recomputation. Status: raw.
- `<ds>-paper-<algo>-confusion.csv`, `<ds>-paper-diagnostics.json`,
  `<ds>-paper-framework-diagnostics.json`, `<ds>-paper-realtime.json` — per-run outputs.
- `results/cn/*`, `results/cn_final/*`, `results/cns/*` — extension-round artefacts.
- `runs/` — YAML configs + prepared splits + logs for the canonical paper runs.
- No `code/reports/`, no results manifest existed before this pass.

## 9. Blockers / unavailable resources recorded at start

- No git → no revision hashes in provenance records (recorded as `git_revision: null`).
- No CIC-IDS-2017/2018, CICIoT2023, NSL-KDD, UNSW-NB15, ToN-IoT raw PCAPs on disk; CIC PCAP
  corpora are multi-GB external downloads — end-to-end PCAP experiments will use mirai +
  unsw-mg24 traces only, and claims will be limited accordingly.
- `cuml`/GPU SVM not installed; RBF SVC on large corpora is computationally infeasible on CPU —
  historical LinearSVC substitution must be handled by labelling, not by rerunning RBF at scale.
- tensorflow/keras not installed in the active venv: the historical `fill_missing.py` CNN/RNN/LSTM
  cells cannot be regenerated under the identical stack; torch is available for the framework's
  cnn/rnn/lstm implementations.
