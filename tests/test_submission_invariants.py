#!/usr/bin/env python3
"""Focused invariant tests for the submission gate (runnable without
datasets; they exercise the recorded artefacts and the metric code).

Run: python3 tests/test_submission_invariants.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))

FAILURES = []


def check(name, cond, detail=""):
    print(f"[{'ok' if cond else 'FAIL'}] {name} {detail}")
    if not cond:
        FAILURES.append(name)


def test_binary_view_undefined_rates():
    from src.evaluation.metric_views import binary_view
    # single-class population: FPR undefined, never 0
    b = binary_view(["a", "b"], ["a", "b"], benign_label="benign")
    check("binary_view: FPR None when no benign", b["fpr_pct"] is None)
    check("binary_view: degenerate flag set", b["degenerate_single_class"])
    b2 = binary_view(["benign", "benign"], ["benign", "a"])
    check("binary_view: FNR None when no attack", b2["fnr_pct"] is None)
    b3 = binary_view(["benign", "a"], ["benign", "a"])
    check("binary_view: rates defined with both classes",
          b3["fpr_pct"] == 0.0 and b3["fnr_pct"] == 0.0
          and not b3["degenerate_single_class"])


def test_exact_binomial_bound():
    from scripts.final_submission.causal_fpr_detail import exact_upper95_pct
    # closed form for x=0: 1 - alpha^(1/n)
    for n in (1200, 8583):
        want = (1 - 0.05 ** (1 / n)) * 100
        got = exact_upper95_pct(0, n)
        check(f"exact bound x=0 n={n}", abs(got - want) < 1e-9,
              f"{got:.4f}")
    check("exact bound monotone in x",
          exact_upper95_pct(1, 1200) > exact_upper95_pct(0, 1200))


def test_causal_fpr_detail_consistency():
    ab = pd.read_csv(CODE / "results/cn_revision/processed/causal_ablation.csv")
    det = pd.read_csv(CODE / "results/cn_revision/processed/causal_fpr_detail.csv")
    m = ab.merge(det, on=["protocol", "model"])
    check("fpr detail == ablation artefact (24 cells)",
          len(m) == 24 and np.allclose(m.bin_fpr_pct, m.fpr_pct))
    z = det[det.fp_count == 0]
    check("zero-FP cells flagged degenerate bootstrap",
          bool(z.block_bootstrap_degenerate.all()))
    check("benign denominators constant per protocol",
          set(det[det.protocol.isin(["L-L", "C-L"])].n_benign) == {8583}
          and set(det[det.protocol.isin(["L-C", "C-C"])].n_benign) == {1200})


def test_mirai_count_identity():
    sd = json.loads((CODE / "reports/split_leakage_findings.json")
                    .read_text())["datasets"]["mirai"]
    ab = pd.read_csv(CODE / "results/cn_revision/processed/causal_ablation.csv")
    check("9,335 = 9,331 + 4",
          sd["n_test"] == 9335
          and int(ab[ab.protocol == "L-L"].n_test.iloc[0]) == 9331)


def test_no_degenerate_published_cells():
    cells = pd.read_csv(CODE / "results/comnet/detection_quality/cells.csv")
    check("no degenerate populations", not cells.degenerate_single_class.any())
    check("class counts recorded for every cell",
          cells.n_benign.notna().all() and cells.n_attack.notna().all())
    nb = cells[(cells.dataset == "unsw-nb15") & (cells.status == "standalone")]
    check("NB15 standalone has both classes (label canonicalisation)",
          (nb.n_benign == 6759).all() and (nb.n_attack == 8241).all())


def test_run_count():
    n = len(list((CODE / "results/cn_revision/raw_runs/openloop")
                 .glob("*.json")))
    check("1,626 canonical open-loop run records", n == 1626, f"n={n}")


def main() -> int:
    for t in (test_binary_view_undefined_rates, test_exact_binomial_bound,
              test_causal_fpr_detail_consistency, test_mirai_count_identity,
              test_no_degenerate_published_cells, test_run_count):
        try:
            t()
        except Exception as e:
            check(t.__name__, False, f"EXC {e}")
    print(f"\n{'ALL PASS' if not FAILURES else f'FAILURES: {FAILURES}'}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
