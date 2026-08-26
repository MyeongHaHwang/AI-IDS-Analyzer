#!/usr/bin/env python3
"""Enable all reasonable algorithms in each <ds>-paper.yaml.

Reduces deep-learning epochs to keep CPU runs tractable, and disables SVM
on the largest datasets (RBF SVM is O(n^2)).
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml


# Algorithms always enabled (fast classical + ensembles + feedforward DNN).
COMMON_ALGOS = [
    "xgboost",
    "logistic_regression",
    "feedforward",
    "decision_tree",
    "naive_bayes",
    "random_forest",
    "catboost",
    "extratrees",
    "lightgbm",
]

# Recurrent / convolutional DL models are CPU-bound (TF cannot see the GPU on
# this host) and are kept only on the smaller datasets where the per-window
# inference cost is tractable.
DL_RECURRENT_ENABLED = {"mirai", "nsl-kdd", "ton-iot", "unsw-mg24"}

# SVM only on smaller datasets (RBF SVM is too slow on large training sets).
SVM_ENABLED = {"mirai", "nsl-kdd", "ton-iot", "unsw-mg24"}

# Reduced-epoch hyperparameters for tractable CPU deep-learning runs.
DL_HYPER = {
    "feedforward": {
        "hidden": [128, 128],
        "epochs": 20,
        "batch": 256,
        "optimizer": "adam",
    },
    "cnn": {
        "filters": 32,
        "kernel_size": 3,
        "epochs": 10,
        "batch": 256,
    },
    "lstm": {
        "units": 64,
        "epochs": 10,
        "batch": 256,
    },
    "rnn": {
        "units": 64,
        "epochs": 10,
        "batch": 256,
    },
}


def patch_yaml(ds: str, path: Path) -> None:
    with path.open() as f:
        cfg = yaml.safe_load(f)

    mm = cfg.setdefault("model_manager", {})
    hps = mm.setdefault("hyperparameters", {})
    for algo, hp in DL_HYPER.items():
        hps[algo] = hp

    # Enable algorithms.
    algos = mm.setdefault("algorithms", {})
    for a in COMMON_ALGOS:
        algos[a] = True
    enable_recurrent = ds in DL_RECURRENT_ENABLED
    algos["cnn"] = enable_recurrent
    algos["rnn"] = enable_recurrent
    algos["lstm"] = enable_recurrent
    algos["svm"] = ds in SVM_ENABLED
    # AT runs in its own anomtransf yaml.
    algos["anomaly_transformer"] = False

    with path.open("w") as f:
        yaml.safe_dump(cfg, f, sort_keys=False)


def main():
    code_dir = Path(__file__).resolve().parents[1]
    runs = code_dir / "runs"
    datasets = ["mirai", "nsl-kdd", "ton-iot", "unsw-mg24",
                "cicids2017", "cicids2018", "ciciot2023", "unsw-nb15"]
    for ds in datasets:
        path = runs / f"{ds}-paper.yaml"
        if not path.exists():
            print(f"SKIP missing {path}")
            continue
        patch_yaml(ds, path)
        print(f"PATCHED {path}")


if __name__ == "__main__":
    main()
