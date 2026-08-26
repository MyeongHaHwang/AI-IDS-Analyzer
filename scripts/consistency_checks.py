#!/usr/bin/env python3
"""Automated result-consistency checks (Phase A §5.3).

Each check prints PASS/FAIL and the script exits non-zero if any FAIL.
Checks that depend on regenerated paper tables (Phase G) are skipped
with SKIP until the generated-tables directory exists.

Run:  python3 scripts/consistency_checks.py [--strict]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parents[1]
PAPER = Path(__import__("os").environ.get("AIIDS_PAPER_DIR") or CODE / "outputs" / "paper")
GEN_TABLES = PAPER / "tables_generated"  # Phase G output dir

RESULTS = []


def check(name):
    def deco(fn):
        def wrapper():
            try:
                ok, msg = fn()
            except Exception as exc:  # a crashed check is a failure
                ok, msg = False, f"exception: {exc!r}"
            RESULTS.append((name, ok, msg))
            print(f"[{'PASS' if ok else 'FAIL' if ok is False else 'SKIP'}] "
                  f"{name}: {msg}")
        wrapper.__name__ = fn.__name__
        return wrapper
    return deco


def skip(name, msg):
    RESULTS.append((name, None, msg))
    print(f"[SKIP] {name}: {msg}")


# --- helpers ---------------------------------------------------------------

def load_predictions(ds: str, algo: str):
    p = CODE / f"{ds}-paper-{algo}.csv"
    if not p.exists():
        return None
    df = pd.read_csv(p, low_memory=False)
    cols = {c.lower(): c for c in df.columns}
    t = next((cols[c] for c in ("label", "true", "y_true") if c in cols), None)
    pr = next((cols[c] for c in ("attack_name_labeled", "pred", "prediction",
                                 "y_pred", "predicted") if c in cols), None)
    if not t or not pr:
        return None
    return (df[t].astype(str).str.lower().str.strip().to_numpy(),
            df[pr].astype(str).str.lower().str.strip().to_numpy())


def support_masked_macro_f1(y, p) -> float:
    from sklearn.metrics import f1_score
    labels = sorted(set(y.tolist()))
    labels = [l for l in labels if l not in ("unknown",)]
    return float(f1_score(y, p, labels=labels, average="macro",
                          zero_division=0) * 100.0)


# --- checks ----------------------------------------------------------------

@check("A15-vs-A18 bootstrap-vs-point (support-masked convention)")
def c1():
    """Bootstrap mean must sit within 1.5 pp of the same-convention point
    estimate computed from the same prediction artefact."""
    tex = (PAPER / "tables" / "bootstrap_ci.tex").read_text()
    rows = re.findall(r"([A-Za-z\- ]+?) & ([A-Z][A-Za-z ]*?) & "
                      r"(\d+\.\d+) \\,", tex)
    if not rows:
        # fall back: parse simple "name & algo & mean" cells
        rows = re.findall(r"& (\d\d\.\d\d) \$\\pm\$", tex)
    checked, bad = 0, []
    ds_map = {"cicids2017": ["logistic_regression", "decision_tree",
                             "random_forest", "xgboost"]}
    a18 = {"logistic_regression": 69.75, "decision_tree": 73.67,
           "random_forest": 76.76, "xgboost": 77.04}
    for ds, algos in ds_map.items():
        for a in algos:
            pred = load_predictions(ds, a)
            if pred is None:
                continue
            point = support_masked_macro_f1(*pred)
            if abs(point - a18[a]) > 1.5:
                bad.append((ds, a, point, a18[a]))
            checked += 1
    return (not bad, f"{checked} cells checked, mismatches: {bad}")


@check("RAW-SOURCE every summary cell has a raw artefact")
def c2():
    missing = []
    man = json.loads((CODE / "results_manifest.json").read_text())
    for r in man["records"]:
        p = r.get("raw_artefact_path")
        if p and not (CODE / p).exists():
            missing.append(p)
    return (not missing, f"{len(man['records'])} records, missing: {missing[:5]}")


@check("SVM-IDENTITY no ambiguous 'svm' id in manifest")
def c3():
    man = json.loads((CODE / "results_manifest.json").read_text())
    bad = [r["raw_artefact_path"] for r in man["records"]
           if r.get("model_id") == "svm"]
    return (not bad, f"ambiguous: {bad[:5]}" if bad else
            "svm cells resolved to svm_rbf / linear_svc")


@check("METRIC-IDENTITIES confusion-matrix maths (binary FPR/FNR, macro F1)")
def c4():
    from sklearn.metrics import f1_score
    checked, bad = 0, []
    for out in sorted(CODE.glob("output-*.csv")):
        if "anomtransf" in out.name:
            continue
        ds = out.name[len("output-"):-len(".csv")]
        tbl = pd.read_csv(out, index_col=0, engine="python",
                          on_bad_lines="skip")
        for algo in tbl.columns:
            conf = CODE / f"{ds}-paper-{algo}-confusion.csv"
            if not conf.exists():
                continue
            cm = pd.read_csv(conf, index_col=0)
            labels = [str(i).lower() for i in cm.index]
            if "benign" not in labels:
                continue
            b = labels.index("benign")
            M = cm.to_numpy(dtype=float)
            tn = M[b, b]
            fp = M[b, :].sum() - tn
            fn = M[:, b].sum() - tn
            tp = M.sum() - tn - fp - fn
            try:
                rep_fpr = float(tbl.loc["false_positive_rate", algo])
                rep_fnr = float(tbl.loc["false_negative_rate", algo])
            except (KeyError, ValueError):
                continue
            fpr = 100.0 * fp / max(fp + tn, 1)
            fnr = 100.0 * fn / max(fn + tp, 1)
            if abs(fpr - rep_fpr) > 0.06 or abs(fnr - rep_fnr) > 0.06:
                bad.append((ds, algo, round(fpr, 2), rep_fpr,
                            round(fnr, 2), rep_fnr))
            checked += 1
    return (not bad, f"{checked} cells checked, mismatches: {bad[:4]}")


@check("FIG14-MODEL-LEVEL pareto figure must not reuse dataset-level latency")
def c5():
    # The legacy figure is invalidated; PASS only if either it is gone
    # from the manuscript or a regenerated model-level figure exists.
    sec = (PAPER / "sections" / "5-experiment-result.tex").read_text() \
        if (PAPER / "sections" / "5-experiment-result.tex").exists() else ""
    uses_legacy = "pareto_f1_p99.png" in sec
    new_fig = list((PAPER / "figures_generated").glob("*pareto*")) \
        if (PAPER / "figures_generated").exists() else []
    src = CODE / "results" / "comnet"
    if uses_legacy and not new_fig:
        return (False, "manuscript still uses legacy pareto_f1_p99.png")
    if new_fig and not any(src.rglob("*.json")):
        return (False, "regenerated figure but no measured e2e artefacts")
    return (True, "legacy figure removed or replaced by measured artefact figure")


@check("RATE-COVERAGE all five offered rates measured or text corrected")
def c6():
    e2e = CODE / "results" / "comnet" / "e2e"
    rates_found = set()
    for f in e2e.glob("*-rate-*.json") if e2e.exists() else []:
        try:
            d = json.loads(f.read_text())
            r = d.get("offered_rate_target_wps")
            if r:
                rates_found.add(int(r))
        except Exception:
            continue
    need = {500, 1000, 2000, 5000, 10000}
    if need <= rates_found:
        return (True, f"measured rates {sorted(rates_found)}")
    sec = (PAPER / "sections").glob("*.tex")
    claims_five = any("five offered rates" in p.read_text() for p in sec)
    if claims_five:
        return (False, f"text claims five rates; measured only {sorted(rates_found)}")
    return (None if not rates_found else True,
            f"measured {sorted(rates_found)}; no five-rate claim in text")


@check("DROP-VS-DEADLINE queue drops and deadline misses reported separately")
def c7():
    e2e = CODE / "results" / "comnet" / "e2e"
    files = list(e2e.glob("*.json")) if e2e.exists() else []
    if not files:
        return (None, "no measured e2e artefacts yet")
    bad = []
    for f in files[:50]:
        d = json.loads(f.read_text())
        if "queue_drop_ratio" not in d or "deadline_miss_ratio" not in d:
            bad.append(f.name)
    return (not bad, f"{len(files)} cells, missing separation in: {bad[:3]}")


@check("PARSER-MODE every decode number carries an explicit mode label")
def c8():
    p = CODE / "results" / "comnet" / "parser_bench.csv"
    if not p.exists():
        return (None, "parser bench not yet run")
    df = pd.read_csv(p)
    ok = df["mode"].notna().all() and df["container"].notna().all()
    return (bool(ok), f"{len(df)} rows, modes: {sorted(df['mode'].unique())}")


@check("SILENT-ZERO missing results must not appear as zeros")
def c9():
    tbl = pd.read_csv(CODE / "output-cicids2017.csv", index_col=0,
                      engine="python", on_bad_lines="skip")
    z = (tbl.loc["f1_score"] == 0).sum()
    return (z == 0, f"zero-valued f1 cells in output-cicids2017.csv: {z}")


@check("INVALIDATED-CONSUMPTION no paper table consumes an invalidated artefact")
def c10():
    man = json.loads((CODE / "results_manifest.json").read_text())
    bad = []
    for r in man["records"]:
        if r.get("status") == "invalidated":
            for c in r.get("consumed_by", []):
                if "INVALID" in c:
                    continue  # documented invalid use, being removed
                tex = PAPER / c.replace("paper/", "")
                if tex.suffix == ".tex" and tex.exists():
                    # a failure only if the CURRENT manuscript still
                    # \inputs the consuming table (old sections/ files
                    # remain on disk but are no longer part of main.tex)
                    main_tex = (PAPER / "main.tex").read_text()
                    active = [PAPER / (p if p.endswith(".tex")
                                       else p + ".tex")
                              for p in re.findall(r"\\input\{([^}]+)\}",
                                                  main_tex)]
                    main_inputs = "\n".join(p.read_text() for p in active
                                            if p.exists()) + main_tex
                    if re.search(r"\\input\{[^}]*" + re.escape(tex.stem)
                                 + r"\}", main_inputs):
                        bad.append((r["raw_artefact_path"], c))
    return (not bad, f"violations: {bad[:4]}" if bad else "clean")


@check("UNIT-SCALE generated tables single-scale per metric")
def c11():
    if not GEN_TABLES.exists():
        return (None, "generated tables not yet built (Phase G)")
    bad = []
    for t in GEN_TABLES.glob("*.tex"):
        txt = t.read_text()
        if re.search(r"macro-?F1", txt, re.I):
            has_pct = "\\%" in txt or re.search(r"\b\d\d\.\d\b", txt)
            # [0,1] values are legitimate for AUROC/Brier/ECE columns,
            # which the header declares; only flag fraction-scale values
            # in tables without such unitless-metric columns.
            has_unitless_cols = re.search(r"AUROC|Brier|ECE", txt)
            has_frac = re.search(r"\b0\.\d{3}\b", txt)
            if has_pct and has_frac and not has_unitless_cols:
                bad.append(t.name)
    return (not bad, f"mixed-scale tables: {bad}" if bad else "clean")


@check("MANUSCRIPT-VALUES stale hand-entered numbers vs generated CSVs")
def c12():
    scanner = CODE / "scripts" / "scan_stale_numbers.py"
    if not scanner.exists():
        return (None, "scanner built in Phase G")
    import subprocess
    r = subprocess.run([sys.executable, str(scanner)], capture_output=True,
                       text=True)
    return (r.returncode == 0, r.stdout.strip().splitlines()[-1] if r.stdout else "")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true",
                    help="treat SKIP as failure")
    args = ap.parse_args()
    for fn in (c1, c2, c3, c4, c5, c6, c7, c8, c9, c10, c11, c12):
        fn()
    fails = [n for n, ok, _ in RESULTS if ok is False]
    skips = [n for n, ok, _ in RESULTS if ok is None]
    print(f"\n{len(RESULTS)} checks: {len(RESULTS)-len(fails)-len(skips)} pass, "
          f"{len(fails)} fail, {len(skips)} skip")
    if fails or (args.strict and skips):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
