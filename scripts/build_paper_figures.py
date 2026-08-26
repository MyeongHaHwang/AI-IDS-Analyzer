#!/usr/bin/env python3
"""Generate per-dataset precision/recall/F1 bar charts in the same style as the
existing mirai.png / nsl-kdd.png figures.

Reads ``output-<dataset>.csv`` produced by the framework's result reporter, then
emits ``paper/figures/<dataset>.png``. Algorithms are taken directly from the
CSV header order, so the figure faithfully reflects whatever was actually run
(the paper YAMLs currently enable LR / DT / NB only).
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

ALGO_LABEL = {
    "logistic_regression": "Logistic\nRegression",
    "decision_tree": "Decision\nTree",
    "naive_bayes": "Naive\nBayes",
    "svm": "SVM",
    "random_forest": "Random\nForest",
    "extra_trees": "Extra\nTrees",
    "extratrees": "Extra\nTrees",
    "xgboost": "XGBoost",
    "catboost": "CatBoost",
    "lightgbm": "LightGBM",
    "dnn": "DNN",
    "feedforward": "Feed-\nforward",
    "cnn": "CNN",
    "rnn": "RNN",
    "lstm": "LSTM",
    "anomaly_transformer": "Anomaly\nTransformer",
}

COLORS = {"precision": "#f3a712", "recall": "#1f8a3d", "f1": "#9ec9e8"}


def to_unit(values):
    out = []
    for v in values:
        try:
            num = float(v)
        except (TypeError, ValueError):
            num = 0.0
        out.append(num / 100.0 if num > 1.0 else num)
    return out


def read_metrics(csv_path: Path) -> tuple[list[str], dict[str, list[float]]]:
    with csv_path.open() as f:
        reader = csv.reader(f)
        header = next(reader)
        algos = header[1:]
        rows = {row[0]: row[1:] for row in reader if row}
    return algos, {
        "precision": to_unit(rows["precision"]),
        "recall": to_unit(rows["recall"]),
        "f1": to_unit(rows["f1_score"]),
    }


def read_anomtransf_metric(csv_path: Path) -> dict[str, float] | None:
    """Read the flat 2-column metric CSV the AT runner emits."""
    if not csv_path.exists():
        return None
    rows = {}
    with csv_path.open() as f:
        reader = csv.reader(f)
        for r in reader:
            if not r or r[0] == "metric":
                continue
            rows[r[0]] = r[1]
    out = {}
    for src, dst in (("precision", "precision"), ("recall", "recall"), ("f1_score", "f1")):
        if src in rows:
            out[dst] = to_unit([rows[src]])[0]
    return out if out else None


def render(csv_path: Path, out_path: Path, anomtransf_csv: Path | None = None) -> None:
    algos, metrics = read_metrics(csv_path)
    if anomtransf_csv is not None:
        at = read_anomtransf_metric(anomtransf_csv)
        if at is not None:
            algos = list(algos) + ["anomaly_transformer"]
            metrics["precision"].append(at["precision"])
            metrics["recall"].append(at["recall"])
            metrics["f1"].append(at["f1"])
    labels = [ALGO_LABEL.get(a, a) for a in algos]

    n = len(algos)
    width = 0.27
    x = np.arange(n)

    fig, ax = plt.subplots(figsize=(min(20.0, 4 + 1.2 * n), 4.6))
    ax.bar(x - width, metrics["precision"], width, label="Precision", color=COLORS["precision"])
    ax.bar(x, metrics["recall"], width, label="Recall", color=COLORS["recall"])
    ax.bar(x + width, metrics["f1"], width, label="F1-score", color=COLORS["f1"])

    ax.set_ylabel("Score", fontsize=18)
    ax.set_ylim(0.0, 1.05)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=16)
    ax.tick_params(axis="y", labelsize=14)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.32), ncol=3, frameon=False, fontsize=16)

    fig.tight_layout()
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--code-dir", default=str(Path(__file__).resolve().parents[1]))
    p.add_argument("--figures-dir", default=str(Path(__file__).resolve().parents[1] / "outputs" / "paper" / "figures"))
    p.add_argument("--datasets", nargs="+", required=True,
                   help="Dataset stems matching output-<stem>.csv (e.g. unsw-mg24 cicids2017)")
    args = p.parse_args()

    code_dir = Path(args.code_dir)
    fig_dir = Path(args.figures_dir)
    fig_dir.mkdir(parents=True, exist_ok=True)

    for stem in args.datasets:
        csv_path = code_dir / f"output-{stem}.csv"
        if not csv_path.exists():
            print(f"[skip] {csv_path} not found")
            continue
        anomtransf_csv = code_dir / f"output-{stem}-anomtransf.csv"
        out_path = fig_dir / f"{stem}.png"
        render(csv_path, out_path, anomtransf_csv if anomtransf_csv.exists() else None)
        print(f"[ok] {out_path}")


if __name__ == "__main__":
    main()
