"""Small independent numerical references for the development-only pilot."""

import builtins
import io
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from scipy import linalg, sparse

from sensingcompress.v2 import data_loading as dl
from sensingcompress.v2 import placement as pl
from sensingcompress.v2 import prior_forecast as pf
from sensingcompress.v2 import representation as rep
from sensingcompress.v2.decoders import Decoder


@pytest.mark.parametrize("scale_id", dl.SPECS)
@pytest.mark.parametrize("loader,files", [(dl.load_training, ("meta.npz", "train.npz")),
                                           (dl.load_validation, ("val.npz",))])
def test_real_split_open_boundary(monkeypatch, scale_id, loader, files):
    """Reject any unexpected path before the corresponding reader can open it."""
    allowed = {dl.SPLITS / scale_id / f for f in files}
    opened = set()

    def guard(reader, attr):
        def checked(path, *args, **kwargs):
            target = Path(path).resolve()
            assert target in allowed, (loader.__name__, target)
            if attr == "open":
                opened.add(target)
            return reader(path, *args, **kwargs)
        return checked

    with monkeypatch.context() as m:
        for obj, attr in [(builtins, "open"), (io, "open"), (Path, "open"), (np, "load")]:
            m.setattr(obj, attr, guard(getattr(obj, attr), attr))
        loader(scale_id)
    assert opened == allowed


@pytest.mark.parametrize("scale_id,n,start,cut,locked,step", [
    (dl.M25, 735, "2024-01-01", "2024-02-12", "2024-03-04", 15),
    (dl.TAMU, 1125, "2016-01-01", "2016-07-01", "2016-10-01", 60),
    (dl.EPA, 689, "2018-01-01", "2022-01-01", "2023-01-01", 1440),
    (dl.PEMS, 673, "2026-04-13", "2026-04-27", "2026-05-04", 5),
])
def test_real_split_contents_and_exclusive_calendar(scale_id, n, start, cut, locked, step):
    folder = dl.SPLITS / scale_id
    forbidden = {"W_corr", "total_load_mw", "test"}
    with np.load(folder / "meta.npz", allow_pickle=False) as meta:
        assert forbidden.isdisjoint(meta.files)
        assert forbidden.isdisjoint(json.loads(meta["metadata_json"].item()))
        assert set(meta.files) == {
            "W_phys_data", "W_phys_indices", "W_phys_indptr", "W_phys_shape", "domain",
            "unit", "nonnegative", "n_test_locked", "metadata_json",
            "site_ids",
            *(f"W_phys_{kind}_{field}" for kind in ("sym", "directed")
              for field in ("data", "indices", "indptr", "shape")),
            "has_coords" if scale_id == dl.TAMU else "coords",
        }
        assert tuple(meta["W_phys_shape"]) == (n, n)
        if scale_id == dl.TAMU:
            assert not meta["has_coords"].item()
        else:
            assert meta["coords"].shape == (n, 2)
    dates = {}
    for key, first, end in [("train", start, cut), ("val", cut, locked)]:
        with np.load(folder / f"{key}.npz", allow_pickle=False) as data:
            assert forbidden.isdisjoint(data.files)
            assert set(data.files) == {f"Y_{key}_raw", f"mask_{key}", f"dates_{key}_ns"}
            dates[key] = data[f"dates_{key}_ns"].view("datetime64[ns]")
            expected = np.arange(np.datetime64(first), np.datetime64(end), np.timedelta64(step, "m"))
            np.testing.assert_array_equal(dates[key], expected)
            y = data[f"Y_{key}_raw"]
            assert y.shape == (len(expected), n)
            np.testing.assert_array_equal(np.isfinite(y), data[f"mask_{key}"])
    assert dates["train"][-1] < dates["val"][0] <= dates["val"][-1] < np.datetime64(locked)


def test_proposition_one_white_noise_floor():
    result = rep.proposition_one()
    assert result["floor"] == .8
    assert .8 <= result["rho_supra"] < .83
    assert 0 <= result["rho_collapsed"] < .1


def test_scale_matched_precision():
    lw = np.array([[1., .997, .4], [.997, 1., .4], [.4, .4, 1.]])
    precision = np.linalg.inv(lw)
    lap = np.eye(3) - np.ones((3, 3)) / 3
    prior = lap + .25 * np.eye(3)
    raw = np.linalg.inv(.95 * precision + .05 * prior * np.trace(precision) / np.trace(prior))
    expected = raw / np.sqrt(np.outer(raw.diagonal(), raw.diagonal()))
    np.testing.assert_allclose(pl._fused(lw, precision, lap, "precision", .05, .25), expected)


def test_fixed_bandwidth_retention_selection():
    rng = np.random.default_rng(17)
    laps = []
    for a in rng.uniform(size=(5, 14, 14)):
        np.fill_diagonal(a, 0.)
        laps.append(rep._laplacian(a + a.T))
    u = np.linalg.eigh(np.mean(laps, axis=0))[1]
    fit = rng.normal(size=(80, 4)) @ u[:, :4].T
    hold = rng.normal(size=(60, 3)) @ rng.normal(size=(3, 14))
    eq = np.full(5, .2)
    k = np.searchsorted(np.sum((fit @ u)**2, 0).cumsum(), .95 * np.sum(fit**2)) + 1
    assert k == 4

    def objective(w):
        basis = np.linalg.eigh(rep.combine(laps, w))[1][:, :k]
        pos = w[w > 0]
        return np.sum((hold @ basis)**2) / np.sum(hold**2) - 1e-4 * (pos @ np.log(pos))

    weights, best = rep.choose_weights(laps, fit, hold)
    single_scores = [objective(w) for w in np.eye(5)]
    assert best == np.argmax(single_scores)
    assert objective(weights) >= max(*single_scores, objective(eq)) - 1e-12


def test_constant_training_block_produces_zero_stability_edges():
    c = 37.123456789
    t = np.arange(500.) - 99
    # Site 0 is anticorrelated with the others outside the missing second block.
    raw = np.column_stack((c - t, c + t, t, t))
    raw[100:200, :2] = np.nan
    filled = dl.causal_fill(raw, np.isfinite(raw), raw[0])
    block = filled[100:200]
    assert np.all(block[:, :2] == c)

    unit = rep._unit_columns(block)
    correlation = rep._adjacency(unit.T @ unit)
    stability = np.eye(4) - rep.layers(filled, np.zeros((4, 4)))[4]
    for adjacency in (correlation, stability):
        assert np.count_nonzero(adjacency[0, :]) == 0
        assert np.count_nonzero(adjacency[:, 0]) == 0
        assert adjacency[2, 3] > 0

    block[-1, 1] += 1e-11  # Nonconstant, but below the scale-relative threshold.
    assert np.count_nonzero(rep._unit_columns(block)[:, :2]) == 0


def test_layers_and_nested_placements():
    rng = np.random.default_rng(3)
    x = rng.normal(size=(1024, 16))
    x[:, 1] = x[:, 0] ** 2
    x[1:, 2] = x[:-1, 0]
    w = sparse.csr_matrix(np.ones((16, 16)) - np.eye(16))
    mu, scale = x[:768].mean(0), x[:768].std(0)
    z = (x - mu) / scale
    laps = rep.layers(z[:768], w)
    assert len(laps) == 5
    for lap in laps:
        np.testing.assert_allclose(lap, lap.T, atol=1e-12)
        np.testing.assert_allclose(lap.diagonal(), 1)
        assert np.linalg.eigvalsh(lap).min() >= -1e-12
    assert laps[2][0, 1] < laps[1][0, 1] - .1  # nonlinear
    assert laps[3][0, 2] < -.5  # one-step delay
    weights, best = rep.choose_weights(laps, z[:768], z[768:])
    assert min(weights) >= 0 and np.isclose(sum(weights), 1)
    fit = rep.fit_representation(x, w, weights, best)
    cumulative = np.cumsum(fit.energy)
    np.testing.assert_allclose(cumulative[-1], 1)
    assert fit.metrics["K_optw"] == np.searchsorted(cumulative, .95) + 1
    candidates, sentinels = pl.sentinels(16)
    np.testing.assert_array_equal(np.sort(np.r_[candidates, sentinels]), np.arange(16))
    params, scores = pl.tune_covariance(
        z[:768], z[768:], np.ones_like(z[768:], bool), scale,
        rep.combine(laps, weights), candidates, mu, False,
    )
    grid = {("lw", 0., 0.)}
    grid.update(("precision", w, b) for w in (.005, .02, .05, .15, .4) for b in (.01, .25))
    grid.update(("covariance", w, b) for w in (.01, .05, .15, .4) for b in (.01, .25))
    assert len(scores) == len(grid)
    assert {(s["fusion"], s["weight"], s["beta"]) for s in scores} == grid
    assert min(scores, key=lambda s: s["mse"]).items() >= params.items()
    cov = pl.fit_covariance((x - x.mean(0)) / x.std(0), fit.L, params)
    orders = pl.orders(fit, cov, x.std(0), w, None, candidates)
    assert len(orders) == 8 and len(orders["random_mean"]) == 20
    for rankings in orders.values():
        assert (np.sort(rankings, axis=1) == candidates).all()


@pytest.mark.parametrize("p_fail", [0., .05, .10, .20, .35])
def test_schur_greedy_matches_direct_posterior_trace(p_fail):
    a = np.random.default_rng(7).normal(size=(10, 13))
    cov = a @ a.T
    noisy = cov + np.diag(cov.diagonal() * p_fail / (1 - p_fail))
    order = pl.a_optimal(cov, np.array([1, 2, 3, 5, 6, 7, 9]), p_fail)

    def posterior(s):
        return cov - cov[:, s] @ np.linalg.solve(noisy[np.ix_(s, s)], cov[s])

    v = order[0]
    assert posterior([v])[v, v] == pytest.approx(p_fail * cov[v, v], abs=1e-12)
    for i in range(len(order)):
        traces = [np.trace(posterior(np.r_[order[:i], j])) for j in order[i:]]
        assert traces[0] == pytest.approx(min(traces))


def test_mi_and_frozen_d_optimal_tail():
    a = np.random.default_rng(8).normal(size=(13, 18))
    cov = a @ a.T
    c = np.arange(1, 12)
    mi = pl.mi_greedy(cov, c)

    def logdet(s):
        return np.linalg.slogdet(cov[np.ix_(s, s)])[1]

    for i in range(len(c)):
        choices = [np.r_[mi[:i], j] for j in mi[i:]]
        scores = [logdet(s) + logdet(np.setdiff1d(c, s)) for s in choices]
        assert scores[0] == pytest.approx(max(scores))
    b = np.linalg.qr(a[:, :5])[0]
    order = pl._legacy_qr(b, c)
    seed = c[linalg.qr(b[c].T, pivoting=True)[2][:5]]
    np.testing.assert_array_equal(order[:5], seed)
    gains = [np.linalg.det(b[s].T @ b[s]) for s in [np.r_[seed, j] for j in order[5:]]]
    assert np.all(np.diff(gains) <= 0)


@pytest.mark.parametrize("name", ["D0", "D1", "D2", "D3"])
def test_decoder_mask_and_future_mutation_invariance(name):
    rng = np.random.default_rng(5)
    train = rng.lognormal(size=(90, 6))
    mu, sd = train.mean(0), train.std(0)
    z = (train - mu) / sd
    cov = z.T @ z / len(z)
    lap = np.eye(6) - np.ones((6, 6)) / 7
    param = dict(alpha_rel=.3, gamma=.1) if name == "D3" else .3
    model = Decoder(name, train, mu, sd, cov, lap, False, param)
    s = np.array([4, 1, 2])
    y = rng.lognormal(size=(8, 3))
    mask = np.array([[1, 0, 1], [1, 1, 1], [0, 0, 0], [0, 1, 1]] * 2, bool)
    # Check the unconstrained operator before exact measurement restoration.
    pred = model.predict(s, y, mask, preserve_measured=False)
    changed = y.copy()
    changed[~mask] = np.nan
    changed[5:] = 1e4
    np.testing.assert_allclose(model.predict(s, changed, mask, preserve_measured=False)[:5], pred[:5])
    history = list(z[-4:, s])
    for t, valid in enumerate(mask):
        idx = s[valid]
        x = (y[t, valid] - mu[idx]) / sd[idx]
        if name in ("D0", "D1"):
            obs = np.log1p(y[t, valid]) - model.mu[idx] if name == "D0" else x
            direct = model.cov[:, idx] @ np.linalg.solve(model.cov[np.ix_(idx, idx)], obs)
            if name == "D0":
                np.testing.assert_allclose(pred[t], np.expm1(direct + model.mu))
                continue
        elif name == "D2":
            probes = np.eye(6)[idx]
            direct = np.linalg.solve(probes.T @ probes + .3 * lap, probes.T @ x)
        else:
            rows = [z[4:, idx]] + [z[4 - lag:-lag, s] for lag in (1, 2, 4)]
            design = np.column_stack(rows)
            gram = design.T @ design / len(design) + .3 * np.eye(design.shape[1])
            features = np.r_[x, history[-1], history[-2], history[-4]]
            direct = features @ np.linalg.solve(gram, design.T @ z[4:] / len(design))
            direct = np.linalg.solve(np.eye(6) + .1 * lap, direct)
            history.append(np.where(valid, (y[t] - mu[s]) / sd[s], history[-1]))
        np.testing.assert_allclose(pred[t], direct * sd + mu, atol=1e-12)


def test_m25_log_extrapolation_explosion_immunity():
    # Unequal log-amplitudes amplify a retained outlier during exponentiation.
    t = np.linspace(-1, 1, 800)
    train = np.expm1(np.column_stack((4 + .15 * t, 5 + .9 * t)))
    mu, sd = train.mean(0), train.std(0)
    lap = np.array([[1., -1.], [-1., 1.]])
    params = dict(fusion="covariance", weight=.1, beta=.01)
    cov = pl.fit_covariance((train - mu) / sd, lap, params)
    y = np.array([[1000.], [0.]])

    def estimate(name):
        model = Decoder(name, train, mu, sd, cov.std, lap, True)
        return model.predict([0], y, np.ones_like(y, bool))[:, 1]

    assert estimate("D0")[0] > 1e7
    upgraded = estimate("D1")
    assert upgraded[1] == 0 and 0 < upgraded[0] < 5e4


@pytest.mark.parametrize("protocol,order", [(4, "F"), (5, "F"), (4, "C")])
@pytest.mark.parametrize("first,stop", [(0, 4000), (4000, 6000)])
def test_locked_numeric_buffers_are_never_read(protocol, order, first, stop):
    import pickle
    from scripts.v2.materialize_dev_splits import _DevCache

    t, n = 9000, 5
    x = np.arange(t*n, dtype=float).reshape(t, n).copy(order=order)
    whole = np.full_like(x, -7.)
    total = np.full(t, -9.)
    corr = np.full((60, 60), -13.)
    blob = pickle.dumps(dict(X=whole, X_raw=x, total_load_mw=total, coords=None,
                             W_road=None, W_corr=corr), protocol=protocol)
    start = blob.index(x.tobytes(order=order))
    blocks = [(blob.index(a.tobytes()), a.nbytes) for a in (whole, total, corr)]
    columns = n if order == "F" else 1
    stride = x.nbytes // columns
    if first:
        blocks.extend((start + j*stride, stride*first//t) for j in range(columns))
    blocks.extend((start + j*stride + stride*stop//t, stride*(t-stop)//t) for j in range(columns))

    class Guard(io.BytesIO):
        def read(self, size=-1):
            left = self.tell()
            right = left + size if size >= 0 else len(blob)
            for begin, width in blocks:
                assert right <= begin or left >= begin+width
            return super().read(size)

    out = _DevCache(Guard(blob), x.shape, stop, order, "X_raw", first).load()
    np.testing.assert_array_equal(out["X_raw"], x[first:stop])
    assert out["total_load_mw"].size == out["X"].size == 0
    assert "W_corr" not in out


def test_no_dataset_allows_reads_past_validation():
    from scripts.v2.materialize_dev_splits import _read_cache, SPECS
    for key, (_, _, _, _, _, _, stop, _) in SPECS.items():
        with pytest.raises(ValueError, match="outside the development window"):
            _read_cache(key, 0, stop+1)


def test_webtris_raw_calendar_and_causal_fill():
    from scripts.v2.materialize_dev_splits import _volumes
    lines = [b"road,2024-01-01T00,00,2,other,3,12",
             b"road,2024-03-04T00,00,0,other,NEVER_PARSE,12",
             b"road,2024-01-01T00,00,1,other,0,12",
             b"road,2024-01-01T00,00,2,other,6,12"]
    x = _volumes(lines, b"12", {b"2024-01-01": 0}, 4)[:, None]
    np.testing.assert_allclose(x[:, 0], [np.nan, 0, 9, np.nan])
    y = dl.causal_fill(x, np.isfinite(x), np.array([2.]))
    np.testing.assert_array_equal(y[:, 0], [2, 0, 9, 9])


def test_availability_posterior_exact():
    from sensingcompress.v2.prior_forecast import posterior_variances
    a = np.random.default_rng(1).normal(size=(6, 10))
    cov = a @ a.T
    scale = np.arange(1, 7)
    p = np.array([0., .3, 1., .9, .5, 1.])
    order = np.array([0, 3, 1, 5, 2, 4])
    result = posterior_variances(cov, scale, p, order, [1, 2, 4, 6])
    for row, k in zip(result, [1, 2, 4, 6]):
        s = order[1:k]
        noise = np.diag((1-p[s])/p[s]*cov.diagonal()[s])
        expected = cov - cov[:, s] @ np.linalg.solve(cov[np.ix_(s, s)] + noise, cov[s])
        np.testing.assert_allclose(row, expected.diagonal()*scale**2, atol=1e-11)


def test_independent_kappas_and_uptime_weighted_forecast():
    rng = np.random.default_rng(48)
    x = rng.normal(size=(50, 6))
    scale = np.arange(1., 7.)
    a = rng.normal(size=(6, 9))
    graph = a @ a.T
    lw = np.eye(6)
    cov = pl.Covariance(None, lw, graph)
    decoders = [Decoder("D1", x, np.zeros(6), scale, c, np.eye(6), False) for c in (graph, lw)]
    fit_mask = rng.random(x.shape) < [.5, .9, .6, .8, 1., .3]
    y = rng.normal(size=(19, 6)) * scale
    valid = np.ones(y.shape, bool)
    valid[5:, 4] = False
    candidates, sent = np.arange(4), np.array([4, 5])
    budgets = [1, 3]
    order = np.random.default_rng(20261225).permutation(candidates)
    p = fit_mask.mean(0)
    factors = pf.drift_factors(*decoders, fit_mask, y, valid, candidates, sent, budgets)

    def variance(c, s):
        noise = np.diag(c.diagonal()[s] * (1 - p[s]) / p[s])
        post = c - c[:, s] @ np.linalg.solve(c[np.ix_(s, s)] + noise, c[s])
        return post.diagonal() * scale**2

    def reference(c):
        sse, theory = 0., 0.
        for b in budgets:
            s = order[:b]
            gain = np.linalg.solve(c[np.ix_(s, s)], c[np.ix_(s, sent)])
            pred = (y[:, s] / scale[s]) @ gain * scale[sent]
            sse += np.sum(((pred - y[:, sent])[valid[:, sent]])**2)
            theory += valid[:, sent].sum(0) @ variance(c, s)[sent]
        return sse, theory

    actual, graph_var = reference(graph)
    self_error, lw_var = reference(lw)
    kg, kl, kself = np.sqrt([actual / graph_var, actual / lw_var, self_error / lw_var])
    assert not np.isclose(kg, kl) and not np.isclose(kl, kself)
    assert factors == pytest.approx(dict(kappa_graph=kg, kappa_lw=kl, kappa_lw_self=kself))
    predictions = pf.forecast(cov, scale, fit_mask, {"p": order[None]}, sent, budgets, kg, kl)
    for b in budgets:
        s = order[:b]
        var = [kg**2 * variance(graph, s), kl**2 * variance(lw, s), (1 - b/6) * scale**2]
        for view, v in zip(pf.VIEWS, (sent, np.arange(6), np.setdiff1d(np.arange(6), s))):
            expected = np.sqrt([np.average(row[v], weights=p[v]) for row in var])
            np.testing.assert_allclose(predictions["p", b, view], expected)


def test_validation_mutation_cannot_change_predeployment_results():
    from scripts.v2.run_vertical_pilot_probes import prepare
    y = np.random.default_rng(12).lognormal(size=(160, 14))
    w = sparse.csr_matrix(np.ones((14,14)) - np.eye(14))

    def train():
        return prepare(y[:120], np.isfinite(y[:120]), w, None, True, [1, 3, 7])

    before = train()
    y[120:] = np.nan
    after = train()
    assert before.settings == after.settings
    np.testing.assert_array_equal(before.cov.std, after.cov.std)
    for k in before.rankings:
        np.testing.assert_array_equal(before.rankings[k], after.rankings[k])
    for k in before.forecast:
        np.testing.assert_array_equal(before.forecast[k], after.forecast[k])


def test_runner_finishes_fitting_and_forecasting_before_validation(monkeypatch):
    from scripts.v2 import run_vertical_pilot_probes as pilot

    rng = np.random.default_rng(12)
    y = rng.lognormal(size=(120, 24))
    W = sparse.csr_matrix(np.ones((24, 24)) - np.eye(24))
    train = SimpleNamespace(y=y, mask=np.isfinite(y), W_phys=W, coords=None, nonnegative=True)
    budgets = {5: .2, 12: .5}
    events = []
    prepare = pilot.prepare

    def check_prepare(*args, **kwargs):
        fit = prepare(*args, **kwargs)
        assert set(fit.fault_orders) == set(pilot.FAULT_RATES)
        assert len(fit.models[pilot.D3].ridge_fits) == len(budgets)
        assert len(fit.forecast) == 8 * len(budgets) * 3
        assert len(fit.settings["decoder_cv"]["D3"]) == 15
        assert [t["param"] for t in fit.settings["decoder_cv"]["D2"]] == [
            1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1]
        events.append("prepared")
        return fit

    class ValidationReached(Exception):
        pass

    def validation(scale_id):
        assert scale_id == dl.M25 and events == ["prepared"]
        raise ValidationReached

    monkeypatch.setattr(pilot, "SPECS", (dl.M25,))
    monkeypatch.setattr(pilot, "load_training", lambda _: train)
    monkeypatch.setattr(pilot, "grid", lambda *_: (budgets, set(budgets)))
    monkeypatch.setattr(pilot, "prepare", check_prepare)
    monkeypatch.setattr(dl, "load_validation", validation)
    with pytest.raises(ValidationReached):
        pilot.main()


def test_m25_outages_match_direct_fixed_view_scoring():
    from scripts.v2 import run_vertical_pilot_probes as pilot

    rng = np.random.default_rng(18)
    y = rng.lognormal(size=(130, 24))
    W = sparse.csr_matrix(np.ones((24, 24)) - np.eye(24))
    coords = rng.uniform(1, 2, size=(24, 2))
    fit = pilot.prepare(y[:110], np.isfinite(y[:110]), W, coords, True, [10], scale_id=dl.M25)
    val = y[110:]
    val[rng.random(val.shape) < .2] = np.nan
    mask = np.isfinite(val)
    d = SimpleNamespace(Y_val_raw=val, mask_val=mask, W_phys=W, coords=coords)
    with ThreadPoolExecutor(2) as pool:
        rows = pilot.fault_stress(pilot.Service(d, fit), fit, {10: 10/24}, {}, d, {}, pool)
    assert len(rows) == 6 * 4 * 3 * 3
    assert all(r["degradation"] == 0.0 for r in rows if r["outage"] == 0)
    assert set(fit.fault_orders) == {pilot.LEGACY, pilot.P2, "P4_p05", "P4_p10", "P4_p20", "P4_p35"}
    np.testing.assert_array_equal(fit.fault_orders["P4_p20"], fit.rankings[pilot.P4][0])
    priorities = np.random.default_rng(20261226).random((20, 24))
    for method, order in fit.fault_orders.items():
        nominal = order[:10]
        other = np.setdiff1d(np.arange(24), nominal)
        # Independent D1 prediction using only the surviving sensors.
        def mse(s):
            pred = fit.models[pilot.D1].predict(s, val[:, s], mask[:, s])
            return np.nanmean((pred[:, other] - val[:, other])**2)

        row = next(r for r in rows if r["placement"] == method and r["outage"] == .3
                   and r["view"] == "unretained" and r["scenario"] == "random")
        rmse = np.sqrt(np.mean([mse(np.delete(nominal, p[nominal].argsort()[:3]))
                               for p in priorities]))
        assert row["rmse"] == pytest.approx(rmse)
        assert row["degradation"] == pytest.approx(rmse - np.sqrt(mse(nominal)))
