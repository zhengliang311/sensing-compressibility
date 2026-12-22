"""Q3. Predict D1 service before deployment from training covariance and uptime."""
import numpy as np
from scipy.linalg import cholesky, solve_triangular

# NumPy 1.26 has only trapz, while 2.4 removed it. Resolve the fallback lazily.
_trapezoid = getattr(np, "trapezoid", None) or np.trapz

VIEWS = ("sentinel", "full_network", "unretained")
PRIORS = ("multilayer_graph_prior", "cov_only_prior", "naive_scale_baseline")


def posterior_variances(cov, scale, uptime, order, budgets):
    """Physical variances for nested prefixes via one triangular factorization.

    Zero-uptime sites provide no information. For every other site inflate
    measurement variance by missing/available times its marginal variance.
    """
    S = order[:max(budgets)]
    live = uptime[S] > 0
    S = S[live]
    gram = cov[np.ix_(S, S)]
    gram.flat[::len(S)+1] /= uptime[S]
    factor = cholesky(gram, lower=True, check_finite=False)
    whitened = solve_triangular(factor, cov[S], lower=True, check_finite=False)
    counts = np.r_[0, live.cumsum()][np.asarray(budgets)]
    residual = cov.diagonal().copy()
    rows = []
    start = 0
    for end in counts:
        z = whitened[start:end]
        residual -= np.einsum("ij,ij->j", z, z)
        rows.append(np.maximum(0., residual) * scale**2)
        start = end
    return np.array(rows)


def drift_factors(deployed, lw_decoder, mask_fit, Y_hold, mask_hold, candidates, sentinel, budgets):
    """Compare two variance models against the same inner D1 reconstruction.

    Each denominator counts exactly the observed sentinel cells in the numerator.
    LW's own reconstruction is a separate diagnostic, not the deployment target.
    """
    order = np.random.default_rng(20261225).permutation(candidates)
    truth, valid = Y_hold[:, sentinel], mask_hold[:, sentinel]
    uptime = mask_fit.mean(0)

    def totals(decoder):
        var = posterior_variances(decoder.cov, decoder.scale, uptime, order, budgets)
        theory = var[:, sentinel].sum(0) @ valid.sum(0)
        actual = 0.
        for b in budgets:
            S = order[:b]
            pred = decoder.predict(S, Y_hold[:, S], mask_hold[:, S])
            err = (pred[:, sentinel] - truth)[valid]
            actual += err @ err
        return actual, theory

    actual, theory_graph = totals(deployed)
    actual_lw, theory_lw = totals(lw_decoder)
    return dict(kappa_graph=float(np.sqrt(actual / theory_graph)),
                kappa_lw=float(np.sqrt(actual / theory_lw)),
                kappa_lw_self=float(np.sqrt(actual_lw / theory_lw)))


def forecast(cov, scale, mask_train, rankings, sentinel, budgets, kappa_graph, kappa_lw):
    """Predict observed-cell RMSE using training uptime, pooling random MSE."""
    uptime = mask_train.mean(axis=0)
    all_nodes = np.arange(len(scale))
    results = {}
    for name, orders in rankings.items():
        # Per-node posterior variance is retained through all view reductions.
        mse = np.zeros((len(budgets), len(VIEWS), len(PRIORS)))
        for order in orders:
            graph = posterior_variances(cov.std, scale, uptime, order, budgets)
            pure = graph if cov.std is cov.lw else posterior_variances(
                cov.lw, scale, uptime, order, budgets)
            for j, b in enumerate(budgets):
                var = np.column_stack((kappa_graph**2 * graph[j], kappa_lw**2 * pure[j],
                                       (1 - b / len(scale)) * scale**2))
                unretained = np.ones(len(scale), dtype=bool)
                unretained[order[:b]] = False
                for i, v in enumerate((sentinel, all_nodes, unretained)):
                    mse[j, i] += uptime[v] @ var[v] / uptime[v].sum()
        for j, b in enumerate(budgets):
            for i, view in enumerate(VIEWS):
                results[name, b, view] = np.sqrt(mse[j, i] / len(orders))
    return results


def curve_errors(q, predicted, actual, train_rms):
    """Integrate |error|/training RMS over achieved retention fractions."""
    delta = np.asarray(predicted) - actual
    area = _trapezoid(np.abs(delta) / train_rms, x=q)
    return dict(integrated_abs_nrmse=float(area), mae=float(np.abs(delta).mean()),
                rmse=float(np.sqrt(np.mean(delta**2))),
                worst_underestimate=float(max(0., -delta.min())))


def mismatched_risk(A_rec, M_eval, scale, S, target_weights, mask_weights=None):
    """Unnormalised physical trace for a fixed live sensor set.

    target_weights and optional target-availability weights are diagonal
    vectors. M_eval is a standardized second moment, including any drift.
    Only rows contributing to the trace need to be solved.
    """
    from scipy.linalg import cho_solve

    q = np.asarray(target_weights) * np.square(scale)
    if mask_weights is not None:
        q *= mask_weights
    H = np.flatnonzero(q)
    S = np.asarray(S, dtype=int)
    variance = M_eval.diagonal()[H].copy()
    if len(S) and len(H):
        factor = cholesky(A_rec[np.ix_(S, S)], lower=True, check_finite=False)
        gain = cho_solve((factor, True), A_rec[np.ix_(S, H)], check_finite=False).T
        cross = M_eval[np.ix_(H, S)]
        if A_rec is M_eval:
            variance -= np.einsum("ij,ij->i", gain, cross)
        else:
            variance += np.einsum("ij,ij->i", gain, gain @ M_eval[np.ix_(S, S)] - 2 * cross)
    return float(q[H] @ variance)


GRAPH = "graph_posterior"
LW = "lw_posterior"
MISMATCH = "mismatched_graph_under_lw"
MASKED = "mask_averaged_mismatched_risk"
REPLAY = "oof_historical_d1_replay"
SCALE = "scale_baseline"


def risk_curves(cov, scale, train_mask, order, sentinel, budgets, draws):
    """Sentinel RMSE. Isolate gain mismatch first, then vary real live sets.

    The two posterior controls use uptime inflation. The full-availability
    mismatch diagnostic has no inflation. The mask mixture uses the joint
    empirical input and target masks, pooling expected SSE and cell counts.
    """
    u = train_mask.mean(0)
    weights = np.zeros_like(u)
    weights[sentinel] = 1
    total = weights @ u
    observed = train_mask[draws]
    counts = observed[:, sentinel].sum()
    survey = order[:max(budgets)]
    groups, labels = np.unique(observed[:, survey], axis=0, return_inverse=True)
    target_counts = np.zeros((len(groups), len(scale)))
    np.add.at(target_counts, labels.reshape(-1), observed)
    graph = posterior_variances(cov.std, scale, u, order, budgets)
    lw = graph if cov.std is cov.lw else posterior_variances(cov.lw, scale, u, order, budgets)
    full, masked = [], []
    for b in budgets:
        S = order[:b]
        full.append(mismatched_risk(cov.std, cov.lw, scale, S, weights, u) / total)
        sse = sum(mismatched_risk(cov.std, cov.lw, scale, S[live[:b]], weights, valid)
                  for live, valid in zip(groups, target_counts, strict=True))
        masked.append(sse / counts)
    return {GRAPH: np.sqrt(graph @ (weights * u) / total),
            LW: np.sqrt(lw @ (weights * u) / total),
            MISMATCH: np.sqrt(full), MASKED: np.sqrt(masked),
            SCALE: np.sqrt((1 - np.asarray(budgets) / len(u)) * ((weights * u) @ scale**2) / total)}


def curve_mean(q, values):
    """Integrate over distinct achieved sizes, counting a capped endpoint once."""
    q, values = np.asarray(q), np.asarray(values)
    distinct = np.r_[True, np.diff(q) != 0]
    q, values = q[distinct], values[distinct]
    if len(q) == 1:
        return float(values[0]), float(values[0])
    return float(_trapezoid(values, x=q) / (q[-1] - q[0])), float(values.mean())


def first_feasible(budgets, curve, epsilon):
    """One installation decision. No interpolation or monotonicity assumption."""
    return next((int(b) for b, value in zip(budgets, curve, strict=True)
                 if value <= epsilon), None)
