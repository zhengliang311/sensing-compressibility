"""Two fixed-basis 2022 operational-energy and raw-availability diagnostics."""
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

NAME = "stage1b_epa_88101_2022_fixed_transfer_availability_20261104_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
NODES = tuple("node%03d" % i for i in range(1, 7))
INPUT_NAME = "stage2_epa_88101_2022_fixed_cohort_inputs_20261104_r1"
INPUT = ROOT / "data" / INPUT_NAME
SCORING = ROOT / "code_snapshots/stage1b_epa_fixed_basis_held_operational_20261017_r1/stage1b_epa_fixed_basis_held_operational_20261017.py"
GRID = ROOT / "code_snapshots/stage1b_four_saved_sampling_stability_20261103_r1/stage1b_four_saved_sampling_stability_20261103_r1.py"
MEMORY_BYTES = 4 * 1024**3
CASES = {
    "L1__full_training": dict(N=76, K_op=63, scale_id="epa_hourly_pm25_west_us_L1", observed_count=628980,
        graph_task="t26934", boundary_task="t26116", ranking_task="t26964",
        graph_name="stage1b_epa_88101_l1_full_training_graph_20261101_r1",
        graph_directory="stage1b_epa_88101_l1_full_training_graph_20261101_r1",
        guidance_name="stage1b_epa_88101_l1_training_guidance_20261102_r1"),
    "L2__full_training": dict(N=312, K_op=272, scale_id="epa_hourly_pm25_us_L2", observed_count=2561885,
        graph_task="t26960", boundary_task="t26120", ranking_task="t28489",
        graph_name="stage1b_epa_88101_seven_training_graphs_20261102_r1",
        graph_directory="stage1b_epa_88101_seven_training_graphs_20261102_r1/L2__full_training",
        guidance_name="stage1b_epa_88101_l2_training_guidance_20261103_r1"),
}


def specification(case):
    item = CASES[case]
    return dict(case=case, **item, input_task="t28622", validation_rows=8760,
        input=(INPUT / case).as_posix(), graph=(ROOT / "data" / item["graph_directory"]).as_posix(),
        guidance=(ROOT / "data" / item["guidance_name"]).as_posix(), output=(OUTPUT / case).as_posix(),
        physical_ranking_capacity=item["N"], final_service_capacity_or_sentinel_policy_frozen=False)


def binding_definition():
    return dict(schema=NAME, cases={case: specification(case) for case in CASES},
        required_local_input_acceptances=["logs/" + INPUT_NAME + "_input_main_acceptance.json",
            "logs/" + INPUT_NAME + "_input_independent_acceptance.json"],
        original_math=dict(fixed_projection=SCORING.as_posix(), numerical_request_grid=GRID.as_posix() + "::original_grid"),
        target_gmt=["2022-01-01T00:00:00", "2023-01-01T00:00:00"],
        energy_object="complete_filled_operational_z_minus_saved_training_analysis_center",
        denominator="full_operational_signal_energy_not_energy_in_supplied_modes",
        mask_role="actual raw observation availability; never filled truth",
        request_grid_role="original numerical requests at physical ranking capacity N, not a final service/sentinel grid",
        strict_rank_policy="count<K fails necessary condition; other patterns unmeasured except a fully available accepted K-prefix witness",
        execution=dict(cpu_cores=1, ram_mib=4096, timeout_seconds=3600, blas_threads=1,
            allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        new_SVD_or_eigensolve=False, basis_K_center_or_ranking_refit=False,
        controls_or_future_or_decoder_or_service_selection=False)


def source_inputs(case):
    target = specification(case); n = target["N"]
    own, graph, guide = map(PurePosixPath, (target["input"], target["graph"], target["guidance"]))
    return dict(input_complete=dict(path=(INPUT / "complete.json").as_posix(), max_bytes=32768),
        input_manifest=dict(path=(own / "manifest.json").as_posix(), max_bytes=32768),
        validation_z=dict(path=(own / "validation_model_coordinate_z.npy").as_posix(), max_bytes=8760 * n * 8 + 512),
        raw_observed=dict(path=(own / "validation_observed.npy").as_posix(), max_bytes=8760 * n + 512),
        timestamps=dict(path=(own / "validation_timestamps_us.npy").as_posix(), max_bytes=8760 * 8 + 512),
        input_ids=dict(path=(own / "node_ids.npy").as_posix(), max_bytes=n * 44 + 512),
        graph_complete=dict(path=(graph / "complete.json").as_posix(), max_bytes=65536),
        full_basis=dict(path=(graph / "node_basis.npy").as_posix(), max_bytes=n * n * 8 + 512),
        analysis_center=dict(path=(graph / "analysis_center_z.npy").as_posix(), max_bytes=n * 8 + 512),
        graph_ids=dict(path=(graph / "node_ids.npy").as_posix(), max_bytes=n * 44 + 512),
        guidance_complete=dict(path=(guide / "complete.json").as_posix(), max_bytes=32768),
        ranking=dict(path=(guide / "ranking.npy").as_posix(), max_bytes=n * 8 + 512),
        ranked_ids=dict(path=(guide / "ranked_node_ids.npy").as_posix(), max_bytes=n * 44 + 512),
        original_score_math=dict(path=SCORING.as_posix(), max_bytes=16384),
        original_grid_math=dict(path=GRID.as_posix(), max_bytes=32768, existing_observed_size=19565))


def load_math():
    modules = []
    for name, path in (("_epa2022_original_energy", SCORING), ("_epa2022_original_request_grid", GRID)):
        spec = importlib.util.spec_from_file_location(name, Path(path))
        module = importlib.util.module_from_spec(spec); sys.modules[name] = module; spec.loader.exec_module(module)
        modules.append(module)
    return modules[0], modules[1]


def validate_records(case, source, manifest, graph, guidance):
    target = specification(case); n, k = target["N"], target["K_op"]
    by_case = {row.get("case"): row for row in source.get("cases", [])}
    own = by_case.get(case, {}); summary = graph.get("summary", {})
    seed, definition = guidance.get("ranking_summary", {}), guidance.get("source_definition", {})
    if ((source.get("schema"), source.get("scheduler_task_id"), source.get("state")) !=
            (INPUT_NAME, "t28622", "FIXED_PRIMARY88101_2022_INPUTS_PUBLISHED_ONLY")
            or len(source.get("cases", [])) != 2 or set(by_case) != set(CASES)
            or source.get("same_key_hour_overwrites") != 0 or source.get("future_archives_opened") is not False
            or source.get("selection_or_parameters_refitted") is not False
            or (own.get("N"), own.get("K_op"), own.get("validation_rows"), own.get("raw_observed_count")) !=
                (n, k, 8760, target["observed_count"])
            or manifest.get("schema") != INPUT_NAME or manifest.get("summary") != own
            or manifest.get("raw_mask_is_scoring_truth") is not True or manifest.get("fitting_parameters_reused") is not True
            or manifest.get("validation_station_or_POC_screening") is not False
            or (graph.get("schema"), graph.get("scheduler_task_id"), graph.get("case"), graph.get("scale_id"), graph.get("view")) !=
                (target["graph_name"], target["graph_task"], case, target["scale_id"], "full_training")
            or graph.get("state") != "TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY"
            or graph.get("boundary_task_id") != target["boundary_task"]
            or (summary.get("physical_node_count"), summary.get("K_op")) != (n, k)
            or (guidance.get("schema"), guidance.get("scheduler_task_id"), guidance.get("case"), guidance.get("scale_id")) !=
                (target["guidance_name"], target["ranking_task"], case, target["scale_id"])
            or (definition.get("graph_task"), definition.get("boundary_task"), definition.get("N"), definition.get("K_op")) !=
                (target["graph_task"], target["boundary_task"], n, k)
            or (seed.get("N"), seed.get("K_op"), seed.get("full_column_rank_at_K_op"), seed.get("complete_permutation")) !=
                (n, k, True, True)
            or seed.get("all_budgets_use_prefix_of_this_one_ranking") is not True
            or seed.get("mandatory_nodes") != [] or seed.get("reserved_nodes") != []
            or not all(math.isfinite(seed.get(key, math.nan)) and seed[key] > 0 for key in
                ("minimum_singular_value_at_K_op", "maximum_singular_value_at_K_op", "condition_number_at_K_op"))):
        raise RuntimeError("accepted fixed input/graph/guidance cohort or original K-prefix evidence differs")
    return own, seed


def validate_axes(case, ids, graph_ids, ranking, ranked_ids, ticks, *, np):
    n = CASES[case]["N"]
    if (any(value.dtype != np.dtype("U11") or value.shape != (n,) for value in (ids, graph_ids, ranked_ids))
            or len(np.unique(ids)) != n or not np.array_equal(ids, graph_ids)
            or ranking.dtype != np.int64 or ranking.shape != (n,) or not np.array_equal(np.sort(ranking), np.arange(n))
            or not np.array_equal(ranked_ids, graph_ids[ranking])
            or ticks.dtype != np.int64 or ticks.shape != (8760,)
            or ticks[0] != int(np.datetime64("2022-01-01T00", "us").astype(np.int64))
            or ticks[-1] != int(np.datetime64("2022-12-31T23", "us").astype(np.int64))
            or not np.all(np.diff(ticks) == 3600000000)):
        raise RuntimeError("fixed original physical/ranking axis or2022 hourly GMT calendar differs")


def read_inputs(case, *, np):
    paths = source_inputs(case)
    read = lambda role: json.loads(Path(paths[role]["path"]).read_text(encoding="utf-8"))
    source, manifest, graph, guidance = (read(role) for role in ("input_complete", "input_manifest", "graph_complete", "guidance_complete"))
    own, seed = validate_records(case, source, manifest, graph, guidance)
    arrays = {role: np.load(Path(paths[role]["path"]), mmap_mode="r", allow_pickle=False) for role in
        ("validation_z", "raw_observed", "timestamps", "input_ids", "full_basis", "analysis_center", "graph_ids", "ranking", "ranked_ids")}
    validate_axes(case, *(arrays[role] for role in ("input_ids", "graph_ids", "ranking", "ranked_ids", "timestamps")), np=np)
    n = CASES[case]["N"]
    for role, filename, shape, dtype, record in (
        ("validation_z", "validation_model_coordinate_z.npy", [8760, n], "float64", own),
        ("raw_observed", "validation_observed.npy", [8760, n], "bool", own),
        ("full_basis", "node_basis.npy", [n, n], "float64", graph),
        ("analysis_center", "analysis_center_z.npy", [n], "float64", graph)):
        value = arrays[role]
        if (list(value.shape) != shape or str(value.dtype) != dtype
                or record.get("artifacts", {}).get(filename) != dict(shape=shape, dtype=dtype)):
            raise RuntimeError("own accepted input/basis/center array declaration differs")
    if int(arrays["raw_observed"].sum()) != CASES[case]["observed_count"]:
        raise RuntimeError("new raw availability disagrees with the accepted input mask summary")
    return arrays, seed


def availability_summary(mask, ranking, k, budgets, *, np):
    if (mask.dtype != np.bool_ or mask.ndim != 2 or ranking.dtype != np.int64
            or ranking.shape != (mask.shape[1],) or not np.array_equal(np.sort(ranking), np.arange(mask.shape[1]))
            or not 1 <= k <= mask.shape[1] or budgets != sorted(set(budgets))
            or any(type(m) is not int or not 1 <= m <= k or m >= mask.shape[1] for m in budgets)):
        raise RuntimeError("actual mask/original-prefix availability axes differ")
    counts = np.cumsum(mask[:, ranking], axis=1, dtype=np.int64)
    k_prefix_available = counts[:, k - 1] == k
    rows, result = len(mask), []
    for m in budgets:
        observed = counts[:, m - 1]
        count_pass = observed >= k
        witnessed = k_prefix_available if m == k else np.zeros(rows, dtype=bool)
        result.append(dict(sensor_budget=m, physical_ranking_capacity=mask.shape[1],
            available_observations_minimum=int(observed.min()), available_observations_mean=float(observed.mean()),
            available_observations_maximum=int(observed.max()), all_selected_available_hours=int((observed == m).sum()),
            count_below_K_necessary_condition_failed_hours=int((~count_pass).sum()),
            count_at_least_K_hours=int(count_pass.sum()),
            accepted_K_prefix_fully_available_witness_hours=int(witnessed.sum()),
            count_pass_but_pattern_rank_not_measured_hours=int((count_pass & ~witnessed).sum()),
            evaluated_hours=rows, pattern_SVD_or_rcond_computed=False,
            final_service_or_sentinel_budget_approved=False))
    return result


def physical_requests(grid, n, k):
    budgets, requests = grid.original_grid(n, k, n)
    reported = []
    for original in requests:
        row = dict(original)
        available = row.pop("status") == "available"
        reason = row.pop("unavailable_reason")
        if reason == "above_deployable_capacity": reason = "above_physical_ranking_capacity"
        row.update(status="physically_representable_prefix" if available else "unavailable_original_request",
            unavailable_reason=reason, final_service_or_sentinel_approval=False)
        reported.append(row)
    return budgets, reported


def write_json(path, value):
    body = json.dumps(value, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n"
    if len(body) > 32768: raise RuntimeError("small transfer/availability result exceeds32KiB")
    with path.open("xb") as stream: stream.write(body)


def publish(case, *, np, scoring, grid, task, node, resources):
    target = specification(case); arrays, seed = read_inputs(case, np=np)
    score = scoring.score_fixed_subspace(arrays["validation_z"], arrays["full_basis"], arrays["analysis_center"],
        arrays["raw_observed"], rank=target["K_op"])
    budgets, requests = physical_requests(grid, target["N"], target["K_op"])
    availability = availability_summary(arrays["raw_observed"], arrays["ranking"], target["K_op"], budgets, np=np)
    result = dict(schema=NAME, state="FIXED_2022_OPERATIONAL_TRANSFER_AND_RAW_AVAILABILITY_PUBLISHED_ONLY",
        case=case, scheduler_task_id=task, node=node, uid=1004, gid=1008, target=target,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__), start_resources=resources,
        fixed_subspace_operational_energy=score, original_request_grid=requests, raw_availability_by_prefix=availability,
        original_K_prefix_evidence=dict(source=(PurePosixPath(target["guidance"]) / "complete.json").as_posix(),
            task_id=target["ranking_task"], full_column_rank_at_K_op=seed["full_column_rank_at_K_op"],
            minimum_singular_value_at_K_op=seed["minimum_singular_value_at_K_op"],
            maximum_singular_value_at_K_op=seed["maximum_singular_value_at_K_op"],
            condition_number_at_K_op=seed["condition_number_at_K_op"], recomputed=False),
        rank_interpretation="count<K is necessary-condition failure; fully observed original K-prefix reuses its accepted witness; all other count-pass patterns have unmeasured rank/noise gain",
        scoring_truth_or_reconstruction_error_claimed=False, physical_capacity_is_final_service_capacity=False,
        original_graph_basis_K_analysis_center_or_ranking_changed=False, raw_archive_or_PM25_bodies_read=False,
        static_K_prefix_SVD_repeated=False, time_pattern_SVD_run=False, future_read=False,
        controls_or_decoder_or_service_selection_run=False, scientific_acceptance=False)
    output = Path(target["output"]); output.mkdir(parents=True)
    write_json(output / "complete.json", result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=tuple(CASES), required=True); parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", target=specification(args.case)))); return 0
    if json.loads(Path(SNAPSHOT / (NAME + ".json")).read_text(encoding="utf-8")) != binding_definition():
        raise RuntimeError("fixed two-case transfer/availability work definition differs")
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm compute/source/runtime/BLAS1 context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES // 1024 or affinity < 1: raise RuntimeError("transfer/availability needs1CPU and4GiB actual memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("original numerical runtime differs")
    scoring, grid = load_math()
    result = publish(args.case, np=np, scoring=scoring, grid=grid, task=task, node=node,
        resources=dict(mem_available_kib=memory, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True)
    return 0


if __name__ == "__main__": raise SystemExit(main())
