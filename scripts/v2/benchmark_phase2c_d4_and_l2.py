"""Time one matched decoder comparison and qualify dense L2 operations offline."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from multiprocessing import get_context
from pathlib import Path
import sys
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


def _profile_size(n, threads):
    """Measure process high-water RSS in a fresh worker for each size."""
    stages = {}

    def measure(name, operation):
        tick = perf_counter()
        value = operation()
        stages[name] = dict(wall_seconds=perf_counter() - tick,
                            cumulative_peak_rss_mb=receipts.peak_rss_mb())
        return value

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

    with threadpool_limits(limits=threads):
        start = perf_counter()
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
        return dict(status="ok", wall_seconds=perf_counter() - start,
                    peak_rss_mb=receipts.peak_rss_mb(), stages=stages, graph_nnz=lap.nnz,
                    k=k, train_rows=rows, schur_steps=len(order),
                    max_abs_eigenvalue_error=float(np.max(np.abs(small - full[:k]))))


def l2_memory(sizes, max_ram_gb, threads):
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
        with ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn")) as pool:
            row.update(pool.submit(_profile_size, n, threads).result())
    return dict(max_ram_gb=max_ram_gb, threads=threads, rows=results)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("d4-canary", "l2-memory", "both"), required=True)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "output/phase2c_benchmarks")
    parser.add_argument("--splits-root", type=Path, default=dl.SPLITS)
    parser.add_argument("--panel", default="feederbw_L0_p")
    parser.add_argument("--synthetic-n", type=int, help="Use a synthetic panel of N sites")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--sizes", default="1000,2000,5000,10000,17000")
    parser.add_argument("--max-ram-gb", type=float, default=12., help="L2 matrix budget in GiB")
    args = parser.parse_args(argv)
    if args.epochs <= 0 or args.batch_size <= 0:
        raise ValueError("epochs and batch_size must both be positive")
    sizes = [int(n) for n in args.sizes.split(",")]
    if min(sizes) < 2 or args.threads < 1 or (args.synthetic_n is not None and args.synthetic_n < 3):
        parser.error("Require N >= 2, synthetic N >= 3 and positive thread count")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.mode in ("d4-canary", "both"):
        with threadpool_limits(limits=args.threads):
            receipts.write(args.out_dir / "d4_canary_benchmark.json", d4_canary(args))
    if args.mode in ("l2-memory", "both"):
        report = l2_memory(sizes, args.max_ram_gb, args.threads)
        receipts.write(args.out_dir / "l2_memory_benchmark.json", report)


if __name__ == "__main__":
    main()
