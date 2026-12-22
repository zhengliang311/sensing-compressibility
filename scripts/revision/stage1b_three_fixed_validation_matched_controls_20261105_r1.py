"""Own-full-training same-K controls on three already fixed validation windows."""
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

NAME = "stage1b_three_fixed_validation_matched_controls_20261105_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
NODES = tuple("node%03d" % index for index in range(1, 7))
MEMORY_BYTES = 4 * 1024**3
TRANSFER_NAME = "stage1b_three_saved_cohort_fixed_validation_transfer_20261104_r1"
TRANSFER = ROOT / "code_snapshots" / TRANSFER_NAME / (TRANSFER_NAME + ".py")
CONTROL = ROOT / "code_snapshots/stage1b_fixed_basis_paired_controls_20261018_r1/stage1b_fixed_basis_paired_controls_20261018.py"
TAMU_RANDOM = ROOT / "code_snapshots/stage1b_pems_tamu_matched_controls_20261020_r1/stage1b_pems_tamu_matched_controls_20261020_r1.py"
# Fold coordinate3 is newly frozen for each full-training cohort. It is not an old rolling fold.
CASES = {
    "eea_l0": dict(N=146, K=103, rows=8760, axis_dtype="<U7", graph_task="t7273", primary_task="t28709",
        input_task="t28704", input_name="stage1b_eea_l0_fixed_validation_inputs_20261104_r1", input_suffix="",
        graph_name="stage1b_eea_air_graph_20261017_r1", boundary="stage1b_eea_germany_calendar_boundary_20261017_r1",
        model="validation_model_input_z.npy", center="analysis_center_z.npy", family_index=1, fold_index=3,
        root_seed=20261018, algorithm="direct_projected_gaussian_thin_qr", source_unit="ug/m3",
        numerator=842198.3917898218, denominator=898360.3593763725, fraction=0.9374839205666449),
    "webtris_l0": dict(N=743, K=123, rows=2016, axis_dtype="<U5", graph_task="t8397", primary_task="t28710",
        input_task="t28705", input_name="stage1b_webtris_tamu_fixed_validation_inputs_20261104_r1", input_suffix="webtris_l0",
        graph_name="stage1b_webtris_traffic_graph_20261018_r1", boundary="stage1b_webtris_m25_training_boundary_20261017_r1",
        model="validation_model_input_centered_log1p.npy", center="analysis_center_model_input.npy", family_index=2, fold_index=3,
        root_seed=20261018, algorithm="direct_projected_gaussian_thin_qr", source_unit="vehicles_per_15_minute_reporting_interval",
        numerator=1846491.9009079323, denominator=1981943.4441374398, fraction=0.9316572106887453),
    "tamu_load_l0": dict(N=1125, K=951, rows=2208, axis_dtype="int64", graph_task="t10578", primary_task="t28711",
        input_task="t28706", input_name="stage1b_webtris_tamu_fixed_validation_inputs_20261104_r1", input_suffix="tamu_load_l0",
        graph_name="stage1b_tamu_load_training_graph_20261018_r1", boundary="stage1b_tamu_load_calendar_boundary_20261018_r1",
        model="validation_model_input_centered_mw.npy", center="analysis_center_mw.npy", family_index=4, fold_index=3,
        root_seed=20261020, algorithm="projected_gaussian_Haar_tail", source_unit="MW",
        numerator=877716657.6432528, denominator=921822602.6590402, fraction=0.9521535435467066)}


def specification(case):
    item = CASES[case]
    return dict(case=case, **item, view="full_training", physical="W_dist.npz",
        input=(ROOT / "data" / item["input_name"] / item["input_suffix"]).as_posix(),
        graph=(ROOT / "data" / (item["graph_name"] + "__full_training")).as_posix(),
        boundary_path=(ROOT / "data" / item["boundary"] / "full_training").as_posix(),
        primary=(ROOT / "data" / TRANSFER_NAME / case / "complete.json").as_posix(), output=(OUTPUT / case).as_posix())


def binding_definition():
    return dict(schema=NAME, cases={case: specification(case) for case in CASES},
        original_math=dict(validation_identity_and_calendar=TRANSFER.as_posix(), physical_zero_and_direct_random=CONTROL.as_posix(),
            tamu_Haar_tail_random=TAMU_RANDOM.as_posix()), replicate_indices=list(range(99)),
        random_coordinates="original family/root/algorithm; new full_training fold_index3; replicate0..98 frozen before controls",
        physical_definition="own saved W_dist only, including WebTRIS geographic control; no extra W_road comparison",
        energy_object="same complete causal operational model signal minus saved own-training analysis center",
        denominator="reuse each accepted full validation signal denominator; verify the paired signal total only",
        acceptance_records=["logs/stage1b_three_saved_cohort_fixed_validation_transfer_20261104_r1_eea_main_acceptance.json",
            "logs/stage1b_three_saved_cohort_fixed_validation_transfer_20261104_r1_eea_independent_scientific_acceptance.json",
            "logs/stage1b_three_saved_cohort_fixed_validation_transfer_20261104_r1_webtamu_main_acceptance.json",
            "logs/stage1b_three_saved_cohort_fixed_validation_transfer_20261104_r1_webtris_tamu_independent_scientific_acceptance.json"],
        execution=dict(cpu_cores=1, ram_mib=4096, virtual_limit_bytes=MEMORY_BYTES, timeout_seconds=7200,
            blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        main_graph_basis_K_score_or_ranking_recomputed=False, raw_archive_or_future_read=False,
        old_rolling_controls_replayed=False, budgets_or_static_sampling_SVD_repeated=False,
        formal_p_value_or_service_performance=False)


def source_inputs(case):
    item = specification(case); own, graph = PurePosixPath(item["input"]), PurePosixPath(item["graph"])
    n, rows = item["N"], item["rows"]; width = 8 if item["axis_dtype"] == "int64" else int(item["axis_dtype"][2:]) * 4
    return dict(input_complete=dict(path=(own / "complete.json").as_posix(), max_bytes=32768),
        validation_model=dict(path=(own / item["model"]).as_posix(), max_bytes=rows * n * 8 + 512),
        timestamps=dict(path=(own / "validation_timestamps_us.npy").as_posix(), max_bytes=rows * 8 + 512),
        validation_ids=dict(path=(own / "node_ids.npy").as_posix(), max_bytes=n * width + 512),
        graph_complete=dict(path=(graph / "complete.json").as_posix(), max_bytes=65536),
        graph_ids=dict(path=(graph / "node_ids.npy").as_posix(), max_bytes=n * width + 512),
        full_basis=dict(path=(graph / "node_basis.npy").as_posix(), max_bytes=n * n * 8 + 512),
        eigenvalues=dict(path=(graph / "eigenvalues.npy").as_posix(), max_bytes=n * 8 + 512),
        analysis_center=dict(path=(graph / item["center"]).as_posix(), max_bytes=n * 8 + 512),
        physical=dict(path=(graph / "W_dist.npz").as_posix(), max_bytes=n * n * 20 + 65536),
        primary_complete=dict(path=item["primary"], max_bytes=32768),
        original_transfer_math=dict(path=TRANSFER.as_posix(), max_bytes=32768),
        original_control_math=dict(path=CONTROL.as_posix(), max_bytes=32768),
        original_tamu_random_math=dict(path=TAMU_RANDOM.as_posix(), max_bytes=32768))


def load_math(case=None):
    if case is not None and case not in CASES: raise ValueError("only the three fixed full-training cases are defined")
    modules = []
    for name, path in (("_validation_controls_identity", TRANSFER), ("_validation_controls_original", CONTROL),
                       ("_validation_controls_tamu_random", TAMU_RANDOM)):
        spec = importlib.util.spec_from_file_location(name, Path(path))
        module = importlib.util.module_from_spec(spec); sys.modules[name] = module; spec.loader.exec_module(module); modules.append(module)
    return modules


def validate_primary(case, primary, transfer):
    item = specification(case); energy = primary.get("fixed_operational_subspace_energy", {})
    if ((primary.get("schema"), primary.get("state"), primary.get("case"), primary.get("scheduler_task_id")) !=
            (TRANSFER_NAME, "FIXED_TRAINING_SUBSPACE_VALIDATION_TRANSFER_AND_RAW_AVAILABILITY_ONLY", case, item["primary_task"])
            or primary.get("target") != transfer.specification(case)
            or any(primary.get(key) is not False for key in ("graph_basis_K_analysis_center_or_ranking_refit",
                "future_read", "random_controls_or_decoder_or_service_selection", "scientific_acceptance"))
            or tuple(energy.get(key) for key in ("physical_nodes", "held_rows", "fixed_K")) != (item["N"], item["rows"], item["K"])
            or tuple(energy.get(key) for key in ("captured_operational_input_energy", "held_operational_input_energy", "captured_fraction_at_fixed_K"))
                != (item["numerator"], item["denominator"], item["fraction"])
            or energy.get("denominator") != "full_held_operational_input_energy_not_energy_in_supplied_modes"
            or energy.get("mask_role") != "coverage_only_not_filled_values_as_truth"
            or any(energy.get(key) is not False for key in ("basis_refit", "K_reselected", "held_mean_reestimated"))):
        raise RuntimeError("own sole accepted validation primary/axis/full denominator differs")
    return energy


def read_inputs(case, transfer, *, np, sp):
    item = specification(case); inputs = source_inputs(case)
    read = lambda role: json.loads(Path(inputs[role]["path"]).read_text(encoding="utf-8"))
    record, graph, primary = read("input_complete"), read("graph_complete"), read("primary_complete")
    transfer.validate_input_record(case, record); energy = validate_primary(case, primary, transfer)
    graph_schema = "stage1b_eea_air_training_graph_20261017_r1" if case == "eea_l0" else item["graph_name"]
    summary = graph.get("summary", {})
    if ((graph.get("schema"), graph.get("state"), graph.get("scheduler_task_id"), graph.get("view")) !=
            (graph_schema, "TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY", item["graph_task"], "full_training")
            or graph.get("source_view") != item["boundary_path"] or graph.get("source_unit") != item["source_unit"]
            or (summary.get("physical_node_count"), summary.get("K_op"), summary.get("complete_spectrum"), summary.get("resolved"))
                != (item["N"], item["K"], True, True)
            or graph.get("held_block_read") is not False or graph.get("validation_or_future_read") is not False):
        raise RuntimeError("own full-training physical component/main zero-block source differs")
    arrays = {role: np.load(inputs[role]["path"], mmap_mode="r", allow_pickle=False) for role in
        ("validation_model", "timestamps", "validation_ids", "graph_ids", "full_basis", "eigenvalues", "analysis_center")}
    transfer.validate_time_axis(case, arrays["timestamps"], np=np)
    n, rows = item["N"], item["rows"]
    expected = {"graph_ids": ("node_ids.npy", [n], item["axis_dtype"]), "full_basis": ("node_basis.npy", [n, n], "float64"),
        "eigenvalues": ("eigenvalues.npy", [n], "float64"), "analysis_center": (item["center"], [n], "float64")}
    for role, (filename, shape, dtype) in expected.items():
        value = arrays[role]
        if (graph.get("artifacts", {}).get(filename) != dict(shape=shape, dtype=dtype)
                or list(value.shape) != shape or str(value.dtype) != dtype):
            raise RuntimeError("own saved graph array declaration/physical axes differ: " + role)
    if (arrays["validation_model"].dtype != np.float64 or arrays["validation_model"].shape != (rows, n)
            or arrays["validation_ids"].dtype != arrays["graph_ids"].dtype
            or not np.array_equal(arrays["validation_ids"], arrays["graph_ids"])
            or not np.isfinite(arrays["analysis_center"]).all()):
        raise RuntimeError("own validation input does not join its fixed physical graph axis/center")
    physical = sp.load_npz(inputs["physical"]["path"]); declared = graph.get("artifacts", {}).get("W_dist.npz", {})
    if (declared.get("format") != "scipy_csr_npz" or declared.get("shape") != [n, n]
            or declared.get("dtype") != "float64" or not sp.isspmatrix_csr(physical)
            or physical.shape != (n, n) or physical.dtype != np.float64 or physical.nnz != declared.get("nnz")):
        raise RuntimeError("own saved physical-only adjacency declaration differs")
    arrays["physical"] = physical.toarray()
    return arrays, graph, energy


def compute_controls(arrays, graph, energy, *, rank, coordinates, controls, tamu_random, np):
    signal = np.asarray(arrays["validation_model"]) - arrays["analysis_center"][None, :]
    denominator, main = energy["held_operational_input_energy"], energy["captured_fraction_at_fixed_K"]
    total = float(np.einsum("ij,ij->", signal, signal))
    if (not np.isfinite(signal).all() or not math.isfinite(total) or total <= 0
            or not np.isclose(total, denominator, rtol=controls.ENERGY_TOLERANCE, atol=controls.ENERGY_TOLERANCE)):
        raise RuntimeError("new controls do not share the accepted complete validation signal denominator")
    zeros = controls.original_zero_block(arrays["eigenvalues"], arrays["full_basis"], rank,
        graph["summary"]["certified_eigenspace_block_ends"])
    physical = controls.physical_control(signal, arrays["physical"], rank, denominator, main)
    physical["physical_adjacency_filename"] = "W_dist.npz"
    if coordinates["algorithm"] == "direct_projected_gaussian_thin_qr":
        random = controls.random_controls(signal, zeros, rank, denominator, main,
            coordinates["family_index"], coordinates["fold_index"])
        random.update(algorithm=coordinates["algorithm"], bit_generator="PCG64", old_instances_reproduced_or_relabelled=False)
    elif coordinates["algorithm"] == "projected_gaussian_Haar_tail":
        random = tamu_random.random_controls(signal, zeros, rank=rank, denominator=denominator, primary_fraction=main,
            item=dict(family="tamu_load", **coordinates), np=np, controls=controls)
    else: raise RuntimeError("only the original two random mappings are defined")
    return dict(physical_nodes=signal.shape[1], held_rows=signal.shape[0], fixed_K=rank,
        accepted_main_numerator=energy["captured_operational_input_energy"], accepted_main_fraction=main,
        accepted_full_held_denominator=denominator, control_full_held_denominator=denominator,
        control_computed_full_held_energy=total, physical=physical, random=random)


def publish(case, *, modules, np, sp, task, node, resources):
    transfer, controls, tamu_random = modules; item = specification(case)
    arrays, graph, energy = read_inputs(case, transfer, np=np, sp=sp)
    coordinates = {key: item[key] for key in ("family_index", "fold_index", "algorithm")}
    result = compute_controls(arrays, graph, energy, rank=item["K"], coordinates=coordinates, controls=controls, tamu_random=tamu_random, np=np)
    result.update(schema=NAME, state="THREE_FIXED_VALIDATION_SAME_K_CONTROLS_PUBLISHED_ONLY", case=case, target=item,
        scheduler_task_id=task, node=node, uid=1004, gid=1008,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__), start_resources=resources,
        original_main_summary_referenced_not_modified=True, main_method_rescored=False, main_basis_refit=False,
        main_K_reselected=False, held_mean_reestimated=False, rolling_controls_replayed=False,
        mask_role="coverage_only_not_filled_values_as_truth", operational_filled_signal_is_raw_truth=False,
        raw_archives_future_or_new_observations_read=False, ranking_sampling_SVD_or_budget_repeated=False,
        independent_network_replicates_or_formal_p_values=False, decoder_service_or_sensor_count_result=False,
        scientific_acceptance=False)
    body = json.dumps(result, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n"
    if len(body) > 32768: raise RuntimeError("new control summary exceeds32KiB")
    output = Path(item["output"]); output.mkdir(parents=True)
    with (output / "complete.json").open("xb") as stream: stream.write(body)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--case", choices=tuple(CASES), required=True)
    parser.add_argument("--write", action="store_true"); args = parser.parse_args(argv)
    if not args.write: print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", target=specification(args.case)))); return 0
    if json.loads(Path(SNAPSHOT / (NAME + ".json")).read_text(encoding="utf-8")) != binding_definition():
        raise RuntimeError("new three-case control binding differs")
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm compute/source/runtime/BLAS1 context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES // 1024 or affinity < 1: raise RuntimeError("controls require1CPU and4GiB actual memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import scipy
    import scipy.sparse as sp
    if (sys.version.split()[0], np.__version__, scipy.__version__) != ("3.10.14", "2.1.3", "1.13.1"):
        raise RuntimeError("original numerical control runtime differs")
    result = publish(args.case, modules=load_math(args.case), np=np, sp=sp, task=task, node=node,
        resources=dict(mem_available_kib=memory, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == "__main__": raise SystemExit(main())
