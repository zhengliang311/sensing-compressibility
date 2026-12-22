"""One SimBench L0 own-training analytic covariance fit, with no held-out inputs."""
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

NAME = "stage2_simbench_l0_train_only_covariance_20261111_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
BOUNDARY = ROOT / "data/stage2_simbench_power_l0_boundary_v1"
TRAINING = BOUNDARY / "training_graph_input"
BOUNDARY_SCHEMA = "stage2_simbench_power_l0_boundary_v1"
TRAINING_ID = "700da34467c1e281ec17514dcc3ac05bc91b822e369752f53e121898758139a8"
MATH_NAME = "stage2_epa_88101_train_only_shrinkage_covariance_20261104_r1"
MATH_PATH = ROOT / "code_snapshots" / MATH_NAME / (MATH_NAME + ".py")
POLICY = "analytic_ledoit_wolf_spherical_tau_normalized_v1"
RCOND_MIN, MEMORY_BYTES = 1e-10, 4 * 1024**3
NODES = tuple("node%03d" % i for i in range(1, 7))
FIT_SCALARS = ("shrinkage_alpha", "spherical_variance", "dimensionless_delta", "dimensionless_beta", "covariance_rcond_lower_bound")
SPEC = dict(case="simbench_l0", scale_id="simbench_power_L0", N=1942, K_op=81, rows=21082,
    source_unit="voltage_pu", model_coordinate="original_training_standardized_voltage_pu_z",
    first_timestamp_us=1451606400000000, last_timestamp_us=1470579300000000, sampling_seconds=900,
    inverse_transform="model_times_saved_training_scale_voltage_pu_plus_saved_training_center_voltage_pu")
PREPROCESSING = dict(fit_partition="training_only", source_signal="bus_voltage_magnitude_pu",
    location="per_bus_training_mean", scale="max(per_bus_training_population_std,1e-6)",
    transform="(voltage_pu-location)/scale", missing_value_imputation="none_all_source_values_finite")


def specification():
    return dict(SPEC, training_path=TRAINING.as_posix(), output=OUTPUT.as_posix())


def binding_definition():
    return dict(schema=NAME, target=specification(), training_manifest_identity=TRAINING_ID,
        preprocessing=PREPROCESSING, numerical_source=MATH_PATH.as_posix(), numerical_function="fit_training_covariance",
        shrinkage_policy=POLICY, covariance_rcond_lower_bound_min=RCOND_MIN, precision="float64",
        fitting_population="all21082_rows_of_own_saved_standardized_training_voltage",
        observation_semantics="original_all_finite_no_powerflow_failure_no_imputation_no_synthetic_mask_file",
        fitted_mean_role="mean_of_own_saved_model_coordinate_not_raw_voltage_center_or_graph_analysis_center",
        execution=dict(cpu_cores=1, ram_mib=4096, virtual_limit_bytes=MEMORY_BYTES, timeout_seconds=3600,
            blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        validation_or_future_read=False, graph_basis_or_ranking_arrays_read=False,
        preprocessing_or_graph_or_ranking_refit=False, sentinel_or_placement_or_budget_selection=False,
        output_policy="own_fit_arrays_server_only_complete_json_at_most32768B")


def array_contract():
    t, n = SPEC["rows"], SPEC["N"]
    return dict(model=("train_model_input_z.npy", [t,n], "<f8"),
        ids=("bus_ids.npy", [n], "<i8"), timestamps=("train_timestamps_us.npy", [t], "<i8"),
        center=("train_center_voltage_pu.npy", [n], "<f8"),
        scale=("train_scale_voltage_pu.npy", [n], "<f8"))


def source_inputs():
    values = dict(math_source=dict(path=MATH_PATH.as_posix(), max_bytes=65536),
        training_manifest=dict(path=(TRAINING / "manifest.json").as_posix(), max_bytes=32768),
        boundary_complete=dict(path=(BOUNDARY / "complete.json").as_posix(), max_bytes=32768))
    for role, (filename, shape, dtype) in array_contract().items():
        values[role] = dict(path=(TRAINING / filename).as_posix(), max_bytes=int(np.prod(shape)) * np.dtype(dtype).itemsize + 512)
    return values


def validate_metadata(manifest, complete):
    split, preprocessing = manifest.get("split", {}), manifest.get("preprocessing", {})
    train = split.get("training", {})
    if ((manifest.get("schema"), manifest.get("scale_id"), manifest.get("manifest_sha256")) !=
            (BOUNDARY_SCHEMA + "_training_graph_input", SPEC["scale_id"], TRAINING_ID)
            or manifest.get("source_candidate_bus_count") != SPEC["N"] or manifest.get("retained_bus_count") != SPEC["N"]
            or manifest.get("bus_universe") != "fixed_1942_bus_universe_of_1-HVMV-mixed-all-0-sw; all_cached_X_raw_values_finite_and_no_powerflow_failed"
            or manifest.get("full_window_centered_X_used") is not False
            or manifest.get("full_window_data_driven_graph_layers_used") != []
            or manifest.get("validation_observation_identity_included") is not False
            or manifest.get("future_observation_identity_included") is not False
            or split.get("policy") != "fixed_chronological_60_10_30_round_v1" or split.get("sampling_seconds") != SPEC["sampling_seconds"]
            or train != dict(count=SPEC["rows"], first_timestamp_us=SPEC["first_timestamp_us"],
                last_timestamp_us=SPEC["last_timestamp_us"], half_open_rows=[0,SPEC["rows"]])
            or any(preprocessing.get(k) != v for k,v in PREPROCESSING.items())):
        raise ValueError("own original SimBench training population or normalization differs")
    if ((complete.get("schema"), complete.get("scale_id"), complete.get("training_graph_input_manifest_sha256")) !=
            (BOUNDARY_SCHEMA + "_complete", SPEC["scale_id"], TRAINING_ID)
            or complete.get("published_views") != ["training_graph_input", "validation_visible", "sealed_future_preparatory"]
            or complete.get("complete_manifest_published_last") is not True
            or complete.get("scientific_jobs_started") is not False or complete.get("future_evaluation_started") is not False):
        raise ValueError("original boundary publication does not bind this own training manifest")
    for filename, shape, dtype in array_contract().values():
        declaration = manifest.get("artifacts", {}).get(filename, {})
        if (declaration.get("path"), declaration.get("shape"), declaration.get("dtype")) != (
                "training_graph_input/" + filename, shape, dtype):
            raise ValueError("original SimBench training file declaration differs: " + filename)
    return train


def validate_training_arrays(arrays, target=SPEC):
    model, ids, ticks = (arrays[k] for k in ("model", "ids", "timestamps")); t,n = target["rows"],target["N"]
    if (model.shape != (t,n) or model.dtype != np.float64 or not np.isfinite(model).all()
            or ids.shape != (n,) or ids.dtype != np.int64 or len(np.unique(ids)) != n
            or ticks.shape != (t,) or ticks.dtype != np.int64
            or ticks[0] != target["first_timestamp_us"] or ticks[-1] != target["last_timestamp_us"]
            or not np.all(np.diff(ticks) == target["sampling_seconds"] * 1000000)):
        raise ValueError("actual own training model, bus axis or calendar differs")
    for role in ("center", "scale"):
        values = arrays[role]
        if (values.shape != (n,) or values.dtype != np.float64 or not np.isfinite(values).all()
                or (role == "scale" and np.any(values < 1e-6))):
            raise ValueError("original training inverse-transform parameter differs: " + role)
    return model


def load_numerical_module():
    path = Path(MATH_PATH.as_posix())
    if not path.is_file() or not 0 < path.stat().st_size <= 65536:
        raise RuntimeError("accepted direct-training numerical source absent or oversized")
    spec = importlib.util.spec_from_file_location("simbench_retained_covariance_math", path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    if module.POLICY != POLICY or module.RCOND_MIN != RCOND_MIN:
        raise RuntimeError("retained analytic covariance method differs")
    return module


def load_math():
    return dict(numerical_source=str(Path(load_numerical_module().__file__).resolve()), numerical_function="fit_training_covariance")


def fit_bound_training(train, numerical):
    return numerical.fit_training_covariance(train, np=np)


def read_inputs():
    inputs = source_inputs()
    def checked(role):
        item=inputs[role]; path=Path(item["path"])
        if not path.is_file() or not 0 < path.stat().st_size <= item["max_bytes"]:
            raise ValueError("bound own-training input absent or oversized: " + role)
        return path
    manifest, complete = [json.loads(checked(k).read_text(encoding="utf-8")) for k in ("training_manifest", "boundary_complete")]
    validate_metadata(manifest,complete)
    arrays = {role:np.load(checked(role), mmap_mode="r", allow_pickle=False) for role in array_contract()}
    return validate_training_arrays(arrays), arrays["ids"]


def publish(*, task, node, resources):
    directory = Path(OUTPUT.as_posix()); directory.mkdir(parents=True, exist_ok=False)
    numerical=load_numerical_module(); train,ids=read_inputs(); fit=fit_bound_training(train,numerical)
    arrays=dict(mean_model=fit["mean_z"],covariance=fit["covariance"],physical_node_ids=np.asarray(ids),row_indices=np.arange(SPEC["N"],dtype=np.int64))
    for name,value in arrays.items():
        with (directory/(name+".npy")).open("xb") as stream: np.save(stream,value,allow_pickle=False)
    report=dict(schema=NAME,state="OWN_TRAINING_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE",case=SPEC["case"],
        scheduler_task_id=task,node=node,uid=1004,gid=1008,target=specification(),training_rows=SPEC["rows"],
        finite_training_model_cells=int(train.size),observation_semantics=binding_definition()["observation_semantics"],
        model_coordinate=SPEC["model_coordinate"],shrinkage_policy=POLICY,numerical_source=MATH_PATH.as_posix(),
        numerical_function="fit_training_covariance",fit_scalars={key:fit[key] for key in FIT_SCALARS},
        artifacts={name+".npy":dict(shape=list(value.shape),dtype=str(value.dtype)) for name,value in arrays.items()},
        covariance_trace=float(np.trace(fit["covariance"])),covariance_diagonal_min=float(np.diag(fit["covariance"]).min()),
        covariance_symmetry_max_abs=float(np.max(np.abs(fit["covariance"]-fit["covariance"].T))),
        fitted_mean_role=binding_definition()["fitted_mean_role"],inverse_transform=SPEC["inverse_transform"],
        source_inputs=source_inputs(),training_manifest_identity=TRAINING_ID,preprocessing=PREPROCESSING,
        runtime=dict(python=sys.version.split()[0],numpy=np.__version__),start_resources=resources,
        validation_or_future_read=False,raw_train_voltage_read=False,raw_archive_read=False,
        graph_basis_or_ranking_arrays_read=False,preprocessing_or_graph_or_ranking_refit=False,
        sentinel_or_placement_or_budget_selection=False,other_case_fitted_arrays_reused=False,scientific_acceptance=False)
    body=(json.dumps(report,sort_keys=True,allow_nan=False,separators=(",", ":"))+"\n").encode()
    if len(body)>32768: raise RuntimeError("own training-fit summary exceeds32768B")
    with (directory/"complete.json").open("xb") as stream: stream.write(body)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("--write",action="store_true"); args=parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED",target=specification()))); return 0
    if json.loads(Path((SNAPSHOT/(NAME+".json")).as_posix()).read_text(encoding="utf-8")) != binding_definition():
        raise RuntimeError("fixed own-training covariance configuration differs")
    node,task=socket.gethostname().split(".",1)[0],os.environ.get("SCHEDULEURM_TASK_ID","")
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or re.fullmatch(r"t\d+",task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve()!=Path(ROOT).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py")).resolve()
            or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or (sys.version.split()[0],np.__version__)!=("3.10.14","2.1.3")
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm compute-node/runtime/source/BLAS1 context required")
    memory=next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity=len(os.sched_getaffinity(0))
    if memory<MEMORY_BYTES//1024 or affinity<1: raise RuntimeError("own training fit requires1CPU and4GiB live memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES))
    report=publish(task=task,node=node,resources=dict(mem_available_kib=memory,affinity_cpu_count=affinity,virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(dict(state=report["state"],case=SPEC["case"],complete=(OUTPUT/"complete.json").as_posix())),flush=True); return 0


if __name__=="__main__": raise SystemExit(main())
