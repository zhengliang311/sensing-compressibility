"""Training-only decoders with an observation interface restricted to retained sites."""

import numpy as np
from scipy.linalg import cho_factor, cho_solve
from scipy.linalg.lapack import dposv
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components


def _complete(features, mask, cols, precision):
    """Solve each observed submodel exactly via small Schur complements.

    For missing current columns M, set x_M so (x @ precision)_M = 0.
    Then x @ gain is exactly the fit with those input columns omitted. Lag
    features remain in every model. Inputs outside the mask start at zero.
    """
    partial = np.flatnonzero(~mask.all(axis=1))
    if mask.shape[1] == features.shape[1]:
        # With no current observations and no lags the centered fit is zero.
        partial = partial[mask[partial].any(axis=1)]
    if not len(partial):
        return features
    absent = ~mask[np.ix_(partial, cols)]
    # Dense masks with many incomplete rows need no extra copy of the design.
    if len(partial) > len(mask) // 2:
        rhs = features @ precision
        row_map = partial
    else:
        rhs = features[partial] @ precision
        row_map = np.arange(len(partial))
    packed = np.packbits(absent, axis=1)
    keys = packed.view(np.dtype((np.void, packed.shape[1]))).ravel()
    _, groups, counts = np.unique(keys, return_inverse=True, return_counts=True)
    for rows in np.split(np.argsort(groups), counts.cumsum()[:-1]):
        missing = np.flatnonzero(absent[rows[0]])
        m = cols[missing]
        block = precision[m[:, None], missing]
        _, x, info = dposv(block, -rhs[row_map[rows, None], missing].T)
        if info:
            raise np.linalg.LinAlgError("Singular missing-feature precision")
        features[partial[rows, None], m] = x.T
    return features


def _predict_regression(factor, gain, features, mask):
    if not mask.all():
        cols = np.flatnonzero(~mask.all(axis=0))
        basis = np.zeros((len(gain), len(cols)), order="F")
        basis[cols, np.arange(len(cols))] = 1.0
        precision = cho_solve(factor, basis, check_finite=False, overwrite_b=True)
        _complete(features, mask, cols, precision)
    return features @ gain


def conditional_predict(cov, S, z, mask, targets=None):
    """Conditional mean of all centered nodes given the selected columns alone."""
    S = np.asarray(S, dtype=int)
    live = mask.any(axis=0)
    if not live.all():
        S, z, mask = S[live], z[:, live], mask[:, live]
    if len(S) == 0:
        return np.zeros((len(z), len(cov) if targets is None else len(targets)))
    if len(S) >= 96 and mask.mean() < .87:
        # Periodic monitoring (EPA) leaves a large block jointly absent.
        # Partitioning days avoids repeatedly eliminating that whole block.
        sparse = mask.sum(1) < .84 * len(S)
        if sparse.any() and not sparse.all():
            pred = np.empty((len(z), len(cov) if targets is None else len(targets)))
            for group in (sparse, ~sparse):
                pred[group] = conditional_predict(cov, S, z[group], mask[group], targets)
            return pred
    rows = cov[S] if targets is None else cov[np.ix_(S, targets)]
    factor = cho_factor(cov[np.ix_(S, S)], check_finite=False, overwrite_a=True)
    gain = cho_solve(factor, rows, check_finite=False)
    return _predict_regression(factor, gain, z if mask.all() else np.where(mask, z, 0.0), mask)


LAGS = (1, 2, 4)
D3_INST, D3_LAG, D3_GRAPH = "D3_inst_ridge", "D3_lag_only", "D3_causal_st_graph_ridge"


def _ridge_design(train, S, lags):
    """Average over the training rows for which every lag exists."""
    observed = train[:, S]
    if not lags:
        return observed, train
    k = max(lags)
    design = np.column_stack([observed[k:]] + [observed[k - lag : -lag] for lag in lags])
    return design, train[k:]


def _ridge_moments(design, target):
    t_fit = len(design)
    if design.shape[1] > t_fit:
        return design @ design.T / t_fit, target / t_fit, design
    return design.T @ design / t_fit, design.T @ target / t_fit, None


def _ridge_fit(gram, cross, dual_design, alpha_rel):
    regularized = gram.copy(order="F")
    regularized.flat[:: len(gram) + 1] += alpha_rel
    factor = cho_factor(regularized, check_finite=False, overwrite_a=True)
    gain = cho_solve(factor, cross, check_finite=False)
    return factor, gain, dual_design


def _ridge_predict(factor, gain, design, features, mask):
    if design is None:
        return _predict_regression(factor, gain, features, mask)
    # Woodbury: only columns of the inverse corresponding to missing current
    # sensors are needed, and the common 1/alpha cancels in _complete.
    if not mask.all():
        cols = np.flatnonzero(~mask.all(axis=0))
        solved = cho_solve(factor, design[:, cols], check_finite=False)
        precision = design.T @ solved
        precision *= -1 / len(design)
        precision[cols, np.arange(len(cols))] += 1
        _complete(features, mask, cols, precision)
    return (features @ design.T) @ gain


def _ridge_features(seed, z, mask, lags):
    # Only the retained site's own past can supply its lagged features.
    if not lags:
        return np.where(mask, z, 0.)
    k = max(lags)
    history = np.vstack([seed, z])
    indices = np.where(mask, np.arange(k, len(history))[:, None], k - 1)
    history[k:] = np.take_along_axis(history, np.maximum.accumulate(indices, axis=0), axis=0)
    return np.column_stack(
        [np.where(mask, z, 0.0)] + [history[k - lag : -lag] for lag in lags]
    )


def _smoother(L, gamma):
    if not gamma:
        return None
    return cho_factor(np.eye(len(L)) + gamma * L, check_finite=False)


def _smooth(pred, factor):
    return pred if factor is None else cho_solve(factor, pred.T, check_finite=False).T


def _physical(out, mu, scale, nonnegative):
    out *= scale
    out += mu
    if nonnegative:
        np.maximum(out, 0.0, out=out)
    return out


class Decoder:
    """Fit with training data only. predict accepts T × |S| observations and masks."""

    def __init__(self, name, filled_train, mu, scale, cov_std, L, nonnegative, param=None,
                 input_supported: np.ndarray | None = None):
        self.name = {"D1_graph_reg_lmmse": "D1", "D2_tikhonov": "D2"}.get(name, name)
        self.param = param
        self.input_supported = input_supported
        self.mu, self.scale = mu, scale
        self.nonnegative = nonnegative
        self.cov, self.L = cov_std, L
        if name in ("D0", "D0_raw"):
            from .placement import ledoit_wolf

            train = np.log1p(filled_train) if name == "D0" else filled_train
            self.mu = train.mean(axis=0)
            _, self.cov = ledoit_wolf(train - self.mu)
        elif self.name == "D2":
            offdiag = np.asarray(L).copy()
            np.fill_diagonal(offdiag, 0.)
            n_components, labels = connected_components(csr_matrix(offdiag), directed=False)
            self.components = [np.flatnonzero(labels == c) for c in range(n_components)]
            self.labels = labels
        elif name in ("D3", D3_INST, D3_LAG, D3_GRAPH):
            self.lags = () if name == D3_INST else LAGS
            self.param = {"alpha_rel": .05, "gamma": 0., **(param or {})}
            if name in (D3_INST, D3_LAG):
                self.param["gamma"] = 0.
            self.train = (filled_train - mu) / scale
            self.smoother = _smoother(L, self.param["gamma"])
            self.ridge_fits = {}
            self.cache_bytes = 0

    def fit_ridge(self, S):
        """Keep small fits together, or a single large prefix at a time."""
        key = tuple(S)
        if key in self.ridge_fits:
            return
        t = len(self.train) - max(self.lags, default=0)
        d = len(S) * (len(self.lags) + 1)
        size = 8 * (min(t, d) * (min(t, d) + len(self.mu)) + (t*d if d > t else 0))
        if self.cache_bytes + size > 128 * 1024**2:
            self.ridge_fits.clear()
            self.cache_bytes = 0
        moments = _ridge_moments(*_ridge_design(self.train, S, self.lags))
        self.ridge_fits[key] = _ridge_fit(*moments, self.param["alpha_rel"])
        self.cache_bytes += size

    def to_physical(self, out):
        return _physical(out, self.mu, self.scale, self.nonnegative)

    def predict(self, S, Y_observed, mask_observed, preserve_measured: bool = True):
        """Only supported inputs inform estimates. Optionally restore every live reading."""
        S = np.asarray(S, dtype=int)
        measured = np.asarray(mask_observed, dtype=bool)
        if Y_observed.shape != (len(measured), len(S)) or measured.shape != Y_observed.shape:
            raise ValueError("Expected only retained observations and masks in S order")
        mask = measured if self.input_supported is None else measured & self.input_supported[S]
        if self.name in ("D0", "D0_raw"):
            y = np.where(mask, Y_observed, 0.0)
            z = (np.log1p(y) if self.name == "D0" else y) - self.mu[S]
            out = conditional_predict(self.cov, S, z, mask) + self.mu
            out = np.expm1(out) if self.name == "D0" else out
            if self.nonnegative:
                np.maximum(out, 0., out=out)
        else:
            z = np.zeros_like(Y_observed, dtype=float)
            np.subtract(Y_observed, self.mu[S], out=z, where=mask)
            z /= self.scale[S]
            if self.name == "D1":
                out = conditional_predict(self.cov, S, z, mask)
            elif self.name == "D2":
                out = self._tikhonov(S, z, mask)
            elif self.name in ("D3", D3_INST, D3_LAG, D3_GRAPH):
                self.fit_ridge(S)
                seed = self.train[-max(self.lags):, S] if self.lags else None
                features = _ridge_features(seed, z, mask, self.lags)
                pred = _ridge_predict(*self.ridge_fits[tuple(S)], features, mask)
                out = _smooth(pred, self.smoother)
            else:
                raise ValueError(f"Unknown decoder {self.name}")
            out = self.to_physical(out)
        if preserve_measured:
            out[:, S] = np.where(measured, Y_observed, out[:, S])
        return out

    def _tikhonov(self, S, z, mask):
        out = np.zeros((len(z), len(self.L)))
        live = mask.any(axis=0)
        for c in np.unique(self.labels[S[live]]):
            nodes = self.components[c]
            cols = np.flatnonzero(live & (self.labels[S] == c))
            local = np.searchsorted(nodes, S[cols])
            valid = mask[:, cols]
            system = self.param * self.L[np.ix_(nodes, nodes)]
            system[local, local] += 1.0
            probes = np.zeros((len(nodes), len(cols)))
            probes[local, np.arange(len(cols))] = 1.0
            gain = cho_solve(cho_factor(system, check_finite=False), probes, check_finite=False).T
            x = np.where(valid, z[:, cols], 0.0)
            if not valid.all():
                # _complete excludes all-missing rows from the Schur solve.
                # They keep zero standardized signal for this component.
                missing = np.flatnonzero(~valid.all(axis=0))
                precision = -gain[:, local[missing]]
                precision[missing, np.arange(len(missing))] += 1.0
                _complete(x, valid, missing, precision)
            out[:, nodes] = x @ gain
        return out


def tune_decoders(filled_fit, mu, scale, cov_std, L, nonnegative, Y_hold, mask_hold, candidate_idx,
                  *, ridge_only=False):
    """Pool physical squared errors on observed unretained cells of the inner holdout."""
    order = np.random.default_rng(20261222).permutation(candidate_idx)
    args = filled_fit, mu, scale, cov_std, L, nonnegative
    d2 = {} if ridge_only else {
        a: Decoder("D2", *args, a) for a in (1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1)}
    smoothers = {g: _smoother(L, g) for g in (0., .02, .1)}
    train = (filled_fit - mu) / scale
    alphas = (.01, .05, .25, 1., 4.)
    tikhonov = dict.fromkeys(d2, 0.)
    ridge = {(a, g): 0. for a in alphas for g in smoothers}
    inst = dict.fromkeys(alphas, 0.)
    count = 0
    for q in (0.1, 0.2):
        S = order[: int(np.ceil(q * len(mu)))]
        y, mask = Y_hold[:, S], mask_hold[:, S]
        valid = mask_hold.copy()
        valid[:, S] = False
        count += int(valid.sum())

        def sse(pred):
            error = (pred - Y_hold)[valid]
            return float(error @ error)

        for a, model in d2.items():
            tikhonov[a] += sse(model.predict(S, y, mask))
        # Each ridge fit supplies all three target-space smoothing candidates.
        z = (y - mu[S]) / scale[S]
        if ridge_only:
            moments = _ridge_moments(*_ridge_design(train, S, ()))
            for a in alphas:
                pred = _ridge_predict(*_ridge_fit(*moments, a), _ridge_features(None, z, mask, ()), mask)
                inst[a] += sse(_physical(pred, mu, scale, nonnegative))
        moments = _ridge_moments(*_ridge_design(train, S, LAGS))
        features = _ridge_features(train[-4:, S], z, mask, LAGS)
        for a in alphas:
            # Missing-feature completion depends on alpha, so preserve the zeros.
            pred = _ridge_predict(*_ridge_fit(*moments, a), features.copy(), mask)
            for g, factor in smoothers.items():
                smoothed = _smooth(pred, factor) if g else pred.copy()
                ridge[a, g] += sse(_physical(smoothed, mu, scale, nonnegative))
    scores = {
        "D2": [dict(param=a, mse=e / count) for a, e in tikhonov.items()],
        "D3": [dict(param=dict(alpha_rel=a, gamma=g), mse=e / count) for (a, g), e in ridge.items()],
    }
    if ridge_only:
        scores = {D3_INST: [dict(param=dict(alpha_rel=a, gamma=0.), mse=e/count) for a, e in inst.items()],
                  D3_LAG: [row for row in scores["D3"] if not row["param"]["gamma"]],
                  D3_GRAPH: scores["D3"]}
    params = {name: min(rows, key=lambda r: r["mse"])["param"] for name, rows in scores.items()}
    return params, scores


def tune_ridge(filled_fit, mu, scale, cov_std, L, nonnegative, Y_hold, mask_hold, candidate_idx):
    """Tune instantaneous, lag-only and graph-smoothed ridge on common training folds."""
    return tune_decoders(filled_fit, mu, scale, cov_std, L, nonnegative, Y_hold, mask_hold,
                         candidate_idx, ridge_only=True)
