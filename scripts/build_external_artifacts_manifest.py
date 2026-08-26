#!/usr/bin/env python3
"""Build/verify ``artefacts/external_artifacts_manifest.json``.

The manifest records every artefact that belongs to the study's record
but is NOT distributed in this Git repository (per-window prediction
CSVs and fitted model bundles exceeding GitHub size limits). Checksums
are computed from the authors' local artefacts of record, so the future
external archive (e.g. Zenodo) can be verified bit-for-bit against
what produced the paper.

Modes:
  --source-root <dir>   (authors only) recompute the manifest from the
                        local artefacts of record
  (no argument)         verify mode: check the manifest parses, has no
                        invented archive URLs/DOIs, and every entry
                        carries a checksum and a regeneration command

No archive exists yet: ``archive_url`` and ``doi`` are null and
``availability_status`` is "pending" — they must never be invented.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "artefacts" / "external_artifacts_manifest.json"


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def build(source_root: Path) -> dict:
    entries = []

    def add(src: Path, logical: str, art_id: str, desc: str,
            required_for: str, regen: str):
        entries.append({
            "artifact_id": art_id,
            "description": desc,
            "logical_path": logical,
            "source_checksum": "sha256:" + _sha256(src),
            "size_bytes": src.stat().st_size,
            "redistribution_status": "author-generated, redistributable "
                                     "(derived measurements, no raw "
                                     "third-party data rows beyond "
                                     "per-window labels/predictions)",
            "required_for": required_for,
            "regeneration_command": regen,
            "intended_archive": "Zenodo (or equivalent) — not created yet",
            "archive_url": None,
            "doi": None,
            "availability_status": "pending",
        })

    preds = sorted(p for p in source_root.glob("*.csv")
                   if "confusion" not in p.name)
    for p in preds:
        stem = p.stem  # <dataset>-<config>-<model>
        add(p, f"predictions/{p.name}", f"pred:{stem}",
            "per-window prediction CSV (canonical framework run)",
            "recomputing detection-quality metrics from raw predictions "
            "(the derived cells.csv/bootstrap_ci.csv ARE shipped and "
            "checksummed in results/comnet/detection_quality/)",
            f"python3 multi-tester.py with the corresponding runs/"
            f"*.yaml configuration (seed 42) after dataset preparation")
    bundles = sorted((source_root / "runs" / "comnet_models").glob("*.joblib"))
    for p in bundles:
        add(p, f"model_bundles/{p.name}", f"bundle:{p.stem}",
            "fitted model bundle (model + fitted preprocessor, seed 42)",
            "exact reuse of the fitted models of record for streaming "
            "replay without retraining",
            "python3 -m src.streaming.train after dataset preparation "
            "(deterministic, seed 42)")

    return {
        "generated_by": "scripts/build_external_artifacts_manifest.py",
        "note": "artefacts recorded but not distributed in-repo; "
                "archive hosting pending (never invent archive_url/doi)",
        "entry_count": len(entries),
        "total_bytes": sum(e["size_bytes"] for e in entries),
        "entries": entries,
    }


def verify() -> int:
    if not OUT.exists():
        print("[extman] FAIL: manifest missing", file=sys.stderr)
        return 1
    m = json.loads(OUT.read_text())
    bad = []
    for e in m["entries"]:
        if e.get("availability_status") == "pending" and (
                e.get("archive_url") or e.get("doi")):
            bad.append((e["artifact_id"], "pending entry has URL/DOI"))
        if not str(e.get("source_checksum", "")).startswith("sha256:"):
            bad.append((e["artifact_id"], "missing checksum"))
        if not e.get("regeneration_command"):
            bad.append((e["artifact_id"], "missing regeneration command"))
    if len(m["entries"]) != m.get("entry_count"):
        bad.append(("<manifest>", "entry_count mismatch"))
    if bad:
        for b in bad:
            print(f"[extman] FAIL {b}", file=sys.stderr)
        return 1
    print(f"[extman] PASS: {m['entry_count']} external artefacts, "
          f"{m['total_bytes']/1e9:.2f} GB, all pending entries have "
          f"checksums and no invented URLs/DOIs")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-root", type=Path, default=None)
    args = ap.parse_args()
    if args.source_root:
        m = build(args.source_root)
        OUT.write_text(json.dumps(m, indent=1) + "\n")
        print(f"[extman] wrote {OUT.relative_to(REPO)}: "
              f"{m['entry_count']} entries, {m['total_bytes']/1e9:.2f} GB")
    return verify()


if __name__ == "__main__":
    sys.exit(main())
