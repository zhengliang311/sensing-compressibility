"""Matched CPU and CUDA attention models with a spatial readout from retained sites."""

from copy import deepcopy
from time import perf_counter

import numpy as np
import torch
from scipy.sparse import issparse
from torch import nn
from torch.nn import functional as F

from .receipts import peak_rss_mb


SPATIAL_ONLY = "D4_spatial_only_no_history"
D4_NAMES = ("D4_full", "D4_graph_free", "D4_shuffled_graph", "D4_temporal_only", SPATIAL_ONLY)
SEED = 20261222
TOPOLOGY_CONSTRAINED = "D4_topology_constrained"
D4_ALL_NAMES = D4_NAMES + (TOPOLOGY_CONSTRAINED,)
SIGNED_READOUT = "D4_signed_readout"
MATCHED_RANDOM_MASK = "D4_matched_random_mask"
D4_EXTENDED_NAMES = D4_ALL_NAMES + (SIGNED_READOUT, MATCHED_RANDOM_MASK)
D4_OPTION_A_7_NAMES = ("D4_full", "D4_graph_free", "D4_shuffled_graph", "D4_temporal_only",
                       SPATIAL_ONLY, TOPOLOGY_CONSTRAINED, SIGNED_READOUT)


class CausalGraphTemporalTransformer(nn.Module):
    """Current-query temporal self-attention over a retained-only trailing window.

    One learned score per output/input pair gives static spatial attention,
    biased by the normalized adjacency of the fitted multilayer graph.
    Temporal-only replaces attention with an unconstrained linear readout.
    """

    def __init__(self, L, S, variant="D4_full", history=4, width=8, k_hops=2, seed=SEED,
                 signed_lambda: float = 0.25):
        super().__init__()
        if variant not in D4_EXTENDED_NAMES:
            raise ValueError(variant)
        self.history, self.variant = history, variant
        self.signed_lambda = signed_lambda
        self.register_buffer("sites", torch.as_tensor(S, dtype=torch.long))
        if issparse(L):
            L = L.toarray()
        adjacency = (-torch.as_tensor(L, dtype=torch.float32)).clamp_min_(0)
        if variant == "D4_shuffled_graph":
            order = torch.randperm(len(L), generator=torch.Generator().manual_seed(seed))
            adjacency = adjacency[order][:, order]
        self.constrained_target_fraction = 0.
        self.mean_allowed_fraction = 1.
        if variant in (TOPOLOGY_CONSTRAINED, MATCHED_RANDOM_MASK):
            if k_hops < 0:
                raise ValueError("k_hops must be nonnegative")
            # Propagate only the retained columns of (I + A_bin)^k through all nodes.
            step = (adjacency > 0).float().fill_diagonal_(1.)
            if k_hops == 0:
                mask_s = torch.arange(len(L), device=self.sites.device)[:, None] == self.sites
            else:
                mask_s = step[:, self.sites].bool()
                for _ in range(1, k_hops):
                    mask_s = (step @ mask_s.float()) > 0
            fallback = ~mask_s.any(dim=1)
            self.register_buffer("fallback_mask", fallback, persistent=False)
            mask_s[fallback] = True
            if variant == MATCHED_RANDOM_MASK:
                # Shuffle each row independently, keeping support sizes and the
                # soft graph bias fixed without advancing the initialization RNG.
                gen = torch.Generator().manual_seed(seed)
                order = torch.rand(mask_s.shape, generator=gen).argsort(dim=1)
                mask_s = mask_s.gather(1, order)
            self.register_buffer("support_mask", mask_s)
            self.constrained_target_fraction = (~mask_s.all(dim=1)).sum().item() / len(L)
            self.mean_allowed_fraction = mask_s.sum().item() / mask_s.numel()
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
        return F.linear(signal, self.spatial_weights())

    def spatial_weights(self):
        """Effective coefficients mapping the retained signals to all targets."""
        w = self.spatial
        if self.variant == "D4_temporal_only":
            return w
        logits = len(self.sites) * w + self.bias
        if self.variant in (TOPOLOGY_CONSTRAINED, MATCHED_RANDOM_MASK):
            logits = logits.masked_fill(~self.support_mask, float("-inf"))
        weights = logits.softmax(-1)
        if self.variant == SIGNED_READOUT:
            weights = weights + self.signed_lambda * (w - w.mean(dim=1, keepdim=True))
        return weights

    @torch.no_grad()
    def signed_diagnostics(self, sentinels=None):
        weights = self.spatial_weights()
        mass = (-weights).clamp_min(0).sum(1)
        out = dict(signed_lambda=self.signed_lambda, mean_negative_weight_mass=mass.mean().item(),
                   max_abs_row_sum_error=(weights.sum(1) - 1).abs().max().item())
        if sentinels is not None:
            selected = mass[sentinels]
            out.update(
                sentinel_negative_weight_mass_mean=selected.mean().item() if len(selected) else None,
                sentinel_negative_weight_mass_max=selected.max().item() if len(selected) else None)
        return out

    def sentinel_support(self, sentinels):
        """Count effective support and distinguish fallback from full coverage."""
        if self.variant not in (TOPOLOGY_CONSTRAINED, MATCHED_RANDOM_MASK):
            return dict(sentinel_constrained_fraction=0., sentinel_mean_allowed_sites=float(len(self.sites)),
                        sentinel_constrained_count=0, sentinel_fallback_count=0,
                        constrained_sites=[], fallback_sites=[])
        allowed = self.support_mask[sentinels]
        # Natural full coverage belongs to neither subset.
        constrained = np.asarray(sentinels)[~allowed.all(1).cpu().numpy()]
        fallback = np.asarray(sentinels)[self.fallback_mask[sentinels].cpu().numpy()]
        return dict(sentinel_constrained_fraction=len(constrained) / len(allowed),
                    sentinel_mean_allowed_sites=allowed.sum().item() / len(allowed),
                    sentinel_constrained_count=len(constrained), sentinel_fallback_count=len(fallback),
                    constrained_sites=constrained.tolist(), fallback_sites=fallback.tolist())

    def forward(self, z, mask):
        return self.decode(self.windows(z, mask))


def _standardize(y, mask, mu, scale):
    return torch.as_tensor(np.where(mask, (y - mu) / scale, 0.), dtype=torch.float32)


@torch.no_grad()
def _es_mse(model, windows, target, scored, batch_size):
    """Average over observed, unretained cells, including the final partial batch."""
    sse = target.new_zeros(())
    for i in range(0, len(target), batch_size):
        rows = slice(i, i + batch_size)
        residual = model.decode(windows[rows]) - target[rows]
        sse += (residual.square() * scored[rows]).sum()
    return (sse / scored.sum()).item()


def _check_training_sizes(epochs, batch_size):
    if epochs <= 0 or batch_size <= 0:
        raise ValueError("epochs and batch_size must both be positive")


def fit_d4(y, mask, mu, scale, L, S, variant, epochs=18, *, device="cpu", seed=SEED,
           max_train_rows=128, batch_size=64, val_fraction=0.0, patience=6, lr=1e-3,
           weight_decay=0.0, k_hops=2, history=4, width=8, signed_lambda: float = 0.25):
    """Fit matched variants, optionally reserving a chronological suffix for early stopping."""
    _check_training_sizes(epochs, batch_size)
    start = perf_counter()
    cuda = str(device).startswith("cuda") and torch.cuda.is_available()
    if cuda:
        torch.cuda.reset_peak_memory_stats(device)
    torch.manual_seed(seed)
    model = CausalGraphTemporalTransformer(
        L, S, variant, history, width, k_hops, seed, signed_lambda).to(device)
    gen = torch.Generator().manual_seed(seed)
    # The original smoke fit used AdamW's implicit 0.01 decay and shuffled
    # from the CPU RNG state immediately after initializing the model.
    legacy = (max_train_rows == 128 and val_fraction == 0 and seed == SEED
              and weight_decay == 0 and batch_size == 64 and lr == .001
              and history == 4 and width == 8 and k_hops == 2)
    if legacy:
        gen.set_state(torch.get_rng_state())
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=.01 if legacy else weight_decay)
    z = _standardize(y, mask, mu, scale).to(device)
    valid = torch.as_tensor(mask, dtype=torch.bool, device=device)
    h = model.history
    if max_train_rows is None:
        idx = torch.arange(h, len(y), device=device)
    else:
        idx = torch.linspace(h, len(y)-1, min(max_train_rows, len(y)-h)).round().long().to(device)
    split = len(idx)
    if val_fraction:
        if not 0 < val_fraction < 1 or len(idx) < 2 or patience < 1:
            raise ValueError("Early stopping needs a fraction in (0, 1), two rows and positive patience")
        split = max(1, min(len(idx)-1, int(len(idx) * (1. - val_fraction))))
    train_idx, es_idx = idx[:split], idx[split:]
    # Cache windows in time order. Only positions in the training prefix are shuffled.
    windows = model.windows(z, valid, idx)
    target = z[idx]
    scored = valid[idx]
    scored[:, model.sites] = False
    if len(es_idx) and not scored[split:].any():
        raise ValueError("No observed unretained cells for early stopping")
    best_epoch = best_es_loss = best_weights = None
    epoch = 0
    for epoch in range(1, epochs + 1):
        model.train()
        for rows in torch.randperm(len(train_idx), generator=gen).to(device).split(batch_size):
            residual = model.decode(windows[rows]) - target[rows]
            m = scored[rows]
            loss = (residual.square() * m).sum() / m.sum().clamp_min(1)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        if len(es_idx):
            model.eval()
            mse = _es_mse(model, windows[split:], target[split:], scored[split:], batch_size)
            if best_es_loss is None or mse < best_es_loss:
                best_epoch, best_es_loss = epoch, mse
                best_weights = deepcopy(model.state_dict())
            elif epoch - best_epoch >= patience:
                break
    if best_weights is not None:
        model.load_state_dict(best_weights)
    # CPU checkpoints synchronize the final update and can be read on either device.
    start_tail = len(z) if variant == SPATIAL_ONLY else len(z) - h
    state = dict(tail=z[start_tail:, model.sites].cpu(),
                 tail_mask=valid[start_tail:, model.sites].cpu(),
                 weights=model.cpu().state_dict(), history=history, width=width,
                 k_hops=k_hops, seed=seed)
    diagnostics = {}
    if variant == SIGNED_READOUT:
        state["signed_lambda"] = signed_lambda
        diagnostics = model.signed_diagnostics()
    return state, dict(parameters=sum(p.numel() for p in model.parameters()), epochs=epoch,
                       seed=seed, training_rows=len(train_idx), es_rows=len(es_idx),
                       best_epoch=best_epoch, best_es_loss=best_es_loss,
                       constrained_target_fraction=model.constrained_target_fraction,
                       mean_allowed_fraction=model.mean_allowed_fraction,
                       cuda_peak_mb=torch.cuda.max_memory_allocated(device) / 2**20 if cuda else 0.,
                       train_seconds=perf_counter()-start,
                       peak_rss_mb=peak_rss_mb(), **diagnostics)


@torch.inference_mode()
def score_d4(state_dict, y_val, mask_val, mu, scale, L, S, variant, nonnegative=True, *,
             device="cpu", sentinels=None):
    """Batched inference. Latency is amortized over validation timestamps."""
    model = CausalGraphTemporalTransformer(
        L, S, variant, history=state_dict.get("history", 4), width=state_dict.get("width", 8),
        k_hops=state_dict.get("k_hops", 2), seed=state_dict.get("seed", SEED),
        signed_lambda=state_dict.get("signed_lambda", .25))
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
    cost = dict(latency_ms=1000 * elapsed / len(y), score_seconds=elapsed, peak_rss_mb=peak_rss_mb())
    if variant == SIGNED_READOUT:
        cost.update(model.signed_diagnostics(sentinels))
    if sentinels is not None:
        cost.update(model.sentinel_support(sentinels))
    return pred, cost


def fit_smoke(train, mu, scale, L, order, budgets=(74, 368), epochs=18, *, device="cpu", threads=None):
    """Fit all five variants on matched retained prefixes and training rows."""
    return fit_d4_suite(train, mu, scale, L, order, budgets, variants=D4_NAMES, seeds=(SEED,),
                        epochs=epochs, max_train_rows=128, val_fraction=0., weight_decay=0.,
                        device=device, threads=threads)


def fit_d4_suite(train, mu, scale, L, order, budgets, *, variants=D4_ALL_NAMES,
                 seeds=(20261222, 20261223, 20261224), epochs=40, batch_size=64,
                 val_fraction=.15, patience=6, weight_decay=1e-4, k_hops=2,
                 max_train_rows=None, device="cpu", threads=None, signed_lambda: float = 0.25):
    """Return one CPU checkpoint and training record per budget, variant and seed."""
    _check_training_sizes(epochs, batch_size)
    if threads is not None:
        torch.set_num_threads(threads)
    fits = []
    for b in budgets:
        sites = np.asarray(order[:b])
        if b <= 0 or len(sites) != b:
            raise ValueError(f"D4 requires a positive budget within placement capacity, got {b}")
        for model in variants:
            for seed in seeds:
                state, meta = fit_d4(
                    train.y, train.mask, mu, scale, L, sites, model, epochs, device=device,
                    seed=seed, max_train_rows=max_train_rows, batch_size=batch_size,
                    val_fraction=val_fraction, patience=patience, weight_decay=weight_decay,
                    k_hops=k_hops, signed_lambda=signed_lambda)
                fits.append(dict(b=int(b), model=model, state=state,
                                 train_high_water_mb=meta.pop("peak_rss_mb"), **meta))
    return fits


def score_smoke(fits, val, mu, scale, L, order, H, *, nonnegative=True, device="cpu", threads=None,
                sentinel_diagnostics=False):
    """Evaluate the sealed models on the common observed sentinel cells."""
    if threads is not None:
        torch.set_num_threads(threads)
    observed = val.mask[:, H]
    target = val.y[:, H][observed]
    cuda = str(device).startswith("cuda")
    rows = []
    for fit in fits:
        row = fit.copy()
        sites = np.asarray(order[:row["b"]])
        if np.intersect1d(sites, H).size:
            raise ValueError("D4 sentinels overlap retained sites")
        start = perf_counter()
        if sentinel_diagnostics and cuda:
            torch.cuda.reset_peak_memory_stats(device)
        pred, cost = score_d4(row.pop("state"), val.y, val.mask, mu, scale, L, sites,
                              row["model"], nonnegative=nonnegative, device=device,
                              sentinels=H if sentinel_diagnostics else None)
        err = pred[:, H][observed] - target
        sse = float(err @ err)
        if sentinel_diagnostics:
            for group in ("constrained", "fallback"):
                subset = cost.pop(f"{group}_sites")
                live = val.mask[:, subset]
                residual = pred[:, subset][live] - val.y[:, subset][live]
                row[f"{group}_only_n_cells"] = residual.size
                row[f"{group}_only_rmse"] = (
                    float(np.sqrt(np.mean(residual**2))) if residual.size else None)
            row["stop_epoch"] = row["epochs"]
            row["wall_seconds"] = row["train_seconds"] + (perf_counter() - start)
            if cuda:
                score_peak = torch.cuda.max_memory_allocated(device) / 2**20
                row["cuda_peak_mb"] = max(row["cuda_peak_mb"], score_peak)
        row.update(rmse=float(np.sqrt(sse / target.size)) if target.size else None,
                   sse=sse, n_cells=target.size, score_high_water_mb=cost.pop("peak_rss_mb"), **cost)
        rows.append(row)
    return rows


def score_d4_suite(fits, val, mu, scale, L, order, H, *, nonnegative=True, device="cpu", threads=None):
    """Report common-cell scores and population variation across matched seeds."""
    rows = score_smoke(fits, val, mu, scale, L, order, H, nonnegative=nonnegative,
                       device=device, threads=threads, sentinel_diagnostics=True)
    groups = {}
    for row in rows:
        groups.setdefault((row["b"], row["model"]), []).append(row)
    summary = []
    for (b, model), group in groups.items():
        rmses = [r["rmse"] for r in group if r["rmse"] is not None]
        summary.append(dict(
            b=b, model=model, n_seeds=len(group), n_cells=group[0]["n_cells"],
            mean_rmse=float(np.mean(rmses)) if rmses else None,
            std_rmse=float(np.std(rmses)) if rmses else None,
            mean_train_seconds=float(np.mean([r["train_seconds"] for r in group])),
            mean_latency_ms=float(np.mean([r["latency_ms"] for r in group])),
            max_cuda_peak_mb=max(r["cuda_peak_mb"] for r in group)))
    return dict(per_seed=rows, summary=summary)
