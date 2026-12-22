"""Unknown actual-mask sampling modes only, with exact prefix and PSD-bound reuse."""
from __future__ import annotations
import argparse
import importlib.util
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1b_two_actual_mask_sampling_stability_20261106_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
NODES = tuple("node%03d" % index for index in range(1, 7))
MEMORY_BYTES = 4 * 1024**3
INPUT_MATH_NAME = "stage1b_three_saved_cohort_fixed_validation_transfer_20261104_r1"
INPUT_MATH = ROOT / "code_snapshots" / INPUT_MATH_NAME / (INPUT_MATH_NAME + ".py")
SAMPLING_NAME = "stage1b_four_saved_sampling_stability_20261103_r1"
SAMPLING_MATH = ROOT / "code_snapshots" / SAMPLING_NAME / (SAMPLING_NAME + ".py")
RANKING_NAME = "stage1b_full_training_complete_ranking_20261020_r1"
CASES = {
    "eea_l0": dict(N=146, K=103, rows=8760, axis_dtype="<U7", input_task="t28704", sampling_task="t28570",
        input_name="stage1b_eea_l0_fixed_validation_inputs_20261104_r1", input_suffix="",
        graph="stage1b_eea_air_graph_20261017_r1__full_training", graph_task="t7273", ranking_task="t11468",
        observed_count=1259446, time_basis="UTC"),
    "webtris_l0": dict(N=743, K=123, rows=2016, axis_dtype="<U5", input_task="t28705", sampling_task="t28571",
        input_name="stage1b_webtris_tamu_fixed_validation_inputs_20261104_r1", input_suffix="webtris_l0",
        graph="stage1b_webtris_traffic_graph_20261018_r1__full_training", graph_task="t8397", ranking_task="t11469",
        observed_count=1326638, time_basis="original_report_calendar_no_timezone_conversion")}
METHODS = ("count_below_K", "accepted_complete_prefix_exact", "accepted_prefix_bounds_pass",
           "new_unique_pattern_SVD_pass", "new_unique_pattern_SVD_numerical_hold")


def specification(case):
    item = CASES[case]
    return dict(case=case, **item, view="full_training", physical_ranking_capacity=item["N"],
        final_service_or_sentinel_policy_frozen=False, output=(OUTPUT / case).as_posix())


def binding_definition():
    return dict(schema=NAME, cases={case: specification(case) for case in CASES},
        original_math=dict(input_identity_calendar=INPUT_MATH.as_posix(),
            fixed_grid_and_singular_value_mapping=SAMPLING_MATH.as_posix()),
        matrix="U_K[observed original physical row positions,:], where observed rows are ranking[:m] intersect raw mask",
        deduplication="(case,sorted tuple of actual physical row positions), reused across all time and budget coordinates; no digest",
        accepted_complete_prefix="reuse exact singular metrics whenever the actual row set equals a saved original prefix",
        PSD_prefix_bound="If accepted full-rank prefix is contained, s=saved sigma_min, M=Frobenius norm(U_K) once per case; sigma_min>=s, sigma_max<=M, rcond>=s/M, condition<=M/s, noise_gain<=1/s",
        numerical_thresholds=dict(sigma_min_strictly_greater_than=1e-12, rcond_at_least=1e-10),
        insufficient_bound="unconfirmed, never failure; new SVD only if count>=K and no exact or sufficient bound witness",
        result_types=list(METHODS),
        context=dict(original_three_case_unique_budgets=39, these_two_cases_unique_budgets=28,
            tamu_existing_budgets_referenced_not_recomputed=11, requests_above_capacity="retained unavailable, never clipped"),
        execution=dict(cpu_cores=1, ram_mib=4096, virtual_limit_bytes=MEMORY_BYTES, timeout_seconds=7200,
            blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        validation_numeric_values_raw_archives_or_future_read=False, main_graph_K_ranking_or_accepted_static_SVD_repeated=False,
        decoder_service_fault_noise_injection_or_formal_stage2_result=False)


def source_inputs(case):
    item = CASES[case]; n, rows = item["N"], item["rows"]; width = int(item["axis_dtype"][2:]) * 4
    own = ROOT / "data" / item["input_name"] / item["input_suffix"]
    graph, rank = ROOT / "data" / item["graph"], ROOT / "data" / (RANKING_NAME + "__" + case)
    return dict(input_complete=dict(path=(own / "complete.json").as_posix(), max_bytes=32768),
        raw_mask=dict(path=(own / "validation_observed.npy").as_posix(), max_bytes=rows * n + 512),
        timestamps=dict(path=(own / "validation_timestamps_us.npy").as_posix(), max_bytes=rows * 8 + 512),
        validation_ids=dict(path=(own / "node_ids.npy").as_posix(), max_bytes=n * width + 512),
        graph_complete=dict(path=(graph / "complete.json").as_posix(), max_bytes=65536),
        ranking_complete=dict(path=(rank / "complete.json").as_posix(), max_bytes=65536),
        basis=dict(path=(graph / "node_basis.npy").as_posix(), max_bytes=n * n * 8 + 512),
        physical_ids=dict(path=(graph / "node_ids.npy").as_posix(), max_bytes=n * width + 512),
        ranking=dict(path=(rank / "ranking.npy").as_posix(), max_bytes=n * 8 + 512),
        ranked_physical_ids=dict(path=(rank / "ranked_node_ids.npy").as_posix(), max_bytes=n * width + 512),
        accepted_sampling_complete=dict(path=(ROOT / "data" / SAMPLING_NAME / case / "complete.json").as_posix(), max_bytes=32768),
        original_input_math=dict(path=INPUT_MATH.as_posix(), max_bytes=32768),
        original_sampling_math=dict(path=SAMPLING_MATH.as_posix(), max_bytes=32768, existing_observed_size=19565))


def load_math(case=None):
    if case is not None and case not in CASES: raise ValueError("only EEA and WebTRIS actual-mask cases are defined")
    modules = []
    for name, path in (("_actual_mask_input_identity", INPUT_MATH), ("_actual_mask_static_sampling", SAMPLING_MATH)):
        spec = importlib.util.spec_from_file_location(name, Path(path)); module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module; spec.loader.exec_module(module); modules.append(module)
    return modules


def accepted_points(case, record, sampling):
    item = CASES[case]; budgets, requests = sampling.original_grid(item["N"], item["K"], item["N"])
    if ((record.get("schema"), record.get("state"), record.get("scheduler_task_id")) !=
            (SAMPLING_NAME, "SAVED_TRAINING_PREFIX_SAMPLING_DIAGNOSTICS_PUBLISHED_ONLY", item["sampling_task"])
            or record.get("target") != sampling.specification(case)
            or record.get("original_budget_requests") != requests or record.get("available_integer_budgets") != budgets
            or record.get("original_K_point_reused_not_recomputed") is not True or record.get("below_K_numeric_SVD_count") != 0
            or record.get("newly_calculated_prefixes") != sampling.CASES[case]["candidates"]
            or any(record.get(key) is not False for key in ("graph_refit", "eigensolve_run", "ranking_rebuilt", "original_K_reselected",
                "observations_held_validation_future_arrays_read", "scientific_acceptance"))):
        raise RuntimeError("original accepted complete-prefix diagnostic identity/grid differs")
    points = record.get("sampling_points", [])
    if [point.get("sensor_count") for point in points] != budgets or any(point.get("K") != item["K"] for point in points):
        raise RuntimeError("original complete-prefix diagnostic coordinates differ")
    return {point["sensor_count"]: point for point in points if point["sensor_count"] >= item["K"]}


def read_inputs(case, input_math, sampling, *, np):
    item, inputs = CASES[case], source_inputs(case)
    read = lambda role: json.loads(Path(inputs[role]["path"]).read_text(encoding="utf-8"))
    input_math.validate_input_record(case, read("input_complete"))
    # This original consumer only loads saved training basis/ranking/IDs and small metadata, not signal values.
    basis, ranking, seed = sampling.read_inputs(case, np)
    points = accepted_points(case, read("accepted_sampling_complete"), sampling)
    mask, ticks, ids = (np.load(inputs[role]["path"], mmap_mode="r", allow_pickle=False)
                        for role in ("raw_mask", "timestamps", "validation_ids"))
    physical_ids = np.load(inputs["physical_ids"]["path"], allow_pickle=False)
    input_math.validate_time_axis(case, ticks, np=np)
    if (mask.dtype != np.bool_ or mask.shape != (item["rows"], item["N"])
            or int(mask.sum()) != item["observed_count"] or ids.dtype != physical_ids.dtype
            or not np.array_equal(ids, physical_ids) or basis.shape != (item["N"], item["K"])
            or not np.isfinite(basis).all()):
        raise RuntimeError("actual raw mask/time/physical axis differs from its saved fixed training basis")
    return basis, ranking, mask, ticks, points, seed


def prefix_bounds(point, upper, *, minimum, rcond):
    s = point["sigma_min_column_rank"]
    if not math.isfinite(s) or s <= 0 or not math.isfinite(upper) or upper <= 0:
        raise RuntimeError("accepted prefix witness or full-basis norm bound is invalid")
    return dict(witness_prefix_size=point["sensor_count"], sigma_min_lower_bound=s, sigma_max_upper_bound=upper,
        rcond_lower_bound=s / upper, condition_upper_bound=upper / s, noise_gain_upper_bound_model_coordinate=1.0 / s,
        original_numerical_gate_proved=bool(s > minimum and s / upper >= rcond))


def classify_pattern(indices, basis, exact_prefixes, witnesses, upper, sampling, *, np):
    """One unique count-sufficient row set, never a time/budget occurrence."""
    count, k = len(indices), basis.shape[1]
    if count < k: raise RuntimeError("dimension failures never enter a decomposition")
    if indices in exact_prefixes:
        point = exact_prefixes[indices]
        return dict(method="accepted_complete_prefix_exact", available_observation_count=count,
            quantities="exact_metrics_reused_from_accepted_same_row_set", exact_metrics=dict(point),
            numerical_gate_passed=point["strict_numerical_gate_passed"], new_SVD=False)
    observed = set(indices); bound = None
    for rows, point in witnesses:
        if all(row in observed for row in rows):
            candidate = prefix_bounds(point, upper, minimum=sampling.SEED_MIN, rcond=sampling.RCOND_MIN)
            if bound is None or candidate["sigma_min_lower_bound"] > bound["sigma_min_lower_bound"]: bound = candidate
    if bound is not None and bound["original_numerical_gate_proved"]:
        return dict(method="accepted_prefix_bounds_pass", available_observation_count=count,
            quantities="bounds_not_exact_pattern_singular_values_or_condition", bound=bound,
            numerical_gate_passed=True, new_SVD=False)
    singular = np.linalg.svd(basis[np.asarray(indices, dtype=np.int64), :], compute_uv=False)
    if singular.shape != (k,) or not np.isfinite(singular).all(): raise RuntimeError("new pattern singular values are invalid")
    point = sampling.point_from_singular_values(count, k, float(singular[-1]), float(singular[0]), "new_unique_actual_mask_pattern_SVD")
    return dict(method="new_unique_pattern_SVD_pass" if point["strict_numerical_gate_passed"] else "new_unique_pattern_SVD_numerical_hold",
        available_observation_count=count, quantities="new_exact_pattern_metrics", exact_metrics=point,
        prior_prefix_bound=bound, prior_bound_insufficient_is_not_failure=bound is not None,
        algebraic_rank_witness_available=bound is not None, numerical_hold_is_not_dimension_failure=True,
        numerical_gate_passed=point["strict_numerical_gate_passed"], new_SVD=True)


def profile(case, basis, ranking, mask, budgets, points, sampling, *, np):
    rows, n = mask.shape; k = basis.shape[1]
    if (basis.dtype != np.float64 or basis.shape[0] != n or mask.dtype != np.bool_
            or ranking.dtype != np.int64 or ranking.shape != (n,) or not np.array_equal(np.sort(ranking), np.arange(n))
            or budgets != sorted(set(budgets)) or any(type(m) is not int or not 1 <= m < n for m in budgets)):
        raise RuntimeError("actual pattern source axes or original budget coordinates differ")
    # Deliberately not1: saved numerical bases need an actual valid norm bound.
    upper = float(np.linalg.norm(basis, ord="fro"))
    if not math.isfinite(upper) or upper <= 0: raise RuntimeError("full-basis Frobenius upper bound is invalid")
    exact_prefixes, witnesses = {}, []
    for m, point in points.items():
        if m < k or point.get("sensor_count") != m or point.get("K") != k:
            raise RuntimeError("accepted prefix witness dimension differs")
        indices = tuple(sorted(int(value) for value in ranking[:m]))
        exact_prefixes[indices] = point
        if point.get("strict_numerical_gate_passed") is True: witnesses.append((indices, point))
    counts = np.empty((rows, len(budgets)), dtype=np.int32)
    mapping = np.full((rows, len(budgets)), -1, dtype=np.int32)
    cache, patterns, summaries = {}, [], []
    for column, budget in enumerate(budgets):
        selected = ranking[:budget]; budget_counts = mask[:, selected].sum(axis=1, dtype=np.int32); counts[:, column] = budget_counts
        tally = {method: 0 for method in METHODS}; numerical_pass, numerical_hold = 0, 0
        for time_index in range(rows):
            if budget_counts[time_index] < k:
                tally["count_below_K"] += 1; continue
            indices = tuple(sorted(int(value) for value in selected[mask[time_index, selected]])); key = (case, indices)
            if key not in cache:
                pattern = classify_pattern(indices, basis, exact_prefixes, witnesses, upper, sampling, np=np)
                cache[key] = len(patterns); pattern.update(pattern_id=len(patterns), physical_row_positions=list(indices)); patterns.append(pattern)
            index = cache[key]; mapping[time_index, column] = index; pattern = patterns[index]; tally[pattern["method"]] += 1
            if pattern["numerical_gate_passed"]: numerical_pass += 1
            else: numerical_hold += 1
        if sum(tally.values()) != rows or numerical_pass + numerical_hold + tally["count_below_K"] != rows:
            raise RuntimeError("actual time/budget scatter does not cover each coordinate exactly once")
        summaries.append(dict(requested_sensor_budget=budget, evaluated_intervals=rows,
            available_observations_min=int(budget_counts.min()), available_observations_max=int(budget_counts.max()),
            method_interval_counts=tally, numerical_gate_confirmed_intervals=numerical_pass,
            numerical_gate_hold_intervals=numerical_hold, necessary_count_condition_failed_intervals=tally["count_below_K"]))
    unique_methods = {method: sum(pattern["method"] == method for pattern in patterns) for method in METHODS if method != "count_below_K"}
    return dict(basis_frobenius_sigma_max_upper_bound=upper, basis_norm_evaluations=1,
        by_budget=summaries, unique_count_sufficient_patterns=len(patterns), unique_pattern_method_counts=unique_methods,
        new_unique_pattern_SVD_count=sum(pattern["new_SVD"] for pattern in patterns),
        prior_rank_witness_but_rcond_unconfirmed_patterns=sum(pattern.get("prior_prefix_bound") is not None for pattern in patterns),
        unconfirmed_count_sufficient_patterns_after_processing=0,
        total_time_budget_coordinates=rows * len(budgets), original_budget_count=len(budgets)), counts, mapping, patterns


def write_json(path, value, *, maximum=None):
    body = json.dumps(value, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n"
    if maximum is not None and len(body) > maximum: raise RuntimeError("small actual-pattern summary exceeds32KiB")
    with path.open("xb") as stream: stream.write(body)


def publish(case, *, modules, np, task, node, resources):
    input_math, sampling = modules; item = specification(case)
    if (sampling.SEED_MIN, sampling.RCOND_MIN) != (1e-12, 1e-10): raise RuntimeError("original numerical thresholds differ")
    basis, ranking, mask, ticks, points, seed = read_inputs(case, input_math, sampling, np=np)
    budgets, requests = input_math.original_requests(sampling, item["N"], item["K"])
    report, counts, mapping, patterns = profile(case, basis, ranking, mask, budgets, points, sampling, np=np)
    output = Path(item["output"]); output.mkdir(parents=True)
    artifacts = {}
    for filename, value in (("available_counts.npy", counts), ("pattern_index.npy", mapping),
                            ("budgets.npy", np.asarray(budgets, dtype=np.int64)), ("timestamps_us.npy", np.asarray(ticks))):
        with (output / filename).open("xb") as stream: np.save(stream, value, allow_pickle=False)
        artifacts[filename] = dict(shape=list(value.shape), dtype=str(value.dtype))
    write_json(output / "patterns.json", dict(schema=NAME, case=case,
        row_coordinate="original physical axis positions; -1 pattern_index means count<K", patterns=patterns))
    report.update(schema=NAME, state="FIXED_ACTUAL_MASK_SAMPLING_STABILITY_ONLY", case=case, target=item,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, runtime=dict(python=sys.version.split()[0], numpy=np.__version__),
        start_resources=resources, original_request_grid=requests, available_original_budgets=budgets,
        raw_observed_count=item["observed_count"], original_K_point_repeated=False, accepted_static_prefix_SVD_repeated=False,
        exact_bound_and_count_categories_kept_separate=True, no_witness_count_pass_is_not_rank_acceptance=True,
        validation_observation_values_or_raw_archives_read=False, future_read=False, hashes_computed=False,
        graph_K_ranking_or_station_membership_refitted=False, decoder_or_actual_noise_fault_experiment=False,
        final_service_sentinel_or_sensor_count_decision=False, arrays_returned_locally=False, scientific_acceptance=False,
        server_only_artifacts=artifacts, server_only_pattern_details="patterns.json",
        original_sampling_source=source_inputs(case)["accepted_sampling_complete"]["path"],
        model_coordinate_limits="Noise gain is only a fixed-subspace model-coordinate bound, not physical-unit service or a fault experiment.")
    write_json(output / "complete.json", report, maximum=32768); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--case", choices=tuple(CASES), required=True)
    parser.add_argument("--write", action="store_true"); args = parser.parse_args(argv)
    if not args.write: print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", target=specification(args.case)))); return 0
    if json.loads(Path(SNAPSHOT / (NAME + ".json")).read_text(encoding="utf-8")) != binding_definition():
        raise RuntimeError("new actual-mask binding differs")
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm compute/source/runtime/BLAS1 context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:")); affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES // 1024 or affinity < 1: raise RuntimeError("actual-mask diagnostics need1CPU and4GiB actual memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"): raise RuntimeError("original numerical runtime differs")
    report = publish(args.case, modules=load_math(args.case), np=np, task=task, node=node,
        resources=dict(mem_available_kib=memory, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == "__main__": raise SystemExit(main())
