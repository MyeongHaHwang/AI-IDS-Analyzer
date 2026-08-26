#!/usr/bin/env python3
"""Artefact-verification profile.

Regenerates every published table and figure from the recorded
measurement artefacts shipped in this repository and fails on any
divergence from the outputs of record:

  1. registry integrity — every artefact named in
     results/published_results_registry.json exists and matches its
     recorded SHA-256 prefix;
  2. invalidated artefacts — files invalidated during the final audit
     must NOT be present in the repository;
  3. regeneration — all table/figure generators are re-run into
     outputs/verify/paper/ (published artefacts are never overwritten);
  4. display comparison — regenerated .tex tables are byte-compared
     against artefacts/expected_tables/;
  5. full-precision comparison — regenerated values.json is compared
     numerically against the expected values.json (297 values), so a
     display rounding cannot hide a full-precision disagreement;
  6. registry recomputation — build_registry.py is re-run and its
     headline_values are compared against the shipped registry;
  7. figure regeneration — expected figures must be rebuilt and
     non-trivial (PDF bytes are not stable across matplotlib runs, so
     figures are checked for successful regeneration, not byte
     equality);
  8. checksum manifest — every file listed in
     artefacts/checksums.sha256 must match.

Exit code 0 iff every check passes.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
VERIFY = CODE / "outputs" / "verify"
PAPER_OUT = VERIFY / "paper"
ERRORS: list[str] = []

INVALIDATED = [
    "results/cn/streaming_stress/streaming_stress.csv",
    "results/cn_final/multi_budget_streaming.csv",
]

GENERATORS = [
    "scripts/generate_comnet_tables.py",
    "scripts/generate_comnet_supp_tables.py",
    "scripts/generate_cn_rev_tables.py",
    "scripts/generate_comnet_relwork_table.py",
]

EXPECTED_FIGURES = ["fig_cd_ranks.pdf", "fig_pareto_v2.pdf",
                    "fig_producer_lateness.pdf"]


def err(msg):
    ERRORS.append(msg)
    print("[verify] FAIL", msg)


def ok(msg):
    print("[verify] ok  ", msg)


def sha12(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:12]


def check_registry_integrity():
    reg = json.loads((CODE / "results/published_results_registry.json").read_text())
    pairs = set()

    def walk(o):
        if isinstance(o, dict):
            if "path" in o and "sha256_12" in o:
                pairs.add((o["path"], o["sha256_12"]))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(reg)
    bad = 0
    for rel, h in sorted(pairs):
        f = CODE / rel
        if not f.exists():
            err(f"registry artefact missing: {rel}")
            bad += 1
        elif sha12(f) != h:
            err(f"registry checksum mismatch: {rel}")
            bad += 1
    if not bad:
        ok(f"registry integrity: {len(pairs)} artefacts verified")
    return reg


def check_invalidated_absent():
    bad = [p for p in INVALIDATED if (CODE / p).exists()]
    stray = sorted((CODE / "runs").glob("*-paper-realtime.json"))
    for p in bad:
        err(f"invalidated artefact present: {p}")
    for p in stray:
        err(f"invalidated artefact present: {p.relative_to(CODE)}")
    if not bad and not stray:
        ok("invalidated artefacts absent")


def regenerate():
    if PAPER_OUT.exists():
        shutil.rmtree(PAPER_OUT)
    PAPER_OUT.mkdir(parents=True)
    env = dict(os.environ, AIIDS_PAPER_DIR=str(PAPER_OUT),
               MPLBACKEND="Agg")
    for g in GENERATORS:
        r = subprocess.run([sys.executable, str(CODE / g)], env=env,
                           capture_output=True, text=True, cwd=CODE)
        if r.returncode < 0:
            # Native-library warm-up crash (signal-killed, e.g.
            # SIGSEGV) on a heavy matplotlib/BLAS run; a genuine
            # generator defect fails deterministically with a positive
            # exit code and a traceback. Retry exactly once and report
            # the crash visibly — the byte-level table comparison
            # below is unaffected either way.
            print(f"[verify] warn generator crashed "
                  f"(rc={r.returncode}): {g}; retrying once")
            r = subprocess.run([sys.executable, str(CODE / g)], env=env,
                               capture_output=True, text=True, cwd=CODE)
        if r.returncode != 0:
            err(f"generator failed: {g}\n{r.stderr[-800:]}")
        else:
            ok(f"regenerated via {g}")


def compare_tables():
    exp_dir = CODE / "artefacts" / "expected_tables"
    gen_dir = PAPER_OUT / "tables_generated"
    expected = sorted(p.name for p in exp_dir.glob("*.tex"))
    generated = sorted(p.name for p in gen_dir.glob("*.tex")) \
        if gen_dir.exists() else []
    missing = [n for n in expected if n not in generated]
    extra = [n for n in generated if n not in expected]
    for n in missing:
        err(f"expected table not regenerated: {n}")
    for n in extra:
        err(f"unexpected extra table generated: {n}")
    n_same = 0
    for n in expected:
        if n in missing:
            continue
        if (exp_dir / n).read_bytes() == (gen_dir / n).read_bytes():
            n_same += 1
        else:
            e = (exp_dir / n).read_text().splitlines()
            g = (gen_dir / n).read_text().splitlines()
            first = next((i for i, (a, b) in enumerate(zip(e, g)) if a != b),
                         min(len(e), len(g)))
            err(f"table diverges from record: {n} (first diff at line "
                f"{first + 1})")
    if n_same == len(expected) and not extra:
        ok(f"display tables byte-identical to record: {n_same}/{len(expected)}")


def compare_values():
    exp = json.loads((CODE / "artefacts/expected_tables/values.json").read_text())
    gp = PAPER_OUT / "tables_generated" / "values.json"
    if not gp.exists():
        err("regenerated values.json missing")
        return
    gen = json.loads(gp.read_text())
    bad = 0
    for k, v in exp.items():
        if k not in gen:
            err(f"full-precision value missing: {k}")
            bad += 1
            continue
        g = gen[k]
        if isinstance(v, float) and isinstance(g, float):
            if not (math.isclose(v, g, rel_tol=0, abs_tol=0) or v == g):
                err(f"full-precision divergence: {k}: {v} != {g}")
                bad += 1
        elif v != g:
            err(f"full-precision divergence: {k}: {v!r} != {g!r}")
            bad += 1
    for k in gen:
        if k not in exp:
            err(f"unexpected new full-precision value: {k}")
            bad += 1
    if not bad:
        ok(f"full-precision values identical: {len(exp)}/{len(exp)}")


def recompute_registry(shipped):
    """Re-run build_registry.py and compare headline_values and artefact
    hashes; the shipped registry file is restored byte-identically."""
    reg_path = CODE / "results/published_results_registry.json"
    inv_path = CODE / "results/final_submission_audit/publication_inventory.csv"
    backup = {p: p.read_bytes() for p in (reg_path, inv_path) if p.exists()}
    env = dict(os.environ, AIIDS_PAPER_DIR=str(PAPER_OUT), MPLBACKEND="Agg")
    try:
        r = subprocess.run(
            [sys.executable, str(CODE / "scripts/final_submission/build_registry.py")],
            env=env, capture_output=True, text=True, cwd=CODE)
        if r.returncode != 0:
            err(f"build_registry.py failed:\n{r.stderr[-800:]}")
            return
        fresh = json.loads(reg_path.read_text())
        if fresh.get("headline_values") != shipped.get("headline_values"):
            hv_f, hv_s = fresh["headline_values"], shipped["headline_values"]
            diffs = [k for k in hv_s if hv_f.get(k) != hv_s[k]]
            diffs += [k for k in hv_f if k not in hv_s]
            err(f"registry headline_values diverge: {diffs[:10]}")
        else:
            ok(f"registry headline_values reproduce: "
               f"{len(shipped['headline_values'])} values")
    finally:
        for p, data in backup.items():
            p.write_bytes(data)
    for p, data in backup.items():
        if p.read_bytes() != data:
            err(f"failed to restore {p.relative_to(CODE)}")


def check_figures():
    gen_dir = PAPER_OUT / "figures_generated"
    for n in EXPECTED_FIGURES:
        f = gen_dir / n
        if not f.exists() or f.stat().st_size < 1024:
            err(f"figure not regenerated: {n}")
        else:
            ok(f"figure regenerated: {n} ({f.stat().st_size} B)")


def check_manifest():
    man = CODE / "artefacts" / "checksums.sha256"
    if not man.exists():
        err("artefacts/checksums.sha256 missing")
        return
    bad = n = 0
    for line in man.read_text().splitlines():
        if not line.strip():
            continue
        h, rel = line.split(maxsplit=1)
        rel = rel.strip().lstrip("*")
        f = CODE / rel
        n += 1
        if not f.exists():
            err(f"manifest file missing: {rel}")
            bad += 1
        elif hashlib.sha256(f.read_bytes()).hexdigest() != h:
            err(f"manifest checksum mismatch: {rel}")
            bad += 1
    if not bad:
        ok(f"checksum manifest verified: {n} files")


def main():
    shipped = check_registry_integrity()
    check_invalidated_absent()
    regenerate()
    compare_tables()
    compare_values()
    recompute_registry(shipped)
    check_figures()
    check_manifest()
    print()
    if ERRORS:
        print(f"[verify] RESULT: FAIL ({len(ERRORS)} problem(s))")
        return 1
    print("[verify] RESULT: PASS — all published tables and figures "
          "regenerate from the recorded artefacts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
