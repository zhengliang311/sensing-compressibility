"""Publish one full-training row-index ranking from an accepted saved basis."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1b_full_training_complete_ranking_20261020_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT = ROOT / "code_snapshots" / NAME
CORE_NAME = "stage2_stage1_guided_complete_ranking"
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
MEMORY_BYTES = 4 * 1024**3
CASES = {
    "pems_l0": dict(scale_id="pems_d4_us101_L0", task="t8513", N=303, K=23,
        graph="stage1b_pems_l0_training_graph_20261018_r1__full_training",
        schema="stage1b_pems_l0_training_graph_20261018_r1",
        boundary="stage1b_pems_d4_us101_training_boundary_20261018_r1",
        axis="detector_ids.npy", dtype="int64", center="analysis_center_log1p.npy"),
    "epa_l0": dict(scale_id="epa_hourly_pm25_california_L0", task="t7161", N=81, K=69,
        graph="stage1b_epa_air_graph_20261017_r1__full_training",
        schema="stage1b_epa_air_training_graph_20261017_r1",
        boundary="stage1b_epa_california_calendar_boundary_20261017_r1",
        axis="node_ids.npy", dtype="<U11", center="analysis_center_z.npy"),
    "eea_l0": dict(scale_id="eea_hourly_pm25_germany_L0", task="t7273", N=146, K=103,
        graph="stage1b_eea_air_graph_20261017_r1__full_training",
        schema="stage1b_eea_air_training_graph_20261017_r1",
        boundary="stage1b_eea_germany_calendar_boundary_20261017_r1",
        axis="node_ids.npy", dtype="<U7", center="analysis_center_z.npy"),
    "webtris_l0": dict(scale_id="webtris_m25_L0", task="t8397", N=743, K=123,
        graph="stage1b_webtris_traffic_graph_20261018_r1__full_training",
        schema="stage1b_webtris_traffic_training_graph_20261018_r1",
        boundary="stage1b_webtris_m25_training_boundary_20261017_r1",
        axis="node_ids.npy", dtype="<U5", center="analysis_center_model_input.npy"),
    "tamu_load": dict(scale_id="tamu_load_N1125", task="t10578", N=1125, K=951,
        graph="stage1b_tamu_load_training_graph_20261018_r1__full_training",
        schema="stage1b_tamu_load_training_graph_20261018_r1",
        boundary="stage1b_tamu_load_calendar_boundary_20261018_r1",
        axis="node_ids.npy", dtype="int64", center="analysis_center_mw.npy"),
}


def paths_for(case):
    item = CASES[case]
    return (ROOT / "data" / item["graph"], ROOT / "data" / item["boundary"] / "full_training",
            ROOT / "data" / (NAME + "__" + case))


def complete_order(low_frequency_basis, node_ids, *, np, core):
    """Original deterministic mathematics, without the old digest manifest layer.

    Empty mandatory/reserved policies are fixed for these five cases. The
    operations between seed selection and tail concatenation retain the public
    builder's numerical order. No public identity object is forged or changed.
    """
    basis = core._canonical_basis(low_frequency_basis)
    n_nodes, k_op = basis.shape
    ids = np.asarray(node_ids)
    if (ids.ndim != 1 or len(ids) != n_nodes or ids.dtype.kind not in "iuU"
            or len(np.unique(ids)) != n_nodes):
        raise ValueError("original physical ID axis must be unique and match basis rows")
    orthogonality_error = core._validate_orthonormal_columns(basis)
    mandatory = np.empty(0, dtype=np.int64)
    reserved = np.empty(0, dtype=np.int64)
    reserved_mask = np.zeros(n_nodes, dtype=np.bool_)
    deployable = np.flatnonzero(~reserved_mask)
    seed = core._rank_revealing_seed(basis, k_op=k_op, deployable=deployable, mandatory=mandatory)
    seed_matrix = basis[seed, :]
    singular_values = np.linalg.svd(seed_matrix, compute_uv=False)
    if len(singular_values) != k_op or singular_values[-1] <= core.INDEPENDENCE_TOL:
        raise core.RankingContractError("K_op coverage prefix is not numerically full rank")
    information = seed_matrix.T @ seed_matrix
    try:
        cholesky = np.linalg.cholesky(information)
    except np.linalg.LinAlgError as exc:
        raise core.RankingContractError("K_op coverage information matrix is not positive definite") from exc
    whitened = np.linalg.solve(cholesky, basis.T)
    leverage = np.einsum("kn,kn->n", whitened, whitened)
    if not np.all(np.isfinite(leverage)) or np.any(leverage < -core.TIE_ATOL):
        raise core.RankingContractError("D-optimal marginal gains are not finite and non-negative")
    marginal_gain = np.log1p(np.maximum(leverage, 0.0))
    seed_mask = np.zeros(n_nodes, dtype=np.bool_)
    seed_mask[seed] = True
    remaining_deployable = np.flatnonzero(~reserved_mask & ~seed_mask)
    deployable_tail = core._stable_descending_nodes(remaining_deployable, marginal_gain)
    reserved_tail = core._stable_descending_nodes(reserved, marginal_gain)
    ranking = np.concatenate((seed, deployable_tail, reserved_tail)).astype(np.int64, copy=False)
    ranking = core.validate_complete_ranking(ranking, n_nodes=n_nodes)
    summary = dict(N=n_nodes, K_op=k_op, deployable_capacity=n_nodes,
        orthogonality_max_abs_error=orthogonality_error,
        minimum_singular_value_at_K_op=float(singular_values[-1]),
        maximum_singular_value_at_K_op=float(singular_values[0]),
        condition_number_at_K_op=float(singular_values[0] / singular_values[-1]),
        full_column_rank_at_K_op=True, complete_permutation=True,
        primary_rule="rank_revealing_seed_then_frozen_d_optimal_marginal_gain",
        oversampling_score="log(1 + u_i^T (U_S^T U_S)^-1 u_i)",
        oversampling_reference="fixed_full_rank_K_op_seed",
        tie_break="ascending_node_index_within_machine_precision_tolerance",
        mandatory_nodes=[], reserved_nodes=[],
        ranking_coordinate="zero_based_row_index_into_original_node_ids",
        all_budgets_use_prefix_of_this_one_ranking=True,
        node_id_dtype=str(ids.dtype), ranking_dtype=str(ranking.dtype))
    return ranking, np.array(ids[ranking], copy=True), summary


def read_inputs(case, np):
    item = CASES[case]
    graph_path, source, _ = paths_for(case)
    graph = json.loads(Path(graph_path / "complete.json").read_text(encoding="utf-8"))
    boundary = json.loads(Path(source / "manifest.json").read_text(encoding="utf-8"))
    summary = graph.get("summary", {})
    if (graph.get("schema") != item["schema"] or graph.get("scheduler_task_id") != item["task"]
            or graph.get("view") != "full_training" or graph.get("scale_id") != item["scale_id"]
            or graph.get("state") != "TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY"
            or graph.get("source_view") != str(source) or boundary.get("scale_id") != item["scale_id"]
            or boundary.get("summary", {}).get("name") != "full_training"
            or (summary.get("physical_node_count"), summary.get("K_op")) != (item["N"], item["K"])
            or summary.get("complete_spectrum") is not True or summary.get("resolved") is not True
            or graph.get("held_block_read") is not False or graph.get("validation_or_future_read") is not False):
        raise RuntimeError("accepted full-training task/source/own-view N and K binding differs")
    declaration = graph["artifacts"]
    axis_record = dict(shape=[item["N"]], dtype=item["dtype"])
    if (declaration.get(item["axis"]) != axis_record or boundary["artifacts"].get(item["axis"]) != axis_record
            or declaration.get("node_basis.npy") != dict(shape=[item["N"], item["N"]], dtype="float64")
            or declaration.get(item["center"]) != dict(shape=[item["N"]], dtype="float64")):
        raise RuntimeError("accepted original physical axis/basis/analysis-center metadata differs")
    ids = np.load(Path(graph_path / item["axis"]), allow_pickle=False)
    source_ids = np.load(Path(source / item["axis"]), allow_pickle=False)
    basis = np.load(Path(graph_path / "node_basis.npy"), mmap_mode="r", allow_pickle=False)
    if (list(ids.shape) != [item["N"]] or str(ids.dtype) != item["dtype"]
            or source_ids.dtype != ids.dtype or not np.array_equal(source_ids, ids)
            or basis.shape != (item["N"], item["N"]) or basis.dtype != np.dtype("float64")):
        raise RuntimeError("saved full-training basis or original physical axis differs")
    return basis[:, :item["K"]], ids, graph


def publish(output, ranking, ranked_ids, report, np):
    """The caller exclusively creates the output directory before calculation."""
    for filename, value in (("ranking.npy", ranking), ("ranked_node_ids.npy", ranked_ids)):
        with (output / filename).open("xb") as stream:
            np.save(stream, value, allow_pickle=False)
    report["artifacts"] = {
        "ranking.npy": dict(shape=list(ranking.shape), dtype=str(ranking.dtype)),
        "ranked_node_ids.npy": dict(shape=list(ranked_ids.shape), dtype=str(ranked_ids.dtype)),
    }
    with (output / "complete.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, ensure_ascii=False, allow_nan=False)
        stream.write("\n")


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=tuple(CASES), required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    graph_path, source, output = paths_for(args.case)
    if not args.write:
        print(json.dumps(dict(state="FULL_TRAINING_RANKING_NOT_EXECUTED", case=args.case,
            graph=str(graph_path), source=str(source), output=str(output),
            source_task=CASES[args.case]["task"], resources=dict(cpu=1, memory_mib=4096))))
        return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r"t\d+", task) is None or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(name) != "1" for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("actual Scheduleurm CPU-node/fixed snapshot/original runtime/BLAS1 context required")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if available < MEMORY_BYTES // 1024 or affinity < 1:
        raise RuntimeError("full-training ranking requires one affinity CPU and4GiB available")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    core_path = Path(SNAPSHOT / (CORE_NAME + ".py"))
    spec = importlib.util.spec_from_file_location(CORE_NAME, core_path)
    core = importlib.util.module_from_spec(spec)
    sys.modules[CORE_NAME] = core
    spec.loader.exec_module(core)
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("accepted Python/NumPy runtime differs")
    Path(output).mkdir()  # Occupied partial output is preserved; no replay as recovery.
    basis, ids, graph = read_inputs(args.case, np)
    ranking, ranked_ids, summary = complete_order(basis, ids, np=np, core=core)
    item = CASES[args.case]
    report = dict(schema=NAME, state="FULL_TRAINING_COMPLETE_ROW_RANKING_PUBLISHED_ONLY", case=args.case,
        scale_id=item["scale_id"], view="full_training", summary=summary,
        original_graph_task=item["task"], original_graph_complete=str(graph_path / "complete.json"),
        original_boundary_manifest=str(source / "manifest.json"),
        inputs=dict(accepted_full_basis=str(graph_path / "node_basis.npy"), basis_columns=[0, item["K"]],
            original_node_axis=str(graph_path / item["axis"]), boundary_node_axis=str(source / item["axis"]),
            original_analysis_center_reference=str(graph_path / item["center"])),
        existing_operator_identity=graph["summary"]["operator_construction"]["operator_sha256"],
        source_binding="fixed_accepted_full_training_task_directory_axis_shape_dtype_and_K",
        public_digest_manifest_schema_claimed=False, new_hashes_computed=False,
        old_public_core_modified=False, full_ranking_computations=1, ranking_rebuilt_for_verification=False,
        graph_refit=False, eigensolve_run=False, K_reselected=False, analysis_center_recomputed_or_read=False,
        observation_arrays_read=False, held_or_future_read=False,
        complete_deployment_guidance_claimed=False, complete_stage1b_mechanism=False,
        stage2_reconstruction_service_or_sensor_quantity_selection=False, scientific_acceptance=False,
        original_pure_ranking_source=str(core_path), new_publisher_source=str(SNAPSHOT / (NAME + ".py")),
        scheduler_task_id=task, node=node, uid=1004, gid=1008,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__),
        start_resources=dict(allocated_cpu_count=1, affinity_cpu_count=affinity,
            mem_available_kib=available, virtual_limit_bytes=MEMORY_BYTES))
    publish(Path(output), ranking, ranked_ids, report, np)
    print(json.dumps(report, sort_keys=True, ensure_ascii=False, allow_nan=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
