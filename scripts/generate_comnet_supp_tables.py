#!/usr/bin/env python3
"""Generate supplementary tables (S-series) and the remaining main-paper
tables (datasets, hardware) from verified artefacts."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parents[1]
PAPER = Path(__import__("os").environ.get("AIIDS_PAPER_DIR") or CODE / "outputs" / "paper")
TAB = PAPER / "tables_generated"
RES = CODE / "results" / "comnet"

sys.path.insert(0, str(CODE))
from scripts.generate_comnet_tables import (DS_LABEL, MODEL_LABEL, SIX,  # noqa: E402
                                            fmt)


def longtable(name: str, caption: str, label: str, colspec: str,
              header: str, body: list[str], notes: str = "",
              font: str = "footnotesize"):
    tex = ["% AUTO-GENERATED — do not edit",
           f"{{\\{font}\\setlength{{\\tabcolsep}}{{3pt}}",
           f"\\begin{{longtable}}{{{colspec}}}",
           f"\\caption{{{caption}}}\\label{{{label}}}\\\\",
           "\\toprule", header + " \\\\", "\\midrule", "\\endfirsthead",
           "\\toprule", header + " \\\\", "\\midrule", "\\endhead"]
    tex += [l + " \\\\" for l in body]
    tex += ["\\bottomrule", "\\end{longtable}"]
    if notes:
        tex += [f"\\par{{\\scriptsize {notes}}}"]
    tex += ["}", ""]
    (TAB / f"{name}.tex").write_text("\n".join(tex))
    print(f"[supp] {name}.tex ({len(body)} rows)")


def s_detection_quality_full():
    p = RES / "detection_quality" / "cells.csv"
    if not p.exists():
        return
    df = pd.read_csv(p)
    body = []
    for _, r in df.sort_values(["dataset", "model_id"]).iterrows():
        body.append(
            f"{DS_LABEL.get(r.dataset, r.dataset)} & "
            f"{MODEL_LABEL.get(r.model_id, r.model_id)} & {r.status} & "
            f"{r.n_test_windows:,} & {fmt(r.macro_f1_pct)} & "
            f"{fmt(r.macro_precision_pct)} & {fmt(r.macro_recall_pct)} & "
            f"{fmt(r.worst_class_recall_pct, 1)} & {fmt(r.bin_f1_pct)} & "
            f"{fmt(r.bin_fpr_pct)} & {fmt(r.bin_fnr_pct)} & "
            f"{fmt(r.auroc, 3) if pd.notna(r.auroc) else '--'}")
    longtable(
        "s_detection_quality_full",
        "Full detection quality, all model identities and datasets. "
        "Status 'standalone' = produced outside the canonical framework "
        "path at capped budgets (20k train / 15k eval; not tuned "
        "baselines). Multiclass metrics are support-masked macro (\\%); "
        "binary metrics are benign-vs-attack (\\%).",
        "tab:s_dq_full", "lllrrrrrrrrr",
        "Dataset & Model & Status & $n$ & mF1 & mPrec & mRec & WorstR & "
        "bF1 & FPR & FNR & AUROC", body)


def s_bootstrap_ci():
    p = RES / "detection_quality" / "bootstrap_ci.csv"
    if not p.exists():
        return
    df = pd.read_csv(p)
    body = []
    for _, r in df.sort_values(["dataset", "model_id"]).iterrows():
        body.append(
            f"{DS_LABEL.get(r.dataset, r.dataset)} & "
            f"{MODEL_LABEL.get(r.model_id, r.model_id)} & "
            f"{fmt(r.macro_f1_point_pct)} & "
            f"[{fmt(r.macro_f1_ci95_lo_pct)}, {fmt(r.macro_f1_ci95_hi_pct)}] & "
            f"{fmt(r.bin_f1_boot_mean_pct)} & "
            f"[{fmt(r.bin_f1_ci95_lo_pct)}, {fmt(r.bin_f1_ci95_hi_pct)}] & "
            f"{fmt(r.bin_fpr_boot_mean_pct)} & "
            f"[{fmt(r.bin_fpr_ci95_lo_pct)}, {fmt(r.bin_fpr_ci95_hi_pct)}]")
    longtable(
        "s_bootstrap_ci",
        "Bootstrap uncertainty (2{,}000 row-level resamples, seed "
        "20260813). Point estimates and intervals derive from the same "
        "per-window artefact; support-masked macro convention throughout.",
        "tab:s_bootstrap", "llcccccc",
        "Dataset & Model & mF1 pt & mF1 95\\%CI & bF1 mean & bF1 95\\%CI & "
        "FPR mean & FPR 95\\%CI", body)


def s_multiseed():
    p = RES / "multiseed" / "multiseed_summary.csv"
    if not p.exists():
        return
    df = pd.read_csv(p)
    body = [f"{DS_LABEL.get(r.dataset, r.dataset)} & "
            f"{MODEL_LABEL.get(r.model_id, r.model_id)} & {int(r.n_seeds)} & "
            f"{fmt(r.macro_f1_mean)} & {fmt(r.macro_f1_std, 3)} & "
            f"{fmt(r.bin_f1_mean)} & {fmt(r.bin_f1_std, 3)}"
            for _, r in df.iterrows()]
    longtable(
        "s_multiseed",
        "Retraining variance of the evaluation-harness configurations: "
        "five deterministic seeds (42--46), fixed training data "
        "(initialization/algorithmic randomness only --- distinct from "
        "bootstrap resampling of training rows). These are freshly "
        "fitted evaluation-harness models (the same fitting path as the "
        "causal-ablation L-L configurations; seed-42 Mirai values match "
        "that table exactly), NOT the historical framework bundles of "
        "the detection-quality tables --- this table therefore measures "
        "seed sensitivity of the harness configuration, not seed "
        "variance around the framework point estimates, and the two "
        "must not be compared cell-to-cell. Deterministic learners "
        "legitimately show $\\approx$0 variance.",
        "tab:s_multiseed", "llrrrrr",
        "Dataset & Model & Seeds & mF1 mean & mF1 sd & bF1 mean & bF1 sd",
        body)


def s_nemenyi():
    p = RES / "ranking" / "nemenyi_full.csv"
    if not p.exists():
        return
    df = pd.read_csv(p)
    body = [f"{MODEL_LABEL.get(r.model_a, r.model_a)} & "
            f"{MODEL_LABEL.get(r.model_b, r.model_b)} & "
            f"{fmt(r.rank_diff)} & "
            f"{'yes' if r['significant_nemenyi_0.05'] else 'no'}"
            for _, r in df.sort_values("rank_diff", ascending=False).iterrows()]
    d = json.loads((RES / "ranking" / "ranking.json").read_text())
    longtable(
        "s_nemenyi_full",
        f"All pairwise Nemenyi comparisons (CD$_{{0.05}}$ = "
        f"{d['nemenyi_critical_difference_0.05']:.2f}, "
        f"{d['n_datasets']} datasets).",
        "tab:s_nemenyi", "llcc",
        "Model A & Model B & $|\\Delta$rank$|$ & Significant", body)


def s_streaming_full():
    p = RES / "e2e_aggregate.csv"
    if not p.exists():
        return
    df = pd.read_csv(p)
    df["offered_rate_target_wps"] = pd.to_numeric(
        df["offered_rate_target_wps"], errors="coerce")
    for c in ("accel", "queue_capacity", "batch_size"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    body = []
    for _, r in df.iterrows():
        rate = (f"{int(r.offered_rate_target_wps):,}"
                if pd.notna(r.offered_rate_target_wps) else "trace")
        body.append(
            f"{DS_LABEL.get(r.dataset, r.dataset)} & "
            f"{MODEL_LABEL.get(r.model, r.model)} & {r['mode']} & {rate} & "
            f"{fmt(pd.to_numeric(r.get('accel'), errors='coerce'), 0)} & "
            f"{int(r.queue_capacity) if pd.notna(r.queue_capacity) else '--'} & "
            f"{int(r.batch_size) if pd.notna(r.batch_size) else 1} & "
            f"{fmt(r.get('offered_rate_achieved_wps_mean'), 0)} & "
            f"{fmt(r.get('achieved_rate_wps_mean'), 0)} & "
            f"{fmt(100*pd.to_numeric(r.get('queue_drop_ratio_mean'), errors='coerce'), 2)} & "
            f"{fmt(100*pd.to_numeric(r.get('miss_10ms_mean'), errors='coerce'), 2)} & "
            f"{fmt(r.get('lat_e2e_p50_ms_mean'))} & "
            f"{fmt(r.get('lat_e2e_p99_ms_mean'))} & "
            f"{fmt(r.get('lat_e2e_p999_ms_mean'))} & "
            f"{fmt(r.get('queue_max_backlog_mean'), 0)} & "
            f"{fmt(r.get('queue_residual_backlog_mean'), 0)} & "
            f"{int(r.get('measured_events_mean', 0) or 0):,} & "
            f"{int(r.n_repeats)}")
    longtable(
        "s_streaming_full",
        "NON-CANONICAL BASELINE: complete grid of the in-process "
        "producer-thread campaign (producer and inference share one "
        "process; size-only batching, no timeout; means across repeats; "
        "CIs in the machine-readable artefacts). Retained solely as the "
        "baseline whose producer/inference coupling artefacts (e.g.\\ "
        "non-monotonic completion cells) motivated the separate-process "
        "open-loop protocol of the main paper; no main-paper result "
        "derives from these cells. Queue drop \\% and 10\\,ms "
        "deadline-miss \\% are separate columns; 'trace' rate = original "
        "timestamps at the stated acceleration.",
        "tab:s_streaming_full", "lllrrrrrrrrrrrrrrr",
        "Dataset & Model & Mode & Rate & Acc & Qcap & B & Off.\\ w/s & "
        "Srv.\\ w/s & Drop\\% & Miss10\\% & p50 & p99 & p99.9 & MaxBk & "
        "ResBk & Events & Rep", body, font="tiny")


def s_microbatch_analytical():
    p = RES / "e2e_aggregate.csv"
    if not p.exists():
        return
    df = pd.read_csv(p)
    g = df[(df["mode"] == "rate") & (df.dataset == "mirai") &
           (df.batch_size.isin([8, 32, 128, 512])) &
           (df.queue_capacity == 1024)]
    if g.empty:
        return
    body = []
    for _, r in g.sort_values(["model", "offered_rate_target_wps",
                               "batch_size"]).iterrows():
        R = float(r.offered_rate_target_wps)
        B = int(r.batch_size)
        ana_mean = (B - 1) / (2 * R) * 1000.0
        ana_worst = (B - 1) / R * 1000.0
        meas = pd.to_numeric(r.get("lat_queue_wait_p99_ms_mean"),
                             errors="coerce")
        body.append(
            f"{MODEL_LABEL.get(r.model, r.model)} & {int(R):,} & {B} & "
            f"{fmt(ana_mean, 1)} & {fmt(ana_worst, 1)} & {fmt(meas, 1)} & "
            f"{fmt(meas - ana_worst, 1)}")
    longtable(
        "s_microbatch_analytical",
        "SIZE-ONLY BATCHING BASELINE (from the in-process producer "
        "campaign of the previous table; no timeout trigger --- a batch "
        "is served only when full): measured accumulation+queueing "
        "delay (queue-wait p99) vs the analytical accumulation "
        "reference $(B{-}1)/2R$ (mean) and $(B{-}1)/R$ (worst case). "
        "The residual column includes queueing beyond accumulation; "
        "disagreements are reported, not adjusted. The canonical "
        "dual-trigger (timeout-aware) grid is in the batching section "
        "below.",
        "tab:s_mb_ana", "lrrrrrr",
        "Model & Rate w/s & B & Ana.\\ mean ms & Ana.\\ worst ms & "
        "Meas.\\ qwait p99 ms & Residual ms", body)


def s_parser_full():
    p = RES / "parser_bench.csv"
    if not p.exists():
        return
    df = pd.read_csv(p)
    body = [f"{str(r.trace).replace('_', '-')} & "
            f"{str(r.container).replace('_', '-')} & "
            f"\\texttt{{{str(r['mode']).replace('_', '\\_')}}} & {r.cache} & "
            f"{int(r.repeats)} & {int(r.packets):,} & "
            f"{fmt(r.mean_ns_per_packet/1000.0)} & "
            f"{r.throughput_pkts_per_sec_mean:,.0f} & "
            f"{fmt(pd.to_numeric(r.get('throughput_pkts_per_sec_ci95_lo'), errors='coerce'), 0)}"
            f"--{fmt(pd.to_numeric(r.get('throughput_pkts_per_sec_ci95_hi'), errors='coerce'), 0)}"
            for _, r in df.iterrows() if "error" not in df.columns or pd.isna(r.get("error"))]
    longtable(
        "s_parser_full",
        "Full parser benchmark: all modes, cold and warm cache, with "
        "across-repeat 95\\% CI of throughput.",
        "tab:s_parser_full", "lllcrrrrr",
        "Trace & Container & Mode & Cache & Rep & Packets & $\\mu$s/pkt & "
        "pkt/s & 95\\% CI", body, font="scriptsize")


def s_split_audit():
    """Split-provenance and leakage audit summary (Table S9).

    All values come from reports/split_leakage_findings.json, the same
    artefact behind the main-paper dataset table. 'NA' marks a
    mathematically inapplicable cell (prior TV without subsampling),
    never a missing computation.
    """
    p = CODE / "reports" / "split_leakage_findings.json"
    if not p.exists():
        return
    d = json.loads(p.read_text())
    body = []
    for ds, v in d.get("datasets", {}).items():
        if not isinstance(v, dict):
            continue
        official = "yes" if v.get("provenance", {}).get("official_split") \
            else "no"
        cross = v["exact"]["cross_test_pct"]
        near = v["near"]["cross_test_pct"]
        bd = v.get("bucket_distortion")
        tv = (fmt(bd["total_variation_distance"], 3)
              if isinstance(bd, dict) else "NA")
        body.append(
            f"{DS_LABEL.get(ds, ds)} & {official} & "
            f"{len(v.get('zero_shot_classes', []))} & "
            f"{fmt(cross, 1)} & {fmt(near, 1)} & {tv}")
    if not body:
        return
    longtable(
        "s_split_audit",
        "Split-provenance and leakage audit summary, computed by the "
        "released audit script from the prepared splits (full "
        "per-dataset report, including grouping-metadata availability "
        "and per-class leakage, in the release artefacts). "
        "0-shot cls = classes present only in the test partition. "
        "Dup\\% / NearDup\\% = exact / near (rounded-feature) duplicate "
        "rate of test rows against the training partition. Prior TV = "
        "total-variation distance between the subsampled and full "
        "training class priors; NA where no per-class capping was "
        "applied (no subsample exists, so the quantity is undefined). "
        "The UNSW-MG24 row uses this table's full-precision definition "
        "on the prepared split; the separate capture-provenance audit "
        "reports a higher 79.9\\% rate under its coarser 2-decimal "
        "matching definition on stride-sampled per-capture rows --- "
        "the two figures measure different quantities and populations "
        "and are not in conflict.",
        "tab:s_split_audit", "llcrrr",
        "Dataset & Official split & 0-shot cls & "
        "Dup\\% & NearDup\\% & Prior TV", body)


def s_environment():
    envs = list(RES.glob("**/parser_bench_env.json")) + \
        sorted((RES / "e2e").glob("*.json"))[:1]
    body = []
    for f in envs[:2]:
        try:
            d = json.loads(f.read_text())
            e = d.get("environment", d)
            cpu = str(e.get('cpu_model', '?')).replace('Intel(R) Core(TM) ', '').replace(' CPU @ ', ' @ ')
            body.append(
                "measurement host & " f"{cpu} & "
                f"{e.get('cpu_physical_cores', '?')}/"
                f"{e.get('cpu_logical_cores', '?')} & "
                f"{int(e.get('ram_total_bytes', 0)/2**30)}\\,GiB & "
                f"{e.get('os', '?')} & "
                f"{e.get('packages', {}).get('sklearn', '?')} & "
                f"{e.get('packages', {}).get('numpy', '?')}")
            break
        except Exception:
            continue
    if not body:
        return
    longtable(
        "s_environment",
        "Measurement environment (full per-cell records, including BLAS "
        "configuration, core pinning, governor state, load average, and "
        "command lines, are stored with every artefact).",
        "tab:s_environment", "lllllll",
        "Host & CPU & Cores P/L & RAM & OS & sklearn & numpy", body,
        font="scriptsize")


def t_datasets_main():
    """Main-paper dataset summary from cells.csv + split-audit artefacts.

    Caveat numbers (duplication rates, zero-shot class counts) are
    injected from reports/split_leakage_findings.json and the MG24
    provenance audit -- the same artefacts behind the supplementary
    split-audit table -- never hand-entered.
    """
    p = RES / "detection_quality" / "cells.csv"
    sp = CODE / "reports" / "split_leakage_findings.json"
    mg = CODE / "results/cn_revision/processed/mg24_provenance.json"
    if not p.exists() or not sp.exists():
        return
    df = pd.read_csv(p)
    sd = json.loads(sp.read_text())["datasets"]
    mg24_dup = json.loads(mg.read_text())["dup_check"][
        "test_windows_dup_in_train_pct_aggregate"] if mg.exists() else None
    from scripts.generate_comnet_tables import write_table

    def x(ds):  # exact cross-partition duplication %, from the audit
        return sd[ds]["exact"]["cross_test_pct"]

    caveat = {
        "mirai": f"test $\\subset$ train time-range; {x('mirai'):.1f}\\% "
                 "cross-dup (memorisation)",
        "nsl-kdd": "official split; "
                   f"{len(sd['nsl-kdd']['zero_shot_classes'])} "
                   "test-only classes",
        "unsw-nb15": f"official split; {x('unsw-nb15'):.1f}\\% cross-dup",
        "unsw-mg24": "capture-grouped, file-disjoint (this work), but "
                     f"{mg24_dup:.1f}\\% of test windows have a 2-decimal "
                     "feature duplicate in training; shared lab hosts, "
                     "overlapping benign periods, capture-level labels "
                     "(supplement)",
        "ton-iot": f"local row split; {x('ton-iot'):.1f}\\% cross-dup",
        "cicids2017": f"row split over merged days; {x('cicids2017'):.1f}\\% "
                      "cross-dup; label defect",
        "cicids2018": f"row split over merged days; {x('cicids2018'):.1f}\\% "
                      "cross-dup; capped",
        "ciciot2023": f"row split; {x('ciciot2023'):.1f}\\% cross-dup; capped",
    }
    body = []
    for ds in DS_LABEL:
        sub = df[(df.dataset == ds) & (df.status == "canonical")]
        if sub.empty:
            continue
        n = int(sub.n_test_windows.max())
        body.append(f"{DS_LABEL[ds]} & {n:,} & {len(sub)} & "
                    f"{caveat.get(ds, '')}")
    write_table(
        "t_datasets",
        "Evaluated corpora: test-partition size (windows/flows), number "
        "of canonical model cells, and audited split caveats (values "
        "from the split-audit artefacts; full audit in the supplement). "
        "Detection scores on corpora with heavy cross-partition "
        "duplication --- including the capture-grouped UNSW-MG24 split "
        "--- support within-benchmark relative comparison, not "
        "independent deployment generalisation.",
        "tab:datasets", "lrrp{6.2cm}",
        "Dataset & Test rows & Cells & Split caveat", body)


def main() -> int:
    TAB.mkdir(parents=True, exist_ok=True)
    s_detection_quality_full()
    s_bootstrap_ci()
    s_multiseed()
    s_nemenyi()
    s_streaming_full()
    s_microbatch_analytical()
    s_parser_full()
    s_split_audit()
    s_environment()
    t_datasets_main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
