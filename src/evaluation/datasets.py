"""Lightweight CSV-only dataset loader for the CnS evaluation extension.

This module is deliberately decoupled from ``modules/dataset_handler.py``
so the new experiments can reuse the same training partitions without
incurring the per-window object overhead of the framework's pipeline.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

CODE_DIR = Path(__file__).resolve().parents[2]


# Per-dataset I/O recipes. Each entry maps a logical dataset name to the
# train/test CSVs and the columns that must NOT be used as features.
DATASET_REGISTRY: Dict[str, Dict] = {
    "nsl-kdd": {
        "train": CODE_DIR / "data/nsl-kdd/training-flow.csv",
        "test": CODE_DIR / "data/nsl-kdd/test-flow.csv",
        "label_col": "attack_name",
        "binary_col": "attack_flag",
        "step_col": "attack_step",
        "drop": ["attack_name", "attack_flag", "attack_step", "unknown"],
        "categorical": ["protocol", "service", "flag"],
    },
    "ton-iot": {
        "train": CODE_DIR / "data/ton-iot/training-flow.csv",
        "test": CODE_DIR / "data/ton-iot/test-flow.csv",
        "label_col": "attack_name",
        "binary_col": "attack_flag",
        "step_col": "attack_step",
        "drop": ["attack_name", "attack_flag", "attack_step"],
        "categorical": [],
    },
    "unsw-nb15": {
        "train": CODE_DIR / "data/unsw-nb15/training-flow.csv",
        "test": CODE_DIR / "data/unsw-nb15/test-flow.csv",
        "label_col": "attack_name",
        "binary_col": "attack_flag",
        "step_col": "attack_step",
        "drop": ["attack_name", "attack_flag", "attack_step"],
        "categorical": ["protocol", "service", "state"],
    },
    "mirai": {
        "train": CODE_DIR / "data/mirai/training-flow.csv",
        "test": CODE_DIR / "data/mirai/test-flow.csv",
        "label_col": "attack_name",
        "binary_col": "attack_flag",
        "step_col": "attack_step",
        "drop": ["attack_name", "attack_flag", "attack_step",
                 "window_start", "window_end", "src_ip_addr",
                 "dst_ip_addr", "src_port", "dst_port", "protocol"],
        "categorical": [],
    },
    "unsw-mg24": {
        "train": CODE_DIR / "data/unsw-mg24/training-flow.csv",
        "test": CODE_DIR / "data/unsw-mg24/test-flow.csv",
        "label_col": "attack_name",
        "binary_col": "attack_flag",
        "step_col": "attack_step",
        "drop": ["attack_name", "attack_flag", "attack_step",
                 "window_start", "window_end", "src_ip_addr",
                 "dst_ip_addr", "src_port", "dst_port", "protocol"],
        "categorical": [],
    },
    "cicids2017": {
        "train": CODE_DIR / "runs/cicids2017-train.csv",
        "test": CODE_DIR / "runs/cicids2017-test.csv",
        "label_col": "attack_name",
        "binary_col": "attack_flag",
        "step_col": "attack_step",
        "drop": ["attack_name", "attack_flag", "attack_step",
                 "window_start", "window_end", "src_ip_addr",
                 "dst_ip_addr", "src_port", "dst_port", "protocol"],
        "categorical": [],
    },
    "cicids2018": {
        "train": CODE_DIR / "runs/cicids2018-train.csv",
        "test": CODE_DIR / "runs/cicids2018-test.csv",
        "label_col": "attack_name",
        "binary_col": "attack_flag",
        "step_col": "attack_step",
        "drop": ["attack_name", "attack_flag", "attack_step",
                 "window_start", "window_end", "src_ip_addr",
                 "dst_ip_addr", "src_port", "dst_port", "protocol"],
        "categorical": [],
    },
    "ciciot2023": {
        "train": CODE_DIR / "runs/ciciot2023-train.csv",
        "test": CODE_DIR / "runs/ciciot2023-test.csv",
        "label_col": "attack_name",
        "binary_col": "attack_flag",
        "step_col": "attack_step",
        "drop": ["attack_name", "attack_flag", "attack_step",
                 "window_start", "window_end", "src_ip_addr",
                 "dst_ip_addr", "src_port", "dst_port", "protocol"],
        "categorical": [],
    },
}


@dataclass
class FlowDataset:
    name: str
    X_train: np.ndarray
    X_test: np.ndarray
    y_train: np.ndarray  # multi-class string labels
    y_test: np.ndarray
    binary_train: np.ndarray  # 0/1
    binary_test: np.ndarray
    feature_names: List[str]
    benign_label: str = "benign"

    def attack_names(self) -> List[str]:
        return sorted(set(self.y_train.tolist() + self.y_test.tolist()))


def _normalize_feature(df: pd.DataFrame, categorical: List[str]) -> pd.DataFrame:
    """Force numeric-only feature matrix (categorical -> ordinal, other strings dropped)."""
    df = df.copy()
    for c in categorical:
        if c in df.columns:
            codes, _ = pd.factorize(df[c].astype(str))
            df[c] = codes
    # Drop any remaining object columns
    obj_cols = df.select_dtypes(include=["object"]).columns.tolist()
    for c in obj_cols:
        # if all entries are numeric, coerce; else drop
        coerced = pd.to_numeric(df[c], errors="coerce")
        if coerced.notna().all():
            df[c] = coerced
        else:
            df = df.drop(columns=[c])
    df = df.replace([np.inf, -np.inf], np.nan).fillna(0.0)
    return df


def load_flow_dataset(name: str, max_train: Optional[int] = None,
                      max_test: Optional[int] = None,
                      seed: int = 42) -> FlowDataset:
    """Load a dataset's train/test partition into a numeric feature matrix."""
    if name not in DATASET_REGISTRY:
        raise KeyError(f"Unknown dataset: {name}")
    spec = DATASET_REGISTRY[name]
    train_path = Path(spec["train"])
    test_path = Path(spec["test"])
    if not train_path.exists() or not test_path.exists():
        raise FileNotFoundError(f"Missing CSVs for {name}: {train_path}, {test_path}")
    df_tr = pd.read_csv(train_path, low_memory=False)
    df_te = pd.read_csv(test_path, low_memory=False)

    # Data-defect guard: a handful of rows in shipped CSVs are one field
    # short (e.g. 4 rows in data/mirai/test-flow.csv), which shifts the
    # label columns and leaves attack_name NaN / attack_flag non-numeric.
    # Such rows are dropped (feature values are misaligned and unusable);
    # the drop is logged so audits can account for the row counts.
    binary_col_ = spec.get("binary_col")
    for _name, _df in (("train", df_tr), ("test", df_te)):
        if binary_col_ and binary_col_ in _df.columns:
            bad = pd.to_numeric(_df[binary_col_], errors="coerce").isna()
            if bad.any():
                import logging
                logging.warning("load_flow_dataset(%s): dropping %d malformed "
                                "%s rows (short field count)", name,
                                int(bad.sum()), _name)
                _df.drop(index=_df.index[bad], inplace=True)

    label_col = spec["label_col"]
    binary_col = spec.get("binary_col")
    drop = spec.get("drop", [])
    categorical = spec.get("categorical", [])

    y_train = df_tr[label_col].astype(str).str.lower().str.strip().to_numpy()
    y_test = df_te[label_col].astype(str).str.lower().str.strip().to_numpy()
    if binary_col and binary_col in df_tr.columns:
        binary_train = df_tr[binary_col].astype(int).to_numpy()
    else:
        binary_train = (y_train != "benign").astype(np.int32)
    if binary_col and binary_col in df_te.columns:
        binary_test = df_te[binary_col].astype(int).to_numpy()
    else:
        binary_test = (y_test != "benign").astype(np.int32)

    feat_tr = _normalize_feature(df_tr.drop(columns=[c for c in drop if c in df_tr.columns]),
                                 categorical)
    feat_te = _normalize_feature(df_te.drop(columns=[c for c in drop if c in df_te.columns]),
                                 categorical)
    common = sorted(set(feat_tr.columns) & set(feat_te.columns))
    feat_tr = feat_tr[common]
    feat_te = feat_te[common]
    X_train = feat_tr.to_numpy(dtype=np.float32)
    X_test = feat_te.to_numpy(dtype=np.float32)

    rng = np.random.default_rng(seed)
    if max_train and max_train < len(X_train):
        idx = rng.choice(len(X_train), size=max_train, replace=False)
        X_train, y_train, binary_train = X_train[idx], y_train[idx], binary_train[idx]
    if max_test and max_test < len(X_test):
        idx = rng.choice(len(X_test), size=max_test, replace=False)
        X_test, y_test, binary_test = X_test[idx], y_test[idx], binary_test[idx]

    return FlowDataset(
        name=name,
        X_train=X_train,
        X_test=X_test,
        y_train=y_train,
        y_test=y_test,
        binary_train=binary_train,
        binary_test=binary_test,
        feature_names=list(common),
    )
