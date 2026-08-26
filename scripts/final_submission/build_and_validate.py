#!/usr/bin/env python3
"""Single reproducible entry point for the Computer Networks
submission: regenerate everything from artefacts, validate all
consistency invariants, build both PDFs, package the artifact ZIP, and
exit nonzero on any P0 failure.

Run: python3 scripts/final_submission/build_and_validate.py
Skip LaTeX/packaging (fast checks only): add --no-build
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[2]
PAPER = Path(__import__("os").environ.get("AIIDS_PAPER_DIR") or CODE / "outputs" / "paper")
PY = sys.executable

STEPS_FAILED: list[str] = []


def run(name: str, cmd: list[str], cwd: Path = CODE,
        p0: bool = True) -> bool:
    print(f"\n=== {name} ===")
    r = subprocess.run(cmd, cwd=cwd)
    ok = r.returncode == 0
    if not ok:
        print(f"*** {name} FAILED (rc={r.returncode})")
        if p0:
            STEPS_FAILED.append(name)
    return ok


def latex_log_gate() -> bool:
    """Zero errors / undefined refs / missing chars in a fresh build."""
    ok = True
    for tex in ("main_submission_build.tex", "supplementary.tex"):
        r = subprocess.run(["tectonic", tex], cwd=PAPER,
                           capture_output=True, text=True)
        log = r.stdout + r.stderr
        bad = [l for l in log.splitlines() if re.search(
            r"error|Missing character|undefined reference|"
            r"undefined citation|multiply defined", l, re.I)]
        if r.returncode != 0 or bad:
            print(f"*** LaTeX gate FAILED for {tex}: "
                  f"{(bad or ['rc!=0'])[:3]}")
            ok = False
        else:
            print(f"[ok] {tex}: clean build")
    return ok


def pdf_gate() -> bool:
    ok = True
    for name, min_pages in (("main_submission_build.pdf", 25),
                            ("supplementary.pdf", 20)):
        p = PAPER / name
        r = subprocess.run(["pdfinfo", str(p)], capture_output=True,
                           text=True)
        pages = int(re.search(r"Pages:\s+(\d+)", r.stdout).group(1))
        fonts = subprocess.run(["pdffonts", str(p)], capture_output=True,
                               text=True).stdout
        unembedded = [l for l in fonts.splitlines()[2:]
                      if l and " no " in f" {l.split()[-4]} "]
        if pages < min_pages or unembedded:
            print(f"*** PDF gate {name}: pages={pages} "
                  f"unembedded={len(unembedded)}")
            ok = False
        else:
            print(f"[ok] {name}: {pages} pages, all fonts embedded")
    return ok


def main() -> int:
    fast = "--no-build" in sys.argv
    # 1-2: artefact availability + registry
    run("registry (validates raw artefact availability)",
        [PY, "scripts/final_submission/build_registry.py"])
    # 3: regenerate all tables/figures
    run("derived FPR detail",
        [PY, "scripts/final_submission/causal_fpr_detail.py"])
    run("main+supp tables (comnet)",
        [PY, "scripts/generate_comnet_tables.py"])
    run("supp tables", [PY, "scripts/generate_comnet_supp_tables.py"])
    run("cn_rev tables/figures", [PY, "scripts/generate_cn_rev_tables.py"])
    # 4-5: invariant tests + consistency validation
    run("causal-window invariant tests",
        [PY, "tests/test_causal_windows.py"])
    run("submission invariant tests",
        [PY, "tests/test_submission_invariants.py"])
    run("submission consistency validator (incl. limits, wording, "
        "main/supp identity)",
        [PY, "scripts/final_submission/validate_submission_consistency.py"])
    run("legacy cn_rev validator", [PY, "scripts/validate_cn_rev.py"],
        p0=False)
    if not fast:
        # 6-10: build PDFs + gates
        if not latex_log_gate():
            STEPS_FAILED.append("latex_log_gate")
        if not pdf_gate():
            STEPS_FAILED.append("pdf_gate")
        # 11: render pages for visual inspection
        qa = PAPER / "submission" / "page_renders"
        qa.mkdir(exist_ok=True)
        for pdf, pre in (("main_submission_build.pdf", "main"),
                         ("supplementary.pdf", "supp")):
            subprocess.run(["pdftoppm", "-png", "-r", "72",
                            str(PAPER / pdf), str(qa / pre)])
        print(f"[ok] page renders -> {qa}")
        # copy submission deliverables
        import shutil
        shutil.copy2(PAPER / "main_submission_build.pdf",
                     PAPER / "submission/main_manuscript.pdf")
        shutil.copy2(PAPER / "supplementary.pdf",
                     PAPER / "submission/supplementary_material.pdf")
        # 12: artifact package
        run("artifact package (build + clean-dir checksum verify)",
            [PY, "scripts/final_submission/build_artifact_package.py"])
    # 13: verdict
    rep = json.loads((PAPER / "submission/CONSISTENCY_REPORT.json")
                     .read_text())
    print(f"\n=== SUMMARY === consistency {rep['n_pass']}/"
          f"{rep['n_pass'] + rep['n_fail']} PASS; "
          f"steps failed: {STEPS_FAILED or 'none'}")
    if STEPS_FAILED or rep["n_fail"]:
        print("VERDICT: FAIL")
        return 1
    print("VERDICT: PASS (technical criteria; author-input items in "
          "paper/FINAL_AUTHOR_INPUT_REQUIRED.md remain)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
