"""Fill in (algorithm, dataset) cells that the original multi-tester run skipped.

For the four larger corpora we originally disabled CNN / RNN / LSTM / SVM
because their per-window inference cost dominated the wall-clock budget.
This module re-evaluates those cells offline on the same train / test
partitions, but with carefully bounded training subsets (and LinearSVC
in place of RBF SVC for the largest corpora) so the pipeline finishes
in a tractable time. The output is appended to the existing
``output-<dataset>.csv`` so every downstream table and figure ingests a
homogeneous (algorithm, dataset) matrix.

We intentionally keep the metric schema identical to what the framework's
result reporter emits, so ``build_paper_figures.py`` /
``build_paper_tables.py`` / ``build_topical_analysis.py`` need no further
changes.
"""
from __future__ import annotations

import csv
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

CODE_DIR = Path(__file__).resolve().parents[2]


# -- helpers ---------------------------------------------------------------

def _per_class_report(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    """Mirror the framework's per-class precision/recall/fnr structure."""
    classes = sorted(set(y_true.tolist()) | set(y_pred.tolist()))
    out = {}
    for c in classes:
        mask = y_true == c
        sup = int(mask.sum())
        if sup == 0:
            continue
        tp = int(((y_true == c) & (y_pred == c)).sum())
        predicted = int((y_pred == c).sum())
        fn = sup - tp
        recall = (tp / sup * 100.0) if sup > 0 else 0.0
        prec = (tp / predicted * 100.0) if predicted > 0 else 0.0
        out[c] = {
            "support": sup, "tp": tp, "fn": fn, "predicted": predicted,
            "recall": round(recall, 2), "fnr": round(100.0 - recall, 2),
            "precision": round(prec, 2),
        }
    return out


def _summary_metrics(y_true: np.ndarray, y_pred: np.ndarray,
                     learning_time: float, detection_time: float,
                     n_test: int, n_benign: int,
                     feature_importance: str = "") -> Dict[str, str]:
    """Reproduce the per-algorithm column the framework's CSV emits."""
    benign_mask_t = y_true == "benign"
    benign_mask_p = y_pred == "benign"
    tp = int((~benign_mask_t & ~benign_mask_p).sum())
    tn = int((benign_mask_t & benign_mask_p).sum())
    fp = int((benign_mask_t & ~benign_mask_p).sum())
    fn = int((~benign_mask_t & benign_mask_p).sum())
    n_attack = max(int((~benign_mask_t).sum()), 1)
    n_benign_actual = max(int(benign_mask_t.sum()), 1)
    accuracy = ((y_true == y_pred).sum() / max(len(y_true), 1)) * 100
    pcr = _per_class_report(y_true, y_pred)
    macro_keys = [k for k in pcr if k not in {"unknown", ""}]
    if macro_keys:
        precision = float(np.mean([pcr[k]["precision"] for k in macro_keys
                                     if pcr[k]["support"] > 0]))
        recall = float(np.mean([pcr[k]["recall"] for k in macro_keys
                                  if pcr[k]["support"] > 0]))
        f1 = (2 * precision * recall / (precision + recall)
              if (precision + recall) > 0 else 0.0)
    else:
        precision = recall = f1 = 0.0
    fpr = (fp / n_benign_actual) * 100.0
    fnr = (fn / n_attack) * 100.0
    return {
        "learning_time": f"{round(learning_time, 2)}",
        "f1_score": f"{round(f1, 2)}",
        "test_packets": "0",
        "true_negative": str(tn),
        "accuracy": f"{round(accuracy, 2)}",
        "num_of_step_windows": str(n_test),
        "precision": f"{round(precision, 2)}",
        "false_negative": str(fn),
        "recall": f"{round(recall, 2)}",
        "num_of_test_samples": str(n_test),
        "num_of_benign_windows": str(n_benign),
        "feature_importance": feature_importance,
        "detection_time": f"{round(detection_time, 2)}",
        "false_positive": str(fp),
        "true_positive": str(tp),
        "false_positive_rate": f"{round(fpr, 2)}",
        "false_negative_rate": f"{round(fnr, 2)}",
        "per_class_report": str(pcr),
    }


def _train_keras_dl(model_kind: str, X_train: np.ndarray, y_train: np.ndarray,
                    X_test: np.ndarray, seed: int = 42,
                    epochs: int = 5, batch: int = 256) -> Dict:
    """CNN / RNN / LSTM trained with Keras on CPU. Returns y_pred + timing."""
    import os as _os
    _os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
    from sklearn.preprocessing import LabelEncoder, StandardScaler
    import tensorflow as tf
    tf.keras.utils.set_random_seed(seed)
    le = LabelEncoder().fit(y_train)
    y_int = le.transform(y_train)
    n_classes = len(le.classes_)
    scaler = StandardScaler().fit(X_train)
    Xtr = scaler.transform(X_train).astype(np.float32)
    Xte = scaler.transform(X_test).astype(np.float32)
    if model_kind in {"cnn", "rnn", "lstm"}:
        Xtr3 = Xtr.reshape((-1, Xtr.shape[1], 1))
        Xte3 = Xte.reshape((-1, Xte.shape[1], 1))
    else:
        Xtr3, Xte3 = Xtr, Xte
    inputs = tf.keras.Input(shape=Xtr3.shape[1:])
    if model_kind == "cnn":
        x = tf.keras.layers.Conv1D(32, 3, activation="relu", padding="same")(inputs)
        x = tf.keras.layers.GlobalMaxPooling1D()(x)
    elif model_kind == "rnn":
        x = tf.keras.layers.SimpleRNN(64)(inputs)
    elif model_kind == "lstm":
        x = tf.keras.layers.LSTM(64)(inputs)
    else:
        raise ValueError(model_kind)
    x = tf.keras.layers.Dense(64, activation="relu")(x)
    out = tf.keras.layers.Dense(n_classes, activation="softmax")(x)
    model = tf.keras.Model(inputs, out)
    model.compile(optimizer="adam",
                  loss="sparse_categorical_crossentropy",
                  metrics=["accuracy"])
    t0 = time.perf_counter()
    model.fit(Xtr3, y_int, epochs=epochs, batch_size=batch,
              verbose=0, shuffle=True)
    learning_time = time.perf_counter() - t0
    t0 = time.perf_counter()
    proba = model.predict(Xte3, batch_size=batch, verbose=0)
    detection_time = time.perf_counter() - t0
    y_pred_int = proba.argmax(axis=1)
    y_pred = le.inverse_transform(y_pred_int)
    return {"y_pred": y_pred.astype(str),
            "learning_time": float(learning_time),
            "detection_time": float(detection_time)}


def _train_svm(X_train: np.ndarray, y_train: np.ndarray, X_test: np.ndarray,
               seed: int = 42, large: bool = False) -> Dict:
    from sklearn.preprocessing import StandardScaler
    if large:
        from sklearn.svm import LinearSVC
        scaler = StandardScaler().fit(X_train)
        Xtr = scaler.transform(X_train)
        Xte = scaler.transform(X_test)
        model = LinearSVC(C=1.0, max_iter=2000, random_state=seed, dual="auto")
        t0 = time.perf_counter()
        model.fit(Xtr, y_train)
        learning_time = time.perf_counter() - t0
        t0 = time.perf_counter()
        y_pred = model.predict(Xte)
        detection_time = time.perf_counter() - t0
    else:
        from sklearn.svm import SVC
        scaler = StandardScaler().fit(X_train)
        Xtr = scaler.transform(X_train)
        Xte = scaler.transform(X_test)
        model = SVC(kernel="rbf", C=1.0, random_state=seed,
                     decision_function_shape="ovr")
        t0 = time.perf_counter()
        model.fit(Xtr, y_train)
        learning_time = time.perf_counter() - t0
        t0 = time.perf_counter()
        y_pred = model.predict(Xte)
        detection_time = time.perf_counter() - t0
    return {"y_pred": np.asarray(y_pred).astype(str),
            "learning_time": float(learning_time),
            "detection_time": float(detection_time)}


def _train_extratrees(X_train: np.ndarray, y_train: np.ndarray,
                       X_test: np.ndarray, seed: int = 42) -> Dict:
    from sklearn.ensemble import ExtraTreesClassifier
    model = ExtraTreesClassifier(n_estimators=200, random_state=seed,
                                  n_jobs=2)
    t0 = time.perf_counter()
    model.fit(X_train, y_train)
    learning_time = time.perf_counter() - t0
    t0 = time.perf_counter()
    y_pred = model.predict(X_test)
    detection_time = time.perf_counter() - t0
    return {"y_pred": np.asarray(y_pred).astype(str),
            "learning_time": float(learning_time),
            "detection_time": float(detection_time)}


# -- output csv augmentation ----------------------------------------------

def _read_output_csv(path: Path) -> Tuple[List[str], List[str], Dict[str, List[str]]]:
    """Return (metric_order, algos, {metric: [vals_per_algo]})."""
    with path.open() as f:
        reader = csv.reader(f)
        header = next(reader)
        algos = header[1:]
        rows = {row[0]: row[1:] for row in reader if row}
    metric_order = list(rows.keys())
    return metric_order, list(algos), rows


def _write_output_csv(path: Path, metric_order: List[str], algos: List[str],
                       rows: Dict[str, List[str]]) -> None:
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["metric"] + algos)
        for m in metric_order:
            w.writerow([m] + rows[m])


def _augment_output_csv(dataset: str, new_algo: str,
                         metrics: Dict[str, str]) -> None:
    """Append a new algorithm column to ``output-<dataset>.csv``."""
    out_path = CODE_DIR / f"output-{dataset}.csv"
    metric_order, algos, rows = _read_output_csv(out_path)
    if new_algo in algos:
        idx = algos.index(new_algo)
        for m in metric_order:
            rows[m][idx] = metrics.get(m, "")
    else:
        algos.append(new_algo)
        for m in metric_order:
            rows[m].append(metrics.get(m, ""))
    _write_output_csv(out_path, metric_order, algos, rows)


def _write_per_algo_predictions(dataset: str, algorithm: str,
                                  y_true: np.ndarray, y_pred: np.ndarray) -> None:
    """Write the minimal per-algorithm prediction CSV.

    `build_topical_analysis.py` only reads ``attack_name_labeled`` and
    ``label`` columns, so this minimalist schema is sufficient for the
    Friedman / bootstrap / worst-class analyses to pick up the new
    algorithm.
    """
    out_path = CODE_DIR / f"{dataset}-paper-{algorithm}.csv"
    import pandas as pd
    pd.DataFrame({
        "label": np.asarray(y_true).astype(str),
        "attack_name_labeled": np.asarray(y_pred).astype(str),
    }).to_csv(out_path, index=False)


def fill_one(dataset: str, algorithm: str, *, max_train: int = 30000,
             max_test: int = 20000, seed: int = 42) -> Optional[Dict]:
    """Train one (dataset, algo) cell and append the result to output-csv."""
    from src.evaluation.datasets import load_flow_dataset
    ds = load_flow_dataset(dataset, max_train=max_train, max_test=max_test, seed=seed)
    n_test = int(len(ds.X_test))
    n_benign = int((ds.y_test == "benign").sum())
    if algorithm in {"cnn", "rnn", "lstm"}:
        epochs = 3 if dataset in {"cicids2017", "cicids2018", "unsw-nb15", "ciciot2023"} else 5
        result = _train_keras_dl(algorithm, ds.X_train, ds.y_train, ds.X_test,
                                   seed=seed, epochs=epochs)
    elif algorithm == "svm":
        large = dataset in {"cicids2018", "unsw-nb15", "ciciot2023"}
        result = _train_svm(ds.X_train, ds.y_train, ds.X_test, seed=seed,
                              large=large)
    elif algorithm == "extratrees":
        result = _train_extratrees(ds.X_train, ds.y_train, ds.X_test, seed=seed)
    else:
        raise ValueError(f"unsupported fill algorithm: {algorithm}")
    metrics = _summary_metrics(ds.y_test, result["y_pred"],
                                 learning_time=result["learning_time"],
                                 detection_time=result["detection_time"],
                                 n_test=n_test, n_benign=n_benign)
    _augment_output_csv(dataset, algorithm, metrics)
    _write_per_algo_predictions(dataset, algorithm, ds.y_test, result["y_pred"])
    return {
        "dataset": dataset, "algorithm": algorithm,
        "learning_time": result["learning_time"],
        "detection_time": result["detection_time"],
        "f1_score": float(metrics["f1_score"]),
        "n_train": int(len(ds.X_train)),
        "n_test": n_test,
    }
