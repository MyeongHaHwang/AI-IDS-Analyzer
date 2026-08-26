#!/usr/bin/env python3
"""Multi-seed bootstrap retraining analysis.

For each dataset and each enabled paper-subset algorithm we resample the
training set with replacement under five distinct random seeds, retrain a
fresh classifier per resample, and evaluate on the held-out test partition.
The aggregated mean ± standard deviation captures retraining-induced variance
for every algorithm — including the deterministic ones (logistic regression
under lbfgs, naive Bayes) which by themselves admit no seed-driven variation.

Inputs are the framework's already-prepared train / test flow CSVs:
* ``runs/<ds>-train.csv`` and ``runs/<ds>-test.csv`` for the four CIC- /
  ToN-IoT corpora that were subsampled by the preparation step;
* ``data/<ds>/training-flow.csv`` and ``data/<ds>/test-flow.csv`` otherwise.
The 41 numerical flow features (columns 8--48 of the canonical schema) are
used directly, matching the per-prediction CSVs emitted by the framework's
result reporter.

The script writes ``paper/tables/multi_seed.tex``.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from sklearn.naive_bayes import GaussianNB
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier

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
SEEDS = [11, 23, 47, 91, 137]

FEATURE_START = 7   # zero-indexed: columns 8--48 (inclusive) are flow features
FEATURE_END = 48
LABEL_COL = "attack_name"


def resolve_csvs(code_dir: Path, ds: str) -> Tuple[Path, Path]:
    runs_train = code_dir / "runs" / f"{ds}-train.csv"
    runs_test = code_dir / "runs" / f"{ds}-test.csv"
    if runs_train.exists() and runs_test.exists():
        return runs_train, runs_test
    return (
        code_dir / "data" / ds / "training-flow.csv",
        code_dir / "data" / ds / "test-flow.csv",
    )


def load_xy(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    df = pd.read_csv(path, low_memory=False)
    cols = list(df.columns)
    feat_cols = cols[FEATURE_START:FEATURE_END + 1]
    X = df[feat_cols].apply(pd.to_numeric, errors="coerce").fillna(0.0).to_numpy(dtype=np.float64)
    y = df[LABEL_COL].astype(str).to_numpy()
    return X, y


def macro_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    eps = 1e-12
    classes = np.array(sorted(set(y_true) | set(y_pred)))
    classes = classes[classes != "unknown"]
    label_to_id = {c: i for i, c in enumerate(classes)}
    n = len(classes)
    t = np.fromiter((label_to_id.get(s, -1) for s in y_true), dtype=np.int32, count=len(y_true))
    p = np.fromiter((label_to_id.get(s, -1) for s in y_pred), dtype=np.int32, count=len(y_pred))
    valid = (t >= 0) & (p >= 0)
    t, p = t[valid], p[valid]
    cm = np.bincount(t * n + p, minlength=n * n).reshape(n, n)
    tp = np.diag(cm).astype(np.float64)
    fp = cm.sum(axis=0) - tp
    fn = cm.sum(axis=1) - tp
    prec_c = tp / (tp + fp + eps)
    rec_c = tp / (tp + fn + eps)
    f1_c = 2 * prec_c * rec_c / (prec_c + rec_c + eps)
    support = cm.sum(axis=1)
    mask = support > 0
    out = {
        "f1": float(f1_c[mask].mean()) if mask.any() else 0.0,
        "precision": float(prec_c[mask].mean()) if mask.any() else 0.0,
        "recall": float(rec_c[mask].mean()) if mask.any() else 0.0,
    }
    benign_class = next((c for c in label_to_id if str(c).lower() in ("benign", "normal", "background")), None)
    if benign_class is not None:
        b = label_to_id[benign_class]
        n_benign = int(cm[b].sum())
        n_attack = int(cm.sum() - n_benign)
        out["fpr"] = float((n_benign - cm[b, b]) / (n_benign + eps)) if n_benign else 0.0
        out["fnr"] = float((cm[:, b].sum() - cm[b, b]) / (n_attack + eps)) if n_attack else 0.0
    else:
        out["fpr"] = 0.0
        out["fnr"] = 0.0
    return out


def fit_predict(name: str, seed: int, X_train: np.ndarray, y_train: np.ndarray, X_test: np.ndarray) -> np.ndarray:
    if name == "LR":
        clf = LogisticRegression(max_iter=1000, random_state=seed)
    elif name == "DT":
        clf = DecisionTreeClassifier(random_state=seed)
    elif name == "NB":
        clf = GaussianNB()
    else:
        raise ValueError(name)
    clf.fit(X_train, y_train)
    return clf.predict(X_test)


def run_dataset(code_dir: Path, ds: str) -> Dict[str, Dict[str, List[float]]]:
    train_csv, test_csv = resolve_csvs(code_dir, ds)
    if not train_csv.exists() or not test_csv.exists():
        print(f"[skip] {ds}: train/test CSV missing")
        return {}
    X_train, y_train = load_xy(train_csv)
    X_test, y_test = load_xy(test_csv)
    # framework runs StandardScaler per algorithm; do the same here for parity
    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_test_s = scaler.transform(X_test)

    out = {a: {k: [] for k in ("f1", "precision", "recall", "fpr", "fnr")} for a in ("LR", "DT", "NB")}
    rng_master = np.random.default_rng(20260506)
    for seed in SEEDS:
        rng = np.random.default_rng(seed)
        idx = rng.integers(0, len(X_train_s), size=len(X_train_s))
        Xb, yb = X_train_s[idx], y_train[idx]
        for algo in ("LR", "DT", "NB"):
            try:
                y_pred = fit_predict(algo, seed, Xb, yb, X_test_s)
                m = macro_metrics(y_test, y_pred)
                for k, v in m.items():
                    out[algo][k].append(v)
            except Exception as e:
                print(f"[warn] {ds}/{algo}/seed={seed}: {e}")
    return out


def write_table(out_path: Path, rows: List[Dict]) -> None:
    body = []
    body.append("% Auto-generated by scripts/build_multiseed_analysis.py.")
    body.append(r"\begin{table}[t]")
    body.append(r"\centering")
    body.append(
        r"\caption{Multi-seed bootstrap retraining results. For every (dataset, algorithm) pair "
        r"we resample the training partition with replacement under five different random seeds, retrain a "
        r"fresh classifier per resample, and evaluate on the same held-out test partition. The reported value "
        r"is the macro-averaged mean across the five retrainings, with the standard deviation in parentheses (percent). "
        r"This procedure exposes retraining-induced variance for both the stochastic (decision tree) and "
        r"deterministic (logistic regression under lbfgs, naive Bayes) algorithms in the paper subset.}"
    )
    body.append(r"\label{tab:multi_seed}")
    body.append(r"\small")
    body.append(r"\setlength{\tabcolsep}{4pt}")
    body.append(r"\begin{tabular}{|l|l|c|c|c|c|c|}")
    body.append(r"\hline")
    body.append(
        r"\textbf{Dataset} & \textbf{Algo} & \textbf{F1} & \textbf{Prec} & \textbf{Rec} & \textbf{FPR} & \textbf{FNR} \\ \hline"
    )

    def fmt(arr):
        if not arr:
            return "--"
        a = np.asarray(arr) * 100.0
        return f"{a.mean():.2f} ($\\pm${a.std(ddof=1):.2f})"

    for r in rows:
        body.append(
            r"\textbf{" + r["dataset"] + "} & "
            + r["algo"] + " & "
            + fmt(r["f1"]) + " & "
            + fmt(r["precision"]) + " & "
            + fmt(r["recall"]) + " & "
            + fmt(r["fpr"]) + " & "
            + fmt(r["fnr"]) + r" \\ \hline"
        )
    body.append(r"\end{tabular}")
    body.append(r"\end{table}")
    out_path.write_text("\n".join(body) + "\n")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--code-dir", default=str(Path(__file__).resolve().parents[1]))
    p.add_argument("--paper-dir", default=str(Path(__file__).resolve().parents[1] / "outputs" / "paper"))
    args = p.parse_args()

    code_dir = Path(args.code_dir)
    paper_dir = Path(args.paper_dir)
    tables_dir = paper_dir / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)

    rows: List[Dict] = []
    for ds, ds_label in DATASETS:
        print(f"[run] {ds}", flush=True)
        results = run_dataset(code_dir, ds)
        for algo in ("LR", "DT", "NB"):
            metrics = results.get(algo, {})
            rows.append({
                "dataset": ds_label,
                "algo": algo,
                **metrics,
            })

    write_table(tables_dir / "multi_seed.tex", rows)
    print(f"[ok] {tables_dir / 'multi_seed.tex'} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
