"""Q3. Predict D1 service before deployment from training covariance and uptime."""
import numpy as np
from scipy.linalg import cholesky, solve_triangular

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
    counts = live.cumsum()[np.asarray(budgets)-1]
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
    area = np.trapezoid(np.abs(delta) / train_rms, x=q)
    return dict(integrated_abs_nrmse=float(area), mae=float(np.abs(delta).mean()),
                rmse=float(np.sqrt(np.mean(delta**2))),
                worst_underestimate=float(max(0., -delta.min())))
