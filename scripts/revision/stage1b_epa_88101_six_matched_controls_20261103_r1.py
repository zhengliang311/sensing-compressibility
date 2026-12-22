"""Six own-fit EPA same-K physical/random comparisons; accepted main scores reused."""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import socket
import sys

NAME = "stage1b_epa_88101_six_matched_controls_20261103_r1"
ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
CONTROL_SOURCE = ROOT / "code_snapshots/stage1b_fixed_basis_paired_controls_20261018_r1/stage1b_fixed_basis_paired_controls_20261018.py"
BOUNDARY_NAME = "stage1b_epa_88101_boundaries_20261101_r2"
GRAPH_NAME = "stage1b_epa_88101_seven_training_graphs_20261102_r1"
PRIMARY_NAME = "stage1b_epa_88101_six_fixed_basis_held_20261102_r1"
NODES = tuple("node%03d" % i for i in range(1, 7))
MEMORY_BYTES = 4 * 1024**3
# N, K, fitting rows, held rows, graph task, boundary task, primary task,
# raw observed count, original numerator, original complete denominator, original fraction, family, fold.
CASES = {
    "L1__train2018_hold2019": (102, 85, 8760, 8760, "t26957", "t26117", "t26968", 823806, 475840.23243902, 528952.6075846658, 0.8995895390549815, 5, 0),
    "L1__train2018_2019_hold2020": (95, 80, 17520, 8784, "t26958", "t26118", "t26969", 761757, 3106717.3150675376, 3337055.29138855, 0.9309756787921939, 5, 1),
    "L1__train2018_2020_hold2021": (84, 69, 26304, 8760, "t26959", "t26119", "t26970", 679775, 569426.0116324135, 626701.9617087325, 0.9086073547302238, 5, 2),
    "L2__train2018_hold2019": (412, 362, 8760, 8760, "t26961", "t26121", "t26971", 3309599, 3160630.6234448245, 3416123.2159825177, 0.9252097841956176, 6, 0),
    "L2__train2018_2019_hold2020": (371, 327, 17520, 8784, "t26962", "t26122", "t26972", 2997404, 6109184.22656456, 6512155.5315491045, 0.938120135025601, 6, 1),
    "L2__train2018_2020_hold2021": (335, 295, 26304, 8760, "t26963", "t26123", "t26973", 2756659, 5169754.873670308, 5575683.158704333, 0.9271966728596619, 6, 2),
}
ACCEPTANCE = dict(main="logs/stage1b_epa_88101_six_held_primary_main_acceptance_20261102_r1.json",
    independent="logs/stage1b_epa_88101_six_held_primary_independent_acceptance_20261102_r1.json",
    coordinates="configs/stage1b_epa_88101_six_matched_control_coordinates_20261102_r1.json")


def specification(case):
    n, k, fit, held, graph, boundary, primary, observed, numerator, denominator, fraction, family, fold = CASES[case]
    scale, view = case.split("__")
    first = 1514764800000000 + fit * 3600000000
    return dict(case=case, scale_id="epa_hourly_pm25_west_us_L1" if scale == "L1" else "epa_hourly_pm25_us_L2",
        view=view, N=n, K_op=k, fitting_rows=fit, held_rows=held, graph_task=graph, boundary_task=boundary,
        primary_task=primary, family_index=family, fold_index=fold, held_observed_count=observed,
        held_first_timestamp_us=first, held_last_timestamp_us=first + (held - 1) * 3600000000,
        accepted_main_numerator=numerator, accepted_full_held_denominator=denominator, accepted_main_fraction=fraction,
        output=(OUTPUT / case).as_posix())


def paths_for(case):
    return dict(boundary=(ROOT / "data" / (BOUNDARY_NAME + "__" + case)).as_posix(),
        graph=(ROOT / "data" / GRAPH_NAME / case).as_posix(),
        primary=(ROOT / "data" / PRIMARY_NAME / case / "complete.json").as_posix(),
        output=(OUTPUT / case).as_posix())


def binding_definition():
    return dict(schema=NAME, root=ROOT.as_posix(), original_control_math=CONTROL_SOURCE.as_posix(),
        acceptance_records=ACCEPTANCE, root_seed=20261018, replicate_indices=list(range(99)),
        cases={case: specification(case) for case in CASES},
        execution=dict(cpu_cores=1, ram_mib=4096, virtual_limit_bytes=MEMORY_BYTES, timeout_seconds=7200,
            blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        mask_role="coverage_only_not_filled_values_as_truth", scientific_object="same_K_same_complete_held_operational_filled_z_energy_denominator",
        main_basis_or_score_recomputed=False, folds_pooled_as_independent_networks=False)


def input_specs(case):
    target, paths = specification(case), paths_for(case)
    n, rows = target["N"], target["held_rows"]
    return dict(held=("held_training_model_input_z.npy", paths["boundary"], [rows, n], "float64"),
        ticks=("held_training_timestamps_us.npy", paths["boundary"], [rows], "int64"),
        boundary_ids=("node_ids.npy", paths["boundary"], [n], "<U11"),
        graph_ids=("node_ids.npy", paths["graph"], [n], "<U11"),
        center=("analysis_center_z.npy", paths["graph"], [n], "float64"),
        values=("eigenvalues.npy", paths["graph"], [n], "float64"),
        basis=("node_basis.npy", paths["graph"], [n, n], "float64"))


def source_inputs(case):
    """Fixed necessary worker inputs for installation/admission visibility only."""
    paths = paths_for(case)
    sizes = {"float64": 8, "int64": 8, "<U11": 44}
    inputs = {role: dict(path=(Path(directory) / name).as_posix(), max_bytes=math.prod(shape) * sizes[dtype] + 65536)
        for role, (name, directory, shape, dtype) in input_specs(case).items()}
    inputs.update(physical=dict(path=(Path(paths["graph"]) / "W_dist.npz").as_posix(), max_bytes=8 * 1024**2),
        graph_complete=dict(path=(Path(paths["graph"]) / "complete.json").as_posix(), max_bytes=65536),
        boundary_manifest=dict(path=(Path(paths["boundary"]) / "manifest.json").as_posix(), max_bytes=65536),
        primary_complete=dict(path=paths["primary"], max_bytes=65536),
        original_math=dict(path=CONTROL_SOURCE.as_posix(), max_bytes=65536))
    return inputs


def validate_metadata(case, graph, boundary, primary):
    target, paths = specification(case), paths_for(case)
    summary, cohort = boundary.get("summary", {}), boundary.get("training_cohort_definition", {})
    if ((graph.get("schema"), graph.get("scheduler_task_id"), graph.get("case"), graph.get("view"), graph.get("scale_id"))
            != (GRAPH_NAME, target["graph_task"], case, target["view"], target["scale_id"])
            or graph.get("source_view") != paths["boundary"] or graph.get("boundary_task_id") != target["boundary_task"]
            or graph.get("state") != "TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY"
            or (graph.get("summary", {}).get("physical_node_count"), graph.get("summary", {}).get("K_op")) != (target["N"], target["K_op"])
            or graph.get("summary", {}).get("complete_spectrum") is not True or graph.get("summary", {}).get("resolved") is not True
            or graph.get("held_block_read") is not False or graph.get("validation_or_future_read") is not False
            or boundary.get("schema") != BOUNDARY_NAME or boundary.get("scale_id") != target["scale_id"]
            or boundary.get("source_task_id") != "t24652" or boundary.get("source_unit") != "Micrograms/cubic meter (LC)"
            or (cohort.get("primary_parameter"), cohort.get("fitting_view")) != ("88101", target["view"])
            or boundary.get("validation_or_future_read") is not False
            or tuple(summary.get(key) for key in ("case", "retained_stations", "train_rows", "held_rows", "held_first_timestamp_us", "held_last_timestamp_us", "held_observed_count"))
            != tuple(target[key] for key in ("case", "N", "fitting_rows", "held_rows", "held_first_timestamp_us", "held_last_timestamp_us", "held_observed_count"))):
        raise RuntimeError("own-fit accepted graph and boundary identity differ")
    old_target = primary.get("target", {})
    if (primary.get("schema") != PRIMARY_NAME or primary.get("state") != "FIXED_BASIS_HELD_OPERATIONAL_INPUT_DIAGNOSTIC_PUBLISHED_ONLY"
            or primary.get("scheduler_task_id") != target["primary_task"]
            or (primary.get("original_fitting_graph_task"), primary.get("original_boundary_task")) != (target["graph_task"], target["boundary_task"])
            or any(old_target.get(key) != target[key] for key in ("case", "scale_id", "view", "N", "K_op", "fitting_rows", "held_rows", "held_first_timestamp_us", "held_last_timestamp_us", "held_observed_count"))
            or any(old_target.get(key) != paths[key] for key in ("boundary", "graph"))
            or (primary.get("physical_nodes"), primary.get("fixed_K"), primary.get("held_rows")) != (target["N"], target["K_op"], target["held_rows"])
            or (primary.get("captured_operational_input_energy"), primary.get("held_operational_input_energy"), primary.get("captured_fraction_at_fixed_K"))
            != (target["accepted_main_numerator"], target["accepted_full_held_denominator"], target["accepted_main_fraction"])
            or primary.get("observed_coverage", {}).get("count") != target["held_observed_count"]
            or primary.get("mask_role") != "coverage_only_not_filled_values_as_truth"
            or primary.get("denominator") != "full_held_operational_input_energy_not_energy_in_supplied_modes"
            or any(primary.get(key) is not False for key in ("basis_refit", "K_reselected", "held_mean_reestimated", "validation_or_future_read", "matched_controls_run"))):
        raise RuntimeError("accepted sole primary task, original numerator or complete denominator differs")


def read_inputs(case, np, sp):
    paths, target = paths_for(case), specification(case)
    graph = json.loads((Path(paths["graph"]) / "complete.json").read_text(encoding="utf-8"))
    boundary = json.loads((Path(paths["boundary"]) / "manifest.json").read_text(encoding="utf-8"))
    primary = json.loads(Path(paths["primary"]).read_text(encoding="utf-8"))
    validate_metadata(case, graph, boundary, primary)
    arrays = {}
    for role, (name, directory, shape, dtype) in input_specs(case).items():
        record = (boundary if role in ("held", "ticks", "boundary_ids") else graph).get("artifacts", {}).get(name)
        value = np.load(Path(directory) / name, mmap_mode="r", allow_pickle=False)
        if record != dict(shape=shape, dtype=dtype) or list(value.shape) != shape or str(value.dtype) != dtype:
            raise RuntimeError("new controls do not bind the saved own physical/time axis")
        arrays[role] = value
    ticks = arrays["ticks"]
    if (not np.array_equal(arrays["boundary_ids"], arrays["graph_ids"])
            or ticks[0] != target["held_first_timestamp_us"] or ticks[-1] != target["held_last_timestamp_us"]
            or not np.all(np.diff(ticks) == 3600000000) or ticks[-1] >= 1640995200000000):
        raise RuntimeError("fixed own held interval or original node join differs")
    physical = sp.load_npz(Path(paths["graph"]) / "W_dist.npz")
    declared = graph.get("artifacts", {}).get("W_dist.npz", {})
    if (declared.get("shape") != [target["N"], target["N"]] or declared.get("format") != "scipy_csr_npz"
            or physical.shape != (target["N"], target["N"]) or physical.dtype != np.float64
            or not sp.isspmatrix_csr(physical) or physical.nnz != declared.get("nnz")):
        raise RuntimeError("original own-fit physical control adjacency differs")
    arrays["physical"] = physical.toarray()
    return arrays, graph, primary


def compute(case, arrays, graph, primary, controls):
    target = specification(case)
    return controls.paired_controls(arrays["held"], arrays["center"], arrays["physical"], arrays["values"], arrays["basis"],
        graph["summary"]["certified_eigenspace_block_ends"], rank=target["K_op"],
        accepted_main_fraction=primary["captured_fraction_at_fixed_K"],
        accepted_denominator=primary["held_operational_input_energy"], family=target["family_index"], fold=target["fold_index"])


def close(a, b):
    return math.isfinite(a) and math.isfinite(b) and math.isclose(a, b, rel_tol=1e-8, abs_tol=1e-8)


def merge_six_cases(records, expected_tasks):
    """Scalar-only unique six-case join; actual task IDs are supplied after dispatch."""
    if len(records) != 6 or set(expected_tasks) != set(CASES) or len(set(expected_tasks.values())) != 6:
        raise ValueError("six own cases and six sole actual task receipts required")
    keyed = {row.get("case"): row for row in records}
    if len(keyed) != 6 or set(keyed) != set(CASES):
        raise ValueError("missing, duplicate or extra six-case coordinate")
    rows = []
    for case in CASES:
        record, target = keyed[case], specification(case)
        if (record.get("schema") != NAME or record.get("state") != "SIX_CASE_PAIRED_CONTROLS_PUBLISHED_ONLY"
                or record.get("scheduler_task_id") != expected_tasks[case] or record.get("target") != target
                or any(record.get(key) is not False for key in ("main_method_rescored", "main_basis_refit", "main_K_reselected", "held_mean_reestimated", "validation_or_future_read"))
                or (record.get("physical_nodes"), record.get("fixed_K"), record.get("held_rows")) != (target["N"], target["K_op"], target["held_rows"])):
            raise ValueError("six-case original/task/scientific binding differs")
        denominator, main = target["accepted_full_held_denominator"], target["accepted_main_fraction"]
        if (record.get("accepted_main_fraction") != main or record.get("accepted_main_numerator") != target["accepted_main_numerator"]
                or record.get("accepted_full_held_denominator") != denominator
                or record.get("control_full_held_denominator") != denominator
                or not close(record.get("control_computed_full_held_energy", math.nan), denominator)):
            raise ValueError("six-case control does not retain the sole original full denominator")
        physical, random = record["physical"], record["random"]
        low, high, rank = physical["lower_complete_block_rank"], physical["upper_complete_block_rank"], target["K_op"]
        lower, upper = physical["captured_fraction_lower"], physical["captured_fraction_upper"]
        bounds = physical["delta_physical_bounds"]
        if (physical["fixed_K"] != rank or not 0 <= low <= rank <= high <= target["N"]
                or not 0 <= lower <= upper <= 1.0 + 1e-8 or len(bounds) != 2
                or not close(bounds[0], main - upper) or not close(bounds[1], main - lower)):
            raise ValueError("physical complete-eigenspace paired bounds differ")
        if physical["exact_rank_K_status"] == "identified":
            if low != rank or high != rank or not close(physical["captured_fraction_at_fixed_K"], lower) or not close(physical["delta_physical_at_fixed_K"], main - lower):
                raise ValueError("physical exact-rank point differs")
        elif (physical["exact_rank_K_status"] != "not_identified" or not low < rank < high
                or physical["captured_fraction_at_fixed_K"] is not None or physical["delta_physical_at_fixed_K"] is not None):
            raise ValueError("unidentified physical rank must retain interval only")
        q = random["zero_block_dimension"]
        if not 0 <= q <= rank:
            raise ValueError("original zero-block rank differs")
        if random["degenerate_fixed_subspace"]:
            if q != rank or random["replicate_count"] != 0 or random["replicate_indices"] or random["replicates"]:
                raise ValueError("fixed zero subspace cannot fabricate random replicates")
            random_fraction = random["fixed_subspace_fraction"]
        else:
            replicas = random["replicates"]
            if (q == rank or random["root_seed"] != 20261018 or random["family_index"] != target["family_index"]
                    or random["fold_index"] != target["fold_index"] or random["replicate_count"] != 99
                    or random["replicate_indices"] != list(range(99)) or len(replicas) != 99
                    or [item["replicate"] for item in replicas] != list(range(99))
                    or any(not 0 <= item["fraction"] <= 1 + 1e-8 or not close(item["delta"], main - item["fraction"]) for item in replicas)):
                raise ValueError("unchanged random coordinates 0..98 must occur exactly once")
            random_fraction = sum(item["fraction"] for item in replicas) / 99
            if not close(random["mean_fraction"], random_fraction):
                raise ValueError("complete random mean differs")
        if not 0 <= random_fraction <= 1 + 1e-8 or not close(random["delta_random"], main - random_fraction):
            raise ValueError("random paired difference differs")
        rows.append(dict(case=case, task_id=expected_tasks[case], N=target["N"], K=rank,
            primary_task=target["primary_task"], main_fraction=main, original_main_numerator=target["accepted_main_numerator"],
            original_full_denominator=denominator, physical_rank_status=physical["exact_rank_K_status"],
            delta_physical_bounds=bounds, delta_physical_at_fixed_K=physical["delta_physical_at_fixed_K"],
            random_replicates=random["replicate_count"], random_fraction=random_fraction, delta_random=random["delta_random"]))
    return dict(schema=NAME, state="SIX_CASE_SCALAR_MERGE_ONLY", case_count=6, cases=rows,
        folds_pooled_as_independent_networks=False, formal_p_value_or_confidence_interval=False,
        complete_stage1b_mechanism=False, detector_quantity_or_service_performance=False)


def load_math():
    spec = importlib.util.spec_from_file_location("epa_88101_original_controls", CONTROL_SOURCE)
    module = importlib.util.module_from_spec(spec); sys.modules[spec.name] = module; spec.loader.exec_module(module)
    if Path(module.__file__).resolve() != CONTROL_SOURCE.resolve() or module.ROOT_SEED != 20261018 or module.REPLICATE_INDICES != tuple(range(99)):
        raise RuntimeError("original pure controls or fixed random coordinates differ")
    return module


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--case", choices=tuple(CASES), required=True)
    parser.add_argument("--write", action="store_true"); args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", target=specification(args.case), paths=paths_for(args.case)))); return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != ROOT.resolve()
            or Path(sys.executable).resolve() != PYTHON.resolve() or Path(__file__).resolve() != (SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm CPU-node/source/runtime context required")
    if json.loads((SNAPSHOT / (NAME + ".json")).read_text(encoding="utf-8")) != binding_definition():
        raise RuntimeError("fixed six new-cohort control bindings differ")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if affinity < 1 or available < MEMORY_BYTES // 1024:
        raise RuntimeError("six-case controls need one CPU and4GiB actual available memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import scipy
    import scipy.sparse as sp
    if (sys.version.split()[0], np.__version__, scipy.__version__) != ("3.10.14", "2.1.3", "1.13.1"):
        raise RuntimeError("original control runtime differs")
    output = Path(specification(args.case)["output"]); output.mkdir(parents=True, exist_ok=False)
    controls = load_math(); arrays, graph, primary = read_inputs(args.case, np, sp)
    report = compute(args.case, arrays, graph, primary, controls)
    report.update(schema=NAME, state="SIX_CASE_PAIRED_CONTROLS_PUBLISHED_ONLY", case=args.case, target=specification(args.case),
        scheduler_task_id=task, node=node, uid=1004, gid=1008, paths=paths_for(args.case),
        accepted_main_numerator=primary["captured_operational_input_energy"],
        raw_mask_path=(Path(paths_for(args.case)["boundary"]) / "held_training_observed.npy").as_posix(),
        raw_mask_values_read=False, observed_coverage=primary["observed_coverage"], original_pure_control_source=CONTROL_SOURCE.as_posix(),
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__),
        start_resources=dict(mem_available_kib=available, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES),
        physical_control_eigensolves=1, accepted_graph_revalidated=False, original_main_summary_modified=False,
        validation_or_future_read=False, raw_latent_signal_or_reconstruction_error_claimed=False,
        folds_pooled_as_independent_networks=False, scientific_acceptance=False)
    with (output / "complete.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, allow_nan=False); stream.write("\n")
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == "__main__":
    raise SystemExit(run())
