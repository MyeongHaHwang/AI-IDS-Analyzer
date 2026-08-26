#!/usr/bin/env python3
"""Compute the component inventory from the actual registries.

Counts are derived from the files on disk, never hand-maintained:

- framework classifiers  = ``algorithms/*.py`` minus the abstract base
  (``algorithm.py``) minus extension case studies
- extension models       = extension case studies integrated through the
  same interface (currently ``anomaly_transformer.py``, which the paper
  describes as "a modified Anomaly Transformer integrated as an
  extension case study")
- total model backends   = framework classifiers + extension models
- packet/flow features   = ``features/{packet,flow}/*.py`` (every module
  is a concrete feature; there is no abstract base inside these
  directories — the base class lives in ``features/feature.py`` and is
  excluded by construction)
- metrics                = ``metrics/*.py`` minus the abstract base
  (``metric.py``)
- datasets               = top-level ``*.yaml`` dataset configurations

Inclusion rules (explicit): abstract base classes are excluded; no
aliases exist (one module = one implementation); there are no disabled
implementations in the release tree (anything shipped is importable and
enabled through the configuration).

Writes ``metadata/component_inventory.json`` and cross-checks the
manuscript's stated counts (13 framework classifiers, one modified
Anomaly Transformer extension, 14 backends total, 44 flow features).
A mismatch is an error (exit 1), never silently patched.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

EXTENSION_MODELS = {"anomaly_transformer"}
PAPER_CLAIMS = {
    "framework_classifiers": 13,
    "extension_models": 1,
    "total_model_backends": 14,
    "flow_features": 44,
}


def _py_modules(rel: str, exclude: set[str] = frozenset()) -> list[str]:
    d = REPO / rel
    return sorted(
        p.stem for p in d.glob("*.py")
        if p.stem not in exclude and not p.stem.startswith("__")
    )


def build() -> dict:
    algos = _py_modules("algorithms", exclude={"algorithm"})
    classifiers = [a for a in algos if a not in EXTENSION_MODELS]
    extensions = [a for a in algos if a in EXTENSION_MODELS]
    packet = _py_modules("features/packet")
    flow = _py_modules("features/flow")
    metrics = _py_modules("metrics", exclude={"metric"})
    datasets = sorted(p.stem for p in REPO.glob("*.yaml"))
    return {
        "generated_by": "scripts/build_component_inventory.py",
        "inclusion_rules": {
            "abstract_bases_excluded": ["algorithms/algorithm.py",
                                        "features/feature.py",
                                        "metrics/metric.py"],
            "aliases": "none exist (one module = one implementation)",
            "disabled_implementations": "none shipped",
            "extension_models": sorted(EXTENSION_MODELS),
        },
        "framework_classifiers": len(classifiers),
        "extension_models": len(extensions),
        "total_model_backends": len(classifiers) + len(extensions),
        "packet_features": len(packet),
        "flow_features": len(flow),
        "metrics": len(metrics),
        "datasets": len(datasets),
        "names": {
            "framework_classifiers": classifiers,
            "extension_models": extensions,
            "packet_features": packet,
            "flow_features": flow,
            "metrics": metrics,
            "datasets": datasets,
        },
    }


def main() -> int:
    inv = build()
    out = REPO / "metadata" / "component_inventory.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(inv, indent=2, sort_keys=False) + "\n")
    print(f"[inventory] wrote {out.relative_to(REPO)}")
    ok = True
    for key, want in PAPER_CLAIMS.items():
        got = inv[key]
        status = "ok" if got == want else "MISMATCH"
        if got != want:
            ok = False
        print(f"[inventory] {status:8s} {key}: repository={got} paper={want}")
    if not ok:
        print("[inventory] FAIL: repository counts diverge from the "
              "manuscript; report as blocker (do not edit code or paper "
              "to force agreement)", file=sys.stderr)
        return 1
    print("[inventory] PASS: counts match the manuscript's statements")
    return 0


if __name__ == "__main__":
    sys.exit(main())
