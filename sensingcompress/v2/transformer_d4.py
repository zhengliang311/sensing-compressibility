"""Matched CPU and CUDA attention models with a spatial readout from retained sites."""

from time import perf_counter

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from .receipts import peak_rss_mb


SPATIAL_ONLY = "D4_spatial_only_no_history"
D4_NAMES = ("D4_full", "D4_graph_free", "D4_shuffled_graph", "D4_temporal_only", SPATIAL_ONLY)
SEED = 20261222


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
        if self.variant == SPATIAL_ONLY:
            if rows is not None:
                x, live = x[rows], live[rows]
            # Keep identical parameterization and position slots. No past
            # value, validity bit or time since last sighting enters a token.
            current = torch.stack((x, live, ~live), dim=-1)
            return F.pad(current.unsqueeze(-2), (0, 0, h, 0))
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


def fit_d4(y, mask, mu, scale, L, S, variant, epochs=18, *, device="cpu"):
    """Fit on matched rows with the same initialization and minibatches across variants."""
    start = perf_counter()
    torch.manual_seed(SEED)
    model = CausalGraphTemporalTransformer(L, S, variant).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=.001)
    z = _standardize(y, mask, mu, scale).to(device)
    valid = torch.as_tensor(mask, dtype=torch.bool, device=device)
    h = model.history
    idx = torch.linspace(h, len(y)-1, min(128, len(y)-h)).round().long().to(device)
    windows = model.windows(z, valid, idx)
    target = z[idx]
    scored = valid[idx]
    scored[:, model.sites] = False
    for _ in range(epochs):
        for rows in torch.randperm(len(idx)).to(device).split(64):
            residual = model.decode(windows[rows]) - target[rows]
            m = scored[rows]
            loss = (residual.square() * m).sum() / m.sum().clamp_min(1)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
    # CPU checkpoints synchronize the final update and can be read on either device.
    start_tail = len(z) if variant == SPATIAL_ONLY else len(z) - h
    state = dict(tail=z[start_tail:, model.sites].cpu(),
                 tail_mask=valid[start_tail:, model.sites].cpu(),
                 weights=model.cpu().state_dict())
    return state, dict(parameters=sum(p.numel() for p in model.parameters()), epochs=epochs,
                       seed=SEED, training_rows=len(idx), train_seconds=perf_counter()-start,
                       peak_rss_mb=peak_rss_mb())


@torch.inference_mode()
def score_d4(state_dict, y_val, mask_val, mu, scale, L, S, variant, nonnegative=True, *, device="cpu"):
    """Batched inference. Latency is amortized over validation timestamps."""
    model = CausalGraphTemporalTransformer(L, S, variant)
    model.load_state_dict(state_dict["weights"])
    model.to(device).eval()
    start = perf_counter()
    y, valid = y_val[:, S], mask_val[:, S]
    z = torch.cat((state_dict["tail"], _standardize(y, valid, mu[S], scale[S]))).to(device)
    mask = torch.cat((state_dict["tail_mask"], torch.as_tensor(valid, dtype=torch.bool))).to(device)
    h = len(state_dict["tail"])
    outputs = [model(z[i:i+128+h], mask[i:i+128+h])[h:] for i in range(0, len(y), 128)]
    pred = torch.cat(outputs).cpu().numpy() * scale + mu
    if nonnegative:
        np.maximum(pred, 0., out=pred)
    pred[:, S] = np.where(valid, y, pred[:, S])
    elapsed = perf_counter() - start
    return pred, dict(latency_ms=1000 * elapsed / len(y), score_seconds=elapsed, peak_rss_mb=peak_rss_mb())


def fit_smoke(train, mu, scale, L, order, budgets=(74, 368), epochs=18, *, device="cpu", threads=None):
    """Fit all five variants on matched retained prefixes and training rows."""
    if threads is not None:
        torch.set_num_threads(threads)
    fits = []
    for b in budgets:
        sites = np.asarray(order[:b])
        if b <= 0 or len(sites) != b:
            raise ValueError(f"D4 requires a positive budget within placement capacity, got {b}")
        for model in D4_NAMES:
            state, meta = fit_d4(train.y, train.mask, mu, scale, L, sites, model, epochs, device=device)
            fits.append(dict(b=int(b), model=model, state=state,
                             train_high_water_mb=meta.pop("peak_rss_mb"), **meta))
    return fits


def score_smoke(fits, val, mu, scale, L, order, H, *, nonnegative=True, device="cpu", threads=None):
    """Evaluate the sealed models on the common observed sentinel cells."""
    if threads is not None:
        torch.set_num_threads(threads)
    observed = val.mask[:, H]
    target = val.y[:, H][observed]
    rows = []
    for fit in fits:
        row = fit.copy()
        sites = np.asarray(order[:row["b"]])
        if np.intersect1d(sites, H).size:
            raise ValueError("D4 sentinels overlap retained sites")
        pred, cost = score_d4(row.pop("state"), val.y, val.mask, mu, scale, L, sites,
                              row["model"], nonnegative=nonnegative, device=device)
        err = pred[:, H][observed] - target
        sse = float(err @ err)
        rows.append(dict(**row, rmse=float(np.sqrt(sse / target.size)) if target.size else None,
                         sse=sse, n_cells=target.size,
                         score_high_water_mb=cost.pop("peak_rss_mb"), **cost))
    return rows
