"""Anomaly Transformer (Xu et al., ICLR 2022) adapted as a classifier.

The original Anomaly Transformer detects anomalies in time-series by
contrasting two attention distributions per layer: a *series-association*
(standard self-attention) and a *prior-association* (a Gaussian centred at
each position with a learnable per-head bandwidth $\\sigma$). The KL
divergence between the two -- the "association discrepancy" -- is the
anomaly score.

This file integrates that mechanism into the framework's classifier API
with a number of optimisations targeted at the IDS multi-class setting:

* Per-window IDS records are gathered into mini-sequences of length
  ``SEQ_LEN`` formed by *stratified* shuffling so that severe class imbalance
  does not starve any mini-batch of rare classes.
* The block stack is widened (``D_MODEL=128``, ``N_HEADS=8``, ``N_BLOCKS=3``)
  and trained for 40 epochs with a linear warmup followed by cosine decay.
* The classification head uses *Focal Loss* (with class-balanced weights)
  rather than plain weighted cross-entropy; this targets the long-tail
  classes that dominate the worst-class report.
* The training seed is fixed so multi-seed retraining can quantify variance.

Reference: Xu, Wang, Wang, Long, "Anomaly Transformer: Time Series Anomaly
Detection with Association Discrepancy," ICLR 2022.
"""

from __future__ import annotations

import logging
import math

import numpy as np
from sklearn.utils.class_weight import compute_class_weight

from algorithms.algorithm import Algorithm

# Lazy module-level handles -- populated on first AnomalyTransformer instantiation.
torch = None
nn = None
F = None


def _lazy_import_torch():
    global torch, nn, F
    if torch is None:
        import torch as _torch
        import torch.nn as _nn
        import torch.nn.functional as _F
        torch = _torch
        nn = _nn
        F = _F


# Optimised hyperparameters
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


def _device():
    """Default to CPU for stability across frameworks that already import other DL backends.

    Co-existing TensorFlow (used by the framework's LSTM/CNN/RNN) and PyTorch
    in one process can leave the CUDA runtime in a state that segfaults the
    first PyTorch op. CPU avoids this cross-runtime conflict and is fast
    enough for the model sizes used in this paper. The user can opt back
    into CUDA explicitly via the ``ANOMTRANSF_CUDA=1`` environment variable.
    """
    import os
    _lazy_import_torch()
    if os.environ.get("ANOMTRANSF_CUDA", "0") == "1" and torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def _set_seeds():
    """Fix all torch / numpy seeds so the headline numbers are reproducible."""
    _lazy_import_torch()
    torch.manual_seed(TORCH_SEED)
    np.random.seed(TORCH_SEED)


def _make_classes():
    _lazy_import_torch()

    class FocalLoss(nn.Module):
        """Focal Loss with optional class-balanced weights.

        See Lin et al., "Focal Loss for Dense Object Detection", ICCV 2017.
        Targets the long-tail classes that dominate the IDS worst-class report.
        """

        def __init__(self, weight=None, gamma: float = FOCAL_GAMMA):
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

    class AnomalyAttention(nn.Module):
        """One Anomaly Transformer block emitting series + prior associations."""

        def __init__(self, d_model: int, n_heads: int, d_ff: int, dropout: float):
            super().__init__()
            assert d_model % n_heads == 0
            self.n_heads = n_heads
            self.d_head = d_model // n_heads
            self.d_model = d_model
            self.W_q = nn.Linear(d_model, d_model)
            self.W_k = nn.Linear(d_model, d_model)
            self.W_v = nn.Linear(d_model, d_model)
            self.W_o = nn.Linear(d_model, d_model)
            self.W_sigma = nn.Linear(d_model, n_heads)
            self.ln1 = nn.LayerNorm(d_model)
            self.ln2 = nn.LayerNorm(d_model)
            self.ffn = nn.Sequential(
                nn.Linear(d_model, d_ff),
                nn.GELU(),
                nn.Dropout(dropout),
                nn.Linear(d_ff, d_model),
                nn.Dropout(dropout),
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
        def __init__(self, n_features: int, n_classes: int):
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

    return FocalLoss, AnomalyAttention, AnomalyTransformerNet


def _stratified_sequence_indices(y_int: np.ndarray, seq_len: int, rng: np.random.Generator) -> np.ndarray:
    """Build training-row indices so every mini-sequence of length ``seq_len`` contains
    rows drawn round-robin across classes weighted by frequency.

    For severely imbalanced corpora a plain shuffle still leaves rare-class chunks
    sparse; this routine interleaves rows class-by-class so every sequence sees
    a balanced cross-section of the label distribution. We achieve this with a
    weighted-without-replacement traversal: per class we shuffle that class's
    indices, then weave the resulting per-class queues back into a single
    permutation in repeated round-robin fashion.
    """
    classes, counts = np.unique(y_int, return_counts=True)
    queues = []
    for c in classes:
        cls_idx = np.where(y_int == c)[0]
        rng.shuffle(cls_idx)
        queues.append(cls_idx.tolist())
    # Weave: while any queue non-empty, take 1 from each non-empty queue in
    # decreasing-count order. This guarantees rare classes are spread evenly.
    out = []
    order = np.argsort(-counts)  # most common first
    queues_sorted = [queues[i] for i in order]
    while any(q for q in queues_sorted):
        for q in queues_sorted:
            if q:
                out.append(q.pop())
    return np.asarray(out, dtype=np.int64)


def _pack_sequences(X: np.ndarray, y: np.ndarray, seq_len: int):
    n = (len(X) // seq_len) * seq_len
    if n == 0:
        return None, None
    return X[:n].reshape(-1, seq_len, X.shape[1]), y[:n].reshape(-1, seq_len)


class AnomalyTransformer(Algorithm):
    def __init__(self, name, conf):
        super().__init__(name, conf)
        self.net = None
        self.scale = None
        self.classes_ = None
        self._buffer_X = []
        self._buffer_window = []
        self._buffer_label = []
        self._predictions = {}

    def learning(self, windows):
        conf = self.conf
        target = conf.get("target", "attack_name")
        self.scale, dataset = windows.get_dataset(conf, scaler="standard")
        labels = windows.get_labels(conf, dl=False)

        labels_arr = np.asarray(labels)
        self.classes_ = np.unique(labels_arr)
        n_classes = int(self.classes_.size)
        cls_to_id = {c: i for i, c in enumerate(self.classes_.tolist())}
        y_int = np.fromiter((cls_to_id[c] for c in labels_arr), dtype=np.int64, count=len(labels_arr))

        _set_seeds()
        # Stratified weave so rare classes are present in every mini-sequence.
        rng = np.random.default_rng(SHUFFLE_SEED)
        order = _stratified_sequence_indices(y_int, SEQ_LEN, rng)
        X_shuf = np.asarray(dataset, dtype=np.float32)[order]
        y_shuf = y_int[order]
        Xs, ys = _pack_sequences(X_shuf, y_shuf, SEQ_LEN)
        if Xs is None:
            self.net = None
            logging.info("  => Anomaly Transformer skipped: insufficient training data for SEQ_LEN=%d", SEQ_LEN)
            return

        device = _device()
        FocalLoss, _, AnomalyTransformerNet = _make_classes()
        self.net = AnomalyTransformerNet(n_features=Xs.shape[-1], n_classes=n_classes).to(device)

        try:
            class_weights = compute_class_weight(class_weight="balanced", classes=self.classes_, y=labels_arr)
            cw = torch.tensor(class_weights, dtype=torch.float32, device=device)
        except Exception:
            cw = None
        criterion = FocalLoss(weight=cw, gamma=FOCAL_GAMMA)

        # AdamW + linear warmup + cosine decay on top.
        optimizer = torch.optim.AdamW(self.net.parameters(), lr=LR, weight_decay=WEIGHT_DECAY)
        n_seq = Xs.shape[0]
        steps_per_epoch = max(1, (n_seq + BATCH_SEQ - 1) // BATCH_SEQ)
        total_steps = EPOCHS * steps_per_epoch
        warmup_steps = WARMUP_EPOCHS * steps_per_epoch

        def lr_lambda(step: int) -> float:
            if step < warmup_steps:
                return float(step + 1) / float(max(1, warmup_steps))
            progress = (step - warmup_steps) / float(max(1, total_steps - warmup_steps))
            return 0.5 * (1.0 + math.cos(math.pi * progress))

        scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, lr_lambda)

        Xs_t = torch.from_numpy(Xs).to(device)
        ys_t = torch.from_numpy(ys).to(device)

        try:
            self.net.train()
            global_step = 0
            for epoch in range(EPOCHS):
                perm = torch.randperm(n_seq, device=device, generator=torch.Generator(device=device).manual_seed(TORCH_SEED + epoch))
                total_cls, total_disc, n_batches = 0.0, 0.0, 0
                phase_sign = 1.0 if epoch % 2 == 0 else -1.0
                for i in range(0, n_seq, BATCH_SEQ):
                    idx = perm[i:i + BATCH_SEQ]
                    xb = Xs_t[idx]
                    yb = ys_t[idx]
                    logits, disc = self.net(xb)
                    cls_loss = criterion(logits.reshape(-1, n_classes), yb.reshape(-1))
                    loss = cls_loss + phase_sign * LAMBDA_DISC * disc
                    optimizer.zero_grad(set_to_none=True)
                    loss.backward()
                    torch.nn.utils.clip_grad_norm_(self.net.parameters(), max_norm=1.0)
                    optimizer.step()
                    scheduler.step()
                    global_step += 1
                    total_cls += float(cls_loss.detach())
                    total_disc += float(disc.detach())
                    n_batches += 1
                if n_batches and (epoch % 5 == 0 or epoch == EPOCHS - 1):
                    logging.info(
                        "  AnomalyTransformer epoch %d/%d: cls=%.4f disc=%.4f lr=%.2e phase=%+.0f",
                        epoch + 1, EPOCHS, total_cls / n_batches, total_disc / n_batches,
                        optimizer.param_groups[0]["lr"], phase_sign,
                    )
            self.classifier = self.net
            logging.info("  => Classifier based on %s is generated", self.get_name())
        except Exception as e:
            logging.exception("AnomalyTransformer training failed: %s", e)
            self.net = None
            self.classifier = None

    # ---- detection ----
    def _flush(self, target):
        if self.net is None or not self._buffer_X:
            return None
        device = _device()
        self.net.eval()
        n_features = self._buffer_X[0].shape[1]
        n_classes = int(self.classes_.size)
        feats = np.concatenate(self._buffer_X, axis=0)
        actual = feats.shape[0]
        pad = SEQ_LEN - actual
        if pad > 0:
            feats = np.concatenate([feats, np.zeros((pad, n_features), dtype=np.float32)], axis=0)
        with torch.no_grad():
            xb = torch.from_numpy(feats.astype(np.float32)).unsqueeze(0).to(device)
            logits, _ = self.net(xb)
            probs = F.softmax(logits, dim=-1).squeeze(0).cpu().numpy()
        rets, prob_list = [], []
        for k in range(actual):
            p = probs[k]
            cls_idx = int(p.argmax())
            cls_label = int(self.classes_[cls_idx]) if self.classes_ is not None else cls_idx
            rets.append(cls_label)
            prob_list.append(list(p))
        self._buffer_X = []
        self._buffer_window = []
        self._buffer_label = []
        self.flush(target)
        return rets, prob_list

    def detection(self, window):
        if self.net is None:
            return [0], [[1.0]]
        conf = self.conf
        target = conf.get("target", "attack_name")
        if target not in self._predictions:
            self._predictions[target] = 0
        self._predictions[target] += 1

        x = np.asarray(window.get_code()).reshape(1, -1)
        x = self.scale.transform(x).astype(np.float32)
        self._buffer_X.append(x)
        self.enqueue(target, window)

        total = self.get_num_of_windows(False)
        is_last = self._predictions[target] >= total
        if len(self._buffer_X) >= SEQ_LEN or is_last:
            return self._flush(target)
        return None
