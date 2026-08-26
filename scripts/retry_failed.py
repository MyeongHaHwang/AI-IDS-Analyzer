#!/usr/bin/env python3
"""Patch nsl-kdd-paper.yaml and ton-iot-paper.yaml to disable algorithms
that either crashed (ton-iot segfault) or are intractable on the dataset
size (nsl-kdd has 125k training samples; SVM RBF is O(n^2)).
"""
from __future__ import annotations
from pathlib import Path
import yaml

CODE_DIR = Path(__file__).resolve().parents[1]

# nsl-kdd has 125k training samples -- disable SVM (RBF too slow at that size).
# Keep CNN/RNN/LSTM enabled but reduce epochs further so inference is tractable.
yaml_path = CODE_DIR / "runs" / "nsl-kdd-paper.yaml"
with yaml_path.open() as f:
    cfg = yaml.safe_load(f)
cfg["model_manager"]["algorithms"]["svm"] = False
# Reduce DL epochs further on this 125k-row corpus
hp = cfg["model_manager"]["hyperparameters"]
for algo in ("cnn", "rnn", "lstm"):
    if algo in hp:
        hp[algo]["epochs"] = 5
with yaml_path.open("w") as f:
    yaml.safe_dump(cfg, f, sort_keys=False)
print("PATCHED nsl-kdd-paper.yaml: svm=False, DL epochs=5")

# ton-iot crashed mid-inference; disable the GPU-heavy DL classifiers and SVM.
yaml_path = CODE_DIR / "runs" / "ton-iot-paper.yaml"
with yaml_path.open() as f:
    cfg = yaml.safe_load(f)
algos = cfg["model_manager"]["algorithms"]
for a in ("cnn", "rnn", "lstm", "svm"):
    algos[a] = False
with yaml_path.open("w") as f:
    yaml.safe_dump(cfg, f, sort_keys=False)
print("PATCHED ton-iot-paper.yaml: cnn/rnn/lstm/svm disabled")
