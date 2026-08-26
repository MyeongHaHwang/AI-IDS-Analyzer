#!/usr/bin/env python3
"""§16 pre-compilation consistency checks (revision 2).
Writes results/cn_revision/validation/VALIDATION_REPORT.md; exit 1 on FAIL.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parents[1]
REV = CODE / "results" / "cn_revision"
PAPER = Path(__import__("os").environ.get("AIIDS_PAPER_DIR") or CODE / "outputs" / "paper")
R = []


def chk(name, ok, detail=""):
    R.append((name, bool(ok), str(detail)[:140]))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")


def main() -> int:
    # 1. causal-window invariant tests
    r = subprocess.run([sys.executable,
                        str(CODE / "tests/test_causal_windows.py")],
                       capture_output=True, text=True)
    chk("causal-window invariant tests", r.returncode == 0,
        r.stdout.strip().splitlines()[-1] if r.stdout else "")

    # 2. queue accounting closes in every run
    runs = REV / "processed/openloop_runs.csv"
    if runs.exists():
        d = pd.read_csv(runs)
        i1 = (d.enqueue_attempted == d.admitted + d.dropped)
        i2 = (d.admitted == d.completed_by_end + d.in_service_at_end +
              d.residual_at_end)
        chk("queue accounting identity 1", bool(i1.all()),
            f"{int((~i1).sum())} violations / {len(d)} runs")
        chk("queue accounting identity 2", bool(i2.all()),
            f"{int((~i2).sum())} violations")
        # 3. percentages in range
        pc = [c for c in d.columns if c.endswith("_ratio")]
        okp = all(((pd.to_numeric(d[c], errors="coerce").dropna()
                    .between(-1e-9, 1 + 1e-9)).all()) for c in pc)
        chk("ratios within [0,1]", okp, ",".join(pc))
        # 4. offered rate vs attempts
        rate_cells = d[pd.to_numeric(d.target_rate_wps,
                                     errors="coerce").notna()]
        dev = abs(rate_cells.achieved_attempt_rate_wps -
                  rate_cells.target_rate_wps) / rate_cells.target_rate_wps
        chk("producer within 0.5% of target (else flagged)",
            bool((rate_cells.producer_rate_ok |
                  (dev > 0.005)).all()),
            f"max dev {100*dev.max():.3f}%; "
            f"{int((~rate_cells.producer_rate_ok.astype(bool)).sum())} flagged")
    else:
        chk("openloop runs present", False, "no openloop_runs.csv yet")

    # 5. schedule hashes identical across models
    sh = REV / "validation/schedule_hash_check.json"
    if sh.exists():
        v = json.loads(sh.read_text())["violations"]
        chk("schedule hash identical across models", not v, v)
    else:
        chk("schedule hash check present", False, "missing")

    # 6. tables only from validated files (generated markers)
    gen = list((PAPER / "tables_generated").glob("t_*.tex"))
    ok = all("AUTO-GENERATED" in t.read_text() for t in gen)
    chk("all main tables auto-generated", ok, f"{len(gen)} tables")

    # 7. manuscript inputs exist
    missing = []
    for sec in (PAPER / "sections_comnet").glob("*.tex"):
        for m in re.findall(r"\\input\{([^}]+)\}", sec.read_text()):
            p = PAPER / (m if m.endswith(".tex") else m + ".tex")
            if not p.exists():
                missing.append(m)
    for sec in (PAPER / "sections_comnet").glob("*.tex"):
        for m in re.findall(r"\\includegraphics\[[^\]]*\]\{([^}]+)\}",
                            sec.read_text()):
            if not (PAPER / m).exists():
                missing.append(m)
    chk("no missing figure/table inputs", not missing, missing[:4])

    # 8. headline claims check (banned/required phrasing)
    r = subprocess.run([sys.executable,
                        str(CODE / "scripts/derive_cn_rev_claims.py")],
                       capture_output=True, text=True)
    chk("headline claims supported", r.returncode == 0,
        (r.stdout.strip().splitlines() or [""])[-1])

    # 9. FPR/FNR definition consistency (binary-only operational rates)
    txt = "\n".join(p.read_text() for p in
                    (PAPER / "sections_comnet").glob("*.tex"))
    chk("no multiclass FPR/FNR reported",
        "multiclass FPR" not in txt.replace("no multiclass FPR", ""))

    lines = ["# VALIDATION REPORT (revision 2)", ""]
    for n, o, dt in R:
        lines.append(f"- [{'PASS' if o else 'FAIL'}] {n} — {dt}")
    fails = sum(1 for _, o, _ in R if not o)
    lines.append(f"\n{len(R)} checks, {fails} failures")
    (REV / "validation/VALIDATION_REPORT.md").write_text(
        "\n".join(lines) + "\n")
    print(f"{len(R)} checks, {fails} failures")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
