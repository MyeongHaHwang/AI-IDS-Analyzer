#!/usr/bin/env python3
"""Render PDF figures from the CnS evaluation CSVs."""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PAPER_DIR = Path(__import__("os").environ.get("AIIDS_PAPER_DIR") or ROOT / "outputs" / "paper")
FIG_DIR = PAPER_DIR / "cns" / "figures"


def fig_zero_day_heatmap():
    src = ROOT / "results/cns/zero_day"
    csvs = sorted(src.glob("*-zero-day.csv"))
    if not csvs:
        return
    frames = [pd.read_csv(p) for p in csvs]
    df = pd.concat(frames, ignore_index=True)
    if df.empty:
        return
    pivot = df.pivot_table(index=["dataset", "held_out_class"],
                            columns="model",
                            values="held_out_binary_recall").reset_index()
    pivot["row"] = pivot["dataset"].str.upper() + " | " + pivot["held_out_class"]
    arr = pivot.set_index("row").drop(columns=["dataset", "held_out_class"])
    if arr.empty:
        return
    fig, ax = plt.subplots(figsize=(10, max(4, 0.32 * len(arr))))
    im = ax.imshow(arr.fillna(0.0).to_numpy(), aspect="auto",
                   cmap="RdYlGn", vmin=0.0, vmax=1.0)
    ax.set_xticks(np.arange(len(arr.columns)))
    ax.set_xticklabels(arr.columns, rotation=30, ha="right", fontsize=9)
    ax.set_yticks(np.arange(len(arr.index)))
    ax.set_yticklabels(arr.index, fontsize=8)
    ax.set_title("Zero-day binary recall on held-out attack family", fontsize=12)
    cbar = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
    cbar.set_label("Binary detection recall (held-out attack)")
    fig.tight_layout()
    out = FIG_DIR / "fig_zero_day_heatmap.pdf"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"[cns-fig] {out}")


def fig_cross_dataset_matrix():
    csv = ROOT / "results/cns/cross_dataset/cross-dataset.csv"
    if not csv.exists():
        return
    df = pd.read_csv(csv)
    if "error" in df.columns:
        df = df[df["error"].isna()]
    if df.empty:
        return
    # Use mean over models per (src, dst) for the heatmap
    pivot = df.pivot_table(index="src", columns="dst",
                            values="binary_f1", aggfunc="mean")
    if pivot.empty:
        return
    fig, ax = plt.subplots(figsize=(7, 5))
    im = ax.imshow(pivot.to_numpy(), cmap="viridis", vmin=0.0, vmax=1.0)
    ax.set_xticks(np.arange(len(pivot.columns)))
    ax.set_xticklabels(pivot.columns, rotation=30, ha="right")
    ax.set_yticks(np.arange(len(pivot.index)))
    ax.set_yticklabels(pivot.index)
    ax.set_title("Cross-dataset binary F1 (avg over models)", fontsize=12)
    for i in range(len(pivot.index)):
        for j in range(len(pivot.columns)):
            v = pivot.iloc[i, j]
            if pd.notna(v):
                ax.text(j, i, f"{v:.2f}", ha="center", va="center",
                         color="white" if v < 0.6 else "black", fontsize=9)
    cbar = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.04)
    cbar.set_label("Binary F1 (test on dst)")
    ax.set_xlabel("Test dataset")
    ax.set_ylabel("Train dataset")
    fig.tight_layout()
    out = FIG_DIR / "fig_cross_dataset_matrix.pdf"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"[cns-fig] {out}")


def fig_adversarial_robustness_curve():
    csv = ROOT / "results/cns/robustness/robustness.csv"
    if not csv.exists():
        return
    df = pd.read_csv(csv)
    if df.empty:
        return
    fig, ax = plt.subplots(figsize=(8.5, 5.5))
    palette = plt.cm.tab10
    datasets = sorted(df["dataset"].unique())
    models = sorted(df["model"].unique())
    n_ds = len(datasets)
    for di, ds in enumerate(datasets):
        sub_ds = df[df["dataset"] == ds]
        for mi, m in enumerate(models):
            sub = sub_ds[sub_ds["model"] == m]
            if sub.empty:
                continue
            agg = sub.groupby("epsilon").agg(rec=("attack_recall_binary", "mean")).reset_index()
            color = palette(mi % 10)
            ls = ["-", "--", ":", "-."][di % 4]
            ax.plot(agg["epsilon"], agg["rec"], color=color, linestyle=ls,
                    marker="o", markersize=4, alpha=0.85,
                    label=f"{ds}/{m}" if di == 0 else None)
    ax.set_xlabel("Perturbation budget $\\varepsilon$ (fraction of feature range)", fontsize=12)
    ax.set_ylabel("Attack recall (binary)", fontsize=12)
    ax.set_title("Constrained feature-level robustness", fontsize=12)
    ax.grid(True, linestyle="--", alpha=0.4)
    ax.legend(fontsize=8, ncol=2, loc="best")
    fig.tight_layout()
    out = FIG_DIR / "fig_adversarial_robustness_curve.pdf"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"[cns-fig] {out}")


def fig_worst_class_recall_before_after():
    csv = ROOT / "results/cns/rare_attack/rare-attack.csv"
    if not csv.exists():
        return
    df = pd.read_csv(csv)
    if df.empty:
        return
    pivot = df.pivot_table(index=["dataset", "model"], columns="variant",
                            values="worst_class_recall").reset_index()
    if "baseline" not in pivot.columns or "balanced" not in pivot.columns:
        return
    pivot = pivot.dropna()
    if pivot.empty:
        return
    fig, ax = plt.subplots(figsize=(8.5, 5))
    rows = pivot.reset_index(drop=True)
    x = np.arange(len(rows))
    width = 0.35
    ax.bar(x - width / 2, rows["baseline"], width, label="baseline",
           color="#888888", edgecolor="black")
    ax.bar(x + width / 2, rows["balanced"], width, label="class-balanced",
           color="#1f8a3d", edgecolor="black")
    labels = [f"{ds.upper()}\n{m}" for ds, m in zip(rows["dataset"], rows["model"])]
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=8)
    ax.set_ylabel("Worst-class recall", fontsize=12)
    ax.set_title("Rare-attack mitigation: worst-class recall", fontsize=12)
    ax.legend(loc="best", fontsize=10)
    ax.grid(True, axis="y", linestyle="--", alpha=0.4)
    fig.tight_layout()
    out = FIG_DIR / "fig_worst_class_recall_before_after.pdf"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"[cns-fig] {out}")


def fig_threshold_tradeoff():
    csv = ROOT / "results/cns/calibration/calibration.csv"
    if not csv.exists():
        return
    df = pd.read_csv(csv)
    if df.empty:
        return
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    ax = axes[0]
    ax.scatter(df["brier_raw"], df["ece_raw"], color="#888", marker="o",
               s=60, edgecolor="black", label="raw")
    if "brier_platt" in df.columns:
        ax.scatter(df["brier_platt"], df["ece_platt"], color="#1f8a3d",
                   marker="^", s=60, edgecolor="black", label="Platt")
    if "brier_iso" in df.columns:
        ax.scatter(df["brier_iso"], df["ece_iso"], color="#a32cc4",
                   marker="s", s=60, edgecolor="black", label="Isotonic")
    ax.set_xlabel("Brier score (lower is better)")
    ax.set_ylabel("Expected Calibration Error (lower is better)")
    ax.set_title("Calibration: raw vs Platt vs Isotonic")
    ax.legend()
    ax.grid(True, linestyle="--", alpha=0.4)

    ax2 = axes[1]
    cols = [c for c in df.columns if c.startswith("tpr_at_fpr_")]
    if cols:
        for c in cols:
            ax2.scatter([float(c.split("_")[-1])] * len(df), df[c],
                       alpha=0.6, edgecolor="black")
        ax2.set_xscale("log")
        ax2.set_xlabel("Target FPR")
        ax2.set_ylabel("TPR at fixed FPR")
        ax2.set_title("Detection-rate / false-alert trade-off")
        ax2.grid(True, linestyle="--", alpha=0.4)
    fig.tight_layout()
    out = FIG_DIR / "fig_threshold_tradeoff.pdf"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"[cns-fig] {out}")


def fig_pipeline_latency_breakdown():
    csv = ROOT / "results/cns/end_to_end_latency/end-to-end.csv"
    if not csv.exists():
        return
    df = pd.read_csv(csv)
    if df.empty:
        return
    fig, ax = plt.subplots(figsize=(9, 5))
    df["label"] = df["dataset"].str.upper() + " | " + df["model"]
    x = np.arange(len(df))
    width = 0.25
    ax.bar(x - width, df["per_window_p50_ms"], width, label="p50",
           color="#1f8a3d", edgecolor="black")
    ax.bar(x, df["per_window_p95_ms"], width, label="p95",
           color="#f3a712", edgecolor="black")
    ax.bar(x + width, df["per_window_p99_ms"], width, label="p99",
           color="#a32cc4", edgecolor="black")
    ax.set_yscale("log")
    ax.set_xticks(x)
    ax.set_xticklabels(df["label"], rotation=70, ha="right", fontsize=7)
    ax.set_ylabel("per-window inference latency (ms, log)")
    ax.set_title("End-to-end inference latency breakdown")
    ax.legend()
    ax.grid(True, axis="y", linestyle="--", alpha=0.4)
    fig.tight_layout()
    out = FIG_DIR / "fig_pipeline_latency_breakdown.pdf"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"[cns-fig] {out}")


def fig_sampling_sensitivity():
    csv = ROOT / "results/cns/scale_sensitivity/scale-sensitivity.csv"
    if not csv.exists():
        return
    df = pd.read_csv(csv)
    if df.empty:
        return
    fig, axes = plt.subplots(1, df["dataset"].nunique(), figsize=(11, 4.5),
                              squeeze=False)
    palette = plt.cm.tab10
    for di, ds in enumerate(sorted(df["dataset"].unique())):
        ax = axes[0][di]
        sub = df[df["dataset"] == ds]
        for mi, m in enumerate(sorted(sub["model"].unique())):
            mm = sub[sub["model"] == m].sort_values("cap")
            ax.plot(mm["cap"], mm["macro_f1"], marker="o",
                    color=palette(mi % 10), label=m)
        ax.set_xlabel("Training cap")
        ax.set_ylabel("Macro F1")
        ax.set_title(ds.upper())
        ax.grid(True, linestyle="--", alpha=0.4)
        if di == 0:
            ax.legend(fontsize=8)
    fig.tight_layout()
    out = FIG_DIR / "fig_sampling_sensitivity.pdf"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"[cns-fig] {out}")


def main() -> int:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig_zero_day_heatmap()
    fig_cross_dataset_matrix()
    fig_adversarial_robustness_curve()
    fig_worst_class_recall_before_after()
    fig_threshold_tradeoff()
    fig_pipeline_latency_breakdown()
    fig_sampling_sensitivity()
    return 0


if __name__ == "__main__":
    sys.exit(main())
