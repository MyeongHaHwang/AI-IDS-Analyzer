#!/usr/bin/env python3
"""Standalone Anomaly Transformer runner.

Trains the same Anomaly Transformer used by the framework on the prepared
train/test CSVs directly, bypassing the per-window object pipeline. Used for
datasets where the framework's data loader is unstable on this host. Emits
``output-<ds>-anomtransf.csv`` with the same metric schema as the framework's
result reporter so the downstream paper tooling can ingest results uniformly.
"""

from __future__ import annotations

import argparse
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.preprocessing import StandardScaler
from sklearn.utils.class_weight import compute_class_weight

SEQ_LEN = 32
D_MODEL = 128
N_HEADS = 8
N_BLOCKS = 3
D_FF = 256
DROPOUT = 0.15
EPOCHS = 40
WARMUP_EPOCHS = 4
BATCH_SEQ = 32
LR = 5e-4
WEIGHT_DECAY = 1e-4
LAMBDA_DISC = 0.02
FOCAL_GAMMA = 2.0
SHUFFLE_SEED = 20260508
TORCH_SEED = 20260508

FEATURE_START = 7
FEATURE_END = 48
LABEL_COL = "attack_name"


class AnomalyAttention(nn.Module):
    def __init__(self, d_model, n_heads, d_ff, dropout):
        super().__init__()
        self.n_heads = n_heads
        self.d_head = d_model // n_heads
        self.W_q = nn.Linear(d_model, d_model)
        self.W_k = nn.Linear(d_model, d_model)
        self.W_v = nn.Linear(d_model, d_model)
        self.W_o = nn.Linear(d_model, d_model)
        self.W_sigma = nn.Linear(d_model, n_heads)
        self.ln1 = nn.LayerNorm(d_model)
        self.ln2 = nn.LayerNorm(d_model)
        self.ffn = nn.Sequential(
            nn.Linear(d_model, d_ff), nn.GELU(), nn.Dropout(dropout),
            nn.Linear(d_ff, d_model), nn.Dropout(dropout),
        )
        self.dropout = nn.Dropout(dropout)

    def forward(self, x):
        B, L, D = x.shape
        H, dh = self.n_heads, self.d_head
        h = self.ln1(x)
        Q = self.W_q(h).view(B, L, H, dh).transpose(1, 2)
        K = self.W_k(h).view(B, L, H, dh).transpose(1, 2)
        V = self.W_v(h).view(B, L, H, dh).transpose(1, 2)
        scores = torch.matmul(Q, K.transpose(-1, -2)) / math.sqrt(dh)
        series = F.softmax(scores, dim=-1)
        sigma = self.W_sigma(h).transpose(1, 2)
        sigma = F.softplus(sigma) + 1e-3
        positions = torch.arange(L, device=x.device, dtype=x.dtype)
        dist2 = (positions.unsqueeze(0) - positions.unsqueeze(1)).pow(2)
        prior = torch.exp(-dist2.view(1, 1, L, L) / (2.0 * sigma.unsqueeze(-1).pow(2)))
        prior = prior / (prior.sum(dim=-1, keepdim=True) + 1e-8)
        eps = 1e-8
        kl_p_s = (prior * (torch.log(prior + eps) - torch.log(series + eps))).sum(-1)
        kl_s_p = (series * (torch.log(series + eps) - torch.log(prior + eps))).sum(-1)
        discrepancy = (kl_p_s + kl_s_p).mean()
        attn_out = torch.matmul(self.dropout(series), V)
        attn_out = attn_out.transpose(1, 2).contiguous().view(B, L, D)
        attn_out = self.W_o(attn_out)
        z = x + attn_out
        z = z + self.ffn(self.ln2(z))
        return z, discrepancy


class AnomalyTransformerNet(nn.Module):
    def __init__(self, n_features, n_classes):
        super().__init__()
        self.input_proj = nn.Linear(n_features, D_MODEL)
        self.input_ln = nn.LayerNorm(D_MODEL)
        self.pos_embed = nn.Parameter(torch.zeros(1, SEQ_LEN, D_MODEL))
        nn.init.trunc_normal_(self.pos_embed, std=0.02)
        self.blocks = nn.ModuleList(
            [AnomalyAttention(D_MODEL, N_HEADS, D_FF, DROPOUT) for _ in range(N_BLOCKS)]
        )
        self.head_ln = nn.LayerNorm(D_MODEL)
        self.head_drop = nn.Dropout(DROPOUT)
        self.head = nn.Linear(D_MODEL, n_classes)

    def forward(self, x):
        h = self.input_ln(self.input_proj(x)) + self.pos_embed
        total_disc = 0.0
        for blk in self.blocks:
            h, disc = blk(h)
            total_disc = total_disc + disc
        logits = self.head(self.head_drop(self.head_ln(h)))
        return logits, total_disc / max(len(self.blocks), 1)


class FocalLoss(nn.Module):
    def __init__(self, weight=None, gamma=FOCAL_GAMMA):
        super().__init__()
        self.weight = weight
        self.gamma = gamma

    def forward(self, logits, target):
        log_prob = F.log_softmax(logits, dim=-1)
        prob = log_prob.exp()
        target = target.long()
        log_pt = log_prob.gather(-1, target.unsqueeze(-1)).squeeze(-1)
        pt = prob.gather(-1, target.unsqueeze(-1)).squeeze(-1)
        focal_factor = (1.0 - pt).clamp_min(1e-7).pow(self.gamma)
        if self.weight is not None:
            w = self.weight[target]
        else:
            w = torch.ones_like(log_pt)
        return -(w * focal_factor * log_pt).mean()


def _stratified_indices(y_int, rng):
    classes, counts = np.unique(y_int, return_counts=True)
    queues = []
    for c in classes:
        cls_idx = np.where(y_int == c)[0]
        rng.shuffle(cls_idx)
        queues.append(cls_idx.tolist())
    out = []
    order = np.argsort(-counts)
    queues_sorted = [queues[i] for i in order]
    while any(q for q in queues_sorted):
        for q in queues_sorted:
            if q:
                out.append(q.pop())
    return np.asarray(out, dtype=np.int64)


def resolve_csvs(code_dir: Path, ds: str):
    runs_train = code_dir / "runs" / f"{ds}-train.csv"
    runs_test = code_dir / "runs" / f"{ds}-test.csv"
    if runs_train.exists() and runs_test.exists():
        return runs_train, runs_test
    return code_dir / "data" / ds / "training-flow.csv", code_dir / "data" / ds / "test-flow.csv"


def load_xy(path: Path):
    df = pd.read_csv(path, low_memory=False)
    cols = list(df.columns)
    feat_cols = cols[FEATURE_START:FEATURE_END + 1]
    X = df[feat_cols].apply(pd.to_numeric, errors="coerce").fillna(0.0).to_numpy(dtype=np.float32)
    y = df[LABEL_COL].astype(str).to_numpy()
    return X, y


def macro_metrics(y_true, y_pred):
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
    eps = 1e-12
    prec_c = tp / (tp + fp + eps)
    rec_c = tp / (tp + fn + eps)
    f1_c = 2 * prec_c * rec_c / (prec_c + rec_c + eps)
    support = cm.sum(axis=1)
    mask = support > 0
    out = {}
    out["precision"] = float(prec_c[mask].mean()) if mask.any() else 0.0
    out["recall"] = float(rec_c[mask].mean()) if mask.any() else 0.0
    out["f1"] = float(f1_c[mask].mean()) if mask.any() else 0.0
    out["accuracy"] = float(np.diag(cm).sum() / max(cm.sum(), 1))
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
    out["true_negative"] = int(cm[label_to_id[benign_class], label_to_id[benign_class]]) if benign_class is not None else 0
    return out


def pack_sequences(X, y, seq_len):
    n = (len(X) // seq_len) * seq_len
    if n == 0:
        return None, None
    return X[:n].reshape(-1, seq_len, X.shape[1]), y[:n].reshape(-1, seq_len)


def fit_anomaly_transformer(X_train, y_train, X_test, classes_):
    n_classes = len(classes_)
    cls_to_id = {c: i for i, c in enumerate(classes_.tolist())}
    y_train_int = np.fromiter((cls_to_id[c] for c in y_train), dtype=np.int64, count=len(y_train))

    torch.manual_seed(TORCH_SEED)
    np.random.seed(TORCH_SEED)
    rng = np.random.default_rng(SHUFFLE_SEED)
    order = _stratified_indices(y_train_int, rng)
    Xs, ys = pack_sequences(X_train[order], y_train_int[order], SEQ_LEN)
    if Xs is None:
        raise RuntimeError("training set too small for SEQ_LEN")

    device = torch.device("cpu")
    net = AnomalyTransformerNet(n_features=Xs.shape[-1], n_classes=n_classes).to(device)
    cw = compute_class_weight(class_weight="balanced", classes=classes_, y=y_train)
    cw = torch.tensor(cw, dtype=torch.float32, device=device)
    crit = FocalLoss(weight=cw, gamma=FOCAL_GAMMA)
    opt = torch.optim.AdamW(net.parameters(), lr=LR, weight_decay=WEIGHT_DECAY)

    n_seq = Xs.shape[0]
    steps_per_epoch = max(1, (n_seq + BATCH_SEQ - 1) // BATCH_SEQ)
    total_steps = EPOCHS * steps_per_epoch
    warmup_steps = WARMUP_EPOCHS * steps_per_epoch

    def lr_lambda(step):
        if step < warmup_steps:
            return float(step + 1) / float(max(1, warmup_steps))
        progress = (step - warmup_steps) / float(max(1, total_steps - warmup_steps))
        return 0.5 * (1.0 + math.cos(math.pi * progress))

    sched = torch.optim.lr_scheduler.LambdaLR(opt, lr_lambda)

    Xs_t = torch.from_numpy(Xs).to(device)
    ys_t = torch.from_numpy(ys).to(device)

    net.train()
    t0 = time.time()
    for epoch in range(EPOCHS):
        gen = torch.Generator(device=device).manual_seed(TORCH_SEED + epoch)
        perm = torch.randperm(n_seq, device=device, generator=gen)
        phase = 1.0 if epoch % 2 == 0 else -1.0
        for i in range(0, n_seq, BATCH_SEQ):
            idx = perm[i:i + BATCH_SEQ]
            xb = Xs_t[idx]; yb = ys_t[idx]
            logits, disc = net(xb)
            cls_loss = crit(logits.reshape(-1, n_classes), yb.reshape(-1))
            loss = cls_loss + phase * LAMBDA_DISC * disc
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), max_norm=1.0)
            opt.step()
            sched.step()
    train_time = time.time() - t0

    # inference
    net.eval()
    n_test = len(X_test)
    pad = (SEQ_LEN - n_test % SEQ_LEN) % SEQ_LEN
    if pad > 0:
        X_pad = np.concatenate([X_test, np.zeros((pad, X_test.shape[1]), dtype=np.float32)], axis=0)
    else:
        X_pad = X_test
    X_pad_t = torch.from_numpy(X_pad).reshape(-1, SEQ_LEN, X_pad.shape[1])
    t0 = time.time()
    preds = []
    with torch.no_grad():
        for i in range(X_pad_t.shape[0]):
            logits, _ = net(X_pad_t[i:i+1])
            cls_idx = logits.argmax(dim=-1).squeeze(0).cpu().numpy()
            preds.append(cls_idx)
    preds = np.concatenate(preds, axis=0)[:n_test]
    test_time = time.time() - t0

    y_pred = np.array([classes_[i] for i in preds])
    return y_pred, train_time, test_time


def write_output_csv(out_path: Path, metrics: dict, train_time: float, test_time: float, n_test: int, n_benign: int, n_step: int):
    """Write the same flat metric CSV format the framework's result reporter emits."""
    rows = [
        ("metric", "anomaly_transformer"),
        ("learning_time", f"{train_time:.2f}"),
        ("f1_score", f"{metrics['f1']*100:.2f}"),
        ("test_packets", "0"),
        ("true_negative", str(metrics.get("true_negative", 0))),
        ("accuracy", f"{metrics['accuracy']*100:.2f}"),
        ("num_of_step_windows", str(n_step)),
        ("precision", f"{metrics['precision']*100:.2f}"),
        ("recall", f"{metrics['recall']*100:.2f}"),
        ("num_of_test_samples", str(n_test)),
        ("num_of_benign_windows", str(n_benign)),
        ("detection_time", f"{test_time:.2f}"),
        ("false_positive_rate", f"{metrics['fpr']*100:.2f}"),
        ("false_negative_rate", f"{metrics['fnr']*100:.2f}"),
    ]
    with out_path.open("w") as f:
        for k, v in rows:
            f.write(f"{k},{v}\n")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--code-dir", default=str(Path(__file__).resolve().parents[1]))
    p.add_argument("--datasets", nargs="+", required=True)
    args = p.parse_args()

    code_dir = Path(args.code_dir)
    for ds in args.datasets:
        train_csv, test_csv = resolve_csvs(code_dir, ds)
        if not train_csv.exists() or not test_csv.exists():
            print(f"[skip] {ds}: missing CSV", flush=True)
            continue
        print(f"[run] {ds}", flush=True)
        X_train, y_train = load_xy(train_csv)
        X_test, y_test = load_xy(test_csv)
        scaler = StandardScaler()
        X_train_s = scaler.fit_transform(X_train).astype(np.float32)
        X_test_s = scaler.transform(X_test).astype(np.float32)
        classes_ = np.unique(y_train)
        try:
            y_pred, t_train, t_test = fit_anomaly_transformer(X_train_s, y_train, X_test_s, classes_)
        except Exception as e:
            print(f"  [fail] {ds}: {e}", flush=True)
            continue
        m = macro_metrics(y_test, y_pred)
        n_step = int((y_test != "benign").sum() if "benign" in y_test else len(y_test))
        n_benign = int((y_test == "benign").sum() if "benign" in y_test else (y_test == "Normal").sum())
        out = code_dir / f"output-{ds}-anomtransf.csv"
        write_output_csv(out, m, t_train, t_test, len(y_test), n_benign, n_step)
        print(f"  [ok] {out.name} f1={m['f1']*100:.2f}% acc={m['accuracy']*100:.2f}% train={t_train:.1f}s", flush=True)


if __name__ == "__main__":
    main()
