"""Fixed EPA 2022 validation curves, with server-retained predictions and scores."""
from __future__ import annotations

import argparse
import importlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage2_epa_88101_validation_service_20261109_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
NODES = tuple("node%03d" % i for i in range(1, 7))
CASES = ("L1__full_training", "L2__full_training")
METHODS = ("sample_lmmse", "tikhonov", "strict_bandlimited")
SHARDS = ("low6", "high5")
MEMORY_BYTES = 4 * 1024**3
STATE = "FIXED_2022_VALIDATION_SERVICE_SHARD_PUBLISHED_NOT_SELECTION"
MODULE_NAMES = dict(file_binding="stage2_epa_88101_service_file_binding_20261109_r1",
    service="stage2_epa_88101_retained_prediction_service_20261108_r1",
    scoring="stage2_epa_guideline_scoring_20261109_r1")
VIEWS = ("all_network", "fixed_sentinel", "dynamic_unretained")


def _modules():
    return {role: importlib.import_module("scripts.revision." + name)
        for role, name in MODULE_NAMES.items()}


def load_math():
    """Check the actual three new module locations, without opening input data."""
    modules = _modules()
    paths = {role: str(Path(module.__file__).resolve()) for role, module in modules.items()}
    for role, name in MODULE_NAMES.items():
        expected = Path((SNAPSHOT / "scripts/revision" / (name + ".py")).as_posix()).resolve()
        if Path(paths[role]) != expected:
            raise RuntimeError("new EPA module was not imported from the unique snapshot: " + role)
    return paths


def source_inputs(case):
    return _modules()["file_binding"].source_inputs(case)


def specification(case, method, shard):
    if case not in CASES or method not in METHODS or shard not in SHARDS:
        raise ValueError("only the fixed EPA case/method/budget-group coordinates exist")
    service = _modules()["service"]
    budgets, _ = service.budget_design(case)
    group = budgets[:6] if shard == "low6" else budgets[6:]
    own = OUTPUT / case / method / shard
    return dict(case=case, method=method, shard=shard, N=service.identity.CASES[case]["N"],
        K_op=service.identity.CASES[case]["K"], budgets=group,
        output=own.as_posix(), complete=(own / "complete.json").as_posix())


def binding_definition():
    service = _modules()["service"]
    cases = {}
    for case in CASES:
        budgets, requests = service.budget_design(case)
        cases[case] = dict(N=service.identity.CASES[case]["N"], K_op=service.identity.CASES[case]["K"],
            budgets=budgets, original_requests=requests,
            selected_lambda_by_budget={str(k): v for k, v in service.SELECTED_LAMBDAS[case].items()},
            calibration_acceptance=service.CALIBRATION_ACCEPTANCES[case])
    return dict(schema=NAME, cases=cases, methods=list(METHODS),
        shards=dict(low6="first6_of11_feasible_integer_budgets", high5="last5_of11_feasible_integer_budgets"),
        root=ROOT.as_posix(), python=PYTHON.as_posix(), snapshot=SNAPSHOT.as_posix(), output=OUTPUT.as_posix(),
        validation_GMT=["2022-01-01T00:00:00", "2023-01-01T00:00:00"], validation_rows=8760,
        scoring_definition=MODULE_NAMES["scoring"],
        adopted_definition="docs/sensing_compressibility_research_plan_20260828.md#42",
        execution=dict(cpu_cores=1, ram_mib=4096, virtual_limit_bytes=MEMORY_BYTES,
            timeout_seconds=172800, blas_threads=1, allowed_nodes=list(NODES),
            max_auto_retry=0, result_sync=False),
        prediction_semantics="decoder_output_before_retained_observed_truth_substitution",
        scoring_semantics="model_and_frozen_mean_share_retained_raw_observations; raw_valid_truth_only",
        daily_role="secondary_EPA_informed_point_reference_not_selection",
        output_policy="prediction_and_full_site_scores_server_only; complete_json_max32768B",
        formal_inference_or_count_selection=False, future_read=False, retraining=False)


def compact_score(score):
    """Only necessary view scalars; full per-site/metric evidence stays in score.json."""
    numerical = score["numerical_diagnostics"]
    summary = dict(status=score["status"], numerical_diagnostics={key: numerical[key] for key in (
        "status", "unavailable_reasons", "hours_below_K_op", "maximum_normalized_backward_error",
        "maximum_conservative_forward_error_bound", "maximum_solve_backward_error", "lambda") if key in numerical},
        hourly=None, daily=None)
    if score["scores"] is None:
        return summary
    hourly, daily = {}, {}
    for view in VIEWS:
        current = score["scores"][view]
        matched = current["matched_information"]
        hourly[view] = dict(target_observation_count=current["target_observation_count"],
            requested_target_count=current["requested_target_count"],
            zero_observation_node_count=current["zero_observation_node_count"],
            sum_squared_error=current["sum_squared_error"], sum_absolute_error=current["sum_absolute_error"],
            matched_reference_sum_squared_error=matched["matched_reference_sum_squared_error"],
            matched_information_skill=matched["skill"], skill_undefined_reason=matched["skill_undefined_reason"])
        d = score["daily_epa_reference"]["views"][view]
        daily[view] = {key: d[key] for key in ("site_count", "zero_observation_site_count",
            "zero_eligible_day_site_count", "valid_hour_count", "eligible_site_day_count", "pooled_site_day")}
        daily[view]["reference_counts"] = {key: d["reference_counts"][key]
            for key in ("rmse_or_nrmse", "regression_R2")}
    return dict(summary, hourly=hourly, daily=daily)


def _json_bytes(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def _write_json(path, value, *, small=False):
    body = _json_bytes(value)
    if small and len(body) > 32768:
        raise RuntimeError("EPA complete exceeds the fixed small-result32768B limit")
    with path.open("xb") as stream:
        stream.write(body)


def run_shard(case, method, shard, *, task, node, runtime):
    """One exclusive shard; numerical arrays never leave the compute filesystem."""
    modules = _modules()
    files, service = modules["file_binding"], modules["service"]
    np = service.np
    spec = specification(case, method, shard)
    directory = Path(spec["output"])
    directory.mkdir(parents=True, exist_ok=False)
    loaded = files.load_case(case)
    _, requests = service.budget_design(case)
    results = []
    for k in spec["budgets"]:
        own = directory / ("k%04d" % k)
        own.mkdir()
        retained = service.retain_inputs(loaded.binding, sensor_budget=k,
            model_input_z=loaded.model_input_z, raw_mask=loaded.raw_mask,
            physical_ids=loaded.physical_ids, timestamps_us=loaded.timestamps_us)
        prediction = service.predict_retained(loaded.binding, retained, method=method)
        prediction_file = None
        if prediction.prediction_original is not None:
            prediction_file = (own / "prediction_original.npy").as_posix()
            with Path(prediction_file).open("xb") as stream:
                np.save(stream, prediction.prediction_original, allow_pickle=False)
        # The prediction has returned and its original values are persisted before
        # raw truth is first opened. Retained truth substitution belongs to scoring.
        truth = files._array(loaded.sources, "raw_truth", loaded.raw_truth_record,
            "validation_pm25.npy", (8760, len(loaded.physical_ids)), "float64")
        score = service.score_complete_validation(loaded.binding, prediction,
            raw_truth_pm25=truth, raw_mask=loaded.raw_mask, physical_ids=loaded.physical_ids,
            timestamps_us=loaded.timestamps_us)
        score_path = own / "score.json"
        _write_json(score_path, score)
        results.append(dict(budget=k, selected_lambda=service.SELECTED_LAMBDAS[case][k] if method == "tikhonov" else None,
            prediction_available=prediction_file is not None, prediction_path=prediction_file,
            prediction_shape=[8760, spec["N"]] if prediction_file else None,
            prediction_dtype="float64" if prediction_file else None,
            score_path=score_path.as_posix(), **compact_score(score)))
        print(json.dumps(dict(state="FIXED_VALIDATION_COORDINATE_PUBLISHED", case=case,
            method=method, shard=shard, budget=k, prediction_available=prediction_file is not None)), flush=True)
        del prediction, truth, retained, score
    report = dict(schema=NAME, state=STATE, scheduler_task_id=task, node=node,
        uid=os.getuid(), gid=os.getgid(),
        case=case, method=method, shard=shard, expected_budgets=spec["budgets"],
        original_requests=requests, results=results, runtime=runtime,
        scoring_definition=MODULE_NAMES["scoring"], output=spec["output"],
        validation_GMT=["2022-01-01T00:00:00", "2023-01-01T00:00:00"], validation_rows=8760,
        prediction_semantics="decoder_output_before_retained_observed_truth_substitution",
        all_network_scoring_uses_matched_retained_observations=True,
        full_site_scores_and_predictions_retained_server_side=True,
        formal_inference_or_count_selection=False, future_read=False, retraining=False)
    validate_shard_report(report)
    _write_json(directory / "complete.json", report, small=True)
    return report


def validate_shard_report(report):
    """Validate only this new scientific coordinate set and publication paths."""
    spec = specification(report["case"], report["method"], report["shard"])
    service = _modules()["service"]
    _, requests = service.budget_design(spec["case"])
    if (report.get("schema") != NAME or report.get("state") != STATE
            or report.get("expected_budgets") != spec["budgets"]
            or [r.get("budget") for r in report.get("results", [])] != spec["budgets"]
            or report.get("original_requests") != requests
            or report.get("output") != spec["output"]
            or report.get("scoring_definition") != MODULE_NAMES["scoring"]
            or report.get("validation_rows") != 8760
            or report.get("validation_GMT") != ["2022-01-01T00:00:00", "2023-01-01T00:00:00"]
            or report.get("prediction_semantics") != "decoder_output_before_retained_observed_truth_substitution"
            or report.get("all_network_scoring_uses_matched_retained_observations") is not True
            or report.get("full_site_scores_and_predictions_retained_server_side") is not True
            or any(report.get(key) is not False for key in ("formal_inference_or_count_selection", "future_read", "retraining"))):
        raise ValueError("EPA shard definition, unique budgets or original requests differ")
    for row in report["results"]:
        own = PurePosixPath(spec["output"]) / ("k%04d" % row["budget"])
        lam = service.SELECTED_LAMBDAS[spec["case"]][row["budget"]] if spec["method"] == "tikhonov" else None
        if row.get("selected_lambda") != lam or row.get("score_path") != (own / "score.json").as_posix():
            raise ValueError("EPA coordinate fixed lambda or score path differs")
        if row.get("prediction_available") is True:
            if (row.get("prediction_path") != (own / "prediction_original.npy").as_posix()
                    or row.get("prediction_shape") != [8760, spec["N"]] or row.get("prediction_dtype") != "float64"
                    or row.get("status") != "scored_no_service_acceptance"
                    or set(row.get("hourly") or {}) != set(VIEWS) or set(row.get("daily") or {}) != set(VIEWS)):
                raise ValueError("available EPA prediction and scoring publication differ")
        elif (row.get("prediction_available") is not False or spec["method"] != "strict_bandlimited"
                or row.get("status") != "unavailable"
                or any(row.get(key) is not None for key in ("prediction_path", "prediction_shape", "prediction_dtype", "hourly", "daily"))):
            raise ValueError("unavailable EPA coordinate was replaced or incompletely recorded")
    if len(_json_bytes(report)) > 32768:
        raise ValueError("EPA shard report exceeds the small-result limit")
    return report


def join_reports(reports):
    """Require all12 shards/66 coordinates, retaining methods and cases separately."""
    expected = {(c, m, s) for c in CASES for m in METHODS for s in SHARDS}
    found, tasks, coordinates = {}, set(), []
    for report in reports:
        validate_shard_report(report)
        key = (report["case"], report["method"], report["shard"])
        task = report.get("scheduler_task_id", "")
        if key in found or task in tasks or not re.fullmatch(r"t\d+", task):
            raise ValueError("EPA shard or scheduler task is duplicated/invalid")
        found[key] = report
        tasks.add(task)
    if set(found) != expected:
        raise ValueError("EPA complete curve requires the exact12 case/method/shard coordinates")
    for key in sorted(found):
        coordinates.extend(dict(case=key[0], method=key[1], shard=key[2], **row) for row in found[key]["results"])
    keys = {(r["case"], r["method"], r["budget"]) for r in coordinates}
    if len(coordinates) != 66 or len(keys) != 66:
        raise ValueError("EPA full curve does not contain66 unique method/budget coordinates")
    return dict(schema=NAME + "_joined", state="COMPLETE_FIXED_VALIDATION_CURVES_NOT_SELECTION",
        shard_count=12, coordinate_count=66, task_ids=sorted(tasks), results=coordinates,
        original_requests_by_case={c: binding_definition()["cases"][c]["original_requests"] for c in CASES},
        scoring_definition=MODULE_NAMES["scoring"], formal_inference_or_count_selection=False, future_read=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, required=True)
    parser.add_argument("--method", choices=METHODS, required=True)
    parser.add_argument("--shard", choices=SHARDS, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", binding=binding_definition())))
        return 0
    import resource
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or not re.fullmatch(r"t\d+", task)
            or Path.cwd() != Path(ROOT.as_posix()) or Path(sys.executable).resolve() != Path(PYTHON.as_posix()).resolve()
            or Path(__file__).resolve() != Path((SNAPSHOT / (NAME + ".py")).as_posix()).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed EPA compute node/account/task/source/runtime differs")
    sys.path.insert(0, SNAPSHOT.as_posix())
    modules = load_math()
    import numpy as np
    import scipy
    if (sys.version.split()[0], np.__version__, scipy.__version__) != ("3.10.14", "2.1.3", "1.13.1"):
        raise RuntimeError("accepted EPA Python/NumPy/SciPy runtime differs")
    if json.loads(Path((SNAPSHOT / (NAME + ".json")).as_posix()).read_text(encoding="utf-8")) != binding_definition():
        raise RuntimeError("installed EPA fixed work order differs")
    _, hard = resource.getrlimit(resource.RLIMIT_AS)
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, hard))
    runtime = dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__,
        imported_modules=modules, virtual_limit_bytes=MEMORY_BYTES)
    report = run_shard(args.case, args.method, args.shard, task=task, node=node, runtime=runtime)
    print(json.dumps(dict(state=report["state"], case=args.case, method=args.method, shard=args.shard,
        complete=specification(args.case, args.method, args.shard)["complete"])), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
