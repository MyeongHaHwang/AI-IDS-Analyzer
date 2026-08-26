#!/usr/bin/env python3
"""Generate revision-2 manuscript tables/figures from validated files.

  t_causal_audit.tex      legacy vs causal window audit (§13.1)
  t_causal_ablation.tex   L-L / L-C / C-C (/C-L) quality table (§13.2)
  t_openloop_workload.tex offered-vs-achieved + producer lateness (§13.3)
  t_queue_accounting.tex  exact accounting under overload (§13.4)
  t_batch_timeout.tex     dual-trigger micro-batching (§13.5)
  fig_producer_lateness.pdf, fig_quality_vs_rate.pdf, fig_cd_ranks.pdf
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parents[1]
REV = CODE / "results" / "cn_revision"
PAPER = Path(__import__("os").environ.get("AIIDS_PAPER_DIR") or CODE / "outputs" / "paper")
TAB = PAPER / "tables_generated"
FIG = PAPER / "figures_generated"

sys.path.insert(0, str(CODE))
from scripts.generate_comnet_tables import MODEL_LABEL, fmt, write_table  # noqa: E402


def t_causal_audit():
    a = json.loads((REV / "processed/causal_window_audit.json").read_text())
    L, C = a["legacy"], a["causal_v2"]
    rows = [
        ("Train windows", f"{L['train_windows']:,}", f"{C['train_windows']:,}"),
        ("Test windows", f"{L['test_windows']:,}", f"{C['test_windows']:,}"),
        ("Empty (phantom) train windows",
         f"{L['train_phantom']:,} ({100*L['train_phantom']/L['train_windows']:.1f}\\%)",
         f"{C['train_phantom']}"),
        ("Empty (phantom) test windows",
         f"{L['test_phantom']:,} ({100*L['test_phantom']/L['test_windows']:.1f}\\%)",
         f"{C['test_phantom']}"),
        ("Benign share of test", f"{100*L['test_class_dist']['benign']/L['test_windows']:.1f}\\%",
         f"{100*C['test_class_dist']['benign']/C['test_windows']:.1f}\\%"),
        ("Train$\\rightarrow$test exact-dup rate",
         f"{L['train_test_exact_dup_pct']:.1f}\\%",
         f"{C['train_test_exact_dup_pct']:.1f}\\%"),
    ]
    body = [f"{n} & {l} & {c}" for n, l, c in rows]
    write_table(
        "t_causal_audit",
        "Mirai window-construction audit: legacy batch builder versus the "
        "causal builder (v2: half-open $[S, S{+}L)$ windows, emission only "
        "at window end, no empty windows). Phantom = window with zero "
        "packets in both directions. The test capture's time range is "
        "nested inside the training capture under both constructions, so "
        "Mirai remains a within-trace diagnostic corpus.",
        "tab:causal_audit", "lrr",
        "Quantity & Legacy (batch) & Causal (v2)", body)


def t_causal_ablation():
    d = pd.read_csv(REV / "processed/causal_ablation.csv")
    d = d[d.protocol != "C-L"]  # diagnostic C-L goes to supplement
    det = pd.read_csv(REV / "processed/causal_fpr_detail.csv").set_index(
        ["protocol", "model"])

    def fpr_cell(p, m, r):
        dd = det.loc[(p, m)]
        if int(dd.fp_count) == 0:
            # percentile block bootstrap degenerates at zero FP: report
            # the observed count and a one-sided exact-binomial
            # sensitivity bound instead of an uninformative [0,0]
            return (f"0/{int(dd.n_benign):,} "
                    f"($\\le${fmt(dd.fpr_exact_upper95_pct, 2)}$^\\dag$)")
        return (f"{fmt(r.bin_fpr_pct, 2)} "
                f"[{fmt(r.get('bin_fpr_lo', float('nan')), 1)},"
                f"{fmt(r.get('bin_fpr_hi', float('nan')), 1)}]")

    body = []
    for m in ("logistic_regression", "decision_tree", "random_forest",
              "xgboost", "lightgbm", "catboost"):
        cells = []
        for p in ("L-L", "L-C", "C-C"):
            r = d[(d.protocol == p) & (d.model == m)].iloc[0]
            cells.append(f"{fmt(r.bin_f1_pct, 1)} "
                         f"[{fmt(r.bin_f1_lo, 1)},{fmt(r.bin_f1_hi, 1)}] & "
                         + fpr_cell(p, m, r))
        body.append(f"{MODEL_LABEL[m]} & " + " & ".join(cells))
    n_te_c = int(d[d.protocol == "C-C"].iloc[0].n_test)
    n_te_l = int(d[d.protocol == "L-L"].iloc[0].n_test)
    nb = int(d.iloc[0].n_time_blocks)
    n_ben_l = int(det.loc[("L-L", "catboost")].n_benign)
    n_ben_c = int(det.loc[("C-C", "catboost")].n_benign)
    write_table(
        "t_causal_ablation",
        "Causal-window ablation on Mirai (binary benign-vs-attack view; "
        f"legacy test $n$={n_te_l:,} eligible rows of 9{{,}}335 raw "
        "(4 malformed 50-field rows excluded: "
        "9{,}335 = 9{,}331 + 4); causal test "
        f"$n$={n_te_c:,}; benign denominators {n_ben_l:,} legacy / "
        f"{n_ben_c:,} causal). Models are freshly fitted "
        "evaluation-harness configurations (seed 42) --- distinct fitted "
        "artefacts from the framework runs of the detection-quality "
        "table. L-L = legacy train/test; L-C = legacy-trained "
        "configurations serving causal windows (train/serve construction "
        "mismatch); C-C = causal retrain and serve. 95\\% CIs from a "
        f"time-block bootstrap (1-s blocks, $n$={nb} blocks, 2{{,}}000 "
        "resamples) --- few blocks on this 10-s trace, hence wide "
        "intervals; overlapping intervals between configurations are not "
        "evidence of equivalence under this low-powered design. "
        "Zero-FP cells show the observed count over the benign "
        "denominator; the percentile block bootstrap degenerates at "
        "zero (every observed block has zero false positives), so "
        "$^\\dag$ gives a one-sided 95\\% exact-binomial upper bound as "
        "an independence-based sensitivity bound --- optimistic under "
        "within-trace temporal dependence, and distinct from the point "
        "estimate. F1 values are not comparable across columns with "
        "different test sets (class priors differ); FPR on benign "
        "windows is the cross-protocol signal.",
        "tab:causal_ablation", "lcccccc",
        "Model & L-L F1 [CI] & FPR\\% & L-C F1 [CI] & FPR\\% & "
        "C-C F1 [CI] & FPR\\%", body, star=True,
        font="tiny", colsep_pt=2.5)


def t_openloop_workload():
    p = REV / "processed/openloop_aggregate.csv"
    if not p.exists():
        return
    d = pd.read_csv(p)
    core = d[(d["mode"] == "window_open_loop_replay") &
             (pd.to_numeric(d.batch_size, errors="coerce") == 1) &
             (pd.to_numeric(d.queue_capacity, errors="coerce") == 1024)]
    if core.empty:
        return
    body = []
    for ds in ("mirai", "unsw-mg24"):
        sub = core[core.dataset == ds]
        for rate in (500, 1000, 2000, 5000, 10000):
            g = sub[pd.to_numeric(sub.target_rate_wps,
                                  errors="coerce") == rate]
            if g.empty:
                continue
            ach = g["achieved_attempt_rate_wps_mean"]
            body.append(
                f"{ds} & {rate:,} & {fmt(ach.mean(), 1)} & "
                f"{fmt(100*abs(ach.mean()-rate)/rate, 3)} & "
                f"{fmt(1e3*g['late_p50_mean'].mean(), 1)} & "
                f"{fmt(1e3*g['late_p99_mean'].mean(), 1)} & "
                f"{fmt(g['late_severely_late_pct_gt5ms_mean'].mean(), 3)} & "
                f"{'yes' if g['producer_ok_all'].all() else 'NO'}")
    write_table(
        "t_openloop_workload",
        "Open-loop producer validity (window replay, queue 1{,}024, "
        "batch 1; means over models and 5 repeats --- the schedule is "
        "identical across models by construction, verified by schedule "
        "hash). Lateness = enqueue-attempt time minus scheduled time.",
        "tab:openloop_workload", "lrrrrrrc",
        "Dataset & Target w/s & Attempt w/s & Dev.\\% & Late p50 "
        "$\\mu$s & p99 $\\mu$s & $>$5\\,ms \\% & Valid", body,
        font="scriptsize", colsep_pt=3.5)


def t_queue_accounting():
    p = REV / "processed/openloop_aggregate.csv"
    if not p.exists():
        return
    d = pd.read_csv(p)
    core = d[(d["mode"] == "window_open_loop_replay") &
             (pd.to_numeric(d.batch_size, errors="coerce") == 1) &
             (d.dataset == "mirai")]
    if core.empty:
        return
    body = []
    for m in ("logistic_regression", "decision_tree", "random_forest",
              "xgboost", "lightgbm", "catboost"):
        for rate in (2000, 10000):
            for cap in (128, 1024, 8192):
                g = core[(core.model == m) &
                         (pd.to_numeric(core.target_rate_wps,
                                        errors="coerce") == rate) &
                         (pd.to_numeric(core.queue_capacity,
                                        errors="coerce") == cap)]
                if g.empty:
                    continue
                r = g.iloc[0]
                body.append(
                    f"{MODEL_LABEL[m]} & {rate:,} & {cap:,} & "
                    f"{fmt(100*r.drop_ratio_mean, 1)} & "
                    f"{fmt(100*r.completion_by_end_ratio_mean, 1)} & "
                    f"{fmt(100*(r.get('final_completion_ratio_mean', np.nan) - r.completion_by_end_ratio_mean), 2)} & "
                    f"{fmt(100*r['missA_100ms_mean'], 1)} & "
                    f"{fmt(r.e2e_p99_ms_mean, 1)}")
    write_table(
        "t_queue_accounting",
        "Exact queue accounting on Mirai (open-loop replay; identities "
        "close exactly per run by construction). Completion is measured "
        "AT the schedule end; drain completions are reported separately "
        "and never merged into the service ratio. Deadline misses are "
        "computed among admitted events.",
        "tab:queue_accounting", "lrrrrrrr",
        "Model & Rate w/s & Qcap & Drop\\% & Compl.@end\\% & "
        "+Drain\\% & MissA@100ms\\% & p99 ms", body, star=True,
        font="scriptsize", colsep_pt=3)


def t_batch_timeout():
    p = REV / "processed/openloop_aggregate.csv"
    if not p.exists():
        return
    d = pd.read_csv(p)
    mb = d[(pd.to_numeric(d.batch_size, errors="coerce") > 1)]
    if mb.empty:
        return
    body = []
    for m in ("random_forest", "xgboost", "lightgbm", "catboost"):
        for rate in (500, 2000, 5000):
            g = mb[(mb.model == m) &
                   (pd.to_numeric(mb.target_rate_wps,
                                  errors="coerce") == rate)]
            if g.empty:
                continue
            # Documented deterministic selection rule (reproduced by the
            # submission validator from the full supplementary grid):
            #   1. eligible = completion-by-end >= 99%
            #   2. among eligible, minimum e2e p99
            #   3. ties broken by smaller batch size, then smaller
            #      timeout (fully deterministic ordering)
            #   4. if no configuration is eligible, the maximum-
            #      completion configuration is shown, flagged with *
            g = g.copy()
            g["batch_timeout_ms"] = pd.to_numeric(g.batch_timeout_ms,
                                                  errors="coerce")
            ok = g[g.completion_by_end_ratio_mean >= 0.99]
            fallback = ok.empty
            pick = (g.sort_values(
                        ["completion_by_end_ratio_mean", "e2e_p99_ms_mean",
                         "batch_size", "batch_timeout_ms"],
                        ascending=[False, True, True, True]).iloc[0]
                    if fallback else
                    ok.sort_values(
                        ["e2e_p99_ms_mean", "batch_size",
                         "batch_timeout_ms"]).iloc[0])
            flag = "$^{*}$" if fallback else ""
            body.append(
                f"{MODEL_LABEL[m]}{flag} & {rate:,} & "
                f"{int(pick.batch_size)}/{fmt(pd.to_numeric(pick.batch_timeout_ms), 0)} & "
                f"{fmt(pick.eff_batch_mean_mean if 'eff_batch_mean_mean' in pick else pick.get('eff_batch_mean_mean', np.nan), 1)} & "
                f"{fmt(pick.get('partial_batch_pct_mean', np.nan), 0)} & "
                f"{fmt(100*pick.completion_by_end_ratio_mean, 1)} & "
                f"{fmt(100*pick['missA_100ms_mean'], 1)} & "
                f"{fmt(pick.e2e_p99_ms_mean, 1)}")
    write_table(
        "t_batch_timeout",
        "Timeout-aware micro-batching (dual trigger: flush at $B$ or "
        "when the oldest pending item waited $T_{\\max}$). The terminal "
        "partial batch at stream end is flushed and classified by its "
        "completion timestamp: post-schedule completions count as drain, "
        "never as completion-by-end (verified against per-event records). "
        "For each (configuration, rate) the selected cell is: completion "
        "$\\geq$99\\% with minimum p99, ties broken by smaller $B$ then "
        "smaller $T_{\\max}$; $^{*}$ marks the fallback (no configuration "
        "reached 99\\%, maximum completion shown). Mirai grid, queue "
        "1{,}024, 3 repeats. Full grid in the supplement.",
        "tab:batch_timeout", "lrrrrrrr",
        "Model & Rate w/s & $B$/$T_{\\max}$ms & Eff.\\ $\\bar{B}$ & "
        "Partial\\% & Compl.@end\\% & MissA@100ms\\% & p99 ms", body,
        star=True, font="scriptsize", colsep_pt=3)


def fig_producer_lateness():
    p = REV / "processed/openloop_runs.csv"
    if not p.exists():
        return
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    d = pd.read_csv(p)
    d = d[(d["mode"] == "window_open_loop_replay") &
          (pd.to_numeric(d.batch_size, errors="coerce") == 1)]
    if d.empty:
        return
    fig, ax = plt.subplots(figsize=(5.4, 3.2))
    for ds, mk in (("mirai", "o"), ("unsw-mg24", "s")):
        g = d[d.dataset == ds].copy()
        g["rate"] = pd.to_numeric(g.target_rate_wps, errors="coerce")
        gg = g.groupby("rate")["late_p99"].agg(["mean", "max"])
        ax.plot(gg.index, gg["mean"] * 1e3, f"-{mk}", ms=4, label=f"{ds} p99 mean")
        ax.plot(gg.index, gg["max"] * 1e3, f":{mk}", ms=3, alpha=0.6,
                label=f"{ds} p99 max")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Target offered rate (windows/s)")
    ax.set_ylabel("Producer lateness p99 ($\\mu$s)")
    ax.grid(alpha=0.3, which="both")
    ax.legend(fontsize=7)
    fig.tight_layout()
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / "fig_producer_lateness.pdf")
    plt.close(fig)
    print("[fig] fig_producer_lateness.pdf")


def fig_cd_ranks():
    """Compact critical-difference-style figure from ranking.json."""
    p = CODE / "results/comnet/ranking/ranking.json"
    if not p.exists():
        return
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    d = json.loads(p.read_text())
    ranks = d["average_ranks"]
    cd = d["nemenyi_critical_difference_0.05"]
    items = sorted(ranks.items(), key=lambda kv: kv[1])
    fig, ax = plt.subplots(figsize=(6.0, 2.2))
    for i, (m, r) in enumerate(items):
        ax.plot(r, 0, "ko", ms=5)
        ax.annotate(MODEL_LABEL.get(m, m), (r, 0),
                    xytext=(r, 0.25 + 0.28 * (i % 3)),
                    textcoords="data", ha="center", fontsize=8,
                    arrowprops=dict(arrowstyle="-", lw=0.5))
    best = items[0][1]
    ax.plot([best, best + cd], [-0.3, -0.3], "-", lw=3, color="tab:blue")
    ax.annotate(f"CD$_{{0.05}}$ = {cd:.2f}", (best + cd / 2, -0.52),
                ha="center", fontsize=8, color="tab:blue")
    ax.set_xlim(0.5, len(items) + 0.5)
    ax.set_ylim(-0.8, 1.3)
    ax.set_yticks([])
    ax.set_xlabel("Average rank (lower is better), 8 datasets")
    for s in ("left", "right", "top"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(FIG / "fig_cd_ranks.pdf")
    plt.close(fig)
    print("[fig] fig_cd_ranks.pdf")


def main() -> int:
    TAB.mkdir(parents=True, exist_ok=True)
    prov = REV / "tables/t_mg24_provenance.tex"
    if prov.exists():
        import shutil
        shutil.copy2(prov, TAB / prov.name)
    t_causal_audit()
    t_causal_ablation()
    t_openloop_workload()
    t_queue_accounting()
    t_batch_timeout()
    fig_producer_lateness()
    fig_cd_ranks()
    s_causal_cl()
    s_batch_full()
    s_openloop_full()
    t_capacity()
    t_pipe()
    t_burst()
    fig_pareto_v2()
    return 0





def s_causal_cl():
    d = pd.read_csv(REV / "processed/causal_ablation.csv")
    cl = d[d.protocol == "C-L"]
    det = pd.read_csv(REV / "processed/causal_fpr_detail.csv").set_index(
        ["protocol", "model"])

    def fpr_cell(r):
        dd = det.loc[("C-L", r.model)]
        if int(dd.fp_count) == 0:
            return (f"0/{int(dd.n_benign):,} "
                    f"($\\le${fmt(dd.fpr_exact_upper95_pct, 2)}$^\\dag$)")
        return fmt(r.bin_fpr_pct, 2)

    body = [f"{MODEL_LABEL[r.model]} & {fmt(r.bin_f1_pct, 1)} "
            f"[{fmt(r.bin_f1_lo, 1)},{fmt(r.bin_f1_hi, 1)}] & "
            f"{fpr_cell(r)} & {fmt(r.bin_fnr_pct, 2)} & "
            f"{fmt(r.macro_f1_pct, 1)}"
            for _, r in cl.iterrows()]
    write_table(
        "s_causal_cl",
        "Diagnostic C-L protocol (causally trained configurations "
        "evaluated on the legacy phantom-heavy test set). Not a "
        "deployment condition: causal models never see empty windows in "
        "training, so legacy phantom rows are out-of-distribution by "
        "construction. Zero-FP cells show the observed count over the "
        "benign denominator with a one-sided 95\\% exact-binomial upper "
        "bound ($^\\dag$; independence-based sensitivity bound, "
        "optimistic under temporal dependence).",
        "tab:s_causal_cl", "lcccc",
        "Model & Bin-F1 [CI] & FPR\\% & FNR\\% & Macro-F1", body)


def s_batch_full():
    p = REV / "processed/openloop_aggregate.csv"
    if not p.exists():
        return
    d = pd.read_csv(p)
    mb = d[pd.to_numeric(d.batch_size, errors="coerce") > 1]
    if mb.empty:
        return
    lines = ["% AUTO-GENERATED", "{\\tiny\\setlength{\\tabcolsep}{2.5pt}",
             "\\begin{longtable}{lrrrrrrrr}",
             "\\caption{Full dual-trigger micro-batching grid (Mirai "
             "open-loop replay, queue 1{,}024, 3 repeats).}"
             "\\label{tab:s_batch_full}\\\\",
             "\\toprule", "Model & Rate & $B$ & $T_{\\max}$ms & "
             "Compl.\\% & Eff.$\\bar{B}$ & Partial\\% & p99 ms & "
             "MissA@100ms\\% \\\\", "\\midrule", "\\endhead"]
    for _, r in mb.sort_values(["model", "target_rate_wps", "batch_size",
                                "batch_timeout_ms"]).iterrows():
        lines.append(
            f"{MODEL_LABEL.get(r.model, r.model)} & "
            f"{int(pd.to_numeric(r.target_rate_wps)):,} & "
            f"{int(r.batch_size)} & {fmt(pd.to_numeric(r.batch_timeout_ms), 0)} & "
            f"{fmt(100*r.completion_by_end_ratio_mean, 1)} & "
            f"{fmt(r.get('eff_batch_mean_mean', np.nan), 1)} & "
            f"{fmt(r.get('partial_batch_pct_mean', np.nan), 0)} & "
            f"{fmt(r.e2e_p99_ms_mean, 1)} & "
            f"{fmt(100*r['missA_100ms_mean'], 1)} \\\\")
    lines += ["\\bottomrule", "\\end{longtable}", "}", ""]
    (TAB / "s_batch_full.tex").write_text("\n".join(lines))
    print("[supp] s_batch_full.tex")


def s_openloop_full():
    """Full canonical open-loop grid (Supplement): every aggregated
    (dataset, model, mode, rate, queue, batch) cell of the 1,626-run
    campaign, so each main-paper streaming value (Tables 5-8) is
    recoverable from this table and the machine-readable artefact."""
    p = REV / "processed/openloop_aggregate.csv"
    if not p.exists():
        return
    from scripts.generate_comnet_supp_tables import longtable
    d = pd.read_csv(p)
    for c in ("target_rate_wps", "queue_capacity", "batch_size",
              "batch_timeout_ms"):
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d.sort_values(["mode", "dataset", "model", "target_rate_wps",
                       "queue_capacity", "batch_size", "batch_timeout_ms"])
    body = []
    for _, r in d.iterrows():
        rate = (f"{int(r.target_rate_wps):,}"
                if pd.notna(r.target_rate_wps) and r.target_rate_wps > 0
                else "trace")
        tmo = (f"{r.batch_timeout_ms:g}"
               if pd.notna(r.batch_timeout_ms) and r.batch_timeout_ms >= 0
               else "--")
        mode_short = {"window_open_loop_replay": "replay",
                      "pcap_full_pipeline": "pipeline"}.get(r["mode"],
                                                            r["mode"])
        body.append(
            f"{r.dataset} & {MODEL_LABEL.get(r.model, r.model)} & "
            f"{mode_short} & {rate} & "
            f"{int(r.queue_capacity) if pd.notna(r.queue_capacity) else '--'} & "
            f"{int(r.batch_size) if pd.notna(r.batch_size) else 1}/{tmo} & "
            f"{fmt(100*r.drop_ratio_mean, 2)} & "
            f"{fmt(100*r.completion_by_end_ratio_mean, 2)} & "
            f"{fmt(100*(r.get('final_completion_ratio_mean', np.nan) - r.completion_by_end_ratio_mean), 2)} & "
            f"{fmt(100*r['missA_100ms_mean'], 2)} & "
            f"{fmt(r.e2e_p50_ms_mean, 2)} & {fmt(r.e2e_p99_ms_mean, 1)} & "
            f"{int(r.n_repeats)}")
    longtable(
        "s_openloop_full",
        "Full canonical open-loop campaign grid (aggregated over "
        "repeats; 95\\% CIs in the machine-readable artefact "
        "\\texttt{openloop\\_aggregate.csv}). Modes: replay = "
        "\\texttt{window\\_open\\_loop\\_replay} (post-ingest "
        "queue-to-alert path), pipeline = \\texttt{pcap\\_full\\_"
        "pipeline} (full PCAP-to-alert). Every streaming value in main "
        "Tables 5--8 and 10 derives from these cells. +Drain = "
        "completions during the bounded post-schedule drain, never "
        "merged into Compl.@end.",
        "tab:s_openloop_full", "lllrrrrrrrrrr",
        "Dataset & Model & Mode & Rate & Qcap & $B$/$T_{\\max}$ & "
        "Drop\\% & Compl.@end\\% & +Drain\\% & MissA@100ms\\% & "
        "p50 ms & p99 ms & Rep", body, font="tiny")


def t_capacity():
    p = REV / "processed/openloop_aggregate.csv"
    if not p.exists():
        return
    d = pd.read_csv(p)
    core = d[(d["mode"] == "window_open_loop_replay") &
             (pd.to_numeric(d.batch_size, errors="coerce") == 1) &
             (pd.to_numeric(d.queue_capacity, errors="coerce") == 1024)]
    body = []
    for ds in ("mirai", "unsw-mg24"):
        for m in ("logistic_regression", "decision_tree", "random_forest",
                  "xgboost", "lightgbm", "catboost"):
            cells = []
            for rate in (500, 1000, 2000, 5000, 10000):
                g = core[(core.dataset == ds) & (core.model == m) &
                         (pd.to_numeric(core.target_rate_wps,
                                        errors="coerce") == rate)]
                if g.empty:
                    cells.append("--")
                else:
                    r = g.iloc[0]
                    c = 100 * r.completion_by_end_ratio_mean
                    ci = 100 * r.get("completion_by_end_ratio_ci95", 0)
                    cells.append(f"{fmt(c, 1)}$\\pm${fmt(ci, 1)}")
            body.append(f"{ds} & {MODEL_LABEL[m]} & " + " & ".join(cells))
    write_table(
        "t_capacity",
        "Completion-by-end ratio \\% under the open-loop workload "
        "(window replay, queue 1{,}024, batch 1; mean $\\pm$ 95\\% CI over "
        "5 repeats; identical schedules across models). Completion is "
        "monotone in offered rate for every model, as expected once "
        "the workload is exogenous.",
        "tab:capacity", "llccccc",
        "Dataset & Model & 500 & 1k & 2k & 5k & 10k w/s", body,
        star=True, font="scriptsize", colsep_pt=3.5)


def t_pipe():
    p = REV / "processed/openloop_aggregate.csv"
    if not p.exists():
        return
    d = pd.read_csv(p)
    pp = d[d["mode"] == "pcap_full_pipeline"]
    if pp.empty:
        return
    body = []
    for ds in ("mirai", "unsw-mg24"):
        for m in ("logistic_regression", "decision_tree", "random_forest",
                  "xgboost", "lightgbm", "catboost"):
            g = pp[(pp.dataset == ds) & (pp.model == m)]
            if g.empty:
                continue
            r = g.mean(numeric_only=True)
            body.append(
                f"{ds} & {MODEL_LABEL[m]} & "
                f"{fmt(100*r.completion_by_end_ratio_mean, 1)} & "
                f"{fmt(100*r.drop_ratio_mean, 1)} & "
                f"{fmt(r.late_p50_mean, 2)} & {fmt(r.late_p99_mean, 1)} & "
                f"{fmt(r.e2e_p50_ms_mean, 1)} & {fmt(r.e2e_p99_ms_mean, 1)}")
    write_table(
        "t_pipe",
        "Full PCAP-to-alert pipeline (\\texttt{pcap\\_full\\_pipeline}): "
        "live decode, causal windowing, and feature encoding in the "
        "producer process; the exogenous schedule is the trace's causal "
        "emission sequence (Mirai test trace; MG24 nikto-scan and benign "
        "traces truncated to 60\\,s; mean over traces and 5 repeats). "
        "Producer lateness (ready$-$scheduled) is reported separately "
        "from queue/inference latency; e2e includes lateness.",
        "tab:pipe", "llrrrrrr",
        "Dataset & Model & Compl.\\% & Drop\\% & Late p50 ms & p99 ms & "
        "e2e p50 ms & p99 ms", body, star=True,
        font="scriptsize", colsep_pt=3.5)


def t_burst():
    import glob as _g
    rows = []
    for f in _g.glob(str(REV / "raw_runs/openloop/burst-*.json")):
        d = json.loads(Path(f).read_text())
        rows.append({"dataset": d["dataset"], "model": d["model"],
                     "compl": d["completion_by_end_ratio"],
                     "drop": d["drop_ratio"],
                     "p99": d["e2e_ms_completed_by_end"]["p99"],
                     "missA100": d["deadline_miss_among_admitted"]["100ms"]})
    if not rows:
        return
    df = pd.DataFrame(rows)
    g = df.groupby(["dataset", "model"]).agg(["mean", "std"])
    body = []
    for ds in ("mirai", "unsw-mg24"):
        for m in ("logistic_regression", "decision_tree", "random_forest",
                  "xgboost", "lightgbm", "catboost"):
            if (ds, m) not in g.index:
                continue
            r = g.loc[(ds, m)]
            body.append(
                f"{ds} & {MODEL_LABEL[m]} & "
                f"{fmt(100*r[('compl','mean')], 1)}$\\pm$"
                f"{fmt(196*r[('compl','std')]/np.sqrt(5), 1)} & "
                f"{fmt(100*r[('drop','mean')], 1)} & "
                f"{fmt(r[('p99','mean')], 1)} & "
                f"{fmt(100*r[('missA100','mean')], 1)}")
    write_table(
        "t_burst",
        "Deterministic ON/OFF burst workload (precomputed schedule: "
        "400\\,ms ON at 5{,}000 w/s, 600\\,ms OFF; mean 2{,}000 w/s; "
        "20{,}000 events; queue 1{,}024; mean $\\pm$95\\% CI over 5 "
        "repeats). A synthetic arrival model, not observed traffic.",
        "tab:burst", "llrrrr",
        "Dataset & Model & Compl.\\% & Drop\\% & p99 ms & MissA@100ms\\%",
        body, font="scriptsize", colsep_pt=3.5)





def fig_pareto_v2():
    """Quality vs measured full-pipeline p99 (open-loop, rev-2 data)."""
    p = REV / "processed/openloop_aggregate.csv"
    q = CODE / "results/comnet/detection_quality/cells.csv"
    if not (p.exists() and q.exists()):
        return
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    d = pd.read_csv(p)
    pp = d[d["mode"] == "pcap_full_pipeline"]
    dq = pd.read_csv(q)
    abl = pd.read_csv(REV / "processed/causal_ablation.csv")
    cc = abl[abl.protocol == "C-C"].set_index("model")
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    colors = plt.cm.tab10(np.linspace(0, 1, 6))
    models = ["logistic_regression", "decision_tree", "random_forest",
              "xgboost", "lightgbm", "catboost"]
    for mi, m in enumerate(models):
        for ds, mk in (("mirai", "o"), ("unsw-mg24", "s")):
            lat = pp[(pp.dataset == ds) & (pp.model == m)]
            if lat.empty:
                continue
            x = float(lat["e2e_p99_ms_mean"].mean())
            if ds == "mirai":
                # artefact-identical: quality of the SAME causally trained
                # bundle that produced the latency measurement
                y = float(cc.loc[m, "bin_f1_pct"])
            else:
                qual = dq[(dq.dataset == ds) & (dq.model_id == m) &
                          (dq.status == "canonical")]
                if qual.empty:
                    continue
                y = float(qual.iloc[0]["bin_f1_pct"])
            ax.scatter(x, y, marker=mk, color=colors[mi], s=54,
                       edgecolor="black", linewidth=0.4, zorder=3)
            ax.annotate(MODEL_LABEL[m], (x, y),
                        textcoords="offset points", xytext=(5, 4),
                        fontsize=7)
    ax.set_xscale("log")
    ax.set_xlabel("Measured full-pipeline e2e p99 (ms, log; open-loop, "
                  "queue 1,024)")
    ax.set_ylabel("Offline binary benign-vs-attack F1 (%)")
    from matplotlib.lines import Line2D
    ax.legend(handles=[
        Line2D([], [], marker="o", ls="", color="gray", label="Mirai"),
        Line2D([], [], marker="s", ls="", color="gray",
               label="UNSW-MG24 (2-trace mean)")], fontsize=8,
        loc="lower left")
    ax.grid(alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(FIG / "fig_pareto_v2.pdf")
    plt.close(fig)
    print("[fig] fig_pareto_v2.pdf")


if __name__ == "__main__":
    sys.exit(main())
