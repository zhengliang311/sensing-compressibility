"""Consume accepted training assets as deployment guidance, without new science.

The small publication refers to the original arrays. ``load_guidance`` is the
common numerical consumer: physical IDs keep their original dtype, while array
row coordinates remain int64. No observation, held, validation or future array
is opened by this module, and no spectral decomposition or ranking is repeated.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
from typing import Any

NAME = "stage1b_source_bound_train_only_guidance_20261020_r2"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT = ROOT / "code_snapshots" / NAME
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
RANKING_NAME = "stage1b_full_training_complete_ranking_20261020_r1"
MEMORY_BYTES = 4 * 1024**3
CASES = {
    "pems_l0": dict(scale_id="pems_d4_us101_L0", graph_task="t8513", ranking_task="t11466", N=303, K=23,
        graph="stage1b_pems_l0_training_graph_20261018_r1__full_training",
        graph_schema="stage1b_pems_l0_training_graph_20261018_r1",
        boundary="stage1b_pems_d4_us101_training_boundary_20261018_r1",
        axis="detector_ids.npy", dtype="int64", analysis_center="analysis_center_log1p.npy",
        source_unit="vehicles_per_5_minute_reporting_interval", graph_coordinate="filled_log1p_flow",
        boundary_coordinate="standardized_filled_log1p_flow",
        parameters={"impute": "train_impute_log1p.npy", "center": "train_center_log1p.npy", "scale": "train_scale_log1p.npy"},
        filling="missing_log1p_flow_uses_this_fitting_view_observed_median", boundary_to_graph="z_times_scale_plus_center"),
    "epa_l0": dict(scale_id="epa_hourly_pm25_california_L0", graph_task="t7161", ranking_task="t11467", N=81, K=69,
        graph="stage1b_epa_air_graph_20261017_r1__full_training", graph_schema="stage1b_epa_air_training_graph_20261017_r1",
        boundary="stage1b_epa_california_calendar_boundary_20261017_r1", axis="node_ids.npy", dtype="<U11",
        analysis_center="analysis_center_z.npy", source_unit="Micrograms/cubic meter (LC)", graph_coordinate="filled_pm25_z",
        boundary_coordinate="filled_pm25_z", parameters={"center": "train_center_pm25.npy", "scale": "train_scale_pm25.npy"},
        filling="causal_forward_fill_initialized_by_this_fitting_view_observed_mean", boundary_to_graph="identity"),
    "eea_l0": dict(scale_id="eea_hourly_pm25_germany_L0", graph_task="t7273", ranking_task="t11468", N=146, K=103,
        graph="stage1b_eea_air_graph_20261017_r1__full_training", graph_schema="stage1b_eea_air_training_graph_20261017_r1",
        boundary="stage1b_eea_germany_calendar_boundary_20261017_r1", axis="node_ids.npy", dtype="<U7",
        analysis_center="analysis_center_z.npy", source_unit="ug/m3", graph_coordinate="filled_pm25_z",
        boundary_coordinate="filled_pm25_z", parameters={"center": "train_center_pm25.npy", "scale": "train_scale_pm25.npy"},
        filling="causal_forward_fill_initialized_by_this_fitting_view_observed_mean", boundary_to_graph="identity"),
    "webtris_l0": dict(scale_id="webtris_m25_L0", graph_task="t8397", ranking_task="t11469", N=743, K=123,
        graph="stage1b_webtris_traffic_graph_20261018_r1__full_training", graph_schema="stage1b_webtris_traffic_training_graph_20261018_r1",
        boundary="stage1b_webtris_m25_training_boundary_20261017_r1", axis="node_ids.npy", dtype="<U5",
        analysis_center="analysis_center_model_input.npy", source_unit="vehicles_per_15_minute_reporting_interval",
        graph_coordinate="filled_log1p_volume_minus_fitting_observed_mean", boundary_coordinate="filled_log1p_volume_minus_fitting_observed_mean",
        parameters={"center": "train_center_log1p_volume.npy"},
        filling="causal_forward_fill_initialized_by_this_fitting_view_observed_mean_log1p_volume", boundary_to_graph="identity"),
    "tamu_load": dict(scale_id="tamu_load_N1125", graph_task="t10578", ranking_task="t11470", N=1125, K=951,
        graph="stage1b_tamu_load_training_graph_20261018_r1__full_training", graph_schema="stage1b_tamu_load_training_graph_20261018_r1",
        boundary="stage1b_tamu_load_calendar_boundary_20261018_r1", axis="node_ids.npy", dtype="int64",
        analysis_center="analysis_center_mw.npy", source_unit="MW", graph_coordinate="filled_MW_minus_fitting_observed_mean",
        boundary_coordinate="filled_MW_minus_fitting_observed_mean", parameters={"center": "train_center_mw.npy"},
        filling="causal_forward_fill_initialized_by_this_fitting_view_complete_observation_mean_MW", boundary_to_graph="identity"),
}


def locations(case, root=ROOT):
    root = PurePosixPath(root)
    item = CASES[case]
    return dict(graph=root / "data" / item["graph"],
        boundary=root / "data" / item["boundary"] / "full_training",
        ranking=root / "data" / (RANKING_NAME + "__" + case),
        output=root / "data" / (NAME + "__" + case))


def definition(case, root=ROOT):
    item, paths = CASES[case], locations(case, root)
    graph, boundary, ranking = paths["graph"], paths["boundary"], paths["ranking"]
    return dict(schema=NAME, case=case, scale_id=item["scale_id"], view="full_training", N=item["N"], K_op=item["K"],
        deployable_capacity=item["N"], graph_task=item["graph_task"], ranking_task=item["ranking_task"],
        source_unit=item["source_unit"], physical_id_dtype=item["dtype"],
        row_coordinate="zero_based_row_index_into_original_physical_node_axis",
        source_records=dict(graph=str(graph / "complete.json"), boundary=str(boundary / "manifest.json"),
                            ranking=str(ranking / "complete.json")),
        arrays=dict(physical_node_ids=str(graph / item["axis"]), boundary_node_ids=str(boundary / item["axis"]),
            full_node_basis=str(graph / "node_basis.npy"), basis_columns=[0, item["K"]],
            normalized_node_operator=str(graph / "normalized_node_operator.npz"),
            analysis_center=str(graph / item["analysis_center"]), complete_ranking=str(ranking / "ranking.npy"),
            ranked_physical_node_ids=str(ranking / "ranked_node_ids.npy")),
        preprocessing=dict(graph_coordinate=item["graph_coordinate"], boundary_coordinate=item["boundary_coordinate"],
            boundary_to_graph=item["boundary_to_graph"], filling=item["filling"],
            fitted_parameter_files={key: str(boundary / name) for key, name in item["parameters"].items()},
            analysis_center_operation="subtract_original_fitting_analysis_center_only_never_held_recenter"),
        mandatory_nodes=[], reserved_nodes=[], all_budgets_use_one_saved_ranking_prefix=True,
        observation_or_held_or_future_arrays_required=False, legacy_digest_schema_claimed=False)


def required_files(case):
    spec = definition(case)
    return (list(spec["source_records"].values()) +
        [value for key, value in spec["arrays"].items() if key != "basis_columns"] +
        list(spec["preprocessing"]["fitted_parameter_files"].values()))


def _json(path):
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if type(value) is not dict:
        raise ValueError("source record must be a JSON object")
    return value


@dataclass(frozen=True)
class Guidance:
    physical_node_ids: Any
    row_ids: Any
    low_frequency_basis: Any
    complete_ranking: Any
    ranked_physical_node_ids: Any
    normalized_laplacian: Any
    analysis_center: Any
    fitted_parameters: dict
    manifest: dict

    @property
    def K_op(self):
        return self.manifest["K_op"]

    @property
    def deployable_capacity(self):
        return self.manifest["deployable_capacity"]

    def common_decoder_guidance(self):
        """Numerical row coordinates for existing decoders, with explicit ID map.

        This supplies only guidance, not a Stage2 work order or target transform.
        The physical-ID map is kept separately rather than coercing station codes.
        """
        return dict(node_ids=self.row_ids, low_frequency_basis=self.low_frequency_basis,
            complete_ranking=self.complete_ranking, K_op=self.K_op,
            deployable_capacity=self.deployable_capacity)

    def graph_signal_guidance(self):
        return dict(self.common_decoder_guidance(), normalized_laplacian=self.normalized_laplacian)

    def sample_lmmse_guidance(self):
        return self.common_decoder_guidance()

    def centered_graph_input(self, boundary_model_input):
        """Convert supplied own-boundary model input into the saved graph domain."""
        import numpy as np
        value = np.asarray(boundary_model_input)
        if value.dtype != np.float64 or value.ndim != 2 or value.shape[1] != len(self.row_ids):
            raise ValueError("own-boundary model input must have float64 [time,N] axes")
        if self.manifest["preprocessing"]["boundary_to_graph"] == "z_times_scale_plus_center":
            value = value * self.fitted_parameters["scale"] + self.fitted_parameters["center"]
        return value - self.analysis_center


def load_guidance(manifest_path, *, expected_definition=None):
    """Read actual saved guidance assets; no eigensolve, projection or reranking.

    During publication ``manifest_path`` may be the exact in-memory definition.
    The same consumer reads the subsequently published ``guidance.json``.
    """
    import numpy as np
    import scipy.sparse as sp
    spec = manifest_path if type(manifest_path) is dict else _json(manifest_path)
    expected = definition(spec["case"]) if expected_definition is None else expected_definition
    if spec != expected:
        raise ValueError("fixed accepted full-training guidance source definition differs")
    item = CASES[spec["case"]]
    graph, boundary, ranking = (_json(spec["source_records"][name]) for name in ("graph", "boundary", "ranking"))
    n, k = spec["N"], spec["K_op"]
    if (graph.get("schema") != item["graph_schema"] or graph.get("scheduler_task_id") != spec["graph_task"]
            or graph.get("scale_id") != spec["scale_id"] or graph.get("view") != "full_training"
            or graph.get("state") != "TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY"
            or graph.get("source_view") != str(Path(spec["source_records"]["boundary"]).parent).replace("\\", "/")
            or graph.get("held_block_read") is not False or graph.get("validation_or_future_read") is not False
            or boundary.get("scale_id") != spec["scale_id"] or boundary.get("summary", {}).get("name") != "full_training"
            or boundary.get("source_unit") != spec["source_unit"]
            or (graph.get("summary", {}).get("physical_node_count"), graph.get("summary", {}).get("K_op")) != (n, k)):
        raise ValueError("original graph/full-training boundary source, domain or N/K differs")
    if (ranking.get("schema") != RANKING_NAME or ranking.get("scheduler_task_id") != spec["ranking_task"]
            or ranking.get("original_graph_task") != spec["graph_task"] or ranking.get("case") != spec["case"]
            or ranking.get("scale_id") != spec["scale_id"] or ranking.get("view") != "full_training"
            or ranking.get("state") != "FULL_TRAINING_COMPLETE_ROW_RANKING_PUBLISHED_ONLY"
            or ranking.get("original_graph_complete") != spec["source_records"]["graph"]
            or ranking.get("original_boundary_manifest") != spec["source_records"]["boundary"]
            or (ranking.get("summary", {}).get("N"), ranking.get("summary", {}).get("K_op")) != (n, k)):
        raise ValueError("original accepted ranking belongs to another graph/axis/view")
    arrays = spec["arrays"]
    ids = np.load(arrays["physical_node_ids"], allow_pickle=False)
    source_ids = np.load(arrays["boundary_node_ids"], allow_pickle=False)
    basis = np.load(arrays["full_node_basis"], mmap_mode="r", allow_pickle=False)
    order = np.load(arrays["complete_ranking"], allow_pickle=False)
    ranked_ids = np.load(arrays["ranked_physical_node_ids"], allow_pickle=False)
    center = np.load(arrays["analysis_center"], allow_pickle=False)
    parameters = {key: np.load(path, allow_pickle=False)
                  for key, path in spec["preprocessing"]["fitted_parameter_files"].items()}
    operator = sp.load_npz(arrays["normalized_node_operator"])
    if (str(ids.dtype) != spec["physical_id_dtype"] or ids.shape != (n,)
            or source_ids.dtype != ids.dtype or not np.array_equal(source_ids, ids)
            or basis.dtype != np.float64 or basis.shape != (n, n)
            or order.dtype != np.int64 or order.shape != (n,)
            or ranked_ids.dtype != ids.dtype or not np.array_equal(ranked_ids, ids[order])
            or center.dtype != np.float64 or center.shape != (n,)
            or not sp.isspmatrix_csr(operator) or operator.dtype != np.float64 or operator.shape != (n, n)):
        raise ValueError("new guidance array join has inconsistent source axis/coordinate/dtype/shape")
    if (not np.array_equal(np.sort(order), np.arange(n, dtype=np.int64))
            or not np.isfinite(center).all() or not np.isfinite(operator.data).all()
            or any(value.dtype != np.float64 or value.shape != (n,) or not np.isfinite(value).all()
                   for value in parameters.values())
            or ("scale" in parameters and np.any(parameters["scale"] <= 0))):
        raise ValueError("new joined ranking/analysis center/fitted preprocessing parameters differ")
    # Source science is accepted already: do not recompute Gram, residuals or ranking.
    return Guidance(ids, np.arange(n, dtype=np.int64), basis[:, :k], order, ranked_ids,
                    operator, center, parameters, spec)


def publish(case, *, task, node, np, scipy):
    paths = locations(case)
    output = Path(paths["output"])
    output.mkdir()  # New identity only; a partial or accepted publication is never overwritten.
    spec = definition(case)
    with (output / "guidance.json").open("x", encoding="utf-8") as stream:
        json.dump(spec, stream, sort_keys=True, ensure_ascii=False, allow_nan=False)
        stream.write("\n")
    guidance = load_guidance(output / "guidance.json")
    # Both numerical consumers really receive the joined arrays, not invented completion fields.
    graph_signal, lmmse = guidance.graph_signal_guidance(), guidance.sample_lmmse_guidance()
    for value in (graph_signal, lmmse):
        if value["low_frequency_basis"].shape != (spec["N"], spec["K_op"]) or value["complete_ranking"] is not guidance.complete_ranking:
            raise ValueError("numerical guidance consumer did not receive the actual source arrays")
    report = dict(schema=NAME, state="SOURCE_BOUND_TRAIN_ONLY_DEPLOYMENT_GUIDANCE_PUBLISHED",
        case=case, scale_id=spec["scale_id"], view="full_training", N=spec["N"], K_op=spec["K_op"],
        graph_task=spec["graph_task"], ranking_task=spec["ranking_task"], scheduler_task_id=task, node=node,
        uid=1004, gid=1008, source_definition=spec,
        summary=dict(physical_id_dtype=str(guidance.physical_node_ids.dtype), row_index_dtype=str(guidance.row_ids.dtype),
            low_frequency_basis_shape=list(guidance.low_frequency_basis.shape), normalized_operator_shape=list(guidance.normalized_laplacian.shape),
            operator_nnz=int(guidance.normalized_laplacian.nnz), original_axis_join=True, original_ranked_id_join=True,
            complete_saved_ranking_consumed=True, graph_signal_guidance_loaded=True, sample_lmmse_guidance_loaded=True,
            original_analysis_center_loaded=True, fitted_parameter_names=sorted(guidance.fitted_parameters)),
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__),
        arrays_copied_or_republished=False, new_hashes_computed=False, graph_refit=False, eigensolve_run=False,
        ranking_recomputed=False, K_reselected=False, original_numerical_acceptance_repeated=False,
        observation_or_held_or_future_arrays_read=False, stage2_work_order_or_target_domain_claimed=False,
        stage2_science_run=False, complete_stage1b_mechanism=False, scientific_acceptance=False)
    with (output / "complete.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, ensure_ascii=False, allow_nan=False)
        stream.write("\n")
    return report


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=tuple(CASES), required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="SOURCE_BOUND_GUIDANCE_NOT_EXECUTED", definition=definition(args.case))))
        return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r"t\d+", task) is None or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != Path(PYTHON).resolve() or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(name) != "1" for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("actual Scheduleurm CPU-node/fixed snapshot/runtime/BLAS1 context required")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if available < MEMORY_BYTES // 1024 or len(os.sched_getaffinity(0)) < 1:
        raise RuntimeError("guidance source join requires one affinity CPU and4GiB available")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import scipy
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("accepted Python/NumPy runtime differs")
    print(json.dumps(publish(args.case, task=task, node=node, np=np, scipy=scipy), sort_keys=True, allow_nan=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
