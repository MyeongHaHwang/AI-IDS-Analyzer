#!/usr/bin/env python3
"""Generate artefacts/checksums.sha256 and artefacts/release_manifest.json.

The checksum manifest covers every recorded artefact, configuration,
report, and expected output shipped in the repository (code and
documentation are versioned by git and are not part of the artefact
manifest). release_manifest.json additionally records the repository
inventory by category and the artefacts that are deliberately NOT
distributed with the repository, with the reason for each.

Deterministic: sorted paths, stable JSON key order.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import date
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]

ARTEFACT_ROOTS = [
    "results", "reports", "configs", "runs",
    "artefacts/expected_tables", "artefacts/expected_figures",
    "data/dataset_checksums.json", "data/raw_input_checksums.json",
    "environment", "requirements.lock.txt",
]

NOT_DISTRIBUTED = [
    {
        "item": "raw third-party dataset payloads (~48 GB under data/)",
        "reason": "third-party licenses do not uniformly permit "
                  "redistribution; acquisition scripts, preparation "
                  "scripts, and prepared-split SHA-256 checksums are "
                  "provided instead (docs/DATASETS.md, "
                  "data/dataset_checksums.json)",
    },
    {
        "item": "per-window prediction CSVs (~600 MB, one per "
                "dataset-model cell) and fitted model bundles "
                "(runs/comnet_models/*.joblib, up to 113 MB)",
        "reason": "exceed GitHub file-size limits; the derived "
                  "detection-quality artefacts they feed "
                  "(results/comnet/detection_quality/) are shipped and "
                  "checksummed; bundles regenerate deterministically "
                  "(seed 42) via src/streaming/train.py once datasets "
                  "are obtained; external archive hosting is pending "
                  "(see KNOWN_LIMITATIONS.md)",
    },
    {
        "item": "invalidated artefacts (streaming_stress.csv, "
                "multi_budget_streaming.csv, *-paper-realtime.json)",
        "reason": "invalidated during the final submission audit "
                  "(reports/COMNET_P0_RESULT_AUDIT.md) and therefore "
                  "excluded; scripts/verify_artefacts.py fails if any "
                  "reappears",
    },
]


# Environment-derived metadata is versioned but NOT part of the
# measurement-artefact manifest: regenerating it on a different host
# (e.g. CI with only direct requirements installed) may legitimately
# change its bytes, which must not read as artefact corruption.
EXCLUDE = {"reports/SBOM.json", "reports/DEPENDENCY_LICENSES.csv"}


def iter_files():
    for root in ARTEFACT_ROOTS:
        p = CODE / root
        if p.is_file():
            yield p
        elif p.is_dir():
            for f in sorted(p.rglob("*")):
                if (f.is_file() and f.name != ".gitkeep"
                        and f.relative_to(CODE).as_posix() not in EXCLUDE):
                    yield f


def main():
    lines = []
    inventory = {}
    total = 0
    for f in iter_files():
        rel = f.relative_to(CODE).as_posix()
        h = hashlib.sha256(f.read_bytes()).hexdigest()
        lines.append(f"{h}  {rel}")
        top = rel.split("/")[0]
        inventory.setdefault(top, {"files": 0, "bytes": 0})
        inventory[top]["files"] += 1
        inventory[top]["bytes"] += f.stat().st_size
        total += 1
    man = CODE / "artefacts" / "checksums.sha256"
    man.parent.mkdir(exist_ok=True)
    man.write_text("\n".join(lines) + "\n")

    manifest = {
        "name": "AI-IDS-Analyzer public release",
        "generated_by": "scripts/make_release_manifest.py",
        "date": str(date.today()),
        "artefact_files": total,
        "inventory": inventory,
        "checksum_manifest": "artefacts/checksums.sha256",
        "published_results_registry": "results/published_results_registry.json",
        "result_to_artefact_map": "artefacts/RESULT_TO_ARTEFACT_MAP.md",
        "expected_outputs": {
            "tables": sorted(p.name for p in
                             (CODE / "artefacts/expected_tables").glob("*")),
            "figures": sorted(p.name for p in
                              (CODE / "artefacts/expected_figures").glob("*")),
        },
        "not_distributed": NOT_DISTRIBUTED,
    }
    (CODE / "artefacts" / "release_manifest.json").write_text(
        json.dumps(manifest, indent=1) + "\n")
    print(f"wrote artefacts/checksums.sha256 ({total} files) and "
          f"artefacts/release_manifest.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
