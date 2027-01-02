"""Fit Phase 3 decoders on materialized training splits and score held sites.

Each panel uses a single validation read after all requested rotations are fit.
Use --ckpt-dir to retain the fitted states between invocations. Otherwise the
runner stages them under --out-dir for the duration of one panel.
"""

import argparse
import pickle
import sys
from contextlib import nullcontext
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np
import torch
from scipy import sparse
from scipy.sparse.csgraph import laplacian
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from scripts.v2.run_phase2c_prescale_diagnostics import (
    _budget_fractions, _rotations, _split_root, _training, _validation, _weather,
)
from sensingcompress.v2 import phase2a, phase2c_controls, placement, receipts
from sensingcompress.v2.phase3_d4_scalable import (
    ScalableDecoder, fit_d4_scalable, score_d4_scalable, sentinel_metrics, topology_subsets,
)
from sensingcompress.v2.scaling_protocol import LEGACY_BUDGET_CONVENTION
from sensingcompress.v2.transformer_d4 import D4_EXTENDED_NAMES, D4_OPTION_A_7_NAMES, SEED


# Match the Phase 2C physical covariance and graph ridge. Use the same ridge
# penalty across ablations and the fixed Round 2 Tikhonov regularization.
COVARIANCE = dict(fusion="precision_raw", weight=.15, beta=.01)
LINEAR = dict(D1=COVARIANCE, D2=.01, D3_inst=dict(alpha_rel=.25, gamma=0.),
              D3_lag=dict(alpha_rel=.25, gamma=0.), D3_graph=dict(alpha_rel=.25, gamma=.02))
D4_TRAINING = dict(max_train_rows=None, val_fraction=.15, weight_decay=1e-4, k_hops=2)


def _stamp(path):
    stat = path.stat()
    return [stat.st_size, stat.st_mtime_ns]


def _complete(path, config, val_path):
    receipt = path.with_suffix(".sha256")
    if not path.is_file() or not receipt.is_file():
        return False
    if receipts.digest(path) != receipts.read(receipt).strip():
        return False
    result = receipts.load(path)
    return (all(result.get(k) == v for k, v in config.items())
            and result["validation_file"] == _stamp(val_path))


def _publish(path, result):
    tmp, receipt = path.with_suffix(".json.tmp"), path.with_suffix(".sha256.tmp")
    receipts.write(tmp, result)
    receipt.write_text(receipts.digest(tmp) + "\n", encoding="ascii")
    tmp.replace(path)
    receipt.replace(path.with_suffix(".sha256"))


def _jobs(args):
    # Lag and graph heads share a design and ridge coefficients. Only the
    # prediction of the graph head is smoothed.
    grouped = {}
    for name in args.linear_baselines:
        key = "D3_lag" if name == "D3_graph" else name
        grouped.setdefault(key, []).append(name)
    for key, names in grouped.items():
        yield key, names, None
    for name in args.variants:
        for seed in args.seeds:
            yield f"{name}_{seed}", [name], seed


def _fit_one(path, identity, decoder, name, seed, train, fit, lap, sites, args):
    """Read just the header on resume. Only completed states get the final name."""
    if path.is_file():
        if seed is None:
            with path.open("rb") as stream:
                previous = pickle.load(stream)
        else:
            previous = torch.load(path, mmap=True, weights_only=True)[0]
        if previous == identity:
            return
    tmp = path.with_suffix(".tmp")
    if seed is None:
        if args.device.startswith("cuda"):
            torch.cuda.reset_peak_memory_stats(args.device)
        start = perf_counter()
        state = decoder.fit_ridge(sites)
        decoder.ridge_fit = None
        meta = dict(train_seconds=perf_counter() - start, peak_rss_mb=receipts.peak_rss_mb(),
                    cuda_peak_mb=_cuda_peak(args.device))
        with tmp.open("wb") as stream:
            pickle.dump(identity, stream, protocol=5)
            pickle.dump((meta, state), stream, protocol=5)
    else:
        state, meta = fit_d4_scalable(
            train.y, train.mask, fit.mu, fit.sd, lap, sites, name, args.epochs,
            seed=seed, device=args.device, batch_size=args.batch_size, patience=args.patience,
            **D4_TRAINING)
        # The graph and sites recreate all fixed buffers at scoring time.
        for key in ("sites", "bias", "support_mask"):
            state["weights"].pop(key, None)
        torch.save((identity, meta, state), tmp)
    tmp.replace(path)
    print(f"Fit {path.stem}", flush=True)


def _cuda_peak(device):
    return torch.cuda.max_memory_allocated(device) / 2**20 if device.startswith("cuda") else 0.


def _fit_rotation(config, train, fit, cov, lap, pair, cache, args):
    start = perf_counter()
    pool, held = pair
    candidates = placement.eligible_candidates(pool, fit.support)
    budgets = sorted({ceil(f * len(train.site_ids)) for f in args.budget_fracs})
    if budgets[-1] > len(candidates):
        raise ValueError(f"Need {budgets[-1]} supported candidates, found {len(candidates)}")
    sites = placement.a_optimal(cov, candidates, max_budget=budgets[-1],
                                target_weights=fit.target_var)
    models = {name: ScalableDecoder(name, fit.filled, fit.mu, fit.sd, cov, lap,
                                    train.nonnegative, param=LINEAR[name],
                                    device=args.device, targets=held)
              for name in args.linear_baselines}
    jobs = []
    for b in budgets:
        prefix = f"{config['panel']}_r{config['rotation']}_b{b}"
        identity = dict(config, retained=sites[:b].tolist(), sentinels=held.tolist())
        subsets = topology_subsets(lap, sites[:b], held)
        for key, names, seed in _jobs(args):
            path = None
            if key not in ("D1", "D2"):
                extension = "pkl" if seed is None else "pt"
                path = cache / f"{prefix}_{key}.{extension}"
                _fit_one(path, identity, models.get(names[0]), names[0], seed,
                         train, fit, lap, sites[:b], args)
            jobs.append((b, names, seed, path, subsets))
    result = dict(config, budgets=budgets, n_candidates=len(candidates),
                  retained=sites, sentinels=held, sentinel_ids=train.site_ids[held],
                  layouts=[dict(b=b, retained=sites[:b], retained_ids=train.site_ids[sites[:b]])
                           for b in budgets],
                  fit_seconds=perf_counter() - start)
    return result, jobs, models


def _score_job(job, models, fit, lap, val, held, sites, device):
    b, names, seed, path, subsets = job
    if path is None:
        # D1 and D2 use the common training covariance and graph directly.
        meta = dict(train_seconds=0., peak_rss_mb=receipts.peak_rss_mb(), cuda_peak_mb=0.)
    elif seed is not None:
        _, meta, state = torch.load(path, mmap=True, weights_only=True)
    else:
        with path.open("rb") as stream:
            pickle.load(stream)  # training identity
            meta, state = pickle.load(stream)
    rows = []
    support = fit.target_var > 0
    for name in names:
        if device.startswith("cuda"):
            torch.cuda.reset_peak_memory_stats(device)
        tick = perf_counter()
        row = dict(meta, b=b, model=name, seed=seed)
        if seed is None:
            model = models[name]
            if path is not None:
                model.ridge_fit = state
            pred = model.predict(sites, val.y[:, sites], val.mask[:, sites])
            model.ridge_fit = None
            cost = sentinel_metrics(pred, val.y, val.mask, fit.sd, held,
                                    support=support, subsets=subsets)
            cost.update(params=LINEAR[name], score_seconds=perf_counter() - tick)
        else:
            _, cost = score_d4_scalable(
                state, val.y, val.mask, fit.mu, fit.sd, lap, sites, name,
                nonnegative=fit.nonnegative, device=device, sentinels=held,
                sentinels_only=True, support=support, subsets=subsets)
            cost.pop("constrained_sites", None)
            cost.pop("fallback_sites", None)
            row["stop_epoch"] = row["epochs"]
        row.update(cost)
        row.update(wall_seconds=meta["train_seconds"] + (perf_counter() - tick),
                   peak_rss_mb=max(meta["peak_rss_mb"], receipts.peak_rss_mb()),
                   cuda_peak_mb=max(meta["cuda_peak_mb"], _cuda_peak(device)))
        rows.append(row)
    return rows


def _summary(rows):
    groups = {}
    for row in rows:
        groups.setdefault((row["b"], row["model"]), []).append(row)
    for (b, name), group in groups.items():
        result = dict(b=b, model=name, n_seeds=len(group), n_cells=group[0]["n_cells"],
                      mean_train_seconds=np.mean([r["train_seconds"] for r in group]),
                      mean_latency_ms=np.mean([r["latency_ms"] for r in group]),
                      max_cuda_peak_mb=max(r["cuda_peak_mb"] for r in group))
        for metric in ("rmse", "equal_site_standardized_rmse"):
            values = [r[metric] for r in group if r[metric] is not None]
            result["mean_" + metric] = np.mean(values) if values else None
            result["std_" + metric] = np.std(values) if values else None
        yield result


def _score_rotation(result, jobs, models, fit, lap, val, shared_seconds):
    start = perf_counter()
    held, sites = result["sentinels"], result["retained"]
    if not val.mask[:, held].any():
        raise ValueError(f"No observed validation sentinels for {result['panel']}")
    baselines, per_seed, groups = [], [], {}
    for job in jobs:
        b, _, seed, _, (constrained, fallback) = job
        comparison = groups.setdefault(b, dict(b=b, constrained_sentinels=constrained,
                                               fallback_sentinels=fallback, scores=[]))
        for row in _score_job(job, models, fit, lap, val, held, sites[:b], result["device"]):
            if seed is None:
                baselines.append(row)
            else:
                row["reached_epoch_cap"] = row["epochs"] == result["max_epochs"]
                per_seed.append(row)
            comparison["scores"].append({k: v for k, v in row.items()
                                         if k in ("model", "seed") or "_only_" in k})
    scores = baselines + per_seed
    result.update(validation_rows=len(val.y), n_fits=len(per_seed), per_seed=per_seed,
                  summary=list(_summary(per_seed)), baselines=baselines,
                  subset_aligned_comparison=list(groups.values()),
                  shared_seconds=shared_seconds, score_seconds=perf_counter() - start,
                  cuda_peak_mb=max(row["cuda_peak_mb"] for row in scores),
                  peak_rss_mb=max(row["peak_rss_mb"] for row in scores))
    result["wall_seconds"] = shared_seconds + result["fit_seconds"] + result["score_seconds"]


def _run_panel(panel, args):
    root = _split_root(panel, args.splits_root)
    folder = root / panel
    files = [folder / "train.npz", folder / "meta.npz"]
    if panel.startswith("feederbw_"):
        files.append(root / "origin_weather_graphs.json")
    config = dict(panel=panel, splits_root=str(root.resolve()),
                  training_files={p.name: _stamp(p) for p in files},
                  budget_fracs=[float(f) for f in args.budget_fracs],
                  budget_convention=LEGACY_BUDGET_CONVENTION, placement="P2_phys",
                  covariance=COVARIANCE, variants=args.variants, seeds=args.seeds,
                  d4_training=D4_TRAINING,
                  linear_baselines=args.linear_baselines, max_epochs=args.epochs,
                  batch_size=args.batch_size, patience=args.patience, device=args.device,
                  sparse_layers=args.sparse_layers, threads=args.threads)
    pending = {}
    for rot in args.rotations:
        path = args.out_dir / f"phase3_d4_{panel}_r{rot}.json"
        request = dict(config, rotation=rot)
        if args.skip_existing and _complete(path, request, folder / "val.npz"):
            print(f"Skipped {path.name}", flush=True)
        else:
            pending[path] = request
    if not pending:
        return

    start = perf_counter()
    train = _training(panel, root)
    train.mask = train.mask & np.isfinite(train.y)
    if phase2c_controls.is_feederbw(train, panel):
        groups = train.metadata.get("voltage_group_ids", train.metadata.get("group_ids"))
        if groups is None:
            raise ValueError("FeederBW needs the Phase 2C grouped sentinel split")
    pairs = phase2c_controls.selection_cohort(train, _weather(panel, root, train))[1]
    fit = phase2a._prefix(train, len(train.y))
    graph = sparse.csr_matrix(train.W_phys) if args.sparse_layers else train.W_phys
    lap = laplacian(graph, normed=True)
    if sparse.issparse(lap):
        lap = lap.tocsr()
    cov = placement.fit_covariance(fit.z, lap, COVARIANCE).std
    del fit.z
    shared_seconds = perf_counter() - start
    staging = (nullcontext(args.ckpt_dir) if args.ckpt_dir else
               TemporaryDirectory(prefix="d4_", dir=args.out_dir))
    with staging as cache:
        runs = {}
        for path, request in pending.items():
            pair = pairs[request["rotation"]]
            runs[path] = _fit_rotation(request, train, fit, cov, lap, pair, Path(cache), args)
        # All designs, linear fits and D4 weights are now fixed for this panel.
        panel_info = dict(unit=train.unit, train_rows=len(train.y), n_nominal=len(train.site_ids),
                          n_supported=int(fit.support.sum()),
                          realized_backend="sparse_csr" if sparse.issparse(lap) else "dense")
        del train, cov
        tick = perf_counter()
        val = _validation(panel, root)
        val.mask = val.mask & np.isfinite(val.y)
        shared_seconds += perf_counter() - tick
        for path, (result, jobs, models) in runs.items():
            result.update(panel_info, validation_file=_stamp(folder / "val.npz"))
            _score_rotation(result, jobs, models, fit, lap, val, shared_seconds)
            _publish(path, result)
            print(f"Scored {path.name}", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--splits-root", type=Path, action="append", required=True)
    parser.add_argument("--panels", required=True)
    parser.add_argument("--rotations", type=_rotations, default="0")
    parser.add_argument("--budget-fracs", type=_budget_fractions, default="0.10,0.20,0.50")
    parser.add_argument("--variants", default=",".join(D4_OPTION_A_7_NAMES),
                        help="Comma-separated D4 variants. Pass '' for a linear-only run.")
    parser.add_argument("--linear-baselines", default=",".join(LINEAR),
                        help="Comma-separated linear models. Pass '' for a D4-only run.")
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--epochs", type=int, default=80)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--patience", type=int, default=6)
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--sparse-layers", action="store_true",
                        help="Use CSR graph layers (automatic for sparse splits).")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--skip-existing", action="store_true")
    parser.add_argument("--ckpt-dir", type=Path)
    args = parser.parse_args(argv)

    def names(value, allowed=None):
        items = [name.strip() for name in value.split(",")] if value else []
        if len(set(items)) != len(items) or not all(items):
            parser.error("Names must be distinct and nonempty")
        if allowed is not None and not set(items) <= set(allowed):
            parser.error("Choose from " + ", ".join(allowed))
        return items

    args.panels = names(args.panels)
    args.variants = names(args.variants, D4_EXTENDED_NAMES)
    args.linear_baselines = names(args.linear_baselines, LINEAR)
    if not args.panels or not (args.variants or args.linear_baselines):
        parser.error("Select at least one panel and one decoder")
    if min(args.seeds, args.epochs, args.batch_size, args.patience, args.threads) < 1:
        parser.error("Seeds, epochs, batch size, patience and threads must be positive")
    if args.device.startswith("cuda") and not torch.cuda.is_available():
        parser.error("CUDA unavailable, use --device cpu for a CPU run")
    args.seeds = list(range(SEED, SEED + args.seeds))
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.ckpt_dir:
        args.ckpt_dir.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(args.threads)
    with threadpool_limits(limits=args.threads):
        for panel in args.panels:
            _run_panel(panel, args)


if __name__ == "__main__":
    main()
