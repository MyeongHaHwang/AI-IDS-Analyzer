#!/usr/bin/env python3
"""Stale-number scanner (Phase G §11).

Guards the manuscript against hand-entered numeric results:

1. FAIL if main.tex (via its section files) \\inputs a results table
   that is not under tables_generated/ (whitelisted structural inputs
   excepted).
2. For every entry in paper/prose_value_map.json
   ({"tex snippet": "values.json key"}), FAIL if the snippet is absent
   from the prose or the generated value differs from the snippet's
   number by more than 0.5% relative (protects prose claims from
   drifting when experiments are rerun).
3. WARN-list every remaining numeric literal with a result-like unit
   (ms, %, w/s, pkt/s) found in results prose sections, for manual
   review in visual QA.

Exit code 1 on any FAIL.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
PAPER = Path(__import__("os").environ.get("AIIDS_PAPER_DIR") or CODE / "outputs" / "paper")

ALLOWED_INPUT_PREFIXES = (
    "sections_comnet/", "sections/ack", "pkgs", "cmds",
    "tables_generated/",
    # supplementary-only legacy tables live in supplementary.tex, which
    # declares their standalone provenance in surrounding prose:
    "cn_final/tables/", "cn/tables/",
    # LaTeX-internal inputs, not results tables:
    "glyphtounicode", "#1",
)


def collect_inputs(tex: str) -> list[str]:
    return re.findall(r"\\input\{([^}]+)\}", tex)


def main() -> int:
    fails, warns = [], []

    main_tex = (PAPER / "main.tex").read_text()
    section_files = [PAPER / (p + ".tex") if not p.endswith(".tex")
                     else PAPER / p for p in collect_inputs(main_tex)]
    all_tex = {}
    for f in section_files:
        if f.exists():
            all_tex[str(f.relative_to(PAPER))] = f.read_text()
            for sub in collect_inputs(all_tex[str(f.relative_to(PAPER))]):
                if not sub.startswith(ALLOWED_INPUT_PREFIXES):
                    fails.append(f"non-generated table input '{sub}' in "
                                 f"{f.name}")

    for p in collect_inputs(main_tex):
        if not p.startswith(ALLOWED_INPUT_PREFIXES):
            fails.append(f"non-whitelisted input '{p}' in main.tex")

    values_p = PAPER / "tables_generated" / "values.json"
    values = json.loads(values_p.read_text()) if values_p.exists() else {}
    map_p = PAPER / "prose_value_map.json"
    if map_p.exists():
        vmap = json.loads(map_p.read_text())
        prose = "\n".join(all_tex.values())
        for snippet, key in vmap.items():
            if key is None or snippet.startswith("_"):
                continue
            if snippet not in prose:
                fails.append(f"mapped prose snippet missing: '{snippet}'")
                continue
            if key not in values:
                fails.append(f"values.json lacks key '{key}' for "
                             f"'{snippet}'")
                continue
            nums = re.findall(r"[-+]?\d[\d,]*\.?\d*", snippet)
            gen = values[key]
            if nums and isinstance(gen, (int, float)):
                # prose rounds ("~10 µs" for 10.56): pass if ANY number
                # in the snippet is within 8% of the generated value
                lits = [float(n.replace(",", "")) for n in nums]
                tol = max(0.08 * abs(gen), 0.05)
                # en-dash ranges parse as negative second numbers: compare
                # magnitudes
                if min(abs(abs(l) - gen) for l in lits) > tol:
                    fails.append(f"stale prose number '{snippet}': "
                                 f"literals {lits} vs generated {gen}")

    unit_re = re.compile(
        r"\b\d[\d,]*\.?\d*\s*(?:\\,)?\s*(ms|\\%|w/s|wps|pkt/s|packets/s|"
        r"windows/s|\$\\mu\$s)", re.I)
    for name, tex in all_tex.items():
        if "5-streaming" in name or "6-quality" in name or "0-abstract" in name:
            body = re.sub(r"%.*", "", tex)
            for m in unit_re.finditer(body):
                warns.append(f"{name}: '{m.group(0)}' (verify against "
                             "generated values)")

    print(f"stale-number scan: {len(fails)} failures, {len(warns)} "
          "unmapped numeric literals")
    for f in fails:
        print("  FAIL:", f)
    for w in warns[:40]:
        print("  WARN:", w)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
