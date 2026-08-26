#!/usr/bin/env python3
"""Build the published-results registry: the single machine-readable
source of truth mapping every publication item (main and supplement)
to its source artefacts, generation script, populations, fitted-model
identities, seeds, workload mode, and uncertainty method.

Outputs
  results/published_results_registry.json
  results/final_submission_audit/publication_inventory.csv

Experiment groups are kept strictly separate; results from different
fitted artefacts are never joined merely because they share a
model-family name.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

CODE = Path(__file__).resolve().parents[2]
PAPER = Path(__import__("os").environ.get("AIIDS_PAPER_DIR") or CODE / "outputs" / "paper")
OUT_JSON = CODE / "results/published_results_registry.json"
OUT_CSV = CODE / "results/final_submission_audit/publication_inventory.csv"

SIX = ["logistic_regression", "decision_tree", "random_forest",
       "xgboost", "lightgbm", "catboost"]


def sha12(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:12]


def art(rel: str) -> dict:
    p = CODE / rel
    return {"path": rel, "exists": p.exists(),
            "sha256_12": sha12(p) if p.exists() else None}


# ---------------------------------------------------------------- groups
def experiment_groups() -> dict:
    """The distinct experiment groups; every publication item cites one."""
    return {
        "detection_quality_canonical": {
            "description": "Historical canonical framework runs; per-window "
                           "prediction CSVs; recomputed metrics.",
            "fitted_artifact_id": "framework-bundle per (dataset, model)",
            "artifacts": [art("results/comnet/detection_quality/cells.csv"),
                          art("results/comnet/detection_quality/bootstrap_ci.csv")],
            "uncertainty": {"method": "row-level percentile bootstrap",
                            "resampling_unit": "row", "n_resamples": 2000,
                            "seed": 20260813,
                            "caveat": "optimistic under temporal dependence; "
                                      "no capture metadata in prediction "
                                      "artefacts (incl. UNSW-MG24)"},
        },
        "detection_quality_standalone": {
            "description": "Capped standalone backfill cells (20k train / "
                           "15k eval) + modified Anomaly Transformer; "
                           "status='standalone' in cells.csv; excluded from "
                           "ranking; UNSW-NB15 benign label 'normal' "
                           "canonicalised to 'benign' at metric time.",
            "fitted_artifact_id": "standalone per (dataset, model)",
            "artifacts": [art("results/comnet/detection_quality/cells.csv")],
            "uncertainty": {"method": "row-level percentile bootstrap",
                            "resampling_unit": "row", "n_resamples": 2000,
                            "seed": 20260813},
        },
        "causal_ablation": {
            "description": "Freshly fitted evaluation-harness configurations "
                           "(seed 42), Mirai legacy/causal windows, "
                           "protocols L-L/L-C/C-C/C-L.",
            "fitted_artifact_id": "harness-fit seed42 per (protocol, model)",
            "seed": 42,
            "artifacts": [art("results/cn_revision/processed/causal_ablation.csv"),
                          art("results/cn_revision/processed/causal_fpr_detail.csv")],
            "uncertainty": {"method": "time-block percentile bootstrap "
                                      "(1-s blocks) + one-sided 95% "
                                      "exact-binomial upper bound for "
                                      "zero-FP cells",
                            "resampling_unit": "1-s time block",
                            "n_resamples": 2000, "n_blocks": 11},
        },
        "openloop_canonical": {
            "description": "Canonical open-loop campaign: separate pinned "
                           "producer process, non-blocking tail-drop, exact "
                           "per-event accounting; modes "
                           "window_open_loop_replay and pcap_full_pipeline; "
                           "1,626 runs.",
            "fitted_artifact_id": "streaming bundle per (dataset, model)",
            "artifacts": [art("results/cn_revision/processed/openloop_aggregate.csv"),
                          art("results/cn_revision/processed/openloop_runs.csv")],
            "n_runs_expected": 1626,
            "uncertainty": {"method": "across-repeat 95% CI (t-based)",
                            "resampling_unit": "repeat",
                            "n_repeats": "5 (unbatched/burst), 3 (batch grid)"},
        },
        "dual_trigger_batching": {
            "description": "Timeout-aware dual-trigger micro-batching grid "
                           "(subset of the canonical open-loop campaign; "
                           "Mirai, 4 ensembles, B in {8..512} x Tmax in "
                           "{1,5,10,50} ms, 3 repeats).",
            "artifacts": [art("results/cn_revision/processed/openloop_aggregate.csv")],
            "selection_rule": "completion>=99% -> min p99; ties: smaller B, "
                              "then smaller Tmax; fallback: max completion, "
                              "flagged *",
        },
        "producer_coupled_baseline": {
            "description": "NON-CANONICAL baseline: in-process producer "
                           "thread, size-only batching. No main-paper result "
                           "derives from it.",
            "artifacts": [art("results/comnet/e2e_aggregate.csv")],
        },
        "parser_bench": {
            "description": "PCAP decode benchmark, labelled parser modes.",
            "artifacts": [art("results/comnet/parser_bench.csv")],
            "uncertainty": {"method": "across-repeat 95% CI",
                            "resampling_unit": "repeat", "n_repeats": 10},
        },
        "ranking": {
            "description": "Friedman/Nemenyi over canonical cells only.",
            "artifacts": [art("results/comnet/ranking/ranking.json"),
                          art("results/comnet/ranking/nemenyi_full.csv")],
        },
        "multiseed": {
            "description": "Retraining variance, evaluation-harness "
                           "configurations, seeds 42-46, fixed data. NOT "
                           "seed variance of the framework bundles.",
            "seed": "42-46",
            "artifacts": [art("results/comnet/multiseed/multiseed.csv"),
                          art("results/comnet/multiseed/multiseed_summary.csv")],
        },
        "split_audit": {
            "description": "Split-provenance/leakage audit of all corpora.",
            "artifacts": [art("reports/split_leakage_findings.json"),
                          art("results/cn_revision/processed/mg24_provenance.json")],
        },
        "standalone_security_supplementary": {
            "description": "CNS-era standalone analyses (zero-day, cross-"
                           "dataset, adversarial, rare-attack, calibration, "
                           "explainability, domain shift). Aggregate-only "
                           "artefacts; degenerate UNSW-NB15 binary cells "
                           "excluded or marked undefined.",
            "artifacts": [art("results/cns/robustness/robustness.csv"),
                          art("results/cns/rare_attack/rare-attack.csv"),
                          art("results/cns/calibration/calibration.csv"),
                          art("results/cns/zero_day/summary.json"),
                          art("results/cn/domain_shift/domain_shift.csv")],
        },
        "analytical_placement": {
            "description": "ANALYTICAL placement budgets (measured per-stage "
                           "cost + assumed transport delays); no SDN/NFV/P4 "
                           "hardware execution.",
            "artifacts": [art("results/cn_final/placement_sensitivity.csv")],
        },
    }


# ------------------------------------------------------- publication items
def publication_items() -> list[dict]:
    """One entry per main/supplement table and figure."""
    T = "paper/tables_generated"
    gct = "scripts/generate_comnet_tables.py"
    gcs = "scripts/generate_comnet_supp_tables.py"
    gcr = "scripts/generate_cn_rev_tables.py"
    gcf = "scripts/generate_cn_final_tables.py"
    gcn = "scripts/generate_cns_tables.py"
    mk = lambda item, tex, script, group, **kw: dict(
        publication_item=item, tex=tex, generation_script=script,
        experiment_group=group, **kw)
    return [
        mk("main:T1_relwork", f"{T}/t_relwork.tex",
           "scripts/generate_comnet_relwork_table.py", "n/a",
           note="capability comparison, no measured values"),
        mk("main:T2_parser", f"{T}/t_parser_bench.tex", gct, "parser_bench",
           dataset="mirai+unsw-mg24 traces", workload_mode="offline decode"),
        mk("main:T3_causal_audit", f"{T}/t_causal_audit.tex", gcr,
           "split_audit", dataset="mirai",
           source="results/cn_revision/processed/causal_window_audit.json"),
        mk("main:T4_causal_ablation", f"{T}/t_causal_ablation.tex", gcr,
           "causal_ablation", dataset="mirai",
           evaluation_population="legacy n=9331 (benign 8583) / causal "
                                 "n=4870 (benign 1200)",
           models=SIX, seed=42),
        mk("main:T5_openloop_validity", f"{T}/t_openloop_workload.tex", gcr,
           "openloop_canonical", workload_mode="window_open_loop_replay"),
        mk("main:T6_capacity", f"{T}/t_capacity.tex", gcr,
           "openloop_canonical", workload_mode="window_open_loop_replay",
           evaluation_population="queue 1024, batch 1, 5 repeats"),
        mk("main:T7_queue_accounting", f"{T}/t_queue_accounting.tex", gcr,
           "openloop_canonical", workload_mode="window_open_loop_replay"),
        mk("main:T8_full_pipeline", f"{T}/t_pipe.tex", gcr,
           "openloop_canonical", workload_mode="pcap_full_pipeline"),
        mk("main:T9_burst", f"{T}/t_burst.tex", gcr, "openloop_canonical",
           workload_mode="window_open_loop_replay (deterministic ON/OFF)"),
        mk("main:T10_batch_timeout", f"{T}/t_batch_timeout.tex", gcr,
           "dual_trigger_batching", workload_mode="window_open_loop_replay"),
        mk("main:T11_datasets", f"{T}/t_datasets.tex", gcs, "split_audit"),
        mk("main:F1_pipeline", "paper/figures/...", "static diagram", "n/a"),
        mk("main:F2_cd_ranks", "paper/figures_generated/fig_cd_ranks.pdf",
           gcr, "ranking"),
        mk("main:F3_pareto", "paper/figures_generated/fig_pareto_v2.pdf",
           gcr, "openloop_canonical+causal_ablation+detection_quality_canonical",
           pairing="Mirai: quality and latency from the SAME fitted C-C "
                   "harness bundle (artefact-identical). UNSW-MG24: quality "
                   "from the canonical framework run, latency from the "
                   "streaming bundle of the same model configuration "
                   "(distinct fitted artefacts; declared in caption)."),
        mk("supp:S1_dq_main", f"{T}/t_detection_quality.tex", gct,
           "detection_quality_canonical"),
        mk("supp:S2_dq_full", f"{T}/s_detection_quality_full.tex", gcs,
           "detection_quality_canonical+detection_quality_standalone"),
        mk("supp:S3_bootstrap", f"{T}/s_bootstrap_ci.tex", gcs,
           "detection_quality_canonical+detection_quality_standalone"),
        mk("supp:S4_multiseed", f"{T}/s_multiseed.tex", gcs, "multiseed"),
        mk("supp:S5_nemenyi", f"{T}/s_nemenyi_full.tex", gcs, "ranking"),
        mk("supp:S6_openloop_full", f"{T}/s_openloop_full.tex", gcr,
           "openloop_canonical"),
        mk("supp:S7_batch_full", f"{T}/s_batch_full.tex", gcr,
           "dual_trigger_batching"),
        mk("supp:S8_baseline_grid", f"{T}/s_streaming_full.tex", gcs,
           "producer_coupled_baseline"),
        mk("supp:S9_mb_analytical", f"{T}/s_microbatch_analytical.tex", gcs,
           "producer_coupled_baseline"),
        mk("supp:S10_parser_full", f"{T}/s_parser_full.tex", gcs,
           "parser_bench"),
        mk("supp:S11_split_audit", f"{T}/s_split_audit.tex", gcs,
           "split_audit"),
        mk("supp:S12_causal_cl", f"{T}/s_causal_cl.tex", gcr,
           "causal_ablation"),
        mk("supp:S13_mg24_prov", f"{T}/t_mg24_provenance.tex",
           "results/cn_revision/tables (mg24_audit.py)", "split_audit"),
        mk("supp:S14-S20_standalone",
           "paper/cn_final/tables/*.tex + paper/cn/tables/table_domain_shift.tex",
           gcn + " + scripts/generate_cn_tables.py",
           "standalone_security_supplementary"),
        mk("supp:S21_placement",
           "paper/cn_final/tables/table_placement_sensitivity.tex", gcf,
           "analytical_placement"),
        mk("supp:S22_environment", f"{T}/s_environment.tex", gcs, "n/a"),
    ]


def main() -> int:
    groups = experiment_groups()
    items = publication_items()
    # verification status: all cited artefacts must exist
    for it in items:
        gs = [g for g in str(it["experiment_group"]).split("+")
              if g in groups]
        missing = [a["path"] for g in gs
                   for a in groups[g]["artifacts"] if not a["exists"]]
        it["verification_status"] = ("verified" if not missing
                                     else f"MISSING:{missing}")
    reg = {
        "generated_by": "scripts/final_submission/build_registry.py",
        "experiment_groups": groups,
        "publication_items": items,
        "headline_values": json.loads(
            (PAPER / "tables_generated/values.json").read_text())
        if (PAPER / "tables_generated/values.json").exists() else {},
    }
    OUT_JSON.write_text(json.dumps(reg, indent=1))
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for it in items:
        gs = [g for g in str(it["experiment_group"]).split("+")
              if g in groups]
        rows.append({
            "publication_item": it["publication_item"],
            "source_artifact": "; ".join(a["path"] for g in gs
                                         for a in groups[g]["artifacts"]),
            "generation_script": it["generation_script"],
            "dataset": it.get("dataset", ""),
            "evaluation_population": it.get("evaluation_population", ""),
            "model_family": ",".join(it.get("models", [])) or "see group",
            "model_configuration_id": it.get("experiment_group"),
            "fitted_artifact_id": "; ".join(
                str(groups[g].get("fitted_artifact_id", "")) for g in gs),
            "random_seed": it.get("seed",
                                  "; ".join(str(groups[g].get("seed", ""))
                                            for g in gs)),
            "workload_mode": it.get("workload_mode", ""),
            "metric": "see table header",
            "point_estimate": "see tex/artefact",
            "uncertainty_method": "; ".join(
                str(groups[g].get("uncertainty", {}).get("method", ""))
                for g in gs),
            "resampling_unit": "; ".join(
                str(groups[g].get("uncertainty", {}).get("resampling_unit",
                                                         "")) for g in gs),
            "number_of_resamples": "; ".join(
                str(groups[g].get("uncertainty", {}).get("n_resamples", ""))
                for g in gs),
            "number_of_repeats": "; ".join(
                str(groups[g].get("uncertainty", {}).get("n_repeats", ""))
                for g in gs),
            "verification_status": it["verification_status"],
        })
    pd.DataFrame(rows).to_csv(OUT_CSV, index=False)
    bad = [r for r in rows if r["verification_status"] != "verified"]
    print(f"[registry] {len(items)} items, {len(groups)} groups -> "
          f"{OUT_JSON}")
    print(f"[registry] inventory -> {OUT_CSV}")
    if bad:
        for b in bad:
            print(f"[registry] UNVERIFIED: {b['publication_item']} "
                  f"{b['verification_status']}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
