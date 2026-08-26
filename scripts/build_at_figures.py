#!/usr/bin/env python3
"""Update existing figures to include the Anomaly Transformer.

Generates / refreshes the following figures in ``paper/figures/``:

* ``pareto_f1_p99.png`` — F1 vs streaming p99 latency, now including the
  Anomaly Transformer points (one per dataset).
* ``learning-time-vs-f1.png`` and ``learning_time_f1_score.png`` — F1 vs
  training time scatter, NSL-KDD, now including AT.
* ``detection-time-vs-f1.png`` and ``detection_time_f1_score.png`` — F1 vs
  detection time scatter, NSL-KDD, now including AT.

Inputs are pulled from ``output-<ds>.csv``, ``output-<ds>-anomtransf.csv``,
``output-<ds>-fullsuite.csv``, and ``runs/<ds>-paper-realtime.json``.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Dict, List

import matplotlib.pyplot as plt
import numpy as np

DATASETS = [
    ("mirai", "MIRAI"), ("nsl-kdd", "NSL-KDD"), ("unsw-nb15", "UNSW-NB15"),
    ("unsw-mg24", "UNSW-MG24"), ("ton-iot", "TON-IOT"),
    ("cicids2017", "CICIDS2017"), ("cicids2018", "CICIDS2018"),
    ("ciciot2023", "CICIOT2023"),
]

ALGO_DISPLAY = {
    "logistic_regression": "Logistic Regression",
    "decision_tree": "Decision Tree",
    "naive_bayes": "Naive Bayes",
    "svm": "SVM",
    "random_forest": "Random Forest",
    "extratrees": "Extra Trees",
    "xgboost": "XGBoost",
    "catboost": "CatBoost",
    "lightgbm": "LightGBM",
    "feedforward": "DNN",
    "cnn": "CNN",
    "rnn": "RNN",
    "lstm": "LSTM",
    "anomaly_transformer": "Anomaly Transformer",
}


def read_csv_table(path: Path) -> Dict:
    if not path.exists():
        return {}
    with path.open() as f:
        rows = list(csv.reader(f))
    header = rows[0]
    out = {}
    for r in rows[1:]:
        if not r:
            continue
        key = r[0]
        out[key] = r[1:]
    return {"algos": header[1:], "rows": out}


def read_at_metrics(path: Path) -> Dict[str, float] | None:
    if not path.exists():
        return None
    rows = {}
    with path.open() as f:
        for r in csv.reader(f):
            if not r or r[0] == "metric":
                continue
            rows[r[0]] = r[1]

    def to_pct(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    return {
        "f1": to_pct(rows.get("f1_score")),
        "precision": to_pct(rows.get("precision")),
        "recall": to_pct(rows.get("recall")),
        "learning_time": to_pct(rows.get("learning_time")),
        "detection_time": to_pct(rows.get("detection_time")),
    }


def render_pareto(out_path: Path, code_dir: Path):
    points: List[Dict] = []
    for ds, label in DATASETS:
        rt_candidates = [
            code_dir / f"{ds}-paper-realtime.json",
            code_dir / "runs" / f"{ds}-paper-realtime.json",
        ]
        rt_path = next((p for p in rt_candidates if p.exists()), None)
        if rt_path is None:
            continue
        with rt_path.open() as f:
            rt = json.load(f)
        p99 = rt.get("latency_p99_ms")
        if p99 is None:
            continue
        # LR / DT / NB
        csv_path = code_dir / f"output-{ds}.csv"
        tbl = read_csv_table(csv_path)
        if tbl:
            for i, algo in enumerate(tbl["algos"]):
                f1 = float(tbl["rows"]["f1_score"][i])
                points.append({
                    "dataset": label, "algo": algo, "p99": p99, "f1": f1,
                })
        # AT
        at = read_at_metrics(code_dir / f"output-{ds}-anomtransf.csv")
        if at and at["f1"] is not None:
            points.append({
                "dataset": label, "algo": "anomaly_transformer", "p99": p99, "f1": at["f1"],
            })

    fig, ax = plt.subplots(figsize=(11.0, 6.5))
    algo_order = [
        "logistic_regression", "decision_tree", "naive_bayes",
        "random_forest", "extratrees", "xgboost", "lightgbm", "catboost",
        "feedforward", "cnn", "rnn", "lstm", "svm",
        "anomaly_transformer",
    ]
    short = {
        "logistic_regression": "LR", "decision_tree": "DT", "naive_bayes": "NB",
        "random_forest": "RF", "extratrees": "ET", "xgboost": "XGB",
        "lightgbm": "LGBM", "catboost": "CB", "feedforward": "FF",
        "cnn": "CNN", "rnn": "RNN", "lstm": "LSTM", "svm": "SVM",
        "anomaly_transformer": "AT",
    }
    palette = plt.cm.tab20(np.linspace(0, 1, len(algo_order)))
    algo_color = {a: palette[i] for i, a in enumerate(algo_order)}
    algo_color["anomaly_transformer"] = "#a32cc4"
    markers = ["o", "s", "^", "D", "P", "X", "v", "<", ">", "*", "h", "p", "d", "H"]
    algo_marker = {a: markers[i % len(markers)] for i, a in enumerate(algo_order)}
    seen = set()
    for p in points:
        ax.scatter(
            p["p99"], p["f1"],
            color=algo_color.get(p["algo"], "#666"),
            marker=algo_marker.get(p["algo"], "o"),
            s=70, edgecolor="black", linewidth=0.4, alpha=0.85,
        )
        if p["algo"] not in seen:
            seen.add(p["algo"])
        ax.annotate(
            p["dataset"], (p["p99"], p["f1"]),
            xytext=(4, 4), textcoords="offset points", fontsize=6,
        )
    handles = []
    for a in algo_order:
        if a not in seen:
            continue
        handles.append(plt.Line2D([0], [0], marker=algo_marker[a], color="w",
                                   markerfacecolor=algo_color[a], markeredgecolor="black",
                                   markersize=10, label=short[a]))
    ax.legend(handles=handles, loc="lower right", fontsize=10, ncol=2)
    ax.set_xlabel("Streaming p99 latency (ms)", fontsize=13)
    ax.set_ylabel("Macro F1 (%)", fontsize=13)
    ax.set_title("Detection Quality vs. Streaming Tail Latency (incl. Anomaly Transformer)", fontsize=12)
    ax.grid(True, linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"[ok] {out_path} ({len(points)} points)")


def render_time_vs_f1(out_path_main: Path, out_path_alias: Path, code_dir: Path,
                      stage: str, axis_label: str):
    """Render F1 vs (training | detection) time on NSL-KDD with all available algorithms.

    Pulls the paper-subset (LR/DT/NB) numbers from output-nsl-kdd.csv plus AT
    from output-nsl-kdd-anomtransf.csv, plus -- if available -- the full-suite
    numbers from output-nsl-kdd-fullsuite.csv.
    """
    ds = "nsl-kdd"
    points: List[Dict] = []

    # Paper-subset
    paper = read_csv_table(code_dir / f"output-{ds}.csv")
    if paper:
        for i, algo in enumerate(paper["algos"]):
            f1 = float(paper["rows"]["f1_score"][i])
            t = float(paper["rows"][stage][i])
            points.append({"algo": algo, "f1": f1, "time": t})

    # Full suite (if available)
    fullsuite = read_csv_table(code_dir / f"output-{ds}-fullsuite.csv")
    if fullsuite:
        existing_algos = {p["algo"] for p in points}
        for i, algo in enumerate(fullsuite["algos"]):
            if algo in existing_algos:
                continue
            try:
                f1 = float(fullsuite["rows"]["f1_score"][i])
                t = float(fullsuite["rows"][stage][i])
            except (KeyError, ValueError, IndexError):
                continue
            points.append({"algo": algo, "f1": f1, "time": t})

    # AT
    at = read_at_metrics(code_dir / f"output-{ds}-anomtransf.csv")
    if at and at["f1"] is not None:
        t = at.get("learning_time" if stage == "learning_time" else "detection_time")
        if t is None:
            t = 0.0
        points.append({"algo": "anomaly_transformer", "f1": at["f1"], "time": t})

    fig, ax = plt.subplots(figsize=(9.0, 5.5))
    cmap = plt.cm.tab20(np.linspace(0, 1, max(len(points), 1)))
    at_color = "#a32cc4"
    for i, p in enumerate(points):
        is_at = p["algo"] == "anomaly_transformer"
        color = at_color if is_at else cmap[i % len(cmap)]
        marker = "D" if is_at else "o"
        size = 130 if is_at else 80
        edge = "black" if is_at else "0.3"
        lw = 1.2 if is_at else 0.4
        ax.scatter(p["time"], p["f1"], color=color, marker=marker, s=size,
                   edgecolor=edge, linewidth=lw, alpha=0.9,
                   label=ALGO_DISPLAY.get(p["algo"], p["algo"]))
        ax.annotate(ALGO_DISPLAY.get(p["algo"], p["algo"]),
                    (p["time"], p["f1"]),
                    xytext=(5, 5), textcoords="offset points", fontsize=8,
                    color="black" if is_at else "0.25",
                    fontweight="bold" if is_at else "normal")
    ax.set_xlabel(axis_label, fontsize=13)
    ax.set_ylabel("F1-score (%)", fontsize=13)
    ax.set_title(f"NSL-KDD: {axis_label.split(' ')[0].lower()}-time vs. F1-score", fontsize=12)
    ax.grid(True, linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig(out_path_main, dpi=200, bbox_inches="tight")
    if str(out_path_alias) != str(out_path_main):
        fig.savefig(out_path_alias, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"[ok] {out_path_main} ({len(points)} points)")
    if str(out_path_alias) != str(out_path_main):
        print(f"[ok] {out_path_alias}")


def main():
    code_dir = Path(__file__).resolve().parents[1]
    fig_dir = Path(__import__("os").environ.get("AIIDS_PAPER_DIR") or code_dir / "outputs" / "paper") / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)

    render_pareto(fig_dir / "pareto_f1_p99.png", code_dir)
    render_time_vs_f1(
        fig_dir / "learning-time-vs-f1.png",
        fig_dir / "learning_time_f1_score.png",
        code_dir,
        stage="learning_time",
        axis_label="Training time (s)",
    )
    render_time_vs_f1(
        fig_dir / "detection-time-vs-f1.png",
        fig_dir / "detection_time_f1_score.png",
        code_dir,
        stage="detection_time",
        axis_label="Detection time (s)",
    )


if __name__ == "__main__":
    main()
