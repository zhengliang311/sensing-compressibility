"""Training-only decoders with an observation interface restricted to retained sites."""

import numpy as np
from scipy.linalg import cho_factor, cho_solve
from scipy.linalg.lapack import dposv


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


def conditional_predict(cov, S, z, mask):
    """Conditional mean of all centered nodes given the selected columns alone."""
    live = mask.any(axis=0)
    if not live.all():
        S, z, mask = np.asarray(S)[live], z[:, live], mask[:, live]
    if len(S) == 0:
        return np.zeros((len(z), len(cov)))
    rows = cov[S, :]
    factor = cho_factor(rows[:, S], check_finite=False, overwrite_a=True)
    gain = cho_solve(factor, rows, check_finite=False)
    return _predict_regression(factor, gain, z if mask.all() else np.where(mask, z, 0.0), mask)


LAGS = (1, 2, 4)


def _ridge_moments(train, S):
    """Average over the training rows for which every lag exists."""
    observed = train[:, S]
    design = np.column_stack([observed[4:]] + [observed[4 - lag : -lag] for lag in LAGS])
    t_fit = len(design)
    gram = (design.T @ design) / t_fit
    cross = (design.T @ train[4:]) / t_fit
    return gram, cross


def _ridge_fit(gram, cross, alpha_rel):
    regularized = gram.copy(order="F")
    regularized.flat[:: len(gram) + 1] += alpha_rel
    factor = cho_factor(regularized, check_finite=False, overwrite_a=True)
    gain = cho_solve(factor, cross, check_finite=False)
    return factor, gain


def _ridge_features(seed, z, mask):
    # Only the retained site's own past can supply its lagged features.
    history = np.vstack([seed, z])
    indices = np.where(mask, np.arange(4, len(history))[:, None], 3)
    history[4:] = np.take_along_axis(history, np.maximum.accumulate(indices, axis=0), axis=0)
    return np.column_stack(
        [np.where(mask, z, 0.0)] + [history[4 - lag : -lag] for lag in LAGS]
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

    def __init__(self, name, filled_train, mu, scale, cov_std, L, nonnegative, param=None):
        self.name, self.param = name, param
        self.mu, self.scale = mu, scale
        self.nonnegative = nonnegative
        self.cov, self.L = cov_std, L
        if name in ("D0", "D0_raw"):
            from .placement import ledoit_wolf

            train = np.log1p(filled_train) if name == "D0" else filled_train
            self.mu = train.mean(axis=0)
            _, self.cov = ledoit_wolf(train - self.mu)
        elif name == "D3":
            self.train = (filled_train - mu) / scale
            self.smoother = _smoother(L, param["gamma"])
            self.ridge_fits = {}

    def fit_ridge(self, S):
        """Fit each retained-site prefix once, before opening validation."""
        self.ridge_fits[tuple(S)] = _ridge_fit(*_ridge_moments(self.train, S), self.param["alpha_rel"])

    def to_physical(self, out):
        return _physical(out, self.mu, self.scale, self.nonnegative)

    def predict(self, S, Y_observed, mask_observed):
        S = np.asarray(S, dtype=int)
        mask = np.asarray(mask_observed, dtype=bool)
        if Y_observed.shape != (len(mask), len(S)) or mask.shape != Y_observed.shape:
            raise ValueError("Expected only retained observations and masks in S order")
        if self.name in ("D0", "D0_raw"):
            y = np.where(mask, Y_observed, 0.0)
            z = (np.log1p(y) if self.name == "D0" else y) - self.mu[S]
            out = conditional_predict(self.cov, S, z, mask) + self.mu
            return np.expm1(out) if self.name == "D0" else out

        z = np.subtract(Y_observed, self.mu[S], dtype=float)
        z /= self.scale[S]
        if self.name == "D1":
            out = conditional_predict(self.cov, S, z, mask)
        elif self.name == "D2":
            out = self._tikhonov(S, z, mask)
        elif self.name == "D3":
            if tuple(S) not in self.ridge_fits:
                self.fit_ridge(S)
            features = _ridge_features(self.train[-4:, S], z, mask)
            pred = _predict_regression(*self.ridge_fits[tuple(S)], features, mask)
            out = _smooth(pred, self.smoother)
        else:
            raise ValueError(f"Unknown decoder {self.name}")
        return self.to_physical(out)

    def _tikhonov(self, S, z, mask):
        if not mask.any():
            return np.zeros((len(z), len(self.L)))
        system = self.param * self.L
        system[S, S] += 1.0
        probes = np.zeros((len(self.L), len(S)))
        probes[S, np.arange(len(S))] = 1.0
        gain = cho_solve(cho_factor(system, check_finite=False), probes, check_finite=False).T
        x = np.where(mask, z, 0.0)
        if not mask.all():
            # Missing pseudo-observations must equal their reconstructed values.
            cols = np.flatnonzero(~mask.all(axis=0))
            precision = -gain[:, S[cols]]
            precision[cols, np.arange(len(cols))] += 1.0
            _complete(x, mask, cols, precision)
        return x @ gain


def tune_decoders(filled_fit, mu, scale, cov_std, L, nonnegative, Y_hold, mask_hold, candidate_idx):
    """Pool physical squared errors on observed unretained cells of the inner holdout."""
    order = np.random.default_rng(20261222).permutation(candidate_idx)
    args = filled_fit, mu, scale, cov_std, L, nonnegative
    d2 = {a: Decoder("D2", *args, a) for a in (1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1)}
    smoothers = {g: _smoother(L, g) for g in (0., .02, .1)}
    train = (filled_fit - mu) / scale
    alphas = (.01, .05, .25, 1., 4.)
    tikhonov = dict.fromkeys(d2, 0.)
    ridge = {(a, g): 0. for a in alphas for g in smoothers}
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
        moments = _ridge_moments(train, S)
        features = _ridge_features(train[-4:, S], (y - mu[S]) / scale[S], mask)
        for a in alphas:
            # Missing-feature completion depends on alpha, so preserve the zeros.
            pred = _predict_regression(*_ridge_fit(*moments, a), features.copy(), mask)
            for g, factor in smoothers.items():
                smoothed = _smooth(pred, factor) if g else pred.copy()
                ridge[a, g] += sse(_physical(smoothed, mu, scale, nonnegative))
    scores = {
        "D2": [dict(param=a, mse=e / count) for a, e in tikhonov.items()],
        "D3": [dict(param=dict(alpha_rel=a, gamma=g), mse=e / count) for (a, g), e in ridge.items()],
    }
    params = {name: min(rows, key=lambda r: r["mse"])["param"] for name, rows in scores.items()}
    return params, scores
