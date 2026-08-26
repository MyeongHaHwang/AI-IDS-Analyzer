#!/usr/bin/env python3
"""Disable extratrees on unsw-nb15 (segfaulted during 200-tree training on
175k rows). Keeps the rest of the practical 9-algorithm set enabled.
"""
from pathlib import Path
import yaml

CODE_DIR = Path(__file__).resolve().parents[1]
yaml_path = CODE_DIR / "runs" / "unsw-nb15-paper.yaml"
with yaml_path.open() as f:
    cfg = yaml.safe_load(f)
cfg["model_manager"]["algorithms"]["extratrees"] = False
with yaml_path.open("w") as f:
    yaml.safe_dump(cfg, f, sort_keys=False)
print("PATCHED unsw-nb15-paper.yaml: extratrees disabled")
