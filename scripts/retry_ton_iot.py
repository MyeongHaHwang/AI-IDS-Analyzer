#!/usr/bin/env python3
"""Re-run ton-iot with a reduced algorithm set (no CNN/RNN/LSTM/SVM) to avoid
the segfault hit by the full 13-algorithm bundle on this dataset.
"""
from __future__ import annotations
from pathlib import Path
import yaml

CODE_DIR = Path(__file__).resolve().parents[1]
yaml_path = CODE_DIR / "runs" / "ton-iot-paper.yaml"

with yaml_path.open() as f:
    cfg = yaml.safe_load(f)

algos = cfg["model_manager"]["algorithms"]
for a in ("cnn", "rnn", "lstm", "svm"):
    algos[a] = False

with yaml_path.open("w") as f:
    yaml.safe_dump(cfg, f, sort_keys=False)
print("PATCHED ton-iot-paper.yaml: disabled cnn/rnn/lstm/svm")
