"""Two fixed EPA validation pilots. Compute control outages only, reuse three saved cells."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

import numpy as np


NAME = "stage2_epa_placement_fault_pilots_20261213_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT = ROOT / "code_snapshots" / NAME
OUTPUT = ROOT / "data" / NAME
CASES = ("L1__full_training", "L2__full_training")
VIEWS = ("all_network", "fixed_sentinel")
STATE = "PLACEMENT_FAULT_PILOT_DAILY_PUBLISHED_PENDING_STORED_ACCEPTANCE"
PLACEMENT = "stage2_epa_matched_placement_scoring_20261115_r1"
ROLES = ("normal_primary", "placement", "normal_controls", "priority_plan", "primary_fault")
REFS = ("normal_primary", "normal_controls", "primary_fault")
MEMORY_BYTES = 4 * 1024**3


def source_modules():
    snapshots = ROOT / "code_snapshots"
    return dict(placement=(snapshots / PLACEMENT / (PLACEMENT + ".py")).as_posix(),
                fault=(snapshots / "stage2_epa_persistent_fault_pilot_20261125_r1" /
                       "stage2_epa_persistent_fault_inputs_20261125_r1.py").as_posix(),
                pairing=(SNAPSHOT / "stage2_epa_placement_fault_inputs_20261213_r1.py").as_posix())


def _module(path):
    spec = importlib.util.spec_from_file_location(Path(path).stem, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _references(case, spec):
    cfg = spec["cases"][case]
    return {role: spec[role] if role == "normal_primary" else cfg[role] for role in ROLES}


def validate_spec(spec):
    """The planning JSON alone does not release either compute node run."""
    if (spec["schema"] != NAME or spec["state"] != "REVIEWED_TWO_PILOT_INPUTS"
            or spec["production_ready"] is not True or spec["future_read"] is not False
            or spec["data_root"] != (ROOT / "data").as_posix() or spec["python"] != PYTHON.as_posix()
            or set(spec["cases"]) != set(CASES) or spec["method"] != "sample_lmmse"
            or spec["primary"] != "multilayer_informed_primary" or spec["views"] != list(VIEWS)
            or spec["nominal_percent"] != [5, 10, 20, 30] or spec["priorities"] != ["random00", "leverage"]
            or spec["validation_GMT"] != ["2022-01-01T00:00:00", "2023-01-01T00:00:00"]
            or (spec["validation_hours"], spec["days"], spec["partition_task"]) != (8760, 365, "t30664")):
        raise ValueError("reviewed two-pilot input binding required")
    for case in CASES:
        l1 = case == CASES[0]
        cfg = spec["cases"][case]
        plan = "stage2_epa_persistent_fault_panel_20261125_r2" if l1 else "stage2_epa_l2_fault_plan_20261126_r1"
        groups = ("owner_block", "base", 272) if l1 else ("owner_batch", "k0094_p000", 64)
        fault = cfg["primary_fault"]
        tasks = ("t30919", "t30955", "t30957", "t38233", "t38238") if l1 else (
            "t30919", "t30956", "t30958", "t39085", "t42273")
        directories = ("stage2_epa_88101_validation_daily_statistics_20261110_r2/two_cases",
                       f"stage2_epa_training_placement_ids_20261114_r1/{case}", f"{PLACEMENT}/{case}/deterministic",
                       f"{plan}/{case}/owner_plan", f"{plan}/{case}/" + ("blocks/base" if l1 else "batches/k0094_p000"))
        refs = _references(case, spec)
        if (tuple((refs[r]["task"], refs[r]["directory"]) for r in ROLES) != tuple(zip(tasks, directories))
                or (fault["owner_field"], fault["owner_group"], fault["source_columns"]) != groups
                or (cfg["N"], cfg["K"], cfg["sentinels"], cfg["budget"]) != (
                    (76, 63, 13, 23) if l1 else (312, 272, 40, 94))
                or cfg["controls"] != ["physical_degree", "spatial_coverage"] + (["physical_only_QR"] if l1 else [])
                or cfg["failed_counts"] != ([2, 3, 5, 7] if l1 else [5, 10, 19, 29])
                or cfg["valid_counts"] != ([628980, 110248] if l1 else [2561885, 328882])
                or (cfg["nominal_new_controls"], cfg["nominal_new_view_columns"]) != ((24, 48) if l1 else (16, 32))):
            raise ValueError("fixed pilot coordinates or source roles differ: " + case)


def source_inputs(case, spec, files):
    """Admission inventory. No scoring, predictions, model fits or files opened here."""
    refs = _references(case, spec)
    sources = files.source_inputs(case)

    def add(role, field, extension="json", limit=32768):
        path = ROOT / "data" / refs[role]["directory"] / (field + "." + extension)
        sources[role + "." + field] = dict(path=path.as_posix(), max_bytes=limit)

    for role in ROLES:
        add(role, "complete")
    add("placement", "placement_orders", limit=512 * 1024)
    add("priority_plan", "owner_plan", limit=16 * 1024**2)
    for role in ("normal_controls", "primary_fault"):
        add(role, "columns", limit=1024**2)
    add("normal_controls", "ledger", limit=1024**2)
    for role, width in _widths(case, spec).items():
        add(role, "day_start_us", "npy", 365 * 8 + 512)
        for field in ("model_sse", "valid_count"):
            add(role, field, "npy", 365 * 8 * width + 512)
    return sources


def _widths(case, spec):
    return dict(normal_primary=88, normal_controls=60 if case == CASES[0] else 40,
                primary_fault=spec["cases"][case]["primary_fault"]["source_columns"])


def _bind_sources(case, spec, reports):
    refs = _references(case, spec)
    for role, report in reports.items():
        if (report["scheduler_task_id"] != refs[role]["task"] or (report["uid"], report["gid"]) != (1004, 1008)
                or (role != "normal_primary" and report["case"] != case)
                or (role != "placement" and report["future_read"] is not False)):
            raise ValueError("saved input identity differs: " + role)
    l1 = case == CASES[0]
    plan = "L1_TRAINING_ID_FAULT_OWNERSHIP_PLAN_PUBLISHED_NOT_SCORED" if l1 else (
        "L2_TRAINING_ASSET_FAULT_OWNER_PLAN_PUBLISHED_NOT_SCORED")
    status = "L1_FAULT_BLOCK_DIRECT_OWNERS_PUBLISHED_PENDING_PANEL_JOIN" if l1 else (
        "L2_FAULT_BATCH_DIRECT_OWNERS_PUBLISHED_PENDING_STORED_ACCEPTANCE")
    normal, controls, fault = (reports[r] for r in REFS)
    if (normal["state"] != "DAILY_VALIDATION_SUFFICIENT_STATISTICS_PUBLISHED_NOT_INFERENCE"
            or controls["state"] != "MATCHED_PLACEMENT_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE"
            or (controls["shard"], controls["placement_task"], controls["primary_daily_task"]) != (
                "deterministic", refs["placement"]["task"], refs["normal_primary"]["task"])
            or reports["priority_plan"]["state"] != plan or fault["state"] != status
            or fault["owner_plan_task"] != refs["priority_plan"]["task"]
            or fault["block" if l1 else "batch"] != refs["primary_fault"]["owner_group"]
            or (not l1 and fault["original_budget"] != 94)):
        raise ValueError("original saved reference chain differs")


def _reference_daily(role, report, sources, width, days):
    arrays = {}
    for field in ("day_start_us", "model_sse", "valid_count"):
        source = sources[role + "." + field]
        path = Path(source["path"])
        if path.stat().st_size > source["max_bytes"]:
            raise ValueError("oversized saved daily input: " + role)
        values = np.load(path, allow_pickle=False)
        shape = (365,) if field == "day_start_us" else (365, width)
        dtype = "float64" if field == "model_sse" else "int64"
        if (report["artifacts"][path.name] != dict(shape=list(shape), dtype=dtype)
                or values.shape != shape or values.dtype != np.dtype(dtype)
                or (field == "day_start_us" and not np.array_equal(values, days))):
            raise ValueError("saved daily artifact or GMT calendar differs: " + role)
        arrays[field] = values
    return arrays


def bind_inputs(case, spec, loaded, modules, files):
    placement = modules["placement"]
    sources = source_inputs(case, spec, files)

    def read(key):
        item = sources[key]
        return placement.read_json(item["path"], item["max_bytes"])

    reports = {role: read(role + ".complete") for role in ROLES}
    _bind_sources(case, spec, reports)
    orders = placement.bind_orders(case, reports["placement"], read("placement.placement_orders"), loaded.binding)
    direct, pairs = modules["pairing"].pair_pilot(
        spec, case, loaded.binding, orders, read("priority_plan.owner_plan"), read("primary_fault.columns"),
        reports["normal_primary"]["ledger_rows"], read("normal_controls.ledger"), read("normal_controls.columns"),
        modules["fault"].persistent_fault_design)
    references = {r: _reference_daily(r, reports[r], sources, width, placement.DAY_START_US)
                  for r, width in _widths(case, spec).items()}
    return direct, pairs, references


def _paired_inputs(cfg, pairs, references, loaded):
    raw = loaded.raw_mask
    counts = np.column_stack([mask.reshape(365, -1).sum(axis=1, dtype=np.int64)
                              for mask in (raw, raw[:, loaded.binding.sentinel_rows])])
    if (counts.sum(axis=0).tolist() != cfg["valid_counts"]
            or len(pairs) * len(VIEWS) != cfg["nominal_new_view_columns"]
            or len({p["control_key"] for p in pairs}) != len(pairs)):
        raise ValueError("raw counts or nominal coordinates differ")
    # Only referenced columns are part of these pilots, not other methods or budgets.
    for pair in pairs:
        for role, key in zip(REFS, ("primary_normal", "control_normal", "primary_fault")):
            source = references[role]
            for j, view in enumerate(VIEWS):
                col = pair[key][view]
                if (type(col) is not int or not 0 <= col < source["model_sse"].shape[1]
                        or not np.array_equal(source["valid_count"][:, col], counts[:, j])):
                    raise ValueError("paired daily truth counts differ: " + role)
                loss = source["model_sse"][:, col]
                if not np.isfinite(loss).all() or np.any(loss < 0) or np.any(loss[counts[:, j] == 0] != 0):
                    raise ValueError("invalid saved daily SSE: " + role)
    return counts


def evaluate(cfg, direct, pairs, references, loaded, *, fault, placement, kernel, scoring, truth_loader):
    """Use original input availability minus outages, but score all raw-valid targets."""
    counts = _paired_inputs(cfg, pairs, references, loaded)
    if (len({row["owner_key"] for row in direct}) != len(direct)
            or {p["control_fault_owner"] for p in pairs} != {row["owner_key"] for row in direct}):
        raise ValueError("missing or repeated direct computation")
    columns, records, index = [], [], {}
    arrays = {name: np.empty((365, len(direct) * 2), dtype=np.int64 if name == "valid_count" else np.float64)
              for name in ("model_sse", "matched_reference_sse", "valid_count")}
    truth = None
    for row in direct:
        selected, failed = row["selected_rows"], set(row["failed_rows"])
        if (len(selected) != cfg["budget"] or not failed.issubset(selected)
                or row["survivors"] != [i for i in selected if i not in failed]):
            raise ValueError("failed station cannot be a retained observation")
        available = fault.persistent_input_availability(loaded.raw_mask, row["failed_rows"])
        pred, diagnostics = placement.predict_selected(loaded.binding, selected, loaded.model_input_z, available, kernel)
        if (not 0 <= diagnostics["maximum_normalized_backward_error"] <= 1e-10
                or not 0 <= diagnostics["maximum_conservative_forward_error_bound"] <= 1e-4):
            raise ValueError("sample-LMMSE numerical limit exceeded")
        if truth is None:
            truth = truth_loader()
        daily, totals = placement.daily_statistics(
            truth, pred, loaded.raw_mask, loaded.binding.training_center_transformed,
            row["survivors"], loaded.binding.sentinel_rows, loaded.timestamps_us, scoring)
        del pred, available
        if (not np.array_equal(daily["valid_count"], counts)
                or any(not np.isfinite(daily[name]).all() for name in ("model_sse", "matched_reference_sse"))):
            raise ValueError("new control changed the daily targets or gave nonfinite losses")
        start = len(columns)
        for name in arrays:
            arrays[name][:, start:start + 2] = daily[name]
        index[row["owner_key"]] = start
        for view in VIEWS:
            columns.append(dict(column=len(columns), owner_key=row["owner_key"], view=view))
        records.append(dict(row, daily_columns=[start, start + 1], diagnostics=diagnostics, totals=totals))

    # A nominal contrast can alias a computed outage. Never drop its normal arm.
    contrasts = []
    for name in ("position_delta_sse", "degradation_delta_sse"):
        arrays[name] = np.empty((365, len(pairs) * 2), dtype=np.float64)
    for pair in pairs:
        for j, view in enumerate(VIEWS):
            col = index[pair["control_fault_owner"]] + j
            cf = arrays["model_sse"][:, col]
            mf = references["primary_fault"]["model_sse"][:, pair["primary_fault"][view]]
            c0 = references["normal_controls"]["model_sse"][:, pair["control_normal"][view]]
            m0 = references["normal_primary"]["model_sse"][:, pair["primary_normal"][view]]
            position = cf - mf
            degradation = position - (c0 - m0)
            i = len(contrasts)
            arrays["position_delta_sse"][:, i] = position
            arrays["degradation_delta_sse"][:, i] = degradation
            n = cfg["valid_counts"][j]
            mse = {key: float(value.sum() / n) for key, value in (
                ("control_fault", cf), ("primary_fault", mf), ("control_normal", c0), ("primary_normal", m0))}
            rmse = {key: value**0.5 for key, value in mse.items()}
            contrasts.append(dict(column=i, control_key=pair["control_key"], view=view,
                control_fault_column=col, valid_count=n, mse=mse, rmse=rmse,
                control_fault_increment=mse["control_fault"] - mse["control_normal"],
                primary_fault_increment=mse["primary_fault"] - mse["primary_normal"],
                control_rmse_increment=rmse["control_fault"] - rmse["control_normal"],
                primary_rmse_increment=rmse["primary_fault"] - rmse["primary_normal"],
                position_gain=float(position.sum() / n), degradation_difference=float(degradation.sum() / n)))
    arrays["day_start_us"] = placement.DAY_START_US
    return arrays, {"owner_records": records, "columns": columns, "pairs": pairs, "contrasts": contrasts}


def _write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)


def publish(directory, arrays, records):
    artifacts = {}
    for key, array in arrays.items():
        path = directory / (key + ".npy")
        with path.open("xb") as stream:
            np.save(stream, array, allow_pickle=False)
        artifacts[path.name] = dict(shape=list(array.shape), dtype=str(array.dtype))
    for key, value in records.items():
        _write_json(directory / (key + ".json"), value)
    return artifacts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    case = args.case
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", case=case)))
        return 0
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    node = socket.gethostname().split(".", 1)[0]
    if (not re.fullmatch(r"node00[1-6]", node) or not re.fullmatch(r"t\d+", task)
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(), os.getgid()) != (1004, 1008)
            or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or sys.version.split()[0] != "3.10.14"
            or any(os.getenv(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("original Scheduleurm node and single-thread runtime required")
    import resource
    started = time.monotonic()
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import scipy
    if (np.__version__, scipy.__version__) != ("2.1.3", "1.13.1"):
        raise RuntimeError("numerical runtime differs")
    spec = json.loads(Path(SNAPSHOT / (NAME + ".json")).read_text(encoding="utf-8"))
    validate_spec(spec)
    cfg = spec["cases"][case]
    directory = Path(OUTPUT / case)
    directory.mkdir(parents=True, exist_ok=False)
    modules = {role: _module(path) for role, path in source_modules().items()}
    placement = modules["placement"]
    core = placement.modules(production=True)
    files = core["files"]
    loaded = files.load_case(case)
    direct, pairs, references = bind_inputs(case, spec, loaded, modules, files)

    def truth_loader():
        return files._array(loaded.sources, "raw_truth", loaded.raw_truth_record,
                            "validation_pm25.npy", (8760, cfg["N"]), "float64")

    arrays, records = evaluate(cfg, direct, pairs, references, loaded, fault=modules["fault"],
                              placement=placement, kernel=core["kernel"], scoring=core["scoring"],
                              truth_loader=truth_loader)
    artifacts = publish(directory, arrays, records)
    usage = resource.getrusage(resource.RUSAGE_SELF)
    report = dict(schema=NAME, state=STATE, scheduler_task_id=task, node=node, uid=1004, gid=1008, case=case,
        original_budget=cfg["budget"], output=directory.as_posix(), method=spec["method"],
        source_tasks={role: ref["task"] for role, ref in _references(case, spec).items()},
        priorities=spec["priorities"], nominal_percent=spec["nominal_percent"], failed_counts=cfg["failed_counts"],
        realized_fractions=[count / cfg["budget"] for count in cfg["failed_counts"]], controls=cfg["controls"],
        views=list(VIEWS), valid_counts=cfg["valid_counts"], calendar_days=365,
        computed_owner_coordinates=len(direct), nominal_conditions=len(pairs), aliases=len(pairs) - len(direct),
        daily_columns=len(records["columns"]), paired_columns=len(records["contrasts"]),
        artifacts=artifacts, json_outputs=[key + ".json" for key in records],
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__),
        worker_peak_rss_KiB=usage.ru_maxrss, cpu_seconds=usage.ru_utime + usage.ru_stime,
        input_blocks=usage.ru_inblock, output_blocks=usage.ru_oublock, elapsed_seconds=time.monotonic() - started,
        future_read=False, inference_or_selection=False, scientific_acceptance=False)
    _write_json(directory / "complete.json", report)
    print(json.dumps(report, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
