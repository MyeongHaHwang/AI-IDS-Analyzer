#!/usr/bin/env python3
"""Populate ``paper_outputs/`` from the expected outputs of record.

``paper_outputs/`` is the reader-facing view of the published outputs:

  paper_outputs/tables/   — every published .tex table of record
  paper_outputs/figures/  — every published data-driven figure of record
  paper_outputs/values/values.json — all registered full-precision values

The files are copied from ``artefacts/expected_tables`` and
``artefacts/expected_figures`` (the checksummed outputs of record) with
source==destination SHA-256 equality asserted; nothing is regenerated
or edited here (regeneration + comparison is
``scripts/verify_artefacts.py``'s job). Exit 1 on any hash mismatch.
"""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    plan = [
        (REPO / "artefacts" / "expected_tables", "*.tex",
         REPO / "paper_outputs" / "tables"),
        (REPO / "artefacts" / "expected_figures", "*.pdf",
         REPO / "paper_outputs" / "figures"),
        (REPO / "artefacts" / "expected_tables", "values.json",
         REPO / "paper_outputs" / "values"),
    ]
    n = 0
    for srcdir, pat, dstdir in plan:
        dstdir.mkdir(parents=True, exist_ok=True)
        for src in sorted(srcdir.glob(pat)):
            dst = dstdir / src.name
            shutil.copy2(src, dst)
            if _sha(src) != _sha(dst):
                print(f"[paper_outputs] FAIL checksum mismatch: {dst}",
                      file=sys.stderr)
                return 1
            n += 1
    print(f"[paper_outputs] PASS: {n} files copied from the outputs of "
          f"record with source==destination SHA-256 verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
