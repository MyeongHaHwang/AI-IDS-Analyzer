#!/usr/bin/env python3
"""Generate the claim-evidence matrix from the published-results registry.

Single source of truth: ``results/published_results_registry.json``.
Every publication item (paper/supplement table or figure) becomes one
row linking the manuscript claim to its source artefacts, generator,
configuration, checksums, and verification method. Nothing is
hand-entered; re-running this script after a registry change refreshes
the matrix.

Outputs:
  reports/CLAIM_EVIDENCE_MATRIX.csv
  reports/CLAIM_EVIDENCE_MATRIX.json

Verification methods recorded per row (matching scripts/verify_artefacts.py):
  byte-identical-table  — .tex regenerated and compared byte-for-byte
  value-identical       — full-precision values compared via values.json
  figure-source-data    — figure source artefacts checksummed and the
                          figure regenerated (PDF bytes carry timestamp
                          metadata and are not byte-compared)
  static                — static content (diagram / related-work table)

Exit 1 if any referenced source artefact is missing on disk.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
REGISTRY = REPO / "results" / "published_results_registry.json"

PAPER_SECTIONS = {
    "main:T1": "2 Related work", "main:T2": "6.1 Parser benchmark",
    "main:T3": "4 Methodology (split audit)",
    "main:T4": "6.2 Causal ablation", "main:T5": "6.3 Open-loop validity",
    "main:T6": "6.4 Capacity", "main:T7": "6.4 Queue accounting",
    "main:T8": "6.5 Full pipeline", "main:T9": "6.6 Burst",
    "main:T10": "6.7 Micro-batching", "main:T11": "4 Datasets",
    "main:F1": "3 Architecture", "main:F2": "6.8 Ranking",
    "main:F3": "7 Discussion (Pareto)",
}


def _sha12(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:12]


def _section(item: str) -> str:
    key = item.split("_")[0]
    if key in PAPER_SECTIONS:
        return PAPER_SECTIONS[key]
    return "Supplementary material" if item.startswith("supp:") else "Main"


def _method(item: dict) -> str:
    tex = item.get("tex", "")
    gen = item.get("generation_script", "")
    if "static" in gen or item.get("experiment_group") in (None, "n/a"):
        if ".pdf" in tex or "figures" in tex:
            return "static"
    if ".pdf" in tex or "figures" in tex:
        return "figure-source-data"
    if gen == "static diagram":
        return "static"
    return "byte-identical-table + value-identical"


def main() -> int:
    reg = json.loads(REGISTRY.read_text())
    groups = reg["experiment_groups"]
    rows, missing = [], []
    for i, item in enumerate(reg["publication_items"], 1):
        gname = item.get("experiment_group") or "n/a"
        arts, sums = [], []
        for part in gname.split("+"):
            for a in groups.get(part, {}).get("artifacts", []):
                path = a["path"]
                arts.append(path)
                src = REPO / path
                if not src.exists():
                    missing.append(path)
                    sums.append(f"{a.get('sha256_12','?')} (MISSING)")
                else:
                    actual = _sha12(src)
                    rec = a.get("sha256_12", "")
                    sums.append(actual if actual == rec
                                else f"{actual} (REGISTRY SAYS {rec})")
        unc = "; ".join(
            groups.get(p, {}).get("uncertainty", {}).get("method", "")
            for p in gname.split("+") if groups.get(p, {}).get("uncertainty"))
        rows.append({
            "claim_id": f"CEM-{i:02d}",
            "paper_section": _section(item["publication_item"]),
            "paper_claim": (f"{item['publication_item']} "
                            f"({item.get('dataset','')}; "
                            f"{item.get('workload_mode','')})".strip()),
            "publication_item": item["publication_item"],
            "source_artefact": "; ".join(arts) or "static content",
            "generator": item.get("generation_script", ""),
            "configuration": gname,
            "checksum": "; ".join(sums) or "n/a",
            "verification_method": _method(item),
            "verification_status": item.get("verification_status", ""),
            "notes": unc or "",
        })

    outdir = REPO / "reports"
    outdir.mkdir(exist_ok=True)
    jpath = outdir / "CLAIM_EVIDENCE_MATRIX.json"
    cpath = outdir / "CLAIM_EVIDENCE_MATRIX.csv"
    jpath.write_text(json.dumps(
        {"generated_by": "scripts/build_claim_evidence_matrix.py",
         "source_of_truth": "results/published_results_registry.json",
         "rows": rows}, indent=1) + "\n")
    with open(cpath, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"[matrix] wrote {len(rows)} rows -> reports/CLAIM_EVIDENCE_MATRIX.{{csv,json}}")
    if missing:
        print(f"[matrix] FAIL missing artefacts: {missing}", file=sys.stderr)
        return 1
    bad = [r for r in rows if "REGISTRY SAYS" in r["checksum"]]
    if bad:
        print(f"[matrix] FAIL checksum divergence: "
              f"{[r['claim_id'] for r in bad]}", file=sys.stderr)
        return 1
    print("[matrix] PASS: every source artefact exists and matches its "
          "registered checksum")
    return 0


if __name__ == "__main__":
    sys.exit(main())
