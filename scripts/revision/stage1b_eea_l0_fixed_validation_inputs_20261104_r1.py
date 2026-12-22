"""Fixed146-station EEA2022 input slice; no requalification or graph fitting."""
from __future__ import annotations
import argparse
import ast
import csv
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import struct
import sys
import zipfile

NAME = "stage1b_eea_l0_fixed_validation_inputs_20261104_r1"
CASE = "eea_l0"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
NODES = tuple("node%03d" % index for index in range(1, 7))
SOURCE_ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris")
SERIES = SOURCE_ROOT / "data/eea/series/pm25_hourly_2018_2024/germany_L0/2018_2024"
SOURCE_MANIFEST = SOURCE_ROOT / "data/eea/metadata/eea_hourly_pm25_germany_L0_2018_2024_series_manifest.csv"
TRAINING = ROOT / "data/stage1b_eea_germany_calendar_boundary_20261017_r1"
BOUNDARY = TRAINING / "full_training"
ORIGINAL = ROOT / "code_snapshots/stage1b_eea_calendar_boundary_20261017_r1"
ADAPTER = ORIGINAL / "stage1b_eea_calendar_boundary_adapter_20261017.py"
CORE = ORIGINAL / "stage1b_epa_calendar_boundary_core_20261017.py"
N, ROWS, FIRST, STOP, SOURCE_ROWS = 146, 8760, 35064, 43824, 61368
MEMORY_BYTES = 4 * 1024**3


def binding_definition():
    return dict(schema=NAME, case=CASE, scale_id="eea_hourly_pm25_germany_L0", N=N, validation_rows=ROWS,
        workorder="logs/stage1b_three_saved_cohort_validation_input_workorder_20261104_r1.json",
        training_task="t7160", training_boundary=BOUNDARY.as_posix(), source_manifest=SOURCE_MANIFEST.as_posix(),
        series_parent=SERIES.as_posix(), original_mapping_helper=ADAPTER.as_posix(), original_fill_helper=CORE.as_posix(),
        source_member=dict(name="values.npy", shape=[SOURCE_ROWS], dtype="<f4", npy_version=[1, 0]),
        numeric_half_open_rows=[FIRST, STOP], validation_UTC=["2022-01-01T00:00:00", "2023-01-01T00:00:00"],
        aggregation="saved original SamplingPoint membership; simultaneous finite value mean per fixed station",
        missingness="no finite original member at a station-hour means NaN and False mask",
        preprocessing="saved own-training observed center/scale and final filled training state; causal forward_fill",
        physical_ids="unchanged saved U7 AirQualityStationEoICode axis", output=OUTPUT.as_posix(),
        source_filter_claim="original precise validity/value filter arguments remain unobserved; no new filter or upgraded validity claim",
        execution=dict(cpu_cores=1, ram_mib=4096, timeout_seconds=3600, blas_threads=1,
            allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        station_or_stream_membership_reselected=False, fitting_parameters_refitted=False,
        graph_K_basis_or_ranking_changed=False, future_numeric_values_read=False, decoder_or_service_selection=False)


def source_inputs(case=CASE):
    if case != CASE: raise ValueError("only the fixed EEA L0 cohort is defined")
    result = dict(source_manifest=dict(path=SOURCE_MANIFEST.as_posix(), max_bytes=1048576),
        training_complete=dict(path=(TRAINING / "complete.json").as_posix(), max_bytes=32768),
        boundary_manifest=dict(path=(BOUNDARY / "manifest.json").as_posix(), max_bytes=32768),
        original_mapping_helper=dict(path=ADAPTER.as_posix(), max_bytes=32768),
        original_fill_helper=dict(path=CORE.as_posix(), max_bytes=32768))
    for filename in ("node_ids.npy", "coordinates_lat_lon.npy", "train_center_pm25.npy", "train_scale_pm25.npy", "train_model_input_z.npy"):
        count = FIRST * N if filename == "train_model_input_z.npy" else N * 2 if filename == "coordinates_lat_lon.npy" else N
        width = 28 if filename == "node_ids.npy" else 8
        result[filename[:-4]] = dict(path=(BOUNDARY / filename).as_posix(), max_bytes=count * width + 512)
    return result


def specification(case=CASE):
    if case != CASE: raise ValueError("only the fixed EEA L0 cohort is defined")
    return dict(case=CASE, output=OUTPUT.as_posix(), schema=NAME,
        source_inputs=source_inputs(), execution=binding_definition()["execution"])


def load_math():
    modules = []
    for name, path in (("stage1b_epa_calendar_boundary_core_20261017", CORE), ("_eea2022_original_mapping", ADAPTER)):
        spec = importlib.util.spec_from_file_location(name, Path(path))
        module = importlib.util.module_from_spec(spec); sys.modules[name] = module; spec.loader.exec_module(module)
        modules.append(module)
    adapter = modules[1]
    if (adapter.SOURCE_ROWS, adapter.TRAINING_ROWS, adapter.UNIT, adapter.EXPECTED_METADATA_ROWS,
            adapter.EXPECTED_PHYSICAL_STATIONS) != (SOURCE_ROWS, FIRST, "ug/m3", 476, 375):
        raise RuntimeError("accepted original EEA source/mapping definition differs")
    return adapter, modules[0].forward_fill


def read_exact(stream, size):
    value = stream.read(size)
    if len(value) != size: raise ValueError("original EEA member is truncated before the approved slice ends")
    return value


def decode_validation_slice(stream, *, np):
    """Skip training bytes without numeric conversion; never read future values."""
    if read_exact(stream, 8) != b"\x93NUMPY\x01\x00":
        raise ValueError("original EEA values member NPY version differs")
    header_size = struct.unpack("<H", read_exact(stream, 2))[0]
    if header_size > 4096: raise ValueError("original EEA values header exceeds its observed format bound")
    header = ast.literal_eval(read_exact(stream, header_size).decode("latin1").strip())
    if header != dict(descr="<f4", fortran_order=False, shape=(SOURCE_ROWS,)):
        raise ValueError("original EEA values dtype/axis differs")
    # The skipped bytes are never passed to NumPy or interpreted as measurements.
    skipped = FIRST * 4
    while skipped:
        amount = min(skipped, 32768)
        read_exact(stream, amount); skipped -= amount
    body = read_exact(stream, ROWS * 4)
    values = np.frombuffer(body, dtype="<f4").astype(np.float64)
    if np.isinf(values).any(): raise ValueError("EEA2022 fixed source slice contains infinity")
    return values


def read_series(relative, *, np):
    path = Path(SOURCE_ROOT / relative)
    with zipfile.ZipFile(path) as archive, archive.open("values.npy") as stream:
        return decode_validation_slice(stream, np=np)


def bind_training(manifest, complete, ids, coordinates, center, scale, last_z, *, np):
    summary, facts = manifest.get("summary", {}), manifest.get("source_facts", {})
    # The accepted publisher retained second precision in complete.views and
    # microsecond precision in this manifest. Only these same-calendar labels
    # are normalized; every other saved summary field must still agree exactly.
    published_summary = dict(complete.get("views", {}).get("full_training", {}))
    own_summary = dict(summary)
    for key in ("train_first", "train_last"):
        published_summary[key] = str(np.datetime64(published_summary.get(key, "NaT"), "us"))
        own_summary[key] = str(np.datetime64(own_summary.get(key, "NaT"), "us"))
    if ((manifest.get("schema"), manifest.get("scale_id"), manifest.get("metadata"), manifest.get("source_unit")) !=
            ("stage1b_eea_germany_calendar_boundary_20261017_r1", "eea_hourly_pm25_germany_L0", SOURCE_MANIFEST.as_posix(), "ug/m3")
            or (complete.get("schema"), complete.get("scheduler_task_id"), complete.get("state")) !=
                ("stage1b_eea_germany_calendar_boundary_20261017_r1", "t7160", "TRAINING_BOUNDARY_PUBLISHED_ONLY")
            or published_summary != own_summary or complete.get("source_facts") != facts
            or (summary.get("name"), summary.get("retained_stations"), summary.get("train_rows")) != ("full_training", N, FIRST)
            or np.datetime64(summary.get("train_first", "NaT"), "us") != np.datetime64("2018-01-01T00", "us")
            or np.datetime64(summary.get("train_last", "NaT"), "us") != np.datetime64("2021-12-31T23", "us")
            or (facts.get("metadata_rows"), facts.get("physical_stations"), facts.get("station_aggregation")) !=
                (476, 375, "simultaneously_available_sampling_point_mean")
            or ids.dtype != np.dtype("U7") or ids.shape != (N,) or len(np.unique(ids)) != N
            or coordinates.dtype != np.float64 or coordinates.shape != (N, 2) or not np.isfinite(coordinates).all()
            or any(value.dtype != np.float64 or value.shape != (N,) or not np.isfinite(value).all()
                for value in (center, scale, last_z)) or (scale < 1e-6).any()):
        raise RuntimeError("accepted own-training physical axis/location/parameters differ")
    carry = last_z * scale + center
    if not np.isfinite(carry).all(): raise RuntimeError("saved training terminal carry is nonfinite")
    return dict(ids=ids, coordinates=coordinates, center=center, scale=scale, carry=carry, source_facts=facts)


def read_training(*, np):
    directory = Path(BOUNDARY)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    complete = json.loads(Path(TRAINING / "complete.json").read_text(encoding="utf-8"))
    arrays = {name: np.load(directory / name, allow_pickle=False) for name in
        ("node_ids.npy", "coordinates_lat_lon.npy", "train_center_pm25.npy", "train_scale_pm25.npy")}
    train_z = np.load(directory / "train_model_input_z.npy", mmap_mode="r", allow_pickle=False)
    if train_z.dtype != np.float64 or train_z.shape != (FIRST, N): raise RuntimeError("saved training filled-z axis differs")
    last = np.array(train_z[-1], copy=True); del train_z
    return bind_training(manifest, complete, arrays["node_ids.npy"], arrays["coordinates_lat_lon.npy"],
        arrays["train_center_pm25.npy"], arrays["train_scale_pm25.npy"], last, np=np)


def fixed_membership(rows, saved, adapter, *, np):
    grouped, duplicates = adapter.group_sampling_rows(rows)
    facts = saved["source_facts"]
    if (len(rows) != facts["metadata_rows"] or len(grouped) != facts["physical_stations"]
            or sum(len(group["sampling"]) for group in grouped.values()) != facts["unique_sampling_points"]
            or duplicates != facts["duplicate_sampling_rows_not_reweighted"]
            or facts.get("source_filter") != adapter.SOURCE_FILTER or facts.get("calendar_binding") != adapter.CALENDAR_BINDING):
        raise RuntimeError("saved original SamplingPoint mapping/calendar/filter scope differs")
    selected = []
    for station, coordinate in zip(saved["ids"], saved["coordinates"]):
        group = grouped.get(str(station))
        if group is None or not np.array_equal(np.asarray(group["coordinates"]), coordinate):
            raise RuntimeError("saved physical station or original coordinate is absent from original mapping")
        selected.append(dict(station=str(station), sampling=group["sampling"]))
    return selected


def aggregate_selected(selected, read_values, *, np):
    columns, read_count = [], 0
    for station in selected:
        sums, counts = np.zeros(ROWS), np.zeros(ROWS, dtype=np.int32)
        for sampling, relative in station["sampling"]:
            values = read_values(relative)
            if values.dtype != np.float64 or values.shape != (ROWS,) or np.isinf(values).any():
                raise ValueError("fixed station's original SamplingPoint validation slice differs")
            present = np.isfinite(values)
            sums[present] += values[present]; counts[present] += 1; read_count += 1
        averaged = np.full(ROWS, np.nan)
        np.divide(sums, counts, out=averaged, where=counts > 0)
        columns.append(averaged)
    return np.column_stack(columns), read_count


def materialize(raw, saved, forward_fill, *, np):
    if raw.dtype != np.float64 or raw.shape != (ROWS, len(saved["ids"])) or np.isinf(raw).any():
        raise ValueError("fixed-cohort validation PM2.5 matrix differs")
    mask = np.isfinite(raw)
    z = (forward_fill(raw, saved["carry"]) - saved["center"]) / saved["scale"]
    if not np.isfinite(z).all(): raise ValueError("fixed training-parameter causal model coordinate is nonfinite")
    ticks = np.arange(np.datetime64("2022-01-01T00", "us"), np.datetime64("2023-01-01T00", "us"), np.timedelta64(1, "h")).astype(np.int64)
    return {"validation_pm25.npy": raw, "validation_observed.npy": mask, "validation_model_input_z.npy": z,
        "validation_timestamps_us.npy": ticks, "node_ids.npy": saved["ids"], "coordinates_lat_lon.npy": saved["coordinates"]}


def write_small(path, value):
    body = json.dumps(value, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n"
    if len(body) > 32768: raise RuntimeError("small EEA input record exceeds32KiB")
    with path.open("xb") as stream: stream.write(body)


def publish(*, np, adapter, forward_fill, task, node, resources):
    output = Path(OUTPUT); output.mkdir()
    try:
        saved = read_training(np=np)
        with Path(SOURCE_MANIFEST).open(encoding="utf-8-sig", newline="") as stream:
            selected = fixed_membership(list(csv.DictReader(stream)), saved, adapter, np=np)
        raw, read_count = aggregate_selected(selected, lambda relative: read_series(relative, np=np), np=np)
        arrays = materialize(raw, saved, forward_fill, np=np)
        for filename, array in arrays.items():
            with (output / filename).open("xb") as stream: np.save(stream, array, allow_pickle=False)
        # Full mapping remains server-side; only its original source and counts enter complete.json.
        with (output / "fixed_sampling_membership.json").open("x", encoding="utf-8") as stream:
            json.dump(dict(source_manifest=SOURCE_MANIFEST.as_posix(), stations=selected), stream, sort_keys=True, allow_nan=False)
            stream.write("\n")
        mask = arrays["validation_observed.npy"]
        report = dict(schema=NAME, state="FIXED_EEA146_VALIDATION_INPUTS_PUBLISHED_ONLY", case=CASE,
            scheduler_task_id=task, node=node, uid=1004, gid=1008, scale_id="eea_hourly_pm25_germany_L0",
            training_task="t7160", training_boundary=BOUNDARY.as_posix(), source_manifest=SOURCE_MANIFEST.as_posix(),
            original_source_filter=saved["source_facts"]["source_filter"], calendar_binding=saved["source_facts"]["calendar_binding"],
            validation_UTC=["2022-01-01T00:00:00", "2023-01-01T00:00:00"], numeric_half_open_source_rows=[FIRST, STOP],
            physical_stations=N, validation_rows=ROWS, original_sampling_stream_reads=read_count,
            aggregation="unchanged simultaneous finite SamplingPoint mean, no validation selection",
            observed_count=int(mask.sum()), observed_fraction=float(mask.mean()),
            negative_observed_count=int((raw[mask] < 0).sum()), zero_observed_count=int((raw[mask] == 0).sum()),
            no_observed_validation_stations_retained=int((~mask.any(axis=0)).sum()),
            artifacts={filename: dict(shape=list(array.shape), dtype=str(array.dtype)) for filename, array in arrays.items()},
            unit="ug/m3", carry="last saved train_model_input_z * original scale + original center",
            runtime=dict(python=sys.version.split()[0], numpy=np.__version__), start_resources=resources,
            training_observations_numerically_decoded_again=False, future_numeric_values_read=False,
            source_completeness_or_n_valid_members_read=False, station_or_stream_membership_reselected=False,
            fitted_center_scale_or_carry_refitted=False, graph_K_basis_ranking_changed=False,
            raw_mask_is_scoring_truth=True, filled_values_are_truth=False,
            full_filled_arrays_are_decoder_input=False, decoder_requires_retained_prefix_slice=True,
            decoder_service_or_station_count_selected=False, scientific_acceptance=False)
        write_small(output / "complete.json", report)
        return report
    except Exception as error:
        write_small(output / "diagnostic.json", dict(schema=NAME, case=CASE, scheduler_task_id=task, node=node,
            state="FIXED_EEA_INPUT_FAILURE_NO_COMPLETE_PUBLICATION", error_type=type(error).__name__, reason=str(error)[:2048],
            complete_published=False, future_numeric_values_read=False, scientific_acceptance=False))
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--write", action="store_true")
    parser.add_argument("--case", choices=(CASE,), default=CASE)
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", binding=binding_definition()))); return 0
    if json.loads(Path(SNAPSHOT / (NAME + ".json")).read_text(encoding="utf-8")) != binding_definition():
        raise RuntimeError("fixed EEA validation input work definition differs")
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm compute/source/runtime/BLAS1 context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES // 1024 or affinity < 1: raise RuntimeError("EEA validation input requires1CPU and4GiB actual memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"): raise RuntimeError("original EEA numerical runtime differs")
    adapter, forward_fill = load_math()
    report = publish(np=np, adapter=adapter, forward_fill=forward_fill, task=task, node=node,
        resources=dict(mem_available_kib=memory, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == "__main__": raise SystemExit(main())
