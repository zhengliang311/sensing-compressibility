"""One natural stable-L5 static shard, retaining the original Parseval math."""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path, PurePosixPath
import pickle
import re
import socket
import sys
import time

NAME = "stage1_l5_missing_three_scales_20261020_r2"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT = ROOT / "code_snapshots" / NAME
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")


def read_config(path=None):
    path = Path(SNAPSHOT / (NAME + ".json")) if path is None else Path(path)
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("schema") != NAME or value.get("solver") != "eigsh-sm" or value.get("layer5_collapse") != "stable":
        raise ValueError("fixed original stable-L5 work order differs")
    return value


def baseline_rows(path, item):
    with Path(path).open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    if (len(rows) != 4 or {float(row["epsilon"]) for row in rows} != {0.05, 0.1, 0.2, 0.5}
            or any(row["scale_id"] != item["scale_id"] or int(row["N"]) != item["N"] or int(row["T"]) != item["T"]
                or row["spectral_contract"] != "parseval_full_lifted_projector_v2"
                or row["resolved"].lower() != "true" or row["best_certified"].lower() != "true" for row in rows)):
        raise ValueError("the accepted static baseline CSV belongs to another scale or protocol")
    return rows


def coordinates(config, *, l5, local_root=None):
    """Freeze only natural (scale,subset,omega) shards; no epsilon duplication."""
    tasks = []
    for case, item in config["cases"].items():
        path = (Path(local_root) / item["accepted_baseline"] if local_root is not None
                else Path(SNAPSHOT / item["snapshot_baseline"]))
        rows = baseline_rows(path, item)
        best = {item["scale_id"]: list(dict.fromkeys(row["best_subset"] for row in rows))}
        selected = [(role, subset, float(omega)) for role, subset in l5.targeted_configs(item["scale_id"], best)
                    if "L5" in subset.split("+") for omega in l5.omegas_for_subset(subset)]
        if len(selected) != item["expected_natural_shards"]:
            raise ValueError("original targeted L5 coordinates differ from the frozen natural-shard count")
        for role, subset, omega in selected:
            slug = subset.replace("+", "_") + "__w" + format(omega, "g")
            tasks.append(dict(case=case, scale_id=item["scale_id"], role=role, subset=subset, omega=omega,
                key=case + "__" + slug, output=str(ROOT / "data" / (NAME + "__" + case + "__" + slug))))
    if len(tasks) != 33 or len({row["key"] for row in tasks}) != 33:
        raise ValueError("exactly33 distinct original stable-L5 natural shards required")
    return tasks


def decomposition(laps, *, cap, omega, s1):
    """Original evaluate_config decomposition branch, exposing this same U."""
    if len(laps) == 1:
        operator = laps[0]
        values, basis, complete = s1.low_spectrum(operator, cap)
        call = "original_low_spectrum_dense" if complete else "original_low_spectrum_eigsh_SM_tol_1e-5"
    else:
        operator = s1.super_laplacian(laps, layer_grid_shape=(len(laps), 1), inter_layer_omega=omega,
            inter_time_tau=0.0, normalized=False)
        complete = operator.shape[0] <= 2500 and cap >= operator.shape[0]
        modes = operator.shape[0] if complete else min(cap, operator.shape[0] - 2)
        values, basis = s1.decompose_super_laplacian(operator, n_modes=modes, solver="eigsh-sm")
        call = "original_super_eigendecompose_dense" if complete else "original_super_eigendecompose_eigsh_SM_ARPACK_default_tol_0"
    return operator, values, basis, complete, call


def same_decomposition_quality(operator, values, basis, *, np):
    """Finite/order, actual residual and Gram from the one new decomposition."""
    finite = bool(np.isfinite(values).all() and np.isfinite(basis).all())
    if not finite:
        return dict(finite=False, ascending=False, maximum_relative_residual=None, gram_max_abs_error=None, numerical_candidate=False)
    residual_max = 0.0
    for start in range(0, len(values), 64):
        block = basis[:, start:start + 64]
        lam = values[start:start + 64]
        error = np.linalg.norm(operator @ block - block * lam, axis=0)
        relative = error / np.maximum(1.0, np.abs(lam)) / np.linalg.norm(block, axis=0)
        residual_max = max(residual_max, float(relative.max()))
    gram = basis.T @ basis
    gram.flat[::len(values) + 1] -= 1.0
    gram_error = float(np.max(np.abs(gram)))
    ascending = bool(np.all(np.diff(values) >= 0))
    return dict(finite=finite, ascending=ascending, maximum_relative_residual=residual_max,
        gram_max_abs_error=gram_error, numerical_candidate=bool(ascending and residual_max <= 1e-7 and gram_error <= 1e-7))


def execute(target, config, *, task, node, s1, l5, np, scipy):
    item = config["cases"][target["case"]]
    output = Path(target["output"])
    output.mkdir()  # Original source/cache/baseline and all partial outputs remain untouched.
    started = time.monotonic()
    # These trusted original TAMU/WebTRIS caches use the existing pandas runtime.
    with Path(item["cache"]).open("rb") as stream:
        cache = pickle.load(stream)
    signal = np.asarray(cache["X"], dtype=np.float64)
    if signal.shape != (item["T"], item["N"]) or not np.isfinite(signal).all():
        raise ValueError("original static cache signal shape/finiteness differs from accepted baseline")
    signal = signal - signal.mean(axis=0, keepdims=True)
    temporal, metrics = l5.collapse_layer5(cache, "stable")
    layers = s1.layer_laplacians(cache)
    layers["L5"] = s1.sparse_normalized_laplacian(temporal)
    selected = [layers[name] for name in target["subset"].split("+")]
    operator, values, basis, complete, solver_call = decomposition(selected, cap=item["n_modes_max"], omega=target["omega"], s1=s1)
    quality = same_decomposition_quality(operator, values, basis, np=np)
    if not quality["finite"]:
        raise ValueError("new L5 decomposition contains nonfinite arrays; original partial scope held")
    energy, total = s1.spectral_energy_from_evecs(signal, basis, len(selected))
    ranks, resolved, captured = s1.projector_effective_bandwidths(values, energy, total, spectrum_complete=complete)
    eps_results = [dict(epsilon=eps, r_super=int(ranks[eps]), k_star=float(ranks[eps] / len(selected)),
        rho=float(1 - ranks[eps] / (item["N"] * len(selected))), resolved=bool(resolved[eps]), cap_hit=not bool(resolved[eps]))
        for eps in s1.EPSILONS]
    baselines = baseline_rows(Path(SNAPSHOT / item["snapshot_baseline"]), item)
    report = dict(schema=NAME, state="STATIC_L5_NATURAL_SHARD_CANDIDATE_PUBLISHED", target=target,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, scope=config["scope"],
        source_cache=item["cache"], baseline_reference=str(SNAPSHOT / item["snapshot_baseline"]),
        baseline_rows_reused_without_recomputation=baselines,
        N=item["N"], T=item["T"], subset_size=len(selected), n_modes_max=item["n_modes_max"], modes_returned=len(values),
        spectrum_complete=bool(complete), solver_call=solver_call, spectral_contract=s1.SPECTRAL_CONTRACT,
        captured_energy_fraction=float(captured), total_full_lifted_energy=float(total), results=eps_results,
        layer5_metrics={key: (float(value) if np.isfinite(value) else None) for key, value in metrics.items()},
        quality=quality, elapsed_seconds=time.monotonic() - started,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__),
        decomposition_count=1, epsilon_decompositions_shared=True, graph_refit=False, static_baseline_recomputed=False,
        new_hashes_computed=False, arrays_published=False, stage1b_or_stage2_science=False,
        scientific_acceptance=False, global_count_promotion=False)
    with (output / "complete.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, allow_nan=False); stream.write("\n")
    return report


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key", required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="STATIC_L5_SHARD_NOT_EXECUTED", key=args.key)))
        return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r"t\d+", task) is None or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(name) != "2" for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("original runtime/fixed snapshot/scheduled two-CPU-node context required")
    config = read_config()
    case = args.key.split("__", 1)[0]
    item = config["cases"][case]
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if len(os.sched_getaffinity(0)) < item["cpu"] or available < item["ram_mib"] * 1024:
        raise RuntimeError("natural L5 shard requires its original measured CPU/memory allocation")
    import resource
    memory = item["ram_mib"] * 1024**2
    resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
    sys.path.insert(0, str(SNAPSHOT))
    import numpy as np
    import scipy
    import pandas
    from scripts.revision import stage1_fullscale_sweep as s1
    from scripts.revision import stage1_l5_ablation as l5
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("accepted original Python/NumPy runtime differs")
    if any(Path(module.__file__).resolve() != Path(SNAPSHOT / relative).resolve()
           for module, relative in ((s1, "scripts/revision/stage1_fullscale_sweep.py"),
                                    (l5, "scripts/revision/stage1_l5_ablation.py"))):
        raise RuntimeError("L5 numerical functions did not import the fixed original source copies")
    targets = coordinates(config, l5=l5)
    matches = [target for target in targets if target["key"] == args.key]
    if len(matches) != 1:
        raise ValueError("only one frozen original natural L5 coordinate may run")
    print(json.dumps(execute(matches[0], config, task=task, node=node, s1=s1, l5=l5, np=np, scipy=scipy), sort_keys=True, allow_nan=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
