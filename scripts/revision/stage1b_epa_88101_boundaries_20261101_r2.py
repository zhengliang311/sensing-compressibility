"""Materialize one accepted primary88101 scale/fitting-view boundary only."""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1b_epa_88101_boundaries_20261101_r2"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
SOURCE = ROOT / "data/stage1b_epa_88101_shared_training_source_20261031_r1"
CORE = ROOT / "code_snapshots/stage1b_epa_calendar_boundary_20261017_r1/stage1b_epa_calendar_boundary_core_20261017.py"
SNAPSHOT = ROOT / "code_snapshots" / NAME
NODES = ("node002", "node003", "node006")
SCALE_IDS = {"L1": "epa_hourly_pm25_west_us_L1", "L2": "epa_hourly_pm25_us_L2"}
FITS = {"full_training": (35064, None), "train2018_hold2019": (8760, 17520),
        "train2018_2019_hold2020": (17520, 26304), "train2018_2020_hold2021": (26304, 35064)}
COUNTS = {"L1": ((76, 8, 93), (102, 8, 67), (95, 8, 74), (84, 8, 85)),
          "L2": ((312, 36, 462), (412, 46, 352), (371, 43, 396), (335, 39, 436))}
CASES = {scale + "__" + view: dict(scale=scale, view=view, fitting_rows=stop, held_stop_rows=end,
    N=COUNTS[scale][i][0], tied_sites=COUNTS[scale][i][1], no_eligible_sites=COUNTS[scale][i][2])
    for scale in COUNTS for i, (view, (stop, end)) in enumerate(FITS.items())}
MEMORY_BYTES = 4 * 1024**3


def output(case):
    return ROOT / "data" / (NAME + "__" + case)


def input_paths(case):
    directory = SOURCE / case
    return [str(SOURCE / "primary_stream_values.npy"), str(SOURCE / "training_timestamps_us.npy"),
        *(str(directory / name) for name in ("selection.json", "source_column_indices.npy", "node_ids.npy",
            "train_center_pm25.npy", "train_scale_pm25.npy"))]


def load_forward_fill():
    name = "stage1b_epa_calendar_boundary_core_20261017"
    spec = importlib.util.spec_from_file_location(name, CORE)
    module = importlib.util.module_from_spec(spec); sys.modules[name] = module
    spec.loader.exec_module(module)
    return module.forward_fill


def materialize_numeric(raw, center, scale, *, fit_stop, held_stop, forward_fill, np):
    """Use saved fitting parameters and one fixed stream; never fit parameters."""
    stop = held_stop if held_stop is not None else fit_stop
    if (raw.dtype != np.float64 or raw.ndim != 2 or raw.shape[0] != stop
            or center.dtype != np.float64 or scale.dtype != np.float64
            or center.shape != (raw.shape[1],) or scale.shape != center.shape
            or not np.isfinite(center).all() or not np.isfinite(scale).all() or (scale < 1e-6).any()
            or not 0 < fit_stop <= stop or (held_stop is not None and held_stop <= fit_stop)):
        raise RuntimeError("saved primary fitting parameter/input axes differ")
    train = raw[:fit_stop]; mask = np.isfinite(train)
    filled = forward_fill(train, center)
    arrays = {"train_pm25.npy": train, "train_observed.npy": mask,
        "train_model_input_z.npy": (filled - center) / scale,
        "train_center_pm25.npy": center, "train_scale_pm25.npy": scale}
    if held_stop is not None:
        held = raw[fit_stop:held_stop]
        arrays.update({"held_training_pm25.npy": held, "held_training_observed.npy": np.isfinite(held),
            "held_training_model_input_z.npy": (forward_fill(held, filled[-1]) - center) / scale})
    return arrays


def bind_selection(case, record, columns, ids, *, np):
    target = CASES[case]; n = target["N"]
    selected = record.get("selection", {}).get("selected", [])
    geometry = record.get("selected_stream_coordinate_candidates", [])
    if (any(record.get(key) != target[key] for key in ("scale", "view", "fitting_rows", "held_stop_rows"))
            or columns.dtype != np.int64 or columns.shape != (n,) or len(np.unique(columns)) != n
            or (columns < 0).any() or (columns >= 1267).any()
            or ids.dtype != np.dtype("U11") or ids.shape != (n,) or len(set(ids.tolist())) != n
            or [row.get("source_column") for row in selected] != columns.tolist()
            or [row.get("site") for row in selected] != ids.tolist()
            or len(record.get("selection", {}).get("tied_sites", [])) != target["tied_sites"]
            or len(record.get("selection", {}).get("no_eligible_sites", [])) != target["no_eligible_sites"]
            or len(geometry) != n):
        raise RuntimeError("accepted own-fit physical stream mapping differs")
    coords = []
    for column, site, row, item in zip(columns, ids, selected, geometry):
        key, candidates = row.get("stream_key", []), item.get("candidates", [])
        if (len(key) != 6 or "-".join(key[:3]) != site or key[3] != "88101"
                or key[5] != "Micrograms/cubic meter (LC)" or row.get("coverage_gap_eligible") is not True
                or item.get("source_column") != int(column) or item.get("state") != "UNIQUE_FINITE_FITTING_PAIR"
                or len(candidates) != 1 or not 0 <= candidates[0].get("first_fitting_hour", -1) < target["fitting_rows"]):
            raise RuntimeError("accepted fixed primary stream or fitting geometry differs")
        coords.append([candidates[0]["latitude"], candidates[0]["longitude"]])
    coordinates = np.asarray(coords, dtype=np.float64)
    if coordinates.shape != (n, 2) or not np.isfinite(coordinates).all():
        raise RuntimeError("own-fit unique finite geographic axis required")
    return coordinates


def read_inputs(case, *, np):
    target = CASES[case]; directory = Path(SOURCE / case)
    with (directory / "selection.json").open(encoding="utf-8") as stream:
        selection = json.load(stream)
    small = {name: np.load(directory / name, allow_pickle=False) for name in
        ("source_column_indices.npy", "node_ids.npy", "train_center_pm25.npy", "train_scale_pm25.npy")}
    columns, ids = small["source_column_indices.npy"], small["node_ids.npy"]
    coordinates = bind_selection(case, selection, columns, ids, np=np)
    values = np.load(Path(SOURCE / "primary_stream_values.npy"), mmap_mode="r", allow_pickle=False)
    ticks = np.load(Path(SOURCE / "training_timestamps_us.npy"), mmap_mode="r", allow_pickle=False)
    if values.dtype != np.float64 or values.shape != (35064, 1267) or ticks.dtype != np.int64 or ticks.shape != (35064,):
        raise RuntimeError("accepted shared training source header axes differ")
    stop = target["held_stop_rows"] or target["fitting_rows"]
    ticks = np.asarray(ticks[:stop])
    if (ticks[0] != np.datetime64("2018-01-01T00", "us").astype(np.int64)
            or not np.all(np.diff(ticks) == 3600000000)
            or ticks[-1] >= np.datetime64("2022-01-01T00", "us").astype(np.int64)):
        raise RuntimeError("original exact-hour microsecond GMT fitting/held calendar differs")
    raw = np.asarray(values[:stop, columns])
    return raw, ticks, coordinates, small, selection


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def run(case, *, np, forward_fill):
    target = CASES[case]; stop = target["fitting_rows"]
    directory = Path(output(case)); directory.mkdir()
    raw, ticks, coordinates, saved, selection = read_inputs(case, np=np)
    arrays = materialize_numeric(raw, saved["train_center_pm25.npy"], saved["train_scale_pm25.npy"],
        fit_stop=stop, held_stop=target["held_stop_rows"], forward_fill=forward_fill, np=np)
    arrays.update({"node_ids.npy": saved["node_ids.npy"], "source_column_indices.npy": saved["source_column_indices.npy"],
        "coordinates_lat_lon.npy": coordinates, "train_timestamps_us.npy": ticks[:stop]})
    if target["held_stop_rows"] is not None:
        arrays["held_training_timestamps_us.npy"] = ticks[stop:]
    expected_counts = np.asarray([row["fitting_observed_hours"] for row in selection["selection"]["selected"]], dtype=np.int64)
    if not np.array_equal(arrays["train_observed.npy"].sum(axis=0), expected_counts):
        raise RuntimeError("new mask materialization disagrees with saved own-column observed-hour counts")
    for filename, value in arrays.items():
        with (directory / filename).open("xb") as stream:
            np.save(stream, value, allow_pickle=False)
    train_mask = arrays["train_observed.npy"]
    summary = dict(case=case, scale=target["scale"], view=target["view"], retained_stations=target["N"], train_rows=stop,
        train_first_timestamp_us=int(ticks[0]), train_last_timestamp_us=int(ticks[stop - 1]),
        training_observed_count=int(train_mask.sum()), training_observed_fraction=float(train_mask.mean()),
        tied_sites_retained_as_exclusions=target["tied_sites"], no_eligible_sites_retained_as_exclusions=target["no_eligible_sites"],
        selected_geometry_unresolved=0, fitted_parameters="saved own-view observed PM2.5 center and scale, reused unchanged",
        fitting_initial_gap_fill="saved fitting observed mean then forward fill",
        held_fill="last fitting filled value, then current or earlier held observation only",
        scoring_truth="raw observed mask only, never filled truth",
        graph_analysis_center_z="NOT_COMPUTED; downstream graph must save its own filled-fitting-z analysis center")
    if target["held_stop_rows"] is not None:
        held_mask = arrays["held_training_observed.npy"]
        summary.update(held_rows=len(held_mask), held_first_timestamp_us=int(ticks[stop]), held_last_timestamp_us=int(ticks[-1]),
            held_observed_count=int(held_mask.sum()), held_observed_fraction=float(held_mask.mean()),
            held_role="training-period roll-forward only, not2022 validation or2023-2024 future")
    manifest = dict(schema=NAME, scale_id=SCALE_IDS[target["scale"]],
        training_cohort_definition=dict(primary_parameter="88101", source_task_id="t24652", fitting_view=target["view"],
            selection="saved own-fit qualified unique maximum-availability fixed stream; tied sites excluded",
            original_static_cohort_replaced=False),
        source_unit="Micrograms/cubic meter (LC)", source_shared=str(SOURCE), source_task_id="t24652",
        source_selection=str(SOURCE / case / "selection.json"), physical_axis="node_ids.npy", timestamp_unit="microseconds",
        summary=summary, artifacts={name: dict(shape=list(value.shape), dtype=str(value.dtype)) for name, value in arrays.items()},
        POC_selection_or_eligibility_recomputed=False, fitting_center_or_scale_recomputed=False,
        raw_negative_zero_and_missingness_preserved=True, source_arrays_modified=False,
        validation_or_future_read=False, geographic_boundary_only=True, graph_fit=False,
        spectral_computation=False, deployment_selection=False, scientific_acceptance=False)
    write_json(directory / "manifest.json", manifest)
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--case", choices=tuple(CASES), required=True)
    parser.add_argument("--write", action="store_true"); args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="EPA_BOUNDARY_PREPARED_NOT_EXECUTED", case=args.case, output=str(output(args.case))))); return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or any(os.environ.get(name) != "1" for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm CPU/identity/source/runtime context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES // 1024 or affinity < 1:
        raise RuntimeError("new boundary needs one CPU and4GiB actual memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("original boundary numerical runtime differs")
    manifest = run(args.case, np=np, forward_fill=load_forward_fill())
    report = dict(schema=NAME, state="OWN_FIT_PRIMARY88101_BOUNDARY_PUBLISHED_ONLY", case=args.case,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, runtime=dict(python=sys.version.split()[0], numpy=np.__version__),
        start_resources=dict(mem_available_kib=memory, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES),
        manifest=str(output(args.case) / "manifest.json"), source_task_id="t24652", summary=manifest["summary"],
        raw_ZIP_or_CSV_read=False, old_L0_cache_read=False, source_reprocessed=False, POC_selection_or_eligibility_recomputed=False,
        fitting_center_or_scale_recomputed=False, graph_analysis_center_computed=False, validation_or_future_read=False,
        graph_fit=False, eigensolve=False, training_guidance_accepted=False, scientific_acceptance=False)
    write_json(Path(output(args.case)) / "complete.json", report)
    print(json.dumps(report, sort_keys=True), flush=True); return 0


if __name__ == "__main__":
    raise SystemExit(main())
