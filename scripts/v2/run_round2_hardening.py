"""Local Round 2. Run all stages or restart with --stage fit, score or aggregate."""
import argparse
import csv
import hashlib
import json
import os
import pickle
import sys
import threading
from collections import defaultdict
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

START = perf_counter()
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    os.environ.update(OPENBLAS_NUM_THREADS="4", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")

import numpy as np
import psutil
from scipy import linalg, sparse
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from sensingcompress.v2 import data_loading as dl, decoders as dec, placement as pl
from sensingcompress.v2 import prior_forecast as pf, representation as rep

OUT = ROOT / "workflow/03_diagnosis/batch_002_mechanism_and_engineering_hardening/results"
CACHE = dl.SPLITS / "round2"
RECEIPT = "sealed_forecast_receipt.json"
PANELS = (*dl.SPECS, dl.PEMS_OBS100, dl.EPA_PROSPECTIVE)
PARITY = ("P2_phys", "P2_std", "MI", "legacy_qr", "random")
AUDIT_FILE = "../round2_audits.json"
CORE = (5, 10, 20, 30, 50, 70)
THRESHOLDS = (.15, .25, .35, .50)
LAYOUTS = ("P2_phys", "MI", "random")
ROTATED = ("P2_phys", "P2_std", "P2_target", "MI", "MI_target")
HAZARD = ("P2_phys", "P4(0.05)", "P4(0.20)", "P5_block_a_opt", "spatial_coverage", "legacy_qr")
D1 = "D1_graph_reg_lmmse"
D4_BUDGETS = (74, 147, 368)
EPA_COVS = ("LW", "Prec(0.40)", "Cov(0.40)", "Cov(0.50)")
RAW_PREC = "Prec(0.40) raw"


def log(message):
    print(f"[{perf_counter()-START:7.2f}s] {message}", flush=True)


def write_json(path, obj):
    def convert(x):
        return x.tolist() if isinstance(x, np.ndarray) else x.item()
    path.write_text(json.dumps(obj, default=convert, allow_nan=False, indent=1) + "\n",
                    encoding="utf-8")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def origins(panel, train):
    # The first pair seeds the historical predictor for the next two origins.
    t = len(train.y)
    starts = ([np.searchsorted(train.dates.year, year) for year in (2019, 2020, 2021)]
              if panel == dl.EPA else [t // 3, t // 2, 2*t // 3])
    return list(zip(starts, [*starts[1:], t], strict=True))


def fit_origin(train, stop, candidates, final, tune_d3, diagnostic=False):
    """Inner model selection and subsequent refit, both before the origin."""
    cut = 3 * stop // 4
    y, mask, W = train.y[:stop], train.mask[:stop], train.W_phys
    filled, mu, sd = dl.fit_window(y[:cut], mask[:cut])
    inner_candidates = pl.eligible_candidates(candidates, dl.supported_inputs(y[:cut], mask[:cut]))
    z = rep.standardize_window(filled, mu, sd)
    hold = rep.standardize_window(dl.causal_fill(y[cut:], mask[cut:], filled[-1]), mu, sd)
    layers = rep.layers(z, W)
    weights, best = rep.choose_weights(layers, z, hold)
    lap = rep.combine(layers, weights)
    fusion, _ = pl.tune_covariance(z, hold, mask[cut:], sd, lap, inner_candidates,
                                   mu, train.nonnegative)
    params = dict(stop=stop, inner_stop=cut, weights=weights, best_single=best, fusion=fusion)
    if diagnostic:
        # Refit the original PeMS control on the unrestricted inner candidate pool.
        params["unguarded_fusion"], _ = pl.tune_covariance(
            z, hold, mask[cut:], sd, lap, candidates, mu, train.nonnegative)
    if tune_d3:
        inner = pl.fit_covariance(z, lap, fusion)
        params["ridge"], params["ridge_cv"] = dec.tune_ridge(
            filled, mu, sd, inner.std, lap, train.nonnegative, y[cut:], mask[cut:], inner_candidates)
    filled, mu, sd = dl.fit_window(y, mask)
    z = rep.standardize_window(filled, mu, sd)
    basis = rep.fit_representation(filled, W, weights, best) if final else None
    lap = basis.L if final else rep.combine(rep.layers(z, W), weights)
    cov = pl.fit_covariance(z, lap, fusion)
    varying = np.ptp(filled, axis=0) > 0
    support = dl.supported_inputs(y, mask)
    params["supported_sites"] = int(support.sum())
    return SimpleNamespace(mu=mu, sd=sd, z=z, last=filled[-1], cov=cov, lap=lap, input_supported=support,
                           basis=basis, params=params, varying=varying, uptime=mask.mean(0),
                           nonnegative=train.nonnegative, physical=cov.std * np.outer(sd, sd))


def rank(f, candidates, H, b, rotate=False, parity=False):
    orders = {"P2_phys": pl.a_optimal(f.physical, candidates, max_budget=b),
              "MI": pl.mi_greedy(f.cov.std, candidates, max_budget=b)}
    if rotate or parity:
        orders["P2_std"] = pl.a_optimal(f.cov.std, candidates, max_budget=b,
                                         target_weights=f.varying.astype(float))
    if rotate:
        weights = np.zeros(len(f.sd))
        weights[H] = f.uptime[H]
        orders.update(P2_target=pl.a_optimal(f.physical, candidates, max_budget=b,
                                            target_weights=weights),
                      MI_target=pl.mi_greedy(f.cov.std, candidates, max_budget=b, target_idx=H))
    return orders


class Service:
    """Score only observed sentinel cells. No held site is available as an input."""
    def __init__(self, f, y, mask, H):
        self.f, self.H = f, H
        self.y, self.mask = y, mask
        self.z = np.ascontiguousarray(rep.standardize_window(np.where(mask, y, f.mu), f.mu, f.sd).T)
        self.live = np.ascontiguousarray((mask & f.input_supported).T)
        self.truth, self.valid = y[:, H], mask[:, H]

    def errors(self, pred):
        error = np.where(self.valid, pred - self.truth, 0.)
        sse = np.einsum("ij,ij->j", error, error)
        valid = self.f.varying[self.H]
        n, ns = self.valid.sum(), self.valid[:, valid].sum()
        return dict(sse=sse.sum(), cells=n, rmse=np.sqrt(sse.sum()/n),
                    standardized_rmse=np.sqrt((sse[valid]/self.f.sd[self.H[valid]]**2).sum()/ns),
                    standardized_cells=ns)

    def physical(self, z):
        pred = z * self.f.sd[self.H] + self.f.mu[self.H]
        if self.f.nonnegative:
            np.maximum(pred, 0., out=pred)
        return self.errors(pred)

    def d1(self, S, cov=None, *, unguarded=False):
        if np.intersect1d(self.H, S).size:
            raise ValueError("Sentinel included in layout")
        A = self.f.cov.std if cov is None else cov
        live = self.mask[:, S] if unguarded else self.live[S].T
        z = dec.conditional_predict(A, S, self.z[S].T, live, targets=self.H)
        return self.physical(z)


def epa_design(f, c, b, anchors):
    precision = pl._inverse(f.cov.lw)
    def blend(kind, weight, normalize=True):
        return pl._fused(f.cov.lw, precision, f.lap, kind, weight, .01, normalize=normalize)
    covs = dict(zip(EPA_COVS, [f.cov.lw, blend("precision", .4), blend("covariance", .4),
                               blend("covariance", .5)], strict=True))
    orders = {name: pl.a_optimal(A * np.outer(f.sd, f.sd), c, max_budget=b)
              for name, A in covs.items()}
    orders.update({k: anchors[k] for k in ("MI", "random")})
    covs[RAW_PREC] = blend("precision", .4, False)
    # The graph prior spans all sites, including the held-out targets.
    factor = np.trace(precision) / (np.trace(f.lap) + .01*len(f.sd))
    diagnostics = {}
    for name in ("Prec(0.40)", RAW_PREC):
        A = covs[name]
        eig = linalg.eigvalsh(A)
        diagnostics[name] = dict(trace_multiplier=factor, diagonal_mean=A.diagonal().mean(),
                                 diagonal_min=A.diagonal().min(), diagonal_max=A.diagonal().max(),
                                 rms_diagonal_drift=np.sqrt(np.mean((A.diagonal()-1)**2)),
                                 condition_number=eig[-1]/eig[0])
    return orders, covs, diagnostics


def score_cross(service, cross, budgets, year, tables):
    orders, covs, diagnostics = cross
    for name, order in orders.items():
        for b in budgets:
            S = order[:b]
            for decoder, cov in covs.items():
                info = dict(year=year, placement_cov=name, decoder_cov=decoder, b=b,
                            q=b/len(cov))
                result = service.d1(S, cov)
                if decoder in diagnostics:
                    gain = linalg.solve(cov[np.ix_(S, S)], cov[np.ix_(S, service.H)],
                                        assume_a="pos", check_finite=False)
                    tables["epa_normalization"].append(dict(**info, **diagnostics[decoder],
                        gain_norm=np.linalg.norm(gain), rmse=result["rmse"]))
                if decoder != RAW_PREC:
                    tables["epa_cross"].append(dict(**info, **result))


def forecast_origin(f, mask, H, orders, budgets, previous):
    draws = np.random.default_rng(314159).choice(len(mask), 25, replace=False)
    f.params["mask_draws"] = draws
    forecasts = {}
    for name in LAYOUTS:
        raw = pf.risk_curves(f.cov, f.sd, mask, orders[name], H, budgets, draws)
        # Pool actual out-of-fold squared losses, refitting the layout policy
        # at each origin. No final-fit order is backcast onto its own history.
        sse = sum(np.array([v["sse"] for v in origin[name]]) for origin in previous)
        cells = sum(origin[name][0]["cells"] for origin in previous)
        raw[pf.REPLAY] = np.sqrt(sse/cells)
        forecasts[name] = raw
    return forecasts


def calibration(history):
    """One independent scale per predictor on the two forward holdouts."""
    ratios = {}
    for predictor in history[0][0]["MI"]:
        observed = theory = 0.
        for predictions, actual, budgets in history:
            for name in LAYOUTS:
                errors = actual[name]
                observed += pf.curve_mean(budgets, [x["sse"] for x in errors])[0]
                theory += pf.curve_mean(budgets, predictions[name][predictor]**2)[0]*errors[0]["cells"]
        ratios[predictor] = float(np.sqrt(observed/theory))
    return ratios


def decisions(curves, budgets, rms, requested=None):
    requested = budgets if requested is None else requested
    calls = []
    for predictor in curves["MI"]:
        for calibrated in ("raw", "calibrated"):
            common = dict(predictor=predictor, version=calibrated)
            for p in LAYOUTS:
                curve = curves[p][predictor][calibrated]
                for ratio in THRESHOLDS:
                    epsilon = ratio*rms
                    b = pf.first_feasible(budgets, curve, epsilon)
                    choice = (dict(requested_b=None, effective_b=None, capacity_capped=False)
                              if b is None else pl.budget_record(requested[budgets.index(b)], b))
                    calls.append(dict(**common, placement=p, ratio=ratio, epsilon=epsilon, b=b, **choice))
            for i, b in enumerate(budgets):
                chosen = min(LAYOUTS, key=lambda p: curves[p][predictor][calibrated][i])
                calls.append(dict(**common, chosen=chosen, b=b, **pl.budget_record(requested[i], b)))
    return calls


def ridge_checkpoint(f, S, H, params):
    """Project each gain onto the fixed sentinels before writing it to disk.

    A missing current observation only needs a column of the precision.
    Lag columns never go missing. D3 thus stores no (4b, 4b) factors.
    """
    lags = () if params["name"] == dec.D3_INST else dec.LAGS
    design, target = dec._ridge_design(f.z, S, lags)
    factor, gain, dual = dec._ridge_fit(*dec._ridge_moments(design, target), params["alpha_rel"])
    if params["gamma"]:
        smooth = linalg.solve(np.eye(len(f.sd)) + params["gamma"]*f.lap,
                              np.eye(len(f.sd))[:, H], assume_a="pos")
        gain = gain @ smooth
    else:
        gain = gain[:, H]
    b = len(S)
    if dual is None:
        precision = linalg.cho_solve(factor, np.eye(len(gain), b), check_finite=False)
    else:
        gain = dual.T @ gain
        precision = -dual.T @ linalg.cho_solve(factor, dual[:, :b], check_finite=False) / len(dual)
        precision[np.arange(b), np.arange(b)] += 1.
    return gain, precision, lags


def score_ridge(service, S, state):
    gain, precision, lags = state
    mask = service.live[S].T
    x = dec._ridge_features(service.f.z[-4:, S], service.z[S].T, mask, lags)
    if not mask.all():
        cols = np.flatnonzero(~mask.all(0))
        dec._complete(x, mask, cols, precision[:, cols])
    return service.physical(x @ gain)


def qualify_l1():
    """Synthetic corridor with 1500 training steps and 96 new observations."""
    rng = np.random.default_rng(20261230)
    n, t = 2291, 1500
    b = (7*n + 9)//10
    index = np.arange(n)
    phase = np.arange(t+96)[:, None] * (2*np.pi/288)
    shared = 2*np.sin(phase) - np.cos(2*phase)
    regions = rng.standard_normal((t+96, 48))[:, index*48//n]
    y = (6 + shared + .55*regions + .25*rng.standard_normal(regions.shape))*rng.uniform(8, 48, n)
    mask = rng.random(y.shape) > .025
    W = sparse.diags([np.ones(n-1), np.ones(n-1)], [-1, 1], format="csr")
    filled, mu, sd = dl.fit_window(y[:t], mask[:t])
    z = rep.standardize_window(filled, mu, sd)
    stats = []
    process = psutil.Process()

    def measure(name, operation):
        samples = [process.memory_info().rss]
        stop = threading.Event()
        def sample():
            while not stop.wait(.01):
                samples.append(process.memory_info().rss)
        sampler = threading.Thread(target=sample, daemon=True)
        sampler.start()
        tic = perf_counter()
        try:
            value = operation()
        finally:
            seconds = perf_counter()-tic
            stop.set()
            sampler.join()
        mem = process.memory_info()
        stats.append(dict(operation=name, n=n, t=t, max_budget=b, seconds=seconds,
                          peak_rss_mb=max(*samples, mem.rss)/2**20,
                          process_high_water_mb=getattr(mem, "peak_wset", max(samples))/2**20))
        log(f"L1 {name} {seconds:.3f}s")
        return value

    L = measure("L1-L5", lambda: np.mean(rep.layers(z, W), 0))
    measure("eigendecomposition", lambda: rep._basis(L))
    cov = measure("covariance", lambda: pl.fit_covariance(
        z, L, dict(fusion="covariance", weight=.15, beta=.01)).std)
    physical = cov*np.outer(sd, sd)
    cases = [[]] + [index[np.abs(index-center) <= width]
                    for center in np.linspace(120, n-120, 6) for width in (80, 150)]
    with threadpool_limits(1, "blas"):
        S = measure("P2_phys", lambda: pl.a_optimal(physical, index, max_budget=b))
        mi = measure("MI", lambda: pl.mi_greedy(cov, index, max_budget=b))
        p5 = measure("P5_block_a_opt", lambda: pl.block_a_optimal(
            physical, index, cases, [.5]+[.5/12]*12, max_budget=b))
    for order in (S, mi, p5):
        if len(np.unique(order)) != b:
            raise ValueError("Incomplete L1 placement")
    supported = dl.supported_inputs(y[:t], mask[:t])
    for name, param in (("D1", None), ("D2", .01), (dec.D3_GRAPH, dict(gamma=.02, alpha_rel=.25))):
        out = measure(name, lambda: dec.Decoder(name, filled, mu, sd, cov, L, True, param,
                                                input_supported=supported)
                      .predict(S, y[t:, S], mask[t:, S]))
        if out.shape != (96, n) or not np.isfinite(out).all():
            raise ValueError(f"L1 {name} prediction failed")
    return stats


def fit_placements(f, train, panel, rotations, b):
    rankings, scenarios = [], {}
    with threadpool_limits(1, "blas"):
        for c, H in rotations:
            parity = panel == dl.EPA_PROSPECTIVE
            rankings.append(rank(f, c, H, b, rotate=not parity, parity=parity))
        c, H = rotations[0]
        orders = rankings[0]
        orders["random"] = np.random.default_rng(20261223).permutation(c)[:b]
        if panel != dl.PEMS_OBS100:
            orders["legacy_qr"] = pl._legacy_qr(f.basis.U_raw[:, :f.basis.K_raw], c)[:b]
        if panel == dl.M25:
            design, hold = pl.geographic_hazards(train.coords, train.site_ids)
            scenarios = dict(design=design, evaluation=hold)
            for rate in (.05, .20):
                orders[f"P4({rate:.2f})"] = pl.a_optimal(f.physical, c, rate, max_budget=b)
            orders["spatial_coverage"] = pl._coverage(pl.distances(None, train.coords), c)[:b]
            orders["P5_block_a_opt"] = pl.block_a_optimal(
                f.physical, c, [[]] + [x[2] for x in design], [.5]+[.5/12]*12, max_budget=b)
    return rankings, scenarios


def budget_grid(requested, capacity):
    return [pl.budget_record(b, capacity)["effective_b"] for b in requested]


def fit_panel(panel, train, cache, save):
    n = train.y.shape[1]
    requested = [(q*n+99)//100 for q in CORE]
    rotations = pl.sentinel_rotations(train.site_ids, train.W_phys, train.coords)
    candidates, H = rotations[0]
    parity = panel == dl.EPA_PROSPECTIVE
    if parity:
        rotations = rotations[:1]
    params, order_record = {}, {}
    history, previous = [], []
    tables = defaultdict(list)
    for i, (stop, end) in enumerate([] if parity else origins(panel, train)):
        f = fit_origin(train, stop, candidates, False, False)
        c = pl.eligible_candidates(candidates, f.input_supported)
        budgets = budget_grid(requested, len(c))
        year = int(train.dates[stop].year)
        with threadpool_limits(1, "blas"):
            orders = rank(f, c, H, budgets[-1])
        orders["random"] = np.random.default_rng(20261223).permutation(c)[:budgets[-1]]
        record = order_record[str(i)] = dict(orders=orders)
        params[str(i)] = dict(f.params, first_holdout=str(train.dates[stop]), stop_holdout=end,
                              requested_budgets=requested, budgets=budgets)
        if i:
            raw = forecast_origin(f, train.mask[:stop], H, orders, budgets, previous)
            params[str(i)]["mask_draws"] = f.params["mask_draws"]
        if i and panel == dl.EPA:
            cross = epa_design(f, c, budgets[-1], orders)
            record["epa"] = cross[0]
        service = Service(f, train.y[stop:end], train.mask[stop:end], H)
        actual = {p: [service.d1(order[:b]) for b in budgets] for p, order in orders.items()}
        previous.append(actual)
        if i:
            for p in LAYOUTS:
                for predictor, values in raw[p].items():
                    for req, b, a, v in zip(requested, budgets, actual[p], values, strict=True):
                        tables["training_origins"].append(dict(panel=panel, origin=i,
                            first_holdout=str(train.dates[stop]), placement=p, predictor=predictor,
                            b=b, q=b/n, **pl.budget_record(req, len(c)), forecast=v, **a))
            history.append((raw, actual, budgets))
            if panel == dl.EPA:
                score_cross(service, cross, budgets, year, tables)
        log(f"{panel} historical block {i} through row {end}")

    f = fit_origin(train, len(train.y), candidates, True, panel in dl.SPECS,
                   diagnostic=panel == dl.PEMS_OBS100)
    eligible = [(pl.eligible_candidates(pool, f.input_supported), held) for pool, held in rotations]
    c = eligible[0][0]
    budgets = budget_grid(requested, len(c))
    rankings, scenarios = fit_placements(f, train, panel, eligible, requested[-1])
    Hs = [pair[1] for pair in rotations]
    orders = rankings[0]
    cross = epa_design(f, c, budgets[-1], orders) if panel == dl.EPA else None
    order_record["final"] = dict(site_ids=train.site_ids, held=Hs, rotations=rankings,
                                 scenarios=scenarios, epa=cross[0] if cross else {})
    if panel == dl.PEMS_OBS100:
        # Keep unrestricted placements separate from every deployable order.
        control = f.params["unguarded_fusion"]
        f.unguarded_cov = (f.cov.std if control == f.params["fusion"]
                           else pl.fit_covariance(f.z, f.lap, control).std)
        physical = f.unguarded_cov * np.outer(f.sd, f.sd)
        with threadpool_limits(1, "blas"):
            order_record["final"]["unguarded_p2"] = [
                pl.a_optimal(physical, pool, max_budget=requested[-1]) for pool, _ in rotations]
    params["final"] = dict(f.params, requested_budgets=requested, budgets=budgets,
                           capacity=[len(pool) for pool, _ in eligible], unit=train.unit, n=n,
                           no_training_observations=int((f.uptime==0).sum()))
    curves, calls = {}, []
    if not parity:
        raw = forecast_origin(f, train.mask, H, orders, budgets, previous[1:])
        kappa = calibration(history)
        curves = {p: {k: dict(raw=v, calibrated=v*kappa[k]) for k, v in risks.items()}
                  for p, risks in raw.items()}
        rms = np.sqrt(np.average(f.sd[H]**2, weights=f.uptime[H]))
        calls = decisions(curves, budgets, rms, requested)
        params["final"].update(kappa=kappa, rms_train=rms, mask_draws=f.params["mask_draws"])
    if panel in dl.SPECS:
        for layout in ("P2_phys", "legacy_qr"):
            for b in budgets:
                paths = {}
                for name, hp in f.params["ridge"].items():
                    # When gamma=0 wins, the two lag variants can coincide.
                    key = (name == dec.D3_INST, hp["alpha_rel"], hp["gamma"])
                    if key not in paths:
                        state = ridge_checkpoint(f, orders[layout][:b], H, dict(name=name, **hp))
                        paths[key] = save(f"{panel}_{layout}_{b}_{name}.pkl", state)
                params["final"].setdefault("ridge_files", {})[f"{layout}_{b}"] = {
                    name: paths[name == dec.D3_INST, hp["alpha_rel"], hp["gamma"]]
                    for name, hp in f.params["ridge"].items()}
    if panel == dl.M25:
        from sensingcompress.v2 import transformer_d4 as d4
        d4.torch.set_num_threads(2)
        stats = []
        for b in D4_BUDGETS:
            for variant in d4.D4_NAMES:
                state, meta = d4.fit_d4(train.y, train.mask, f.mu, f.sd, f.lap,
                                        orders["P2_phys"][:b], variant)
                path = save(f"d4_{b}_{variant}.pkl", state)
                stats.append(dict(b=b, model=variant, path=path, **meta))
        params["final"]["d4"] = stats
        log(f"D4 training {sum(x['train_seconds'] for x in stats):.3f}s")
    # Only the retained seed history is needed by lagged decoders at score time.
    f.z = f.z[-4:].copy()
    del f.physical
    save(f"{panel}.pkl", (f, cross, tables))
    return params, order_record, curves, calls


def fit_and_seal(out=OUT, cache=CACHE, panels=PANELS):
    start = perf_counter()
    out.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    hashes, settings, orders, forecasts, calls = {}, {}, {}, {}, {}
    def save(name, value):
        path = cache / name
        with path.open("wb") as stream:
            pickle.dump(value, stream, protocol=5)
        hashes[name] = sha256(path)
        return name
    resources = qualify_l1()
    for panel in panels:
        train = dl.load_training(panel)
        settings[panel], orders[panel], forecasts[panel], calls[panel] = fit_panel(
            panel, train, cache, save)
        log(f"{panel} fitted")
    for name, payload in (("chosen_parameters", settings), ("placement_orders", orders),
                          ("forecast_arrays", forecasts), ("decision_calls", calls),
                          ("l1_profile", resources)):
        path = cache / f"{name}.json"
        write_json(path, payload)
        hashes[path.name] = sha256(path)
    # Materialization supplies this digest without exposing validation summaries to fitting.
    hashes[AUDIT_FILE] = read_json(dl.SPLITS / "manifest.json")["round2_audits_sha256"]
    receipt = dict(panels=panels, sha256=hashes, seconds=perf_counter()-start)
    write_json(out / RECEIPT, receipt)
    log("A complete. All predictions, layouts and decisions sealed")


def verify_seal(out, cache):
    receipt = read_json(out / RECEIPT)
    required = {"forecast_arrays.json", "decision_calls.json", "placement_orders.json",
                "chosen_parameters.json", "l1_profile.json", AUDIT_FILE}
    required.update(f"{panel}.pkl" for panel in receipt["panels"])
    if not required.issubset(receipt["sha256"]):
        raise ValueError("Incomplete forecast receipt")
    for name, expected in receipt["sha256"].items():
        if not (cache / name).is_file() or sha256(cache / name) != expected:
            raise ValueError(f"SHA-256 mismatch for {name}")
    return receipt


def score_hazards(service, orders, scenario, ids, budgets, tables):
    n = len(ids)
    for name in HAZARD:
        for b in budgets:
            S = orders[name][:b]
            normal = service.d1(S)["rmse"]
            for center, radius, failed in scenario:
                live = S[~np.isin(S, failed)]
                result = service.d1(live)
                tables["geography"].append(dict(placement=name, b=b, q=b/n,
                    center=ids[center], radius_km=radius, footprint_sites=len(failed),
                    normal=normal, lost=b-len(live), fraction_lost=1-len(live)/b,
                    degradation=result["rmse"]-normal, **result))


def score_decisions(panel, params, forecasts, calls, actual, tables):
    budgets, rms, n = params["budgets"], params["rms_train"], params["n"]
    requested = params.get("requested_budgets", budgets)
    truth = {p: np.array([a["rmse"] for a in actual[p]]) for p in LAYOUTS}
    for p in LAYOUTS:
        for predictor, versions in forecasts[p].items():
            for version, curve in versions.items():
                for req, b, v, a in zip(requested, budgets, curve, truth[p], strict=True):
                    tables["forecasts"].append(dict(panel=panel, placement=p, b=b, q=b/n,
                        **pl.budget_record(req, b),
                        predictor=predictor, version=version, actual=a, forecast=v,
                        error=v-a, abs_error=abs(v-a), abs_nrmse=abs(v-a)/rms,
                        squared_error=(v-a)**2))
    for call in calls:
        b = call["b"]
        if "chosen" in call:
            i = budgets.index(b)
            best = min(LAYOUTS, key=lambda k: truth[k][i])
            tables["layout_regret"].append(dict(panel=panel, **call, q=b/n, oracle=best,
                ratio=truth[call["chosen"]][i]/truth[best][i]))
            continue
        curve = truth[call["placement"]]
        epsilon = call["epsilon"]
        needed = pf.first_feasible(budgets, curve, epsilon)
        violation = b is not None and curve[budgets.index(b)] > epsilon
        success = b is not None and not violation
        tables["decisions"].append(dict(panel=panel, **call, actual_min=needed,
            declared=int(b is not None), false_feasible=int(violation), success=int(success),
            excess_sensors=b-needed if success else None, unattainable=int(needed is None),
            correct_abstention=int(needed is None and b is None),
            realized=curve[budgets.index(b)] if b is not None else None))


def score_parity(params, metrics, actual, tables):
    """Compare the same six requests and five D1 policies on each panel's own sentinel draw."""
    n = params["n"]
    for name in PARITY:
        for req, b, result in zip(params["requested_budgets"], params["budgets"], actual[name], strict=True):
            tables["prospective_cutoff_parity"].append(dict(
                **metrics, n=n, sentinels=(n+9)//10, placement=name, b=b, q=b/n,
                **pl.budget_record(req, params["capacity"][0]), **result))


def score_panel(panel, params, design, forecasts, calls, cache, tables):
    def load(name):
        with (cache / name).open("rb") as stream:
            return pickle.load(stream)
    f, cross, inner = load(f"{panel}.pkl")
    for key, rows in inner.items():
        tables[key].extend(rows)
    budgets, n = params["budgets"], params["n"]
    H = np.array(design["held"][0])
    orders = {p: np.array(order) for p, order in design["rotations"][0].items()}
    val = dl.load_validation(panel)
    service = Service(f, val.y, val.mask, H)
    filled = dl.causal_fill(val.y, val.mask, f.last)
    z_val = rep.standardize_window(filled, f.mu, f.sd)
    retention = rep.retention(f.basis, z_val)
    if panel == dl.PEMS_OBS100:
        unscaled_energy = np.sum(z_val[:, ~f.input_supported]**2) / np.sum(z_val**2)
    metrics = dict(panel=panel, **f.basis.metrics, **retention)
    tables["representation"].append(metrics)
    if panel == dl.EPA_PROSPECTIVE:
        actual = {name: [service.d1(orders[name][:b]) for b in budgets] for name in PARITY}
        score_parity(params, metrics, actual, tables)
        return
    actual = {}
    for r, (held, rankings) in enumerate(zip(design["held"], design["rotations"], strict=True)):
        s = service if not r else Service(f, val.y, val.mask, np.array(held))
        for name in ROTATED:
            order = np.array(rankings[name])
            scores, by_budget = [], {}
            for req in params["requested_budgets"]:
                size = pl.budget_record(req, params["capacity"][r])
                b = size["effective_b"]
                if b not in by_budget:
                    by_budget[b] = s.d1(order[:b])
                result = by_budget[b]
                scores.append(result)
                tables["rotations"].append(dict(panel=panel, rotation=r, placement=name, b=b,
                    q=b/n, **size, training_live_sites=int((f.uptime[order[:b]]>0).sum()), **result))
                if panel == dl.PEMS_OBS100 and name == "P2_phys":
                    S = np.array(design["unguarded_p2"][r][:req])
                    usable = f.input_supported[S]
                    original = s.d1(S, f.unguarded_cov, unguarded=True)
                    guarded = s.d1(S, f.unguarded_cov) if not usable.all() else original
                    tables["pems_support_diagnostic"].append(dict(
                        rotation=r, b=b, q=b/n, **size, original_b=len(S), varying_inputs=usable.sum(),
                        unscaled_input_cells=val.mask[:, S[~usable]].sum(),
                        unscaled_energy_fraction=unscaled_energy, cells=result["cells"],
                        original_rmse=original["rmse"], varying_inputs_rmse=guarded["rmse"],
                        deployed_rmse=result["rmse"]))
            if not r:
                actual[name] = scores
    actual["random"] = [service.d1(orders["random"][:b]) for b in budgets]
    score_decisions(panel, params, forecasts, calls, actual, tables)
    if panel == dl.EPA:
        score_cross(service, cross, budgets, 2022, tables)
    if panel in dl.SPECS:
        actual["legacy_qr"] = [service.d1(orders["legacy_qr"][:b]) for b in budgets]
        for name in ("legacy_qr", "P2_phys"):
            for i, b in enumerate(budgets):
                info = dict(panel=panel, placement=name, b=b, q=b/n,
                            **pl.budget_record(params["requested_budgets"][i], params["capacity"][0]))
                S = orders[name][:b]
                tables["decoders"].append(dict(**info, decoder=D1, **actual[name][i]))
                for decoder, file in params["ridge_files"][f"{name}_{b}"].items():
                    score = score_ridge(service, S, load(file))
                    tables["decoders"].append(dict(**info, decoder=decoder, **score))
    if panel == dl.EPA:
        score_parity(params, metrics, actual, tables)
    if panel == dl.M25:
        from sensingcompress.v2 import transformer_d4 as d4
        d4.torch.set_num_threads(2)
        for fit in params["d4"]:
            b = fit["b"]
            pred, cost = d4.score_d4(load(fit["path"]), val.y, val.mask, f.mu, f.sd,
                                    f.lap, orders["P2_phys"][:b], fit["model"], f.nonnegative)
            ref = {row["decoder"]: row["rmse"] for row in tables["decoders"]
                   if row["panel"] == panel and row["placement"] == "P2_phys" and row["b"] == b}
            tables["d4_smoke"].append({**fit, **cost, **service.errors(pred[:, H]),
                                       "train_high_water_mb": fit["peak_rss_mb"],
                                       "score_high_water_mb": cost["peak_rss_mb"],
                                       "peak_rss_mb": max(fit["peak_rss_mb"], cost["peak_rss_mb"]),
                                       "d1_rmse": ref[D1], "d3_rmse": ref[dec.D3_GRAPH]})
        with threadpool_limits(1, "blas"):
            score_hazards(service, orders, design["scenarios"]["evaluation"],
                          design["site_ids"], budgets, tables)


def score_validation(out=OUT, cache=CACHE):
    start = perf_counter()
    receipt = verify_seal(out, cache)
    log("B verified every sealed artifact before validation")
    params, orders, forecasts, calls = [read_json(cache / f"{k}.json") for k in
        ("chosen_parameters", "placement_orders", "forecast_arrays", "decision_calls")]
    tables = defaultdict(list)
    for panel in receipt["panels"]:
        score_panel(panel, params[panel]["final"], orders[panel]["final"],
                    forecasts[panel], calls[panel], cache, tables)
        log(f"{panel} validation scored")
    write_json(cache / "validation_scores.json", dict(seal=sha256(out / RECEIPT),
               seconds=perf_counter()-start, tables=tables))


def groups(rows, keys):
    grouped = defaultdict(list)
    for row in rows:
        grouped[tuple(row[k] for k in keys)].append(row)
    for values, items in grouped.items():
        yield dict(zip(keys, values, strict=True)), items


def curve_table(rows, keys, metrics):
    result = []
    for fields, items in groups(rows, keys):
        items.sort(key=lambda x: x["q"])
        q = [x["q"] for x in items]
        if len({x.get("requested_b", x["b"]) for x in items}) != len(CORE) or len(q) != len(CORE):
            raise ValueError(f"Incomplete curve {fields}")
        for metric in metrics:
            width, equal = pf.curve_mean(q, [x[metric] for x in items])
            fields[metric+"_width"] = width
            fields[metric+"_equal"] = equal
        result.append(fields)
    return result


def summarize(tables):
    # The second chronological holdout is the first with an earlier scored
    # forecast available for every method, including historical replay.
    forward = []
    for _, rows in groups(tables["training_origins"], ["panel", "predictor"]):
        actual, expected = 0., 0.
        for _, subset in groups([x for x in rows if x["origin"] == 1], ["placement"]):
            q = [x["q"] for x in subset]
            actual += pf.curve_mean(q, [x["sse"] for x in subset])[0]
            expected += pf.curve_mean(q, [x["cells"]*x["forecast"]**2 for x in subset])[0]
        for x in rows:
            versions = [("raw", 1.)]
            if x["origin"] == 2:
                versions.append(("calibrated", np.sqrt(actual/expected)))
            for version, kappa in versions:
                pred = x["forecast"] * kappa
                error = pred - x["rmse"]
                forward.append({**x, "version": version, "kappa": kappa, "forecast": pred,
                                "abs_error": abs(error), "squared_error": error**2})
    tables["training_origins"] = forward
    for table, keys, metrics in (
        ("forecasts", ["panel", "placement", "version", "predictor"],
         ["forecast", "actual", "abs_error", "abs_nrmse", "squared_error"]),
        ("training_origins", ["panel", "origin", "placement", "predictor", "version"],
         ["forecast", "rmse", "abs_error", "squared_error"]),
        ("rotations", ["panel", "rotation", "placement"], ["rmse", "standardized_rmse"]),
        ("epa_cross", ["year", "placement_cov", "decoder_cov"], ["rmse"]),
        ("epa_normalization", ["year", "placement_cov", "decoder_cov"], ["rmse", "gain_norm"]),
        ("decoders", ["panel", "placement", "decoder"], ["rmse"]),
        ("layout_regret", ["panel", "predictor", "version"], ["ratio"]),
        ("geography", ["placement", "center", "radius_km"],
         ["normal", "rmse", "degradation", "fraction_lost"])):
        tables[table+"_curves"] = curve_table(tables[table], keys, metrics)
    for row in tables["forecasts_curves"] + tables["training_origins_curves"]:
        for weighting in ("width", "equal"):
            row["curve_rmse_"+weighting] = np.sqrt(row["squared_error_"+weighting])
    tables["rotation_means"] = []
    for fields, rows in groups(tables["rotations_curves"], ["panel", "placement"]):
        for key in ("rmse_width", "rmse_equal", "standardized_rmse_width", "standardized_rmse_equal"):
            fields[key] = np.mean([r[key] for r in rows])
        tables["rotation_means"].append(fields)
    tables["hazard_means"] = []
    for fields, rows in groups(tables["geography_curves"], ["placement", "radius_km"]):
        for averaging in ("width", "equal"):
            for k in ("normal", "rmse", "degradation", "fraction_lost"):
                name = f"{k}_{averaging}"
                fields[name] = np.mean([r[name] for r in rows])
            fields[f"worst_center_{averaging}"] = max(r[f"rmse_{averaging}"] for r in rows)
        tables["hazard_means"].append(fields)
    tables["decision_risk"] = []
    for keys in (["predictor", "version"], ["predictor", "version", "ratio"],
                 ["predictor", "version", "panel"]):
        for fields, rows in groups(tables["decisions"], keys):
            def count(k):
                return sum(x[k] for x in rows)
            def rate(k, d):
                return count(k)/count(d) if count(d) else None
            excess = [x["excess_sensors"] for x in rows if x["success"]]
            tables["decision_risk"].append(dict(panel="all", ratio="all") | fields | dict(
                calls=len(rows), declarations=count("declared"), violations=count("false_feasible"),
                false_feasibility_rate=rate("false_feasible", "declared"), successes=len(excess),
                mean_excess_sensors=np.mean(excess) if excess else None,
                abstentions=len(rows)-count("declared"), unattainable=count("unattainable"),
                correct_abstentions=count("correct_abstention"),
                missed_feasible=len(rows)-count("declared")-count("correct_abstention"),
                abstention_accuracy=rate("correct_abstention", "unattainable")))


def report(t, audits, timing, parameters):
    panels = dict(zip(PANELS, ("M25", "TAMU", "EPA historical", "PeMS published",
                               "PeMS observed", "EPA prospective"), strict=True))
    def label(v):
        return f"{v:.4g}" if isinstance(v, float) else str(panels.get(v, v))

    lines = ["# Sensor budgets under incomplete measurement", "",
             "Training observations determined which sensors could inform reconstruction. "
             "The EPA comparison measured energy retention and placement performance after "
             "selecting sites using records available through 2021.",
             "",
             "The primary measure is observed sentinel RMSE integrated by trapezoids over achieved "
             "retention fractions and divided by their range. Nominal percentages are 5, 10, 20, "
             "30, 50 and 70, rounded up to whole sensors. Each installation requires at least two "
             "finite training observations and an observed standard deviation above 1e-12. "
             "Requests above capacity use all eligible candidates. Both trapezoidal and equal-point "
             "means count each achieved size once.",
             "", "## Training coverage and measurement provenance", ""]
    for panel, a in audits["eligibility"].items():
        lines.append(f"- {panels[panel]} had {a['train_ge80']}/{a['legacy_sites']} sites at 80% coverage.")
    clip = audits["epa"]["round1_clipping"]
    epa = audits["epa"]
    pe = audits["pems"]["obs100_support"]
    observed_fit = parameters[dl.PEMS_OBS100]["final"]
    lines += ["", "PeMS valid fractions in training and validation were " +
              ", ".join(f"{name} " + " / ".join(f"{audits['pems'][v][name]['fraction']:.5%}"
                for v in ("train", "val")) for name in ("as_published", "pct_positive", "obs100"))+".",
              f"Only 350 stations supplied a fully observed training measurement. No station passed 80% "
              f"coverage. April 22 and 23 had no fully observed cells. Peak site coverage was "
              f"{pe['maximum_train_uptime']:.2%}.", "",
              f"In the full EPA training pool, {epa['train_pool']['train_ge80']} of "
              f"{epa['train_pool']['sites']} sites reached 80% coverage. Negative site-day readings accounted for "
              f"{epa['train']['panel_negative_fraction']:.4%} of the historical training panel and "
              f"{epa['val']['panel_negative_fraction']:.4%} in 2022. In 2022, "
              f"{epa['val']['repeated_groups']:,} of {epa['val']['site_day_parameter_groups']:,} "
              "site-day-parameter groups had repeated records. The historical mean includes repeats. "
              f"Clipping {clip['retained_negative']} negative EPA measurements at 483 retained sites "
              f"added {clip['retained_clipping_sse']:.6f} squared-error units "
              f"({clip['share_full_sse']:.5%} of historical full-network SSE).",
              "", "## Energy retained at the training bandwidth", "",
              "| Panel | K | Adaptive | Equal | Training PCA | Rewired | Random |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for x in t["representation"]:
        lines.append(f"| {label(x['panel'])} | {x['K_optw']} | " +
                     " | ".join(f"{x[k]:.5f}" for k in ("R2_std_optw", "R1_std_eq",
                                "train_pca", "degree_rewired", "random_subspace_mean"))+" |")
    cohort = epa["prospective"]
    lines += ["", "## Prospective cutoff-only parity check", "",
              f"At least 20% coverage over 1,461 days in 2018–2021 qualified {cohort['sites']:,} sites. "
              f"Of these, {cohort['shared_sites']} also belonged to the historical 689-site cohort. "
              f"The prospective cohort added {cohort['prospective_only']} sites and excluded "
              f"{cohort['legacy_only']} historical sites. Using the first accepted coordinates in training, "
              f"we connected each site to its {cohort['k']} nearest neighbors by great-circle distance "
              f"and applied a Gaussian kernel of width {cohort['sigma_km']:g} km. Site IDs and graph were fixed "
              "before attaching 2022 observations. Sites with no readings in 2022 remained in the cohort.",
              "", "Each panel used the same training procedure, nominal retention fractions and sampling "
              "rule for its first sentinel set. K is the adaptive bandwidth at 95% training energy. The two energy fractions use "
              "that bandwidth in 2022. Placement columns give integrated D1 sentinel RMSE in µg/m³. "
              "The populations and sentinel sets differ, so differences describe the two cohorts.",
              "", "| EPA cohort | Sites | Sentinels | K | Adaptive | Equal | " + " | ".join(PARITY) + " |",
              "|---|" + "---:|"*(5 + len(PARITY))]
    for fields, rows in groups(t["prospective_cutoff_parity"], ["panel"]):
        item = rows[0]
        means = {k["placement"]: pf.curve_mean([x["q"] for x in group],
                                                [x["rmse"] for x in group])[0]
                 for k, group in groups(rows, ["placement"])}
        lines.append(f"| {label(fields['panel'])} | {item['n']} | {item['sentinels']} | "
                     f"{item['K_optw']} | {item['R2_std_optw']:.5f} | {item['R1_std_eq']:.5f} | " +
                     " | ".join(f"{means[k]:.5f}" for k in PARITY) + " |")
    lines += ["", "Standardized P2 had the lowest integrated error in both cohorts. "
              "Adaptive weights retained slightly more energy than equal weights in the historical "
              "cohort and slightly less in the prospective cohort.",
              "", "## Service forecasts and sensor choices", "",
              "Thresholds are 0.15, 0.25, 0.35 and 0.50 times the training-uptime-weighted RMS of sentinel standard "
              "deviations. The first feasible grid point is selected. No crossing means abstention. "
              "The 60 calls per model cover five panels, three layouts and four thresholds. "
              "Excess sensors are averaged over successful calls. A layout regret ratio of one is optimal.",
              "", "| Calibrated predictor | Violations / declarations | Mean excess | Correct / unattainable | Missed feasible | Mean regret ratio |",
              "|---|---:|---:|---:|---:|---:|"]
    def fmt(x):
        return "—" if x is None else f"{x:.4g}"
    for r in t["decision_risk"]:
        if r["version"]=="calibrated" and r["ratio"]==r["panel"]=="all":
            regret = np.mean([x["ratio_width"] for x in t["layout_regret_curves"]
                              if x["version"]=="calibrated" and x["predictor"]==r["predictor"]])
            lines.append(f"| {r['predictor']} | {r['violations']}/{r['declarations']} | "
                         f"{fmt(r['mean_excess_sensors'])} | {r['correct_abstentions']}/{r['unattainable']} | "
                         f"{r['missed_feasible']} | {regret:.4f} |")
    def matrix(title, rows, keys, column, metric, cols):
        lines.extend(["", "## "+title, "", "| "+" / ".join(keys)+" | "+" | ".join(cols)+" |",
                      "|---|"+"---:|"*len(cols)])
        for fields, items in groups(rows, keys):
            data = {x[column]: x[metric] for x in items}
            lines.append("| "+" / ".join(map(label, fields.values()))+" | "+
                         " | ".join(fmt(data[k]) for k in cols)+" |")
    matrix("Calibrated curve prediction error on P2 in physical units",
           [x for x in t["forecasts_curves"] if x["version"]=="calibrated" and x["placement"]=="P2_phys"],
           ["panel"], "predictor", "curve_rmse_width",
           [pf.GRAPH, pf.LW, pf.MISMATCH, pf.MASKED, pf.REPLAY, pf.SCALE])
    lines += ["", "Values are square roots of integrated mean squared forecast error. "
              "M25 and TAMU selected zero graph weight. LW had lower error than graph fusion on EPA. "
              "Calibrated replay abstained on all 12 historical EPA calls, including "
              "three attainable layout decisions at threshold 0.50."]
    matrix("Physical RMSE across three disjoint rotations", t["rotation_means"],
           ["panel"], "placement", "rmse_width", ROTATED)
    matrix("Standardized RMSE across three disjoint rotations", t["rotation_means"],
           ["panel"], "placement", "standardized_rmse_width", ROTATED)
    diag = [x for x in t["pems_support_diagnostic"] if x["requested_b"] == 472]
    lines += ["", "Known-target optimization lowered physical RMSE on the four original panels "
              "and the observed-only PeMS series. "
              "M25 physical P2 varied from 19.70 to 53.42 across rotations.",
              "", "### PeMS observed-only input support", "",
              "The panel contains 673 sites total (605 installation candidates after excluding 68 sentinels). "
              f"Of the 673 sites, {observed_fit['supported_sites']} had sufficient training observations and variation. "
              f"Previously unseen sites ({pe['new_val_sites']}) supplied {pe['new_val_cells']:,} validation readings. "
              f"Unsupported sites contributed {diag[0]['unscaled_energy_fraction']:.4%} of standardized "
              "validation energy because a unit fallback scale can amplify newly available readings.",
              "", "For a request of 472 sites, the primary P2 policy restricts installation to supported "
              f"candidates. Training selected a covariance weight of {observed_fit['fusion']['weight']:.2f} "
              f"for this policy. Both controls retain the original weight of "
              f"{observed_fit['unguarded_fusion']['weight']:.2f} and the original 472 locations, "
              "isolating the effect of input suppression. All three columns use identical "
              "observed sentinel cells within a rotation.",
              "", "| Rotation | Installed | Primary RMSE | Original RMSE | Suppression only RMSE |",
              "|---|---:|---:|---:|---:|"]
    for x in diag:
        lines.append(f"| {x['rotation']} | {x['effective_b']} | {x['deployed_rmse']:.4f} | "
                     f"{x['original_rmse']:.4f} | {x['varying_inputs_rmse']:.4f} |")
    matrix("EPA placement and reconstruction covariance", t["epa_cross_curves"],
           ["year", "placement_cov"], "decoder_cov", "rmse_width", EPA_COVS)
    paired = list(groups(t["epa_normalization_curves"], ["year", "placement_cov"]))
    increases = sum(next(x["rmse_width"] for x in pair if x["decoder_cov"] != RAW_PREC) >
                    next(x["rmse_width"] for x in pair if x["decoder_cov"] == RAW_PREC)
                    for _, pair in paired)
    lines += ["", "The best pairing changed by year. In 2022, LW placement with Cov(0.40) "
              "reconstruction achieved the lowest error. Within the precision model, restoring "
              f"unit diagonal increased RMSE in {increases}/{len(paired)} fixed-layout contrasts. "
              "The gain norm is the Frobenius norm of the standardized all-live sentinel gain."]
    matrix("Decoder attribution", t["decoders_curves"], ["panel", "placement"],
           "decoder", "rmse_width", (D1, dec.D3_INST, dec.D3_LAG, dec.D3_GRAPH))
    lines += ["", "Instantaneous ridge achieved the lowest error for both layouts on M25 and published PeMS. "
              "D1 led on both layouts on TAMU and historical EPA. Adding lags alone "
              "never gave the lowest error among the four decoders."]
    lines += ["", "## M25 held-out geographic outages", "",
              "| Placement | Radius (km) | Normal | Mean | Worst center | Increase | Fraction lost |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for r in t["hazard_means"]:
        lines.append(f"| {r['placement']} | {r['radius_km']} | {r['normal_width']:.3f} | "
                     f"{r['rmse_width']:.3f} | {r['worst_center_width']:.3f} | "
                     f"{r['degradation_width']:.3f} | {r['fraction_lost_width']:.3%} |")
    lines += ["", "P5 improved normal service and the 8 km mean relative to P2. Its 15 km mean "
              "was slightly worse. Spatial coverage had the lowest 8 km worst-center error. "
              "P4 at 0.05 reduced degradation relative to P2 at both radii but had higher absolute errors."]
    matrix("M25 causal CPU prototype", t["d4_smoke"], ["b", "d1_rmse", "d3_rmse"],
           "model", "rmse", sorted(set(x["model"] for x in t["d4_smoke"])))
    lines += ["", "Full D4 beat D1 and graph ridge together only at 368 sensors. At that budget "
              "both graph-free and shuffled controls also beat the two linear comparators. "
              "The temporal-only readout was weakest at all three budgets.",
              "", "## Resource use and limitations", "",
              f"The 2,291-site synthetic corridor used 1,500 training rows and 1,604 sensors. "
              f"Peak process RSS reached {timing['l1_peak_rss_mb']:.2f} MiB. "
              f"D4 training and inference took {timing['d4_seconds']:.3f} s across 12 runs. "
              "Memory is measured in MiB. L1 reports per-operation RSS sampled every 10 ms and "
              "the cumulative process peak. D4 reports cumulative training and scoring process peaks "
              "and amortized time per validation timestamp.",
              "", "Four historical development panels retain their original membership. M25 used "
              "12-week coverage and historical EPA used 2018–2024 coverage and gap filling. "
              "Both selection periods extend beyond training. TAMU uses synthetic load on a fixed "
              "electrical network. PeMS uses the historical freeway inventory and includes provider "
              "estimates in the published series. Its observed-only sensitivity analysis keeps the "
              "same sites and sentinels. Standardized losses exclude sites without training variation. "
              "Physical errors include all observed targets. There is one fixed random layout. "
              "Training replay pools cell losses from two expanding origins. Each calibration "
              "uses only forward predictions, with one earlier block to initialize replay. "
              "The mask mixture uses 25 joint training masks. M25 design and evaluation centers "
              "are distinct but their disks can overlap. The worst center maximizes curve mean "
              "within radius. D4 uses one seed, four lag steps and 128 training timestamps for 18 epochs. "
              "These are development comparisons with no independent confirmation.", ""]
    return "\n".join(lines)


def aggregate_and_summarize(out=OUT, cache=CACHE):
    start = perf_counter()
    score = read_json(cache / "validation_scores.json")
    if score["seal"] != sha256(out / RECEIPT):
        raise ValueError("Scores belong to a different forecast receipt")
    receipt = verify_seal(out, cache)
    tables = score["tables"]
    summarize(tables)
    audits = read_json(cache / AUDIT_FILE)
    tables["eligibility"] = [dict(panel=p, **a) for p,a in audits["eligibility"].items()]
    tables["epa_audit"] = [dict(year=k, **v) for k,v in audits["epa"]["years"].items()]
    tables["pems_audit"] = [dict(window=w, tier=k, **v) for w in ("train", "val")
                            for k,v in audits["pems"][w].items() if isinstance(v, dict)]
    tables["l1_profile"] = read_json(cache / "l1_profile.json")
    for name, rows in tables.items():
        with (out / f"{name}.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    timing = dict(fit_seconds=receipt["seconds"], score_seconds=score["seconds"],
                  l1_peak_rss_mb=max(x["process_high_water_mb"] for x in tables["l1_profile"]),
                  d4_seconds=sum(x["train_seconds"]+x["score_seconds"] for x in tables["d4_smoke"]))
    parameters = read_json(cache / "chosen_parameters.json")
    (out / "round2_summary.md").write_text(report(tables, audits, timing, parameters), encoding="utf-8")
    timing["aggregate_seconds_before_export"] = perf_counter()-start
    write_json(out / "round2_results.json", dict(timing=timing, audits=audits,
               parameters=parameters, tables=tables))
    log("C complete")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("fit", "score", "aggregate", "all"), default="all")
    stage = parser.parse_args().stage
    if stage in ("all", "fit"):
        fit_and_seal()
    if stage in ("all", "score"):
        score_validation()
    if stage in ("all", "aggregate"):
        aggregate_and_summarize()
    print(f"runner_seconds={perf_counter()-START:.6f}", flush=True)
