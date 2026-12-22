"""One shared primary88101 pass for the two fixed-cohort 2022 input boundaries."""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import zipfile

NAME = "stage2_epa_88101_2022_fixed_cohort_inputs_20261104_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
SNAPSHOT = ROOT / "code_snapshots" / NAME
OUTPUT = ROOT / "data" / NAME
NODES = tuple("node%03d" % index for index in range(1, 7))
SHARED = ROOT / "data/stage1b_epa_88101_shared_training_source_20261031_r1"
RAW = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/data/epa/hourly_pm25_2018_2024/raw")
NORMALIZER = ROOT / "code_snapshots/stage1b_epa_training_source_semantics_20261022_r1/stage1b_epa_training_source_semantics_20261022_r1.py"
FILLER = ROOT / "code_snapshots/stage1b_epa_calendar_boundary_20261017_r1/stage1b_epa_calendar_boundary_core_20261017.py"
KEY_FIELDS = ("state_code", "county_code", "site_num", "parameter_code", "poc", "units_of_measure")
FIELDS = KEY_FIELDS + ("date_gmt", "time_gmt", "sample_measurement")
ARCHIVES = (
    dict(year=2021, path=(RAW / "hourly_88101_2021.zip").as_posix(), bytes=62926845,
         member="hourly_88101_2021/hourly_88101_2021.csv"),
    dict(year=2022, path=(RAW / "hourly_88101_2022.zip").as_posix(), bytes=69310648,
         member="hourly_88101_2022/hourly_88101_2022.csv"),
)
CASES = {
    "L1__full_training": dict(N=76, K_op=63, boundary_task="t26116", scale="L1", scale_id="epa_hourly_pm25_west_us_L1"),
    "L2__full_training": dict(N=312, K_op=272, boundary_task="t26120", scale="L2", scale_id="epa_hourly_pm25_us_L2"),
}
MEMORY_BYTES = 8 * 1024**3


def boundary(case):
    return ROOT / "data" / ("stage1b_epa_88101_boundaries_20261101_r2__" + case)


def binding_definition():
    return dict(schema=NAME, scope="fixed_training_cohort_2022_input_boundary_only",
        workorder="logs/stage2_epa_88101_2022_fixed_cohort_validation_input_workorder_20261103_r1.json",
        source_metadata="logs/stage2_epa_88101_2022_validation_zip_metadata_20261103_r1.disposition.json",
        primary_parameter="88101", unit="Micrograms/cubic meter (LC)", archives=list(ARCHIVES),
        target_gmt=["2022-01-01T00:00:00", "2023-01-01T00:00:00"], target_rows=8760,
        shared_training_source=SHARED.as_posix(), source_task="t24652", cases=CASES,
        fixed_stream_key_fields=list(KEY_FIELDS), duplicate_policy="NO_STREAM_HOUR_OVERWRITE_OR_AVERAGING",
        output=OUTPUT.as_posix(), preprocessing="saved own full-training center/scale and last filled training state; original causal forward_fill",
        execution=dict(cpu_cores=1, ram_mib=8192, timeout_seconds=7200, blas_threads=1,
            allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        graph_K_basis_ranking_refit=False, validation_used_for_station_or_POC_selection=False,
        future_archives_opened=False, decoder_or_service_selection=False)


def source_inputs():
    result = {"archive_%s" % item["year"]: dict(path=item["path"], max_bytes=item["bytes"],
        existing_observed_size=item["bytes"]) for item in ARCHIVES}
    result["normalization_helper"] = dict(path=NORMALIZER.as_posix(), max_bytes=16384, existing_observed_size=12094)
    result["causal_fill_helper"] = dict(path=FILLER.as_posix(), max_bytes=32768)
    for case, target in CASES.items():
        prefix = target["scale"] + "_"
        result[prefix + "selection"] = dict(path=(SHARED / case / "selection.json").as_posix(), max_bytes=2 * 1024**2)
        result[prefix + "manifest"] = dict(path=(boundary(case) / "manifest.json").as_posix(), max_bytes=65536)
        for filename in ("node_ids.npy", "source_column_indices.npy", "train_center_pm25.npy", "train_scale_pm25.npy", "train_model_input_z.npy"):
            size = 35064 * target["N"] * 8 + 512 if filename == "train_model_input_z.npy" else target["N"] * 44 + 512
            result[prefix + filename[:-4]] = dict(path=(boundary(case) / filename).as_posix(), max_bytes=size)
    return result


def load_math():
    modules = []
    for name, path in (("_epa2022_original_normalizer", NORMALIZER), ("_epa2022_original_causal_fill", FILLER)):
        spec = importlib.util.spec_from_file_location(name, Path(path))
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        modules.append(module)
    if tuple(modules[0].KEY_FIELDS) != KEY_FIELDS or tuple(modules[0].FIELDS) != FIELDS:
        raise RuntimeError("original primary source field definition differs")
    return modules[0].normalize, modules[1].forward_fill


class InputFailure(RuntimeError):
    def __init__(self, reason, **details):
        super().__init__(reason)
        self.details = details


def bind_fixed_selection(case, selection, manifest, ids, columns, center, scale, last_z, *, np):
    target = CASES[case]
    selected = selection.get("selection", {}).get("selected", [])
    summary = manifest.get("summary", {})
    n = target["N"]
    if (selection.get("scale") != target["scale"] or selection.get("view") != "full_training"
            or selection.get("fitting_rows") != 35064 or selection.get("held_stop_rows") is not None
            or manifest.get("schema") != "stage1b_epa_88101_boundaries_20261101_r2"
            or manifest.get("scale_id") != target["scale_id"] or manifest.get("source_task_id") != "t24652"
            or (summary.get("case"), summary.get("retained_stations"), summary.get("train_rows")) != (case, n, 35064)
            or summary.get("train_last_timestamp_us") != int(np.datetime64("2021-12-31T23", "us").astype(np.int64))
            or ids.dtype != np.dtype("U11") or ids.shape != (n,) or len(set(ids.tolist())) != n
            or columns.dtype != np.int64 or columns.shape != (n,) or len(np.unique(columns)) != n
            or [row.get("site") for row in selected] != ids.tolist()
            or [row.get("source_column") for row in selected] != columns.tolist()
            or any(value.dtype != np.float64 or value.shape != (n,) or not np.isfinite(value).all()
                for value in (center, scale, last_z)) or (scale < 1e-6).any()):
        raise InputFailure("saved full-training cohort/axis/parameters differ", case=case)
    keys = []
    for row, site in zip(selected, ids):
        key = tuple(row.get("stream_key", []))
        if (len(key) != 6 or "-".join(key[:3]) != site or key[3] != "88101"
                or key[5] != "Micrograms/cubic meter (LC)" or row.get("coverage_gap_eligible") is not True):
            raise InputFailure("saved fixed primary stream differs", case=case)
        keys.append(key)
    if len(set(keys)) != n:
        raise InputFailure("saved fixed streams are not unique", case=case)
    carry = last_z * scale + center
    if not np.isfinite(carry).all():
        raise InputFailure("saved training terminal carry is not finite", case=case)
    return dict(ids=ids, columns=columns, keys=keys, center=center, scale=scale, carry=carry)


def read_training(*, np):
    result = {}
    for case, target in CASES.items():
        directory = Path(boundary(case))
        selection = json.loads(Path(SHARED / case / "selection.json").read_text(encoding="utf-8"))
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        saved = {name: np.load(directory / name, allow_pickle=False) for name in
            ("node_ids.npy", "source_column_indices.npy", "train_center_pm25.npy", "train_scale_pm25.npy")}
        train_z = np.load(directory / "train_model_input_z.npy", mmap_mode="r", allow_pickle=False)
        if train_z.dtype != np.float64 or train_z.shape != (35064, target["N"]):
            raise InputFailure("saved training fill axis differs", case=case)
        last = np.array(train_z[-1], copy=True)
        del train_z
        result[case] = bind_fixed_selection(case, selection, manifest, saved["node_ids.npy"],
            saved["source_column_indices.npy"], saved["train_center_pm25.npy"], saved["train_scale_pm25.npy"], last, np=np)
    return result


def raw_frames(normalize, *, pd):
    for item in ARCHIVES:
        path = Path(item["path"])
        if not path.is_file() or path.stat().st_size != item["bytes"]:
            raise InputFailure("fixed original archive visibility/size differs", archive_year=item["year"])
        with zipfile.ZipFile(path) as archive, archive.open(item["member"]) as stream:
            for frame in pd.read_csv(stream, chunksize=100000, dtype=str, keep_default_na=False,
                    low_memory=False, usecols=lambda name: normalize(name) in FIELDS):
                yield item["year"], frame


def assemble_frames(frames, selected_keys, normalize, *, np, pd):
    keys = sorted(set(selected_keys))
    index = {key: column for column, key in enumerate(keys)}
    values = np.full((8760, len(keys)), np.nan, dtype=np.float64)
    counts = {str(item["year"]): dict(source_rows=0, target_gmt_rows=0, target_nonhour_rows=0,
        selected_exact_hour_rows=0) for item in ARCHIVES}
    start, stop = pd.Timestamp("2022-01-01"), pd.Timestamp("2023-01-01")
    for year, frame in frames:
        data = frame.rename(columns={name: normalize(name) for name in frame.columns}).copy()
        if not set(FIELDS).issubset(data.columns):
            raise InputFailure("required original measurement fields absent", archive_year=year)
        count = counts[str(year)]
        count["source_rows"] += len(data)
        for name in KEY_FIELDS + ("date_gmt", "time_gmt"):
            data[name] = data[name].astype(str).str.strip()
        for name, width in (("state_code", 2), ("county_code", 3), ("site_num", 4)):
            data[name] = data[name].map(lambda value: value.zfill(width) if value else "")
        dates = pd.to_datetime(data["date_gmt"] + " " + data["time_gmt"], format="mixed", errors="raise")
        target = (dates >= start) & (dates < stop)
        aligned = target & dates.eq(dates.dt.floor("h"))
        count["target_gmt_rows"] += int(target.sum())
        count["target_nonhour_rows"] += int((target & ~aligned).sum())
        retained = data.loc[aligned, list(FIELDS)].copy()
        retained["hour"] = ((dates.loc[aligned] - start) / pd.Timedelta(hours=1)).astype(np.int64)
        for key, group in retained.groupby(list(KEY_FIELDS), sort=False, dropna=False):
            key = tuple(map(str, key))
            if key not in index:
                continue
            positions = group["hour"].to_numpy(dtype=np.int64)
            column = index[key]
            if len(np.unique(positions)) != len(positions) or np.isfinite(values[positions, column]).any():
                raise InputFailure("fixed stream/hour duplicate: no overwrite or averaging", archive_year=year,
                    stream_key=list(key), hour_examples=positions[:8].tolist(), counts=counts)
            # Only target-year exact-hour records in a saved training stream reach numeric conversion.
            numeric = pd.to_numeric(group["sample_measurement"], errors="raise").to_numpy(dtype=np.float64)
            if not np.isfinite(numeric).all():
                raise InputFailure("selected target observation violates original finite-value contract",
                    archive_year=year, stream_key=list(key), counts=counts)
            values[positions, column] = numeric
            count["selected_exact_hour_rows"] += len(positions)
    return values, index, counts


def materialize_case(raw, saved, forward_fill, *, np):
    mask = np.isfinite(raw)
    filled = forward_fill(raw, saved["carry"])
    z = (filled - saved["center"]) / saved["scale"]
    if not np.isfinite(z).all():
        raise InputFailure("causal fixed-parameter model coordinate is not finite")
    ticks = np.arange(np.datetime64("2022-01-01T00", "us"), np.datetime64("2023-01-01T00", "us"),
        np.timedelta64(1, "h")).astype(np.int64)
    return {"validation_pm25.npy": raw, "validation_observed.npy": mask,
        "validation_model_coordinate_z.npy": z, "validation_timestamps_us.npy": ticks,
        "node_ids.npy": saved["ids"], "source_column_indices.npy": saved["columns"]}


def write_json(path, value):
    body = json.dumps(value, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n"
    if len(body) > 32768:
        raise RuntimeError("small input boundary record exceeds32KiB")
    with path.open("xb") as stream:
        stream.write(body)


def run(*, np, pd, normalize, forward_fill, task, node, resources):
    directory = Path(OUTPUT)
    directory.mkdir()
    try:
        saved = read_training(np=np)
        values, index, counts = assemble_frames(raw_frames(normalize, pd=pd),
            [key for case in saved.values() for key in case["keys"]], normalize, np=np, pd=pd)
        results = []
        for case, target in CASES.items():
            own = saved[case]
            raw = np.asarray(values[:, [index[key] for key in own["keys"]]])
            arrays = materialize_case(raw, own, forward_fill, np=np)
            if raw.shape != (8760, target["N"]):
                raise InputFailure("fixed validation shape differs", case=case)
            output = directory / case
            output.mkdir()
            for filename, array in arrays.items():
                with (output / filename).open("xb") as stream:
                    np.save(stream, array, allow_pickle=False)
            mask = arrays["validation_observed.npy"]
            summary = dict(case=case, scale_id=target["scale_id"], N=target["N"], K_op=target["K_op"],
                validation_rows=8760, raw_observed_count=int(mask.sum()), raw_observed_fraction=float(mask.mean()),
                no_observed_2022_stations_retained=int((~mask.any(axis=0)).sum()),
                raw_negative_observed_count=int((raw[mask] < 0).sum()), raw_zero_observed_count=int((raw[mask] == 0).sum()),
                source_selection=(SHARED / case / "selection.json").as_posix(),
                source_boundary=boundary(case).as_posix(), boundary_task=target["boundary_task"],
                carry_source="last original full-training filled z * saved scale + saved observed-value center",
                artifacts={name: dict(shape=list(value.shape), dtype=str(value.dtype)) for name, value in arrays.items()})
            write_json(output / "manifest.json", dict(schema=NAME, summary=summary,
                source_task="t24652", raw_mask_is_scoring_truth=True, fitting_parameters_reused=True,
                validation_station_or_POC_screening=False, graph_basis_K_ranking_changed=False,
                decoder_input_scope="future decoder must first slice fixed retained S_m; full-node arrays are intermediate only"))
            results.append(summary)
        report = dict(schema=NAME, state="FIXED_PRIMARY88101_2022_INPUTS_PUBLISHED_ONLY",
            scheduler_task_id=task, node=node, uid=1004, gid=1008,
            runtime=dict(python=sys.version.split()[0], numpy=np.__version__, pandas=pd.__version__),
            start_resources=resources, archives=list(ARCHIVES), source_passes_per_archive=1,
            archive_counts=counts, cases=results, target_gmt=["2022-01-01T00:00:00", "2023-01-01T00:00:00"],
            same_key_hour_overwrites=0, observation_averaging=False, nonhour_rounding=False,
            selection_or_parameters_refitted=False, graph_basis_K_ranking_changed=False,
            future_archives_opened=False, future_measurements_numerically_parsed=False,
            decoder_or_service_selection=False, scientific_acceptance=False)
        write_json(directory / "complete.json", report)
        return report
    except Exception as error:
        diagnostic = dict(schema=NAME, state="INPUT_CONSTRUCTION_FAILED_NO_COMPLETE_PUBLICATION",
            scheduler_task_id=task, node=node, error_type=type(error).__name__, reason=str(error)[:2048],
            details=getattr(error, "details", {}), complete_published=False,
            graph_basis_K_ranking_changed=False, future_archives_opened=False, scientific_acceptance=False)
        write_json(directory / "diagnostic.json", diagnostic)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", binding=binding_definition()))); return 0
    if json.loads(Path(SNAPSHOT / (NAME + ".json")).read_text(encoding="utf-8")) != binding_definition():
        raise RuntimeError("fixed shared 2022 input work definition differs")
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm compute/source/runtime/BLAS1 context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES // 1024 or affinity < 1:
        raise RuntimeError("shared 2022 input construction needs one CPU and8GiB actual available memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import pandas as pd
    if (sys.version.split()[0], np.__version__, pd.__version__) != ("3.10.14", "2.1.3", "2.2.3"):
        raise RuntimeError("original primary-source numerical runtime differs")
    normalize, forward_fill = load_math()
    report = run(np=np, pd=pd, normalize=normalize, forward_fill=forward_fill, task=task, node=node,
        resources=dict(mem_available_kib=memory, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
