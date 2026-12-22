"""Lossless primitive export of two natively accepted TAMU caches; no science."""
import argparse
import gc
import importlib.util
import json
import os
from pathlib import Path
import pickle
import re
import socket
import subprocess
import sys
import time

NAME = "tamu_neutral_export_20261028_r1"
WORKER_NAME = "export_tamu_neutral_cache_20261028_r1.py"
LOADER_NAME = "tamu_l5_neutral_loader_20261028_r1.py"
TOOL = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/software_readers/tamu_py311_pd302_glibc217_20261025_r1")
PREFIX = TOOL / "reader_prefix"
SNAPSHOT = TOOL / "software_checks" / NAME
OUTPUT = SNAPSHOT / "result"
NEUTRAL_SCHEMA = "tamu_l5_neutral_20261028_r1"
NEUTRAL_ROOT = TOOL / "neutral_caches" / NEUTRAL_SCHEMA
OLD_PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
VERSIONS = dict(python="3.11.15", numpy="2.4.4", pandas="3.0.2", scipy="1.17.1")
CASES = [
    dict(key="tamu_load", cache="/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/data/path_b_cache_fullscale/tamu_full2016_N1125.pkl", bytes=174655419, N=1125, T=8784, signal="load_mw", order="F"),
    dict(key="tamu_v2k", cache="/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/data/path_b_cache_fullscale/tamu_voltage_full2016_N2000.pkl", bytes=316739361, N=2000, T=8784, signal="voltage_pu", order="C")]
CACHE_KEYS = {"X", "X_raw", "total_load_mw", "coords", "dates", "meta", "W_road", "W_dist", "W_corr", "W_mi", "W_gran", "W_layer5"}
GRAPHS = dict(W_road="W_road.npz", W_dist="W_road.npz", W_corr="W_corr.npz", W_mi="W_mi.npz", W_gran="W_gran.npz")
COLUMNS = [dict(name="BUS_AREA", file="coords_BUS_AREA.npy", dtype="int64"), dict(name="BASE_KV", file="coords_BASE_KV.npy", dtype="float64"), dict(name="ZONE", file="coords_ZONE.npy", dtype="int64")]
LAYER5 = ["layer5_%02d.npz" % index for index in range(12)]


def loader_module():
    spec = importlib.util.spec_from_file_location("tamu_neutral_loader", SNAPSHOT / LOADER_NAME)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    if (module.SCHEMA, module.NEUTRAL, module.PYTHON, module.GRAPHS, module.COLUMNS, module.LAYER5) != (
            NEUTRAL_SCHEMA, NEUTRAL_ROOT, OLD_PYTHON, GRAPHS, COLUMNS, LAYER5):
        raise RuntimeError("same-snapshot original-runtime loader mapping differs")
    return module


def array_order(value):
    return "CF" if value.flags.c_contiguous and value.flags.f_contiguous else "F" if value.flags.f_contiguous else "C" if value.flags.c_contiguous else "NEITHER"


def write_json(path, value, limit=32768, sort_keys=False):
    body = json.dumps(value, sort_keys=sort_keys, allow_nan=False)
    if len(body.encode("utf-8")) > limit: raise RuntimeError("new neutral small record exceeds its bound")
    with Path(path).open("x", encoding="utf-8") as stream: stream.write(body + "\n")


def validate_source(cache, item, np, pandas, sparse):
    if not isinstance(cache, dict) or set(cache) != CACHE_KEYS:
        raise ValueError("original cache member mapping differs; retained without dropping members: " + repr(list(cache) if isinstance(cache, dict) else type(cache).__name__))
    N, T = item["N"], item["T"]
    for key in ("X", "X_raw", "total_load_mw"):
        value = cache[key]; shape = (T,) if key == "total_load_mw" else (T, N)
        if not isinstance(value, np.ndarray) or value.dtype != np.dtype("float64") or value.shape != shape or array_order(value) != ("CF" if key == "total_load_mw" else item["order"]):
            raise ValueError("accepted original dense dtype/shape/layout differs: " + key)
    coords, dates, meta = cache["coords"], cache["dates"], cache["meta"]
    if (not isinstance(coords, pandas.DataFrame) or coords.shape != (N, 3) or list(coords.columns) != [row["name"] for row in COLUMNS]
            or str(coords.index.dtype) != "int64" or coords.index.name != "BUS_I" or not coords.index.is_unique or bool(coords.index.isna().any())
            or any(str(coords[row["name"]].dtype) != row["dtype"] or bool(coords[row["name"]].isna().any()) for row in COLUMNS)):
        raise ValueError("accepted numeric physical axis differs")
    if (not isinstance(dates, pandas.DatetimeIndex) or len(dates) != T or str(dates.dtype) != "datetime64[us]" or dates.tz is not None
            or not dates.is_unique or not dates.is_monotonic_increasing or bool(dates.isna().any())):
        raise ValueError("accepted original microsecond time axis differs")
    if any(value is not None and not isinstance(value, str) for value in (coords.columns.name, dates.name, dates.freqstr)):
        raise ValueError("newly observed axis name/frequency needs a real supported mapping; no coercion")
    types = dict(N=int, T=int, signal=str, system=str, time_window=str, year=int)
    if item["key"] == "tamu_v2k": types["noise_rel"] = float
    if not isinstance(meta, dict) or set(meta) != set(types) or any(type(meta[key]) is not kind for key, kind in types.items()):
        raise ValueError("accepted original scalar metadata mapping differs")
    if cache["W_road"] is not cache["W_dist"] or not isinstance(cache["W_layer5"], list) or len(cache["W_layer5"]) != 12:
        raise ValueError("original road/distance alias or ordered twelve L5 slices differs")
    for value in [cache[key] for key in ("W_road", "W_corr", "W_mi", "W_gran")] + cache["W_layer5"]:
        if (not isinstance(value, sparse.csr_matrix) or value.shape != (N, N) or value.dtype != np.dtype("float64")
                or value.indices.dtype != np.dtype("int32") or value.indptr.dtype != np.dtype("int32")):
            raise ValueError("accepted original CSR dtype/shape/components differ; no coercion")


def export_case(cache, item, case_dir, np, pandas, sparse):
    """Preserve actual members and values without a numerical transformation."""
    validate_source(cache, item, np, pandas, sparse)
    case_dir = Path(case_dir); case_dir.mkdir()
    def save_array(name, value):
        with (case_dir / name).open("xb") as stream: np.save(stream, value, allow_pickle=False)
    for key in ("X", "X_raw", "total_load_mw"): save_array(key + ".npy", cache[key])
    coords, dates = cache["coords"], cache["dates"]
    save_array("coords_index.npy", coords.index.to_numpy(copy=False))
    for row in COLUMNS: save_array(row["file"], coords[row["name"]].to_numpy(copy=False))
    save_array("dates.npy", dates.to_numpy(copy=False))
    for key in ("W_road", "W_corr", "W_mi", "W_gran"):
        with (case_dir / GRAPHS[key]).open("xb") as stream: sparse.save_npz(stream, cache[key], compressed=True)
    for name, value in zip(LAYER5, cache["W_layer5"]):
        with (case_dir / name).open("xb") as stream: sparse.save_npz(stream, value, compressed=True)
    write_json(case_dir / "meta.json", cache["meta"])
    manifest = dict(schema=NEUTRAL_SCHEMA, case=item["key"], source_cache=item["cache"], source_bytes=item["bytes"],
        N=item["N"], T=item["T"], signal=item["signal"],
        dense={key: dict(file=key + ".npy", dtype=str(cache[key].dtype), shape=list(cache[key].shape), order=array_order(cache[key])) for key in ("X", "X_raw", "total_load_mw")},
        coords=dict(index_file="coords_index.npy", index_dtype="int64", index_name=coords.index.name, columns=COLUMNS, columns_name=coords.columns.name),
        dates=dict(file="dates.npy", dtype=str(dates.dtype), timezone=None, name=dates.name, freq=dates.freqstr),
        graphs=GRAPHS, road_dist_alias=True, layer5_files=LAYER5, meta_file="meta.json")
    write_json(case_dir / "manifest.json", manifest)
    return manifest


def compare_roundtrip(original, restored, np):
    """Exactly compare all primitives, axes, metadata and ordered CSR components."""
    if set(original) != CACHE_KEYS or set(restored) != CACHE_KEYS: raise ValueError("complete original member set was not retained")
    def equal(left, right, label, layout=False):
        if (left.dtype.str != right.dtype.str or left.shape != right.shape or (layout and array_order(left) != array_order(right))
                or not np.array_equal(left, right, equal_nan=True)):
            raise ValueError("neutral roundtrip changed dtype/order/value: " + label)
    for key in ("X", "X_raw", "total_load_mw"): equal(original[key], restored[key], key, layout=True)
    left, right = original["coords"], restored["coords"]
    if (left.index.name != right.index.name or left.columns.name != right.columns.name or list(left.columns) != list(right.columns)):
        raise ValueError("neutral coordinate axis name/column order changed")
    equal(left.index.to_numpy(copy=False), right.index.to_numpy(copy=False), "coords.index")
    for row in COLUMNS: equal(left[row["name"]].to_numpy(copy=False), right[row["name"]].to_numpy(copy=False), row["name"])
    left, right = original["dates"], restored["dates"]
    if (left.name, left.freqstr, left.tz) != (right.name, right.freqstr, right.tz): raise ValueError("neutral date name/frequency/timezone changed")
    equal(left.to_numpy(copy=False), right.to_numpy(copy=False), "dates")
    left, right = original["meta"], restored["meta"]
    if list(left) != list(right) or any(type(left[key]) is not type(right[key]) or left[key] != right[key] for key in left):
        raise ValueError("neutral scalar metadata keys/types/values changed")
    if original["W_road"] is not original["W_dist"] or restored["W_road"] is not restored["W_dist"]:
        raise ValueError("neutral road/distance object alias changed")
    pairs = [(key, original[key], restored[key]) for key in ("W_road", "W_corr", "W_mi", "W_gran")]
    if len(original["W_layer5"]) != 12 or len(restored["W_layer5"]) != 12: raise ValueError("ordered L5 count changed")
    pairs.extend(("L5_%02d" % index, left, right) for index, (left, right) in enumerate(zip(original["W_layer5"], restored["W_layer5"])))
    for label, left, right in pairs:
        if type(left) is not type(right) or left.shape != right.shape or left.dtype != right.dtype: raise ValueError("neutral CSR type/axes changed: " + label)
        for component in ("data", "indices", "indptr"): equal(getattr(left, component), getattr(right, component), label + "." + component)
    return dict(exact=True, primitive_arrays_compared=8, unique_csr_compared=16, csr_component_arrays_compared=48,
        dense_dtype_shape_layout_values_equal=True, physical_axis_dtype_order_names_values_equal=True,
        dates_dtype_unit_name_frequency_values_equal=True, scalar_meta_keys_types_values_equal=True,
        ordered_l5_components_equal=True, road_dist_alias_preserved=True, original_cache_members_preserved=True,
        metadata_values_returned=False)


def original_consumer(case_dir, item, loader, runner=subprocess.run):
    command = [OLD_PYTHON.as_posix(), "-I", "-B", (SNAPSHOT / LOADER_NAME).as_posix(), "--software-check", "--case-dir", Path(case_dir).as_posix()]
    child = runner(command, capture_output=True, text=True, timeout=180, check=False)
    retained = dict(returncode=child.returncode, stdout=child.stdout, stderr=child.stderr)
    write_json(OUTPUT / (item["key"] + ".consumer_result.json"), retained)
    if child.returncode or child.stderr or len(child.stdout.encode("utf-8")) > 16384:
        raise RuntimeError("original numerical-runtime full neutral consumer failed; no later case")
    result = json.loads(child.stdout)
    if ((result.get("state"), result.get("schema"), result.get("case"), result.get("case_dir"), result.get("complete_cache_contract_verified"),
            result.get("pickle_read"), result.get("scientific_execution"), result.get("native_array_files_loaded"), result.get("unique_csr_files_loaded"), result.get("road_dist_same_object")) != (
            loader.SOFTWARE_STATE, NEUTRAL_SCHEMA, item["key"], Path(case_dir).as_posix(), True, False, False, 8, 16, True)
            or any(result.get("runtime", {}).get(key) != value for key, value in loader.EXACT_CORE_RUNTIME.items())):
        raise RuntimeError("actual original-runtime complete-consumer record differs")
    return dict(returncode=child.returncode, stderr=child.stderr, result=result)


def convert_cases(cases, loader, np, pandas, sparse):
    reports = []
    for item in cases:
        path = Path(item["cache"])
        if path.stat().st_size != item["bytes"]: raise ValueError("original cache size differs before new conversion read: " + item["key"])
        with path.open("rb") as stream: cache = pickle.load(stream)
        case_dir = NEUTRAL_ROOT / item["key"]
        export_case(cache, item, case_dir, np, pandas, sparse)
        restored = loader.load_case(case_dir)
        comparison = compare_roundtrip(cache, restored, np)
        del cache, restored; gc.collect()
        consumer = original_consumer(case_dir, item, loader)
        report = dict(key=item["key"], source_cache=item["cache"], source_bytes=item["bytes"], neutral_directory=case_dir.as_posix(),
            N=item["N"], T=item["T"], native_roundtrip=comparison, original_runtime_consumer=consumer)
        write_json(OUTPUT / (item["key"] + ".complete.json"), report)
        reports.append(report)
    return reports


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--write", action="store_true")
    if not parser.parse_args(argv).write: return dict(state="TAMU_NEUTRAL_EXPORT_PREPARED_NOT_EXECUTED"), 0
    node = socket.gethostname().split(".", 1)[0]; task = os.environ.get("SCHEDULEURM_TASK_ID", ""); token = os.environ.get("SCHEDULEURM_LAUNCH_TOKEN", "")
    if (node != "node002" or (os.getuid(), os.getgid()) != (1004, 1008) or not re.fullmatch(r"t\d+", task) or not token
            or Path(sys.executable).resolve() != (PREFIX / "bin/python").resolve() or Path.cwd().resolve() != SNAPSHOT.resolve()
            or Path(__file__).resolve() != (SNAPSHOT / WORKER_NAME).resolve()): raise RuntimeError("fixed new neutral-export task context required")
    with (SNAPSHOT / (NAME + ".json")).open(encoding="utf-8") as stream: config = json.load(stream)
    if (config.get("schema"), config.get("reader_prefix"), config.get("native_contract_task_id"), config.get("native_versions"), config.get("cases"),
            config.get("neutral_root"), config.get("old_python"), config.get("allowed_nodes"), config.get("cpu"), config.get("ram_mib"), config.get("timeout_seconds")) != (
            NAME, PREFIX.as_posix(), "t21139", VERSIONS, CASES, NEUTRAL_ROOT.as_posix(), OLD_PYTHON.as_posix(), ["node002"], 1, 8192, 600):
        raise RuntimeError("fixed accepted-cache/lossless-export/old-runtime definition required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if memory < 8388608 or len(os.sched_getaffinity(0)) < 1: raise RuntimeError("lossless two-cache conversion needs1CPU/8GiB")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (8589934592, 8589934592))
    import numpy as np
    import pandas
    import scipy
    import scipy.sparse as sparse
    if dict(python=sys.version.split()[0], numpy=np.__version__, pandas=pandas.__version__, scipy=scipy.__version__) != VERSIONS:
        raise RuntimeError("actual accepted native-reader runtime differs")
    loader = loader_module(); OUTPUT.mkdir()
    identity = dict(schema=NAME, task_id=task, launch_token=token, node=node, uid=1004, gid=1008, reader_prefix=PREFIX.as_posix(),
        native_contract_task_id="t21139", neutral_schema=NEUTRAL_SCHEMA, neutral_root=NEUTRAL_ROOT.as_posix(), cpu=1, virtual_limit_bytes=8589934592,
        source_cache_modified=False, original_numerical_environment_modified=False, numerical_analysis_or_fitting=False,
        scientific_pilots_released=False, scientific_acceptance=False, new_hashes=False, metadata_values_returned=False)
    write_json(OUTPUT / "intent.json", dict(identity, state="FIRST_TWO_NATIVE_LOSSLESS_EXPORTS_CONSUMED")); started = time.monotonic()
    try:
        NEUTRAL_ROOT.parent.mkdir(exist_ok=True); NEUTRAL_ROOT.mkdir()
        reports = convert_cases(CASES, loader, np, pandas, sparse)
        report = dict(identity, state="TWO_TAMU_NEUTRAL_CACHES_LOSSLESS_AND_ORIGINAL_RUNTIME_CANDIDATE", cases=reports,
            native_pickle_load_count=2, native_roundtrip_load_count=2, original_runtime_consumer_count=2,
            neutral_materialization_performed=True, elapsed_seconds=time.monotonic() - started)
        write_json(OUTPUT / "complete.json", report); return report, 0
    except Exception as exc:
        report = dict(identity, state="HOLD_TAMU_LOSSLESS_NEUTRAL_EXPORT", error_type=type(exc).__name__, error=str(exc)[:4096],
            earlier_case_records_retained=True, elapsed_seconds=time.monotonic() - started)
        write_json(OUTPUT / "failure.json", report); return report, 2


if __name__ == "__main__":
    report, code = run(); print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); raise SystemExit(code)
