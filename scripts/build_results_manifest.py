#!/usr/bin/env python3
"""Build the result-provenance manifest (results_manifest.json / .csv).

Every reported metric / table / figure in the Computer Networks manuscript
must trace to a raw artefact. This script scans the artefact classes that
exist in the repository, attaches provenance metadata to each, and emits

  code/results_manifest.json   (full records)
  code/results_manifest.csv    (flat view)

Provenance statuses
  canonical    produced by the canonical framework or the CN-revision
               streaming harness; safe for the main paper
  legacy       produced by an earlier revision round; superseded but kept
  standalone   produced outside the canonical framework (capped budgets,
               substituted implementations); must be labelled as such
  mixed        a summary file whose columns mix canonical + standalone cells
  invalidated  contradicted by a newer authoritative artefact; must not be
               consumed by any paper table

Canonical model identifiers (never merge):
  svm_rbf, linear_svc, anomaly_transformer_modified, mlp, cnn, rnn, lstm,
  logistic_regression, decision_tree, random_forest, extratrees, xgboost,
  lightgbm, catboost, naive_bayes
"""
from __future__ import annotations

import csv
import hashlib
import json
import platform
import socket
import sys
import time
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
PAPER = Path(__import__("os").environ.get("AIIDS_PAPER_DIR") or CODE / "outputs" / "paper")

# (dataset, framework-algo) cells that were backfilled by
# src/evaluation/fill_missing.py with capped budgets (max_train 20k,
# max_test 15k) OUTSIDE the canonical framework path. For these datasets
# "svm" means sklearn LinearSVC, not the framework's RBF SVC.
FILL_MISSING_CELLS = {
    ("cicids2018", a) for a in ("cnn", "rnn", "lstm", "svm")
} | {
    ("unsw-nb15", a) for a in ("cnn", "rnn", "lstm", "svm", "extratrees")
} | {
    ("ciciot2023", a) for a in ("cnn", "rnn", "lstm", "svm")
}
LINEAR_SVC_DATASETS = {"cicids2018", "unsw-nb15", "ciciot2023"}

DATASETS = ["mirai", "nsl-kdd", "unsw-nb15", "unsw-mg24", "ton-iot",
            "cicids2017", "cicids2018", "ciciot2023"]

FRAMEWORK_ALGOS = ["logistic_regression", "decision_tree", "naive_bayes",
                   "random_forest", "extratrees", "xgboost", "lightgbm",
                   "catboost", "feedforward", "cnn", "rnn", "lstm", "svm"]


def canonical_model_id(dataset: str, algo: str) -> str:
    if algo == "svm":
        return "linear_svc" if dataset in LINEAR_SVC_DATASETS else "svm_rbf"
    if algo == "feedforward":
        return "mlp"
    if algo == "anomaly_transformer":
        return "anomaly_transformer_modified"
    return algo


MODEL_FAMILY = {
    "logistic_regression": "linear", "linear_svc": "linear", "svm_rbf": "kernel",
    "naive_bayes": "probabilistic", "decision_tree": "tree",
    "random_forest": "tree-ensemble", "extratrees": "tree-ensemble",
    "xgboost": "boosted-tree", "lightgbm": "boosted-tree", "catboost": "boosted-tree",
    "mlp": "feedforward-nn", "cnn": "feedforward-nn", "rnn": "sequence-nn",
    "lstm": "sequence-nn", "anomaly_transformer_modified": "transformer",
}


def sha256_head(path: Path, max_bytes: int = 32 * 1024 * 1024) -> str:
    """Checksum (full file up to max_bytes; larger files hash first+last 16 MB)."""
    h = hashlib.sha256()
    size = path.stat().st_size
    with path.open("rb") as f:
        if size <= max_bytes:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        else:
            h.update(f.read(16 * 1024 * 1024))
            f.seek(-16 * 1024 * 1024, 2)
            h.update(f.read())
    return f"sha256:{h.hexdigest()}{'' if size <= max_bytes else ':headtail'}"


def mtime_iso(path: Path) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(path.stat().st_mtime))


def load_yaml_hparams(dataset: str) -> dict:
    """Best-effort hyperparameter extraction from the paper-run YAML."""
    import yaml
    for cand in (CODE / "runs" / f"{dataset}-paper.yaml", CODE / f"{dataset}.yaml"):
        if cand.exists():
            try:
                conf = yaml.safe_load(cand.read_text())
                mm = conf.get("model_manager", {}) or {}
                return {"config": str(cand.relative_to(CODE)),
                        "hyperparameters": mm.get("hyperparameters", {}),
                        "algorithms_enabled": mm.get("algorithms", {})}
            except Exception as exc:  # pragma: no cover
                return {"config": str(cand.relative_to(CODE)), "error": str(exc)}
    return {}


def base_record(**kw) -> dict:
    rec = {
        "dataset": None, "dataset_version_checksum": None,
        "preparation_config": None, "split_definition": None,
        "model_id": None, "model_family": None, "hyperparameters": None,
        "preprocessing_config": None, "random_seed": None,
        "execution_path": None, "hardware_id": None,
        "raw_artefact_path": None, "summary_artefact_path": None,
        "consumed_by": [], "run_status": "ok", "timestamp": None,
        "git_revision": None,  # git unavailable on this host (recorded in COMNET_INITIAL_STATE.md)
        "status": None, "notes": "",
    }
    rec.update(kw)
    return rec


def main() -> int:
    hardware_id = f"{socket.gethostname()}/i9-10850K/31GiB/{platform.release()}"
    records: list[dict] = []

    dataset_checksums = {}
    for ds in DATASETS:
        for split in ("training", "test"):
            p = CODE / "data" / ds / f"{split}-flow.csv"
            if not p.exists():
                p = CODE / "runs" / f"{ds}-{'train' if split == 'training' else 'test'}.csv"
            if p.exists():
                dataset_checksums[(ds, split)] = (str(p.relative_to(CODE)), sha256_head(p))

    # ---- 1. Framework detection-quality runs (per-window prediction CSVs) ----
    for ds in DATASETS:
        hp = load_yaml_hparams(ds)
        enabled = (hp.get("algorithms_enabled") or {})
        for algo in FRAMEWORK_ALGOS + ["anomaly_transformer"]:
            variant = "anomtransf" if algo == "anomaly_transformer" else "paper"
            pred = CODE / f"{ds}-{variant}-{algo}.csv"
            if not pred.exists():
                continue
            cell_standalone = (ds, algo) in FILL_MISSING_CELLS
            mid = canonical_model_id(ds, algo)
            status = "standalone" if cell_standalone else "canonical"
            exec_path = ("src/evaluation/fill_missing.py (capped 20k/15k, "
                         "outside framework)" if cell_standalone
                         else "multi-tester.py -c runs/<ds>-paper.yaml")
            if algo == "anomaly_transformer":
                exec_path = "multi-tester.py -c runs/<ds>-anomtransf.yaml"
                status = "standalone"  # extension case study, not comparable baseline
            records.append(base_record(
                dataset=ds,
                dataset_version_checksum=dict(
                    train=dataset_checksums.get((ds, "training")),
                    test=dataset_checksums.get((ds, "test"))),
                preparation_config=hp.get("config"),
                split_definition="official/bundled train-test split; CIC corpora "
                                 "subsampled via scripts/prepare_dataset.py --max-per-bucket 3000",
                model_id=mid, model_family=MODEL_FAMILY.get(mid, "?"),
                hyperparameters=(hp.get("hyperparameters") or {}).get(algo)
                                or ("fill_missing defaults" if cell_standalone else "framework defaults"),
                preprocessing_config="feature_extractor.preprocessing block of the run YAML",
                random_seed=42,
                execution_path=exec_path, hardware_id=hardware_id,
                raw_artefact_path=str(pred.relative_to(CODE)),
                summary_artefact_path=f"output-{ds}{'-anomtransf' if variant=='anomtransf' else ''}.csv",
                consumed_by=["paper/tables/metrics-summary.tex",
                             "paper/tables/bootstrap_ci.tex",
                             "paper/tables/worst_class.tex",
                             "paper/tables/algorithm_ranking.tex",
                             "paper/figures/pareto_f1_p99.png"],
                run_status="ok", timestamp=mtime_iso(pred),
                status=status,
                notes=("LinearSVC substituted for RBF SVC" if mid == "linear_svc" else
                       ("cell enabled in YAML" if enabled.get(algo) else
                        "cell present although YAML toggle is false — provenance outside canonical run"))
            ))

    # ---- 2. Scalar summary CSVs (mixed provenance) ----
    for ds in DATASETS:
        for suffix in ("", "-anomtransf"):
            p = CODE / f"output-{ds}{suffix}.csv"
            if p.exists():
                has_backfill = any((ds, a) in FILL_MISSING_CELLS for a in FRAMEWORK_ALGOS)
                records.append(base_record(
                    dataset=ds, model_id="(all columns)", model_family="summary",
                    execution_path="modules/result_reporter.py + fill_missing merge",
                    hardware_id=hardware_id,
                    raw_artefact_path=str(p.relative_to(CODE)),
                    summary_artefact_path=str(p.relative_to(CODE)),
                    consumed_by=["scripts/build_paper_tables.py",
                                 "scripts/build_at_figures.py"],
                    timestamp=mtime_iso(p),
                    status="mixed" if (has_backfill and not suffix) else "canonical",
                    notes="columns cnn/rnn/lstm/svm(/extratrees) backfilled by "
                          "fill_missing.py on capped budgets" if (has_backfill and not suffix) else ""))

    # ---- 3. Realtime replay JSONs (legacy streaming path) ----
    for ds in DATASETS:
        p = CODE / f"{ds}-paper-realtime.json"
        if p.exists():
            try:
                keys = sorted(json.loads(p.read_text()).get("per_algorithm_accuracy", {}))
            except Exception:
                keys = []
            records.append(base_record(
                dataset=ds, model_id="(dataset-level)", model_family="summary",
                execution_path="multi-tester.py --realtime (CSV row replay, "
                               "single latency distribution across algorithms "
                               + ",".join(keys) + ")",
                hardware_id=hardware_id,
                raw_artefact_path=str(p.relative_to(CODE)),
                summary_artefact_path=str(p.relative_to(CODE)),
                consumed_by=["paper/tables/realtime.tex",
                             "paper/figures/pareto_f1_p99.png (INVALID model-level use)"],
                timestamp=mtime_iso(p),
                status="invalidated",
                notes="dataset-level latency; INVALID as model-level p99 source "
                      "(root cause of the Figure 14 defect); superseded by the "
                      "measured end-to-end streaming harness (results/comnet/)"))

    # ---- 4. CN / CN-final / CnS extension artefacts ----
    ext = [
        ("results/cn/pipeline_latency/pipeline_latency.csv", "legacy",
         "src/network_pipeline/latency_profiler.py (component latency; 1024-sample tail; "
         "dpkt label unreliable for pcapng inputs)"),
        ("results/cn/streaming_stress/streaming_stress.csv", "invalidated",
         "src/network_pipeline/throughput_profiler.py — labels budget-exceeding "
         "service as 'dropped'; no bounded queue; superseded by results/comnet/"),
        ("results/cn/microbatch/microbatch.csv", "legacy",
         "src/network_pipeline/microbatch.py (offline batch sweep)"),
        ("results/cn/feature_cost/feature_cost.csv", "legacy", "src/network_pipeline/feature_cost.py"),
        ("results/cn/deployment_placement/deployment_placement.csv", "canonical",
         "src/network_pipeline/placement_model.py — ANALYTICAL placement estimate"),
        ("results/cn/scale_sensitivity/scale_sensitivity.csv", "legacy", "run_cn_* scale study"),
        ("results/cn/domain_shift/domain_shift.csv", "legacy", "run_cn_* domain shift"),
        ("results/cn_final/pcap_decode_validation.csv", "canonical",
         "scripts/run_cn_final_pcap_validation.py (parser modes labelled)"),
        ("results/cn_final/multi_budget_streaming.csv", "invalidated",
         "budget-miss ratios labelled as drop ratios; superseded by results/comnet/"),
        ("results/cn_final/microbatch_with_accumulation.csv", "legacy",
         "analytical (B-1)/R accumulation; superseded by measured accumulation in results/comnet/"),
        ("results/cn_final/feature_cost_ablation.csv", "canonical", "run_cn_final_feature_cost.py"),
        ("results/cn_final/placement_sensitivity.csv", "canonical",
         "run_cn_final_placement_sensitivity.py — ANALYTICAL"),
        ("results/cn_final/scale_sensitivity_ciciot2023.csv", "canonical", "run_cn_final_scale_ciciot.py"),
    ]
    for rel, status, path_desc in ext:
        p = CODE / rel
        if p.exists():
            records.append(base_record(
                dataset="(multiple)", model_id="(multiple)", model_family="extension",
                execution_path=path_desc, hardware_id=hardware_id,
                raw_artefact_path=rel, summary_artefact_path=rel,
                timestamp=mtime_iso(p), status=status))

    for sub in sorted((CODE / "results" / "cns").glob("*/")):
        for f in sorted(sub.glob("*.csv")) + sorted(sub.glob("*.json")):
            records.append(base_record(
                dataset="(multiple)", model_id="(multiple)", model_family="extension",
                execution_path=f"scripts/run_cns_{sub.name}.py (capped budgets; supplementary)",
                hardware_id=hardware_id, raw_artefact_path=str(f.relative_to(CODE)),
                summary_artefact_path=str(f.relative_to(CODE)),
                timestamp=mtime_iso(f), status="standalone"))

    # ---- 5. New COMNET streaming harness artefacts (added by this revision) ----
    comnet = CODE / "results" / "comnet"
    if comnet.exists():
        for f in sorted(comnet.rglob("*.json")) + sorted(comnet.rglob("*.csv")):
            if f.name == "environment.json" or f.stat().st_size == 0:
                continue
            records.append(base_record(
                dataset="(per-record)", model_id="(per-record)", model_family="streaming",
                execution_path="scripts/run_comnet_e2e_streaming.py (measured end-to-end pipeline)",
                hardware_id=hardware_id, raw_artefact_path=str(f.relative_to(CODE)),
                summary_artefact_path=str(f.relative_to(CODE)),
                timestamp=mtime_iso(f), status="canonical"))

    out_json = CODE / "results_manifest.json"
    out_csv = CODE / "results_manifest.csv"
    out_json.write_text(json.dumps({
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "git_revision": None,
        "hardware_id": hardware_id,
        "record_count": len(records),
        "records": records}, indent=1))
    cols = list(base_record().keys())
    with out_csv.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in records:
            flat = dict(r)
            for k in ("dataset_version_checksum", "hyperparameters", "consumed_by"):
                if isinstance(flat.get(k), (dict, list)):
                    flat[k] = json.dumps(flat[k], separators=(",", ":"))
            w.writerow(flat)
    print(f"[manifest] {len(records)} records -> {out_json.name}, {out_csv.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
