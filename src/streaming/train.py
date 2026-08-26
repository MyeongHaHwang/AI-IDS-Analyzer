"""Train deployment-model bundles for the streaming experiments.

Two dataset paths:

mirai      train on data/mirai/training-flow.csv via the SAME loader the
           detection-quality layer uses (src.evaluation.datasets), so
           the streaming feature vector matches the training features
           column-for-column. The fitted scaler (scaled models only) is
           persisted and reused verbatim at inference time.

unsw-mg24  the shipped flow CSVs are renamed CICFlowMeter records whose
           semantics differ from the framework's window features, so
           streaming models are trained on windows extracted from the
           raw traces BY THIS PIPELINE (capture-grouped split: training
           captures and test captures are disjoint files). This is the
           leakage-resistant grouped design.

Bundles are cached under runs/comnet_models/<dataset>-<model>-s<seed>.joblib.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import joblib
import numpy as np

CODE_DIR = Path(__file__).resolve().parents[2]
import sys
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from src.streaming.pipeline import (FlowFeatureEncoder, ModelBundle,
                                    StreamingWindowManager,
                                    iter_labeled_packets)

MODELS_DIR = CODE_DIR / "runs" / "comnet_models"
EXTRACT_DIR = CODE_DIR / "results" / "comnet" / "extracted"

DEPLOYMENT_MODELS = ["logistic_regression", "decision_tree", "random_forest",
                     "xgboost", "lightgbm", "catboost"]

# UNSW-MG24 capture-grouped split (files are disjoint between roles).
MG24 = CODE_DIR / "data" / "unsw-mg24"
MG24_TRAIN_CAPTURES = [
    ("Synthetic benign network traffic/Admin department network traffic/192.168.6.2.pcap", "benign", 250_000),
    ("Synthetic benign network traffic/Teaching department network traffic/192.168.3.3.pcap", "benign", 250_000),
    ("Malicious network traffic/dos1.pcap", "dos", 250_000),
    ("Malicious network traffic/scan1_nmap.pcap", "scanning", None),
    ("Malicious network traffic/backdoor1.pcap", "backdoor", None),
    ("Malicious network traffic/hydra_password.pcap", "password_attack", None),
    ("Malicious network traffic/sql_injection.pcap", "web_attack", None),
]
MG24_TEST_CAPTURES = [
    ("Synthetic benign network traffic/Admin department network traffic/192.168.6.3.pcap", "benign", 250_000),
    ("Synthetic benign network traffic/Teaching department network traffic/192.168.3.4.pcap", "benign", 250_000),
    ("Malicious network traffic/ddos1.pcap", "dos", 250_000),
    ("Malicious network traffic/scan2_nikto.pcap", "scanning", None),
    ("Malicious network traffic/backdoor2.pcap", "backdoor", None),
    ("Malicious network traffic/ftp_password.pcap", "password_attack", None),
    ("Malicious network traffic/shellshock.pcap", "web_attack", None),
]

ATTACK_STEP = {"benign": "benign", "dos": "impact", "scanning": "reconnaissance",
               "backdoor": "persistence", "password_attack": "credential_access",
               "web_attack": "initial_access"}


def mirai_feature_names() -> list[str]:
    from src.evaluation.datasets import load_flow_dataset
    ds = load_flow_dataset("mirai")
    return ds.feature_names, ds


def extract_windows_from_pcap(pcap_rel: str, label: str,
                              max_packets: int | None,
                              feature_names: list[str],
                              base_dir: Path = MG24) -> tuple[np.ndarray, list, dict]:
    """Batch-extract windows via the streaming manager (same code path).

    Returns (X, labels, provenance). Cached as .npz keyed by inputs.
    """
    EXTRACT_DIR.mkdir(parents=True, exist_ok=True)
    key = f"{pcap_rel}|{label}|{max_packets}|{','.join(feature_names)}"
    import hashlib
    h = hashlib.sha256(key.encode()).hexdigest()[:16]
    cache = EXTRACT_DIR / f"win_{h}.npz"
    prov = {"pcap": pcap_rel, "label": label, "max_packets": max_packets,
            "cache": str(cache.relative_to(CODE_DIR))}
    if cache.exists():
        z = np.load(cache, allow_pickle=True)
        return z["X"], list(z["labels"]), prov
    mgr = StreamingWindowManager()
    enc = FlowFeatureEncoder(feature_names)
    fixed = (label, ATTACK_STEP.get(label, label), 0 if label == "benign" else 1)
    X, labels = [], []
    last_ts = None
    n_pkts = 0
    for pkt in iter_labeled_packets(base_dir / pcap_rel, None,
                                    fixed_label=fixed, max_packets=max_packets):
        n_pkts += 1
        last_ts = pkt.get_timestamp()
        for w in mgr.add_packet(pkt):
            X.append(enc.encode(w))
            labels.append(label if w.get_attack_flag() or label == "benign"
                          else "benign")
    if last_ts is not None:
        for w in mgr.flush(last_ts):
            X.append(enc.encode(w))
            labels.append(label)
    Xa = np.vstack(X) if X else np.empty((0, len(feature_names)), np.float32)
    np.savez_compressed(cache, X=Xa, labels=np.array(labels, dtype=object))
    prov.update({"packets": n_pkts, "windows": int(len(labels))})
    return Xa, labels, prov


def mg24_feature_names() -> list[str]:
    """Feature set for the pipeline-extracted UNSW-MG24 windows: every
    registered flow feature, sorted (mirrors load_flow_dataset order)."""
    from iutils.futils import init_flow_features

    class _S:
        def __init__(self):
            self.features = []

        def add_feature(self, f):
            self.features.append(f)

    s = _S()
    init_flow_features(s)
    return sorted(f.get_name() for f in s.features)


def build_bundle(dataset: str, model_name: str, seed: int = 42,
                 force: bool = False) -> Path:
    from src.evaluation.models import make_model, SCALED_MODELS

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    out = MODELS_DIR / f"{dataset}-{model_name}-s{seed}.joblib"
    if out.exists() and not force:
        return out

    t0 = time.time()
    if dataset == "mirai":
        feature_names, ds = mirai_feature_names()
        X_train, y_train = ds.X_train, ds.y_train
        prov = {"train_source": "data/mirai/training-flow.csv",
                "loader": "src.evaluation.datasets.load_flow_dataset"}
    elif dataset == "unsw-mg24":
        feature_names = mg24_feature_names()
        parts_X, parts_y, provs = [], [], []
        for rel, lab, cap in MG24_TRAIN_CAPTURES:
            X, labels, p = extract_windows_from_pcap(rel, lab, cap, feature_names)
            parts_X.append(X)
            parts_y.extend(labels)
            provs.append(p)
        X_train = np.vstack(parts_X)
        y_train = np.array(parts_y)
        # Deterministic per-class cap (stride subsample) to bound training
        # cost; recorded in the bundle provenance.
        CAP = 150_000
        keep = np.zeros(len(y_train), dtype=bool)
        for cls in np.unique(y_train):
            idx = np.flatnonzero(y_train == cls)
            if len(idx) > CAP:
                idx = idx[:: int(np.ceil(len(idx) / CAP))][:CAP]
            keep[idx] = True
        X_train, y_train = X_train[keep], y_train[keep]
        prov = {"train_source": "pipeline-extracted windows (capture-grouped)",
                "captures": provs, "per_class_cap_stride": CAP}
    else:
        raise KeyError(dataset)

    scaler = None
    Xt = X_train
    if model_name in SCALED_MODELS:
        from sklearn.preprocessing import StandardScaler
        scaler = StandardScaler().fit(X_train)
        Xt = scaler.transform(X_train)

    model = make_model(model_name, seed=seed)
    le = None
    if model_name == "xgboost":
        from sklearn.preprocessing import LabelEncoder
        le = LabelEncoder()
        y_fit = le.fit_transform(y_train)
    else:
        y_fit = y_train
    model.fit(Xt, y_fit)
    train_sec = time.time() - t0

    bundle = ModelBundle(
        model_id=model_name, model=model, scaler=scaler, label_encoder=le,
        feature_names=list(feature_names),
        meta={"dataset": dataset, "seed": seed, "train_sec": train_sec,
              "n_train": int(len(y_train)),
              "classes": sorted(set(map(str, y_train))),
              "provenance": prov,
              "single_thread_note": "n_jobs forced to 1 by runner env"})
    # Atomic publish: concurrent builders/cells must never observe a
    # partially-written bundle.
    tmp = out.with_suffix(f".tmp{time.time_ns()}")
    joblib.dump(bundle, tmp)
    tmp.replace(out)
    meta_path = out.with_suffix(".meta.json")
    meta_path.write_text(json.dumps(bundle.meta, indent=1, default=str))
    return out


def extract_test_stream(dataset: str, feature_names: list[str]):
    """Pre-extract the test-side window stream (rate/onoff modes) and
    the trace list for trace mode."""
    if dataset == "mirai":
        EXTRACT_DIR.mkdir(parents=True, exist_ok=True)
        import hashlib
        h = hashlib.sha256(("mirai-test|" + ",".join(feature_names))
                           .encode()).hexdigest()[:16]
        cache = EXTRACT_DIR / f"win_{h}.npz"
        if cache.exists():
            z = np.load(cache, allow_pickle=True)
            return z["X"], list(z["labels"])
        label_file = CODE_DIR / "data" / "mirai" / "test.label"
        parts_X, parts_y = [], []
        mgr = StreamingWindowManager()
        enc = FlowFeatureEncoder(feature_names)
        last_ts = None

        def _lab(w):
            names = w.get_attack_name()
            return (str(names[0]).lower() if w.get_attack_flag() and names
                    else "benign")
        for pkt in iter_labeled_packets(CODE_DIR / "data/mirai/test.pcap",
                                        label_file):
            last_ts = pkt.get_timestamp()
            for w in mgr.add_packet(pkt):
                parts_X.append(enc.encode(w))
                parts_y.append(_lab(w))
        for w in mgr.flush(last_ts):
            parts_X.append(enc.encode(w))
            parts_y.append(_lab(w))
        X = np.vstack(parts_X)
        np.savez_compressed(cache, X=X,
                            labels=np.array(parts_y, dtype=object))
        return X, parts_y
    if dataset == "unsw-mg24":
        parts_X, parts_y = [], []
        for rel, lab, cap in MG24_TEST_CAPTURES:
            X, labels, _ = extract_windows_from_pcap(rel, lab, cap, feature_names)
            parts_X.append(X)
            parts_y.extend(labels)
        return np.vstack(parts_X), parts_y
    raise KeyError(dataset)
