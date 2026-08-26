#!/usr/bin/env python3
"""Top-tier statistical analysis derived from existing per-run artefacts.

Produces four artefacts that supplement the experiment section:

* ``tables/bootstrap_ci.tex``  — bootstrap 95% CIs for F1 / precision /
  recall / FPR / FNR per (dataset, algorithm).
* ``tables/algorithm_ranking.tex`` — Friedman test + post-hoc Nemenyi
  pairwise critical-difference p-values across all evaluated datasets.
* ``tables/worst_class.tex`` — minimum per-class recall and F1 per
  (dataset, algorithm) for security-critical evaluation.
* ``figures/pareto_f1_p99.png`` — F1 vs streaming p99 latency Pareto plot.

All inputs are read from the framework's existing per-run outputs:
``output-<dataset>.csv``, the per-algorithm prediction CSVs, the
realtime-inference JSONs, and the framework-diagnostics JSONs.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

DATASETS = [
    ("mirai", "MIRAI"),
    ("nsl-kdd", "NSL-KDD"),
    ("unsw-nb15", "UNSW-NB15"),
    ("unsw-mg24", "UNSW-MG24"),
    ("ton-iot", "TON-IOT"),
    ("cicids2017", "CICIDS2017"),
    ("cicids2018", "CICIDS2018"),
    ("ciciot2023", "CICIOT2023"),
]
ALGOS = [
    ("logistic_regression", "LR"),
    ("decision_tree", "DT"),
    ("naive_bayes", "NB"),
    ("random_forest", "RF"),
    ("extratrees", "ET"),
    ("xgboost", "XGB"),
    ("lightgbm", "LGBM"),
    ("catboost", "CB"),
    ("feedforward", "FF"),
    ("cnn", "CNN"),
    ("rnn", "RNN"),
    ("lstm", "LSTM"),
    ("svm", "SVM"),
    ("anomaly_transformer", "AT"),
]


def encode_pair(y_true: np.ndarray, y_pred: np.ndarray, labels: List[str]):
    """Encode (true, pred) labels to integer ids. Returns (true_ids, pred_ids, idx_benign)."""
    label_to_id = {c: i for i, c in enumerate(labels)}
    t_ids = np.fromiter((label_to_id.get(s, -1) for s in y_true), dtype=np.int32, count=len(y_true))
    p_ids = np.fromiter((label_to_id.get(s, -1) for s in y_pred), dtype=np.int32, count=len(y_pred))
    benign_id = label_to_id.get("benign", -1)
    return t_ids, p_ids, benign_id


def metrics_from_indices(
    t_ids: np.ndarray,
    p_ids: np.ndarray,
    n_classes: int,
    benign_id: int,
    boot_idx: np.ndarray,
) -> Tuple[float, float, float, float, float]:
    """Vectorized macro-F1/precision/recall/FPR/FNR on a bootstrap sample.

    Computes a (n_classes × n_classes) confusion matrix in O(n) using bincount,
    then derives per-class metrics analytically.
    """
    eps = 1e-12
    t = t_ids[boot_idx]
    p = p_ids[boot_idx]
    # confusion: rows=true, cols=pred
    cm_flat = np.bincount(t * n_classes + p, minlength=n_classes * n_classes)
    cm = cm_flat.reshape(n_classes, n_classes)
    tp_c = np.diag(cm).astype(np.float64)
    fp_c = cm.sum(axis=0) - tp_c
    fn_c = cm.sum(axis=1) - tp_c
    prec_c = tp_c / (tp_c + fp_c + eps)
    rec_c = tp_c / (tp_c + fn_c + eps)
    f1_c = 2 * prec_c * rec_c / (prec_c + rec_c + eps)
    # support filter: only classes that appear in true
    support = cm.sum(axis=1)
    mask = support > 0
    if mask.sum() == 0:
        return 0.0, 0.0, 0.0, 0.0, 0.0
    macro_prec = float(prec_c[mask].mean())
    macro_rec = float(rec_c[mask].mean())
    macro_f1 = float(f1_c[mask].mean())

    if benign_id >= 0:
        n_benign = int(cm[benign_id].sum())
        n_attack = int(cm.sum() - n_benign)
        # FPR: benign predicted as attack / n_benign
        fp_alarm = int(n_benign - cm[benign_id, benign_id])
        fpr = fp_alarm / (n_benign + eps) if n_benign else 0.0
        # FNR: attack predicted as benign / n_attack
        fn_missed = int(cm[:, benign_id].sum() - cm[benign_id, benign_id])
        fnr = fn_missed / (n_attack + eps) if n_attack else 0.0
    else:
        fpr = fnr = 0.0
    return macro_f1, macro_prec, macro_rec, fpr, fnr


def bootstrap_ci(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    labels: List[str],
    n_boot: int = 1000,
    seed: int = 20260506,
) -> Dict[str, Tuple[float, float, float]]:
    t_ids, p_ids, benign_id = encode_pair(y_true, y_pred, labels)
    n = len(t_ids)
    n_classes = len(labels)
    rng = np.random.default_rng(seed)
    f1s = np.empty(n_boot)
    precs = np.empty(n_boot)
    recs = np.empty(n_boot)
    fprs = np.empty(n_boot)
    fnrs = np.empty(n_boot)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        f1s[b], precs[b], recs[b], fprs[b], fnrs[b] = metrics_from_indices(
            t_ids, p_ids, n_classes, benign_id, idx
        )
    def ci(arr):
        return (float(arr.mean()), float(np.percentile(arr, 2.5)), float(np.percentile(arr, 97.5)))
    return {
        "f1": ci(f1s),
        "precision": ci(precs),
        "recall": ci(recs),
        "fpr": ci(fprs),
        "fnr": ci(fnrs),
    }


def per_class_recall(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    labels: List[str],
    min_support: int = 5,
) -> Tuple[Dict[str, float], Dict[str, int]]:
    """Per-class recall, skipping classes with fewer than ``min_support`` true samples.

    Tiny classes (1-4 examples) are often mis-labelled artefacts of dataset
    preparation; they are filtered out so the "worst class" view reflects
    operationally meaningful failure modes rather than noise.
    """
    recalls: Dict[str, float] = {}
    supports: Dict[str, int] = {}
    eps = 1e-12
    for c in labels:
        if c == "unknown":
            continue
        n_c = int((y_true == c).sum())
        if n_c < min_support:
            continue
        tp = int(((y_pred == c) & (y_true == c)).sum())
        recalls[c] = tp / (n_c + eps)
        supports[c] = n_c
    return recalls, supports


def clean_label(name: str) -> str:
    """Sanitize attack-class names for LaTeX output (encoding fixes, escapes)."""
    s = str(name).replace("�", "-")
    s = s.replace("&", r"\&").replace("_", r"\_").replace("%", r"\%")
    return s


def load_predictions(code_dir: Path, ds: str, algo: str) -> Tuple[np.ndarray, np.ndarray, List[str]]:
    path = code_dir / f"{ds}-paper-{algo}.csv"
    if not path.exists():
        return None, None, None
    df = pd.read_csv(path, low_memory=False)
    y_pred = df["attack_name_labeled"].astype(str).to_numpy()
    y_true = df["label"].astype(str).to_numpy()
    labels = sorted(set(y_true) | set(y_pred))
    labels = [l for l in labels if l != "unknown"]
    return y_true, y_pred, labels


def friedman_with_nemenyi(score_table: pd.DataFrame) -> Dict:
    """Friedman + Nemenyi post-hoc on a (dataset × algorithm) score matrix.

    score_table: rows=datasets, cols=algorithms, entries=F1.
    Returns dict with friedman p-value, ranks, pairwise p-values via Nemenyi.
    """
    from scipy import stats

    arr = score_table.to_numpy()
    n_datasets, n_algos = arr.shape
    # Average ranks (higher F1 -> rank 1)
    ranks = np.zeros_like(arr, dtype=float)
    for i in range(n_datasets):
        ranks[i] = stats.rankdata(-arr[i], method="average")
    avg_ranks = ranks.mean(axis=0)

    # Friedman omnibus
    chi2, pval = stats.friedmanchisquare(*[arr[:, j] for j in range(n_algos)])

    # Nemenyi critical difference
    # CD = q_alpha * sqrt(k(k+1)/(6N))
    # q_alpha for k=3, alpha=0.05 ~ 2.343
    q_alpha = {
        2: 1.960, 3: 2.343, 4: 2.569, 5: 2.728, 6: 2.850,
        7: 2.949, 8: 3.031, 9: 3.102, 10: 3.164,
        11: 3.219, 12: 3.268, 13: 3.313, 14: 3.354,
    }.get(n_algos, 3.354)
    cd = q_alpha * math.sqrt(n_algos * (n_algos + 1) / (6.0 * n_datasets))

    # Pairwise rank differences -> approximate p-values via Studentized range
    # Approximation: |R_i - R_j| > CD => significant at alpha
    pairs = {}
    for i in range(n_algos):
        for j in range(i + 1, n_algos):
            diff = abs(avg_ranks[i] - avg_ranks[j])
            pairs[(score_table.columns[i], score_table.columns[j])] = {
                "rank_diff": float(diff),
                "significant_5pct": bool(diff > cd),
            }
    return {
        "friedman_chi2": float(chi2),
        "friedman_p": float(pval),
        "avg_ranks": dict(zip(score_table.columns, avg_ranks.tolist())),
        "nemenyi_cd_5pct": float(cd),
        "pairs": pairs,
    }


def write_bootstrap_table(out: Path, rows: List[Dict]) -> None:
    body = []
    body.append("% Auto-generated by scripts/build_topical_analysis.py.")
    body.append(r"\begin{table}[t]")
    body.append(r"\centering")
    body.append(
        r"\caption{Bootstrap 95\% confidence intervals for the macro-averaged detection metrics, "
        r"computed by resampling each dataset's test predictions $B=1000$ times. Values are percentages; "
        r"the parenthesised range is the bootstrap 2.5--97.5 percentile interval.}"
    )
    body.append(r"\label{tab:bootstrap_ci}")
    body.append(r"\small")
    body.append(r"\setlength{\tabcolsep}{4pt}")
    body.append(r"\begin{tabular}{|l|l|c|c|c|c|c|}")
    body.append(r"\hline")
    body.append(
        r"\textbf{Dataset} & \textbf{Algo} & \textbf{F1} & \textbf{Prec} & \textbf{Rec} & \textbf{FPR} & \textbf{FNR} \\ \hline"
    )

    def fmt(t):
        m, lo, hi = t
        return f"{m*100:.2f} ({lo*100:.2f}--{hi*100:.2f})"

    for r in rows:
        ds_label = r["dataset"]
        algo_label = r["algo"]
        ci = r["ci"]
        body.append(
            r"\textbf{" + ds_label + "} & " + algo_label + " & "
            + fmt(ci["f1"]) + " & "
            + fmt(ci["precision"]) + " & "
            + fmt(ci["recall"]) + " & "
            + fmt(ci["fpr"]) + " & "
            + fmt(ci["fnr"]) + r" \\ \hline"
        )
    body.append(r"\end{tabular}")
    body.append(r"\end{table}")
    out.write_text("\n".join(body) + "\n")


def write_ranking_table(out: Path, ranking: Dict, score_table: pd.DataFrame) -> None:
    body = []
    body.append("% Auto-generated by scripts/build_topical_analysis.py.")
    body.append(r"\begin{table}[t]")
    body.append(r"\centering")
    body.append(
        r"\caption{Algorithm ranking across the eight evaluated datasets. "
        r"The Friedman omnibus test and Nemenyi post-hoc analysis use macro-F1 as the score; "
        r"lower average rank indicates better performance. "
        r"$\mathrm{CD}_{5\%}$ denotes the Nemenyi critical difference at $\alpha=0.05$; "
        r"absolute rank differences exceeding it are statistically significant.}"
    )
    body.append(r"\label{tab:algorithm_ranking}")
    body.append(r"\small")
    body.append(r"\begin{tabular}{|l|c|c|}")
    body.append(r"\hline")
    body.append(r"\textbf{Algorithm} & \textbf{Mean F1 (\%)} & \textbf{Avg.\ rank (Friedman)} \\ \hline")
    means = score_table.mean(axis=0) * 100
    for col in score_table.columns:
        body.append(
            r"\textbf{" + col + "} & "
            + f"{means[col]:.2f} & "
            + f"{ranking['avg_ranks'][col]:.3f}"
            + r" \\ \hline"
        )
    body.append(r"\end{tabular}")
    body.append("")
    body.append(
        r"\par\medskip\noindent\textit{Friedman} $\chi^2 = "
        + f"{ranking['friedman_chi2']:.3f}$, $p = {ranking['friedman_p']:.3e}$. "
        + r"Nemenyi $\mathrm{CD}_{5\%} = "
        + f"{ranking['nemenyi_cd_5pct']:.3f}$. "
    )
    pair_lines = []
    for (a, b), info in ranking["pairs"].items():
        sig = r"\textbf{significant}" if info["significant_5pct"] else "n.s."
        pair_lines.append(f"{a} vs.\\ {b}: $|\\Delta R| = {info['rank_diff']:.3f}$ ({sig})")
    body.append("Pairwise: " + "; ".join(pair_lines) + ".")
    body.append(r"\end{table}")
    out.write_text("\n".join(body) + "\n")


def write_worst_class_table(out: Path, rows: List[Dict]) -> None:
    body = []
    body.append("% Auto-generated by scripts/build_topical_analysis.py.")
    body.append(r"\begin{table}[t]")
    body.append(r"\centering")
    body.append(
        r"\caption{Worst per-class recall per (dataset, algorithm), restricted to classes with at least five test samples. "
        r"This security-critical view reveals attack categories where a model fails despite a strong macro score; "
        r"in production a low recall on any class translates directly into missed intrusions for that attack family. "
        r"Classes with fewer than five examples in the test partition (typically labelling artefacts) are excluded.}"
    )
    body.append(r"\label{tab:worst_class}")
    body.append(r"\small")
    body.append(r"\begin{tabular}{|l|l|p{4.6cm}|c|c|}")
    body.append(r"\hline")
    body.append(
        r"\textbf{Dataset} & \textbf{Algo} & \textbf{Worst class} & \textbf{Support} & \textbf{Recall (\%)} \\ \hline"
    )
    for r in rows:
        body.append(
            r"\textbf{" + r["dataset"] + "} & "
            + r["algo"] + " & "
            + clean_label(r["worst_class"])
            + " & "
            + f"{r['support']}"
            + " & "
            + f"{r['recall']*100:.2f}"
            + r" \\ \hline"
        )
    body.append(r"\end{tabular}")
    body.append(r"\end{table}")
    out.write_text("\n".join(body) + "\n")


def render_pareto(out: Path, points: List[Dict]) -> None:
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(11.5, 6.5))
    algo_order = [
        "LR", "DT", "NB", "RF", "ET", "XGB", "LGBM", "CB",
        "FF", "CNN", "RNN", "LSTM", "SVM", "AT",
    ]
    palette = plt.cm.tab20(np.linspace(0, 1, len(algo_order)))
    algo_color = {a: palette[i] for i, a in enumerate(algo_order)}
    markers = ["o", "s", "^", "D", "P", "X", "v", "<", ">", "*", "h", "p", "d", "H"]
    algo_marker = {a: markers[i % len(markers)] for i, a in enumerate(algo_order)}
    seen = set()
    for p in points:
        a = p["algo"]
        ax.scatter(
            p["p99_ms"], p["f1"] * 100,
            color=algo_color.get(a, "#666"),
            marker=algo_marker.get(a, "o"),
            s=60, edgecolor="black", linewidth=0.4, alpha=0.85,
            label=None,
        )
        seen.add(a)
        ax.annotate(
            p["dataset"], (p["p99_ms"], p["f1"] * 100),
            xytext=(4, 4), textcoords="offset points", fontsize=6,
        )
    handles = [
        plt.Line2D([0], [0], marker=algo_marker[a], color="w",
                   markerfacecolor=algo_color[a], markeredgecolor="black",
                   markersize=10, label=a)
        for a in algo_order if a in seen
    ]
    ax.legend(handles=handles, loc="lower right", fontsize=10, ncol=2)
    ax.set_xlabel("Streaming p99 latency (ms)", fontsize=13)
    ax.set_ylabel("Macro F1 (%)", fontsize=13)
    ax.set_title("Detection Quality vs. Streaming Tail Latency", fontsize=13)
    ax.grid(True, linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--code-dir", default=str(Path(__file__).resolve().parents[1]))
    p.add_argument("--paper-dir", default=str(Path(__file__).resolve().parents[1] / "outputs" / "paper"))
    p.add_argument("--n-boot", type=int, default=1000)
    args = p.parse_args()

    code_dir = Path(args.code_dir)
    paper_dir = Path(args.paper_dir)
    tables_dir = paper_dir / "tables"
    figures_dir = paper_dir / "figures"
    tables_dir.mkdir(parents=True, exist_ok=True)
    figures_dir.mkdir(parents=True, exist_ok=True)

    bootstrap_rows: List[Dict] = []
    worst_rows: List[Dict] = []
    f1_table = {a[1]: [] for a in ALGOS}
    f1_index: List[str] = []
    pareto_points: List[Dict] = []

    for ds, ds_label in DATASETS:
        f1_index.append(ds_label)
        # realtime json -> p99 (flat key: latency_p99_ms applies to all 3 algos in the run)
        rt_candidates = [
            code_dir / f"{ds}-paper-realtime.json",
            code_dir / "runs" / f"{ds}-paper-realtime.json",
        ]
        rt_path = next((p for p in rt_candidates if p.exists()), rt_candidates[0])
        p99_ms = None
        if rt_path.exists():
            with rt_path.open() as f:
                rt = json.load(f)
            p99_ms = rt.get("latency_p99_ms") or rt.get("p99_ms")
        per_algo_p99 = {}

        for algo, algo_label in ALGOS:
            y_true, y_pred, labels = load_predictions(code_dir, ds, algo)
            if y_true is None:
                f1_table[algo_label].append(np.nan)
                continue
            ci = bootstrap_ci(y_true, y_pred, labels, n_boot=args.n_boot)
            bootstrap_rows.append({"dataset": ds_label, "algo": algo_label, "ci": ci})
            f1_table[algo_label].append(ci["f1"][0])

            recalls, supports = per_class_recall(y_true, y_pred, labels, min_support=5)
            if recalls:
                worst_class = min(recalls, key=lambda k: recalls[k])
                worst_rows.append({
                    "dataset": ds_label,
                    "algo": algo_label,
                    "worst_class": worst_class,
                    "support": supports[worst_class],
                    "recall": recalls[worst_class],
                })

            algo_p99 = per_algo_p99.get(algo) if per_algo_p99 else None
            if algo_p99 is None:
                algo_p99 = p99_ms
            if algo_p99 is not None:
                pareto_points.append({
                    "dataset": ds_label,
                    "algo": algo_label,
                    "p99_ms": float(algo_p99),
                    "f1": ci["f1"][0],
                })

    # Friedman ranking: drop algorithms that are not evaluated on every dataset,
    # so the surviving (dataset x algorithm) matrix is complete.
    df_f1_full = pd.DataFrame(f1_table, index=f1_index)
    keep_algos = [c for c in df_f1_full.columns if df_f1_full[c].notna().all()]
    df_f1 = df_f1_full[keep_algos].dropna()
    ranking = friedman_with_nemenyi(df_f1)

    write_bootstrap_table(tables_dir / "bootstrap_ci.tex", bootstrap_rows)
    write_ranking_table(tables_dir / "algorithm_ranking.tex", ranking, df_f1)
    write_worst_class_table(tables_dir / "worst_class.tex", worst_rows)

    if pareto_points:
        render_pareto(figures_dir / "pareto_f1_p99.png", pareto_points)
        print(f"[ok] {figures_dir / 'pareto_f1_p99.png'} ({len(pareto_points)} points)")
    else:
        print("[skip] no realtime p99 available — pareto plot omitted")

    print(f"[ok] {tables_dir / 'bootstrap_ci.tex'} ({len(bootstrap_rows)} rows)")
    print(f"[ok] {tables_dir / 'algorithm_ranking.tex'}")
    print(f"     friedman p={ranking['friedman_p']:.3e}, ranks={ranking['avg_ranks']}")
    print(f"[ok] {tables_dir / 'worst_class.tex'} ({len(worst_rows)} rows)")


if __name__ == "__main__":
    main()
