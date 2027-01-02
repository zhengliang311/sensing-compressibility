"""Exact retained-site decoders with bounded device storage for training and inference."""

from time import perf_counter

import numpy as np
import torch
from scipy import sparse
from torch import nn
from torch.nn import functional as F

from . import decoders as linear
from . import transformer_d4 as d4
from .receipts import peak_rss_mb


def _adjacency(L):
    adj = (-sparse.csr_matrix(L)).maximum(0).astype(np.float32).tocsr()
    adj.eliminate_zeros()
    return adj


def _reachable(adj, sites, k_hops):
    """Retained columns of the Boolean power of I + A."""
    if k_hops < 0:
        raise ValueError("k_hops must be nonnegative")
    n = adj.shape[0]
    if not k_hops:
        return torch.arange(n)[:, None] == torch.as_tensor(sites)
    step = (adj > 0).astype(np.float32) + sparse.eye(n, format="csr", dtype=np.float32)
    mask = step[:, sites].toarray() > 0
    for _ in range(1, k_hops):
        mask = (step @ mask.astype(np.float32)) > 0
    return torch.from_numpy(mask)


def topology_subsets(L, S, sentinels, k_hops=2):
    """Natural full coverage belongs to neither topology comparison."""
    held = np.asarray(sentinels, int)
    allowed = _reachable(_adjacency(L), S, k_hops)[held]
    fallback = ~allowed.any(1)
    constrained = ~fallback & ~allowed.all(1)
    return held[constrained.numpy()].tolist(), held[fallback.numpy()].tolist()


def extract_windows_for_rows(z_s, m_s, row_indices, history, spatial_only):
    """Gather exactly the requested trailing windows, including left padding at time zero."""
    rows = torch.as_tensor(row_indices, dtype=torch.long, device=z_s.device)
    if spatial_only:
        live = m_s[rows].bool()
        current = torch.stack((torch.where(live, z_s[rows], 0.).float(), live, ~live), -1)
        return F.pad(current.unsqueeze(-2), (0, 0, history, 0))
    t = torch.arange(1, history + 2, device=z_s.device)
    idx = rows[:, None] + t - (history + 1)
    indices = idx.clamp_min(0)
    m = (m_s[indices].bool() & (idx >= 0).unsqueeze(-1)).transpose(1, 2)
    x = torch.where(m, z_s[indices].transpose(1, 2), 0.).float()
    age = (t - (m * t).cummax(-1).values) / (history + 1)
    return torch.stack((x, m, age), -1)


class ScalableCausalGraphTemporalTransformer(d4.CausalGraphTemporalTransformer):
    """Reuse the frozen decoder, readout and diagnostics with retained-column graph buffers."""

    def __init__(self, L, S, variant="D4_full", history=4, width=8, k_hops=2, seed=d4.SEED,
                 signed_lambda=.25):
        nn.Module.__init__(self)
        if variant not in d4.D4_EXTENDED_NAMES:
            raise ValueError(variant)
        self.history, self.variant, self.signed_lambda = history, variant, signed_lambda
        self.register_buffer("sites", torch.as_tensor(S, dtype=torch.long))
        sites = self.sites.numpy()
        n, b = L.shape[0], len(sites)
        adj = _adjacency(L)
        if variant == "D4_shuffled_graph":
            order = torch.randperm(n, generator=torch.Generator().manual_seed(seed)).numpy()
            adj = adj[order][:, order]
        self.constrained_target_fraction, self.mean_allowed_fraction = 0., 1.
        if variant in (d4.TOPOLOGY_CONSTRAINED, d4.MATCHED_RANDOM_MASK):
            allowed = _reachable(adj, sites, k_hops)
            fallback = ~allowed.any(1)
            self.register_buffer("fallback_mask", fallback, persistent=False)
            allowed[fallback] = True
            if variant == d4.MATCHED_RANDOM_MASK:
                gen = torch.Generator().manual_seed(seed)
                order = torch.rand(allowed.shape, generator=gen).argsort(dim=1)
                allowed = allowed.gather(1, order)
            self.register_buffer("support_mask", allowed)
            self.constrained_target_fraction = (~allowed.all(1)).sum().item() / n
            self.mean_allowed_fraction = allowed.sum().item() / allowed.numel()
        edges = torch.from_numpy(adj[:, sites].toarray())
        bias = 2 * edges / edges.amax(1, keepdim=True).clamp_min(1e-6)
        if variant in ("D4_graph_free", "D4_temporal_only"):
            bias.zero_()
        self.register_buffer("bias", bias)
        # Match the initialization RNG stream and parameter registration order.
        self.project = nn.Linear(3, width)
        self.position = nn.Parameter(torch.randn(history + 1, width) * .05)
        self.query = nn.Linear(width, width)
        self.key = nn.Linear(width, width)
        self.value = nn.Linear(width, 1)
        self.spatial = nn.Parameter(torch.full((n, b), 1. / b))

    def windows(self, z, mask, rows=None):
        if z.shape[-1] == self.spatial.shape[0]:
            z, mask = z[:, self.sites], mask[:, self.sites]
        if rows is None or isinstance(rows, slice):
            indices = torch.arange(len(z), device=z.device)
            rows = indices if rows is None else indices[rows]
        return extract_windows_for_rows(z, mask, rows, self.history, self.variant == d4.SPATIAL_ONLY)


def _slices(n, size):
    for start in range(0, n, size):
        yield slice(start, min(start + size, n))


def _retained_series(y, mask, mu, scale, sites, device):
    # Leave room for window indices, ages and tokens in addition to 5 bytes per entry.
    shape = len(y), len(sites)
    where = "cpu" if len(y) * len(sites) > 60_000_000 else device
    z = torch.empty(shape, device=where, dtype=torch.float32)
    m = torch.empty(shape, device=where, dtype=torch.bool)
    for block in _slices(len(y), 512):
        live = mask[block, sites]
        z[block] = d4._standardize(y[block, sites], live, mu[sites], scale[sites])
        m[block] = torch.as_tensor(live)
    return z, m


def fit_d4_scalable(y, mask, mu, scale, L, S, variant, epochs=18, *, device="cpu", seed=d4.SEED,
                    max_train_rows=None, batch_size=64, val_fraction=.15, patience=6, lr=1e-3,
                    weight_decay=0., k_hops=2, history=4, width=8, signed_lambda=.25):
    """Train on all eligible times by default. Only the current batch needs all-site targets."""
    d4._check_training_sizes(epochs, batch_size)
    start = perf_counter()
    cuda = torch.device(device).type == "cuda"
    if cuda:
        torch.cuda.reset_peak_memory_stats(device)
    torch.manual_seed(seed)
    S = np.asarray(S, int)
    model = ScalableCausalGraphTemporalTransformer(
        L, S, variant, history, width, k_hops, seed, signed_lambda).to(device)
    gen = torch.Generator().manual_seed(seed)
    legacy = (max_train_rows == 128 and val_fraction == 0 and seed == d4.SEED
              and weight_decay == 0 and batch_size == 64 and lr == .001
              and history == 4 and width == 8 and k_hops == 2)
    if legacy:
        gen.set_state(torch.get_rng_state())
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=.01 if legacy else weight_decay)
    z_s, m_s = _retained_series(y, mask, mu, scale, S, device)
    idx = torch.arange(history, len(y))
    if max_train_rows is not None:
        idx = torch.linspace(history, len(y)-1, min(max_train_rows, len(idx))).round().long()
    split = len(idx)
    if val_fraction:
        if not 0 < val_fraction < 1 or len(idx) < 2 or patience < 1:
            raise ValueError("Early stopping needs a fraction in (0, 1), two rows and positive patience")
        split = max(1, min(len(idx)-1, int(len(idx) * (1. - val_fraction))))
    train_idx, es_idx = idx[:split], idx[split:]

    def batch_sse(rows):
        times = rows.numpy()
        valid = mask[times]
        target = d4._standardize(y[times], valid, mu, scale).to(device)
        valid[:, S] = False
        scored = torch.as_tensor(valid, dtype=torch.bool, device=device)
        windows = model.windows(z_s, m_s, rows).to(device)
        residual = model.decode(windows) - target
        return (residual.square() * scored).sum(), scored.sum()

    best_epoch = best_es_loss = best_weights = None
    for epoch in range(1, epochs + 1):
        model.train()
        for order in torch.randperm(len(train_idx), generator=gen).split(batch_size):
            sse, count = batch_sse(train_idx[order])
            loss = sse / count.clamp_min(1)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        if len(es_idx):
            model.eval()
            with torch.no_grad():
                total = z_s.new_zeros((), device=device)
                cells = torch.zeros((), dtype=torch.long, device=device)
                for rows in es_idx.split(batch_size):
                    sse, count = batch_sse(rows)
                    total += sse
                    cells += count
                if not cells:
                    raise ValueError("No observed unretained cells for early stopping")
                mse = (total / cells).item()
            if best_es_loss is None or mse < best_es_loss:
                best_epoch, best_es_loss = epoch, mse
                best_weights = {k: p.detach().to("cpu", copy=True) for k, p in model.named_parameters()}
            elif epoch - best_epoch >= patience:
                break
    model.cpu()
    if best_weights is not None:
        model.load_state_dict({**model.state_dict(), **best_weights})
    start_tail = len(y) if variant == d4.SPATIAL_ONLY else len(y) - history
    # A view into the retained time series would serialize the entire underlying storage.
    state = dict(tail=z_s[start_tail:].to("cpu", copy=True),
                 tail_mask=m_s[start_tail:].to("cpu", copy=True), weights=model.state_dict(),
                 history=history, width=width, k_hops=k_hops, seed=seed)
    diagnostics = {}
    if variant == d4.SIGNED_READOUT:
        state["signed_lambda"] = signed_lambda
        diagnostics = model.signed_diagnostics()
    return state, dict(parameters=sum(p.numel() for p in model.parameters()), epochs=epoch,
                       seed=seed, training_rows=len(train_idx), es_rows=len(es_idx),
                       best_epoch=best_epoch, best_es_loss=best_es_loss,
                       constrained_target_fraction=model.constrained_target_fraction,
                       mean_allowed_fraction=model.mean_allowed_fraction,
                       cuda_peak_mb=torch.cuda.max_memory_allocated(device) / 2**20 if cuda else 0.,
                       train_seconds=perf_counter() - start, peak_rss_mb=peak_rss_mb(), **diagnostics)


def sentinel_metrics(pred, y, mask, scale, sentinels, support=None, subsets=None):
    """Pool physical cells and average standardized MSE over supported reporting sites."""
    held = np.asarray(sentinels, int)
    estimate = pred[:, held] if pred.shape[1] == y.shape[1] else pred
    truth = y[:, held]
    live = mask[:, held] & np.isfinite(truth)
    residual = np.where(live, estimate - truth, 0.).astype(float, copy=False)
    counts = live.sum(0)
    site_sse = np.einsum("ij,ij->j", residual, residual)
    resolved = (counts > 0) & (scale[held] > 0)
    if support is not None:
        resolved &= support[held]

    def metrics(selected):
        cells = int(counts[selected].sum())
        sse = float(site_sse[selected].sum())
        keep = selected & resolved
        mse = site_sse[keep] / counts[keep] / scale[held[keep]]**2
        return dict(n_cells=cells, sse=sse, rmse=float(np.sqrt(sse / cells)) if cells else None,
                    standardized_sites=len(mse),
                    equal_site_standardized_rmse=float(np.sqrt(mse.mean())) if len(mse) else None)

    result = metrics(np.ones(len(held), bool))
    if subsets is not None:
        for name, sites in zip(("constrained", "fallback"), subsets, strict=True):
            group = metrics(np.isin(held, sites))
            result.update({f"{name}_only_{k}": v for k, v in group.items()})
    return result


@torch.inference_mode()
def score_d4_scalable(state_dict, y_val, mask_val, mu, scale, L, S, variant, nonnegative=True, *,
                      device="cpu", sentinels=None, support=None, subsets=None, sentinels_only=False):
    """Stream the frozen 128-row inference batches with their exact training/validation tails."""
    S = np.asarray(S, int)
    if sentinels_only and sentinels is None:
        raise ValueError("sentinels_only requires sentinel indices")
    if sentinels is not None and np.intersect1d(S, sentinels).size:
        raise ValueError("D4 sentinels overlap retained sites")
    model = ScalableCausalGraphTemporalTransformer(
        L, S, variant, history=state_dict["history"], width=state_dict["width"],
        k_hops=state_dict["k_hops"], seed=state_dict["seed"],
        signed_lambda=state_dict.get("signed_lambda", .25))
    # Disk checkpoints can omit the deterministic graph buffers.
    weights = state_dict["weights"].copy()
    for key in ("sites", "bias", "support_mask"):
        if hasattr(model, key):
            weights.setdefault(key, getattr(model, key))
    model.load_state_dict(weights)
    model.to(device).eval()
    start = perf_counter()
    tail, tail_mask = state_dict["tail"], state_dict["tail_mask"]
    h = len(tail)
    cols = np.asarray(sentinels, int) if sentinels_only else slice(None)
    pred = np.empty((len(y_val), len(mu[cols])), dtype=np.result_type(mu, scale, np.float32))
    for rows in _slices(len(y_val), 128):
        y, live = y_val[rows, S], mask_val[rows, S]
        z = torch.cat((tail, d4._standardize(y, live, mu[S], scale[S])))
        m = torch.cat((tail_mask, torch.as_tensor(live, dtype=torch.bool)))
        values = model(z.to(device), m.to(device))[h:, cols].cpu().numpy()
        block = values * scale[cols] + mu[cols]
        if nonnegative:
            np.maximum(block, 0., out=block)
        if not sentinels_only:
            block[:, S] = np.where(live, y, block[:, S])
        pred[rows] = block
        if h:
            tail, tail_mask = z[-h:], m[-h:]
    elapsed = perf_counter() - start
    cost = dict(latency_ms=1000 * elapsed / len(pred), score_seconds=elapsed)
    if variant == d4.SIGNED_READOUT:
        cost.update(model.signed_diagnostics(sentinels))
    if sentinels is not None:
        cost.update(model.sentinel_support(sentinels))
        if subsets is None and hasattr(model, "support_mask"):
            subsets = cost["constrained_sites"], cost["fallback_sites"]
        cost.update(sentinel_metrics(pred, y_val, mask_val, scale, sentinels, support, subsets))
    cost["peak_rss_mb"] = peak_rss_mb()
    return pred, cost


DIRECT_LIMIT = 2500
CG_LIMIT = 12_000


def _sparse_solve(system, rhs):
    """Reuse a sparse factorization across blocks of dense right-hand sides."""
    if rhs.shape[1] <= 128:
        return sparse.linalg.spsolve(system, rhs).reshape(rhs.shape)
    factor = sparse.linalg.splu(system.tocsc())
    result = np.empty_like(rhs)
    for cols in _slices(rhs.shape[1], 128):
        result[:, cols] = factor.solve(rhs[:, cols])
    return result


def _tikhonov_components(graph, sites, targets):
    """Map retained and target columns into each component that has both."""
    _, labels = sparse.csgraph.connected_components(graph, directed=False)
    for c in np.unique(labels[sites]):
        dst = np.flatnonzero(labels[targets] == c)
        if not dst.size:
            continue
        nodes = np.flatnonzero(labels == c)
        src = np.flatnonzero(labels[sites] == c)
        yield (graph[nodes][:, nodes], src, np.searchsorted(nodes, sites[src]),
               dst, np.searchsorted(nodes, targets[dst]))


def _mask_groups(mask):
    packed = np.packbits(mask, axis=1)
    _, groups, counts = np.unique(packed, axis=0, return_inverse=True, return_counts=True)
    return np.split(np.argsort(groups.ravel()), counts.cumsum()[:-1])


def _prune_tikhonov(graph, cutoff):
    """Keep the surviving normalized weights, or rebuild combinatorial degrees."""
    edges = graph.tocoo()
    drop = (edges.row != edges.col) & (np.abs(edges.data) < cutoff)
    if not drop.any():
        return graph
    adj = -graph.copy()
    adj.data[drop] = 0.
    adj.setdiag(0.)
    adj.eliminate_zeros()
    diag = graph.diagonal()
    if np.allclose(diag[diag > 0], 1., rtol=0., atol=1e-12):
        degree = (adj.getnnz(axis=1) > 0).astype(float)
    else:
        degree = np.asarray(adj.sum(axis=1)).ravel()
    return sparse.diags(degree, format="csr") - adj


def _tikhonov_gain(graph, reg, anchors, keep, *, dense=False):
    """Check full inverse columns in blocks, retaining only the requested rows."""
    diagonal = np.zeros(graph.shape[0])
    diagonal[anchors] = 1.
    system = reg * graph + sparse.diags(diagonal, format="csr")
    if dense:
        a = system.toarray()
        sym = .5 * (a + a.T)
    else:
        # Order by the symmetric Laplacian sparsity pattern.
        factor = sparse.linalg.splu(system.tocsc(), permc_spec="MMD_AT_PLUS_A")
        pivots = np.abs(factor.U.diagonal())
        if pivots.min() <= 1e-12 * pivots.max():
            raise np.linalg.LinAlgError("Ill-conditioned Tikhonov factor")
    gain = np.empty((len(anchors), len(keep)))
    errors = np.empty(len(anchors))
    # A dense fallback already stores the full system. Use a single SVD.
    for block in _slices(len(anchors), len(anchors) if dense else 128):
        sensors = anchors[block]
        probes = np.zeros((len(diagonal), len(sensors)))
        probes[sensors, np.arange(len(sensors))] = 1.
        if dense:
            solved = np.linalg.lstsq(sym, probes, rcond=1e-12)[0]
        else:
            solved = factor.solve(probes)
        if not np.isfinite(solved).all() or solved.min() < -1e-6 or solved.max() > 1e4:
            raise np.linalg.LinAlgError("Invalid Tikhonov gain")
        errors[block] = np.linalg.norm(system @ solved - probes, axis=0)
        # Each probe has unit norm.
        if not np.all(errors[block] <= 2e-6):
            raise np.linalg.LinAlgError("Excessive Tikhonov residual")
        gain[block] = solved[keep].T
    return gain, errors


def _bounded_tikhonov(values, observed):
    # Signed standardized readings are allowed. For one-sided readings the
    # nonnegative gain must also preserve their sign up to solver tolerance.
    slack = 1e-6 * np.abs(observed).sum(axis=1)
    low = 1e4 * np.minimum(0., observed.min(axis=1)) - slack
    high = 1e4 * np.maximum(0., observed.max(axis=1)) + slack
    return np.isfinite(values).all(1) & (values.min(1) >= low) & (values.max(1) <= high)


def _tikhonov_per_mask_direct(graph, reg, sites, z, mask, targets):
    """Factor only the observed anchors of each distinct component-local mask."""
    graph = _prune_tikhonov(graph, 1e-14 / reg)
    result = np.zeros((len(z), len(targets)))
    for sub, src, local, dst, wanted in _tikhonov_components(graph, sites, targets):
        valid = mask[:, src]
        for rows in _mask_groups(valid):
            seen = valid[rows[0]]
            if not seen.any():
                continue
            obs = local[seen]
            values = z[np.ix_(rows, src[seen])]
            for dense in (False, True):
                try:
                    gain, errors = _tikhonov_gain(sub, reg, obs, wanted, dense=dense)
                except (RuntimeError, np.linalg.LinAlgError):
                    continue
                pred = np.einsum("ij,jk->ik", values, gain)
                residual = np.abs(values) @ errors
                ok = _bounded_tikhonov(pred, values)
                ok &= residual <= 1e-6 * (1. + np.linalg.norm(values, axis=1))
                result[np.ix_(rows[ok], dst)] = pred[ok]
                if ok.all():
                    break
                rows, values = rows[~ok], values[~ok]
            else:
                # Both solves failed. Split only this component and re-evaluate
                # its anchors, leaving newly unobserved islands at zero.
                clean = _prune_tikhonov(sub, 1e-10 / max(reg, 1e-12))
                if clean is sub:
                    raise np.linalg.LinAlgError("No stable Tikhonov solution after pruning")
                result[np.ix_(rows, dst)] = _tikhonov_per_mask_direct(
                    clean, reg, obs, values, np.ones_like(values, bool), wanted)
    return result


def _tikhonov_schur(graph, reg, sites, z, mask, targets):
    """Use a fixed retained-site factor, independent of which rows are present."""
    missing = np.flatnonzero(~mask.all(0))
    try:
        gain, errors = _tikhonov_gain(graph, reg, sites, np.r_[targets, sites[missing]])
    except (RuntimeError, np.linalg.LinAlgError):
        return _tikhonov_per_mask_direct(graph, reg, sites, z, mask, targets)
    observed = np.where(mask, z, 0.)
    x = observed.copy()
    retry = np.zeros(len(x), bool)
    if missing.size:
        precision = -gain[:, len(targets):]
        precision[missing, np.arange(len(missing))] += 1.
        rhs = x @ precision
        for rows in _mask_groups(mask):
            seen = mask[rows[0]]
            if seen.all() or not seen.any():
                continue
            absent = np.flatnonzero(~seen[missing])
            cols = missing[absent]
            block = precision[np.ix_(cols, absent)]
            sym = .5 * (block + block.T)
            try:
                eig = np.linalg.eigvalsh(sym)
                if eig[0] <= 1e-8 * max(1., eig[-1]):
                    retry[rows] = True
                    continue
                x[np.ix_(rows, cols)] = np.linalg.solve(sym, -rhs[np.ix_(rows, absent)].T).T
            except np.linalg.LinAlgError:
                retry[rows] = True
    retry |= ~_bounded_tikhonov(x, observed)
    x[retry] = 0.
    pred = x @ gain[:, :len(targets)]
    # For each row, bound the full-system residual by the weighted probe
    # errors plus the mismatch at removed anchors. No full n x sites gain.
    residual = np.abs(x) @ errors
    if missing.size:
        residual += np.linalg.norm(np.where(mask[:, missing], 0., x @ precision), axis=1)
    retry |= ~(residual <= 1e-6 * (1. + np.linalg.norm(observed, axis=1)))
    retry |= ~_bounded_tikhonov(pred, observed)
    if retry.any():
        pred[retry] = _tikhonov_per_mask_direct(graph, reg, sites, z[retry], mask[retry], targets)
    return pred


def _tikhonov(L, reg, sites, z, mask, targets):
    """Solve (reg L + diag(observed)) x = z_observed on anchored components."""
    result = np.zeros((len(z), len(targets)))
    if reg == 0:
        _, dst, src = np.intersect1d(targets, sites, return_indices=True)
        result[:, dst] = np.where(mask[:, src], z[:, src], 0.)
        return result
    graph = sparse.csr_matrix(L, dtype=float, copy=True)
    graph.eliminate_zeros()
    for sub, src, local, dst, wanted in _tikhonov_components(graph, sites, targets):
        valid = mask[:, src]
        if not valid.any():
            continue
        edges = sub.tocoo()
        weak = (edges.row != edges.col) & (np.abs(edges.data) < 1e-8 / max(reg, 1e-12))
        args = sub, reg, local, z[:, src], valid, wanted
        solve = _tikhonov_per_mask_direct if weak.any() else _tikhonov_schur
        result[:, dst] = solve(*args)
    return result


def _blocked_ridge(parts, filled, mu, scale, alpha, device):
    """Exact FP64 primal/dual ridge, with one solve for outputs and current-site precision.

    The parts are time-aligned views, one per lag including zero. Keep the
    smaller Gram matrix on device, never the full lagged training design.
    For the dual solve, the factor 1/alpha in the Woodbury precision cancels
    in the missing-feature Schur system, as in decoders._ridge_predict.
    """
    t, b = parts[0].shape
    n, p = len(mu), len(parts) * b
    dual = t < p
    d = min(t, p)
    options = dict(dtype=torch.float64, device=device)
    gram = torch.zeros((d, d), **options).T
    rhs = torch.zeros((n + b, d), **options).T
    if dual:
        for part in parts:
            for cols in _slices(b, 512):
                x = torch.as_tensor(part[:, cols], **options)
                gram.addmm_(x, x.T)
        for rows in _slices(t, 512):
            rhs[rows, :n] = torch.as_tensor((filled[rows] - mu) / scale, **options)
            rhs[rows, n:] = -torch.as_tensor(parts[0][rows], **options)
        rhs.div_(t)
    else:
        for rows in _slices(t, 512):
            x = torch.as_tensor(np.column_stack([part[rows] for part in parts]), **options)
            y = torch.as_tensor((filled[rows] - mu) / scale, **options)
            gram.addmm_(x.T, x)
            rhs[:, :n].addmm_(x.T, y)
        rhs[:, :n].div_(t)
        rhs[:b, n:].diagonal().fill_(1.)
    gram.div_(t).diagonal().add_(alpha)
    # Column-major storage allows the Gram allocation to hold its own factor.
    torch.linalg.cholesky(gram, upper=True, out=gram)
    for cols in _slices(n + b, 512):
        block = rhs[:, cols]
        tmp = torch.linalg.solve_triangular(gram.T, block, upper=False)
        torch.linalg.solve_triangular(gram, tmp, upper=True, out=block)
    if not dual:
        return rhs.cpu().numpy()
    # Map dual coefficients to the primal once, in retained-site blocks.
    result = np.empty((p, n + b))
    for i, part in enumerate(parts):
        for cols in _slices(b, 512):
            x = torch.as_tensor(part[:, cols], **options)
            result[i*b + cols.start:i*b + cols.stop] = (x.T @ rhs).cpu().numpy()
    result[np.arange(b), n + np.arange(b)] += 1.
    return result


def _jacobi_cg(matvec, rhs, diagonal, rtol=1e-8):
    """Solve independent columns together, stopping on each relative residual."""
    x = torch.zeros_like(rhs)
    residual = rhs.clone()
    threshold = torch.linalg.vector_norm(rhs, dim=0) * rtol
    active = threshold > 0
    direction = residual / diagonal[:, None]
    rz = (residual * direction).sum(0)
    for _ in range(10 * len(rhs)):
        if not active.any():
            return x
        image = matvec(direction)
        step = torch.where(active, rz / (direction * image).sum(0), 0.)
        x.addcmul_(direction, step)
        residual.addcmul_(image, step, value=-1.)
        active &= ~(torch.linalg.vector_norm(residual, dim=0) <= threshold)
        z = residual / diagonal[:, None]
        next_rz = (residual * z).sum(0)
        direction.mul_(torch.where(active, next_rz / rz, 0.)).add_(z)
        rz = next_rz
    raise np.linalg.LinAlgError("D3 conjugate gradient failed to converge")


def _cg_ridge(observed, lags, target, mu, scale, alpha, device):
    """Solve for the ridge gain and current-site precision without a Gram matrix."""
    t, n = target.shape
    k, b = len(observed) - t, observed.shape[1]
    p = (1 + len(lags)) * b
    options = dict(dtype=torch.float64, device=device)
    # Phi = X / sqrt(t) matches the frozen moment normalization. Every lag
    # shares the same retained-series storage, also on CUDA.
    series = torch.as_tensor(observed, **options).div_(np.sqrt(t))
    parts = [series[k-lag:k-lag+t] for lag in (0, *lags)]
    diagonal = torch.cat([torch.linalg.vector_norm(x, dim=0).square() for x in parts]) + alpha

    def transpose(y):
        return torch.cat([x.T @ y for x in parts])

    def matvec(v):
        projected = parts[0] @ v[:b]
        for i, x in enumerate(parts[1:], 1):
            projected.addmm_(x, v[i*b:(i+1)*b])
        return transpose(projected).add_(v, alpha=alpha)

    result = np.empty((p, n + b))
    for cols in _slices(n, 128):
        y = torch.as_tensor((target[:, cols] - mu[cols]) / scale[cols], **options)
        rhs = transpose(y.div_(np.sqrt(t)))
        result[:, cols] = _jacobi_cg(matvec, rhs, diagonal).cpu().numpy()
    for cols in _slices(b, 128):
        rhs = torch.zeros((p, cols.stop - cols.start), **options)
        rhs[cols].diagonal().fill_(1.)
        result[:, n+cols.start:n+cols.stop] = _jacobi_cg(matvec, rhs, diagonal).cpu().numpy()
    return result


def _target_gain(gain, L, gamma, targets):
    """Apply target-space smoothing before selecting columns, by linearity."""
    if not gamma:
        return gain if targets is None else gain[:, targets]
    if not sparse.issparse(L):
        out = linear._smooth(gain, linear._smoother(L, gamma))
        return out if targets is None else out[:, targets]
    n = L.shape[0]
    system = sparse.eye(n, format="csr") + gamma * L
    if targets is None:
        return _sparse_solve(system, gain.T).T
    # W (I + gamma L)^-1 E_H includes contributions from every output node.
    probes = np.zeros((n, len(targets)))
    probes[targets, np.arange(len(targets))] = 1.
    return gain @ _sparse_solve(system, probes)


class ScalableDecoder:
    """Decoder's retained-only observation interface with optional target columns."""

    def __init__(self, name, filled_train, mu, scale, cov_std, L, nonnegative, param=None,
                 input_supported=None, *, device="cpu", targets=None, solver="auto"):
        self.name = {"D1_graph_reg_lmmse": "D1", "D2_tikhonov": "D2",
                     linear.D3_INST: "D3_inst", linear.D3_LAG: "D3_lag",
                     linear.D3_GRAPH: "D3_graph", "D3": "D3_graph"}.get(name, name)
        if self.name not in ("D1", "D2", "D3_inst", "D3_lag", "D3_graph"):
            raise ValueError(f"Unknown decoder {name}")
        self.filled, self.mu, self.scale = filled_train, mu, scale
        self.cov, self.L, self.nonnegative = cov_std, L, nonnegative
        self.input_supported, self.device = input_supported, device
        self.targets = None if targets is None else np.asarray(targets, int)
        self.param = param
        self.ridge_fit = None
        if self.name.startswith("D3"):
            if solver not in ("auto", "cg"):
                raise ValueError(f"Unknown D3 solver {solver}")
            self.solver = solver
            self.lags = () if self.name == "D3_inst" else linear.LAGS
            self.param = {"alpha_rel": .05, "gamma": 0., **(param or {})}
            if self.name != "D3_graph":
                self.param["gamma"] = 0.

    def fit_ridge(self, S):
        """Cache one fitted prefix. Lag and graph heads with equal alpha share this state."""
        sites = np.asarray(S, int)
        if self.ridge_fit is not None and np.array_equal(self.ridge_fit[0], sites):
            return self.ridge_fit
        self.ridge_fit = None
        k = max(self.lags, default=0)
        observed = (self.filled[:, sites] - self.mu[sites]) / self.scale[sites]
        parts = [observed[k:]] + [observed[k-lag:-lag] for lag in self.lags]
        target = self.filled[k:]
        alpha = self.param["alpha_rel"]
        p = len(parts) * len(sites)
        if self.solver == "cg" or min(len(target), p) > CG_LIMIT:
            coefficients = _cg_ridge(observed, self.lags, target, self.mu, self.scale,
                                     alpha, self.device)
            fit = (None, coefficients, None)
        elif p <= DIRECT_LIMIT:
            design = np.column_stack(parts) if self.lags else parts[0]
            moments = linear._ridge_moments(design, (target - self.mu) / self.scale)
            fit = linear._ridge_fit(*moments, alpha)
        else:
            coefficients = _blocked_ridge(parts, target, self.mu, self.scale, alpha, self.device)
            fit = (None, coefficients, None)
        self.ridge_fit = (sites.copy(), *fit)
        return self.ridge_fit

    def _ridge_predict(self, sites, z, mask):
        _, factor, coefficients, design = self.fit_ridge(sites)
        n, b = len(self.mu), len(sites)
        gain = _target_gain(coefficients[:, :n], self.L, self.param["gamma"], self.targets)
        missing = np.flatnonzero(~mask.all(0))
        if factor is None and missing.size:
            precision = coefficients[:, n + missing]
        seed = None
        if self.lags:
            k = max(self.lags)
            seed = (self.filled[-k:, sites] - self.mu[sites]) / self.scale[sites]
        out = np.empty((len(z), gain.shape[1]))
        for rows in _slices(len(z), 512):
            valid = mask[rows]
            features = linear._ridge_features(seed, z[rows], valid, self.lags)
            if self.lags and rows.stop < len(z):
                # Lag one contains the carried-forward signal up to the previous
                # time. Append this block's final live reading for the next seed.
                previous = features[:, b:2*b]
                last = np.where(valid[-1], z[rows.stop - 1], previous[-1])
                seed = np.vstack((previous[1-k:], last))
            if factor is None:
                if missing.size:
                    linear._complete(features, valid, missing, precision)
                out[rows] = features @ gain
            else:
                out[rows] = linear._ridge_predict(factor, gain, design, features, valid)
        return out

    def predict(self, S, Y_observed, mask_observed, preserve_measured=True):
        sites = np.asarray(S, int)
        measured = np.asarray(mask_observed, bool)
        if Y_observed.shape != (len(measured), len(sites)) or measured.shape != Y_observed.shape:
            raise ValueError("Expected only retained observations and masks in S order")
        mask = measured if self.input_supported is None else measured & self.input_supported[sites]
        z = np.zeros_like(Y_observed, dtype=float)
        np.subtract(Y_observed, self.mu[sites], out=z, where=mask)
        z /= self.scale[sites]
        targets = np.arange(len(self.mu)) if self.targets is None else self.targets
        if self.name == "D1":
            out = linear.conditional_predict(self.cov, sites, z, mask, targets=self.targets)
        elif self.name == "D2":
            out = _tikhonov(self.L, self.param, sites, z, mask, targets)
        else:
            out = self._ridge_predict(sites, z, mask)
        linear._physical(out, self.mu[targets], self.scale[targets], self.nonnegative)
        if preserve_measured:
            _, dest, src = np.intersect1d(targets, sites, return_indices=True)
            out[:, dest] = np.where(measured[:, src], Y_observed[:, src], out[:, dest])
        return out
