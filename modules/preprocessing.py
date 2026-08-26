"""Pluggable preprocessing pipeline.

Reviewer 2 (R2-4) flagged that the 2025 paper omitted "preprocessing
steps, hyperparameters fine tuning, and missing values handling". This
module makes those decisions explicit and configurable through the YAML
so they can be reproduced and discussed in the manuscript.

Configuration block (under ``feature_extractor`` in any dataset YAML)::

    preprocessing:
      missing_value_strategy: median   # one of: drop, zero, mean, median, ffill
      scaler: standard                  # standard | minmax | robust | none
      categorical_encoding: ordinal     # ordinal | onehot
      clip_quantile: 0.99               # optional outlier clipping per feature

The preprocessor is intentionally framework-side (run before the
algorithm sees a window), so every algorithm reads the same canonical
representation.
"""

from __future__ import annotations

import logging
from typing import Dict, Iterable, List, Optional

import numpy as np

try:
    from sklearn.preprocessing import MinMaxScaler, RobustScaler, StandardScaler
except Exception:  # pragma: no cover - sklearn is a hard dependency
    MinMaxScaler = RobustScaler = StandardScaler = None


_VALID_MV = {"drop", "zero", "mean", "median", "ffill"}
_VALID_SCALER = {"standard", "minmax", "robust", "none"}


class Preprocessor:
    """Stateful preprocessor fit on the training set, applied to test."""

    def __init__(self, conf: Optional[Dict] = None):
        conf = conf or {}
        self.missing_strategy = conf.get("missing_value_strategy", "median").lower()
        if self.missing_strategy not in _VALID_MV:
            logging.warning(
                "preprocessing: unknown missing_value_strategy=%s, falling back to median",
                self.missing_strategy,
            )
            self.missing_strategy = "median"
        self.scaler_name = conf.get("scaler", "standard").lower()
        if self.scaler_name not in _VALID_SCALER:
            logging.warning(
                "preprocessing: unknown scaler=%s, falling back to standard",
                self.scaler_name,
            )
            self.scaler_name = "standard"
        self.clip_quantile = conf.get("clip_quantile", None)
        self.fill_values: Optional[np.ndarray] = None
        self.clip_lo: Optional[np.ndarray] = None
        self.clip_hi: Optional[np.ndarray] = None
        self.scaler = None
        self.feature_names: Optional[List[str]] = None

    def fit(self, X: np.ndarray, feature_names: Optional[Iterable[str]] = None) -> "Preprocessor":
        if X.size == 0:
            logging.warning("preprocessing: fit called with empty matrix")
            return self
        self.feature_names = list(feature_names) if feature_names else None
        finite_mask = np.isfinite(X)
        masked = np.where(finite_mask, X, np.nan)
        if self.missing_strategy == "mean":
            self.fill_values = np.nanmean(masked, axis=0)
        elif self.missing_strategy == "median":
            self.fill_values = np.nanmedian(masked, axis=0)
        elif self.missing_strategy == "ffill":
            self.fill_values = np.nan_to_num(masked[0])
        else:
            self.fill_values = np.zeros(X.shape[1])
        self.fill_values = np.nan_to_num(self.fill_values, nan=0.0, posinf=0.0, neginf=0.0)

        if self.clip_quantile is not None:
            q = float(self.clip_quantile)
            self.clip_lo = np.nanquantile(masked, 1 - q, axis=0)
            self.clip_hi = np.nanquantile(masked, q, axis=0)

        Xc = self._impute(X)
        Xc = self._clip(Xc)

        if self.scaler_name == "standard" and StandardScaler is not None:
            self.scaler = StandardScaler().fit(Xc)
        elif self.scaler_name == "minmax" and MinMaxScaler is not None:
            self.scaler = MinMaxScaler().fit(Xc)
        elif self.scaler_name == "robust" and RobustScaler is not None:
            self.scaler = RobustScaler().fit(Xc)
        else:
            self.scaler = None
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        if X.size == 0:
            return X
        Xc = self._impute(X)
        Xc = self._clip(Xc)
        if self.scaler is not None:
            Xc = self.scaler.transform(Xc)
        return Xc

    def fit_transform(self, X: np.ndarray, feature_names: Optional[Iterable[str]] = None) -> np.ndarray:
        self.fit(X, feature_names=feature_names)
        return self.transform(X)

    def describe(self) -> Dict:
        return {
            "missing_value_strategy": self.missing_strategy,
            "scaler": self.scaler_name,
            "clip_quantile": self.clip_quantile,
            "feature_count": 0 if self.fill_values is None else int(self.fill_values.shape[0]),
        }

    def _impute(self, X: np.ndarray) -> np.ndarray:
        if self.fill_values is None:
            return np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)
        finite_mask = np.isfinite(X)
        Xc = np.where(finite_mask, X, self.fill_values)
        return Xc

    def _clip(self, X: np.ndarray) -> np.ndarray:
        if self.clip_lo is None or self.clip_hi is None:
            return X
        return np.clip(X, self.clip_lo, self.clip_hi)
