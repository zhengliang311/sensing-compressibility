"""First adopted EPA persistent-input-failure pilot; original fits stay fixed.

Only the original L1/63 placement, random priority 00 and training leverage are
released here. Truth remains complete; only surviving retained observations
enter the same-information substitution. No zero-fault prediction is rerun.
"""
from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

import numpy as np

NAME = "stage2_epa_persistent_fault_pilot_20261125_r1"
HELPER = "stage2_epa_persistent_fault_inputs_20261125_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT = ROOT / "code_snapshots" / NAME
OUTPUT = ROOT / "data" / NAME
RESULT = OUTPUT / "L1__full_training/k0063"
SERVICE_SNAPSHOT = ROOT / "code_snapshots/stage2_epa_88101_validation_service_20261109_r1"
DAILY_NAME = "stage2_epa_matched_placement_scoring_20261115_r1"
DAILY_SOURCE = ROOT / "code_snapshots" / DAILY_NAME / (DAILY_NAME + ".py")
NORMAL_NAME = "stage2_epa_88101_validation_daily_statistics_20261110_r2"
NORMAL = ROOT / "data" / NORMAL_NAME / "two_cases"
CALIBRATION_NAME = "stage2_epa_88101_train_only_tikhonov_calibration_20261108_r1"
CALIBRATION = ROOT / "data" / CALIBRATION_NAME / "L1__full_training/complete.json"
CASE, BUDGET, CASE_CODE = "L1__full_training", 63, 601
METHODS = ("sample_lmmse", "tikhonov")
VIEWS = ("all_network", "fixed_sentinel")
PERCENTS = (5, 10, 20, 30)
NODES = tuple("node%03d" % i for i in range(1, 7))
MEMORY_BYTES = 4 * 1024**3
STATE = "PERSISTENT_FAULT_PILOT_PUBLISHED_NOT_ACCEPTED_OR_INFERRED"
MODULE_NAMES = dict(files="stage2_epa_88101_service_file_binding_20261109_r1",
    service="stage2_epa_88101_retained_prediction_service_20261108_r1",
    scoring="stage2_epa_guideline_scoring_20261109_r1")


def definition():
    return dict(schema=NAME, adoption="logs/stage2_epa_service_fault_protocol_adoption_20261125_r1.json",
        case=CASE, original_budget=BUDGET, N=76, K_op=63, fixed_sentinels=13,
        methods=list(METHODS), families=["uniform_random_fixed_count", "highest_training_leverage"],
        random_replicate=0, random_seed_sequence=[20261125, CASE_CODE, 0],
        random_generator="PCG64; permutation of candidates sorted by original physical ID",
        nominal_positive_percents=list(PERCENTS), failed_counts=[4, 7, 13, 19],
        failure_duration="same stations unavailable for all8760 validation2022 hours",
        views=list(VIEWS), coordinates=16, daily_columns=32, calendar_days=365,
        validation_GMT=["2022-01-01T00:00:00", "2023-01-01T00:00:00"],
        original_tikhonov_lambda=0.0001, calibration_task="t30696",
        calibration_complete=CALIBRATION.as_posix(), normal_daily_task="t30919",
        normal_daily_source=NORMAL.as_posix(), normal_prediction_recomputed=False,
        root=ROOT.as_posix(), python=PYTHON.as_posix(), snapshot=SNAPSHOT.as_posix(), output=RESULT.as_posix(),
        accepted_service_snapshot=SERVICE_SNAPSHOT.as_posix(), accepted_daily_source=DAILY_SOURCE.as_posix(),
        installed_helper=(SNAPSHOT / (HELPER + ".py")).as_posix(),
        execution=dict(allowed_nodes=list(NODES), cpu_cores=1, ram_mib=4096, blas_threads=1,
            virtual_limit_bytes=MEMORY_BYTES, timeout_seconds=14400, max_auto_retry=0, result_sync=False),
        output_policy="server_only_daily_statistics_and_point_scores; no_prediction_archive; complete_max32768B",
        remaining_blocks_released=False, retraining=False, future_read=False,
        business_certification=False, inference_or_count_selection=False)


def _import_file(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def modules(*, production=False):
    if production:
        sys.path.insert(0, SERVICE_SNAPSHOT.as_posix())
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    result = {role: importlib.import_module("scripts.revision." + name) for role, name in MODULE_NAMES.items()}
    if production:
        for role, module in result.items():
            expected = Path((SERVICE_SNAPSHOT / "scripts/revision" / (MODULE_NAMES[role] + ".py")).as_posix())
            if Path(module.__file__).resolve() != expected.resolve():
                raise RuntimeError("accepted EPA source differs: " + role)
        result["daily"] = _import_file(DAILY_NAME, DAILY_SOURCE)
        result["fault"] = _import_file(HELPER, SNAPSHOT / (HELPER + ".py"))
    else:
        result["daily"] = importlib.import_module("scripts.revision." + DAILY_NAME)
        result["fault"] = importlib.import_module("scripts.revision." + HELPER)
    return result


def source_inputs():
    """Exact original inputs plus small original calibration/normal statistics."""
    sources = modules()["files"].source_inputs(CASE)
    sources["accepted_daily_source"] = dict(path=DAILY_SOURCE.as_posix(), max_bytes=131072, read_phase="software")
    sources["calibration_complete"] = dict(path=CALIBRATION.as_posix(), max_bytes=32768, read_phase="metadata")
    sources["normal_complete"] = dict(path=(NORMAL / "complete.json").as_posix(), max_bytes=32768, read_phase="metadata")
    for key in ("model_sse", "matched_reference_sse", "valid_count", "day_start_us"):
        sources["normal_" + key] = dict(path=(NORMAL / (key + ".npy")).as_posix(), max_bytes=300000,
            read_phase="accepted_normal_daily_statistics_only")
    return sources


def read_json(path, limit=32768):
    with Path(path).open("rb") as stream:
        body = stream.read(limit + 1)
    if not 0 < len(body) <= limit:
        raise ValueError("small original JSON exceeds its bound")
    return json.loads(body)


def bind_reference_metadata(calibration, normal, service):
    if (calibration.get("schema"), calibration.get("state"), calibration.get("scheduler_task_id"),
            calibration.get("case"), calibration.get("validation_2022_or_future_read")) != (
            CALIBRATION_NAME, "TRAIN_ONLY_TIKHONOV_LAMBDA_CALIBRATION_PUBLISHED_NOT_SERVICE_ACCEPTANCE",
            "t30696", CASE, False):
        raise ValueError("original training-only lambda calibration differs")
    values = [r["selected_lambda"] for r in calibration["selected_lambda_by_budget"] if r["budget"] == BUDGET]
    if values != [0.0001] or service.SELECTED_LAMBDAS[CASE][BUDGET] != values[0]:
        raise ValueError("original nominal-budget lambda differs")
    if (normal.get("schema"), normal.get("state"), normal.get("scheduler_task_id"), normal.get("future_read")) != (
            NORMAL_NAME, "DAILY_VALIDATION_SUFFICIENT_STATISTICS_PUBLISHED_NOT_INFERENCE", "t30919", False):
        raise ValueError("accepted normal daily identity differs")
    columns = {}
    for method in METHODS:
        for view in VIEWS:
            rows = [r for r in normal["ledger_rows"] if r[:4] == [CASE, method, BUDGET, view]]
            if len(rows) != 1 or rows[0][4] != "available" or type(rows[0][5]) is not int:
                raise ValueError("original normal coordinate is missing or ambiguous")
            columns[(method, view)] = rows[0][5]
    if len(set(columns.values())) != 4:
        raise ValueError("normal daily source columns are duplicated")
    return columns


def fault_manifest(binding, fault):
    ids = binding.physical_ids
    selected = binding.complete_ranking[:BUDGET]
    if (binding.case != CASE or len(ids) != 76 or binding.K_op != BUDGET
            or len(binding.sentinel_rows) != 13 or len(np.unique(ids)) != 76
            or binding.stage1_low_frequency_basis.shape != (76, 63)):
        raise ValueError("original L1 placement/basis/partition differs")
    canonical = selected[np.argsort(ids[selected], kind="stable")]
    rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence([20261125, CASE_CODE, 0])))
    leverage = np.sum(binding.stage1_low_frequency_basis**2, axis=1)
    if not np.isfinite(leverage).all():
        raise ValueError("nonfinite original training leverage")
    priorities = {"uniform_random_fixed_count": rng.permutation(canonical),
        "highest_training_leverage": selected[np.lexsort((ids[selected], -leverage[selected]))]}
    scenarios = []
    for family, priority in priorities.items():
        for percent in PERCENTS:
            design = fault.persistent_fault_design(selected, priority, percent)
            failed, survivors = design["failed_rows"], design["surviving_retained_rows"]
            scenarios.append(dict(scenario_id=family + "/p%d" % percent, family=family,
                random_replicate=0 if family == "uniform_random_fixed_count" else None,
                nominal_percent=percent, failed_count=design["failed_count"], realized_fraction=design["realized_fraction"],
                failed_rows=failed.tolist(), failed_physical_ids=ids[failed].tolist(),
                surviving_retained_rows=survivors.tolist()))
    return dict(schema=NAME, case=CASE, original_budget=BUDGET, original_physical_ids=ids.tolist(),
        retained_rows=selected.tolist(), fixed_sentinel_rows=binding.sentinel_rows.tolist(),
        random_seed_sequence=[20261125, CASE_CODE, 0],
        priorities={name: dict(rows=rows.tolist(), physical_ids=ids[rows].tolist()) for name, rows in priorities.items()},
        scenarios=scenarios, validation_errors_used_to_choose_failures=False, future_read=False)


def score_fault(loaded, prediction, truth, survivors, math):
    """Keep original truth availability; surviving rows alone get substitution."""
    binding, raw_mask = loaded.binding, loaded.raw_mask
    arrays, totals = math["daily"].daily_statistics(truth, prediction, raw_mask,
        binding.training_center_transformed, survivors, binding.sentinel_rows, loaded.timestamps_us, math["scoring"])
    model, reference = math["scoring"].matched_information_arrays(truth, prediction, raw_mask,
        binding.training_center_transformed, np.asarray(survivors, dtype=np.int64))
    views = dict(all_network=np.arange(len(binding.physical_ids)), fixed_sentinel=binding.sentinel_rows)
    for view, nodes in views.items():
        residual = (model[:, nodes] - truth[:, nodes])[raw_mask[:, nodes]]
        n = totals[view]["valid_count"]
        totals[view].update(rmse_original=float(np.sqrt(totals[view]["model_sse"] / n)),
            mae_original=float(np.abs(residual).sum() / n), prediction_coverage=1.,
            matched_gain_MSE=float((totals[view]["matched_reference_sse"] - totals[view]["model_sse"]) / n))
    site_counts = raw_mask.sum(axis=0, dtype=np.int64)
    errors = np.where(raw_mask, model - truth, 0.)
    per_site_sse = np.sum(errors**2, axis=0)
    site_mse = np.divide(per_site_sse, site_counts, out=np.full(len(site_counts), np.nan), where=site_counts > 0)
    for view, nodes in views.items():
        finite = site_mse[nodes][site_counts[nodes] > 0]
        n_worst = (len(finite) + 9) // 10
        totals[view]["worst_decile_site_MSE"] = float(np.sort(finite)[-n_worst:].mean()) if n_worst else None
        totals[view]["worst_decile_site_count"] = n_worst
    secondary = math["scoring"].daily_reference_score(truth, model, reference, raw_mask, binding.physical_ids, views)
    sites = dict(physical_ids=binding.physical_ids.tolist(), valid_count=site_counts.tolist(),
        model_sse=per_site_sse.tolist(), model_sae=np.abs(errors).sum(axis=0).tolist())
    return arrays, totals, dict(hourly_sites=sites, daily_guideline_reference=secondary)


def evaluate(loaded, manifest, math, truth_loader, normal_arrays, normal_columns):
    """One in-memory pilot; file I/O and actual admission stay in run/main."""
    columns, records, values, site_scores, owners = [], [], [], {}, {}
    truth = None
    for scenario in manifest["scenarios"]:
        available = math["fault"].persistent_input_availability(loaded.raw_mask, scenario["failed_rows"])
        retained = math["service"].retain_inputs(loaded.binding, sensor_budget=BUDGET,
            model_input_z=loaded.model_input_z, raw_mask=available,
            physical_ids=loaded.physical_ids, timestamps_us=loaded.timestamps_us)
        for method in METHODS:
            key = scenario["scenario_id"] + "/" + method
            identity = (method, tuple(sorted(scenario["failed_rows"])))
            if identity in owners:
                owner, arrays, totals, diagnostics = owners[identity]
                status = "exact_failed_set_alias"
            else:
                pred = math["service"].predict_retained(loaded.binding, retained, method=method)
                if not np.array_equal(pred.selected_observation_mask, available[:, loaded.binding.complete_ranking[:BUDGET]]):
                    raise ValueError("fault prediction did not use exact failed-input availability")
                if truth is None:
                    truth = truth_loader()  # Never given to either predictor.
                arrays, totals, sites = score_fault(loaded, pred.prediction_original, truth,
                    scenario["surviving_retained_rows"], math)
                diagnostics = {name: value for name, value in pred.diagnostics.items() if name != "blocks"}
                if "blocks" in pred.diagnostics:
                    diagnostics["block_count"] = len(pred.diagnostics["blocks"])
                sites["numerical_diagnostics"] = pred.diagnostics
                owner, status = key, "computed"
                owners[identity] = (owner, arrays, totals, diagnostics)
                site_scores[key] = sites
            first = len(columns)
            for j, view in enumerate(VIEWS):
                normal_col = normal_columns[(method, view)]
                if not np.array_equal(arrays["valid_count"][:, j], normal_arrays["valid_count"][:, normal_col]):
                    raise ValueError("fault scoring changed an original daily valid-truth count")
                columns.append(dict(column=len(columns), case=CASE, original_budget=BUDGET,
                    scenario=scenario["scenario_id"], method=method, view=view, owner_key=owner,
                    normal_daily_column=normal_col, failed_count=scenario["failed_count"]))
                values.append({name: array[:, j] for name, array in arrays.items()})
            records.append(dict(coordinate_key=key, status=status, owner_key=owner, method=method,
                scenario=scenario["scenario_id"], failed_count=scenario["failed_count"], daily_columns=[first, first+1],
                totals=totals, diagnostics=diagnostics))
    if len(records) != 16 or len(columns) != 32 or len({r["coordinate_key"] for r in records}) != 16:
        raise ValueError("pilot coordinates differ from the adopted16")
    arrays = {name: np.column_stack([v[name] for v in values]) for name in ("model_sse", "matched_reference_sse", "valid_count")}
    arrays["fault_minus_normal_sse"] = arrays["model_sse"] - np.column_stack([
        normal_arrays["model_sse"][:, c["normal_daily_column"]] for c in columns])
    arrays["day_start_us"] = normal_arrays["day_start_us"].copy()
    return arrays, columns, records, site_scores


def _write_json(path, value, *, limit=None):
    body = (json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()
    if limit and len(body) > limit:
        raise ValueError("pilot small result exceeds its bound")
    with Path(path).open("xb") as stream:
        stream.write(body)


def run(*, task, node, math, runtime):
    import resource
    started = time.monotonic()
    directory = Path(RESULT.as_posix())
    directory.mkdir(parents=True, exist_ok=False)
    normal = read_json(NORMAL / "complete.json")
    normal_columns = bind_reference_metadata(read_json(CALIBRATION), normal, math["service"])
    normal_arrays = {}
    for name in ("model_sse", "matched_reference_sse", "valid_count", "day_start_us"):
        path = Path((NORMAL / (name + ".npy")).as_posix())
        if path.stat().st_size > 300000:
            raise ValueError("accepted normal daily array exceeds expected small size")
        array = np.load(path, mmap_mode="r", allow_pickle=False)
        expected = normal["artifacts"][path.name]
        if list(array.shape) != expected["shape"] or str(array.dtype) != expected["dtype"]:
            raise ValueError("original normal daily artifact differs")
        normal_arrays[name] = array
    if (normal_arrays["model_sse"].shape != (365, 88)
            or not np.array_equal(normal_arrays["day_start_us"], math["daily"].DAY_START_US)):
        raise ValueError("original normal daily calendar or dimensions differ")
    loaded = math["files"].load_case(CASE)
    manifest = fault_manifest(loaded.binding, math["fault"])
    _write_json(directory / "fault_manifest.json", manifest, limit=32768)
    def truth_loader():
        return math["files"]._array(loaded.sources, "raw_truth", loaded.raw_truth_record,
            "validation_pm25.npy", (8760, 76), "float64")
    arrays, columns, records, sites = evaluate(loaded, manifest, math, truth_loader, normal_arrays, normal_columns)
    artifacts = {}
    for name, value in arrays.items():
        path = directory / (name + ".npy")
        with path.open("xb") as stream:
            np.save(stream, value, allow_pickle=False)
        artifacts[path.name] = dict(shape=list(value.shape), dtype=str(value.dtype))
    _write_json(directory / "columns.json", columns, limit=32768)
    _write_json(directory / "point_scores.json", sites)
    report = dict(schema=NAME, state=STATE,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, case=CASE, original_budget=BUDGET,
        coordinates=16, daily_columns=32, scenarios=8, fixed_sentinel_count=13, artifacts=artifacts,
        records=records, runtime=runtime, elapsed_seconds=time.monotonic()-started,
        worker_peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        original_calibration_task="t30696", normal_daily_task="t30919", normal_prediction_recomputed=False,
        truth_counts_exactly_equal_to_original_daily=True, training_or_lambda_refit=False,
        remaining_blocks_released=False, formal_inference_or_selection=False, future_read=False)
    _write_json(directory / "complete.json", report, limit=32768)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    if not parser.parse_args(argv).write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", binding=definition())))
        return 0
    import resource
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or not re.fullmatch(r"t\d+", task)
            or Path.cwd() != Path(ROOT.as_posix()) or Path(sys.executable).resolve() != Path(PYTHON.as_posix()).resolve()
            or Path(__file__).resolve() != Path((SNAPSHOT / (NAME + ".py")).as_posix()).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed EPA node/account/task/source/runtime differs")
    if read_json(SNAPSHOT / (NAME + ".json")) != definition():
        raise RuntimeError("installed pilot work order differs")
    _, hard = resource.getrlimit(resource.RLIMIT_AS)
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, hard))
    math = modules(production=True)
    import scipy
    if (sys.version.split()[0], np.__version__, scipy.__version__) != ("3.10.14", "2.1.3", "1.13.1"):
        raise RuntimeError("accepted EPA numerical runtime differs")
    runtime = dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__,
        virtual_limit_bytes=MEMORY_BYTES, imported_sources={name: module.__file__ for name, module in math.items()})
    report = run(task=task, node=node, math=math, runtime=runtime)
    print(json.dumps(dict(state=report["state"], complete=(RESULT / "complete.json").as_posix())), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
