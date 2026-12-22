"""Observed original-unit M25 training mean; no fitted model or held-out inputs."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

import numpy as np

NAME = "stage2_webtris_raw_training_mean_20261111_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
BOUNDARY = "stage1b_webtris_m25_training_boundary_20261017_r1"
CASE, UNIT = "webtris_l0", "vehicles_per_15_minute_reporting_interval"
N, ROWS, OBSERVED = 743, 4032, 2981017
FIRST, LAST = "2024-01-01T00:00:00.000000", "2024-02-11T23:45:00.000000"
MEMORY_BYTES = 1024**3
NODES = tuple("node%03d" % i for i in range(1, 7))


def binding_definition():
    return dict(schema=NAME, case=CASE, boundary_schema=BOUNDARY, boundary_task="t7278",
        scale_id="webtris_m25_L0", N=N, training_rows=ROWS, observed_training_cells=OBSERVED,
        first=FIRST, last=LAST, step_minutes=15, physical_dtype="<U5", unit=UNIT,
        definition="sum_of_original_observed_training_volume_divided_by_own_observed_count",
        zero_count="mean_nan_and_explicit_unavailable_no_fill", output=(OUTPUT / CASE).as_posix(),
        execution=dict(cpu_cores=1, ram_mib=1024, virtual_limit_bytes=MEMORY_BYTES,
            timeout_seconds=300, blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        validation_or_future_read=False, model_or_graph_or_ranking_refit=False,
        sentinel_or_service_policy_selected=False, small_summary_limit_bytes=32768)


def array_contract():
    return dict(raw=("train_volume.npy", [ROWS, N], "float64"),
        mask=("train_observed.npy", [ROWS, N], "bool"),
        timestamps=("train_timestamps_us.npy", [ROWS], "int64"), ids=("node_ids.npy", [N], "<U5"))


def source_inputs():
    parent = ROOT / "data" / BOUNDARY; boundary = parent / "full_training"
    result = dict(boundary_manifest=dict(path=(boundary / "manifest.json").as_posix(), max_bytes=32768),
        boundary_complete=dict(path=(parent / "complete.json").as_posix(), max_bytes=32768))
    for role, (filename, shape, dtype) in array_contract().items():
        result[role] = dict(path=(boundary / filename).as_posix(), max_bytes=int(np.prod(shape))*np.dtype(dtype).itemsize+512)
    return result


def validate_metadata(manifest, complete):
    summary = manifest.get("summary", {})
    if ((manifest.get("schema"), manifest.get("scale_id"), manifest.get("source_unit")) != (BOUNDARY, "webtris_m25_L0", UNIT)
            or (complete.get("schema"), complete.get("scheduler_task_id"), complete.get("state"), complete.get("scale_id")) !=
                (BOUNDARY, "t7278", "TRAINING_BOUNDARY_PUBLISHED_ONLY", "webtris_m25_L0")
            or complete.get("views", {}).get("full_training") != summary
            or any(value.get("validation_or_future_volume_cells_numerically_parsed") is not False for value in (manifest, complete))
            or (summary.get("name"), summary.get("retained_stations"), summary.get("train_rows"), summary.get("training_observed_count"),
                summary.get("train_first"), summary.get("train_last"), summary.get("scoring_truth"), summary.get("duplicate_timestamp_aggregation")) !=
                ("full_training", N, ROWS, OBSERVED, FIRST, LAST, "raw_observed_volume_mask_only", "sum_min_count_1")):
        raise ValueError("accepted original M25 full-training metadata differs")
    for filename, shape, dtype in array_contract().values():
        if manifest.get("artifacts", {}).get(filename) != dict(shape=shape, dtype=dtype):
            raise ValueError("original raw training declaration differs: " + filename)
    return summary


def observed_mean(raw, mask):
    """Missing cells never enter the numerator; zero traffic is a real observation."""
    if (raw.dtype != np.float64 or raw.ndim != 2 or mask.dtype != np.bool_ or raw.shape != mask.shape
            or np.isinf(raw).any() or not np.array_equal(np.isfinite(raw), mask) or np.any(raw[mask] < 0)):
        raise ValueError("raw training volume/mask semantics differ")
    count = mask.sum(axis=0, dtype=np.int64)
    total = np.sum(np.where(mask, raw, 0.), axis=0, dtype=np.float64)
    mean = np.full(raw.shape[1], np.nan, dtype=np.float64)
    np.divide(total, count, out=mean, where=count > 0)
    if not np.isfinite(mean[count > 0]).all():
        raise ValueError("observed training mean is nonfinite")
    return mean, count


def read_inputs():
    paths = source_inputs()
    def checked(role):
        item = paths[role]; path = Path(item["path"])
        if not path.is_file() or not 0 < path.stat().st_size <= item["max_bytes"]:
            raise ValueError("bound training input absent or oversized: " + role)
        return path
    validate_metadata(*[json.loads(checked(k).read_text(encoding="utf-8")) for k in ("boundary_manifest", "boundary_complete")])
    arrays = {k:np.load(checked(k), mmap_mode="r", allow_pickle=False) for k in array_contract()}
    for role, (_, shape, dtype) in array_contract().items():
        if list(arrays[role].shape) != shape or arrays[role].dtype != np.dtype(dtype):
            raise ValueError("actual original training array axis differs: " + role)
    ticks, ids = arrays["timestamps"], arrays["ids"]
    if (len(np.unique(ids)) != N or ticks[0] != int(np.datetime64(FIRST, "us").astype(np.int64))
            or ticks[-1] != int(np.datetime64(LAST, "us").astype(np.int64))
            or not np.all(np.diff(ticks) == 15*60*1000000) or int(arrays["mask"].sum()) != OBSERVED):
        raise ValueError("actual original training calendar/physical identity/count differs")
    return arrays


def publish(task, node, resources):
    directory = Path(OUTPUT / CASE); directory.mkdir(parents=True, exist_ok=False)
    inputs = read_inputs(); mean, count = observed_mean(inputs["raw"], inputs["mask"])
    arrays = dict(mean_raw_volume=mean, observed_training_count=count, physical_node_ids=np.asarray(inputs["ids"]))
    for name, value in arrays.items():
        with (directory / (name+".npy")).open("xb") as stream: np.save(stream, value, allow_pickle=False)
    available = count > 0
    report = dict(schema=NAME, state="ORIGINAL_UNIT_TRAINING_REFERENCE_PUBLISHED_ONLY", case=CASE,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, boundary_task="t7278", N=N,
        training_rows=ROWS, first=FIRST, last=LAST, unit=UNIT, source_inputs=source_inputs(),
        definition=binding_definition()["definition"], observed_training_cells=int(count.sum()),
        minimum_station_observations=int(count.min()), maximum_station_observations=int(count.max()),
        available_station_count=int(available.sum()), unavailable_station_count=int((~available).sum()),
        unavailable_physical_ids=inputs["ids"][~available].tolist(), zero_count_mean="nan_not_filled",
        minimum_available_mean=float(mean[available].min()) if available.any() else None,
        maximum_available_mean=float(mean[available].max()) if available.any() else None,
        artifacts={k+".npy":dict(shape=list(v.shape),dtype=str(v.dtype)) for k,v in arrays.items()},
        runtime=dict(python=sys.version.split()[0],numpy=np.__version__), start_resources=resources,
        validation_or_future_read=False, raw_archive_read=False, model_or_graph_or_ranking_refit=False,
        sentinel_or_service_policy_selected=False, scientific_acceptance=False)
    body = (json.dumps(report, sort_keys=True, allow_nan=False, separators=(",", ":"))+"\n").encode()
    if len(body) > 32768: raise RuntimeError("training-reference summary exceeds32768B")
    with (directory / "complete.json").open("xb") as stream: stream.write(body)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", binding=binding_definition()))); return 0
    if json.loads(Path(SNAPSHOT / (NAME+".json")).read_text(encoding="utf-8")) != binding_definition():
        raise RuntimeError("installed fixed training-reference configuration differs")
    node, task = socket.gethostname().split(".",1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(),os.getgid()) != (1004,1008) or re.fullmatch(r"t\d+",task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME+".py")).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or (sys.version.split()[0],np.__version__) != ("3.10.14","2.1.3")
            or any(os.environ.get(k) != "1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm compute-node/runtime/source/BLAS1 context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES//1024 or affinity < 1: raise RuntimeError("training reference requires1CPU and1GiB live memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES))
    report = publish(task,node,dict(mem_available_kib=memory,affinity_cpu_count=affinity,virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(dict(state=report["state"],complete=(OUTPUT/CASE/"complete.json").as_posix())),flush=True)
    return 0


if __name__ == "__main__": raise SystemExit(main())
