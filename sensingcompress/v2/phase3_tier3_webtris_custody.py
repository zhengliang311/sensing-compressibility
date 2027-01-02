"""Training-only WebTRIS freeze, authorized custody, and single-use offline scoring."""
from collections import Counter
from contextlib import contextmanager
import csv
from datetime import datetime, timedelta, timezone
import gzip
from inspect import signature
import io
from itertools import count
from math import ceil, isfinite
import os
from pathlib import Path
import pickle
import re
import sys
import time
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import numpy as np
from scipy import sparse
from scipy.special import xlogy

from . import phase2a as a, phase2c_controls as pc, phase2d_registry as registry
from . import phase3_fault_robustness as fault
from . import placement as pl, prior_forecast as pf, receipts, scaling_protocol as sc
from .decoders import conditional_predict
from .phase2d_adapter import FrozenStage3BAdapter, STAGE3B_FREEZE_SHA256
from .phase2d_tier2_hydrology_custody import _sync_directory, write_json
from .phase2d_tier2_hydrology_runner import _losses
from .phase2d_tier2_hydrology_spec import REGISTRY_SHA256, loads_strict_json


CONFIG = Path(__file__).resolve().parents[2] / "configs"
SPEC_PATH = CONFIG / "phase3_tier3_webtris_spec.json"
REGISTRY_PATH = CONFIG / "phase2d_exposure_registry.json"
SPEC_SHA256 = "027f3db5e82fc70f384b808c0a74c72e4e3df65ce6a49430424754b9690c6224"
CADENCE_MINUTES = dict(webtris=15, pems=5, epa=60, eea=60, tamu=60, simbench=15)
UTC = timezone.utc
LONDON = ZoneInfo("Europe/London")
STEP = timedelta(minutes=15)
EVENTS = ("tier3a_freeze_committed", "custodian_acquire_started", "custodian_acquire_completed",
          "scorer_started", "scorer_completed")
RAW = "tier3b_eval_raw"
FREEZE = "tier3a_freeze"
DEV_FILES = ("meta.npz", "train.npz")
POSIX = os.name == "posix"


def _read(path):
    return loads_strict_json(Path(path).read_bytes())


def load_registry_entry(entry_id):
    source = registry.load_registry(REGISTRY_PATH)
    if registry.registry_sha256(source) != REGISTRY_SHA256:
        raise ValueError("Exposure registry changed")
    for row in source["entries"]:
        if row["entry_id"] == entry_id:
            return row
    raise ValueError(f"Unknown registry entry {entry_id}")


def check_spec():
    spec = _read(SPEC_PATH)
    if sc.canonical_sha256(spec) != SPEC_SHA256 or spec["access"] != "sealed":
        raise ValueError("Tier 3 preregistration changed")
    row = load_registry_entry(spec["registry_entry_id"])
    dev, window = row["dev_model_provenance"], spec["eval_window"]
    fields = ("provider", "product_version", "panel_id", "parent_group", "station_alias_namespace",
              "quantity", "unit", "exposure_role", "approved_purpose", "outcome_authorization")
    if (any(spec[k] != row[k] for k in fields)
            or any(window[k] != row[k] for k in ("inclusive_date_start", "inclusive_date_end", "time_convention"))
            or window["api_query_local_dates"] != [row["inclusive_date_start"], row["inclusive_date_end"]]
            or any(window[k] != row["constraints"][k] for k in
                   ("utc_half_open_window", "cadence_minutes", "max_complete_slots_per_site", "interval_semantics"))
            or spec["dev_train_window"] != [dev["train_start"], dev["train_end"]]
            or spec["stage3b_primary_freeze_sha256"] != STAGE3B_FREEZE_SHA256
            or spec["primary_endpoints"]["q3"]["eps_ratios"] != list(a.THRESHOLDS)):
        raise ValueError("Registry or Stage 3B binding mismatch")
    return spec


def _iso_utc(text):
    if not isinstance(text, str):
        raise TypeError("Expected ISO-8601 timestamp string")
    return datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text)


SPEC = check_spec()
PANELS = tuple(SPEC["panels"])
WINDOW = SPEC["eval_window"]
START, STOP = map(_iso_utc, WINDOW["utc_half_open_window"])
ENDPOINTS = SPEC["primary_endpoints"]
Q3 = ENDPOINTS["q3"]
FAULTS = ENDPOINTS["q4_q5"]
D1, D3, D4 = SPEC["decoders"]


def operational_blocks():
    blocks = {}
    cursor = START
    for name, (left, right) in WINDOW["operational_blocks"].items():
        lo, hi = map(_iso_utc, (left, right))
        if lo != cursor or hi <= lo or (hi - lo) % STEP:
            raise ValueError("Overlapping, missing or misaligned UTC slots")
        blocks[name] = slice((lo - START) // STEP, (hi - START) // STEP)
        cursor = hi
    if cursor != STOP or (STOP - START) // STEP != WINDOW["max_complete_slots_per_site"]:
        raise ValueError("Incomplete UTC partition")
    return blocks


def _eval_calendar():
    return np.arange(START.replace(tzinfo=None), STOP.replace(tzinfo=None),
                     np.timedelta64(15, "m"), dtype="datetime64[ns]").view(np.int64)


@contextmanager
def _offline(role, out_dir=None, *, dev_root=None, stage3b=None, authorization=None):
    # CPython hooks cannot be uninstalled. Limit enforcement to the role's lifetime
    # so an in-process rehearsal can hand off to the next role.
    files = {SPEC_PATH, REGISTRY_PATH, Path(os.devnull).resolve()}
    roots = ()
    if out_dir is not None:
        root = Path(out_dir).resolve()
        if role == "freeze":
            roots = (root / FREEZE,)
            files.add(root / "release_journal.json")
            files.add(root)  # POSIX directory fsync
        else:
            roots = (root,)
    dev = set()
    if role == "freeze":
        if dev_root is not None:
            dev = {(Path(dev_root) / panel / name).resolve() for panel in PANELS for name in DEV_FILES}
        if stage3b is not None:
            files.add(Path(stage3b).resolve())
    elif role == "score":
        if authorization is not None:
            files.add(Path(authorization).resolve())
    else:
        raise ValueError("Unknown offline role")
    runtime = [Path(sys.prefix).resolve(), Path(sys.base_prefix).resolve()]
    if os.name == "nt":
        runtime.append(Path(os.environ["SystemRoot"]).resolve())
    else:
        runtime.extend(map(Path, ("/usr/share/zoneinfo", "/proc", "/sys", "/dev")))
    active = True

    def guard(event, args):
        if not active:
            return
        if event.startswith("socket."):
            raise PermissionError(f"{role} forbids network operations")
        if event != "open" or isinstance(args[0], int):
            return
        path = Path(os.fsdecode(args[0])).resolve()
        name = path.name.lower()
        if name in ("val.npz", "test.npz") or (role == "freeze" and (
                (name.startswith("eval_") and name.endswith(".npz"))
                or re.search(r"2024[-_]?(?:0[4-9]|1[012])|tier3_eval|(?:^|/)tier3b", path.as_posix(), re.I))):
            raise PermissionError(f"Evaluation paths are sealed at {role}")
        if path in dev:
            return
        if name in DEV_FILES:
            raise PermissionError(f"Unauthorized DEV split at {role}: {path}")
        if path in files or any(path.is_relative_to(p) for p in roots):
            return
        if any(path.is_relative_to(p) for p in runtime):
            return
        if path.suffix in (".py", ".pyc") and path.is_relative_to(CONFIG.parent):
            return
        raise PermissionError(f"File outside {role} allowlist: {path}")

    sys.addaudithook(guard)
    try:
        yield
    finally:
        active = False


def load_train(dev_root, panel, entry):
    """Check the Stage 3A interval starts before touching any measurement member."""
    folder = Path(dev_root) / panel
    family = panel.split("_", 1)[0]
    dev = entry["dev_model_provenance"]
    dates = [dev["train_start"], dev["train_end"]]
    expected = np.arange(np.datetime64(dates[0]), np.datetime64(dates[1]) + np.timedelta64(1, "D"),
                         np.timedelta64(CADENCE_MINUTES[family], "m"), dtype="datetime64[ns]")
    with np.load(folder / "train.npz", allow_pickle=False) as src:
        if not np.array_equal(src["dates_train_ns"], expected.view(np.int64)):
            raise ValueError(f"{panel} outside the authorized training calendar")
        with np.load(folder / "meta.npz", allow_pickle=False) as meta:
            info = loads_strict_json(meta["metadata_json"].item())
            ids = meta["site_ids"].astype(str)
            domain, unit, nonnegative = (meta[k].item() for k in ("domain", "unit", "nonnegative"))
            provider = "tamu_and_simbench" if family in ("tamu", "simbench") else family
            if (info["panel_id"] != panel or info["dataset"] != family or info["train_date_range"] != dates
                    or entry["provider"] != provider
                    or not len(ids) or len(set(ids)) != len(ids)):
                raise ValueError(f"Inconsistent Stage 3A identity for {panel}")
            coords = meta["coords"] if "coords" in meta else None
            if family == "webtris" and (domain != "traffic" or unit != entry["unit"] or not nonnegative
                    or info["variable"] != entry["quantity"] or info["val_date_range"] != SPEC["dev_val_window"]
                    or coords is None):
                raise ValueError("Wrong WebTRIS product or DEV split")
            graph = sparse.csr_matrix(tuple(meta["W_phys_sym_" + k] for k in ("data", "indices", "indptr")),
                                      shape=tuple(meta["W_phys_sym_shape"]))
            if graph.shape != (len(ids), len(ids)) or (coords is not None and (
                    coords.shape != (len(ids), 2) or not np.isfinite(coords).all())):
                raise ValueError("Invalid training graph or coordinates")
        y, mask = src["Y_train_raw"], src["mask_train"]
        if (y.shape != (len(expected), len(ids)) or mask.dtype != bool
                or not np.array_equal(mask, np.isfinite(y)) or np.isinf(y).any()
                or (domain == "traffic" and (y < 0).any())):
            raise ValueError("Invalid Stage 3A training observations")
    return SimpleNamespace(site_ids=ids, y=y, mask=mask, coords=coords, W_phys=graph,
                           domain=domain, unit=unit, nonnegative=nonnegative, metadata=info)


def _hazards(train, *, adaptive_radius=False):
    """Stream the farthest pair and subsequent maximin disks in site-ID order."""
    profile, kind = fault._profiles(train.W_phys, train.coords)
    sites = np.argsort(train.site_ids) if kind == "km" else np.arange(len(train.site_ids))
    diameter = -1
    for site in sites:
        row = profile(site)[sites]
        j = row.argmax()
        if row[j] > diameter:
            diameter, centers = row[j], [site, sites[j]]
    radius = FAULTS["disk_radius_km"] if kind == "km" else int(diameter > 2)
    if adaptive_radius and kind == "km" and 0 < diameter <= 2 * radius:
        # Compact urban robustness_only grids (e.g. ~5 km SimBench LV) scale below 8 km.
        radius = round(0.15 * float(diameter), 4)
    if diameter <= 2 * radius:
        raise ValueError(f"No disjoint {radius} {kind} hazard disks for this panel")
    nearest = np.minimum(*[profile(c)[sites] for c in centers])
    while len(centers) < 12 and nearest.max() > 2 * radius:
        centers.append(sites[nearest.argmax()])
        np.minimum(nearest, profile(centers[-1])[sites], out=nearest)
    disks = [(int(c), radius, np.flatnonzero(profile(c) <= radius)) for c in centers]
    return profile, dict(design=disks[::2], evaluation=disks[1::2],
                         radius_unit="km" if kind == "km" else "graph_hops")


def _calibrate_rotations(train, stops, selection, fit, pairs, rotations):
    """Share each expensive prefix fit while replaying each sentinel draw separately."""
    histories = [[] for _ in pairs]
    origins = [[] for _ in pairs]
    width = stops[1] - stops[0]
    grids = [rotation["scaling_grid"]["effective_budgets"] for rotation in rotations]
    for start, end in zip(stops[:-1], stops[1:], strict=True):
        model = a._refit(train, start, selection)
        model.decoder = model.cov.std
        activity = pc._activity(train, start, width)
        for r, (pool, held) in enumerate(pairs):
            ranking = a._rank(model, pool, grids[r])
            budgets = a._budgets(ranking)
            history = histories[r]
            if history:
                raw, _ = a._predict(model, train.mask[:start], held, ranking, history)
            scores = {m: a._curve(model, train.y[start:end], train.mask[start:end], held,
                                  ranking["orders"][m], budgets) for m in a.LAYOUTS}
            cells = scores["P2_phys"][0]["cells"]
            if not cells:
                raise ValueError("No held observations in a training calibration block")
            if history:
                actual = {m: np.array([s["rmse"] for s in scores[m]]) for m in a.LAYOUTS}
                residuals = {m: {p: np.log((actual[m]+1e-12)/(raw[m][p]+1e-12))
                                 for p in pc.PREDICTORS} for m in a.LAYOUTS}
                missing = np.ma.getmaskarray(raw["P2_phys"][pf.REPLAY])
                origins[r].append(dict(activity=activity, cells=cells, budgets=budgets, raw=raw,
                                       actual=actual, log_ratio=residuals,
                                       unmatched_replay_budgets=np.asarray(budgets)[missing].tolist()))
            history.append((budgets, scores))
        del model

    keys = {m: (m, pf.MASKED) for m in Q3["policies"]}
    keys.update(calibrated_lw=(Q3["primary_policy"], pf.LW), historical_d1_replay=(pf.REPLAY, pf.REPLAY))
    activity = pc._activity(train, len(train.y), width)
    for r, rotation in enumerate(rotations):
        held, grid = rotation["held"], grids[r]
        capacity = len(rotation["pool"])
        ranking = dict(orders=rotation["orders"], budgets=[pl.budget_record(b, capacity) for b in grid])
        raw, _ = a._predict(fit, train.mask, held, ranking, histories[r])
        rms = np.sqrt(np.average(fit.target_var[held], weights=train.mask[:, held].sum(0)))
        forecast = pc._fit_policies(origins[r], raw, grid, rms, activity, 2., .10, capacity)
        if "policies" not in forecast:
            raise ValueError(f"Training calibration failed: {forecast['status']}")
        actions = {(p["method"], p["predictor"]): p["decisions"] for p in forecast["policies"]}
        rotation["policies"] = {name: actions[key] for name, key in keys.items()}


def fit_panel(train, panel, adapter=None, *, adaptive_hazards=False):
    """Fit the decoder, placements, and all declarations without any later observations."""
    profile, hazards = _hazards(train, adaptive_radius=adaptive_hazards)
    _, pairs = fault._cohorts(train, panel, profile, None)
    cv, stops = pc.calendar_plan(len(train.y))
    selection = a.select_models(train, pairs[0][0], cv, sparse_graph_layers=True)
    fit = a._prefix(train, len(train.y))
    lap = a._selected_laplacian(fit.z, train.W_phys, selection)
    fit.cov = pl.fit_covariance(fit.z, lap, selection["decoder_covariance"])
    fit.decoder = fit.cov.std
    fit.placement = (fit.decoder if selection["placement_covariance"] == selection["decoder_covariance"]
                     else pl.fit_covariance(fit.z, lap, selection["placement_covariance"]).std)
    failures = [[]] + [sites for _, _, sites in hazards["design"]]
    probs = [.5] + [.5 / len(hazards["design"])] * len(hazards["design"])
    rotations = []
    for pool, held in pairs:
        eligible = pl.eligible_candidates(pool, fit.support)
        grid = sc.canonical_budget_grid(len(eligible))
        cap = grid["max_budget_cap"]
        if not cap or not fit.support[held].any():
            raise ValueError("Insufficient training support for a sentinel rotation")
        rank = a._rank(fit, pool, grid["effective_budgets"], layouts=(*a.LAYOUTS, "P2_std"))
        orders = rank["orders"]
        orders.update(
            P4_020=pl.a_optimal(fit.placement, eligible, FAULTS["random_persistent_outage_rate"],
                               max_budget=cap, target_weights=fit.target_var),
            P5_block_a_opt=pl.block_a_optimal(fit.placement, eligible, failures, probs,
                                             max_budget=cap, target_weights=fit.target_var),
            spatial_coverage=[site for site, _ in fault._maximin(profile, eligible, cap)])
        rotations.append(dict(pool=eligible, held=held, scaling_grid=grid, orders=orders))
    state = dict(panel_id=panel, station_ids=train.site_ids.tolist(), nonnegative=train.nonnegative,
                 train_availability=train.mask.mean(axis=0), rotations=rotations, hazards=hazards,
                 calibration_stops=stops, selection={k: v for k, v in selection.items() if k != "cv"},
                 mu=fit.mu, sd=fit.sd, support=fit.support, decoder=fit.decoder, placement=fit.placement,
                 laplacian=lap, filled=fit.filled)
    if adapter is not None:
        gram = fit.z @ fit.z.T if len(fit.z) < fit.z.shape[1] else fit.z.T @ fit.z
        p = np.linalg.eigvalsh(gram).clip(min=0) / np.trace(gram)
        del gram
        fit.basis = SimpleNamespace(metrics=dict(d_eff=float(np.exp(-xlogy(p, p).sum()))))
        info = pc.scaling_metadata(train, panel)
        info.update(window_start=WINDOW["inclusive_date_start"], window_end=WINDOW["inclusive_date_end"])
        descriptors = pc.scaling_descriptors(train, fit, pairs, rotations, info)
        forecasts = adapter.predict_level1_transfer(sc.expand_descriptor_targets(descriptors))
        if forecasts["source_freeze_sha256"] != STAGE3B_FREEZE_SHA256 or len(forecasts["predictions"]) != 36:
            raise ValueError("Incomplete Stage 3B forecasts")
        state["level1"] = forecasts
    del fit.z
    _calibrate_rotations(train, stops, selection, fit, pairs, rotations)
    return state


def _decoder_layouts(state):
    rotation = state["rotations"][SPEC["decoder_rotation"]]
    order = np.asarray(rotation["orders"][SPEC["decoder_placement"]], int)
    for frac in SPEC["decoder_budget_fracs"]:
        # Use the first positive anchor when a tiny panel rounds down to zero.
        budget = max(1, int(frac * len(rotation["pool"])))
        if budget not in rotation["scaling_grid"]["effective_budgets"] or budget > len(order):
            raise ValueError("Missing canonical decoder budget")
        yield frac, order[:budget]


def _ridge(state, filled, param):
    from .phase3_d4_scalable import ScalableDecoder

    held = state["rotations"][SPEC["decoder_rotation"]]["held"]
    return ScalableDecoder(D3, filled, state["mu"], state["sd"], state["decoder"], state["laplacian"],
                           state["nonnegative"], param=param, targets=held)


def fit_ridge_decoders(state):
    """Every registered later window starts after a gap longer than the lags."""
    model = _ridge(state, state.pop("filled"), dict(alpha_rel=.25, gamma=.02))
    tail = np.broadcast_to(model.mu, (max(model.lags), len(model.mu)))
    for _, sites in _decoder_layouts(state):
        yield dict(tail=tail, param=model.param, ridge_fit=model.fit_ridge(sites))
        model.ridge_fit = None


def _decoder_paths(panel):
    prefix = f"decoders/{panel}_r{SPEC['decoder_rotation']}"
    return {D1: [f"tier3a_{panel}.npz"],
            **{name: [f"{prefix}_{name}_{frac:.2f}.{ext}" for frac in SPEC["decoder_budget_fracs"]]
               for name, ext in ((D3, "pkl"), (D4, "pt"))}}


def _freeze_decoders(folder, train, state, epochs):
    import torch
    from .phase3_d4_scalable import fit_d4_scalable

    paths = _decoder_paths(state["panel_id"])
    for path, ridge in zip(paths[D3], fit_ridge_decoders(state), strict=True):
        with (folder / path).open("xb") as stream:
            pickle.dump(ridge, stream, protocol=5)
        del ridge
    options = dict(SPEC["d4_training"], epochs=epochs)
    seed, = options.pop("seeds")
    for path, (_, sites) in zip(paths[D4], _decoder_layouts(state), strict=True):
        checkpoint, _ = fit_d4_scalable(train.y, train.mask, state["mu"], state["sd"],
                                        state["laplacian"], sites, D4, seed=seed, **options)
        # No retained readings are available for the hour immediately before Q2.
        checkpoint["tail"].zero_()
        checkpoint["tail_mask"].zero_()
        # The fixed graph and retained order reproduce these buffers.
        for key in ("sites", "bias"):
            checkpoint["weights"].pop(key)
        with (folder / path).open("xb") as stream:
            torch.save(checkpoint, stream)
        del checkpoint
    return {name: {path: receipts.digest(folder / path) for path in paths[name]} for name in (D3, D4)}


def _load_checkpoints(folder, panel, family):
    import torch

    for path in _decoder_paths(panel)[family]:
        with (folder / path).open("rb") as stream:
            yield (pickle.load(stream) if family == D3 else
                   torch.load(stream, map_location="cpu", weights_only=True))


def _score_decoders(state, y, blocks, normal, ridges, d4_states):
    """Predict once in chronological order so lag history spans block boundaries."""
    from .phase3_d4_scalable import score_d4_scalable

    r, layout = SPEC["decoder_rotation"], SPEC["decoder_placement"]
    held = np.asarray(state["rotations"][r]["held"], int)
    periods = dict(full=slice(None), **blocks)
    baseline = {p["budget"]: p for p in normal[r, layout]}
    results = {D1: [], D3: []}
    if d4_states is not None:
        results[D4] = []
        mask = np.isfinite(y)
    for (frac, sites), ridge in zip(_decoder_layouts(state), ridges, strict=True):
        point = dict(budget_frac=frac, budget=len(sites), placement=layout, rotation=r)

        d1 = baseline[len(sites)]
        full = {key: d1[key] for key in ("physical", "equal_site_standardized", "cells", "standardized_sites")}
        results[D1].append(dict(**point, full=full, blocks=d1["blocks"]))
        model = _ridge(state, ridge["tail"], ridge["param"])
        model.ridge_fit = ridge["ridge_fit"]
        if not np.array_equal(model.ridge_fit[0], sites):
            raise ValueError("D3 checkpoint does not match frozen placement")
        retained = y[:, sites]
        pred = model.predict(sites, retained, np.isfinite(retained))
        metrics = _errors(state, pred, y, held, periods)
        results[D3].append(dict(**point, full=metrics.pop("full"), blocks=metrics))
        del model, ridge, retained, pred
        if d4_states is not None:
            pred, _ = score_d4_scalable(next(d4_states), y, mask, state["mu"], state["sd"],
                                        state["laplacian"], sites, D4, nonnegative=state["nonnegative"],
                                        sentinels=held, sentinels_only=True, support=state["support"])
            metrics = _errors(state, pred, y, held, periods)
            results[D4].append(dict(**point, full=metrics.pop("full"), blocks=metrics))
    return results


def _service(state, y, held, sites, periods):
    """Decode once on retained inputs. Use the same held observations for every order."""
    data = y[:, sites]
    z = (data - state["mu"][sites]) / state["sd"][sites]
    prediction = conditional_predict(state["decoder"], sites, z, np.isfinite(data), targets=held)
    supported = state["support"][held]
    scale = state["sd"][held]
    prediction *= scale * supported
    prediction += state["mu"][held]
    if state["nonnegative"]:
        np.maximum(prediction, 0., out=prediction)
    return _errors(state, prediction, y, held, periods)


def _errors(state, prediction, y, held, periods):
    supported, scale = state["support"][held], state["sd"][held]
    squared = np.square(prediction - y[:, held])
    result = {}
    for name, period in periods.items():
        error = squared[period]
        counts = np.isfinite(error).sum(axis=0)
        sse = np.nansum(error, axis=0)
        resolved = supported & (counts > 0)
        standardized = sse[resolved] / counts[resolved] / scale[resolved]**2
        cells = int(counts.sum())
        result[name] = dict(physical=np.sqrt(sse.sum()/cells) if cells else None,
                            equal_site_standardized=np.sqrt(standardized.mean()) if resolved.any() else None,
                            cells=cells, standardized_sites=int(resolved.sum()))
    return result


def _outages(state, pool):
    yield "normal", None, []
    n = ceil(len(pool) * FAULTS["random_persistent_outage_rate"])
    for seed in FAULTS["paired_seeds"]:
        yield "random_persistent", seed, np.random.default_rng(seed).permutation(pool)[:n]
    for center, _, failed in state["hazards"]["evaluation"]:
        yield "block", state["station_ids"][center], failed


def _availability(state, y, indices):
    mask = np.isfinite(y[:, indices])
    training = np.mean(np.asarray(state["train_availability"])[indices])
    return dict(observed=int(mask.sum()), scheduled=mask.size, availability=mask.mean(),
                train_availability=training, availability_shift=mask.mean() - training)


def _q3_summary(rows):
    """Pool counts, never average rates or count a missing target as an abstention."""
    rows = [r for r in rows if r["block"] != "partial"]
    observed = [r for r in rows if r["policies"]]
    totals = {}
    for name in Q3["policies"]:
        points = [r["policies"][name] for r in observed]
        counts = {k: sum(p[k] for p in points) for k in (
            "queries", "declarations", "achievable", "false_feasible", "false_abstain", "successes")}
        dec, ach, success = (counts[k] for k in ("declarations", "achievable", "successes"))
        excess = sum((p["avg_excess_sensors"] or 0) * p["successes"] for p in points)
        totals[name] = dict(**counts,
                            ff_rate_given_declared=counts["false_feasible"]/dec if dec else None,
                            fa_rate_given_achievable=counts["false_abstain"]/ach if ach else None,
                            avg_excess_sensors=excess/success if success else None)
    ff = totals[Q3["primary_policy"]]["ff_rate_given_declared"]
    return dict(policies=totals, scored_rotation_blocks=len(observed), scheduled_rotation_blocks=len(rows),
                option_b_max_ff=Q3["max_ff"], option_b_passed=(
                    ff <= Q3["max_ff"] if ff is not None and len(observed) == len(rows) else None))


def _level1(predictions, curves):
    protocol = ENDPOINTS["level1"]
    rows, scored = [], []
    for p in predictions:
        r, layout, metric = p["rotation"], p["placement"], p["metric"]
        errors = [point[metric] for point in curves[r, layout]]
        row = dict(rotation=r, placement=layout, service=metric, eps_ratio=p["eps_ratio"],
                   eps_abs=p["eps_abs"], first_hit_budget=None, status="insufficient_support", losses=None)
        rows.append(row)
        if None in errors:
            continue
        outcome = sc.extract_first_hit_outcome(p["budgets"], errors, p["eps_ratio"], p["baseline_scale"])
        row["first_hit_budget"] = outcome["first_hit_budget"]
        if outcome["climatology_passed"]:
            row["status"] = "zero_anchor_hit"
            continue
        hit = not outcome["no_hit"]
        index = outcome["positive_hit_index"] if hit else -1
        losses = np.stack([_losses(p["models"][m], index, hit) for m in protocol["models"]])
        scored.append(losses)
        row.update(status="positive_hit" if hit else "no_hit", losses=_loss_table(losses))
    return dict(nominal=len(rows), scored=len(scored), targets=rows,
                status_counts=dict(Counter(row["status"] for row in rows)),
                losses=_loss_table(np.mean(scored, axis=0)) if scored else None)


def _loss_table(values):
    level = ENDPOINTS["level1"]
    return {model: dict(zip(level["metrics"], row, strict=True))
            for model, row in zip(level["models"], values, strict=True)}


def _placement_summary(curves):
    """Average paired draws at each fixed installation size, retaining each rotation."""
    groups = {}
    for row in curves:
        key = row["rotation"], row["placement"], row["outage"]
        groups.setdefault(key, []).append(row["curve"])
    summary = []
    for (r, layout, family), draws in groups.items():
        means = []
        for points in zip(*draws, strict=True):
            point = dict(budget=points[0]["budget"], mean_lost=np.mean([p["lost"] for p in points]))
            for metric in sc._SERVICES:
                values = [p[metric] for p in points]
                point[metric] = np.mean(values) if None not in values else None
            means.append(point)
        summary.append(dict(rotation=r, placement=layout, outage=family, draws=len(draws), mean_rmse=means))
    return summary


def evaluate_panel(state, y, blocks, ridges, d4_states=None):
    """Apply frozen orders without replacing outages or learning from later availability."""
    q3, curves, normal = [], [], {}
    for r, rotation in enumerate(state["rotations"]):
        held, pool = (np.asarray(rotation[k], int) for k in ("held", "pool"))
        grid = rotation["scaling_grid"]["effective_budgets"]
        results = {}
        truth = {name: {} for name in blocks}
        periods = dict(full=slice(None), **blocks)
        for family, draw, footprint in _outages(state, pool):
            for layout in FAULTS["placements"]:
                order = np.asarray(rotation["orders"][layout], int)
                live = ~np.isin(order, footprint)
                points = []
                for b in ([0, *grid] if family == "normal" else grid):
                    sites = order[:b][live[:b]]
                    key = sites.tobytes()
                    if key not in results:
                        results[key] = _service(state, y, held, sites, periods)
                    points.append(dict(budget=b, lost=b-len(sites), **results[key]["full"],
                                       blocks={k: results[key][k] for k in blocks}))
                if family == "normal":
                    normal[r, layout] = points
                    if layout in a.LAYOUTS:
                        for name in blocks:
                            truth[name][layout] = [p["blocks"][name]["physical"] for p in points[1:]]
                curves.append(dict(rotation=r, placement=layout, outage=family, seed_or_center=draw,
                                   curve=points))
        for name, period in blocks.items():
            observed = truth[name]["P2_phys"][0] is not None
            policies = {m: pc._sufficiency(calls, grid, truth[name])
                        for m, calls in rotation["policies"].items()} if observed else {}
            q3.append(dict(rotation=r, block=name, slots=len(y[period]),
                           input_pool=_availability(state, y[period], pool),
                           held_target=_availability(state, y[period], held),
                           status="scored" if observed else "insufficient_support", policies=policies))
    result = dict(decoders=_score_decoders(state, y, blocks, normal, ridges, d4_states),
                  q3=dict(blocks=q3, summary=_q3_summary(q3)),
                  q4_q5=dict(curves=curves, radius_unit=state["hazards"]["radius_unit"],
                             evaluation_disks=state["hazards"]["evaluation"]))
    if "level1" in state:
        result["level1"] = _level1(state["level1"]["predictions"], normal)
    return result


def _write(path, data):
    return write_json(path, data, readonly=POSIX)


def _save_arrays(path, **arrays):
    with path.open("xb") as stream:
        np.savez(stream, **arrays)
        stream.flush()
        os.fsync(stream.fileno())
    return receipts.digest(path)


def _seal_directory(folder):
    _sync_directory(folder)
    if POSIX:
        for path in folder.iterdir():
            if path.is_file() and path.suffix != ".json":  # _write seals JSON on publication
                path.chmod(0o444)
        folder.chmod(0o555)


def _append(root, events, **fields):
    """Commit exactly the next event. The journal head covers the ordered prefix."""
    event = dict(event=EVENTS[len(events)], committed_at=datetime.now(UTC).isoformat(), **fields)
    events.append(event)
    journal = dict(protocol_id=SPEC["protocol_id"], events=events, eval_authorized=len(events) > 1)
    journal["journal_sha256"] = sc.canonical_sha256(journal)
    path = root / "release_journal.json"
    if len(events) == 1:
        _write(path, journal)
    else:
        pending = path.with_suffix(".tmp")
        _write(pending, journal)
        os.replace(pending, path)
    _sync_directory(root)
    return journal["journal_sha256"]


def _local_ids(station_ids):
    ids = [s.removeprefix("webtris::") for s in station_ids]
    if len(set(ids)) != len(ids) or not all(s.isdecimal() for s in ids):
        raise ValueError("Expected unique WebTRIS site IDs")
    return ids


def _overlap_audit(panels, entry):
    """Use the full L2 inventory as the conservative overlap population for prior dates."""
    rosters = {p: set(_local_ids(panels[p]["station_ids"])) for p in PANELS}
    inventory = rosters[PANELS[-1]]
    if not all(rosters[p] < inventory for p in PANELS[:2]):
        raise ValueError("L0 and L1 must be strict subsets of the frozen L2 roster")
    prior = [r for r in registry.load_registry(REGISTRY_PATH)["entries"]
             if r["provider"] == "webtris" and r["entry_id"] != entry["entry_id"]]
    latest = max([SPEC["dev_val_window"][1], entry["constraints"]["legacy_end"],
                  *(r["inclusive_date_end"] for r in prior)])
    if latest >= min(START.date(), START.astimezone(LONDON).date()).isoformat():
        raise ValueError("Registered prior WebTRIS exposure overlaps confirmation")
    return dict(status="passed", overlap_count=0, prior_exposure_through=latest,
                scope="Registered prior station intervals on both calendars",
                shared_sites_with_l2={p: len(ids & inventory) for p, ids in rosters.items()})


def _warm_torch_serialization():
    """Pre-load PyTorch serialization, autograd, and D4 runtime hooks before enabling the offline audit guard."""
    import torch
    from . import phase3_d4_scalable  # noqa: F401

    for mod in ("torch.optim", "torch.distributed.nn", "torch.distributed.fsdp", "torch.distributed.tensor"):
        try:
            __import__(mod)
        except Exception:
            pass
    layer = torch.nn.Linear(1, 1)
    opt = torch.optim.AdamW(layer.parameters(), lr=1e-3)
    layer(torch.zeros(1, 1)).sum().backward()
    opt.step()
    sample = {
        "weights": layer.state_dict(),
        "tail": torch.zeros(1),
        "tail_mask": torch.zeros(1, dtype=torch.bool),
    }
    buf = io.BytesIO()
    torch.save(sample, buf)
    buf.seek(0)
    torch.load(buf, map_location="cpu", weights_only=True)


def freeze(dev_root, out_dir, stage3b_predictions_json=None, d4_epochs=None):
    """A DEV-only freeze without a Stage 3B suite is ineligible for release."""
    _warm_torch_serialization()
    with _offline("freeze", out_dir, dev_root=dev_root, stage3b=stage3b_predictions_json):
        check_spec()
        entry = load_registry_entry(SPEC["registry_entry_id"])
        root = Path(out_dir)
        root.mkdir(parents=True, exist_ok=True)
        if (root / "release_journal.json").exists():
            raise ValueError("Freeze already committed")
        adapter = None
        if stage3b_predictions_json is not None:
            if Path(stage3b_predictions_json).suffix.lower() != ".json":
                raise ValueError("Expected a Stage 3B predictions JSON")
            adapter = FrozenStage3BAdapter.from_frozen_suite(_read(stage3b_predictions_json))
        folder = root / FREEZE
        (folder / "decoders").mkdir(parents=True)
        default_epochs = SPEC["d4_training"]["epochs"]
        epochs = default_epochs if d4_epochs is None else d4_epochs
        panels, splits, decoders = {}, {}, {}
        for panel in PANELS:
            train = load_train(dev_root, panel, entry)
            if epochs != default_epochs and not (train.metadata.get("synthetic") is True
                                                  and 0 < epochs < default_epochs):
                raise ValueError("--d4-epochs override requires synthetic training inputs")
            splits[panel] = {name: receipts.digest(Path(dev_root) / panel / name) for name in DEV_FILES}
            state = fit_panel(train, panel, adapter)
            decoders[panel] = _freeze_decoders(folder, train, state, epochs)
            arrays = {k: state.pop(k) for k in ("mu", "sd", "support", "decoder", "placement")}
            for prefix, graph in (("W_phys_sym", train.W_phys), ("laplacian", state.pop("laplacian"))):
                arrays.update({f"{prefix}_{k}": getattr(graph, k) for k in ("data", "indices", "indptr", "shape")})
            path = f"tier3a_{panel}.npz"
            state["arrays_sha256"] = _save_arrays(folder / path, coords=train.coords, **arrays)
            decoders[panel][D1] = {path: state["arrays_sha256"]}
            panels[panel] = state
            del arrays, train
        identity = dict(protocol_id=SPEC["protocol_id"], spec_sha256=SPEC_SHA256,
                        dev_splits_sha256=splits, decoder_sha256=decoders, d4_epochs=epochs)
        manifest = dict(**identity,
                        registry_sha256=REGISTRY_SHA256, panels=panels,
                        stage3b_primary_freeze_sha256=STAGE3B_FREEZE_SHA256 if adapter else None,
                        overlap_audit=_overlap_audit(panels, entry))
        digest = _write(folder / "tier3a_freeze_manifest.json", manifest)
        receipt = dict(**identity,
                       freeze_manifest_sha256=digest, eval_authorized=False, forecasts_frozen=adapter is not None)
        receipt["freeze_receipt_sha256"] = sc.canonical_sha256(receipt)
        _write(folder / "tier3a_freeze_receipt.json", receipt)
        _seal_directory(folder / "decoders")
        _seal_directory(folder)
        _append(root, [], freeze_receipt_sha256=receipt["freeze_receipt_sha256"], eval_authorized=False)
        return receipt


def _check_authorization(auth, receipt, freeze_id):
    def digest(value):
        return isinstance(value, str) and re.fullmatch("[a-fA-F0-9]{64}", value)

    if (not isinstance(auth, dict) or auth.get("authorized") is not True
            or auth.get("expected_spec_sha256") != SPEC_SHA256
            or auth.get("expected_freeze_receipt_sha256") != freeze_id
            or receipt.get("spec_sha256") != SPEC_SHA256 or sc.canonical_sha256(receipt) != freeze_id
            or not digest(auth.get("tier1_codex_audit_sha256"))
            or not digest(auth.get("tier2_web_review_sha256"))):
        raise ValueError("Invalid release authorization or freeze receipt")
    splits = auth.get("expected_dev_splits_sha256")
    if (not isinstance(splits, dict) or set(splits) != set(PANELS)
            or splits != receipt.get("dev_splits_sha256")
            or any(not isinstance(row, dict) or set(row) != set(DEV_FILES)
                   or not all(map(digest, row.values())) for row in splits.values())):
        raise ValueError("Invalid release authorization DEV split digests")
    issued = auth.get("authorization_issued_at_utc")
    try:
        stamp = _iso_utc(issued)
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid release authorization timestamp") from exc
    if stamp.utcoffset() != timedelta(0):
        raise ValueError("Expected a UTC release authorization timestamp")


def _verify_decoders(folder, frozen, receipt):
    index = frozen.get("decoder_sha256")
    if (not isinstance(index, dict) or set(index) != set(PANELS) or index != receipt.get("decoder_sha256")
            or frozen.get("dev_splits_sha256") != receipt["dev_splits_sha256"]):
        raise ValueError("Incomplete frozen decoder or DEV records")
    for panel in PANELS:
        paths = _decoder_paths(panel)
        records = index[panel]
        if (set(records) != set(paths)
                or any(set(records[name]) != set(paths[name]) for name in paths)
                or records[D1][paths[D1][0]] != frozen["panels"][panel]["arrays_sha256"]):
            raise ValueError(f"Incomplete decoder portfolio for {panel}")
        for artifacts in records.values():
            for path, digest in artifacts.items():
                receipts.verify(folder / path, digest)


def _authorized(root, authorization, stage):
    """Validate all commitments and the journal prefix before any outcome access."""
    check_spec()
    if (not authorization or Path(authorization).suffix.lower() != ".json"
            or Path(authorization).resolve().is_relative_to((root / RAW).resolve())):
        raise ValueError("External release authorization JSON required")
    auth = _read(authorization)
    folder = root / FREEZE
    receipt = _read(folder / "tier3a_freeze_receipt.json")
    freeze_id = receipt.pop("freeze_receipt_sha256")
    _check_authorization(auth, receipt, freeze_id)
    journal = _read(root / "release_journal.json")
    head = journal.pop("journal_sha256")
    events = journal["events"]
    if (head != sc.canonical_sha256(journal) or journal["protocol_id"] != SPEC["protocol_id"]
            or tuple(e["event"] for e in events) != EVENTS[:stage]
            or events[0]["freeze_receipt_sha256"] != freeze_id
            or events[0]["eval_authorized"] is not False or journal["eval_authorized"] is not (stage > 1)):
        raise ValueError("Invalid release journal or repeated attempt")
    path = folder / "tier3a_freeze_manifest.json"
    receipts.verify(path, receipt["freeze_manifest_sha256"])
    frozen = _read(path)
    if (frozen["spec_sha256"] != SPEC_SHA256 or frozen["registry_sha256"] != REGISTRY_SHA256
            or frozen["stage3b_primary_freeze_sha256"] != STAGE3B_FREEZE_SHA256
            or set(frozen["panels"]) != set(PANELS)
            or any(len(p.get("level1", {}).get("predictions", [])) != 36 for p in frozen["panels"].values())):
        raise ValueError("Release requires all frozen Stage 3B forecasts")
    _verify_decoders(folder, frozen, receipt)
    entry = load_registry_entry(SPEC["registry_entry_id"])
    audit = frozen["overlap_audit"]
    request = dict(entry, purpose="strict_confirmation", min_ts=START.isoformat(),
                   max_ts=(STOP-STEP).isoformat(), station_ids=frozen["panels"][PANELS[-1]]["station_ids"],
                   overlap_audit_receipt=audit, overlap_audit_sha256=sc.canonical_sha256(audit))
    approved = registry.authorize_phase2d_request(registry.load_registry(REGISTRY_PATH), request,
                                                  require_source_sha256=False, expected_registry_sha256=REGISTRY_SHA256)
    if approved["entry_id"] != SPEC["registry_entry_id"] or approved["approved_purpose"] != "strict_confirmation":
        raise ValueError("Unapproved WebTRIS source window")
    links = dict(freeze_receipt_sha256=freeze_id, spec_sha256=SPEC_SHA256,
                 release_authorization_sha256=sc.canonical_sha256(auth))
    if stage == 3 and any(events[1].get(k) != v for k, v in links.items()):
        raise ValueError("Scoring authorization differs from acquisition")
    return frozen["panels"], events, links


def london_to_utc(wall):
    """Round-trip both folds. A gap has no inverse and a fold has two."""
    first = wall.replace(tzinfo=LONDON)
    other = first.replace(fold=1)
    instant = first.astimezone(UTC)
    if first.utcoffset() != other.utcoffset():
        if instant.astimezone(LONDON).replace(tzinfo=None) != wall:
            raise ValueError("nonexistent_wall_time")
        raise ValueError("ambiguous_wall_time")
    return instant


def _interval(row):
    # A supplied interval identifies the bin even when the report ends early.
    number, ending = row.get("Time Interval"), row.get("Time Period Ending")
    slot = int(str(number)) if number not in ("", None) else None
    if slot is not None and not 0 <= slot < 96:
        raise ValueError("Expected a 15-minute WebTRIS interval")
    if ending not in ("", None):
        match = re.fullmatch(r"(\d{1,2}):(\d\d)(?::(\d\d))?", str(ending).strip())
        if not match:
            raise ValueError("Invalid Time Period Ending")
        hour, minute = int(match.group(1)), int(match.group(2))
        second = int(match.group(3) or "0")
        if (not 0 <= hour <= 24 or not 0 <= minute < 60 or not 0 <= second < 60
                or (hour == 24 and (minute or second))):
            raise ValueError("Off-grid Time Period Ending")
        end_sec = hour * 3600 + minute * 60 + second
        if slot is not None:
            if slot == 95 and end_sec == 0:
                end_sec = 86400
            if not 0 <= end_sec - slot * 900 <= 900:
                raise ValueError("Inconsistent WebTRIS interval and ending")
        elif minute in (0, 15, 30, 45) and second == 0:
            slot = (hour * 4 + minute // 15 - 1) % 96
        elif 0 <= end_sec < 86400 and end_sec % 900 in (840, 899):
            slot = end_sec // 900
        else:
            raise ValueError("Off-grid Time Period Ending")
    if slot is None or not 0 <= slot < 96:
        raise ValueError("Expected a 15-minute WebTRIS interval")
    return slot


def normalize_site(rows, site, audit, writer=None):
    """Intersect the local report dates with the UTC grid before parsing volumes."""
    values = np.full(WINDOW["max_complete_slots_per_site"], np.nan)
    for row in rows:
        if str(row.get("Site ID", site)) != site:
            raise ValueError("WebTRIS report site mismatch")
        day = str(row["Report Date"])[:10]
        if not WINDOW["inclusive_date_start"] <= day <= WINDOW["inclusive_date_end"]:
            raise ValueError("Report date outside authorized local dates")
        slot = _interval(row)
        wall = datetime.fromisoformat(day) + slot*STEP
        utc = london_to_utc(wall)
        if day == WINDOW["api_query_local_dates"][0] and START - 4*STEP <= utc < START:
            audit["discarded_pre_utc_bst_rows"] += 1
            audit["outside_utc_window"] += 1
            continue
        if not START <= utc < STOP:
            raise ValueError("Report interval outside authorized UTC window")
        idx, remainder = divmod(utc - START, STEP)
        if remainder or not 0 <= idx < len(values):
            raise ValueError("Off-grid UTC observation")
        raw = row["Total Volume"]
        if writer is not None:
            writer.writerow((site, day, row.get("Time Period Ending"), slot, row.get("Avg Speed"), raw, site))
        volume = np.nan if raw in ("", None) else float(raw)
        if np.isnan(volume):
            audit["missing_volume"] += 1
            continue
        if not isfinite(volume) or volume < 0:
            raise ValueError("Negative or infinite WebTRIS volume")
        if np.isnan(values[idx]):
            values[idx] = volume
        else:
            audit["duplicates_summed"] += 1
            values[idx] += volume
    audit["valid_site_slots"] += int(np.isfinite(values).sum())
    return values


def _http_telemetry():
    return dict(http_requests_total=0, http_retries_total=0, http_status_counts={},
                pages_fetched_total=0, empty_204_sites=0)


def _reports(site, telemetry=None):
    """Reconstruct every page locally. Never follow server URLs or redirects."""
    import requests
    from scripts.v2.acquire_stage3a_webtris_dev import REPORT, TRANSIENT, _next_page

    if telemetry is None:
        telemetry = {}
    if not telemetry:
        telemetry.update(_http_telemetry())
    statuses = telemetry["http_status_counts"]
    first, last = [datetime.fromisoformat(day).strftime("%d%m%Y") for day in WINDOW["api_query_local_dates"]]
    for page in count(1):
        params = dict(sites=site, start_date=first, end_date=last, page_size=10000, page=page)
        for attempt in range(5):
            if attempt:
                time.sleep(2**(attempt-1))
                telemetry["http_retries_total"] += 1
            telemetry["http_requests_total"] += 1
            try:
                response = requests.get(REPORT, params=params, timeout=120, allow_redirects=False)
            except (requests.ConnectionError, requests.Timeout):
                key = "connection_or_timeout_error"
                statuses[key] = statuses.get(key, 0) + 1
                if attempt == 4:
                    raise
                continue
            status = response.status_code
            statuses[str(status)] = statuses.get(str(status), 0) + 1
            if 300 <= status < 400 or response.is_redirect:
                raise ValueError(f"Refusing WebTRIS redirect (HTTP {status})")
            if status not in TRANSIENT or attempt == 4:
                break
        if status == 204 or (status == 200 and not response.content.strip()):
            if page > 1:
                raise ValueError("Missing advertised WebTRIS page")
            telemetry["empty_204_sites"] += 1
            return
        if status != 200:
            raise requests.HTTPError(f"WebTRIS HTTP {status}")
        payload = response.json()
        rows, header = payload["Rows"], payload.get("Header", {})
        more = _next_page(header, params)
        if (not isinstance(rows, list) or (not rows and (more or page > 1))
                or ("totalPages" in header and more != (page < int(header["totalPages"])))):
            raise ValueError("Incomplete WebTRIS pagination")
        telemetry["pages_fetched_total"] += 1
        if not rows:
            telemetry["empty_204_sites"] += 1
        yield from rows
        if not more:
            return


def _fetch_site(site, path, audit, telemetry=None):
    """Stream HTTP rows through the London-to-UTC filter before the CSV writer."""
    from scripts.v2.acquire_stage3a_webtris_dev import COLUMNS

    with gzip.open(path, "xt", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(COLUMNS)
        if telemetry is not None and "telemetry" in signature(_reports).parameters:
            rows = _reports(site, telemetry=telemetry)
        else:
            rows = _reports(site)
        return normalize_site(rows, site, audit, writer)


def acquire(out_dir, release_authorization_json):
    root = Path(out_dir)
    panels, events, links = _authorized(root, release_authorization_json, 1)
    raw = root / RAW
    marker = raw / "acquisition_completed.json"
    if marker.exists():
        raise ValueError("Acquisition already completed")
    raw.mkdir(exist_ok=False)
    _append(root, events, **links)
    telemetry = _http_telemetry()
    telemetry["acquire_started_at_utc"] = datetime.now(UTC).isoformat()
    ids = _local_ids(panels[PANELS[-1]]["station_ids"])
    calendar = _eval_calendar()
    values = np.empty((len(calendar), len(ids)))
    audit = Counter(ambiguous_wall_time=0, nonexistent_wall_time=0, outside_utc_window=0, discarded_pre_utc_bst_rows=0,
                    missing_volume=0, duplicates_summed=0, valid_site_slots=0)
    sources, positions = {}, {}
    for j, site in enumerate(ids):
        positions[site] = j
        path = raw / f"site_{site}.csv.gz"
        values[:, j] = _fetch_site(site, path, audit, telemetry=telemetry)
        sources[site] = receipts.digest(path)
    if (values < 0).any():
        raise ValueError("Negative materialized counts")
    hashes = {}
    for panel in PANELS:
        roster = panels[panel]["station_ids"]
        columns = [positions[site] for site in _local_ids(roster)]
        y = values if columns == list(range(len(ids))) else values[:, columns]
        hashes[panel] = _save_arrays(raw / f"eval_{panel}.npz", site_ids=roster, dates_eval_ns=calendar,
                                     Y_eval_raw=y, mask_eval=np.isfinite(y))
    audit.update(unique_sites=len(ids), slots_per_site=len(calendar))
    telemetry["acquire_finished_at_utc"] = datetime.now(UTC).isoformat()
    audit_sha = _write(raw / "custody_audit.json", dict(audit, utc_half_open_window=WINDOW["utc_half_open_window"],
                                                       registry_entry_id=SPEC["registry_entry_id"],
                                                       http_telemetry=telemetry))
    manifest = dict(**links, raw_csv_gz_sha256=sources, eval_npz_sha256=hashes, custody_audit_sha256=audit_sha)
    digest = _write(raw / "custody_manifest.json", manifest)
    completed = dict(**links, custody_manifest_sha256=digest)
    _write(marker, completed)
    _seal_directory(raw)
    _append(root, events, **completed)
    return completed


def _verify_acquisition(raw, panels, completed, links):
    marker = _read(raw / "acquisition_completed.json")
    expected = dict(**links, custody_manifest_sha256=completed["custody_manifest_sha256"])
    if marker != expected or any(completed[k] != v for k, v in links.items()):
        raise ValueError("Acquisition receipt mismatch")
    path = raw / "custody_manifest.json"
    receipts.verify(path, marker["custody_manifest_sha256"])
    manifest = _read(path)
    sites = _local_ids(panels[PANELS[-1]]["station_ids"])
    if (any(manifest[k] != v for k, v in links.items()) or set(manifest["raw_csv_gz_sha256"]) != set(sites)
            or set(manifest["eval_npz_sha256"]) != set(PANELS)):
        raise ValueError("Acquisition differs from the frozen design")
    receipts.verify(raw / "custody_audit.json", manifest["custody_audit_sha256"])
    for site, digest in manifest["raw_csv_gz_sha256"].items():
        receipts.verify(raw / f"site_{site}.csv.gz", digest)
    for panel, digest in manifest["eval_npz_sha256"].items():
        receipts.verify(raw / f"eval_{panel}.npz", digest)


def _score_frozen_panel(root, panel, state):
    folder = root / FREEZE
    with np.load(folder / f"tier3a_{panel}.npz", allow_pickle=False) as arrays:
        state.update({k: arrays[k] for k in ("mu", "sd", "support", "decoder")})
        state["laplacian"] = sparse.csr_matrix(
            tuple(arrays["laplacian_" + k] for k in ("data", "indices", "indptr")),
            shape=tuple(arrays["laplacian_shape"]))
    with np.load(root / RAW / f"eval_{panel}.npz", allow_pickle=False) as data:
        dates, ids = data["dates_eval_ns"], data["site_ids"]
        if not np.array_equal(dates, _eval_calendar()) or ids.tolist() != state["station_ids"]:
            raise ValueError("Evaluation calendar or roster mismatch")
        y = data["Y_eval_raw"]
        if (y.shape != (len(dates), len(ids)) or not np.array_equal(np.isfinite(y), data["mask_eval"])
                or (y < 0).any() or np.isinf(y).any()):
            raise ValueError("Invalid materialized evaluation")
    return evaluate_panel(state, y, operational_blocks(), _load_checkpoints(folder, panel, D3),
                          _load_checkpoints(folder, panel, D4))


def score(out_dir, release_authorization_json):
    _warm_torch_serialization()
    with _offline("score", out_dir, authorization=release_authorization_json):
        root = Path(out_dir)
        panels, events, links = _authorized(root, release_authorization_json, 3)
        _verify_acquisition(root / RAW, panels, events[-1], links)
        # This reservation survives exceptions, including partial output publication.
        _write(root / "score_attempt.lock", links)
        _append(root, events, **links)
        results, summary = {}, {}
        for panel in PANELS:
            result = _score_frozen_panel(root, panel, panels.pop(panel))
            results[panel] = result
            level = result["level1"]
            summary[panel] = dict(level1={k: v for k, v in level.items() if k != "targets"},
                                  decoders=result["decoders"],
                                  q3=result["q3"]["summary"],
                                  q4_q5=_placement_summary(result["q4_q5"]["curves"]))
        identity = dict(**links, protocol_id=SPEC["protocol_id"], registry_entry_id=SPEC["registry_entry_id"],
                        custody_manifest_sha256=events[2]["custody_manifest_sha256"])
        evaluation = _write(root / "tier3b_evaluation.json", dict(**identity, panels=results))
        report = dict(**identity, evaluation_sha256=evaluation, panels=summary)
        digest = _write(root / "tier3b_summary.json", report)
        head = _append(root, events, evaluation_sha256=evaluation, summary_sha256=digest)
        return dict(summary_sha256=digest, journal_sha256=head)
