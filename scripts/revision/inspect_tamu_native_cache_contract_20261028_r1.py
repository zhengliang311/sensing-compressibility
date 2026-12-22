"""Read two original caches natively once each; report types, not values/math."""
import argparse
import gc
import json
import os
from pathlib import Path
import pickle
import re
import socket
import sys
import time

NAME = "tamu_native_cache_contract_20261028_r1"
WORKER_NAME = "inspect_" + NAME + ".py"
TOOL = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/software_readers/tamu_py311_pd302_glibc217_20261025_r1")
PREFIX = TOOL / "reader_prefix"
SNAPSHOT = TOOL / "software_checks" / NAME
OUTPUT = SNAPSHOT / "result"
VERSIONS = dict(python="3.11.15", numpy="2.4.4", pandas="3.0.2", scipy="1.17.1")
CASES = [
    dict(key="tamu_load", cache="/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/data/path_b_cache_fullscale/tamu_full2016_N1125.pkl", bytes=174655419, N=1125, T=8784, signal="load_mw"),
    dict(key="tamu_v2k", cache="/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/data/path_b_cache_fullscale/tamu_voltage_full2016_N2000.pkl", bytes=316739361, N=2000, T=8784, signal="voltage_pu")]


def type_name(value):
    return type(value).__module__ + "." + type(value).__name__


def dtype_metadata(dtype, np, pandas):
    missing = getattr(dtype, "na_value", None)
    sentinel = "pd.NA" if missing is pandas.NA else "NaN" if isinstance(missing, float) and np.isnan(missing) else "None" if missing is None else type_name(missing)
    return dict(dtype=str(dtype), dtype_type=type_name(dtype), storage=getattr(dtype, "storage", None), missing_sentinel=sentinel)


def dense_metadata(value, shape, np):
    if not isinstance(value, np.ndarray) or value.dtype != np.dtype("float64") or value.shape != shape:
        raise ValueError("native original dense float64 type/shape differs")
    return dict(type=type_name(value), dtype=str(value.dtype), dtype_str=value.dtype.str, shape=list(value.shape),
        nbytes=value.nbytes, C_contiguous=bool(value.flags.c_contiguous), F_contiguous=bool(value.flags.f_contiguous))


def sparse_metadata(value, N, sparse):
    if not sparse.issparse(value) or value.shape != (N, N):
        raise ValueError("native original sparse type/shape differs; no format coercion performed")
    result = dict(type=type_name(value), format=value.format, dtype=str(value.dtype), shape=list(value.shape), nnz=int(value.nnz),
        csr_components_observed=value.format == "csr")
    if value.format == "csr":
        result.update(data_dtype=str(value.data.dtype), indices_dtype=str(value.indices.dtype), indptr_dtype=str(value.indptr.dtype))
    return result


def cache_metadata(cache, item, np, pandas, sparse):
    if not isinstance(cache, dict): raise ValueError("original native cache is not a dict")
    N, T = item["N"], item["T"]
    dense = {key: dense_metadata(cache[key], (T,) if key == "total_load_mw" else (T, N), np)
        for key in ("X", "X_raw", "total_load_mw")}
    coords, dates, meta = cache["coords"], cache["dates"], cache["meta"]
    if (not isinstance(coords, pandas.DataFrame) or len(coords) != N or not coords.index.is_unique
            or not isinstance(dates, pandas.DatetimeIndex) or len(dates) != T or not dates.is_unique or not dates.is_monotonic_increasing):
        raise ValueError("native original physical/time axes differ")
    if not isinstance(meta, dict) or any(not isinstance(key, str) for key in meta): raise ValueError("original meta key types differ")
    columns = []
    for label, dtype in coords.dtypes.items():
        if not isinstance(label, str): raise ValueError("original coords column labels need observed typed mapping")
        columns.append(dict(name=label, **dtype_metadata(dtype, np, pandas), missing_count=int(coords[label].isna().sum())))
    unit = getattr(dates.dtype, "unit", None)
    if unit is None: unit = np.datetime_data(np.dtype(dates.dtype))[0]
    axes = dict(coords_type=type_name(coords), index_type=type_name(coords.index), index_name=coords.index.name,
        index_dtype=dtype_metadata(coords.index.dtype, np, pandas), index_length=len(coords.index), index_unique=bool(coords.index.is_unique),
        index_missing_count=int(coords.index.isna().sum()), columns=columns, dates_type=type_name(dates), dates_dtype=str(dates.dtype),
        dates_unit=unit, dates_timezone=None if dates.tz is None else str(dates.tz), dates_length=len(dates),
        dates_unique=bool(dates.is_unique), dates_monotonic_increasing=bool(dates.is_monotonic_increasing), dates_missing_count=int(dates.isna().sum()))
    graphs = {key: sparse_metadata(cache[key], N, sparse) for key in ("W_road", "W_dist", "W_corr", "W_mi", "W_gran")}
    slices = cache["W_layer5"]
    if not isinstance(slices, list) or not slices: raise ValueError("original ordered L5 list absent")
    temporal = [dict(index=index, **sparse_metadata(value, N, sparse)) for index, value in enumerate(slices)]
    return dict(case=item["key"], source_cache=item["cache"], observed_cache_bytes=item["bytes"], native_full_cache_load_completed=True,
        dense=dense, axes=axes, meta_type=type_name(meta), meta_key_types={key: type_name(value) for key, value in meta.items()},
        meta_values_compared=False, graph_layers=graphs, road_dist_same_object=cache["W_road"] is cache["W_dist"],
        ordered_l5_slices=temporal, original_l5_slice_count=len(slices), cache_coerced_or_modified=False,
        raw_numeric_values_scanned=False, axis_values_or_meta_values_returned=False, conversion_or_math_performed=False)


def inspect_cases(cases, loader, np, pandas, sparse, metadata=cache_metadata):
    reports = []
    for item in cases:
        path = Path(item["cache"])
        if path.stat().st_size != item["bytes"]: raise ValueError("original cache size differs before first native read: " + item["key"])
        try:
            with path.open("rb") as stream: cache = loader(stream)
            reports.append(metadata(cache, item, np, pandas, sparse))
            write(item["key"] + ".metadata.json", reports[-1])
        except Exception as exc:
            raise RuntimeError("native cache contract failed for " + item["key"] + ": " + str(exc)) from exc
        del cache
        gc.collect()
    return reports


def write(name, value):
    text = json.dumps(value, sort_keys=True, allow_nan=False)
    if len(text.encode("utf-8")) > 16384: raise RuntimeError("native-cache type summary exceeds16KiB")
    with (OUTPUT / name).open("x", encoding="utf-8") as stream: stream.write(text + "\n")


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--write", action="store_true")
    if not parser.parse_args(argv).write: return dict(state="NATIVE_CACHE_CONTRACT_PREPARED_NOT_EXECUTED"), 0
    node = socket.gethostname().split(".", 1)[0]; task = os.environ.get("SCHEDULEURM_TASK_ID", ""); token = os.environ.get("SCHEDULEURM_LAUNCH_TOKEN", "")
    if (node != "node002" or (os.getuid(), os.getgid()) != (1004, 1008) or not re.fullmatch(r"t\d+", task) or not token
            or Path(sys.executable).resolve() != (PREFIX / "bin/python").resolve() or Path.cwd().resolve() != SNAPSHOT.resolve()
            or Path(__file__).resolve() != (SNAPSHOT / WORKER_NAME).resolve()): raise RuntimeError("fixed native-reader using-node task context required")
    with (SNAPSHOT / (NAME + ".json")).open(encoding="utf-8") as stream: config = json.load(stream)
    if (config.get("schema"), config.get("reader_prefix"), config.get("software_task_id"), config.get("native_versions"),
            config.get("cases"), config.get("allowed_nodes"), config.get("cpu"), config.get("ram_mib"), config.get("timeout_seconds")) != (
            NAME, PREFIX.as_posix(), "t21115", VERSIONS, CASES, ["node002"], 1, 8192, 600): raise RuntimeError("fixed accepted-reader/two-original-cache contract required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if memory < 8388608 or len(os.sched_getaffinity(0)) < 1: raise RuntimeError("native cache read needs1CPU/8GiB")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (8589934592, 8589934592))
    import numpy as np
    import pandas
    import scipy
    import scipy.sparse as sparse
    if dict(python=sys.version.split()[0], numpy=np.__version__, pandas=pandas.__version__, scipy=scipy.__version__) != VERSIONS:
        raise RuntimeError("accepted native-reader runtime identity differs")
    OUTPUT.mkdir()
    identity = dict(schema=NAME, task_id=task, launch_token=token, node=node, uid=1004, gid=1008, software_dependency_task_id="t21115",
        reader_prefix=PREFIX.as_posix(), runtime=VERSIONS, cpu=1, virtual_limit_bytes=8589934592, source_cache_modified=False,
        package_metadata_or_archives_read=False, compatibility_monkeypatch=False, conversion_performed=False, numerical_analysis_or_fitting=False,
        original_numerical_environment_modified=False, scientific_acceptance=False, scientific_pilots_released=False, new_hashes=False)
    write("intent.json", dict(identity, state="FIRST_TWO_NATIVE_CACHE_READS_CONSUMED")); started = time.monotonic()
    try:
        reports = inspect_cases(CASES, pickle.load, np, pandas, sparse)
        report = dict(identity, state="TWO_ORIGINAL_CACHES_NATIVE_CONTRACT_CANDIDATE", cases=reports,
            native_load_count=2, metadata_values_returned=False, elapsed_seconds=time.monotonic() - started)
        write("complete.json", report); return report, 0
    except Exception as exc:
        report = dict(identity, state="HOLD_ORIGINAL_NATIVE_CACHE_CONTRACT_FAILED", error_type=type(exc).__name__,
            error=str(exc)[:4096], elapsed_seconds=time.monotonic() - started)
        write("failure.json", report); return report, 2


if __name__ == "__main__":
    report, code = run(); print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); raise SystemExit(code)
