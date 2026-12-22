"""CPU pilot on four local training/validation panels."""
import os
import sys
from time import perf_counter

START = perf_counter()
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    os.environ["OPENBLAS_NUM_THREADS"] = "4"
    os.environ["OMP_NUM_THREADS"] = "1"

import csv
import json
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from itertools import islice
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from scipy.linalg import cho_factor, cho_solve
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from sensingcompress.v2 import placement as pl, prior_forecast as pf, representation as rep
from sensingcompress.v2.data_loading import M25, PEMS, SPECS, causal_fill, fit_window, load_dataset, load_training
from sensingcompress.v2.decoders import Decoder, conditional_predict, tune_decoders

OUT = ROOT / "workflow/03_diagnosis/batch_001_vertical_pilot_probes/results"
Q = (2, 5, 10, 15, 20, 30, 50, 70)
CORE = (5, 10, 20, 30, 50, 70)
LEGACY, P2, P4 = "legacy_unweighted_uk_qr", "graph_bayes_a_optimal", "fault_resilient_a_optimal"
FAULT_RATES = {LEGACY: None, P2: 0., "P4_p05": .05, "P4_p10": .10, "P4_p20": .20, "P4_p35": .35}
D1 = "D1_graph_reg_lmmse"
D3 = "D3_causal_st_graph_ridge"
TABLES = ("q1_q2_representation", "q3_prior_forecast", "q4_placement_comparison",
          "q4_decoder_comparison", "q5_fault_resilience")


def grid(n, primary):
    requested = {(n*q+99)//100: q/100 for q in Q}
    if primary:
        requested.update({b: b/n for b in (372, 492, 520)})
    core = set(requested) if primary else {(n*q+99)//100 for q in CORE}
    return dict(sorted(requested.items())), core


def prepare(train, mask, W, coords, nonnegative, budgets, *, scale_id=None, core=()):
    """Fit, tune and forecast. This function has no access to outer validation."""
    n = train.shape[1]
    candidates, sentinel = pl.sentinels(n)
    split = 3 * len(train) // 4
    fit, mu, scale = fit_window(train[:split], mask[:split])
    hold, valid = train[split:], mask[split:]
    zfit = (fit - mu) / scale
    zhold = (causal_fill(hold, valid, fit[-1]) - mu) / scale
    layers = rep.layers(zfit, W)
    start = perf_counter()
    w, best = rep.choose_weights(layers, zfit, zhold)
    layer_time = perf_counter() - start
    L = rep.combine(layers, w)
    start = perf_counter()
    params, scores = pl.tune_covariance(zfit, zhold, valid, scale, L, candidates, mu, nonnegative)
    cv_seconds = dict(weights=layer_time, covariance=perf_counter() - start)
    inner = pl.fit_covariance(zfit, L, params)
    model = Decoder("D1", fit, mu, scale, inner.std, L, nonnegative)
    lw = Decoder("D1", fit, mu, scale, inner.lw, L, nonnegative)
    factors = pf.drift_factors(model, lw, mask[:split], hold, valid, candidates, sentinel, budgets)
    hp, trials = tune_decoders(fit, mu, scale, inner.std, L, nonnegative, hold, valid, candidates)
    settings = dict(inner_stop=split, weights=w.tolist(), best_layer=best+1,
                    fusion=params, covariance_cv=scores, **factors,
                    decoder_params=hp, decoder_cv=trials, sentinel=sentinel.tolist())
    filled, mu, scale = fit_window(train, mask)
    basis = rep.fit_representation(filled, W, w, best)
    cov = pl.fit_covariance((filled-mu) / scale, basis.L, params)
    rankings = pl.orders(basis, cov, scale, W, coords, candidates)
    fault_orders = {}
    if scale_id == M25:
        physical = cov.std * scale[:, None] * scale
        fault_orders = {LEGACY: rankings[LEGACY][0], P2: rankings[P2][0], "P4_p20": rankings[P4][0]}
        for name, rate in FAULT_RATES.items():
            if name not in fault_orders:
                fault_orders[name] = pl.a_optimal(physical, candidates, p_fail=rate)
    for orders in (*rankings.values(), *fault_orders.values()):
        if not (np.sort(orders, axis=-1) == candidates).all():
            raise ValueError("Placement is not a candidate permutation")
    args = (filled, mu, scale, cov.std, basis.L, nonnegative)
    traffic = scale_id in (M25, PEMS)
    models = {
        D1: Decoder("D1", *args),
        "D0_legacy_log_lmmse" if traffic else "D0_raw_lmmse":
            Decoder("D0" if traffic else "D0_raw", *args),
        "D2_tikhonov": Decoder("D2", *args, hp["D2"]),
        D3: Decoder("D3", *args, hp["D3"]),
    }
    for b in core:
        models[D3].fit_ridge(rankings[LEGACY][0, :b])
    predicted = pf.forecast(cov, scale, mask, rankings, sentinel, budgets,
                            factors["kappa_graph"], factors["kappa_lw"])
    return SimpleNamespace(filled=filled, mu=mu, scale=scale, basis=basis, cov=cov,
                           fault_orders=fault_orders, models=models, cv_seconds=cv_seconds,
                           sentinel=sentinel, rankings=rankings, forecast=predicted, settings=settings)


class Service:
    """Score observed cells in three views without modifying predictions."""
    def __init__(self, dataset, fit):
        self.y = np.ascontiguousarray(dataset.Y_val_raw)
        self.mask = np.ascontiguousarray(dataset.mask_val)
        self.invalid = ~self.mask
        self.count = self.mask.sum(axis=0)
        self.held = fit.sentinel
        self.models = fit.models
        # Independent per-site transforms are reused for all D1 prefixes and outages.
        self.live = np.ascontiguousarray(self.mask.T)
        self.z = np.zeros(self.live.shape)
        np.subtract(self.y.T, fit.mu[:, None], out=self.z, where=self.live)
        self.z /= fit.scale[:, None]

    def score(self, selected, decoder=D1, nominal=None):
        model = self.models[decoder]
        if decoder == D1:
            pred = conditional_predict(model.cov, selected, self.z[selected].T, self.live[selected].T)
            pred = model.to_physical(pred)
        else:
            pred = model.predict(selected, self.y[:, selected], self.mask[:, selected])
        peak = pred.max()
        pred -= self.y
        pred[self.invalid] = 0.
        sse = np.einsum("ij,ij->j", pred, pred)
        other = np.ones(len(sse), dtype=bool)
        other[selected if nominal is None else nominal] = False
        return [(sse[v].sum() / self.count[v].sum(), self.count[v].sum(), peak)
                for v in (self.held, slice(None), other)]


def aggregate(samples, **fields):
    for view, values in zip(pf.VIEWS, np.transpose(samples, (1, 2, 0)), strict=True):
        mse, counts, peak = values
        p25, median, p75 = np.percentile(mse, [25, 50, 75])
        lo, mid, hi = np.percentile(np.sqrt(mse), [25, 50, 75])
        yield dict(**fields, view=view, repeats=len(mse), mean_cells=float(counts.mean()),
                   mse=float(mse.mean()), rmse=float(np.sqrt(mse.mean())),
                   mse_p25=p25, mse_median=median, mse_p75=p75,
                   rmse_p25=lo, rmse_median=mid, rmse_p75=hi,
                   max_prediction=float(peak.max()))


def comparisons(service, fit, grid_q, core, base):
    placement, decoder, scores = [], [], {}
    for method, orders in fit.rankings.items():
        for b, q in grid_q.items():
            fields = dict(**base, q=q, b=b, placement=method)
            runs = [service.score(order[:b]) for order in orders]
            rows = list(aggregate(runs, **fields, decoder=D1))
            placement.extend(rows)
            if method in (LEGACY, P2, P4):
                scores["P4_p20" if method == P4 else method, b] = runs[0]
            if method == LEGACY and b in core:
                decoder.extend(rows)
                for name in service.models:
                    if name != D1:
                        result = service.score(orders[0, :b], name)
                        decoder.extend(aggregate([result], **fields, decoder=name))
    return placement, decoder, scores


def forecast_errors(placement, fit):
    rows, curves = [], []
    scale = np.sqrt(np.mean(fit.scale**2))
    for method in fit.rankings:
        for view in pf.VIEWS:
            subset = [r for r in placement if r["placement"] == method and r["view"] == view]
            info = dict(scale_id=subset[0]["scale_id"], unit=subset[0]["unit"],
                        placement=method, view=view)
            q = np.array([r["b"]/len(fit.scale) for r in subset])
            actual = np.array([r["rmse"] for r in subset])
            predictions = np.array([fit.forecast[method, r["b"], view] for r in subset])
            for name, curve in zip(pf.PRIORS, predictions.T, strict=True):
                detail = dict(**info, predictor=name)
                errors = pf.curve_errors(q, curve, actual, scale)
                curves.append(dict(**detail, **errors))
                for r, pred in zip(subset, curve, strict=True):
                    rows.append(dict(**detail, q=r["q"], b=r["b"], predicted_rmse=pred,
                                     actual_rmse=r["rmse"], error=pred-r["rmse"], **errors))
    return rows, curves


def fault_stress(service, fit, grid_q, scores, d, base, pool):
    n = len(fit.scale)
    priorities = np.random.default_rng(20261226).random((20, n))
    distance = pl.distances(d.W_phys, d.coords)
    center = distance.sum(1).argmin()
    physical = fit.scale[:, None] * fit.cov.std * fit.scale
    rows = []
    for method, p_fail in FAULT_RATES.items():
        start = perf_counter()
        for b, q in grid_q.items():
            S = fit.fault_orders[method][:b]
            baseline = scores.get((method, b))
            if baseline is None:
                baseline = service.score(S)
            # Exact increase in trace upon deleting a single retained observation.
            factor = cho_factor(physical[np.ix_(S, S)])
            weights = cho_solve(factor, physical[S])
            leverage = np.einsum("ij,ij->i", weights, weights) / cho_solve(factor, np.eye(b)).diagonal()
            scenarios = dict(random=priorities[:, S].argsort(axis=1),
                             high_leverage=np.argsort(-leverage)[None, :],
                             geographic_cluster=distance[center, S].argsort()[None, :])
            # Independent solves share read-only observations. Keep the same
            # order of random realizations when reducing the squared errors.
            cases = [(scenario, orders, rate, (b*rate + 50)//100)
                     for scenario, orders in scenarios.items() for rate in (0, 10, 20, 30)]
            subsets = (np.delete(S, order[:lost]) for _, orders, _, lost in cases
                       if lost for order in orders)
            solved = pool.map(partial(service.score, nominal=S), subsets)
            for scenario, orders, rate, lost in cases:
                runs = list(islice(solved, len(orders))) if lost else [baseline] * len(orders)
                for i, row in enumerate(aggregate(runs, **base, q=q, b=b, placement=method,
                                                  p_fail=p_fail, decoder=D1, scenario=scenario,
                                                  outage=rate/100, n_failed=lost)):
                    normal = np.sqrt(baseline[i][0])
                    degradation = 0.0 if lost == 0 else row["rmse"] - normal
                    rows.append(dict(**row, normal_rmse=normal, degradation=degradation))
        print(f"M25 outages {method} {perf_counter()-start:.3f}s", flush=True)
    # Mark the accuracy versus post-outage tradeoff within each matched comparison.
    groups = {}
    for row in rows:
        key = tuple(row[k] for k in ("b", "scenario", "outage", "view"))
        groups.setdefault(key, []).append(row)
    for group in groups.values():
        for r in group:
            r["pareto"] = not any(x["normal_rmse"] <= r["normal_rmse"] and x["rmse"] <= r["rmse"]
                                  and (x["normal_rmse"], x["rmse"]) != (r["normal_rmse"], r["rmse"])
                                  for x in group)
    return rows


def summary(result):
    info = result["panels"]
    floor = result["white_noise"]
    q12, _, placements, decoders, faults = (result[k] for k in TABLES)
    lines = ["# Vertical pilot and cross-domain probes", "",
             "Chronological validation. Q1–Q2 report the dimensionless fraction of standardized signal "
             "energy retained across the full network. Q3–Q5 compare service errors at fixed sentinel "
             "sites in physical units. The service CSVs also report errors for the full network "
             "and the nominally unretained nodes at each budget. "
             "Random results average squared error across 20 permutations before taking the square root.",
             "", "## Representation and transfer", "",
             f"White noise gave apparent compressibility {floor['rho_supra']:.4f} "
             f"on the five-layer graph (floor {floor['floor']:.2f}) and {floor['rho_collapsed']:.4f} on physical nodes. "
             "The inner split compares 12 weight vectors at the equal-weight bandwidth fitted on its first 75%. "
             "Validation uses causal carry-forward and the full training adaptive bandwidth for every control.", "",
             "| Panel | K raw / equal std / adaptive std | Effective rank | d95 | Adaptive | Equal | Physical | Best single | Random |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in q12:
        lines.append("| {scale_id} | {K_raw} / {K_std} / {K_optw} | {d_eff:.2f} | {d95} | "
                     "{R2_std_optw:.6f} | {R1_std_eq:.6f} | {physical_only:.6f} | "
                     "{best_train_single_layer:.6f} | {random_subspace_mean:.6f} |".format(**r))
    counts = []
    for label, key in [("equal", "R1_std_eq"), ("physical", "physical_only"),
                       ("best single", "best_train_single_layer"), ("random", "random_subspace_mean")]:
        diff = np.array([r["R2_std_optw"] - r[key] for r in q12])
        counts.append(f"{label} {sum(diff > 0)}/{sum(diff == 0)}/{sum(diff < 0)}")
    lines += ["", "Adaptive wins/ties/losses against each control were " + ", ".join(counts) + ".",
              "", "## Pre-deployment forecasts for P2 placement", "",
              "The inner holdout calibrates graph and pure Ledoit–Wolf (LW) posterior variances separately "
              "against the same D1 sentinel errors. The LW self-calibration uses LW reconstruction errors "
              "for comparison only. All forecasts weight nodes by training uptime.", "",
              "| Panel | Selected fusion (weight, β) | kappa_graph | kappa_lw | kappa_lw_self |",
              "|---|---|---:|---:|---:|"]
    for k, panel in info.items():
        f = panel["fusion"]
        lines.append(f"| {k} | {f['fusion']} ({f['weight']:g}, {f['beta']:g}) | "
                     f"{panel['kappa_graph']:.6f} | {panel['kappa_lw']:.6f} | {panel['kappa_lw_self']:.6f} |")
    lines += ["", "Each cell gives curve MAE / RMSE / worst underestimate in physical units. "
              "The CSV also gives integrated absolute error normalized by the training RMS scale.", "",
              "| Panel | Graph | Covariance | Scale |", "|---|---:|---:|---:|"]
    better, worse = [], []
    for k in info:
        errors = [r for r in result["curve_errors"] if r["scale_id"] == k
                  and r["placement"] == P2 and r["view"] == "sentinel"]
        values = " | ".join("{mae:.5g} / {rmse:.5g} / {worst_underestimate:.5g}".format(**r) for r in errors)
        lines.append(f"| {k} | {values} |")
        if errors[0]["rmse"] < errors[1]["rmse"]:
            better.append(k)
        elif errors[0]["rmse"] > errors[1]["rmse"]:
            worse.append(k)
    lines += ["", f"Compared with independently calibrated LW, graph curve RMSE was lower on "
              f"{', '.join(better) or 'no panel'} and higher on {', '.join(worse) or 'no panel'}."]

    def means(rows, key, names):
        return " | ".join(f"{np.mean([r['rmse'] for r in rows if r[key] == name]):.4g}" for name in names)

    methods = list(dict.fromkeys(r["placement"] for r in placements))
    inactive = [k for k,p in info.items() if p["fusion"]["weight"] == 0]
    if inactive:
        lines += ["", f"Inner training selected pure Ledoit–Wolf on {', '.join(inactive)}. "
                  "Both priors coincide there, so the results cannot establish a graph contribution on those panels."]
    lines += ["", "## Mean validation RMSE across budgets", "",
              "D1 uses the inner training choice, including the possibility of zero graph weight. "
              "P1 uses energy-weighted QR, P2 uses posterior trace and P4 inflates observation noise "
              "at an assumed failure probability of 0.20.", "",
              "| Panel | Unit | Random | Degree | Spatial | Legacy | P1 | P2 | MI | P4 |",
              "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for k in info:
        rows = [r for r in placements if r["scale_id"] == k and r["view"] == "sentinel"]
        lines.append(f"| {k} | {rows[0]['unit']} | {means(rows, 'placement', methods)} |")
    placed = {(r["scale_id"], r["b"], r["placement"]): r["rmse"] for r in placements if r["view"] == "sentinel"}
    contrasts = []
    for control in ("random_mean", "physical_degree"):
        wins = [v < placed[k, b, control] for (k, b, method), v in placed.items() if method == P2]
        contrasts.append(f"{control} at {sum(wins)}/{len(wins)} budgets")
    lines += ["", "P2 had lower sentinel RMSE than " + " and ".join(contrasts) + ".",
              "", "Decoders share legacy QR locations. D0 uses log flow for traffic and raw units elsewhere. "
              "M25 uses all 11 budgets and each other panel uses six.", "",
              "| Panel or M25 budget | D0 | D1 | D2 | D3 |", "|---|---:|---:|---:|---:|"]
    for k in [*info, 372, 492, 520]:
        rows = [dict(r, code=r["decoder"][:2]) for r in decoders if r["view"] == "sentinel"
                and (r["scale_id"] == k or (r["scale_id"] == M25 and r["b"] == k))]
        lines.append(f"| {k} | {means(rows, 'code', ['D0','D1','D2','D3'])} |")
    peak = max((r for r in decoders if r["scale_id"] == M25 and r["view"] == "sentinel"
                and r["decoder"].startswith("D0")), key=lambda r:r["rmse"])
    decoded = {(r["scale_id"], r["b"], r["decoder"]): r["rmse"] for r in decoders if r["view"] == "sentinel"}
    wins = [v < decoded[k, b, D1] for (k, b, model), v in decoded.items() if model == D3]
    lines += ["", f"D3 beat D1 at {sum(wins)}/{len(wins)} matched budgets. "
              "M25's largest D0 sentinel RMSE was {rmse:,.2f} at {b} sensors. "
              "The maximum predicted flow across all nodes there was {max_prediction:,.0f} vehicles "
              "per 15 minutes.".format(**peak)]
    lines += ["", "## M25 accuracy–redundancy Pareto frontier", "",
              "Mean sentinel RMSE over 11 budgets in vehicles per 15 minutes. Each 30% outage cell gives "
              "post-outage RMSE / increase over normal service / number of budgets on the frontier. "
              "At each budget, a placement is dominated if another has no higher normal or post-outage "
              "RMSE and improves at least one. The CSV includes 0%, 10%, 20% and 30% outages for all views.", "",
              "| Placement | Assumed failure probability | Normal | Random 30% | High leverage 30% | Geographic 30% |",
              "|---|---:|---:|---:|---:|---:|"]
    cases = ("random", "high_leverage", "geographic_cluster")
    averages = {}
    for method, p in FAULT_RATES.items():
        label = "Legacy QR" if p is None else ("P2" if p == 0 else method)
        cells = []
        for case in cases:
            group = [r for r in faults if r["placement"] == method and r["scenario"] == case
                     and r["outage"] == .3 and r["view"] == "sentinel"]
            normal, post, delta = [np.mean([r[key] for r in group])
                                   for key in ("normal_rmse", "rmse", "degradation")]
            averages[method, case] = (normal, post, delta)
            cells.append(f"{post:.3f} / {delta:+.3f} / {sum(r['pareto'] for r in group)}/{len(group)}")
        probability = "—" if p is None else f"{p:.2f}"
        lines.append(f"| {label} | {probability} | {normal:.3f} | " + " | ".join(cells) + " |")
    lines.append("")
    for case in cases:
        frontier = []
        for method, p in FAULT_RATES.items():
            normal, post, _ = averages[method, case]
            if not any(a <= normal and b <= post and (a < normal or b < post)
                       for (m, c), (a, b, _) in averages.items() if c == case):
                frontier.append("Legacy QR" if p is None else f"p = {p:.2f}")
        lines.append(f"- The frontier for the budget means under {case.replace('_', ' ')} outages "
                     f"contains {', '.join(frontier)}.")
    lower_penalty, lower_error = [sum(averages["P4_p20", c][j] < averages[P2, c][j] for c in cases)
                                  for j in (2, 1)]
    m = info[M25]["source"]
    lines += ["", f"At 30% outages P4 (p = 0.20) had a smaller mean increase in error than P2 in {lower_penalty}/3 scenarios "
              f"and lower mean post-outage RMSE in {lower_error}/3.",
              "", "## Scope and limitations", "",
              "- Results are conditional on fixed legacy panel membership. M25 completeness, TAMU nonzero load "
              "and EPA coverage screening used periods extending beyond training. TAMU is a synthetic grid.",
              f"- M25 raw and cached flows agreed on {m['match_rate']:.3%} of {m['n_compared']:,} observed training readings. "
              "One-time preparation scans mixed-period gzip reports by date. The pilot reads separate split files. "
              "EPA uses observed daily PM2.5 from 2018–2021 for training and 2022 for validation.",
              "- PeMS masks measure published flow availability. The raw-file audit found zero provider-reported "
              "observation coverage in 1,345,150 training cells (49.57%) and 446,457 validation cells (32.91%). "
              "These provider-estimated flows remain in the panel. Their temporal inputs are unknown.",
              "- Actual validation availability may differ from training uptime. Q5 fixes the unretained view "
              "at pre-outage membership. Targeted outages rank individual trace losses or distance to the geographic medoid.",
              "- Variance inflation approximates independent failure. The Schur update is exact for additive noise. "
              "A lower normal-service error and a smaller outage penalty measure different effects.",
              "- An earlier exploratory session deserialized the full-year TAMU aggregate load vector and cached "
              "graphs. Their values were neither inspected nor used for modelling. That access remains a historical "
              "protocol exception. No locked-test performance was evaluated."]
    return "\n".join(lines) + "\n"


def report_index(result):
    """Link the seven deliverables relative to the batch directory."""
    files = [("pilot_summary.md", "Scientific summary and limitations"),
             ("pilot_results.json", "Full results and training scores")]
    files.extend((f"{key}.csv", key.replace("_", " ").capitalize()) for key in TABLES)
    links = "\n".join(f'<li><a href="./results/{file}">{label}</a></li>' for file, label in files)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><base href="../">
<title>Vertical pilot results</title>
<style>body{{max-width:42rem;margin:4rem auto;font:1.1rem/1.7 system-ui;color:#153047}}
a{{color:#00655a}} li{{margin:.45rem 0}}</style></head>
<body><h1>Vertical pilot results</h1>
<p>Chronological validation on {len(result['panels'])} fixed panels.
The five tables contain {sum(len(result[k]) for k in TABLES):,} rows across all budgets and views.</p>
<ul>{links}</ul></body></html>
"""


def main():
    result = dict(white_noise=rep.proposition_one(), panels={}, curve_errors=[])
    for key in TABLES:
        result[key] = []
    for name in SPECS:
        last = perf_counter()
        times = {}

        def mark(stage):
            nonlocal last
            now = perf_counter()
            times[stage] = round(now-last, 4)
            print(f"{name} {stage} {now-last:.3f}s   elapsed {now-START:.3f}s", flush=True)
            last = now

        train = load_training(name)
        n = train.y.shape[1]
        requested, core = grid(n, name == M25)
        mark("load_train")
        fit = prepare(train.y, train.mask, train.W_phys, train.coords, train.nonnegative,
                      list(requested), scale_id=name, core=core)
        print(f"{name} CV seconds {fit.cv_seconds}", flush=True)
        mark("fit_and_forecast")
        d = load_dataset(name, train)
        del train
        mark("load_validation")
        base = dict(scale_id=name, unit=d.unit)
        result["panels"][name] = dict(
            **fit.settings, n=n, domain=d.domain, unit=d.unit, nonnegative=d.nonnegative,
            train=len(d.dates_train), validation=len(d.dates_val), locked=d.n_test_locked,
            train_missing=1-d.mask_train.mean(), val_missing=1-d.mask_val.mean(),
            dates=[str(x) for x in [d.dates_train[0], d.dates_train[-1], d.dates_val[0], d.dates_val[-1]]],
            source=d.metadata, seconds=times, cv_seconds=fit.cv_seconds, budgets=list(requested),
            training_rms_scale=np.sqrt(np.mean(fit.scale**2)))
        val = causal_fill(d.Y_val_raw, d.mask_val, fit.filled[-1])
        ratios = rep.retention(fit.basis, (val - fit.mu) / fit.scale)
        result[TABLES[0]].append(dict(**base, n=n, **fit.basis.metrics, **ratios,
                                      **{f"w{i+1}": w for i,w in enumerate(fit.settings["weights"])}))
        service = Service(d, fit)
        mark("transfer")
        placement, decoder, scores = comparisons(service, fit, requested, core, base)
        forecast, curves = forecast_errors(placement, fit)
        result[TABLES[1]].extend(forecast)
        result[TABLES[2]].extend(placement)
        result[TABLES[3]].extend(decoder)
        result["curve_errors"].extend(curves)
        mark("placement_and_decoding")
        if name == M25:
            with threadpool_limits(limits=1, user_api="blas"), ThreadPoolExecutor(6) as pool:
                result[TABLES[4]].extend(fault_stress(service, fit, requested, scores, d, base, pool))
            mark("outages")
        del fit, service, val, d

    expected = [4, 35*8*3*3, 35*8*3, 29*4*3, 11*len(FAULT_RATES)*3*4*3]
    if [len(result[key]) for key in TABLES] != expected:
        raise ValueError("Incomplete experiment tables")
    OUT.mkdir(exist_ok=True, parents=True)
    result["compute_seconds"] = round(perf_counter() - START, 4)
    report = summary(result)
    payload = json.dumps(result, allow_nan=False, indent=2)
    for key in TABLES:
        with (OUT/f"{key}.csv").open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(result[key][0]))
            writer.writeheader()
            writer.writerows(result[key])
    (OUT/"pilot_summary.md").write_text(report, encoding="utf-8")
    (OUT/"pilot_report.html").write_text(report_index(result), encoding="utf-8")
    (OUT/"pilot_results.json").write_text(payload+"\n", encoding="utf-8")
    # The calling process records terminal exit status and wall time after Python exits.
    print(f"Complete, finite tables {expected}, elapsed {perf_counter()-START:.6f}s", flush=True)


if __name__ == "__main__":
    main()
