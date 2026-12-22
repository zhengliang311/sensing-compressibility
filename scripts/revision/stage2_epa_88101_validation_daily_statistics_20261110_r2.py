"""Daily hourly-loss sums from accepted EPA predictions; no fitting or bootstrap."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

import numpy as np

NAME = "stage2_epa_88101_validation_daily_statistics_20261110_r2"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
SERVICE_NAME = "stage2_epa_88101_validation_service_20261109_r1"
INPUT_NAME = "stage2_epa_88101_2022_fixed_cohort_inputs_20261104_r1"
BOUNDARY_NAME = "stage1b_epa_88101_boundaries_20261101_r2"
IDENTITY_NAME = "stage2_epa_88101_train_only_tikhonov_calibration_20261108_r1"
IDENTITY_PATH = ROOT / "code_snapshots" / IDENTITY_NAME / (IDENTITY_NAME + ".py")
ID_RECORD = ROOT / "data/stage2_epa_88101_baseline_sentinel_ids_20261107_r1/two_cases/complete.json"
ACCEPTANCE = "logs/stage2_epa_88101_validation_service_complete_curves_acceptance_20261109_r1.json"
DEPENDENCE_ACCEPTANCE = "logs/stage2_epa_88101_training_block_length_terminal_acceptance_20261110_r1.json"
CASES = ("L1__full_training", "L2__full_training")
CASE_FACTS = {CASES[0]: (76, 63, "t26116", 628980), CASES[1]: (312, 272, "t26120", 2561885)}
BUDGETS = {CASES[0]: [2, 4, 8, 11, 15, 23, 32, 38, 47, 53, 63],
    CASES[1]: [6, 16, 31, 47, 62, 94, 136, 156, 204, 218, 272]}
METHODS = ("sample_lmmse", "tikhonov", "strict_bandlimited")
SHARDS, VIEWS = ("low6", "high5"), ("all_network", "fixed_sentinel")
TASKS = {CASES[0]: {"sample_lmmse": ["t30797", "t30802"], "tikhonov": ["t30804", "t30806"], "strict_bandlimited": ["t30808", "t30810"]},
    CASES[1]: {"sample_lmmse": ["t30798", "t30803"], "tikhonov": ["t30805", "t30807"], "strict_bandlimited": ["t30809", "t30811"]}}
NODES = tuple("node%03d" % i for i in range(1, 7))
MEMORY_BYTES = 4 * 1024**3
CLOSURE_RTOL, CLOSURE_ATOL = 1e-12, 1e-8  # Floating summation closure, not a solver tolerance.
LEDGER_COLUMNS = ("case", "method", "budget", "view", "status", "daily_column", "source_task", "unavailable_reasons", "hours_below_K_op")


def binding_definition():
    return dict(schema=NAME, case="two_cases", cases=list(CASES), budgets=BUDGETS, methods=list(METHODS), views=list(VIEWS),
        accepted_source_tasks=TASKS, root=ROOT.as_posix(), python=PYTHON.as_posix(), snapshot=SNAPSHOT.as_posix(),
        output=(OUTPUT / "two_cases").as_posix(), identity_module=IDENTITY_PATH.as_posix(),
        accepted_curves=ACCEPTANCE, accepted_training_dependence=DEPENDENCE_ACCEPTANCE,
        validation_GMT=["2022-01-01T00:00:00", "2023-01-01T00:00:00"], validation_hours=8760, calendar_days=365,
        reserved_primary_coordinates=132, potentially_scored_coordinates=88, explicit_unavailable_coordinates=44,
        daily_statistics="sum_of_raw_valid_hourly_squared_errors_and_count_not_daily_mean_error",
        reference="saved_train_center_pm25_with_same_retained_observation_substitution_as_model",
        zero_count_days="retained_in_calendar_with_zero_SSE_and_count; never_dropped_or_imputed",
        original_totals_closure=dict(relative_tolerance=CLOSURE_RTOL, absolute_tolerance=CLOSURE_ATOL, count="exact_integer"),
        accepted_quarter_block_days=[28, 21, 21, 35], block_diagnostic_repeated=False,
        execution=dict(cpu_cores=1, ram_mib=4096, virtual_limit_bytes=MEMORY_BYTES, timeout_seconds=3600,
            blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        prediction_or_training=False, bootstrap_or_count_selection=False, future_read=False,
        output_policy="365day_arrays_server_only; complete_json_max32768B")


def load_identity():
    spec = importlib.util.spec_from_file_location("epa_daily_fixed_identity", IDENTITY_PATH.as_posix())
    module = importlib.util.module_from_spec(spec); sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_math():
    return dict(identity_module=str(Path(load_identity().__file__).resolve()))


def source_directory(case, method, shard):
    return ROOT / "data" / SERVICE_NAME / case / method / shard


def source_inputs(case):
    """Only saved scoring inputs, original small summaries and44 saved predictions."""
    n = CASE_FACTS[case][0]
    own, boundary = ROOT / "data" / INPUT_NAME / case, ROOT / "data" / (BOUNDARY_NAME + "__" + case)
    sources = dict(input_complete=dict(path=(own.parent / "complete.json").as_posix(), max_bytes=32768),
        accepted_ID_metadata=dict(path=ID_RECORD.as_posix(), max_bytes=32768),
        input_manifest=dict(path=(own / "manifest.json").as_posix(), max_bytes=32768),
        boundary_manifest=dict(path=(boundary / "manifest.json").as_posix(), max_bytes=65536),
        boundary_complete=dict(path=(boundary / "complete.json").as_posix(), max_bytes=65536))
    for role, directory, filename, size in (
            ("truth", own, "validation_pm25.npy", 8760*n*8), ("mask", own, "validation_observed.npy", 8760*n),
            ("timestamps", own, "validation_timestamps_us.npy", 8760*8), ("physical_ids", own, "node_ids.npy", n*44),
            ("boundary_ids", boundary, "node_ids.npy", n*44), ("center", boundary, "train_center_pm25.npy", n*8)):
        sources[role] = dict(path=(directory / filename).as_posix(), max_bytes=size+512)
    for method in METHODS:
        for shard in SHARDS:
            directory = source_directory(case, method, shard)
            sources[method + "." + shard + ".complete"] = dict(path=(directory / "complete.json").as_posix(), max_bytes=32768)
            if method != "strict_bandlimited":
                for k in (BUDGETS[case][:6] if shard == "low6" else BUDGETS[case][6:]):
                    sources[method + ".k" + str(k)] = dict(path=(directory / ("k%04d" % k) / "prediction_original.npy").as_posix(), max_bytes=8760*n*8+512)
    return sources


def _path(sources, role):
    item = sources[role]; path = Path(item["path"])
    if not 0 < path.stat().st_size <= item["max_bytes"]:
        raise ValueError("daily input is absent/oversized: " + role)
    return path


def _read(sources, role):
    return json.loads(_path(sources, role).read_text(encoding="utf-8"))


def read_scoring_inputs(case, identity):
    sources = source_inputs(case); n, cap, boundary_task, observed_count = CASE_FACTS[case]
    complete, manifest = _read(sources, "input_complete"), _read(sources, "input_manifest")
    own = [r for r in complete.get("cases", []) if r.get("case") == case]
    if ((complete.get("schema"), complete.get("scheduler_task_id"), complete.get("state")) !=
            (INPUT_NAME, "t28622", "FIXED_PRIMARY88101_2022_INPUTS_PUBLISHED_ONLY")
            or len(own) != 1 or manifest.get("schema") != INPUT_NAME or manifest.get("summary") != own[0]
            or (own[0].get("N"), own[0].get("K_op"), own[0].get("validation_rows"), own[0].get("raw_observed_count")) != (n, cap, 8760, observed_count)
            or manifest.get("raw_mask_is_scoring_truth") is not True):
        raise ValueError("accepted2022 scoring input binding differs")
    boundary, bcomplete = _read(sources, "boundary_manifest"), _read(sources, "boundary_complete")
    if ((boundary.get("schema"), boundary.get("source_unit")) != (BOUNDARY_NAME, "Micrograms/cubic meter (LC)")
            or (bcomplete.get("schema"), bcomplete.get("scheduler_task_id"), bcomplete.get("case"), bcomplete.get("state")) !=
                (BOUNDARY_NAME, boundary_task, case, "OWN_FIT_PRIMARY88101_BOUNDARY_PUBLISHED_ONLY")
            or bcomplete.get("summary") != boundary.get("summary")):
        raise ValueError("original-unit frozen training mean binding differs")
    arrays = {}
    for role, filename, shape, dtype, declaration in (
            ("truth", "validation_pm25.npy", (8760,n), "float64", own[0]),
            ("mask", "validation_observed.npy", (8760,n), "bool", own[0]),
            ("timestamps", "validation_timestamps_us.npy", (8760,), "int64", own[0]),
            ("physical_ids", "node_ids.npy", (n,), "U11", own[0]),
            ("boundary_ids", "node_ids.npy", (n,), "U11", boundary),
            ("center", "train_center_pm25.npy", (n,), "float64", boundary)):
        value = np.load(_path(sources, role), mmap_mode="r", allow_pickle=False)
        if value.shape != shape or value.dtype != np.dtype(dtype) or declaration.get("artifacts", {}).get(filename) != dict(shape=list(shape), dtype=str(np.dtype(dtype))):
            raise ValueError("daily input declaration/axis differs: " + role)
        arrays[role] = value
    expected = np.arange(np.datetime64("2022-01-01T00", "h"), np.datetime64("2023-01-01T00", "h"), np.timedelta64(1,"h")).astype("datetime64[us]").astype(np.int64)
    if (not np.array_equal(arrays["timestamps"], expected)
            or not np.array_equal(arrays["physical_ids"], arrays["boundary_ids"])
            or not np.array_equal(arrays["mask"], np.isfinite(arrays["truth"]))
            or int(arrays["mask"].sum()) != observed_count or not np.isfinite(arrays["center"]).all()):
        raise ValueError("daily complete2022 calendar, raw mask or frozen mean differs")
    rank = identity.bind_IDs(case, _read(sources, "accepted_ID_metadata"), arrays["physical_ids"], np=np)
    return sources, arrays, rank


def accepted_rows(report, case, method, shard):
    """New table join only: accepted numerical quality is not tested again."""
    budgets = BUDGETS[case][:6] if shard == "low6" else BUDGETS[case][6:]
    directory = source_directory(case, method, shard)
    if ((report.get("schema"), report.get("state"), report.get("scheduler_task_id"), report.get("case"), report.get("method"), report.get("shard")) !=
            (SERVICE_NAME, "FIXED_2022_VALIDATION_SERVICE_SHARD_PUBLISHED_NOT_SELECTION", TASKS[case][method][SHARDS.index(shard)], case, method, shard)
            or report.get("output") != directory.as_posix() or report.get("validation_rows") != 8760
            or report.get("validation_GMT") != ["2022-01-01T00:00:00", "2023-01-01T00:00:00"]
            or report.get("prediction_semantics") != "decoder_output_before_retained_observed_truth_substitution"
            or report.get("all_network_scoring_uses_matched_retained_observations") is not True
            or report.get("scoring_definition") != "stage2_epa_guideline_scoring_20261109_r1"
            or report.get("expected_budgets") != budgets or [r.get("budget") for r in report.get("results", [])] != budgets):
        raise ValueError("accepted source task, complete coordinate set or scoring definition differs")
    for row in report["results"]:
        if method == "strict_bandlimited":
            if (row.get("prediction_available") is not False or row.get("status") != "unavailable"
                    or row.get("prediction_path") is not None or row.get("hourly") is not None):
                raise ValueError("accepted unavailable outcome changed")
        elif (row.get("prediction_available") is not True or row.get("status") != "scored_no_service_acceptance"
                or row.get("prediction_path") != (directory / ("k%04d" % row["budget"]) / "prediction_original.npy").as_posix()
                or row.get("prediction_shape") != [8760, CASE_FACTS[case][0]] or row.get("prediction_dtype") != "float64"
                or not set(VIEWS).issubset(row.get("hourly") or {})):
            raise ValueError("accepted prediction file/primary views differ")
    return report["results"]


def daily_statistics(truth, prediction, mask, center, retained_rows, target_rows):
    """Complete GMT days; retained raw-valid entries have zero loss but count."""
    if (truth.ndim != 2 or len(truth) == 0 or len(truth) % 24 or prediction.shape != truth.shape
            or mask.shape != truth.shape or mask.dtype != np.bool_ or center.shape != (truth.shape[1],)
            or not np.isfinite(center).all() or not np.isfinite(truth[mask]).all()
            or not np.isfinite(prediction[mask]).all()):
        raise ValueError("raw truth or complete prediction coverage differs")
    retained_rows, target_rows = np.asarray(retained_rows), np.asarray(target_rows)
    for rows in (retained_rows, target_rows):
        if (rows.ndim != 1 or rows.dtype.kind not in "iu" or not len(rows) or len(np.unique(rows)) != len(rows)
                or np.any(rows < 0) or np.any(rows >= truth.shape[1])):
            raise ValueError("fixed retained/target rows differ")
    valid = mask[:, target_rows]
    residual = np.where(valid, prediction[:, target_rows] - truth[:, target_rows], 0.)
    reference = np.where(valid, center[target_rows] - truth[:, target_rows], 0.)
    directly_observed = np.isin(target_rows, retained_rows)
    # Missing retained truth was already excluded by valid; no imputation enters.
    residual[:, directly_observed] = 0.; reference[:, directly_observed] = 0.
    shape = (-1, 24, len(target_rows))
    model_sse = (residual**2).reshape(shape).sum(axis=(1,2), dtype=np.float64)
    reference_sse = (reference**2).reshape(shape).sum(axis=(1,2), dtype=np.float64)
    count = valid.reshape(shape).sum(axis=(1,2), dtype=np.int64)
    if not np.isfinite(model_sse).all() or not np.isfinite(reference_sse).all():
        raise ValueError("daily hourly loss sum is nonfinite")
    return model_sse, reference_sse, count


def close_totals(daily, accepted):
    total = [float(daily[0].sum()), float(daily[1].sum()), int(daily[2].sum())]
    if total[2] != accepted["target_observation_count"]:
        raise ValueError("daily raw-valid count does not close to accepted total")
    differences = []
    for actual, key in zip(total[:2], ("sum_squared_error", "matched_reference_sum_squared_error")):
        expected = accepted[key]
        if expected is None or not np.isfinite(expected) or not np.isclose(actual, expected, rtol=CLOSURE_RTOL, atol=CLOSURE_ATOL):
            raise ValueError("daily loss does not close to accepted total: " + key)
        differences.append(abs(actual-expected) / max(1., abs(expected)))
    return differences


def validate_ledger(ledger):
    expected = {(c,m,k,v) for c in CASES for m in METHODS for k in BUDGETS[c] for v in VIEWS}
    keys = [tuple(r[:4]) for r in ledger]
    if len(keys) != 132 or len(set(keys)) != 132 or set(keys) != expected:
        raise ValueError("daily table requires132 unique complete family coordinates")
    scored = [r for r in ledger if r[4] == "available"]
    unavailable = [r for r in ledger if r[4] == "unavailable"]
    if (len(scored) != 88 or [r[5] for r in scored] != list(range(88)) or len(unavailable) != 44
            or any(r[1] != "strict_bandlimited" or r[5] is not None for r in unavailable)):
        raise ValueError("daily table row mapping or explicit unavailable family differs")


def pack_arrays(values):
    if len(values) != 88 or any(any(a.shape != (365,) for a in v) for v in values):
        raise ValueError("daily statistics require88 complete365-day columns")
    return dict(day_start_us=np.arange(np.datetime64("2022-01-01"), np.datetime64("2023-01-01")).astype("datetime64[us]").astype(np.int64),
        model_sse=np.stack([v[0] for v in values], axis=1), matched_reference_sse=np.stack([v[1] for v in values], axis=1), valid_count=np.stack([v[2] for v in values], axis=1))


def run(*, task, node):
    directory = Path((OUTPUT / "two_cases").as_posix()); directory.mkdir(parents=True, exist_ok=False)
    identity = load_identity(); ledger, values, differences = [], [], []
    for case in CASES:
        sources, arrays, ranking = read_scoring_inputs(case, identity)
        n, cap = CASE_FACTS[case][:2]
        for method in METHODS:
            for shard in SHARDS:
                report = _read(sources, method + "." + shard + ".complete")
                for row in accepted_rows(report, case, method, shard):
                    k = row["budget"]; unavailable = method == "strict_bandlimited"
                    prediction = None if unavailable else np.load(_path(sources, method + ".k" + str(k)), mmap_mode="r", allow_pickle=False)
                    if prediction is not None and (prediction.shape != (8760,n) or prediction.dtype != np.float64):
                        raise ValueError("saved prediction shape/dtype differs")
                    for view, targets in (("all_network", np.arange(n)), ("fixed_sentinel", ranking[cap:])):
                        index = None
                        if not unavailable:
                            daily = daily_statistics(arrays["truth"], prediction, arrays["mask"], arrays["center"], ranking[:k], targets)
                            differences.append(close_totals(daily, row["hourly"][view]))
                            index = len(values); values.append(daily)
                        d = row["numerical_diagnostics"]
                        ledger.append([case, method, k, view, "unavailable" if unavailable else "available", index,
                            report["scheduler_task_id"], d.get("unavailable_reasons") if unavailable else None,
                            d.get("hours_below_K_op") if unavailable else None])
                    del prediction
        del arrays
    validate_ledger(ledger)
    output_arrays = pack_arrays(values)
    artifacts = {}
    for name, value in output_arrays.items():
        path = directory / (name + ".npy")
        with path.open("xb") as stream: np.save(stream, value, allow_pickle=False)
        artifacts[path.name] = dict(shape=list(value.shape), dtype=str(value.dtype))
    report = dict(schema=NAME, state="DAILY_VALIDATION_SUFFICIENT_STATISTICS_PUBLISHED_NOT_INFERENCE",
        scheduler_task_id=task, node=node, uid=1004, gid=1008, binding=binding_definition(),
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, identity_module=IDENTITY_PATH.as_posix()),
        ledger_columns=list(LEDGER_COLUMNS), ledger_rows=ledger, artifacts=artifacts,
        totals_closure=dict(coordinates=88, exact_valid_counts=True,
            maximum_scaled_absolute_difference_by_SSE=np.max(differences, axis=0).tolist(),
            relative_tolerance=CLOSURE_RTOL, absolute_tolerance=CLOSURE_ATOL),
        calendar_days=365, source_method_budget_coordinates=66, primary_coordinates=132,
        available_primary_coordinates=88, unavailable_primary_coordinates=44,
        zero_count_day_entries=int((output_arrays["valid_count"] == 0).sum()),
        prediction_or_training=False, bootstrap_or_count_selection=False, future_read=False)
    body = (json.dumps(report, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()
    if len(body) > 32768: raise RuntimeError("daily small complete exceeds32768B")
    with (directory / "complete.json").open("xb") as stream: stream.write(body)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--write", action="store_true")
    if not parser.parse_args(argv).write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", binding=binding_definition()))); return 0
    import resource
    node, task = socket.gethostname().split(".",1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004,1008) or not re.fullmatch(r"t\d+", task)
            or Path.cwd() != Path(ROOT.as_posix()) or Path(sys.executable).resolve() != Path(PYTHON.as_posix()).resolve()
            or Path(__file__).resolve() != Path((SNAPSHOT / (NAME + ".py")).as_posix()).resolve()
            or (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3")
            or any(os.environ.get(k) != "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("daily-stat compute/task/source/runtime differs")
    if json.loads(Path((SNAPSHOT / (NAME + ".json")).as_posix()).read_text(encoding="utf-8")) != binding_definition():
        raise RuntimeError("daily-stat fixed configuration differs")
    _, hard = resource.getrlimit(resource.RLIMIT_AS); resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, hard))
    report = run(task=task, node=node)
    print(json.dumps(dict(state=report["state"], complete=(OUTPUT / "two_cases/complete.json").as_posix())), flush=True)
    return 0


if __name__ == "__main__": raise SystemExit(main())
