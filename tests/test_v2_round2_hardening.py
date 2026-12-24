"""Independent controls for the development-only Round 2 operator and stage boundaries."""
import builtins
import hashlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from scipy import sparse

from scripts.v2 import materialize_dev_splits as prep, run_round2_hardening as r
from sensingcompress.v2 import data_loading as dl, decoders as dec
from sensingcompress.v2 import placement as pl, prior_forecast as pf, representation as rep


@pytest.fixture
def scratch():
    with TemporaryDirectory() as folder:
        yield Path(folder)


def test_real_split_manifest_covers_all_npz():
    manifest = r.read_json(dl.SPLITS / "manifest.json")
    actual = {p.relative_to(dl.SPLITS).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in dl.SPLITS.rglob("*.npz")}
    assert set(actual) == {f"{panel}/{name}.npz" for panel in r.PANELS for name in ("train", "val", "meta")}
    assert actual == manifest["sha256"]
    assert manifest["round2_audits_sha256"] == r.sha256(dl.SPLITS / "round2_audits.json")


def test_cutoff_uses_only_training_days_and_coordinates(monkeypatch):
    years = []
    def reader(path):
        year = int(path.name.split("_")[2])
        assert 2018 <= year <= 2021
        years.append(year)
        # 293 days qualify, 292 do not. Later training coordinates must not move a site.
        days = 290 if year == 2018 else 1
        return pd.concat([pd.DataFrame(dict(
            state_code="01", county_code="002", site_number=site,
            date_local=pd.date_range(f"{year}-01-01", periods=days-int(site=="0002" and year==2018)),
            parameter_code=88101, poc=1, validity_indicator="Y", sample_duration="24 HOUR",
            arithmetic_mean=1., latitude=40.+year-2018, longitude=lon))
            for site, lon in (("0001", -72.), ("0002", -71.9), ("0003", -71.8))])
    monkeypatch.setattr(pd, "read_pickle", reader)
    train, coords, W = prep.build_epa_cutoff({})
    assert years == [2018, 2019, 2020, 2021] and len(train) == 1461
    assert list(coords.index) == ["01-002-0001", "01-002-0003"]
    np.testing.assert_array_equal(coords.latitude, [40., 40.])
    dist = pl.distances(None, coords.to_numpy())
    np.testing.assert_allclose(W.toarray(), np.exp(-.5*(dist/50)**2)-np.eye(2))


def test_real_prospective_validation_is_aligned_to_frozen_ids():
    cohort = dl.load_training(dl.EPA_PROSPECTIVE)
    legacy = dl.load_training(dl.EPA)
    val, historical = dl.load_validation(dl.EPA_PROSPECTIVE), dl.load_validation(dl.EPA)
    assert cohort.dates[-1] == pd.Timestamp("2021-12-31")
    assert val.dates.equals(pd.date_range("2022-01-01", "2022-12-31"))
    assert (cohort.mask.mean(0) >= .2).all()
    ids, a, b = np.intersect1d(cohort.site_ids, legacy.site_ids, return_indices=True)
    assert len(ids) < len(legacy.site_ids) < len(cohort.site_ids)
    np.testing.assert_array_equal(cohort.y[:, a], legacy.y[:, b])
    np.testing.assert_array_equal(val.y[:, a], historical.y[:, b])
    assert (~val.mask.any(0)).any()  # validation absence cannot remove training members


def test_supported_inputs_counts_only_finite_observations():
    y = np.array([[np.nan, 1., 1., 0., 1.], [np.inf, 2., 1., 1e-13, 2.], [np.nan, 3., 1., 0., 3.]])
    mask = np.ones_like(y, bool)
    mask[1:, 1] = False
    np.testing.assert_array_equal(dl.supported_inputs(y, mask), [False, False, False, False, True])
    assert not dl.supported_inputs(y, mask, min_obs=4).any()


@pytest.mark.parametrize("name", ["D1", "D2", dec.D3_INST, dec.D3_LAG, dec.D3_GRAPH])
def test_newly_reporting_site_cannot_drive_estimates(name):
    train = np.random.default_rng(123).normal(size=(30, 4))
    train[:, 2] = np.nan
    mask = np.isfinite(train)
    supported = dl.supported_inputs(train, mask)
    filled, mu, sd = dl.fit_window(train, mask)
    cov = .5 * (np.eye(4) + 1)
    args = filled, mu, sd, cov, np.eye(4)-.25, False
    model = dec.Decoder(name, *args, .1 if name == "D2" else None, input_supported=supported)
    S = np.array([2, 0])
    obs = np.array([[1e99, 1.], [-1e99, 2.], [1e99, 3.]])
    live = np.ones_like(obs, bool)
    ref = model.predict(S, obs, live & supported[S], preserve_measured=False)
    pred = model.predict(S, obs, live, preserve_measured=False)
    np.testing.assert_array_equal(pred, ref)
    assert np.max(np.abs(pred)) < 10 and live.all()
    kept = model.predict(S, obs, live)
    np.testing.assert_array_equal(kept[:, S], obs)
    np.testing.assert_array_equal(kept[:, [1, 3]], ref[:, [1, 3]])
    if name == "D1":
        assert abs(dec.Decoder(name, *args).predict(S, obs, live)[0, 1]) > 1e90
        f = SimpleNamespace(mu=mu, sd=sd, input_supported=supported, varying=supported,
                            cov=SimpleNamespace(std=cov), nonnegative=False)
        y = np.zeros((3, 4))
        y[:, S] = obs
        service = r.Service(f, y, np.ones_like(y, bool), np.array([1, 3]))
        assert service.d1(S) == service.d1(S[1:])
        assert service.d1(S, unguarded=True)["rmse"] > 1e90
        targets = r.Service(f, y, np.ones_like(y, bool), np.array([1, 2]))
        assert targets.d1(S[1:])["cells"] == 6


def test_real_capacity_capping_preserves_sentinels_and_achieved_weights():
    t = dl.load_training(dl.PEMS_OBS100)
    support = dl.supported_inputs(t.y, t.mask)
    assert support.sum() == 347
    for (pool, H), cap in zip(pl.sentinel_rotations(t.site_ids, t.W_phys, t.coords), [312, 311, 309], strict=True):
        c = pl.eligible_candidates(pool, support)
        assert len(H) == 68 and len(pool) == 605 and len(c) == cap
        assert not np.intersect1d(c, H).size and support[c].all()
        assert pl.budget_record(472, len(c)) == dict(requested_b=472, effective_b=cap, capacity_capped=True)
        assert r.budget_grid([34, 337, 472], cap) == [34, cap, cap]
    for select in (pl.a_optimal, pl.mi_greedy):
        order = select(np.eye(5), np.array([0, 2]), max_budget=4)
        assert set(order) == {0, 2}
    assert pf.curve_mean([1, 2, 2], [6., 4., 4.]) == (5., 5.)
    assert pf.curve_mean([2, 2], [4., 4.]) == (4., 4.)


@pytest.mark.parametrize("weights", [np.full(5, .2), np.array([.3, .1, .2, .25, .15])])
def test_identical_laplacian_at_same_fit_window(weights):
    rng = np.random.default_rng(17)
    y = rng.integers(10, 100, size=(100, 20)).astype(float) / 7
    y[:, 1] = 0.
    filled, mu, sd = dl.fit_window(y, rng.random(y.shape) > .25)
    W = np.ones((20, 20)) - np.eye(20)
    lap = rep.combine(rep.layers(rep.standardize_window(filled, mu, sd), W), weights)
    np.testing.assert_array_equal(rep.fit_representation(filled, W, weights, 0).L, lap)


def test_referee_unanchored():
    lap = np.kron(np.eye(2), [[1., -1.], [-1., 1.]])
    model = dec.Decoder("D2", np.zeros((5, 4)), np.zeros(4), np.ones(4),
                        np.eye(4), lap, False, 1e-6)
    pred = model.predict([0], np.array([[1.]]), np.array([[True]]))
    np.testing.assert_allclose(pred, [[1., 1., 0., 0.]], atol=1e-10)


def test_last_anchor_loss_and_recovery():
    lap = np.kron(np.eye(2), [[1., -1.], [-1., 1.]])
    mu, sd = np.arange(1., 5.), np.array([3., 2., 5., 1.])
    model = dec.Decoder("D2_tikhonov", np.zeros((5, 4)), mu, sd, np.eye(4), lap, False, .1)
    mask = np.array([[1, 1, 1], [1, 0, 0], [0, 1, 0], [0, 0, 0], [1, 0, 1]], bool)
    S = np.array([0, 3, 2])
    y = np.where(mask, np.arange(15.).reshape(-1, 3), np.nan)
    pred = model.predict(S, y, mask, preserve_measured=False)
    for i, live in enumerate(mask):
        sensors = S[live]
        rhs = (y[i, live]-mu[sensors])/sd[sensors]
        B = np.eye(4)[sensors]
        ref = np.linalg.pinv(.1*lap + B.T @ B) @ (B.T @ rhs)
        np.testing.assert_allclose(pred[i], mu+sd*ref, atol=1e-11)


def test_signed_directed_metadata(monkeypatch, scratch):
    path = scratch / dl.TAMU
    path.mkdir()
    monkeypatch.setattr(dl, "SPLITS", scratch)
    W = sparse.csr_matrix([[0, 1, 0], [7, 0, 0], [2, 0, 0]])
    ids = ["transit-2", "node-10", "node-1"]
    prep.write_meta(path/"meta.npz", W, ids, domain="power", unit="MW", nonnegative=False,
                    n_test_locked=0, metadata=dict(variable="net_flow"))
    y = np.arange(15.).reshape(-1, 3)-7
    np.savez(path/"train.npz", Y_train_raw=y, mask_train=np.isfinite(y),
             dates_train_ns=np.arange(len(y), dtype=np.int64))
    t = dl.load_training(dl.TAMU)
    assert t.nonnegative is False and t.site_ids.dtype.kind=="U"
    np.testing.assert_array_equal(t.site_ids, ids)
    np.testing.assert_array_equal(t.W_phys_directed.toarray(), W.toarray())
    np.testing.assert_array_equal(t.W_phys_sym.toarray(), W.maximum(W.T).toarray())
    model = dec.Decoder("D1", y, np.zeros(3), np.ones(3), .5*(np.eye(3)+1), None, t.nonnegative)
    np.testing.assert_array_equal(model.predict([0], y[:1, :1], np.ones((1,1), bool)), [[-7., -3.5, -3.5]])


@pytest.mark.parametrize("name", ["D1", "D2", dec.D3_INST, dec.D3_LAG, dec.D3_GRAPH])
def test_measurements_are_exact(name):
    y = np.random.default_rng(91).normal(size=(50, 4))
    prior = .5*(np.eye(4)+1)
    model = dec.Decoder(name, y, np.ones(4), np.ones(4), prior, np.eye(4)-.25, True,
                        .1 if name=="D2" else None)
    S = np.array([3, 1])
    obs = np.array([[-1.01, 5.45], [np.nan, -99.125]])
    valid = np.isfinite(obs)
    out = model.predict(S, obs, valid)
    np.testing.assert_array_equal(out[:, S][valid], obs[valid])
    assert (out[:, [0, 2]] >= 0).all() and out[1, 3] >= 0
    assert (model.predict(S, obs, valid, preserve_measured=False) >= 0).all()


@pytest.mark.parametrize("live", [[], [1, 4, 7], [1, 2, 5, 7, 8]])
def test_mismatched_risk_identity(live):
    rng = np.random.default_rng(371)
    x, y = rng.normal(size=(2, 9, 17))
    A, M = x@x.T, y@y.T
    sd, w, mask = rng.uniform(size=(3, 9))
    H = np.eye(9)[live]
    q = w * mask * sd**2
    B = lambda C: C @ H.T @ np.linalg.inv(H @ C @ H.T)
    def trace(C):
        e = np.eye(9) - B(C) @ H
        return q @ (e @ M @ e.T).diagonal()
    extra = np.sqrt(q)[:, None] * (B(A)-B(M)) @ np.linalg.cholesky(H@M@H.T)
    risk = pf.mismatched_risk(A, M, sd, live, w, mask)
    np.testing.assert_allclose(risk, trace(A), atol=1e-10, rtol=0)
    np.testing.assert_allclose(risk, trace(M)+np.sum(extra**2), atol=1e-10, rtol=0)


def test_joint_training_mask_risk_pools_cells():
    rng = np.random.default_rng(17)
    x, y = rng.normal(size=(2, 7, 13))
    A, M = x@x.T, y@y.T
    mask = rng.random((25,7)) < .45
    mask[:2, :4] = False
    sd = rng.uniform(size=7)
    H, S = np.array([4, 5, 6]), np.arange(4)
    risk = pf.risk_curves(pl.Covariance(M, M, A), sd, mask, S, H, [2,4], np.arange(25))
    for i, b in enumerate((2,4)):
        total = 0.
        for valid in mask:
            B = np.eye(7)[S[:b][valid[S[:b]]]]
            E = np.eye(7) - A @ B.T @ np.linalg.inv(B @ A @ B.T) @ B
            total += ((E @ M @ E.T).diagonal()*sd**2*valid)[H].sum()
        assert risk[pf.MASKED][i]**2 == pytest.approx(total/mask[:, H].sum(), abs=1e-10)


def test_expected_dropout_schur_against_recomputed_trace(monkeypatch):
    rng = np.random.default_rng(107)
    x = rng.normal(size=(11, 17))
    C, w = x@x.T, rng.random(11)
    c = np.array([1, 2, 3, 4, 5, 6, 7, 8, 10])
    scenarios = [[], [1, 4], [4, 5, 7], [1, 5, 10]]
    p = [.5, .1, .15, .25]
    gains = []
    original = pl._Residual.gains
    def capture(self, pool, weights, noise):
        value = original(self, pool, weights, noise)
        gains.append((pool.copy(), value.copy()))
        return value
    monkeypatch.setattr(pl._Residual, "gains", capture)
    order = pl.block_a_optimal(C, c, scenarios, p, target_weights=w)
    def loss(selected):
        expected = 0.
        for failed, probability in zip(scenarios, p):
            live = np.setdiff1d(selected, failed)
            residual = C-C[:, live] @ np.linalg.solve(C[np.ix_(live, live)], C[live])
            expected += probability * (w @ residual.diagonal())
        return expected
    for i, v in enumerate(order):
        pool = gains[4*i][0]
        direct = [loss(order[:i])-loss(np.r_[order[:i], j]) for j in pool]
        np.testing.assert_allclose(sum(g for _, g in gains[4*i:4*i+4]), direct, atol=1e-10, rtol=0)
        assert v == pool[np.argmax(direct)]
    np.testing.assert_array_equal(pl.block_a_optimal(C, c, scenarios, p, 4, w), order[:4])
    np.testing.assert_array_equal(pl.block_a_optimal(C, c, [[]], [1], 5, w),
                                  pl.a_optimal(C, c, max_budget=5, target_weights=w))


def test_greedy_truncation_physical_weights_and_target_mi():
    rng = np.random.default_rng(15)
    x = rng.normal(size=(15, 21))
    C, sd = x@x.T, rng.uniform(.2, 2, 15)
    c, H = np.arange(11), np.arange(11, 15)
    np.testing.assert_array_equal(pl.a_optimal(C*np.outer(sd, sd), c)[:8],
                                  pl.a_optimal(C, c, max_budget=8, target_weights=sd**2))
    np.testing.assert_array_equal(pl.mi_greedy(C, c)[:7], pl.mi_greedy(C, c, 7))
    order = pl.mi_greedy(C, c, 8, target_idx=H)
    def logdet(a):
        return np.linalg.slogdet(C[np.ix_(a,a)])[1]
    for i, j in enumerate(order):
        pool = np.setdiff1d(c, order[:i])
        choices = [np.r_[order[:i], v] for v in pool]
        assert j == pool[np.argmax([logdet(s)-logdet(np.r_[s,H]) for s in choices])]


def test_real_stable_ids_hazards_and_rotations():
    t = dl.load_training(dl.M25)
    ids, xy = t.site_ids, t.coords
    p = np.random.default_rng(11).permutation(len(ids))
    draws = pl.sentinel_rotations(ids, t.W_phys, xy)
    shuffled = pl.sentinel_rotations(ids[p], t.W_phys[p][:,p], xy[p])
    assert len(np.unique(np.concatenate([h for _,h in draws]))) == 222
    np.testing.assert_array_equal(draws[0][1], pl.sentinels(len(ids))[1])
    for (_,h), (_,g) in zip(draws, shuffled):
        assert set(ids[h]) == set(ids[p][g])
    train, test = pl.geographic_hazards(xy, ids)
    assert len(train) == len(test) == 12
    assert len({v for v,_,_ in train+test}) == 12
    distance = pl.distances(None, xy)
    for j, radius, failed in train+test:
        np.testing.assert_array_equal(failed, np.flatnonzero(distance[j] <= radius))


def test_rewired_degrees_and_pca_frontier():
    rng = np.random.default_rng(23)
    W = rep._adjacency(rng.normal(size=(36,36)))
    other = rep.rewire_degree_preserving(W, rng)
    np.testing.assert_array_equal((other>0).sum(0), (W>0).sum(0))
    np.testing.assert_array_equal(other, other.T)
    assert not np.array_equal(W, other)
    y = rng.normal(size=(120,36))
    z = (y-y.mean(0))/y.std(0)
    fit = rep.fit_representation(y, W, np.full(5, .2), 0)
    retained = rep.retention(fit, z)
    eig = np.linalg.eigvalsh(z.T@z)[::-1]
    assert retained["train_pca"] == pytest.approx(eig[:fit.metrics["K_optw"]].sum()/eig.sum())
    assert retained["train_pca"] >= retained["degree_rewired"]-1e-10


@pytest.mark.parametrize("t,b", [(85, 8), (24, 10)])
@pytest.mark.parametrize("name", [dec.D3_INST, dec.D3_LAG, dec.D3_GRAPH])
def test_ridge_checkpoint_against_direct_submodel(t, b, name):
    rng = np.random.default_rng(428)
    z = rng.normal(size=(t, 15))
    mask = rng.random((9, 15)) > .25
    mask[2] = False
    mask[2, -1] = True
    y = np.where(mask, rng.normal(size=mask.shape), np.nan)
    L = np.eye(15)-1/15
    f = SimpleNamespace(mu=np.zeros(15), sd=np.ones(15), z=z, lap=L, nonnegative=False,
                        varying=np.ones(15, bool), input_supported=np.ones(15, bool))
    S, H = np.arange(b), np.arange(11, 15)
    service = r.Service(f, y, mask, H)
    params = dict(name=name, alpha_rel=.2, gamma=.1 if name==dec.D3_GRAPH else 0.)
    checkpoint = r.ridge_checkpoint(f, S, H, params)
    result = r.score_ridge(service, S, checkpoint)
    model = dec.Decoder(name, z, f.mu, f.sd, np.eye(15), L, False, params)
    pred = model.predict(S, y[:, S], mask[:, S])
    lags = () if name == dec.D3_INST else (1, 2, 4)
    start = max(lags, default=0)
    history = list(z[-4:, S])
    for i, live in enumerate(mask[:, S]):
        columns = S[live]
        x = np.column_stack([z[start:, columns]]+[z[start-j:-j, S] for j in lags])
        features = np.concatenate([y[i, columns]]+[history[-j] for j in lags])
        beta = np.linalg.solve(x.T@x+.2*len(x)*np.eye(x.shape[1]), x.T@z[start:])
        ref = np.linalg.solve(np.eye(15)+params["gamma"]*L, features@beta)
        np.testing.assert_allclose(ref[H], pred[i, H], atol=1e-10)
        history.append(np.where(live, y[i,S], history[-1]))
    assert result["rmse"] == pytest.approx(service.errors(pred[:, H])["rmse"], abs=1e-10)


@pytest.mark.parametrize("variant", ["D4_full", "D4_graph_free", "D4_shuffled_graph", "D4_temporal_only"])
def test_d4_strict_causal_mutation(variant):
    import torch
    from sensingcompress.v2.transformer_d4 import CausalGraphTemporalTransformer
    torch.manual_seed(42)
    z = torch.randn(24, 12)
    mask = torch.rand_like(z) > .3
    S = np.array([3, 8, 2, 0])
    lap = rep._laplacian(rep._adjacency(np.random.default_rng(9).random((12, 12))))
    model = CausalGraphTemporalTransformer(lap, S, variant).eval()
    t = 13
    targets = np.setdiff1d(np.arange(12), S)
    changed = z.clone()
    changed[:, targets] += 1e6
    changed[~mask] -= 2e6
    changed[t+1:] += 5e6
    altered = mask.clone()
    altered[:, targets] = ~altered[:, targets]
    altered[t+1:] = ~altered[t+1:]
    with torch.no_grad():
        before = model(z, mask)
        after = model(changed, altered)
        assert (before[:t+1]-after[:t+1]).abs().max().item() < 1e-6
        torch.testing.assert_close(before, model(z[:, S], mask[:, S]))
        assert (before[t+1:]-after[t+1:]).abs().max().item() > 1e-3


def test_real_temporal_origins_and_coverage():
    train = dl.load_training(dl.EPA)
    assert [(train.dates[i].year, train.dates[j-1].year)
            for i,j in r.origins(dl.EPA, train)] == [(2019,2019), (2020,2020), (2021,2021)]
    raw = dl.load_training(dl.PEMS)
    observed = dl.load_training(dl.PEMS_OBS100)
    np.testing.assert_array_equal(raw.site_ids, observed.site_ids)
    assert observed.mask.sum() == 985185
    assert len(prep.eligible_sites(observed.site_ids, observed.mask)) == 0
    np.testing.assert_allclose(observed.y[observed.mask], raw.y[observed.mask], atol=1e-6)
    with pytest.raises(ValueError):
        prep._daily_pm(2023, {})


def test_observed_only_requires_full_coverage_and_samples(monkeypatch):
    dates = pd.date_range("2026-04-13", periods=576, freq="5min")
    calls = []
    def reader(path, **kwargs):
        assert kwargs["usecols"] == [0, 1, 7, 8, 9]
        t = dates[len(calls)*288]
        calls.append(path.name)
        return pd.DataFrame(dict(timestamp=[t.strftime("%m/%d/%Y %H:%M:%S")]*5,
                                 station=[11, 8, 20, 2, 17], samples=[0, 3, 5, 4, 1],
                                 pct=[100, 100, 0, 60, 100], flow=[4, 12, 5, 6, np.nan]))
    monkeypatch.setattr(pd, "read_csv", reader)
    ids = ["20", "11", "2", "8", "17"]
    published = np.zeros((len(dates), len(ids)))
    y, _ = prep._pems_observed(dates, ids, published, 288)
    assert np.isfinite(y).sum() == 2 and y[0,3] == y[288,3] == 12
    assert calls == [f"d04_text_station_5min_2026_04_{d}.txt.gz" for d in (13,14)]
    with pytest.raises(ValueError, match="outside"):
        prep._pems_observed(pd.date_range("2026-05-04", periods=288, freq="5min"),
                            ids, published[:288], 288)


def test_decision_denominators_and_width():
    b = [5, 10, 50]
    assert pf.curve_mean(np.array(b)/100, [1., 2., 4.]) == pytest.approx((127.5/45, 7/3))
    assert pf.first_feasible(b, [.5, .3, .6], .3) == 10
    assert pf.first_feasible(b, [.5, .3, .6], .2) is None
    # True minimum exists, yet the later deployed point fails.
    actual = {name: [dict(rmse=v) for v in (.5, .3, .6)] for name in r.LAYOUTS}
    curves = {name: {"x": {"raw": [.8,.6,.25], "calibrated": [.4,.25,.6]}} for name in r.LAYOUTS}
    tables = r.defaultdict(list)
    r.score_decisions("toy", dict(budgets=b, rms_train=1., n=100), curves,
                      r.decisions(curves, b, 1.), actual, tables)
    calls = tables["decisions"]
    assert sum(x["false_feasible"] for x in calls) == 12
    assert sum(x["correct_abstention"] for x in calls) == 6
    assert sum(x["success"] for x in calls) == 6
    assert all(x["excess_sensors"] is None for x in calls if not x["success"])


def test_real_fit_stage_isolation_and_restart(monkeypatch, scratch):
    rng = np.random.default_rng(9)
    panel = dl.TAMU
    n = 30
    train = rng.lognormal(size=(180,n))
    W = sparse.csr_matrix(np.ones((n,n))-np.eye(n))
    monkeypatch.setattr(dl, "SPLITS", scratch)
    folder = scratch / panel
    folder.mkdir()
    prep.write_meta(folder/"meta.npz", W, np.arange(n), domain="power", unit="MW",
                    nonnegative=False, n_test_locked=0, metadata={})
    np.savez(folder/"train.npz", Y_train_raw=train, mask_train=np.isfinite(train),
             dates_train_ns=pd.date_range("2016-01-01", periods=len(train), freq="h").asi8)
    out, cache = scratch/"results", scratch/"cache"
    r.write_json(scratch / "round2_audits.json", {})
    r.write_json(scratch / "manifest.json", {
        "round2_audits_sha256": r.sha256(scratch / "round2_audits.json")})
    monkeypatch.setattr(r, "qualify_l1", lambda: [])
    opened = []
    def guarded(fn):
        def watch(path, *args, **kwargs):
            if isinstance(path, (str,Path)):
                assert Path(path).name != "val.npz"
                opened.append(Path(path).name)
            return fn(path,*args,**kwargs)
        return watch
    with monkeypatch.context() as m:
        m.setattr(dl, "load_validation", lambda *_: pytest.fail("premature validation"))
        m.setattr(builtins, "open", guarded(builtins.open))
        m.setattr(io, "open", guarded(io.open))
        r.fit_and_seal(out, cache, [panel])
        assert "train.npz" in opened
        receipt = r.read_json(out/r.RECEIPT)
        for key in ("forecast_arrays", "placement_orders", "chosen_parameters", "decision_calls"):
            path = cache / (key+".json")
            assert receipt["sha256"][path.name] == r.sha256(path)
            original = path.read_bytes()
            path.write_bytes(original+b" ")
            with pytest.raises(ValueError, match="SHA-256 mismatch"):
                r.score_validation(out, cache)
            path.write_bytes(original)
    y = rng.lognormal(size=(26,n))
    np.savez(folder/"val.npz", Y_val_raw=y, mask_val=np.isfinite(y),
             dates_val_ns=np.arange(len(y),dtype=np.int64))
    r.score_validation(out, cache)
    score = r.read_json(cache/"validation_scores.json")
    assert score["seal"] == r.sha256(out/r.RECEIPT)
    assert len(score["tables"]["forecasts"]) == 3*6*6*2
    assert r.verify_seal(out, cache) == receipt
    for name in ("chosen_parameters.json", "l1_profile.json", r.AUDIT_FILE):
        path = cache / name
        original = path.read_bytes()
        path.write_bytes(original+b" ")
        with pytest.raises(ValueError, match="SHA-256 mismatch"):
            r.aggregate_and_summarize(out, cache)
        assert not (out / "round2_results.json").exists() and not (out / "round2_summary.md").exists()
        path.write_bytes(original)
    receipt["seconds"] += 1
    r.write_json(out/r.RECEIPT, receipt)
    with pytest.raises(ValueError, match="different forecast receipt"):
        r.aggregate_and_summarize(out, cache)
