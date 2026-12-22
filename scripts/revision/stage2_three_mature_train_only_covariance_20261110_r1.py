"""Three own-training analytic covariance fits; no service or validation inputs."""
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

NAME = "stage2_three_mature_train_only_covariance_20261110_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
MATH_NAME = "stage2_epa_88101_train_only_shrinkage_covariance_20261104_r1"
MATH_PATH = ROOT / "code_snapshots" / MATH_NAME / (MATH_NAME + ".py")
GUIDANCE_NAME = "stage1b_source_bound_train_only_guidance_20261020_r2"
POLICY = "analytic_ledoit_wolf_spherical_tau_normalized_v1"
RCOND_MIN, MEMORY_BYTES = 1e-10, 4 * 1024**3
FIT_SCALARS = ("shrinkage_alpha", "spherical_variance", "dimensionless_delta", "dimensionless_beta", "covariance_rcond_lower_bound")
NODES = tuple("node%03d" % i for i in range(1, 7))
CASES = {
    "eea_l0": dict(N=146, K_op=103, rows=35064, scale_id="eea_hourly_pm25_germany_L0",
        boundary="stage1b_eea_germany_calendar_boundary_20261017_r1", boundary_task="t7160",
        graph="stage1b_eea_air_graph_20261017_r1__full_training", graph_task="t7273",
        guidance_case="eea_l0", guidance_task="t12114", ranking_task="t11468",
        physical_dtype="<U7", model="train_model_input_z.npy", unit="ug/m3",
        coordinate="filled_pm25_z", center="train_center_pm25.npy", scale="train_scale_pm25.npy",
        inverse="identity", inverse_formula="model_times_saved_training_scale_plus_saved_training_center",
        first="2018-01-01T00:00:00.000000", last="2021-12-31T23:00:00.000000", step_minutes=60,
        time_basis="UTC", count=4949852, count_field="training_observed_count", n_field="retained_stations",
        future_field="validation_or_future_values_decoded",
        semantic_fields=dict(scoring_truth="raw_observed_mask_only_not_imputed_values",
            fitting_initial_gap_fill="training_observed_mean_then_forward_fill",
            location_scale_fit_partition="this_view_training_block_observed_values_only")),
    "webtris_l0": dict(N=743, K_op=123, rows=4032, scale_id="webtris_m25_L0",
        boundary="stage1b_webtris_m25_training_boundary_20261017_r1", boundary_task="t7278",
        graph="stage1b_webtris_traffic_graph_20261018_r1__full_training", graph_task="t8397",
        guidance_case="webtris_l0", guidance_task="t12115", ranking_task="t11469",
        physical_dtype="<U5", model="train_model_input_centered_log1p.npy", unit="vehicles_per_15_minute_reporting_interval",
        coordinate="filled_log1p_volume_minus_fitting_observed_mean", center="train_center_log1p_volume.npy", scale=None,
        inverse="expm1", inverse_formula="expm1_of_model_plus_saved_training_log1p_center_no_extra_scaling",
        first="2024-01-01T00:00:00.000000", last="2024-02-11T23:45:00.000000", step_minutes=15,
        time_basis="original_report_calendar_no_timezone_conversion", count=2981017, count_field="training_observed_count",
        n_field="retained_stations", future_field="validation_or_future_volume_cells_numerically_parsed",
        semantic_fields=dict(scoring_truth="raw_observed_volume_mask_only", duplicate_timestamp_aggregation="sum_min_count_1",
            model_signal="log1p_volume_centered_by_this_view_training_observed_mean",
            fitting_initial_gap_fill="training_observed_log1p_mean_then_forward_fill")),
    "tamu_load_l0": dict(N=1125, K_op=951, rows=4368, scale_id="tamu_load_N1125",
        boundary="stage1b_tamu_load_calendar_boundary_20261018_r1", boundary_task="t8507",
        graph="stage1b_tamu_load_training_graph_20261018_r1__full_training", graph_task="t10578",
        guidance_case="tamu_load", guidance_task="t12116", ranking_task="t11470",
        physical_dtype="int64", model="train_model_input_centered_mw.npy", unit="MW",
        coordinate="filled_MW_minus_fitting_observed_mean", center="train_center_mw.npy", scale=None,
        inverse="identity", inverse_formula="model_plus_saved_training_MW_center_no_extra_scaling",
        first="2016-01-01T00:00:00.000000", last="2016-06-30T23:00:00.000000", step_minutes=60,
        time_basis="source_unspecified_preserved_calendar_labels", count=4914000,
        count_field="training_complete_observed_bus_hours", n_field="retained_buses",
        future_field="validation_or_future_numeric_cells_parsed",
        semantic_fields=dict(scoring_truth="original_complete_bus_observation_mask_not_filled_truth",
            contribution_aggregation="sum_only_if_all_named_contributions_finite_else_missing",
            model_signal="causally_filled_MW_minus_this_view_fitting_complete_observation_mean_MW",
            log1p_applied=False, standard_deviation_scaling=False, zero_load_is_valid_observation=True))}


def specification(case):
    item = dict(CASES[case]); boundary = ROOT / "data" / item["boundary"]
    return dict(item, case=case, boundary_path=(boundary / "full_training").as_posix(),
        boundary_complete=(boundary / "complete.json").as_posix(),
        graph_path=(ROOT / "data" / item["graph"]).as_posix(),
        guidance_path=(ROOT / "data" / (GUIDANCE_NAME + "__" + item["guidance_case"])).as_posix(),
        output=(OUTPUT / case).as_posix())


def binding_definition():
    return dict(schema=NAME, cases={case: specification(case) for case in CASES},
        numerical_source=MATH_PATH.as_posix(), numerical_function="fit_training_covariance",
        original_method="stage2_train_only_sample_lmmse_validation.fit_train_only_shrinkage_covariance analytic numerical segment",
        shrinkage_policy=POLICY, covariance_rcond_lower_bound_min=RCOND_MIN, precision="float64",
        fitting_population="all_rows_of_own_saved_causal_filled_training_model_coordinate_not_pairwise_complete_cases",
        raw_mask_role="preserved_training_observation_identity_and_count_not_an_imputed_truth_or_covariance_weight",
        fitted_mean_role="mean_of_own_saved_model_coordinate_not_raw_preprocessing_center_or_graph_analysis_center",
        execution=dict(tasks=3, cpu_cores_per_task=1, ram_mib=4096, virtual_limit_bytes=MEMORY_BYTES,
            timeout_seconds=3600, blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        validation_or_future_read=False, basis_ranking_or_budget_arrays_read=False,
        preprocessing_or_graph_or_ranking_refit=False, sentinel_or_placement_or_budget_selection=False,
        output_policy="own_fit_arrays_server_only_complete_json_at_most32768B")


def array_contract(case):
    s = specification(case); t, n = s["rows"], s["N"]
    result = dict(model=(s["model"], [t,n], "float64"), mask=("train_observed.npy", [t,n], "bool"),
        timestamps=("train_timestamps_us.npy", [t], "int64"), ids=("node_ids.npy", [n], s["physical_dtype"]),
        center=(s["center"], [n], "float64"))
    if s["scale"]: result["scale"] = (s["scale"], [n], "float64")
    return result


def source_inputs(case):
    s = specification(case); boundary = PurePosixPath(s["boundary_path"])
    result = dict(math_source=dict(path=MATH_PATH.as_posix(), max_bytes=65536),
        boundary_manifest=dict(path=(boundary / "manifest.json").as_posix(), max_bytes=32768),
        boundary_complete=dict(path=s["boundary_complete"], max_bytes=32768),
        guidance_complete=dict(path=(PurePosixPath(s["guidance_path"]) / "complete.json").as_posix(), max_bytes=32768),
        guidance_physical_ids=dict(path=(PurePosixPath(s["graph_path"]) / "node_ids.npy").as_posix(),
            max_bytes=s["N"] * np.dtype(s["physical_dtype"]).itemsize + 512))
    for role, (filename, shape, dtype) in array_contract(case).items():
        result[role] = dict(path=(boundary / filename).as_posix(), max_bytes=int(np.prod(shape)) * np.dtype(dtype).itemsize + 512)
    return result


def load_numerical_module():
    path = Path(MATH_PATH.as_posix())
    if not path.is_file() or not 0 < path.stat().st_size <= 65536:
        raise RuntimeError("accepted direct-training numerical source absent or oversized")
    spec = importlib.util.spec_from_file_location("mature_cases_retained_covariance_math", path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    if module.POLICY != POLICY or module.RCOND_MIN != RCOND_MIN:
        raise RuntimeError("retained analytic shrinkage method differs")
    return module


def load_math():
    return dict(numerical_source=str(Path(load_numerical_module().__file__).resolve()),
        numerical_function="fit_training_covariance")


def validate_metadata(case, manifest, complete, guidance):
    s = specification(case); summary = manifest.get("summary", {}); g = guidance.get("source_definition", {})
    if ((manifest.get("schema"), manifest.get("scale_id"), manifest.get("source_unit")) !=
            (s["boundary"], s["scale_id"], s["unit"])
            or (complete.get("schema"), complete.get("scheduler_task_id"), complete.get("state"), complete.get("scale_id")) !=
                (s["boundary"], s["boundary_task"], "TRAINING_BOUNDARY_PUBLISHED_ONLY", s["scale_id"])
            or complete.get("views", {}).get("full_training") != summary
            or manifest.get(s["future_field"]) is not False or complete.get(s["future_field"]) is not False
            or (summary.get("name"), summary.get(s["n_field"]), summary.get("train_rows"), summary.get(s["count_field"]),
                summary.get("train_first"), summary.get("train_last")) !=
                ("full_training", s["N"], s["rows"], s["count"], s["first"], s["last"])
            or any(summary.get(k) != v for k,v in s["semantic_fields"].items())):
        raise ValueError("own accepted full-training boundary/calendar/semantics differ")
    for filename, shape, dtype in array_contract(case).values():
        if manifest.get("artifacts", {}).get(filename) != dict(shape=shape, dtype=dtype):
            raise ValueError("own training array declaration differs: " + filename)
    expected_identity = (GUIDANCE_NAME, s["guidance_task"], "SOURCE_BOUND_TRAIN_ONLY_DEPLOYMENT_GUIDANCE_PUBLISHED",
        s["guidance_case"], s["scale_id"], "full_training", s["N"], s["K_op"], s["graph_task"], s["ranking_task"])
    keys = ("schema", "scheduler_task_id", "state", "case", "scale_id", "view", "N", "K_op", "graph_task", "ranking_task")
    paths = source_inputs(case); parameters = {key: paths[key]["path"] for key in ("center", "scale") if key in paths}
    if (tuple(guidance.get(k) for k in keys) != expected_identity
            or guidance.get("observation_or_held_or_future_arrays_read") is not False
            or (g.get("N"), g.get("K_op"), g.get("physical_id_dtype"), g.get("source_unit")) !=
                (s["N"], s["K_op"], s["physical_dtype"], s["unit"])
            or g.get("source_records", {}).get("boundary") != paths["boundary_manifest"]["path"]
            or g.get("arrays", {}).get("physical_node_ids") != paths["guidance_physical_ids"]["path"]
            or g.get("arrays", {}).get("boundary_node_ids") != paths["ids"]["path"]
            or g.get("preprocessing", {}).get("boundary_coordinate") != s["coordinate"]
            or g.get("preprocessing", {}).get("fitted_parameter_files") != parameters):
        raise ValueError("accepted guidance does not identify this own training axis/coordinate")
    return summary


def validate_training_arrays(s, arrays):
    t, n = s["rows"], s["N"]
    model, mask, ids, ticks = (arrays[k] for k in ("model", "mask", "ids", "timestamps"))
    if (model.shape != (t,n) or model.dtype != np.float64 or not np.isfinite(model).all()
            or mask.shape != (t,n) or mask.dtype != np.bool_ or int(mask.sum()) != s["count"]
            or ids.shape != (n,) or ids.dtype != np.dtype(s["physical_dtype"]) or len(np.unique(ids)) != n
            or arrays["guidance_physical_ids"].dtype != ids.dtype or not np.array_equal(arrays["guidance_physical_ids"], ids)
            or ticks.shape != (t,) or ticks.dtype != np.int64
            or ticks[0] != int(np.datetime64(s["first"], "us").astype(np.int64))
            or ticks[-1] != int(np.datetime64(s["last"], "us").astype(np.int64))
            or not np.all(np.diff(ticks) == s["step_minutes"] * 60 * 1000000)):
        raise ValueError("actual own training model/mask/physical axis/calendar differs")
    for name in ("center", "scale"):
        if name in arrays:
            value = arrays[name]
            if value.shape != (n,) or value.dtype != np.float64 or not np.isfinite(value).all() or (name == "scale" and np.any(value <= 0)):
                raise ValueError("original inverse-transform parameter differs: " + name)
    return model


def read_inputs(case):
    paths = source_inputs(case)
    def checked(role):
        item = paths[role]; path = Path(item["path"])
        if not path.is_file() or not 0 < path.stat().st_size <= item["max_bytes"]:
            raise ValueError("bound training input absent or oversized: " + role)
        return path
    metadata = [json.loads(checked(k).read_text(encoding="utf-8"))
        for k in ("boundary_manifest", "boundary_complete", "guidance_complete")]
    summary = validate_metadata(case, *metadata)
    arrays = {k: np.load(checked(k), mmap_mode="r", allow_pickle=False)
        for k in (*array_contract(case), "guidance_physical_ids")}
    train = validate_training_arrays(specification(case), arrays)
    return train, arrays["ids"], summary


def fit_bound_training(train, numerical):
    # The existing direct-matrix entry is the reviewed original analytic segment.
    # Its module's EPA publisher/read_inputs/main are not called or rebound.
    return numerical.fit_training_covariance(train, np=np)


def publish(case, *, task, node, resources):
    s = specification(case); directory = Path(s["output"])
    directory.mkdir(parents=True, exist_ok=False)
    numerical = load_numerical_module(); train, ids, summary = read_inputs(case)
    fit = fit_bound_training(train, numerical)
    arrays = dict(mean_model=fit["mean_z"], covariance=fit["covariance"], physical_node_ids=np.asarray(ids),
        row_indices=np.arange(s["N"], dtype=np.int64))
    for name, value in arrays.items():
        with (directory / (name + ".npy")).open("xb") as stream: np.save(stream, value, allow_pickle=False)
    report = dict(schema=NAME, state="OWN_TRAINING_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE", case=case,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, target=s, training_rows=s["rows"],
        observed_training_cells=summary[s["count_field"]], model_coordinate=s["coordinate"],
        shrinkage_policy=POLICY, numerical_source=MATH_PATH.as_posix(), numerical_function="fit_training_covariance",
        fit_scalars={key:fit[key] for key in FIT_SCALARS},
        artifacts={name+".npy":dict(shape=list(value.shape),dtype=str(value.dtype)) for name,value in arrays.items()},
        covariance_trace=float(np.trace(fit["covariance"])), covariance_diagonal_min=float(np.diag(fit["covariance"]).min()),
        covariance_symmetry_max_abs=float(np.max(np.abs(fit["covariance"]-fit["covariance"].T))),
        fit_population=binding_definition()["fitting_population"], raw_mask_role=binding_definition()["raw_mask_role"],
        fitted_mean_role=binding_definition()["fitted_mean_role"], inverse_transform=s["inverse_formula"],
        source_inputs=source_inputs(case), runtime=dict(python=sys.version.split()[0], numpy=np.__version__), start_resources=resources,
        validation_or_future_read=False, basis_ranking_or_budget_arrays_read=False, raw_archive_read=False,
        preprocessing_or_graph_or_ranking_refit=False, sentinel_or_placement_or_budget_selection=False,
        EPA_fitted_arrays_reused=False, PeMS_FormalWorkOrder_claimed=False, scientific_acceptance=False)
    body = (json.dumps(report, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()
    if len(body) > 32768: raise RuntimeError("own training-fit summary exceeds32768B")
    with (directory / "complete.json").open("xb") as stream: stream.write(body)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=tuple(CASES), required=True); parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", target=specification(args.case)))); return 0
    if json.loads(Path((SNAPSHOT / (NAME + ".json")).as_posix()).read_text(encoding="utf-8")) != binding_definition():
        raise RuntimeError("fixed three-case covariance configuration differs")
    node, task = socket.gethostname().split(".",1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004,1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME+".py")).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or (sys.version.split()[0],np.__version__) != ("3.10.14","2.1.3")
            or any(os.environ.get(k) != "1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm compute-node/runtime/source/BLAS1 context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES//1024 or affinity < 1: raise RuntimeError("own training fit requires1CPU and4GiB live memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES))
    report = publish(args.case,task=task,node=node,resources=dict(mem_available_kib=memory,affinity_cpu_count=affinity,virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(dict(state=report["state"],case=args.case,complete=(OUTPUT/args.case/"complete.json").as_posix())),flush=True)
    return 0


if __name__ == "__main__": raise SystemExit(main())
