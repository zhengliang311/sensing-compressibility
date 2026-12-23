"""Time matched decoders and qualify L2 representation, placement and replay offline."""

import argparse
from contextlib import contextmanager
import faulthandler
import json
from multiprocessing import get_context
import os
from pathlib import Path
import pickle
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace

import numpy as np
from scipy import linalg, sparse
from scipy.sparse.linalg import eigsh
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from sensingcompress.v2 import data_loading as dl, decoders, phase2a, placement, receipts
from sensingcompress.v2 import representation as rep


def _synthetic(n):
    """Signed hourly observations with regional variation and missing sensors."""
    rng = np.random.default_rng(20261222)
    graph = sparse.diags([1., 1.], [-1, 1], shape=(n, n), format="csr")
    phase = np.arange(192)[:, None] * (2 * np.pi / 24)
    region = rng.standard_normal((192, 6))[:, np.arange(n) * 6 // n]
    y = np.sin(phase) + .5 * region + .2 * rng.standard_normal(region.shape)
    y[rng.random(y.shape) < .03] = np.nan
    train = SimpleNamespace(y=y[:160], mask=np.isfinite(y[:160]), nonnegative=False,
                            W_phys=graph, site_ids=np.arange(n), coords=None, metadata={})
    return train, SimpleNamespace(y=y[160:], mask=np.isfinite(y[160:]))


def _training(folder):
    """Read the common NPZ layout, including panels outside the Phase 2B registry."""
    with np.load(folder / "meta.npz") as meta, np.load(folder / "train.npz") as data:
        graph = sparse.csr_matrix((meta["W_phys_sym_data"], meta["W_phys_sym_indices"],
                                   meta["W_phys_sym_indptr"]), shape=tuple(meta["W_phys_sym_shape"]))
        return SimpleNamespace(y=data["Y_train_raw"], mask=data["mask_train"], W_phys=graph,
                               site_ids=meta["site_ids"], nonnegative=meta["nonnegative"].item(),
                               coords=meta.get("coords"), metadata=json.loads(meta["metadata_json"].item()))


def d4_canary(args):
    """Use one training-only physical graph, one P2 layout and one sentinel draw."""
    import torch
    from sensingcompress.v2.transformer_d4 import D4_ALL_NAMES, fit_d4_suite, score_d4_suite

    cuda = args.device.startswith("cuda")
    if cuda and not torch.cuda.is_available():
        raise RuntimeError("CUDA requested but unavailable")
    start = perf_counter()
    if args.synthetic_n is not None:
        train, val = _synthetic(args.synthetic_n)
        panel = "synthetic"
    else:
        panel = args.panel
        train = _training(args.splits_root / panel)
    train.mask = train.mask & np.isfinite(train.y)
    t, n = train.y.shape
    fit = phase2a._prefix(train, t)
    n_supported = int(fit.support.sum())
    if n_supported < 2:
        return dict(panel=panel, n=n, train_rows=t, n_supported=n_supported,
                    status="unestimable_insufficient_supported_variation",
                    reason="Fewer than two supported varying training sites")
    pool, held = placement.sentinel_rotations(
        train.site_ids, train.W_phys, train.coords, stratify_all=True,
        group_ids=train.metadata.get("voltage_group_ids", train.metadata.get("group_ids")))[0]
    candidates = placement.eligible_candidates(pool, fit.support)
    capacity = len(candidates)
    b = (n + 4) // 5
    if capacity < b:
        return dict(panel=panel, n=n, train_rows=t, n_supported=n_supported, capacity=capacity,
                    status="unestimable_insufficient_supported_variation",
                    reason="Too few supported non-sentinel sites for a 20% canary")
    lap = sparse.csgraph.laplacian(train.W_phys, normed=True).toarray()
    # Fixed settings from the project grids avoid timing model selection as training.
    d1_params = dict(fusion="precision_raw", weight=.15, beta=.01)
    d3_params = dict(alpha_rel=.25, gamma=.02)
    cov = placement.fit_covariance(fit.z, lap, d1_params).std
    sites = placement.a_optimal(cov, candidates, max_budget=b, target_weights=fit.target_var)
    common = fit.filled, fit.mu, fit.sd, cov, lap, train.nonnegative
    models = dict(D1=decoders.Decoder("D1", *common),
                  D3=decoders.Decoder(decoders.D3_GRAPH, *common, param=d3_params))
    models["D3"].fit_ridge(sites)

    options = dict(device=args.device, threads=args.threads)
    tick = perf_counter()
    fits = fit_d4_suite(train, fit.mu, fit.sd, lap, sites, [b], variants=D4_ALL_NAMES,
                        max_train_rows=None, epochs=args.epochs, batch_size=args.batch_size,
                        **options)
    train_seconds = perf_counter() - tick
    if args.synthetic_n is None:
        with np.load(args.splits_root / panel / "val.npz") as data:
            val = SimpleNamespace(y=data["Y_val_raw"], mask=data["mask_val"])
    val.mask = val.mask & np.isfinite(val.y)
    observed = val.mask[:, held]
    if not observed.any():
        raise ValueError("No observed validation sentinels")
    baselines = {}
    for name, model in models.items():
        tick = perf_counter()
        pred = model.predict(sites, val.y[:, sites], val.mask[:, sites])
        err = (pred[:, held] - val.y[:, held])[observed]
        baselines[name] = dict(rmse=float(np.sqrt(np.mean(err**2))), n_cells=len(err),
                               score_seconds=perf_counter() - tick,
                               params=d1_params if name == "D1" else d3_params)
    tick = perf_counter()
    scores = score_d4_suite(fits, val, fit.mu, fit.sd, lap, sites, held,
                            nonnegative=train.nonnegative, **options)
    if cuda:
        torch.cuda.synchronize(args.device)
    score_seconds = perf_counter() - tick
    peak = max(row["max_cuda_peak_mb"] for row in scores["summary"])
    if cuda:
        peak = max(peak, torch.cuda.max_memory_allocated(args.device) / 2**20)
    # The fixed Option A counts use the measured cost per fit and validation pass.
    hours = (train_seconds + score_seconds) / len(fits) / 3600
    projection = {str(count): count * hours for count in (180, 540)}
    return dict(panel=panel, n=n, train_rows=t, validation_rows=len(val.y), budget=b,
                graph="normalized W_phys", placement="P2_phys", retained=sites, sentinels=held,
                device=args.device, threads=args.threads, batch_size=args.batch_size,
                epochs=args.epochs, wall_seconds=perf_counter() - start,
                d4_train_seconds=train_seconds, d4_score_seconds=score_seconds,
                peak_rss_mb=receipts.peak_rss_mb(), cuda_peak_mb=peak,
                projected_device_hours=projection,
                projected_gpu_hours=projection if cuda else {"180": None, "540": None},
                baselines=baselines, **scores)


def _available_bytes():
    if sys.platform == "win32":
        import ctypes as ct

        class MemoryStatus(ct.Structure):
            _fields_ = [("length", ct.c_uint32), ("load", ct.c_uint32),
                        ("total", ct.c_uint64), ("available", ct.c_uint64),
                        ("remaining", ct.c_uint64 * 5)]

        status = MemoryStatus(length=ct.sizeof(MemoryStatus))
        if not ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(status)):
            raise ct.WinError()
        return status.available

    return _linux_available_bytes(Path("/proc"), Path("/sys/fs/cgroup"))


def _linux_available_bytes(proc, cgroup):
    """Account for shared usage at every ancestor of the job's memory cgroup."""
    lines = (proc / "meminfo").read_text().splitlines()
    available = 1024 * next(int(s.split()[1]) for s in lines if s.startswith("MemAvailable:"))
    for line in (proc / "self/cgroup").read_text().splitlines():
        _, controllers, path = line.split(":", 2)
        if not controllers:
            root, limit, usage = cgroup, "memory.max", "memory.current"
        elif "memory" in controllers.split(","):
            root = cgroup / "memory"
            limit, usage = "memory.limit_in_bytes", "memory.usage_in_bytes"
        else:
            continue
        relative = Path(path.lstrip("/"))
        for parent in (relative, *relative.parents):
            bound = root / parent / limit
            if not bound.is_file():
                continue
            value = bound.read_text().strip()
            if value != "max":
                current = bound.with_name(usage)
                used = int(current.read_text()) if current.is_file() else 0
                available = min(available, int(value) - used)
    return max(0, available)


def _rss_mb():
    if sys.platform.startswith("linux"):
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
    return receipts.peak_rss_mb()


class _Progress:
    """Keep the last complete stage boundary readable even if a child is killed."""

    def __init__(self, path, row):
        self.path, self.row = path, row

    def flush(self):
        pending = self.path.with_suffix(".tmp")
        receipts.write(pending, self.row)
        pending.replace(self.path)

    def sample(self):
        self.row.update(stage_rss_mb=_rss_mb(),
                        peak_rss_mb=max(self.row.get("peak_rss_mb", 0), receipts.peak_rss_mb()))

    @contextmanager
    def stage(self, name):
        self.row["active_stage"] = name
        self.sample()
        self.flush()
        tick = perf_counter()
        try:
            yield
        finally:
            elapsed = perf_counter() - tick
            self.sample()
            self.row["stages"][name] = dict(wall_seconds=elapsed,
                                             stage_rss_mb=self.row["stage_rss_mb"],
                                             cumulative_peak_rss_mb=self.row["peak_rss_mb"])
            if sys.exc_info()[0] is None:
                self.row["active_stage"] = None
            self.flush()

    def measure(self, name, operation):
        with self.stage(name):
            return operation()


def _profile_size(n, progress):
    """Original one-graph dense L2 microbenchmark."""
    measure = progress.measure

    rng = np.random.default_rng(20261222)
    k, rows, budget = min(512, n - 1), min(1500, n), (n + 4) // 5

    def graph():
        # A connected chain with random weighted shortcuts keeps the Laplacian sparse.
        i, j = rng.integers(n, size=(2, 3 * n))
        edges = sparse.csr_matrix((rng.random(len(i)), (i, j)), shape=(n, n))
        edges += sparse.diags([1.], [1], shape=(n, n))
        return sparse.csgraph.laplacian(edges + edges.T, normed=True).tocsr()

    def covariance():
        z = rng.standard_normal((rows, n))
        z[:, 1:] += .25 * z[:, :-1]
        z -= z.mean(0)
        return placement.ledoit_wolf(z)[1]

    lap = measure("graph", graph)
    # Run the low-memory method first so dense allocations cannot inflate its RSS.
    small = measure("eigsh", lambda: eigsh(
        lap, k=k, which="SA", v0=rng.standard_normal(n), tol=1e-8)[0])
    full = measure("eigh", lambda: linalg.eigh(
        lap.toarray(order="F"), overwrite_a=True, check_finite=False, driver="evr")[0])
    cov = measure("covariance", covariance)
    measure("cholesky", lambda: linalg.cholesky(cov, check_finite=False))
    order = measure("schur_placement", lambda: placement.a_optimal(
        cov, np.arange(n), max_budget=budget))
    progress.row.update(graph_nnz=lap.nnz, k=k, train_rows=rows, schur_steps=len(order),
                        max_abs_eigenvalue_error=float(np.max(np.abs(small - full[:k]))))


FUSION = dict(fusion="precision_raw", weight=.15, beta=.01)


def _panel(n, rows):
    """Signed regional signals with unequal scales and intermittent observations."""
    rng = np.random.default_rng(20261222)
    y = rng.standard_normal((rows + 32, n))
    scale = rng.uniform(.5, 2., n)
    regions = np.arange(n) * 6 // n
    for start in range(0, len(y), 512):
        block = y[start:start + 512]
        block *= .1
        block += .5 * rng.standard_normal((len(block), 6))[:, regions]
        block += np.sin(np.arange(start, start + len(block))[:, None] * (2 * np.pi / 24))
        block *= scale
        block[rng.random(block.shape) < .03] = np.nan
    graph = sparse.diags([1., 1.], [-1, 1], shape=(n, n), format="csr")
    train = SimpleNamespace(y=y[:rows], mask=np.isfinite(y[:rows]), W_phys=graph, nonnegative=False)
    val = SimpleNamespace(y=y[rows:].copy(), mask=np.isfinite(y[rows:]))
    return train, val


def _sparse_fusion(lw, lap):
    """placement._fused's precision_raw update, adding the CSR prior in place."""
    precision = placement._inverse(lw)
    prior = (lap + FUSION["beta"] * sparse.eye(lap.shape[0], format="csr")).tocoo()
    scale = precision.trace() / prior.diagonal().sum()
    precision *= 1 - FUSION["weight"]
    precision[prior.row, prior.col] += FUSION["weight"] * scale * prior.data
    return placement._inverse(precision)


def _spectrum(lap, z):
    if sparse.issparse(lap):
        # Exercise ARPACK even on the small parity panels.
        u, _, info = rep.sparse_basis_and_bandwidth(
            lap, z, k_init=min(512, max(1, lap.shape[0] // 5)))
        return u, info
    u = rep._basis(lap)
    energy = rep._energy(z.T @ z, u)
    k = rep._k95(energy)
    return u, dict(k_requested=len(u), k_resolved=k, energy_captured=energy[:k].sum(),
                   used_sparse=False, truncated_below_target=False)


def _layout(fit, fraction):
    n = len(fit.sd)
    pool, held = placement.sentinels(n)
    pool = placement.eligible_candidates(pool, fit.support)
    budget = placement.budget_record(int(np.ceil(n * fraction)), len(pool))
    return pool, held, budget


def _production(progress, state_path):
    """One final fit with fixed equal graph weights and a grid precision prior."""
    row, measure = progress.row, progress.measure
    n, rows = row["n"], row["train_rows"]
    with progress.stage("training"):
        train, val = _panel(n, rows)
        fit = phase2a._prefix(train, rows)
        graph = train.W_phys
        del train, fit.filled
        pool, held, budget = _layout(fit, row["max_budget_frac"])
        row.update(**budget, n_supported=int(fit.support.sum()), fusion=FUSION)
    use_sparse = row["sparse_layers"]
    layers = rep.sparse_layers if use_sparse else rep.layers
    combine = rep.combine_sparse if use_sparse else rep.combine
    with progress.stage("layers"):
        laps = layers(fit.z, graph)
        row["layer_nnz"] = [lap.nnz if use_sparse else np.count_nonzero(lap) for lap in laps]
    with progress.stage("combine"):
        lap = combine(laps, np.full(5, .2))
        del laps
    with progress.stage("spectral"):
        basis, info = _spectrum(lap, fit.z)
        row["spectral"] = info
        fit.basis = SimpleNamespace(metrics=dict(K_std=info["k_resolved"]))
        del basis
    with progress.stage("ledoit_wolf"):
        lw = placement.ledoit_wolf(fit.z)[1]
        del fit.z
    with progress.stage("fusion"):
        fit.decoder = (_sparse_fusion(lw, lap) if use_sparse else
                       placement._fused(lw, placement._inverse(lw), lap, **FUSION))
        del lw, lap
    sites = measure("schur_placement", lambda: placement.a_optimal(
        fit.decoder, pool, max_budget=budget["effective_b"], target_weights=fit.target_var))
    row["schur_steps"] = len(sites)
    row["validation"] = measure("validation", lambda: phase2a._service(
        fit, val.y, val.mask, held, sites))
    with progress.stage("save_state"):
        # Phase 2C retains the decoder, fit statistics and design for scoring.
        fit.W_sym = graph
        with state_path.open("wb") as stream:
            pickle.dump((fit, val, held, sites), stream, protocol=5)
        row["state_bytes"] = state_path.stat().st_size


def _replay(progress, state_path):
    with progress.stage("cold_restart"):
        with state_path.open("rb") as stream:
            fit, val, held, sites = pickle.load(stream)
        score = phase2a._service(fit, val.y, val.mask, held, sites)
        row = progress.row
        row["restart_exact_match"] = (score == row["validation"] and
                                      len(sites) == row["schur_steps"] and
                                      fit.basis.metrics["K_std"] == row["spectral"]["k_resolved"])
        if not row["restart_exact_match"]:
            raise ValueError("Cold restart changed the validation result or fitted design")


def _parity_path(laps, weights, fit, val, pool, held, budgets, progress):
    is_sparse = sparse.issparse(laps[0])
    prefix = "sparse_" if is_sparse else "dense_"
    combine = rep.combine_sparse if is_sparse else rep.combine
    with progress.stage(prefix + "spectral"):
        equal = combine(laps, np.full(5, .2))
        base, std = _spectrum(equal, fit.z)
        lap = combine(laps, weights)
        u, opt = _spectrum(lap, fit.z)
        k = opt["k_resolved"]
        if k > base.shape[1]:
            base = rep._low_modes(equal, k)[0]
        # retention uses K_optw for both bases, independently of K_std.
        fitted = SimpleNamespace(U=u, metrics={"K_optw": k}, controls={"R1_std_eq": base[:, :k]})
        retained = rep.retention(fitted, phase2a._later(fit, val.y, val.mask))
    # The training optimum can be a single layer. Exercise the equal five-layer
    # prior used in production-l2 as well, on exactly the same held cells.
    operators = {"placements": lap}
    if not np.all(weights == .2):
        operators["equal_weight_placements"] = equal
    results = {}
    for label, operator in operators.items():
        stage = prefix + ("equal_" if operator is equal else "")
        with progress.stage(stage + "covariance"):
            fit.decoder = (_sparse_fusion(placement.ledoit_wolf(fit.z)[1], operator) if is_sparse
                           else placement.fit_covariance(fit.z, operator, FUSION).std)
        layouts = {}
        for name, targets in (("P2_phys", fit.target_var), ("P2_std", fit.support.astype(float))):
            with progress.stage(stage + name):
                order = placement.a_optimal(fit.decoder, pool, max_budget=max(budgets),
                                            target_weights=targets)
                scores = phase2a._curve(fit, val.y, val.mask, held, order, budgets)
                layouts[name] = (order, np.array([score["rmse"] for score in scores]))
        results[label] = (fit.decoder, layouts)
    return SimpleNamespace(std=std, opt=opt, retained=retained, results=results)


def _parity(progress):
    row = progress.row
    n, rows = row["n"], row["train_rows"]
    with progress.stage("training"):
        train, val = _panel(n, rows)
        fit = phase2a._prefix(train, rows)
        pool, held, budget = _layout(fit, row["max_budget_frac"])
        b = budget["effective_b"]
        budgets = sorted({min(b, (pct * n + 99) // 100) for pct in phase2a.PERCENT} | {b})
        row.update(**budget, budgets=budgets, fusion=FUSION)
    with progress.stage("choose_weights"):
        # Fix the same inner-training decision for the two final refits.
        stop = max(5, 3 * rows // 4)
        inner = phase2a._prefix(train, stop)
        hold = phase2a._later(inner, train.y[stop:], train.mask[stop:])
        weights, _ = rep.choose_weights(rep.layers(inner.z, train.W_phys), inner.z, hold,
                                        supported_mask=inner.support)
        row["weights"] = weights
    dense = progress.measure("dense_layers", lambda: rep.layers(fit.z, train.W_phys))
    csr = progress.measure("sparse_layers", lambda: rep.sparse_layers(fit.z, train.W_phys))
    with progress.stage("compare_layers"):
        row["layer_nnz"] = [lap.nnz for lap in csr]
        row["max_abs_laplacian_diff"] = max(np.max(np.abs(d - s.toarray()))
                                            for d, s in zip(dense, csr, strict=True))
    reference, actual = [_parity_path(laps, weights, fit, val, pool, held, budgets, progress)
                         for laps in (dense, csr)]
    with progress.stage("compare"):
        tol = 1e-12
        row["spectral"] = dict(std=actual.std, optw=actual.opt)
        errors = int(row["max_abs_laplacian_diff"] >= tol)
        for name, d, s in (("K_std", reference.std, actual.std), ("K_optw", reference.opt, actual.opt)):
            row[name] = dict(dense=d["k_resolved"], sparse=s["k_resolved"])
            errors += int(d["k_resolved"] != s["k_resolved"] or s["truncated_below_target"])
        row["retention"] = {}
        for name in ("R1_std_eq", "R2_std_optw"):
            d, s = reference.retained[name], actual.retained[name]
            row["retention"][name] = dict(dense=d, sparse=s, max_abs_diff=abs(d - s))
            errors += int(abs(d - s) >= tol)
        row["retention_max_abs_diff"] = max(r["max_abs_diff"] for r in row["retention"].values())
        row["max_abs_covariance_diff"] = 0.
        for label, (cov, layouts) in reference.results.items():
            row[label] = {}
            other_cov, other_layouts = actual.results[label]
            cov_diff = np.max(np.abs(cov - other_cov))
            row["max_abs_covariance_diff"] = max(row["max_abs_covariance_diff"], cov_diff)
            errors += int(cov_diff >= tol)
            for name, (order, rmse) in layouts.items():
                other, other_rmse = other_layouts[name]
                exact = np.array_equal(order, other)
                overlap = len(np.intersect1d(order, other))
                diff = np.max(np.abs(rmse - other_rmse))
                row[label][name] = dict(order_exact_match=exact, jaccard=overlap / (2 * b - overlap),
                                        rmse_dense=rmse, rmse_sparse=other_rmse,
                                        rmse_max_abs_diff=diff)
                errors += int(not exact) + int(diff >= tol)
        row["discrepancies"] = errors


def _worker(path, row, mode, threads, state):
    faulthandler.enable()
    progress = _Progress(path, row)
    start = perf_counter()
    row["pid"] = os.getpid()
    try:
        with threadpool_limits(limits=threads):
            if mode == "l2-memory":
                _profile_size(row["n"], progress)
            elif mode == "production-l2":
                _production(progress, state)
            elif mode == "restart":
                _replay(progress, state)
            else:
                _parity(progress)
    except Exception as exc:
        row.update(status="failed", failure_category=type(exc).__name__, error=str(exc))
        raise
    finally:
        row["wall_seconds"] = row.get("wall_seconds", 0.) + perf_counter() - start
        progress.flush()


def _run_case(row, mode, threads, directory):
    """One child per fit and a clean interpreter for the cold score.

    A Process exposes the actual exit code even on abrupt native termination.
    The child only sends small JSON records back to the parent.
    """
    path = directory / "stage_progress.json"
    row.update(stages={}, mode=mode)
    with TemporaryDirectory(dir=directory) as tmp:
        state = Path(tmp) / "state.pkl"
        for task in ([mode, "restart"] if mode == "production-l2" else [mode]):
            row.update(status="running", active_stage=task + "_startup", exit_code=None)
            progress = _Progress(path, row)
            progress.flush()
            process = get_context("spawn").Process(
                target=_worker, args=(path, row, task, threads, state))
            process.start()
            process.join()
            row.update(receipts.load(path))
            code = process.exitcode
            row.update(exit_code=code, signal=-code if code < 0 and os.name == "posix" else None)
            if code or row["active_stage"] or row.get("discrepancies"):
                row["status"] = "failed"
                row.setdefault("failure_category", "signal" if row["signal"] else
                               "parity_mismatch" if row.get("discrepancies") else "worker_exit")
                progress.flush()
                break
            row["status"] = "ok" if task != "production-l2" else "fit_complete"
            progress.flush()


def l2_memory(sizes, max_ram_gb, threads, out_dir=None):
    if out_dir is None:
        with TemporaryDirectory() as tmp:
            return l2_memory(sizes, max_ram_gb, threads, Path(tmp))
    results = []
    for n in sizes:
        theoretical = 3 * n * n * 8
        row = dict(n=n, theoretical_bytes=theoretical)
        results.append(row)
        if theoretical > max_ram_gb * 2**30:
            row.update(status="skipped", reason="max_ram_gb")
            continue
        # Schur compaction can transiently copy the residual twice. Allow extra
        # workspace for ARPACK at small sizes and leave headroom for the OS.
        working = 8 * max(4 * n * n, 8 * n * min(512, n - 1))
        if working > min(max_ram_gb * 2**30, .8 * _available_bytes()):
            row.update(status="skipped", reason="insufficient_workspace", workspace_bytes=working)
            continue
        _run_case(row, "l2-memory", threads, out_dir)
        if row["status"] == "failed":
            break
    return dict(max_ram_gb=max_ram_gb, threads=threads, rows=results)


def _qualify(args, sizes):
    parity = args.mode == "sparse-parity"
    name = args.mode.replace("-", "_") + "_benchmark.json"
    report = dict(mode=args.mode, max_ram_gb=args.max_ram_gb, threads=args.threads, rows=[])
    for n in sizes:
        # The sparse path still needs dense LW/precision and Schur workspaces.
        # The dense reference also retains adjacency and Laplacian arrays.
        dense = parity or not args.sparse_layers
        workspace = 8 * max((12 if dense else 5) * n * n + n * args.train_rows,
                            5 * n * args.train_rows)
        row = dict(n=n, train_rows=args.train_rows, max_budget_frac=args.max_budget_frac,
                   sparse_layers=parity or args.sparse_layers, workspace_bytes=workspace)
        report["rows"].append(row)
        if workspace > args.max_ram_gb * 2**30:
            row.update(status="skipped", reason="max_ram_gb")
        elif workspace > .8 * _available_bytes():
            row.update(status="skipped", reason="insufficient_workspace")
        else:
            _run_case(row, args.mode, args.threads, args.out_dir)
        receipts.write(args.out_dir / name, report)
        if row["status"] == "failed":
            break
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("d4-canary", "l2-memory", "both", "production-l2",
                                          "sparse-parity"), required=True)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "output/phase2c_benchmarks")
    parser.add_argument("--splits-root", type=Path, default=dl.SPLITS)
    parser.add_argument("--panel", default="feederbw_L0_p")
    parser.add_argument("--synthetic-n", type=int, help="Use a synthetic panel of N sites")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--sizes", help="Comma-separated site counts")
    parser.add_argument("--train-rows", type=int, default=2000)
    parser.add_argument("--max-budget-frac", type=float, default=.70)
    parser.add_argument("--sparse-layers", action=argparse.BooleanOptionalAction, default=True,
                        help="Use CSR in production-l2 (default). Parity runs both paths.")
    parser.add_argument("--max-ram-gb", type=float, default=12., help="L2 matrix budget in GiB")
    args = parser.parse_args(argv)
    if args.epochs <= 0 or args.batch_size <= 0:
        raise ValueError("epochs and batch_size must both be positive")
    defaults = {"production-l2": "1000,2000,5000,10458", "sparse-parity": "200,600,1000"}
    selected = args.sizes or defaults.get(args.mode, "1000,2000,5000,10000,17000")
    sizes = [int(n) for n in selected.split(",")]
    minimum = 6 if args.mode == "sparse-parity" else 5
    if args.train_rows < minimum or not 0 < args.max_budget_frac <= 1:
        parser.error(f"Require at least {minimum} training rows and a budget fraction in (0, 1]")
    if min(sizes) < 2 or args.threads < 1 or (args.synthetic_n is not None and args.synthetic_n < 3):
        parser.error("Require N >= 2, synthetic N >= 3 and positive thread count")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.mode in ("d4-canary", "both"):
        with threadpool_limits(limits=args.threads):
            receipts.write(args.out_dir / "d4_canary_benchmark.json", d4_canary(args))
    if args.mode in ("l2-memory", "both"):
        report = l2_memory(sizes, args.max_ram_gb, args.threads, args.out_dir)
        receipts.write(args.out_dir / "l2_memory_benchmark.json", report)
    elif args.mode in ("production-l2", "sparse-parity"):
        report = _qualify(args, sizes)
    else:
        return
    if any(row["status"] == "failed" for row in report["rows"]):
        raise SystemExit("Benchmark failed. See stage_progress.json.")


if __name__ == "__main__":
    main()
