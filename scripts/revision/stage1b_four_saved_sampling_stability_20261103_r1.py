"""Only missing original-grid sampling diagnostics; no graph, basis or rank refit."""
from __future__ import annotations
import argparse
from fractions import Fraction
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1b_four_saved_sampling_stability_20261103_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
NODES = tuple("node%03d" % i for i in range(1, 7))
MEMORY_BYTES = 4 * 1024**3
Q = ("0.02", "0.05", "0.10", "0.15", "0.20", "0.30", "0.50", "0.70")
RATIOS = ("0.5", "0.75", "1", "1.25", "1.5", "2", "3", "4")
RANK_NAME = "stage1b_full_training_complete_ranking_20261020_r1"
RCOND_MIN, SEED_MIN = 1e-10, 1e-12
CASES = {
    "pems_l0": dict(N=303, K=23, scale_id="pems_d4_us101_L0", graph_task="t8513", ranking_task="t11466",
        graph="stage1b_pems_l0_training_graph_20261018_r1__full_training", graph_schema="stage1b_pems_l0_training_graph_20261018_r1",
        boundary="stage1b_pems_d4_us101_training_boundary_20261018_r1/full_training", axis="detector_ids.npy", axis_dtype="int64",
        model_coordinate="original_filled_log1p_flow", minimum_seed_singular_value=0.22189882475639647, seed_condition_number=1.8418776951825935,
        candidates=[29, 30, 35, 45, 46, 61, 69, 91, 92, 152, 212]),
    "eea_l0": dict(N=146, K=103, scale_id="eea_hourly_pm25_germany_L0", graph_task="t7273", ranking_task="t11468",
        graph="stage1b_eea_air_graph_20261017_r1__full_training", graph_schema="stage1b_eea_air_training_graph_20261017_r1",
        boundary="stage1b_eea_germany_calendar_boundary_20261017_r1/full_training", axis="node_ids.npy", axis_dtype="<U7",
        model_coordinate="original_filled_pm25_z", minimum_seed_singular_value=0.14919655991111275, seed_condition_number=6.702567409032576,
        candidates=[129]),
    "webtris_l0": dict(N=743, K=123, scale_id="webtris_m25_L0", graph_task="t8397", ranking_task="t11469",
        graph="stage1b_webtris_traffic_graph_20261018_r1__full_training", graph_schema="stage1b_webtris_traffic_training_graph_20261018_r1",
        boundary="stage1b_webtris_m25_training_boundary_20261017_r1/full_training", axis="node_ids.npy", axis_dtype="<U5",
        model_coordinate="original_filled_centered_log1p_volume", minimum_seed_singular_value=0.16669800751466615, seed_condition_number=5.654173041675061,
        candidates=[149, 154, 185, 223, 246, 369, 372, 492, 520]),
    "simbench_l0": dict(N=1942, K=81, scale_id="simbench_power_L0",
        guidance="stage2_simbench_power_l0_guidance_deployment_formal_20260913_r2", guidance_schema="stage2_simbench_power_l0_stage1_guidance_v1",
        axis_dtype="int64", model_coordinate="original_training_standardized_voltage_pu_z",
        minimum_seed_singular_value=0.09562241910215251, seed_condition_number=10.457798593567375,
        candidates=[97, 101, 122, 162, 194, 243, 291, 324, 388, 583, 971, 1359]),
}


def specification(case):
    return dict(case=case, **CASES[case], deployable_capacity=CASES[case]["N"],
        output=(OUTPUT / case).as_posix(), view="full_training" if case != "simbench_l0" else "deployment_all_train",
        original_K_point_reused_not_recomputed=True, original_mandatory_nodes=[], original_reserved_nodes=[])


def binding_definition():
    return dict(schema=NAME, root=ROOT.as_posix(), cases={case: specification(case) for case in CASES},
        original_budget_rule=dict(q=list(Q), n_s_over_K=list(RATIOS), rounding="floor(exact_decimal_x+0.5)",
            requests_above_capacity="unavailable_not_clipped", dense_reference_added=False),
        execution=dict(cpu_cores=1, ram_mib=4096, virtual_limit_bytes=MEMORY_BYTES, timeout_seconds=600,
            blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        numerical_thresholds=dict(original_strict_rcond_min=RCOND_MIN, original_seed_min=SEED_MIN),
        excluded_cases_and_reasons=dict(pems_l1="reuse_accepted_6_identified_10_unavailable_and_pattern_rcond_no_new_evaluation",
            epa_l0="original_grid_only_K_can_be_full_column_rank_K_point_already_saved",
            tamu_load="original_grid_only_K_can_be_full_column_rank_K_point_already_saved",
            epa_primary88101_l1="original_grid_only_K_can_be_full_column_rank_K_point_already_saved",
            epa_primary88101_l2="original_grid_only_K_can_be_full_column_rank_K_point_already_saved"),
        scientific_scope="all_sensors_in_prefix_available_model_coordinate_sampling_only_no_observations_or_faults",
        original_K_sampling_diagnostics_repeated=False, graph_spectrum_ranking_K_refit=False)


def source_inputs(case):
    item = CASES[case]
    if case == "simbench_l0":
        base = ROOT / "data" / item["guidance"]
        return dict(guidance_manifest=dict(path=(base / "manifest.json").as_posix(), max_bytes=65536),
            guidance_arrays=dict(path=(base / "guidance.npz").as_posix(), max_bytes=8 * 1024**2),
            ranking=dict(path=(base / "ranking.npy").as_posix(), max_bytes=item["N"] * 8 + 65536))
    graph, rank = ROOT / "data" / item["graph"], ROOT / "data" / (RANK_NAME + "__" + case)
    size = 8 if item["axis_dtype"] == "int64" else int(item["axis_dtype"][2:]) * 4
    return dict(graph_complete=dict(path=(graph / "complete.json").as_posix(), max_bytes=65536),
        ranking_complete=dict(path=(rank / "complete.json").as_posix(), max_bytes=65536),
        basis=dict(path=(graph / "node_basis.npy").as_posix(), max_bytes=item["N"]**2 * 8 + 65536),
        physical_ids=dict(path=(graph / item["axis"]).as_posix(), max_bytes=item["N"] * size + 65536),
        ranking=dict(path=(rank / "ranking.npy").as_posix(), max_bytes=item["N"] * 8 + 65536),
        ranked_physical_ids=dict(path=(rank / "ranked_node_ids.npy").as_posix(), max_bytes=item["N"] * size + 65536))


def original_grid(n, k, capacity):
    """Only the fixed decimal grids, integer union and explicit unavailable requests."""
    points, requests = set(), []
    for family, values, scale in (("q", Q, n), ("n_s_over_K", RATIOS, k)):
        for value in values:
            raw = Fraction(value) * scale
            rounded = (2 * raw.numerator + raw.denominator) // (2 * raw.denominator)
            reason = "below_one_sensor" if rounded < 1 else "above_deployable_capacity" if rounded > capacity else "no_remaining_reconstruction_target" if rounded >= n else None
            requests.append(dict(family=family, requested_value=value, rounded_budget=rounded,
                status="available" if reason is None else "unavailable", unavailable_reason=reason))
            if reason is None:
                points.add(rounded)
    return sorted(points), requests


def validate_seed(case, seed):
    item = CASES[case]
    if (seed.get("full_column_rank_at_K_op") is not True
            or seed.get("minimum_singular_value_at_K_op") != item["minimum_seed_singular_value"]
            or seed.get("condition_number_at_K_op") != item["seed_condition_number"]
            or not math.isfinite(seed.get("maximum_singular_value_at_K_op", math.nan))):
        raise RuntimeError("original accepted K-prefix scalar source differs")


def read_inputs(case, np):
    item, inputs = CASES[case], source_inputs(case)
    read = lambda role: json.loads(Path(inputs[role]["path"]).read_text(encoding="utf-8"))
    if case == "simbench_l0":
        record = read("guidance_manifest"); placement = record.get("detector_placement", {})
        ranking_record, spectral = placement.get("ranking_manifest", {}), record.get("spectral_analysis", {})
        if (record.get("schema") != item["guidance_schema"] or record.get("scale_id") != item["scale_id"]
                or record.get("graph_artifact", {}).get("mode") != "deployment_all_train"
                or spectral.get("K_op") != item["K"] or spectral.get("complete_spectrum") is not True or spectral.get("resolved") is not True
                or placement.get("deployable_capacity") != item["N"]
                or ranking_record.get("basis", {}).get("node_count") != item["N"] or ranking_record.get("basis", {}).get("K_op") != item["K"]
                or ranking_record.get("node_policy", {}).get("mandatory_nodes") != [] or ranking_record.get("node_policy", {}).get("reserved_nodes") != []
                or ranking_record.get("ranking", {}).get("complete_permutation") is not True):
            raise RuntimeError("accepted original SimBench deployment guidance differs")
        seed = ranking_record["coverage"]
        declared = record.get("artifacts", {}).get("guidance.npz", {}).get("arrays", {})
        if any(declared.get(name) != dict(shape=shape, dtype=dtype) for name, shape, dtype in (
                ("low_frequency_basis", [item["N"], item["K"]], "float64"), ("bus_ids", [item["N"]], "int64"),
                ("complete_ranking", [item["N"]], "int64"), ("ranked_bus_ids", [item["N"]], "int64"))):
            raise RuntimeError("original SimBench guidance declaration differs")
        with np.load(inputs["guidance_arrays"]["path"], allow_pickle=False) as archive:
            basis, ids = archive["low_frequency_basis"], archive["bus_ids"]
            saved_ranking, ranked_ids = archive["complete_ranking"], archive["ranked_bus_ids"]
        ranking = np.load(inputs["ranking"]["path"], allow_pickle=False)
        if not np.array_equal(ranking, saved_ranking):
            raise RuntimeError("original SimBench saved ranking join differs")
    else:
        graph, record = read("graph_complete"), read("ranking_complete")
        summary = graph.get("summary", {}); seed = record.get("summary", {})
        if (graph.get("schema") != item["graph_schema"] or graph.get("scheduler_task_id") != item["graph_task"]
                or graph.get("state") != "TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY"
                or graph.get("scale_id") != item["scale_id"] or graph.get("view") != "full_training"
                or (summary.get("physical_node_count"), summary.get("K_op")) != (item["N"], item["K"])
                or summary.get("complete_spectrum") is not True or summary.get("resolved") is not True
                or graph.get("held_block_read") is not False or graph.get("validation_or_future_read") is not False
                or record.get("schema") != RANK_NAME or record.get("state") != "FULL_TRAINING_COMPLETE_ROW_RANKING_PUBLISHED_ONLY"
                or record.get("case") != case or record.get("scale_id") != item["scale_id"] or record.get("view") != "full_training"
                or record.get("scheduler_task_id") != item["ranking_task"] or record.get("original_graph_task") != item["graph_task"]
                or record.get("original_graph_complete") != inputs["graph_complete"]["path"]
                or record.get("inputs", {}).get("accepted_full_basis") != inputs["basis"]["path"]
                or record.get("inputs", {}).get("original_node_axis") != inputs["physical_ids"]["path"]
                or (seed.get("N"), seed.get("K_op"), seed.get("deployable_capacity")) != (item["N"], item["K"], item["N"])
                or seed.get("complete_permutation") is not True or seed.get("mandatory_nodes") != [] or seed.get("reserved_nodes") != []
                or record.get("full_ranking_computations") != 1 or record.get("ranking_rebuilt_for_verification") is not False):
            raise RuntimeError("own accepted full-training graph/ranking lineage differs")
        if (graph.get("artifacts", {}).get("node_basis.npy") != dict(shape=[item["N"], item["N"]], dtype="float64")
                or graph.get("artifacts", {}).get(item["axis"]) != dict(shape=[item["N"]], dtype=item["axis_dtype"])):
            raise RuntimeError("saved original basis/physical-axis declaration differs")
        full_basis = np.load(inputs["basis"]["path"], mmap_mode="r", allow_pickle=False)
        if full_basis.shape != (item["N"], item["N"]) or full_basis.dtype != np.float64:
            raise RuntimeError("saved original full basis header differs")
        basis = full_basis[:, :item["K"]]
        ids = np.load(inputs["physical_ids"]["path"], allow_pickle=False)
        ranking = np.load(inputs["ranking"]["path"], allow_pickle=False)
        ranked_ids = np.load(inputs["ranked_physical_ids"]["path"], allow_pickle=False)
    validate_seed(case, seed)
    if (basis.shape != (item["N"], item["K"]) or basis.dtype != np.float64
            or ids.shape != (item["N"],) or str(ids.dtype) != item["axis_dtype"] or len(np.unique(ids)) != item["N"]
            or ranking.shape != (item["N"],) or ranking.dtype != np.int64 or not np.array_equal(np.sort(ranking), np.arange(item["N"]))
            or ranked_ids.dtype != ids.dtype or not np.array_equal(ranked_ids, ids[ranking])):
        raise RuntimeError("saved original basis/ranking/physical-axis join differs")
    return basis, ranking, seed


def point_from_singular_values(m, k, minimum, maximum, source):
    usable = bool(minimum > SEED_MIN and maximum > 0 and minimum / maximum >= RCOND_MIN)
    gain = 1.0 / minimum if minimum > 0 else None
    condition = maximum / minimum if minimum > 0 else None
    if any(value is not None and not math.isfinite(value) for value in (minimum, maximum, gain, condition)):
        raise ValueError("sampling diagnostic is nonfinite")
    return dict(sensor_count=m, K=k, source=source, sigma_min_column_rank=minimum, sigma_max=maximum,
        condition_number=condition, sampled_basis_rcond=minimum / maximum if maximum > 0 else 0.0,
        strict_numerical_gate_passed=usable, strict_status="identifiable_no_fault_model_space" if usable else "numerical_sampling_hold",
        noise_amplification_bound_model_coordinate=gain, spectral_tail_bound_multiplier=1.0 + gain if gain is not None else None,
        unbounded_noise_amplification=minimum <= 0, reconstruction_performed=False)


def new_prefix_point(basis, ranking, m, *, np):
    k = basis.shape[1]
    if m < k:
        return dict(sensor_count=m, K=k, source="dimension_argument_no_SVD", sigma_min_column_rank=0.0,
            sigma_max=None, condition_number=None, sampled_basis_rcond=0.0, strict_numerical_gate_passed=False,
            strict_status="unidentifiable_below_K", noise_amplification_bound_model_coordinate=None,
            spectral_tail_bound_multiplier=None, unbounded_noise_amplification=True, reconstruction_performed=False)
    singular = np.linalg.svd(basis[ranking[:m], :], compute_uv=False)
    return point_from_singular_values(m, k, float(singular[-1]), float(singular[0]), "new_original_grid_prefix_SVD")


def profile(case, basis, ranking, seed, *, np):
    item = CASES[case]; budgets, requests = original_grid(item["N"], item["K"], item["N"])
    if [m for m in budgets if m > item["K"]] != item["candidates"]:
        raise RuntimeError("candidate prefixes differ from the unchanged original integer grid")
    points = []
    for m in budgets:
        if m == item["K"]:
            point = point_from_singular_values(m, item["K"], seed["minimum_singular_value_at_K_op"],
                seed["maximum_singular_value_at_K_op"], "original_accepted_K_prefix_scalar_reused_no_SVD")
            point["condition_number"] = seed["condition_number_at_K_op"]
        else:
            point = new_prefix_point(basis, ranking, m, np=np)
        points.append(point)
    return dict(original_budget_requests=requests, available_integer_budgets=budgets, sampling_points=points,
        newly_calculated_prefixes=list(item["candidates"]), new_prefix_SVD_count=len(item["candidates"]),
        original_K_point_reused_not_recomputed=True, below_K_numeric_SVD_count=0,
        all_new_prefixes_numerically_identifiable=all(p["strict_numerical_gate_passed"] for p in points if p["sensor_count"] > item["K"]),
        no_fault_complete_prefix_assumption=True, actual_missingness_or_failure_masks_evaluated=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--case", choices=tuple(CASES), required=True)
    parser.add_argument("--write", action="store_true"); args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", target=specification(args.case)))); return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm compute-node/source/runtime required")
    if json.loads(Path(SNAPSHOT / (NAME + ".json")).read_text(encoding="utf-8")) != binding_definition():
        raise RuntimeError("fixed four-case original-grid work order differs")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES // 1024 or affinity < 1:
        raise RuntimeError("sampling diagnostics need one CPU and4GiB actual memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("original numerical runtime differs")
    output = Path(specification(args.case)["output"]); output.mkdir(parents=True, exist_ok=False)
    basis, ranking, seed = read_inputs(args.case, np)
    report = profile(args.case, basis, ranking, seed, np=np)
    report.update(schema=NAME, state="SAVED_TRAINING_PREFIX_SAMPLING_DIAGNOSTICS_PUBLISHED_ONLY", target=specification(args.case),
        scheduler_task_id=task, node=node, uid=1004, gid=1008, original_sources=source_inputs(args.case),
        reused_original_K_prefix_scalars=seed, runtime=dict(python=sys.version.split()[0], numpy=np.__version__),
        start_resources=dict(mem_available_kib=memory, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES),
        graph_refit=False, eigensolve_run=False, ranking_rebuilt=False, original_K_reselected=False,
        original_residual_or_Gram_validation_repeated=False, observations_held_validation_future_arrays_read=False,
        hashes_computed=False, fault_or_noise_injection_experiment=False, scientific_acceptance=False,
        limits="Only Euclidean model-coordinate noise bound1/sigma_min and tail coefficient1+1/sigma_min for the saved subspace with all prefix sensors available. Not physical-unit error, actual missingness/fault robustness, reconstruction-service accuracy, detector quantity or full Stage1B. BelowK strict nonidentifiability does not exclude approximate decoders.")
    body = (json.dumps(report, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    if len(body) > 32768:
        raise RuntimeError("sampling complete exceeds32KiB")
    with (output / "complete.json").open("xb") as stream:
        stream.write(body)
    print(body.decode("utf-8"), end="", flush=True); return 0


if __name__ == "__main__":
    raise SystemExit(main())
