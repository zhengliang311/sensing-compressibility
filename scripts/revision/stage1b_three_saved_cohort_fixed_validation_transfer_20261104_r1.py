"""Three new fixed-training-subspace validation transfers and actual raw availability."""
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

NAME = "stage1b_three_saved_cohort_fixed_validation_transfer_20261104_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
NODES = tuple("node%03d" % index for index in range(1, 7))
GUIDANCE_NAME = "stage1b_source_bound_train_only_guidance_20261020_r2"
RANKING_NAME = "stage1b_full_training_complete_ranking_20261020_r1"
GUIDANCE = ROOT / "code_snapshots" / GUIDANCE_NAME / (GUIDANCE_NAME + ".py")
SCORING = ROOT / "code_snapshots/stage1b_epa_fixed_basis_held_operational_20261017_r1/stage1b_epa_fixed_basis_held_operational_20261017.py"
GRID = ROOT / "code_snapshots/stage1b_four_saved_sampling_stability_20261103_r1/stage1b_four_saved_sampling_stability_20261103_r1.py"
MEMORY_BYTES = 4 * 1024**3
CASES = {
    "eea_l0": dict(N=146, K=103, rows=8760, guidance_case="eea_l0", axis_dtype="<U7", input_task="t28704",
        input_name="stage1b_eea_l0_fixed_validation_inputs_20261104_r1", input_suffix="",
        input_state="FIXED_EEA146_VALIDATION_INPUTS_PUBLISHED_ONLY", model="validation_model_input_z.npy",
        observed_count=1259446, start="2022-01-01T00:00:00", stop="2023-01-01T00:00:00", step_minutes=60,
        time_basis="UTC", graph="stage1b_eea_air_graph_20261017_r1__full_training",
        boundary="stage1b_eea_germany_calendar_boundary_20261017_r1", analysis_center="analysis_center_z.npy",
        parameters=["train_center_pm25.npy", "train_scale_pm25.npy"]),
    "webtris_l0": dict(N=743, K=123, rows=2016, guidance_case="webtris_l0", axis_dtype="<U5", input_task="t28705",
        input_name="stage1b_webtris_tamu_fixed_validation_inputs_20261104_r1", input_suffix="webtris_l0",
        input_state="FIXED_ORIGINAL_COHORT_VALIDATION_INPUT_PUBLISHED_ONLY", model="validation_model_input_centered_log1p.npy",
        observed_count=1326638, start="2024-02-12T00:00:00", stop="2024-03-04T00:00:00", step_minutes=15,
        time_basis="original_report_calendar_no_timezone_conversion", graph="stage1b_webtris_traffic_graph_20261018_r1__full_training",
        boundary="stage1b_webtris_m25_training_boundary_20261017_r1", analysis_center="analysis_center_model_input.npy",
        parameters=["train_center_log1p_volume.npy"]),
    "tamu_load_l0": dict(N=1125, K=951, rows=2208, guidance_case="tamu_load", axis_dtype="int64", input_task="t28706",
        input_name="stage1b_webtris_tamu_fixed_validation_inputs_20261104_r1", input_suffix="tamu_load_l0",
        input_state="FIXED_ORIGINAL_COHORT_VALIDATION_INPUT_PUBLISHED_ONLY", model="validation_model_input_centered_mw.npy",
        observed_count=2484000, start="2016-07-01T00:00:00", stop="2016-10-01T00:00:00", step_minutes=60,
        time_basis="source_unspecified_preserved_calendar_labels", graph="stage1b_tamu_load_training_graph_20261018_r1__full_training",
        boundary="stage1b_tamu_load_calendar_boundary_20261018_r1", analysis_center="analysis_center_mw.npy",
        parameters=["train_center_mw.npy"])}


def specification(case):
    item = CASES[case]
    return dict(case=case, **item, input=(ROOT / "data" / item["input_name"] / item["input_suffix"]).as_posix(),
        graph_path=(ROOT / "data" / item["graph"]).as_posix(),
        boundary_path=(ROOT / "data" / item["boundary"] / "full_training").as_posix(),
        ranking_path=(ROOT / "data" / (RANKING_NAME + "__" + item["guidance_case"])).as_posix(),
        guidance_path=(ROOT / "data" / (GUIDANCE_NAME + "__" + item["guidance_case"])).as_posix(),
        output=(OUTPUT / case).as_posix(), physical_ranking_capacity=item["N"], final_service_or_sentinel_policy_frozen=False)


def binding_definition():
    return dict(schema=NAME, cases={case: specification(case) for case in CASES},
        input_acceptances=["logs/stage1b_three_saved_cohort_validation_inputs_20261104_r1_input_main_acceptance.json",
            "logs/stage1b_three_saved_cohort_validation_inputs_20261104_r1_input_independent_acceptance.json"],
        original_math=dict(saved_guidance_consumer=GUIDANCE.as_posix(), fixed_projection=SCORING.as_posix(),
            numerical_request_grid=GRID.as_posix() + "::original_grid"),
        energy_object="own complete causal operational model coordinate minus original training graph analysis center",
        denominator="full operational signal energy across all physical nodes, not supplied-mode energy",
        availability="actual raw mask in original saved ranking prefixes; filled values are never observation truth",
        rank_interpretation="count<K necessary-condition failure; only exactly K and fully observed uses accepted original K-prefix witness; other count-pass patterns unmeasured",
        original_requests="all original q and n_s_over_K requests retained; above-capacity not clipped; no new service or sentinel policy",
        execution=dict(cpu_cores=1, ram_mib=4096, timeout_seconds=3600, blas_threads=1,
            allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        graph_basis_K_analysis_center_or_ranking_refit=False, static_or_time_pattern_SVD=False,
        controls_decoder_service_or_future_selection=False)


def source_inputs(case):
    item = specification(case); n = item["N"]; width = 8 if item["axis_dtype"] == "int64" else int(item["axis_dtype"][2:]) * 4
    own, graph, boundary, rank, guide = [PurePosixPath(item[key]) for key in
        ("input", "graph_path", "boundary_path", "ranking_path", "guidance_path")]
    inputs = dict(input_complete=dict(path=(own / "complete.json").as_posix(), max_bytes=32768),
        validation_model=dict(path=(own / item["model"]).as_posix(), max_bytes=item["rows"] * n * 8 + 512),
        raw_mask=dict(path=(own / "validation_observed.npy").as_posix(), max_bytes=item["rows"] * n + 512),
        timestamps=dict(path=(own / "validation_timestamps_us.npy").as_posix(), max_bytes=item["rows"] * 8 + 512),
        validation_ids=dict(path=(own / "node_ids.npy").as_posix(), max_bytes=n * width + 512),
        guidance_manifest=dict(path=(guide / "guidance.json").as_posix(), max_bytes=32768),
        graph_complete=dict(path=(graph / "complete.json").as_posix(), max_bytes=65536),
        boundary_manifest=dict(path=(boundary / "manifest.json").as_posix(), max_bytes=65536),
        ranking_complete=dict(path=(rank / "complete.json").as_posix(), max_bytes=65536),
        graph_ids=dict(path=(graph / "node_ids.npy").as_posix(), max_bytes=n * width + 512),
        boundary_ids=dict(path=(boundary / "node_ids.npy").as_posix(), max_bytes=n * width + 512),
        full_basis=dict(path=(graph / "node_basis.npy").as_posix(), max_bytes=n * n * 8 + 512),
        original_operator=dict(path=(graph / "normalized_node_operator.npz").as_posix(), max_bytes=n * n * 20 + 65536),
        analysis_center=dict(path=(graph / item["analysis_center"]).as_posix(), max_bytes=n * 8 + 512),
        ranking=dict(path=(rank / "ranking.npy").as_posix(), max_bytes=n * 8 + 512),
        ranked_ids=dict(path=(rank / "ranked_node_ids.npy").as_posix(), max_bytes=n * width + 512),
        original_guidance_math=dict(path=GUIDANCE.as_posix(), max_bytes=32768),
        original_score_math=dict(path=SCORING.as_posix(), max_bytes=16384),
        original_grid_math=dict(path=GRID.as_posix(), max_bytes=32768, existing_observed_size=19565))
    for filename in item["parameters"]:
        inputs[filename[:-4]] = dict(path=(boundary / filename).as_posix(), max_bytes=n * 8 + 512)
    return inputs


def load_math(case=None):
    if case is not None and case not in CASES: raise ValueError("only the three fixed saved cohorts are defined")
    modules = []
    for name, path in (("_three_validation_guidance", GUIDANCE), ("_three_validation_score", SCORING), ("_three_validation_grid", GRID)):
        spec = importlib.util.spec_from_file_location(name, Path(path))
        module = importlib.util.module_from_spec(spec); sys.modules[name] = module; spec.loader.exec_module(module)
        modules.append(module)
    return modules


def validate_input_record(case, record):
    item = specification(case); n, rows = item["N"], item["rows"]
    if ((record.get("schema"), record.get("scheduler_task_id"), record.get("case"), record.get("state")) !=
            (item["input_name"], item["input_task"], case, item["input_state"])
            or record.get("future_numeric_values_read") is not False or record.get("scientific_acceptance") is not False):
        raise RuntimeError("accepted new own-cohort input publication identity differs")
    if case == "eea_l0":
        if (record.get("physical_stations"), record.get("validation_rows"), record.get("observed_count")) != (n, rows, item["observed_count"]):
            raise RuntimeError("new EEA input fixed dimensions/raw mask differ")
        if (record.get("station_or_stream_membership_reselected") is not False
                or record.get("fitted_center_scale_or_carry_refitted") is not False
                or record.get("raw_mask_is_scoring_truth") is not True or record.get("filled_values_are_truth") is not False):
            raise RuntimeError("new EEA fixed training/mask semantics differ")
    else:
        target = record.get("target", {})
        if ((target.get("N"), target.get("rows"), target.get("case"), target.get("start"), target.get("stop"), target.get("time_basis")) !=
                (n, rows, case, item["start"], item["stop"], item["time_basis"])
                or record.get("raw_observed_count") != item["observed_count"]
                or record.get("cohort_eligibility_center_graph_basis_ranking_refitted") is not False
                or record.get("observation_mask_is_raw_truth") is not True or record.get("filled_values_are_observed_truth") is not False):
            raise RuntimeError("new WebTRIS/TAMU fixed input/time/mask semantics differ")
    expected = {item["model"]: dict(shape=[rows, n], dtype="float64"),
        "validation_observed.npy": dict(shape=[rows, n], dtype="bool"),
        "validation_timestamps_us.npy": dict(shape=[rows], dtype="int64"),
        "node_ids.npy": dict(shape=[n], dtype=item["axis_dtype"])}
    if any(record.get("artifacts", {}).get(filename) != value for filename, value in expected.items()):
        raise RuntimeError("new own-cohort model/mask/axis declarations differ")


def validate_time_axis(case, ticks, *, np):
    item = CASES[case]; expected = np.arange(np.datetime64(item["start"], "us"), np.datetime64(item["stop"], "us"),
        np.timedelta64(item["step_minutes"], "m")).astype(np.int64)
    if ticks.dtype != np.int64 or ticks.shape != (item["rows"],) or not np.array_equal(ticks, expected):
        raise RuntimeError("own fixed validation calendar/time basis differs")


def read_inputs(case, guidance_math, *, np):
    target = specification(case); paths = source_inputs(case)
    read = lambda role: json.loads(Path(paths[role]["path"]).read_text(encoding="utf-8"))
    record = read("input_complete"); validate_input_record(case, record)
    expected = guidance_math.definition(target["guidance_case"])
    if (expected["N"], expected["K_op"], expected["physical_id_dtype"], expected["preprocessing"]["boundary_to_graph"]) != (
            target["N"], target["K"], target["axis_dtype"], "identity"):
        raise RuntimeError("own accepted guidance transform or fixed N/K differs")
    guide = guidance_math.load_guidance(paths["guidance_manifest"]["path"], expected_definition=expected)
    arrays = {role: np.load(paths[role]["path"], mmap_mode="r", allow_pickle=False) for role in
        ("validation_model", "raw_mask", "timestamps", "validation_ids")}
    validate_time_axis(case, arrays["timestamps"], np=np)
    if (arrays["validation_ids"].dtype != guide.physical_node_ids.dtype
            or not np.array_equal(arrays["validation_ids"], guide.physical_node_ids)
            or arrays["validation_model"].dtype != np.float64 or arrays["validation_model"].shape != (target["rows"], target["N"])
            or arrays["raw_mask"].dtype != np.bool_ or arrays["raw_mask"].shape != arrays["validation_model"].shape
            or int(arrays["raw_mask"].sum()) != target["observed_count"]):
        raise RuntimeError("actual validation model/mask/physical axis differs from fixed own-training guidance")
    ranking = read("ranking_complete"); seed = ranking.get("summary", {})
    if ((seed.get("N"), seed.get("K_op"), seed.get("full_column_rank_at_K_op"), seed.get("complete_permutation")) !=
            (target["N"], target["K"], True, True)
            or seed.get("all_budgets_use_prefix_of_this_one_ranking") is not True
            or seed.get("mandatory_nodes") != [] or seed.get("reserved_nodes") != []
            or not all(math.isfinite(seed.get(key, math.nan)) and seed[key] > 0 for key in
                ("minimum_singular_value_at_K_op", "maximum_singular_value_at_K_op", "condition_number_at_K_op"))):
        raise RuntimeError("original accepted static K-prefix witness differs")
    return arrays, guide, seed


def availability_summary(mask, ranking, k, budgets, *, np):
    if (mask.dtype != np.bool_ or mask.ndim != 2 or not len(mask) or ranking.dtype != np.int64
            or ranking.shape != (mask.shape[1],) or not np.array_equal(np.sort(ranking), np.arange(mask.shape[1]))
            or not 1 <= k <= mask.shape[1] or budgets != sorted(set(budgets))
            or any(type(m) is not int or not 1 <= m < mask.shape[1] for m in budgets)):
        raise RuntimeError("fixed original prefixes and actual raw availability axes differ")
    rows = len(mask)
    if mask.all():
        return dict(mode="all_raw_nodes_observed_compact", evaluated_intervals=rows, raw_observed_count=int(mask.size),
            available_count_at_every_prefix="equals requested budget at every interval", evaluated_budgets=budgets,
            count_below_K_budgets=[m for m in budgets if m < k], count_at_least_K_budgets=[m for m in budgets if m >= k],
            original_K_prefix_witness_intervals=rows if k in budgets else 0,
            other_count_pass_pattern_rank_unmeasured_budgets=[m for m in budgets if m > k],
            static_SVD_or_time_pattern_rank_noise_gain_evaluated=False)
    counts = np.cumsum(mask[:, ranking], axis=1, dtype=np.int64); k_all = counts[:, k - 1] == k
    result = []
    for m in budgets:
        actual = counts[:, m - 1]; count_pass = actual >= k
        witnessed = k_all if m == k else np.zeros(rows, dtype=bool)
        result.append(dict(sensor_budget=m, available_count_min=int(actual.min()), available_count_mean=float(actual.mean()),
            available_count_max=int(actual.max()), all_selected_available_intervals=int((actual == m).sum()),
            count_below_K_necessary_condition_failed_intervals=int((~count_pass).sum()),
            count_at_least_K_intervals=int(count_pass.sum()),
            accepted_exact_K_prefix_fully_available_witness_intervals=int(witnessed.sum()),
            count_pass_but_pattern_rank_unmeasured_intervals=int((count_pass & ~witnessed).sum()), evaluated_intervals=rows))
    return dict(mode="actual_raw_pattern_counts", by_prefix=result, static_SVD_or_time_pattern_rank_noise_gain_evaluated=False)


def original_requests(grid, n, k):
    budgets, requests = grid.original_grid(n, k, n); report = []
    for old in requests:
        row = dict(old); available = row.pop("status") == "available"; reason = row.pop("unavailable_reason")
        if reason == "above_deployable_capacity": reason = "above_physical_ranking_capacity"
        row.update(status="physically_representable_prefix" if available else "unavailable_original_request",
            unavailable_reason=reason, final_service_or_sentinel_approval=False); report.append(row)
    return budgets, report


def write_small(path, value):
    body = json.dumps(value, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n"
    if len(body) > 32768: raise RuntimeError("small validation transfer result exceeds32KiB")
    with path.open("xb") as stream: stream.write(body)


def publish(case, *, np, modules, task, node, resources):
    target = specification(case); guidance_math, scoring, grid = modules
    arrays, guide, seed = read_inputs(case, guidance_math, np=np)
    energy = scoring.score_fixed_subspace(arrays["validation_model"], guide.low_frequency_basis, guide.analysis_center,
        arrays["raw_mask"], rank=target["K"])
    energy["centering"] = "subtract saved own-training graph analysis center in its original model coordinate"
    budgets, requests = original_requests(grid, target["N"], target["K"])
    availability = availability_summary(arrays["raw_mask"], guide.complete_ranking, target["K"], budgets, np=np)
    result = dict(schema=NAME, state="FIXED_TRAINING_SUBSPACE_VALIDATION_TRANSFER_AND_RAW_AVAILABILITY_ONLY", case=case,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, target=target,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__), start_resources=resources,
        fixed_operational_subspace_energy=energy, original_request_grid=requests, actual_raw_availability=availability,
        original_K_prefix_evidence=dict(source=source_inputs(case)["ranking_complete"]["path"],
            full_column_rank_at_K_op=True, minimum_singular_value_at_K_op=seed["minimum_singular_value_at_K_op"],
            maximum_singular_value_at_K_op=seed["maximum_singular_value_at_K_op"],
            condition_number_at_K_op=seed["condition_number_at_K_op"], recomputed=False),
        count_pass_is_not_rank_or_stability_acceptance=True, filled_operational_signal_is_raw_truth=False,
        no_observation_nodes_removed=False, full_node_model_inputs_are_not_decoder_observations=True,
        physical_capacity_is_final_service_or_sentinel_capacity=False, graph_basis_K_analysis_center_or_ranking_refit=False,
        static_K_prefix_or_time_pattern_SVD=False, raw_archive_or_reports_read=False, future_read=False,
        random_controls_or_decoder_or_service_selection=False, scientific_acceptance=False)
    output = Path(target["output"]); output.mkdir(parents=True)
    write_small(output / "complete.json", result); return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--case", choices=tuple(CASES), required=True)
    parser.add_argument("--write", action="store_true"); args = parser.parse_args(argv)
    if not args.write: print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", target=specification(args.case)))); return 0
    if json.loads(Path(SNAPSHOT / (NAME + ".json")).read_text(encoding="utf-8")) != binding_definition():
        raise RuntimeError("fixed three-cohort validation transfer definition differs")
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm compute/source/runtime/BLAS1 context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES // 1024 or affinity < 1: raise RuntimeError("validation transfer needs1CPU and4GiB actual memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"): raise RuntimeError("original numerical runtime differs")
    report = publish(args.case, np=np, modules=load_math(args.case), task=task, node=node,
        resources=dict(mem_available_kib=memory, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == "__main__": raise SystemExit(main())
