#!/usr/bin/env python3
"""Submission consistency validator (final gate).

Fails (exit 1) on any P0 condition from the final-revision
specification: main/supplement divergence, mispaired CIs, zero-
denominator metrics reported as 0, degenerate AUROC, false bootstrap
claims, non-reproducible Table-10 selection, unverifiable Figure-3
pairing, count identities, run counts, dangling references, and
registry gaps.

Writes paper/submission/CONSISTENCY_REPORT.json.
Run: python3 scripts/final_submission/validate_submission_consistency.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parents[2]
PAPER = Path(__import__("os").environ.get("AIIDS_PAPER_DIR") or CODE / "outputs" / "paper")
TAB = PAPER / "tables_generated"
SEC = PAPER / "sections_comnet"

RESULTS: list[dict] = []


def chk(cid: str, name: str, ok: bool, detail: str = "", p0: bool = True):
    RESULTS.append({"id": cid, "name": name,
                    "status": "PASS" if ok else "FAIL",
                    "p0": p0, "detail": str(detail)[:300]})
    print(f"[{'PASS' if ok else 'FAIL'}] {cid} {name}: {detail}"[:200])


def read(p: Path) -> str:
    return p.read_text() if p.exists() else ""


def main_tex() -> str:
    txt = read(PAPER / "main_submission_build.tex")
    for f in sorted(SEC.glob("*.tex")):
        txt += read(f)
    return txt


def strip_comments(t: str) -> str:
    return re.sub(r"(?<!\\)%.*", "", t)


# ------------------------------------------------------------------ checks
def c01_regeneration_identity():
    """All generated tables byte-identical after regeneration -> no
    manual patches, artefacts and tex agree."""
    import hashlib
    import subprocess
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
              for p in TAB.glob("*.tex")}
    for script in ("scripts/generate_comnet_tables.py",
                   "scripts/generate_comnet_supp_tables.py",
                   "scripts/generate_cn_rev_tables.py"):
        r = subprocess.run([sys.executable, str(CODE / script)],
                           capture_output=True, text=True, cwd=CODE)
        if r.returncode != 0:
            chk("C01", "table regeneration", False,
                f"{script} rc={r.returncode}: {r.stderr[-150:]}")
            return
    after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
             for p in TAB.glob("*.tex")}
    diff = [n for n in after if before.get(n) != after[n]]
    chk("C01", "generated tables identical after regeneration",
        not diff, diff or f"{len(after)} tables stable")


def c02_zero_fp_and_ci_pairing():
    ab = pd.read_csv(CODE / "results/cn_revision/processed/causal_ablation.csv")
    det = pd.read_csv(CODE / "results/cn_revision/processed/causal_fpr_detail.csv")
    m = ab.merge(det, on=["protocol", "model"])
    ok = bool(np.allclose(m.bin_fpr_pct, m.fpr_pct, atol=1e-9))
    chk("C02a", "ablation FPR == confusion-matrix FP/n (CI pairing)",
        ok, f"{len(m)} cells")
    tex = read(TAB / "t_causal_ablation.tex")
    zero_ok = all(
        (f"0/{int(r.n_benign):,}" in tex)
        for _, r in det[(det.fp_count == 0) &
                        det.protocol.isin(["L-L", "L-C", "C-C"])].iterrows())
    no_degen_ci = "[0.0,0.0]" not in tex and "[0,0]" not in tex
    chk("C02b", "zero-FP cells show count + exact bound, no [0,0] CI",
        zero_ok and no_degen_ci)


def c03_degenerate_metrics():
    cells = pd.read_csv(CODE / "results/comnet/detection_quality/cells.csv")
    bad_fpr = cells[(cells.n_benign == 0) & cells.bin_fpr_pct.notna()]
    bad_fnr = cells[(cells.n_attack == 0) & cells.bin_fnr_pct.notna()]
    single = cells[(cells.n_benign == 0) | (cells.n_attack == 0)]
    bad_auroc = single[single.auroc.notna()]
    chk("C03a", "no zero-denominator rate reported as a number",
        bad_fpr.empty and bad_fnr.empty,
        f"fpr:{len(bad_fpr)} fnr:{len(bad_fnr)}")
    chk("C03b", "no AUROC on single-class populations", bad_auroc.empty)
    chk("C03c", "no degenerate single-class populations in cells.csv",
        not cells.degenerate_single_class.any(),
        f"{int(cells.degenerate_single_class.sum())} degenerate")
    adv = read(PAPER / "cn_final/tables/table_adversarial_robustness.tex")
    body = "\n".join(l for l in adv.splitlines()
                     if not l.lstrip().startswith("%")
                     and "caption" not in l)
    chk("C03d", "no UNSW-NB15 rows in adversarial table",
        "UNSW-NB15 &" not in body)
    ra = read(PAPER / "cn_final/tables/table_rare_attack_mitigation.tex")
    nb15_rows = [l for l in ra.splitlines() if l.startswith("UNSW-NB15")]
    chk("C03e", "rare-attack NB15 Delta-FPR undefined ('--')",
        bool(nb15_rows) and all(
            l.split("&")[-1].replace("\\", "").replace("hline", "")
            .strip() == "--" for l in nb15_rows), f"{len(nb15_rows)} rows")


def c04_bootstrap_claims_match_code():
    mt = strip_comments(main_tex())
    false_claim = ("capture-level resampling" in mt
                   and "not possible" not in mt)
    chk("C04a", "no false capture-level bootstrap claim in main",
        not false_claim)
    chk("C04b", "row-level + no-capture-id disclosure in main",
        "no capture identifier" in mt and "optimistic" in mt)
    supp = strip_comments(read(PAPER / "supplementary.tex"))
    chk("C04c", "supplement bootstrap section matches (row-level, "
        "no capture id)", "no capture identifier" in supp)
    boot = pd.read_csv(CODE / "results/comnet/detection_quality/bootstrap_ci.csv")
    chk("C04d", "bootstrap artefact is row-level for every corpus",
        bool(boot.grouping.str.contains("i.i.d").all()),
        boot.grouping.unique()[:2])


def c05_table10_from_grid():
    d = pd.read_csv(CODE / "results/cn_revision/processed/openloop_aggregate.csv")
    mb = d[pd.to_numeric(d.batch_size, errors="coerce") > 1].copy()
    mb["batch_timeout_ms"] = pd.to_numeric(mb.batch_timeout_ms,
                                           errors="coerce")
    tex = read(TAB / "t_batch_timeout.tex")
    rows = [l for l in tex.splitlines() if l.count("&") >= 6
            and not l.startswith("Model")]
    lbl = {"random_forest": "RF", "xgboost": "XGB", "lightgbm": "LGBM",
           "catboost": "CB"}
    bad = []
    n = 0
    for m, short in lbl.items():
        for rate in (500, 2000, 5000):
            g = mb[(mb.model == m) &
                   (pd.to_numeric(mb.target_rate_wps,
                                  errors="coerce") == rate)]
            if g.empty:
                continue
            ok = g[g.completion_by_end_ratio_mean >= 0.99]
            fallback = ok.empty
            pick = (g.sort_values(["completion_by_end_ratio_mean",
                                   "e2e_p99_ms_mean", "batch_size",
                                   "batch_timeout_ms"],
                                  ascending=[False, True, True, True]).iloc[0]
                    if fallback else
                    ok.sort_values(["e2e_p99_ms_mean", "batch_size",
                                    "batch_timeout_ms"]).iloc[0])
            expect = (f"{int(pick.batch_size)}/"
                      f"{pick.batch_timeout_ms:.0f}")
            row = next((r for r in rows
                        if r.split("&")[0].strip().rstrip("$^{*}")
                        .replace("$", "").replace("^", "")
                        .replace("{", "").replace("}", "").replace("*", "")
                        .strip() == short
                        and f"{rate:,}" in r.split("&")[1]), None)
            n += 1
            if row is None or expect not in row.replace(" ", ""):
                bad.append(f"{short}@{rate}: want {expect}")
    chk("C05", "Table 10 selection reproducible from full grid",
        not bad and n >= 12, bad or f"{n} cells reproduced")


def c06_fig3_pairing():
    cap = read(SEC / "6-quality.tex")
    chk("C06", "Figure 3 pairing declared (same C-C bundle / distinct "
        "artefacts for MG24)",
        "same" in cap and "fitted bundle" in cap
        and "distinct fitted artefacts" in cap)


def c07_table11_vs_split_audit():
    sd = json.loads(read(CODE / "reports/split_leakage_findings.json"))[
        "datasets"]
    mg = json.loads(read(
        CODE / "results/cn_revision/processed/mg24_provenance.json"))
    tex = read(TAB / "t_datasets.tex")
    bad = []
    for ds, key in (("mirai", "Mirai"), ("unsw-nb15", "UNSW-NB15"),
                    ("ton-iot", "ToN-IoT"), ("cicids2017", "CIC-IDS-2017"),
                    ("cicids2018", "CSE-CIC-IDS2018"),
                    ("ciciot2023", "CICIoT2023")):
        want = f"{sd[ds]['exact']['cross_test_pct']:.1f}\\%"
        if want not in tex:
            bad.append(f"{key}: {want}")
    mg_want = (f"{mg['dup_check']['test_windows_dup_in_train_pct_aggregate']:.1f}"
               "\\%")
    if mg_want not in tex:
        bad.append(f"MG24: {mg_want}")
    chk("C07a", "Table 11 caveats match split-audit artefacts", not bad, bad)
    disc = read(SEC / "7-discussion.tex")
    supp = read(PAPER / "supplementary.tex")
    chk("C07b", "79.9% disclosure in BOTH main and supplement",
        "79.9" in disc and "79.9" in supp and "79.9" in tex)
    s9 = read(TAB / "s_split_audit.tex")
    s9_body = [l for l in s9.splitlines()
               if " & " in l and "caption" not in l and "Dataset" not in l]
    chk("C07c", "Table S split-audit populated (no dash cells in body)",
        s9_body and not any("--" in l for l in s9_body)
        and any("NA" in l for l in s9_body))


def c08_mirai_identity():
    sd = json.loads(read(CODE / "reports/split_leakage_findings.json"))
    n_raw = sd["datasets"]["mirai"]["n_test"]
    ab = pd.read_csv(CODE / "results/cn_revision/processed/causal_ablation.csv")
    n_elig = int(ab[ab.protocol == "L-L"].n_test.iloc[0])
    chk("C08a", "Mirai identity 9,335 = 9,331 + 4",
        n_raw == 9335 and n_elig == 9331 and n_raw - n_elig == 4,
        f"raw={n_raw} eligible={n_elig}")
    chk("C08b", "identity stated in both captions",
        "9{,}335 = 9{,}331 + 4" in read(TAB / "t_causal_ablation.tex")
        and "9{,}331" in read(TAB / "t_detection_quality.tex"))


def c09_run_counts():
    n = len(list((CODE / "results/cn_revision/raw_runs/openloop")
                 .glob("*.json")))
    mt = main_tex()
    claimed = "1{,}626" in mt
    chk("C09", "1,626 canonical open-loop runs reconstructable",
        n == 1626 and claimed, f"raw files={n} claimed_in_text={claimed}")


def c10_references_and_inputs():
    supp = read(PAPER / "supplementary.tex")
    missing = []
    for m in re.finditer(r"\\input\{([^}]+)\}", supp):
        p = PAPER / (m.group(1) + ("" if m.group(1).endswith(".tex")
                                   else ".tex"))
        if not p.exists():
            missing.append(m.group(1))
    for f in [PAPER / "main_submission_build.tex"] + sorted(SEC.glob("*.tex")):
        for m in re.finditer(r"\\input\{([^}]+)\}", read(f)):
            g = m.group(1)
            p = PAPER / (g + ("" if g.endswith(".tex") else ".tex"))
            if not p.exists():
                missing.append(g)
    chk("C10a", "all \\input files exist", not missing, missing)
    # main -> supplement numbered reference: S1 must be the dq table
    first_tab = re.search(r"\\input\{tables_generated/([^}]+)\}", supp)
    chk("C10b", "main's 'Supplementary Table S1' = first supplement table "
        "= detection quality",
        first_tab and first_tab.group(1) == "t_detection_quality",
        first_tab.group(1) if first_tab else "none")


def c11_artefact_map():
    mp = read(PAPER / "RESULT_TO_ARTEFACT_MAP.md")
    missing = []
    for m in re.finditer(r"`([^`]+\.(?:csv|json|npz|md))`", mp):
        rel = m.group(1)
        if rel.startswith("results/") or rel.startswith("reports/"):
            if not (CODE / rel).exists():
                missing.append(rel)
    chk("C11", "result-to-artefact map points to existing files",
        not missing, missing[:5] or "all paths exist")


def c12_registry_coverage():
    reg_p = CODE / "results/published_results_registry.json"
    if not reg_p.exists():
        chk("C12", "registry exists", False)
        return
    reg = json.loads(reg_p.read_text())
    reg_texs = {Path(it["tex"]).name for it in reg["publication_items"]
                if it["tex"].endswith(".tex")}
    on_disk = {p.name for p in TAB.glob("*.tex") if p.name != "values.json"}
    # tables actually used by main or supplement
    used = set()
    for f in ([PAPER / "main_submission_build.tex",
               PAPER / "supplementary.tex"] + sorted(SEC.glob("*.tex"))):
        for m in re.finditer(r"\\input\{tables_generated/([^}]+)\}",
                             read(f)):
            used.add(m.group(1) + ".tex")
    unreg = used - reg_texs
    bad_status = [it["publication_item"] for it in reg["publication_items"]
                  if it["verification_status"] != "verified"]
    chk("C12", "every used generated table is in the registry, all "
        "verified", not unreg and not bad_status,
        f"unregistered:{sorted(unreg)} unverified:{bad_status}")


def c13_mode_terminology():
    mt = strip_comments(main_tex())
    chk("C13a", "end-to-end reserved for pcap_full_pipeline (definition "
        "present)",
        "``End-to-end'' refers" in mt or "end-to-end'' refers" in mt)
    pipe = read(TAB / "t_pipe.tex")
    chk("C13b", "Table 8 declares pcap_full_pipeline",
        "pcap\\_full\\_pipeline" in pipe)
    cap = read(TAB / "t_capacity.tex")
    olw = read(TAB / "t_openloop_workload.tex")
    chk("C13c", "replay tables labelled window replay, not end-to-end",
        "window replay" in cap and "window replay" in olw
        and "end-to-end" not in cap and "end-to-end" not in olw)
    base = read(TAB / "s_streaming_full.tex")
    chk("C13d", "in-process baseline grid labelled non-canonical",
        "NON-CANONICAL" in base)


def c14_wording_and_limits():
    mt = strip_comments(main_tex())
    supp = strip_comments(read(PAPER / "supplementary.tex"))
    allt = mt + supp + " ".join(read(p) for p in TAB.glob("*.tex"))
    banned = ["earlier revision", "earlier version", "previous version",
              "our earlier evaluation rounds", "statistically "
              "indistinguishable", "repairs every family", "fully repaired",
              "true sustainable rate", "AI-IDS-Analyzer ,", "TODO", "TBD",
              "FIXME"]
    hits = [b for b in banned if b.lower() in allt.lower()]
    chk("C14a", "no prohibited wording", not hits, hits)
    ab = re.sub(r"\\(begin|end)\{abstract\}", "",
                read(SEC / "0-abstract.tex"))
    ab = re.sub(r"%.*", "", ab)
    ab = re.sub(r"\\[a-zA-Z]+\*?", " ", ab).replace("{", " ") \
        .replace("}", " ").replace("---", " ")
    n_words = len([w for w in re.split(r"\s+", ab) if w])
    chk("C14b", "abstract <= 250 words", n_words <= 250, f"{n_words} words")
    kw = re.search(r"\\begin\{keyword\}(.*?)\\end\{keyword\}",
                   read(PAPER / "main_submission_build.tex"), re.S)
    nk = kw.group(1).count("\\sep") + 1 if kw else 0
    chk("C14c", "1-7 keywords", 1 <= nk <= 7, f"{nk}")
    hl_p = PAPER / "submission/highlights.txt"
    hl = [l for l in read(hl_p).splitlines() if l.startswith("- ")]
    chk("C14d", "3-5 highlights, each <= 85 chars",
        3 <= len(hl) <= 5 and all(
            len(l[2:].replace("--", "-")) <= 85 for l in hl),
        f"{len(hl)} bullets, max {max((len(l[2:]) for l in hl), default=0)}")
    flat = re.sub(r"\s+", " ", mt)
    two = re.findall(r"(?<!nearly )(?<!three )two orders of magnitude",
                     flat)
    chk("C14e", "'two orders of magnitude' only with 'nearly' (ratio<100)",
        not two, f"{len(two)} unqualified")


def c15_table6_from_supplement_grid():
    """Every T6 completion value derivable from the canonical grid
    (same aggregate that generates supplement S6)."""
    d = pd.read_csv(CODE / "results/cn_revision/processed/openloop_aggregate.csv")
    core = d[(d["mode"] == "window_open_loop_replay") &
             (pd.to_numeric(d.batch_size, errors="coerce") == 1) &
             (pd.to_numeric(d.queue_capacity, errors="coerce") == 1024) &
             (pd.to_numeric(d.target_rate_wps, errors="coerce")
              .isin([500, 1000, 2000, 5000, 10000]))]
    tex = read(TAB / "t_capacity.tex")
    bad, n = [], 0
    for _, r in core.iterrows():
        n += 1
        cell = f"{100 * r.completion_by_end_ratio_mean:.1f}"
        if cell not in tex:
            bad.append(f"{r.dataset}/{r.model}/{r.target_rate_wps}: {cell}")
    chk("C15", "Table 6 cells all present in canonical grid artefact",
        not bad and n >= 60, bad[:4] or f"{n} cells checked")


def main() -> int:
    for fn in (c01_regeneration_identity, c02_zero_fp_and_ci_pairing,
               c03_degenerate_metrics, c04_bootstrap_claims_match_code,
               c05_table10_from_grid, c06_fig3_pairing,
               c07_table11_vs_split_audit, c08_mirai_identity,
               c09_run_counts, c10_references_and_inputs, c11_artefact_map,
               c12_registry_coverage, c13_mode_terminology,
               c14_wording_and_limits, c15_table6_from_supplement_grid):
        try:
            fn()
        except Exception as e:
            chk(fn.__name__[:3].upper(), fn.__name__, False,
                f"EXCEPTION {type(e).__name__}: {e}")
    out = PAPER / "submission/CONSISTENCY_REPORT.json"
    out.parent.mkdir(exist_ok=True)
    fails = [r for r in RESULTS if r["status"] == "FAIL"]
    out.write_text(json.dumps({
        "checks": RESULTS,
        "n_pass": len(RESULTS) - len(fails), "n_fail": len(fails),
        "verdict": "PASS" if not fails else "FAIL",
    }, indent=1))
    print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} PASS -> {out}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
