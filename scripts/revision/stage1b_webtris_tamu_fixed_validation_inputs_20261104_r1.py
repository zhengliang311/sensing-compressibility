"""Fixed WebTRIS/TAMU validation inputs with their distinct original semantics."""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timedelta
import gzip
import importlib.util
import itertools
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1b_webtris_tamu_fixed_validation_inputs_20261104_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
NODES = tuple("node%03d" % i for i in range(1, 7))
CORE = ROOT / "code_snapshots/stage1b_epa_calendar_boundary_20261017_r1/stage1b_epa_calendar_boundary_core_20261017.py"
TAMU_MATH = ROOT / "code_snapshots/stage1b_tamu_load_training_boundary_20261018_r1/stage1b_tamu_load_training_boundary_adapter_20261018.py"
MEMORY_BYTES = 4 * 1024**3
CASES = {
    "webtris_l0": dict(N=743, rows=2016, fitting_rows=4032, scale_id="webtris_m25_L0",
        start="2024-02-12T00:00:00", stop="2024-03-04T00:00:00", step_minutes=15,
        time_basis="original_report_calendar_no_timezone_conversion", unit="vehicles_per_15_minute_reporting_interval",
        boundary_name="stage1b_webtris_m25_training_boundary_20261017_r1",
        source_name="stage1b_webtris_m25_raw_20261017_r1", center="train_center_log1p_volume.npy",
        train_model="train_model_input_centered_log1p.npy", raw="validation_volume.npy",
        model="validation_model_input_centered_log1p.npy"),
    "tamu_load_l0": dict(N=1125, rows=2208, fitting_rows=4368, scale_id="tamu_load_N1125",
        start="2016-07-01T00:00:00", stop="2016-10-01T00:00:00", step_minutes=60,
        time_basis="source_unspecified_preserved_calendar_labels", unit="MW",
        boundary_name="stage1b_tamu_load_calendar_boundary_20261018_r1",
        source_name="stage1b_tamu_load_raw_20261018_r1", center="train_center_mw.npy",
        train_model="train_model_input_centered_mw.npy", raw="validation_load_mw.npy",
        model="validation_model_input_centered_mw.npy")}


def specification(case):
    item = CASES[case]
    return dict(case=case, **item, boundary=(ROOT / "data" / item["boundary_name"] / "full_training").as_posix(),
        source=(ROOT / "data" / item["source_name"]).as_posix(), output=(OUTPUT / case).as_posix())


def binding_definition():
    return dict(schema=NAME, cases={case: specification(case) for case in CASES},
        workorder="logs/stage1b_three_saved_cohort_validation_input_workorder_20261104_r1.json",
        original_math=dict(causal_fill=CORE.as_posix(), tamu_complete_contribution_sum=TAMU_MATH.as_posix()),
        semantics=dict(webtris="finite duplicate Total Volume sum_min_count_1; log1p causal carry; no scale",
            tamu="all1350 original named MW contributions; bus-hour observed only if every contribution finite; no scale"),
        dynamic_dependencies="WebTRIS worker derives its743 report paths from saved IDs and the adopted989-file manifest; static roles do not pretend to enumerate those report paths",
        execution=dict(cpu_cores=1, ram_mib=4096, timeout_seconds=3600, blas_threads=1,
            allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        training_cohort_parameters_graph_or_ranking_refit=False, decoder_or_service_or_future_selection=False)


def source_inputs(case):
    target = specification(case); n = target["N"]
    own, source = PurePosixPath(target["boundary"]), PurePosixPath(target["source"])
    inputs = dict(boundary_manifest=dict(path=(own / "manifest.json").as_posix(), max_bytes=32768),
        node_ids=dict(path=(own / "node_ids.npy").as_posix(), max_bytes=n * 64 + 512),
        center=dict(path=(own / target["center"]).as_posix(), max_bytes=n * 8 + 512),
        train_model=dict(path=(own / target["train_model"]).as_posix(), max_bytes=target["fitting_rows"] * n * 8 + 512),
        raw_complete=dict(path=(source / "complete.json").as_posix(), max_bytes=65536),
        causal_fill=dict(path=CORE.as_posix(), max_bytes=32768))
    if case == "webtris_l0":
        inputs["raw_file_manifest"] = dict(path=(source / "file_manifest.json").as_posix(), max_bytes=1048576)
    else:
        inputs["raw_csv"] = dict(path=(source / "Time Series/ACTIVISg2000_load_time_series_MW.csv").as_posix(), max_bytes=107115910)
        inputs["original_contribution_math"] = dict(path=TAMU_MATH.as_posix(), max_bytes=32768)
        for name in ("contribution_bus_ids.npy", "contribution_load_ids.npy"):
            inputs[name[:-4]] = dict(path=(own / name).as_posix(), max_bytes=1350 * 8 + 512)
    return inputs


def load_math(case):
    modules = []
    entries = [("stage1b_epa_calendar_boundary_core_20261017", CORE)]
    if case == "tamu_load_l0": entries.append(("_new_validation_original_tamu_math", TAMU_MATH))
    for name, path in entries:
        spec = importlib.util.spec_from_file_location(name, Path(path))
        module = importlib.util.module_from_spec(spec); sys.modules[name] = module; spec.loader.exec_module(module)
        modules.append(module)
    return modules


def small_json(path, bound=65536):
    with Path(path).open("rb") as stream: body = stream.read(bound + 1)
    if not 0 < len(body) <= bound: raise RuntimeError("bounded original metadata required")
    return json.loads(body)


def read_fixed(case, *, np):
    target = specification(case); inputs = source_inputs(case)
    manifest = small_json(inputs["boundary_manifest"]["path"], 32768); summary = manifest.get("summary", {})
    count_field = "retained_stations" if case == "webtris_l0" else "retained_buses"
    previous = np.datetime64(target["start"], "us") - np.timedelta64(target["step_minutes"], "m")
    if (manifest.get("schema") != target["boundary_name"] or manifest.get("scale_id") != target["scale_id"]
            or manifest.get("source_unit") != target["unit"]
            or summary.get("name") != "full_training" or summary.get(count_field) != target["N"]
            or summary.get("train_rows") != target["fitting_rows"]
            or np.datetime64(summary.get("train_last"), "us") != previous):
        raise RuntimeError("saved full-training cohort/calendar boundary differs")
    if case == "webtris_l0":
        if summary.get("duplicate_timestamp_aggregation") != "sum_min_count_1":
            raise RuntimeError("saved WebTRIS aggregation semantics differ")
    elif (summary.get("retained_contributions") != 1350
            or summary.get("contribution_aggregation") != "sum_only_if_all_named_contributions_finite_else_missing"
            or summary.get("standard_deviation_scaling") is not False or summary.get("log1p_applied") is not False):
        raise RuntimeError("saved TAMU contribution/model semantics differ")
    ids = np.load(inputs["node_ids"]["path"], allow_pickle=False)
    center = np.load(inputs["center"]["path"], allow_pickle=False)
    model = np.load(inputs["train_model"]["path"], mmap_mode="r", allow_pickle=False)
    n = target["N"]
    if (ids.shape != (n,) or len(np.unique(ids)) != n or center.dtype != np.float64 or center.shape != (n,)
            or not np.isfinite(center).all() or model.dtype != np.float64
            or model.shape != (target["fitting_rows"], n)):
        raise RuntimeError("saved physical axis/center/training model shape differs")
    carry = np.array(model[-1], copy=True) + center; del model
    if not np.isfinite(carry).all(): raise RuntimeError("saved training terminal carry is not finite")
    saved = dict(ids=ids, center=center, carry=carry)
    if case == "webtris_l0":
        if ids.dtype.kind != "U" or any(not str(site).isdigit() for site in ids):
            raise RuntimeError("saved WebTRIS physical site IDs differ")
    else:
        buses = np.load(inputs["contribution_bus_ids"]["path"], allow_pickle=False)
        loads = np.load(inputs["contribution_load_ids"]["path"], allow_pickle=False)
        if (ids.dtype != np.int64 or buses.dtype != np.int64 or loads.dtype != np.int64
                or buses.shape != (1350,) or loads.shape != (1350,)
                or len(set(zip(buses.tolist(), loads.tolist()))) != 1350
                or not np.array_equal(np.unique(buses), ids)):
            raise RuntimeError("saved TAMU1350 contribution-to1125 bus binding differs")
        saved.update(buses=buses, loads=loads)
    return saved


def parse_webtris_rows(rows, site, date_cache, *, np, pd):
    """New target-window consumer of the original report sum/min-count semantics."""
    sums, counts = np.zeros(2016), np.zeros(2016, dtype=np.int32)
    facts = dict(target_records=0, nonvalidation_date_rows_ignored=0, invalid_timestamp_rows=0)
    start, stop = np.datetime64("2024-02-12", "D"), np.datetime64("2024-03-04", "D")
    for row in rows:
        if row["site_id"].strip() != site: raise RuntimeError("WebTRIS report physical site differs")
        text = row["Report Date"].strip()
        if text not in date_cache:
            date = pd.to_datetime(text, errors="coerce")
            date_cache[text] = None if pd.isna(date) else np.datetime64(date.normalize().to_datetime64(), "D")
        date = date_cache[text]
        if date is None: facts["invalid_timestamp_rows"] += 1; continue
        if not start <= date < stop: facts["nonvalidation_date_rows_ignored"] += 1; continue
        try: interval = float(row["Time Interval"])
        except ValueError: interval = np.nan
        if not np.isfinite(interval) or interval != int(interval) or not 0 <= interval < 96:
            facts["invalid_timestamp_rows"] += 1; continue
        index = int((date - start).astype(int)) * 96 + int(interval)
        facts["target_records"] += 1
        try: value = float(row["Total Volume"])
        except ValueError: value = np.nan
        if np.isinf(value) or (np.isfinite(value) and value < 0):
            raise RuntimeError("WebTRIS target volume is infinite or negative under original semantics")
        if np.isfinite(value): sums[index] += value; counts[index] += 1
    values = np.full(2016, np.nan); values[counts > 0] = sums[counts > 0]
    facts["duplicate_finite_target_records_summed"] = int(np.maximum(counts - 1, 0).sum())
    return values, facts


def read_webtris(saved, *, np, pd):
    source = PurePosixPath(specification("webtris_l0")["source"])
    publication = small_json(source / "complete.json")
    if (publication.get("state"), publication.get("file_count"), publication.get("payload_bytes")) != (
            "WEBTRIS_EXISTING_SOURCE_TRANSFER_COMPLETE", 989, 84804587):
        raise RuntimeError("original adopted WebTRIS source publication differs")
    records = small_json(source / "file_manifest.json", 1048576).get("files", [])
    reports = {}
    for row in records:
        match = re.fullmatch(r"raw/20240101_20240324/site_([0-9]+)_20240101_20240324\.csv\.gz", row["relative_path"])
        if match: reports[match.group(1)] = row
    if len(records) != 989 or len(reports) != 988: raise RuntimeError("adopted WebTRIS report inventory differs")
    values = np.full((2016, len(saved["ids"])), np.nan); aggregate = {}; cache = {}
    for column, value in enumerate(saved["ids"]):
        site = str(value)
        if site not in reports: raise RuntimeError("fixed training site lacks its original report")
        row = reports[site]; path = Path(source / row["relative_path"])
        if not path.is_file() or path.stat().st_size != row["bytes"]:
            raise RuntimeError("fixed WebTRIS report visibility/size differs")
        with gzip.open(path, "rt", encoding="utf-8-sig", newline="") as stream:
            values[:, column], facts = parse_webtris_rows(csv.DictReader(stream), site, cache, np=np, pd=pd)
        for key, count in facts.items(): aggregate[key] = aggregate.get(key, 0) + count
    return values, dict(selected_report_count=len(saved["ids"]), passes_per_selected_report=1,
        parser_counts=aggregate, date_strings_outside_validation_mechanically_scanned=True,
        future_volume_values_numerically_parsed=False)


def parse_tamu_rows(reader, saved_buses, saved_loads, aggregate, *, np):
    """Check original calendar/width; convert only rows[4368,6576) MW cells."""
    header, labels = next(reader), next(reader)
    pattern = re.compile(r"^Bus\s+(\d+)\s+#(\d+)\s+(MW|MVAR)$")
    matches = [(i, pattern.fullmatch(label)) for i, label in enumerate(labels)]
    columns = [(i, int(m[1]), int(m[2])) for i, m in matches if m and m[3] == "MW"]
    buses = np.asarray([b for _, b, _ in columns], dtype=np.int64)
    loads = np.asarray([l for _, _, l in columns], dtype=np.int64)
    if (len(header) != 1356 or len(labels) != 1356 or labels[:5] != ["Date", "Time", "Num Load", "Total MW Load", "Total Mvar Load"]
            or len(columns) != 1350 or any(m and m[3] != "MW" for _, m in matches)
            or not np.array_equal(buses, saved_buses) or not np.array_equal(loads, saved_loads)):
        raise RuntimeError("original TAMU column-width/named contribution binding differs")
    values = np.full((2208, len(columns)), np.nan)
    facts = dict(validation_numeric_rows=0, missing_or_unparseable_contribution_cells=0,
        numeric_nonfinite_contribution_cells=0, negative_finite_contribution_cells=0, zero_finite_contribution_cells=0)
    count = 0
    for index, row in enumerate(itertools.islice(reader, 6576)):
        if (len(row) != len(labels) or datetime.strptime(row[0] + " " + row[1], "%m/%d/%Y %I:%M:%S %p") !=
                datetime(2016, 1, 1) + timedelta(hours=index)):
            raise RuntimeError("original TAMU source calendar/row width differs before validation stop")
        count += 1
        if index < 4368: continue
        facts["validation_numeric_rows"] += 1
        for column, (source_column, _, _) in enumerate(columns):
            try: value = float(row[source_column])
            except ValueError: facts["missing_or_unparseable_contribution_cells"] += 1; continue
            if not np.isfinite(value): facts["numeric_nonfinite_contribution_cells"] += 1
            elif value < 0: facts["negative_finite_contribution_cells"] += 1
            elif value == 0: facts["zero_finite_contribution_cells"] += 1
            values[index - 4368, column] = value
    if count != 6576: raise RuntimeError("TAMU source stops before the fixed validation boundary")
    raw, mask, contribution_mask, ids = aggregate(values, buses)
    return raw, mask, contribution_mask, ids, facts


def read_tamu(saved, math, *, np):
    source = PurePosixPath(specification("tamu_load_l0")["source"])
    publication = small_json(source / "complete.json")
    if (publication.get("schema") != "stage1b_tamu_existing_load_source_transfer_20261018_r1"
            or publication.get("state") != "TAMU_EXISTING_LOAD_SOURCE_TRANSFER_COMPLETE"
            or publication.get("target") != source.as_posix() or publication.get("file_count") != 3
            or publication.get("payload_bytes") != 107115910 or publication.get("load_header") != math.EXPECTED_HEADER):
        raise RuntimeError("adopted original TAMU source/header publication differs")
    with Path(source / "Time Series/ACTIVISg2000_load_time_series_MW.csv").open(encoding="utf-8-sig", newline="") as stream:
        raw, mask, contribution_mask, ids, facts = parse_tamu_rows(csv.reader(stream), saved["buses"],
            saved["loads"], math.aggregate_complete_contributions, np=np)
    if not np.array_equal(ids, saved["ids"]): raise RuntimeError("TAMU validation physical axis differs")
    return raw, dict(parser_counts=facts, complete_contribution_observed_count=int(contribution_mask.sum()),
        source_calendar_rows_mechanically_checked=6576, future_rows_or_values_read=False), contribution_mask


def materialize(case, raw, saved, forward_fill, *, np):
    target = specification(case)
    if raw.dtype != np.float64 or raw.shape != (target["rows"], target["N"]):
        raise RuntimeError("new fixed validation raw shape differs")
    if np.isinf(raw).any(): raise RuntimeError("aggregated raw observations must be finite or missing")
    observed = np.isfinite(raw)
    if case == "webtris_l0" and (raw[observed] < 0).any(): raise RuntimeError("original WebTRIS nonnegative volume contract differs")
    signal = np.log1p(raw) if case == "webtris_l0" else raw
    model = forward_fill(signal, saved["carry"]) - saved["center"]
    if not np.isfinite(model).all(): raise RuntimeError("new causal model input is not finite")
    ticks = np.arange(np.datetime64(target["start"], "us"), np.datetime64(target["stop"], "us"),
        np.timedelta64(target["step_minutes"], "m")).astype(np.int64)
    return {target["raw"]: raw, "validation_observed.npy": observed, target["model"]: model,
        "validation_timestamps_us.npy": ticks, "node_ids.npy": saved["ids"]}


def write_json(path, value):
    body = (json.dumps(value, sort_keys=True, allow_nan=False) + "\n").encode()
    if len(body) > 32768: raise RuntimeError("small result exceeds32768B")
    with path.open("xb") as stream: stream.write(body)


def publish(case, *, np, pd, modules, task, node, resources):
    target = specification(case); output = Path(target["output"]); output.mkdir(parents=True)
    try:
        saved = read_fixed(case, np=np)
        if case == "webtris_l0": raw, scope = read_webtris(saved, np=np, pd=pd); contribution_mask = None
        else: raw, scope, contribution_mask = read_tamu(saved, modules[1], np=np)
        arrays = materialize(case, raw, saved, modules[0].forward_fill, np=np)
        if contribution_mask is not None:
            arrays.update({"validation_contribution_observed.npy": contribution_mask,
                "contribution_bus_ids.npy": saved["buses"], "contribution_load_ids.npy": saved["loads"]})
        for filename, array in arrays.items():
            with (output / filename).open("xb") as stream: np.save(stream, array, allow_pickle=False)
        mask = arrays["validation_observed.npy"]
        report = dict(schema=NAME, state="FIXED_ORIGINAL_COHORT_VALIDATION_INPUT_PUBLISHED_ONLY", case=case,
            scheduler_task_id=task, node=node, uid=1004, gid=1008, target=target,
            runtime=dict(python=sys.version.split()[0], numpy=np.__version__, pandas=None if pd is None else pd.__version__),
            start_resources=resources, source_scope=scope,
            artifacts={name: dict(shape=list(array.shape), dtype=str(array.dtype)) for name, array in arrays.items()},
            raw_observed_count=int(mask.sum()), raw_observed_fraction=float(mask.mean()),
            no_observed_validation_nodes_retained=int((~mask.any(axis=0)).sum()),
            raw_negative_observed_count=int((raw[mask] < 0).sum()), raw_zero_observed_count=int((raw[mask] == 0).sum()),
            carry="saved terminal training centered model row plus saved own training center; no scale",
            observation_mask_is_raw_truth=True, filled_values_are_observed_truth=False,
            full_node_model_arrays_are_intermediate_only=True,
            downstream_decoder="slice fixed retained S_m values and actual mask first; unretained raw truth belongs to scorer",
            cohort_eligibility_center_graph_basis_ranking_refitted=False, original_source_modified=False,
            future_numeric_values_read=False, decoder_service_or_deployment_run=False, scientific_acceptance=False)
        write_json(output / "complete.json", report); return report
    except Exception as error:
        write_json(output / "diagnostic.json", dict(schema=NAME, case=case, scheduler_task_id=task, node=node,
            state="NEW_VALIDATION_INPUT_FAILED_NO_COMPLETE", error_type=type(error).__name__, reason=str(error)[:2048],
            complete_published=False, scientific_acceptance=False))
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=tuple(CASES), required=True); parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write: print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", target=specification(args.case)))); return 0
    if small_json(SNAPSHOT / (NAME + ".json")) != binding_definition(): raise RuntimeError("fixed new work definition differs")
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm compute/source/runtime context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES // 1024 or affinity < 1: raise RuntimeError("oneCPU/fourGiB actual input resources required")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    pd = None
    if args.case == "webtris_l0": import pandas as pd
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3") or (pd is not None and pd.__version__ != "2.2.3"):
        raise RuntimeError("original numerical runtime differs")
    report = publish(args.case, np=np, pd=pd, modules=load_math(args.case), task=task, node=node,
        resources=dict(mem_available_kib=memory, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == "__main__": raise SystemExit(main())
