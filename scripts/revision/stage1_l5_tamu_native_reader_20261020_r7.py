"""Two linked L5-alone pilots: native pandas reader, unchanged original math."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import pickle
import re
import socket
import sys
import time

NAME = "stage1_l5_tamu_native_reader_20261020_r7"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT = ROOT / "code_snapshots" / NAME
ORIGINAL = ROOT / "code_snapshots/stage1_l5_missing_three_scales_20261020_r2"
READER_TOOL = ROOT / "software_readers/stage1_l5_tamu_pandas232_reader_20261020_r7"
READER = READER_TOOL / "site"
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
PILOTS = ("tamu_load__L5__w1", "tamu_v2k__L5__w1")


def original_adapter():
    path = Path(ORIGINAL / "stage1_l5_missing_three_scales_20261020_r2.py")
    spec = importlib.util.spec_from_file_location("original_static_l5_adapter", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def native_cache_metadata(cache, item, *, np, pandas, sparse):
    """Observe the original metadata/axis without rebuilding or coercing it."""
    raw = cache["X"]
    if not isinstance(raw, np.ndarray) or raw.dtype != np.dtype("float64") or raw.shape != (item["T"], item["N"]):
        raise ValueError("native original float64 signal shape/dtype differs")
    coords, dates = cache["coords"], cache["dates"]
    if (not isinstance(coords, pandas.DataFrame) or len(coords) != item["N"] or not coords.index.is_unique
            or not isinstance(dates, pandas.DatetimeIndex) or len(dates) != item["T"] or not dates.is_unique
            or not dates.is_monotonic_increasing):
        raise ValueError("native original physical/time axis metadata differs")
    layer_records = []
    for key in ("W_road", "W_dist", "W_corr", "W_mi", "W_gran"):
        value = cache[key]
        if not sparse.issparse(value) or value.shape != (item["N"], item["N"]):
            raise ValueError("native original layer shape/type differs: " + key)
        layer_records.append(dict(key=key, dtype=str(value.dtype), shape=list(value.shape), nnz=value.nnz))
    slices = cache["W_layer5"]
    if not isinstance(slices, list) or not slices or any(not sparse.issparse(value) or value.shape != (item["N"], item["N"]) for value in slices):
        raise ValueError("native original ordered L5 slices differ")
    string_columns = []
    for column, dtype in coords.dtypes.items():
        if isinstance(dtype, pandas.StringDtype):
            na = "pd.NA" if dtype.na_value is pandas.NA else "NaN" if np.isnan(dtype.na_value) else "UNRECOGNIZED"
            if na == "UNRECOGNIZED":
                raise ValueError("original string missing-value semantics unrecognized")
            string_columns.append(dict(column=str(column), storage=dtype.storage, na_value=na))
    return dict(native_full_cache_load_completed=True, original_X_dtype=str(raw.dtype), physical_axis_dtype=str(coords.index.dtype),
        physical_axis_length=len(coords), time_axis_dtype=str(dates.dtype), time_axis_length=len(dates),
        time_first=dates[0].isoformat(), time_last=dates[-1].isoformat(), time_zone=str(dates.tz),
        original_coords_string_columns=string_columns, original_layers=layer_records,
        original_l5_slice_count=len(slices), original_l5_slice_order_preserved=True,
        cache_metadata_coerced=False, compatibility_monkeypatch=False)


def execute(row, config, *, task, node, old, s1, l5, np, scipy, pandas, sparse):
    target, item = row["target"], config["cases"][row["target"]["case"]]
    output = Path(target["output"])
    output.mkdir()
    started = time.monotonic()
    if Path(item["cache"]).stat().st_size != item["observed_cache_bytes"]:
        raise ValueError("recorded original cache byte size changed")
    with Path(item["cache"]).open("rb") as stream:
        cache = pickle.load(stream)  # Native pandas2.3.2 only; no constructor/state patch.
    native = native_cache_metadata(cache, item, np=np, pandas=pandas, sparse=sparse)
    signal = np.asarray(cache["X"], dtype=np.float64)
    if not np.isfinite(signal).all():
        raise ValueError("original static cache contains nonfinite signal")
    signal = signal - signal.mean(axis=0, keepdims=True)
    temporal, metrics = l5.collapse_layer5(cache, "stable")
    layers = s1.layer_laplacians(cache)
    layers["L5"] = s1.sparse_normalized_laplacian(temporal)
    selected = [layers[name] for name in target["subset"].split("+")]
    operator, values, basis, complete, solver_call = old.decomposition(selected, cap=item["n_modes_max"], omega=target["omega"], s1=s1)
    quality = old.same_decomposition_quality(operator, values, basis, np=np)
    if not quality["finite"]:
        raise ValueError("new L5 decomposition contains nonfinite arrays")
    energy, total = s1.spectral_energy_from_evecs(signal, basis, len(selected))
    ranks, resolved, captured = s1.projector_effective_bandwidths(values, energy, total, spectrum_complete=complete)
    eps_results = [dict(epsilon=eps, r_super=int(ranks[eps]), k_star=float(ranks[eps] / len(selected)),
        rho=float(1 - ranks[eps] / (item["N"] * len(selected))), resolved=bool(resolved[eps]), cap_hit=not bool(resolved[eps])) for eps in s1.EPSILONS]
    baselines = old.baseline_rows(Path(ORIGINAL / item["snapshot_baseline"]), item)
    report = dict(schema=NAME, state="TAMU_NATIVE_READER_L5_PILOT_CANDIDATE_PUBLISHED", target=target,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, scope=config["scope"],
        original_failed_task_id=row["original_failed_task_id"], original_failed_output_preserved=row["original_output"],
        source_cache=item["cache"], native_cache_metadata=native, reader_tool=str(READER_TOOL), reader_target=str(READER),
        original_scientific_adapter=str(ORIGINAL / "stage1_l5_missing_three_scales_20261020_r2.py"),
        baseline_reference=str(ORIGINAL / item["snapshot_baseline"]), baseline_rows_reused_without_recomputation=baselines,
        N=item["N"], T=item["T"], subset_size=len(selected), n_modes_max=item["n_modes_max"], modes_returned=len(values),
        spectrum_complete=bool(complete), solver_call=solver_call, spectral_contract=s1.SPECTRAL_CONTRACT,
        captured_energy_fraction=float(captured), total_full_lifted_energy=float(total), results=eps_results,
        layer5_metrics={key: (float(value) if np.isfinite(value) else None) for key, value in metrics.items()},
        quality=quality, elapsed_seconds=time.monotonic() - started,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__, pandas=pandas.__version__),
        numerical_package_paths=dict(numpy=np.__file__, scipy=scipy.__file__), pandas_path=pandas.__file__,
        decomposition_count=1, epsilon_decompositions_shared=True, graph_refit=False, static_baseline_recomputed=False,
        new_hashes_computed=False, arrays_published=False, stage1b_or_stage2_science=False,
        source_cache_modified=False, shared_environment_upgrade=False, scientific_acceptance=False, global_count_promotion=False)
    with (output / "complete.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, allow_nan=False); stream.write("\n")
    return report


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--key", required=True); parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="TAMU_LINKED_L5_PILOT_NOT_EXECUTED", key=args.key))); return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r"t\d+", task) is None or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(name) != "2" for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed new two-CPU scheduled pilot context required")
    config = json.loads(Path(SNAPSHOT / (NAME + ".json")).read_text(encoding="utf-8"))
    if config.get("schema") != NAME or config.get("reader_target") != str(READER) or config.get("original_snapshot") != str(ORIGINAL):
        raise RuntimeError("fixed linked reader/scientific-source binding differs")
    rows = [row for row in config["targets"] if row["target"]["key"] == args.key and row["phase"] == "pilot"]
    if args.key not in PILOTS or len(rows) != 1 or rows[0]["target"]["subset"] != "L5" or rows[0]["target"]["omega"] != 1:
        raise RuntimeError("only the two original L5-alone pilot coordinates are released")
    row = rows[0]; item = config["cases"][row["target"]["case"]]
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if len(os.sched_getaffinity(0)) < 2 or available < 8388608:
        raise RuntimeError("original2CPU/8GiB pilot admission held")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (8192 * 1024**2, 8192 * 1024**2))
    ready = json.loads(Path(READER_TOOL / "READY.json").read_text(encoding="utf-8"))
    if (ready.get("state"), ready.get("reader_target"), ready.get("native_nan_semantics")) != ("TAMU_PANDAS232_NATIVE_READER_SOFTWARE_READY_ONLY", str(READER), True):
        raise RuntimeError("actual native reader software-ready record absent")
    sys.path.insert(0, str(ORIGINAL)); sys.path.insert(0, str(READER))
    import numpy as np
    import scipy
    import scipy.sparse as sparse
    import pandas
    from scripts.revision import stage1_fullscale_sweep as s1
    from scripts.revision import stage1_l5_ablation as l5
    old = original_adapter()
    if (sys.version.split()[0], np.__version__, scipy.__version__, pandas.__version__) != ("3.10.14", "2.1.3", "1.13.1", "2.3.2"):
        raise RuntimeError("original scientific runtime/new native reader differs")
    for name, module in (("numpy", np), ("scipy", scipy)):
        if Path(module.__file__).resolve() != Path(config["original_numerical_paths"][node][name]).resolve():
            raise RuntimeError("original numerical package path changed: " + name)
    if (Path(pandas.__file__).resolve() != Path(READER / "pandas/__init__.py").resolve()
            or getattr(pandas.StringDtype.__init__, "_scomp_pickle_compat", False)):
        raise RuntimeError("native target reader path/constructor differs")
    for module, relative in ((s1, "scripts/revision/stage1_fullscale_sweep.py"), (l5, "scripts/revision/stage1_l5_ablation.py")):
        if Path(module.__file__).resolve() != Path(ORIGINAL / relative).resolve():
            raise RuntimeError("unchanged installed L5 mathematical source differs")
    print(json.dumps(execute(row, config, task=task, node=node, old=old, s1=s1, l5=l5, np=np, scipy=scipy, pandas=pandas, sparse=sparse), sort_keys=True, allow_nan=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
