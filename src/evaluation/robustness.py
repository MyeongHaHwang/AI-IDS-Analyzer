"""Constrained feature-level adversarial robustness evaluation.

We never generate real network traffic. Instead, we apply offline
perturbations to the feature vector of attack samples. The perturbation is
constrained to keep features within their training-set quantile range and
to leave a configurable subset of features (such as protocol identifiers)
immutable. This corresponds to the upper bound that an attacker who can
reshape only continuous flow statistics could realistically achieve.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional

import numpy as np

from src.evaluation.datasets import load_flow_dataset
from src.evaluation.models import fit_predict, make_model, SCALED_MODELS
from src.metrics.security_metrics import (auprc, auroc, binary_f1, fpr_fnr,
                                           summarize)


# Features that are intuitively immutable in a feature-level evasion: identity
# of the protocol family, port-related counters, etc. The remainder is treated
# as mutable continuous statistics. This list is per-dataset; missing entries
# default to "everything is mutable".
IMMUTABLE_FEATURES: Dict[str, List[str]] = {
    "nsl-kdd": ["protocol", "service", "flag", "land", "logged_in",
                "is_host_login", "is_guest_login", "su_attempted",
                "root_shell", "wrong_fragment", "urgent"],
    "unsw-nb15": ["protocol", "service", "state", "is_ftp_login",
                  "is_sm_ips_ports", "ct_ftp_cmd"],
    "ton-iot": ["protocol", "l4_src_port", "l4_dst_port", "l7_proto"],
    "mirai": ["protocol", "src_port", "dst_port", "is_tcp", "is_udp",
              "is_icmp", "flow_protocol", "flow_syn", "flow_ack",
              "flow_psh", "flow_rst", "flow_fin", "flow_urg",
              "flow_cwr", "flow_ece"],
    "unsw-mg24": ["protocol", "src_port", "dst_port", "is_tcp", "is_udp",
                  "is_icmp", "flow_protocol"],
    "cicids2017": ["protocol", "src_port", "dst_port", "is_tcp", "is_udp",
                   "is_icmp", "flow_protocol", "flow_syn", "flow_ack",
                   "flow_psh", "flow_rst", "flow_fin", "flow_urg",
                   "flow_cwr", "flow_ece"],
}


def _mutable_mask(feature_names: List[str], dataset_name: str) -> np.ndarray:
    immutable = set(IMMUTABLE_FEATURES.get(dataset_name, []))
    return np.array([f not in immutable for f in feature_names], dtype=bool)


def _perturb(X: np.ndarray, mutable: np.ndarray,
             low: np.ndarray, high: np.ndarray,
             epsilon: float, seed: int = 42) -> np.ndarray:
    """Random uniform perturbation, scaled by per-feature range and epsilon."""
    rng = np.random.default_rng(seed)
    perturb = rng.uniform(-1.0, 1.0, size=X.shape).astype(np.float32)
    span = (high - low).astype(np.float32)
    span = np.where(span == 0, 1.0, span)
    delta = perturb * span * epsilon * mutable.astype(np.float32)
    Xp = np.clip(X + delta, low, high)
    return Xp


def evaluate_robustness(dataset_name: str, model_name: str,
                        epsilons: Iterable[float] = (0.0, 0.01, 0.03, 0.05, 0.10),
                        seed: int = 42,
                        max_train: Optional[int] = None,
                        max_test: Optional[int] = None,
                        n_perturb_seeds: int = 3,
                        **model_hp) -> List[Dict]:
    ds = load_flow_dataset(dataset_name, max_train=max_train, max_test=max_test, seed=seed)
    out = fit_predict(model_name, ds.X_train, ds.y_train, ds.X_test,
                      seed=seed, **model_hp)
    model = out["model"]

    # Per-feature train range (5%/95% quantiles) so perturbations stay realistic
    low = np.quantile(ds.X_train, 0.01, axis=0).astype(np.float32)
    high = np.quantile(ds.X_train, 0.99, axis=0).astype(np.float32)
    mutable = _mutable_mask(ds.feature_names, dataset_name)

    rows: List[Dict] = []
    # Identify attack samples in the test set (subset is what we perturb)
    attack_mask = ds.y_test != "benign"
    benign_X = ds.X_test[~attack_mask]
    benign_y = ds.y_test[~attack_mask]
    attack_X = ds.X_test[attack_mask]
    attack_y = ds.y_test[attack_mask]

    def _predict(X):
        if X.shape[0] == 0:
            return np.array([], dtype=str)
        if model_name == "xgboost":
            yi = model.predict(X)
            classes = out["classes"]
            return np.array([classes[i] for i in yi], dtype=str)
        return np.asarray(model.predict(X)).reshape(-1).astype(str)

    for eps in epsilons:
        if eps == 0.0:
            seeds = [seed]
        else:
            seeds = [seed + k for k in range(n_perturb_seeds)]
        for psd in seeds:
            t0 = time.perf_counter()
            if eps == 0.0:
                Xp = attack_X
            else:
                Xp = _perturb(attack_X, mutable, low, high, eps, seed=psd)
            y_pred_attack = _predict(Xp)
            y_pred_benign = _predict(benign_X)
            y_pred = np.concatenate([y_pred_attack, y_pred_benign])
            y_true = np.concatenate([attack_y, benign_y])
            attack_recall_binary = float(np.mean(y_pred_attack != "benign"))
            row = summarize(y_true, y_pred)
            row["dataset"] = dataset_name
            row["model"] = model_name
            row["epsilon"] = float(eps)
            row["perturb_seed"] = int(psd)
            row["attack_recall_binary"] = attack_recall_binary
            row["n_perturbed_samples"] = int(len(attack_X))
            row["wallclock_sec"] = float(time.perf_counter() - t0)
            rows.append(row)
            print(f"[robust] {dataset_name} | {model_name:>20s} eps={eps:.2f} "
                  f"seed={psd} -> binF1={row.get('binary_f1', float('nan')):.3f} "
                  f"attRec={attack_recall_binary:.3f}")
    return rows


def run(datasets: List[str], models: List[str],
        output_dir: Path = Path("results/cns/robustness"),
        seed: int = 42, max_train: Optional[int] = None,
        max_test: Optional[int] = None,
        epsilons=(0.0, 0.01, 0.03, 0.05, 0.10),
        n_perturb_seeds: int = 3) -> List[Dict]:
    output_dir.mkdir(parents=True, exist_ok=True)
    all_rows: List[Dict] = []
    for ds in datasets:
        try:
            for m in models:
                rows = evaluate_robustness(ds, m, epsilons=epsilons, seed=seed,
                                            max_train=max_train,
                                            max_test=max_test,
                                            n_perturb_seeds=n_perturb_seeds)
                all_rows.extend(rows)
        except FileNotFoundError as exc:
            print(f"[skip] {ds}: {exc}")
    if all_rows:
        import pandas as pd
        pd.DataFrame(all_rows).to_csv(output_dir / "robustness.csv", index=False)
    return all_rows
