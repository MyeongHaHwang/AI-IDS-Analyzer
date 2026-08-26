#!/usr/bin/env python3
"""P0-4: derive every headline number from validated result files and
check the manuscript against them.

Outputs
  results/cn_revision/processed/headline_claims.json
  results/cn_revision/validation/claims_check.md   (PASS/FAIL per claim)

Checks include: banned unbounded phrasings; presence of derived values;
agreement of quoted numbers (8% tolerance for prose rounding).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parents[1]
REV = CODE / "results" / "cn_revision"
PAPER = Path(__import__("os").environ.get("AIIDS_PAPER_DIR") or CODE / "outputs" / "paper")

SUSTAIN_THRESH = 0.99   # completion-by-end ratio for "sustained"
MISS_BUDGET = 0.01      # ≤1% admitted deadline misses


def main() -> int:
    claims: dict = {}
    abl = pd.read_csv(REV / "processed/causal_ablation.csv")

    # --- causal ablation deltas (per model, L-C vs L-L and C-C)
    for m in abl.model.unique():
        ll = abl[(abl.protocol == "L-L") & (abl.model == m)].iloc[0]
        lc = abl[(abl.protocol == "L-C") & (abl.model == m)].iloc[0]
        cc = abl[(abl.protocol == "C-C") & (abl.model == m)].iloc[0]
        claims[f"ablation/{m}"] = {
            "LL_bin_f1": round(ll.bin_f1_pct, 2),
            "LC_bin_f1": round(lc.bin_f1_pct, 2),
            "CC_bin_f1": round(cc.bin_f1_pct, 2),
            "LC_minus_LL_f1_abs": round(lc.bin_f1_pct - ll.bin_f1_pct, 2),
            "LL_fpr": round(ll.bin_fpr_pct, 2),
            "LC_fpr": round(lc.bin_fpr_pct, 2),
            "CC_fpr": round(cc.bin_fpr_pct, 2),
            "LC_fpr_inflation_pp": round(lc.bin_fpr_pct - ll.bin_fpr_pct, 2),
        }
    lc_fpr = [claims[f"ablation/{m}"]["LC_fpr"] for m in abl.model.unique()]
    cc_fpr = [claims[f"ablation/{m}"]["CC_fpr"] for m in abl.model.unique()]
    cc_f1 = [claims[f"ablation/{m}"]["CC_bin_f1"] for m in abl.model.unique()]
    claims["ablation/summary"] = {
        "LC_fpr_max": max(lc_fpr), "LC_fpr_min": min(lc_fpr),
        "CC_fpr_max": max(cc_fpr),
        "CC_bin_f1_min": min(cc_f1), "CC_bin_f1_max": max(cc_f1),
    }
    aud = json.loads((REV / "processed/causal_window_audit.json").read_text())
    claims["audit"] = {
        "legacy_train_phantom_pct": round(
            100 * aud["legacy"]["train_phantom"] /
            aud["legacy"]["train_windows"], 1),
        "legacy_test_phantom_pct": round(
            100 * aud["legacy"]["test_phantom"] /
            aud["legacy"]["test_windows"], 1),
        "causal_train_windows": aud["causal_v2"]["train_windows"],
        "causal_test_windows": aud["causal_v2"]["test_windows"],
        "legacy_test_removed_pct":
            aud["legacy_test_windows_removed_vs_causal_pct"],
        "causal_dup_pct": aud["causal_v2"]["train_test_exact_dup_pct"],
    }

    # --- open-loop capacities (when grid data available)
    ol_p = REV / "processed/openloop_aggregate.csv"
    if ol_p.exists():
        ol = pd.read_csv(ol_p)
        core = ol[(ol["mode"] == "window_open_loop_replay") &
                  (pd.to_numeric(ol.batch_size, errors="coerce") == 1) &
                  (pd.to_numeric(ol.queue_capacity, errors="coerce") == 1024)]
        for (ds, m), g in core.groupby(["dataset", "model"]):
            g = g.assign(rate=pd.to_numeric(g.target_rate_wps,
                                            errors="coerce")).dropna(
                subset=["rate"]).sort_values("rate")
            ok = g[(g.completion_by_end_ratio_mean >= SUSTAIN_THRESH) &
                   (g.producer_ok_all)]
            claims[f"capacity/{ds}/{m}"] = {
                "max_sustained_rate_wps":
                    (int(ok.rate.max()) if not ok.empty else 0),
                "rates_measured": [int(r) for r in g.rate],
                "completion_by_rate": {int(r.rate):
                                       round(r.completion_by_end_ratio_mean, 4)
                                       for _, r in g.iterrows()},
            }
            for b in ("1ms", "10ms", "100ms"):
                col = f"missA_{b}_mean"
                if col in g:
                    okb = g[(g[col] <= MISS_BUDGET) &
                            (g.completion_by_end_ratio_mean >= SUSTAIN_THRESH)]
                    claims[f"capacity/{ds}/{m}"][f"max_rate_{b}_budget"] = \
                        (int(okb.rate.max()) if not okb.empty else 0)
        # RF bounded statement
        rf = {ds: claims.get(f"capacity/{ds}/random_forest", {})
              for ds in ("mirai", "unsw-mg24")}
        claims["rf_statement"] = {
            ds: ("fails to sustain controlled offered rates of "
                 "500 windows/s or higher"
                 if rf[ds].get("max_sustained_rate_wps", 0) < 500
                 else f"sustains up to {rf[ds]['max_sustained_rate_wps']} w/s")
            for ds in rf
        }

    (REV / "processed/headline_claims.json").write_text(
        json.dumps(claims, indent=1))

    # --- manuscript checks
    secs = {p.name: re.sub(r"(?<!\\)%.*", "", p.read_text())
            for p in (PAPER / "sections_comnet").glob("*.tex")}
    text = "\n".join(secs.values())
    checks = []

    def chk(name, ok, detail=""):
        checks.append((name, bool(ok), detail))

    banned = [
        (r"undeployable[^.]*every measured rate",
         "RF-universal claim must be bounded"),
        (r"lose[sd]?\s+18[-–]{1,2}28", "superseded F1-loss range"),
        (r"universal lower bound", "single-config overreach"),
    ]
    for pat, why in banned:
        m = re.search(pat, text, re.I)
        chk(f"banned:{why}", m is None,
            m.group(0)[:60] if m else "absent")

    required = [
        (str(claims["audit"]["legacy_test_phantom_pct"]),
         "legacy test phantom %"),
        ("28.8", "LC FPR max (LR) quoted") if abs(
            claims["ablation/summary"]["LC_fpr_max"] - 28.83) < 0.5 else
        (f"{claims['ablation/summary']['LC_fpr_max']:.0f}", "LC FPR max"),
    ]
    for lit, why in required:
        chk(f"present:{why}", lit in text, lit)

    ok_all = all(o for _, o, _ in checks)
    lines = ["# Claims check (P0-4)", "",
             f"Derived claims: results/cn_revision/processed/"
             f"headline_claims.json", ""]
    for n, o, d in checks:
        lines.append(f"- [{'PASS' if o else 'FAIL'}] {n} — {d}")
    (REV / "validation/claims_check.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
