"""Small CPU temporal attention model with a spatial readout from retained sites."""

from time import perf_counter

import numpy as np
import psutil
import torch
from torch import nn
from torch.nn import functional as F


D4_NAMES = ("D4_full", "D4_graph_free", "D4_shuffled_graph", "D4_temporal_only")
SEED = 20261222


def _peak_mb():
    memory = psutil.Process().memory_info()
    if hasattr(memory, "peak_wset"):
        return memory.peak_wset / 2**20
    import resource
    import sys
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (2**20 if sys.platform == "darwin" else 1024)


class CausalGraphTemporalTransformer(nn.Module):
    """Current-query temporal self-attention over a retained-only trailing window.

    One learned score per output/input pair gives static spatial attention,
    biased by the normalized adjacency of the fitted multilayer graph.
    Temporal-only replaces attention with an unconstrained linear readout.
    """

    def __init__(self, L, S, variant="D4_full", history=4, width=8):
        super().__init__()
        if variant not in D4_NAMES:
            raise ValueError(variant)
        self.history, self.variant = history, variant
        self.register_buffer("sites", torch.as_tensor(S, dtype=torch.long))
        adjacency = (-torch.as_tensor(L, dtype=torch.float32)).clamp_min_(0)
        if variant == "D4_shuffled_graph":
            order = torch.randperm(len(L), generator=torch.Generator().manual_seed(SEED))
            adjacency = adjacency[order][:, order]
        edges = adjacency[:, self.sites]
        bias = 2 * edges / edges.amax(1, keepdim=True).clamp_min(1e-6)
        if variant in ("D4_graph_free", "D4_temporal_only"):
            bias.zero_()
        self.register_buffer("bias", bias)
        self.project = nn.Linear(3, width)
        self.position = nn.Parameter(torch.randn(history + 1, width) * .05)
        self.query = nn.Linear(width, width)
        self.key = nn.Linear(width, width)
        self.value = nn.Linear(width, 1)
        self.spatial = nn.Parameter(torch.full((len(L), len(S)), 1. / len(S)))

    def windows(self, z, mask, rows=None):
        """Select retained sites before encoding any feature. Missing values never enter a token."""
        if z.shape[-1] == self.spatial.shape[0]:
            z, mask = z[:, self.sites], mask[:, self.sites]
        live = mask.bool()
        x = torch.where(live, z, 0.).float()
        h = self.history
        pad = (0, 0, h, 0)
        x = F.pad(x, pad).unfold(0, h + 1, 1)
        m = F.pad(live, pad).unfold(0, h + 1, 1)
        if rows is not None:
            x, m = x[rows], m[rows]
        # Age is computed within each allowed window, including the current sample.
        t = torch.arange(1, h + 2, device=z.device)
        age = (t - (m * t).cummax(-1).values) / (h + 1)
        return torch.stack((x, m, age), dim=-1)

    def decode(self, windows):
        tokens = torch.tanh(self.project(windows) + self.position)
        q = self.query(tokens[:, :, -1:])
        k = self.key(tokens)
        logits = (q * k).sum(-1) * (k.shape[-1] ** -.5)
        history = (logits.softmax(-1) * self.value(tokens).squeeze(-1)).sum(-1)
        signal = windows[:, :, -1, 0] + history
        w = self.spatial
        if self.variant != "D4_temporal_only":
            w = (len(self.sites) * w + self.bias).softmax(-1)
        return F.linear(signal, w)

    def forward(self, z, mask):
        return self.decode(self.windows(z, mask))


def _standardize(y, mask, mu, scale):
    return torch.as_tensor(np.where(mask, (y - mu) / scale, 0.), dtype=torch.float32)


def fit_d4(y, mask, mu, scale, L, S, variant, epochs=18):
    """One matched seed and a uniformly spaced training subset for the CPU smoke test."""
    start = perf_counter()
    torch.manual_seed(SEED)
    model = CausalGraphTemporalTransformer(L, S, variant)
    opt = torch.optim.AdamW(model.parameters(), lr=.001)
    z = _standardize(y, mask, mu, scale)
    valid = torch.as_tensor(mask, dtype=torch.bool)
    h = model.history
    idx = torch.linspace(h, len(y)-1, min(128, len(y)-h)).round().long()
    windows = model.windows(z, valid, idx)
    target = z[idx]
    scored = valid[idx]
    scored[:, S] = False
    for _ in range(epochs):
        for rows in torch.randperm(len(idx)).split(64):
            residual = model.decode(windows[rows]) - target[rows]
            m = scored[rows]
            loss = (residual.square() * m).sum() / m.sum().clamp_min(1)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
    state = dict(weights=model.state_dict(), tail=z[-h:, S].clone(), tail_mask=valid[-h:, S].clone())
    return state, dict(parameters=sum(p.numel() for p in model.parameters()), epochs=epochs,
                       seed=SEED, training_rows=len(idx), train_seconds=perf_counter()-start,
                       peak_rss_mb=_peak_mb())


@torch.inference_mode()
def score_d4(state_dict, y_val, mask_val, mu, scale, L, S, variant, nonnegative=True):
    """Batched CPU inference. Latency is amortized over validation timestamps."""
    model = CausalGraphTemporalTransformer(L, S, variant)
    model.load_state_dict(state_dict["weights"])
    model.eval()
    start = perf_counter()
    y, valid = y_val[:, S], mask_val[:, S]
    z = torch.cat((state_dict["tail"], _standardize(y, valid, mu[S], scale[S])))
    mask = torch.cat((state_dict["tail_mask"], torch.as_tensor(valid, dtype=torch.bool)))
    h = model.history
    outputs = [model(z[i:i+128+h], mask[i:i+128+h])[h:] for i in range(0, len(y), 128)]
    pred = torch.cat(outputs).numpy() * scale + mu
    if nonnegative:
        np.maximum(pred, 0., out=pred)
    pred[:, S] = np.where(valid, y, pred[:, S])
    elapsed = perf_counter() - start
    return pred, dict(latency_ms=1000 * elapsed / len(y), score_seconds=elapsed, peak_rss_mb=_peak_mb())
