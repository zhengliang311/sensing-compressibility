"""One V3 case: original-unit observed variation and pre-shrinkage spectral entropy."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

import numpy as np

NAME = "sensing_v3_training_scalars_20261213_r1"
CONFIG_NAME = "sensing_v3_training_inputs_20261213_r1.json"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
NODES = tuple("node%03d" % i for i in range(1, 7))
MEMORY_BYTES = 4 * 1024**3
STATE = "TRAINING_SCALARS_PUBLISHED_PENDING_ACCEPTANCE"
PARTITION = ("candidate_row_positions", "candidate_physical_ids",
             "fixed_sentinel_row_positions", "fixed_sentinel_physical_ids")


def binding_definition():
    here = Path(__file__).resolve().parent
    folder = here if here == Path(str(SNAPSHOT)).resolve() else here.parents[1] / "configs"
    return json.loads((folder / CONFIG_NAME).read_text(encoding="utf-8"))


CASES = {item["case_id"]: item for item in binding_definition()["cases"]}


def specification(case):
    target = CASES[case]
    output = OUTPUT / case
    keys = ("case_id", "source_case", "holdout_family", "network_type", "domain", "N", "K",
            "n_candidate", "n_sentinel", "sentinel_policy", "partition_task", "fit_task",
            "training_rows", "observed_cells", "unit", "model_coordinate", "time_basis")
    expected = dict(schema=NAME, state=STATE, case=case, **{k: target[k] for k in keys},
                    validation_or_future_read=False, service_labels_read=False, scientific_acceptance=False)
    return dict(case=case, output=str(output), complete=str(output / "complete.json"),
                resources=dict(cpu_cores=1, ram_mib=4096, timeout_seconds=3600), expected_complete=expected)


def array_contract(s):
    t, n, dtype = s["training_rows"], s["N"], s["id_dtype"]
    contract = {"id": ((n,), dtype), "time": ((t,), "int64"), "model": ((t, n), "float64"),
                "center": ((n,), "float64")}
    if s["source_group"] != "simbench":
        contract.update(raw=((t, n), "float64"), mask=((t, n), "bool"))
    if s["scale_file"]:
        contract["scale"] = ((n,), "float64")
    if s["holdout_family"] == "WebTRIS":
        contract.update(center_ids=((n,), dtype), model_center=((n,), "float64"))
    if s["partition_access"] == "directory":
        for key in PARTITION:
            count = s["n_candidate"] if key.startswith("candidate") else s["n_sentinel"]
            contract[key] = ((count,), "int64" if key.endswith("positions") else dtype)
    return contract


def source_inputs(case):
    s = CASES[case]
    training, partition = PurePosixPath(s["training_dir"]), PurePosixPath(s["partition_path"])
    inputs = {}
    for key, (shape, dtype) in array_contract(s).items():
        if key in PARTITION:
            path = partition / (key + ".npy")
        else:
            path = training / s[key + "_file"]
            if not (path.name.startswith("train_") or path.name in
                    ("bus_ids.npy", "node_ids.npy", "mean_raw_volume.npy", "physical_node_ids.npy")):
                raise ValueError("unexpected training asset: " + key)
        inputs[key] = dict(path=str(path), kind="array", max_bytes=int(np.prod(shape)) * np.dtype(dtype).itemsize + 512)
    if s["source_group"] == "epa":
        inputs["partition"] = dict(path=str(partition), kind="json", max_bytes=32768)
    return inputs


def epa_partition(s, report):
    rows = [row for row in report["results"] if row["case"] == s["source_case"]]
    if (report["state"] != "ADOPTED_BASELINE_AND_FIXED_SENTINEL_TRAINING_IDS_BOUND_ONLY"
            or report["scheduler_task_id"] != s["partition_task"] or len(rows) != 1):
        raise ValueError("EPA partition identity differs")
    row = rows[0]
    if ((row["original_training_N"], row["original_K"], row["guidance_task"], row["fit_task"])
            != (s["N"], s["K"], s["ranking_task"], s["fit_task"])
            or row["candidate_row_positions"] + row["fixed_sentinel_row_positions"] != row["ranking_row_positions"]
            or row["candidate_physical_ids"] + row["fixed_sentinel_physical_ids"] != row["ranked_physical_ids"]):
        raise ValueError("EPA training ranking or tail differs")
    return {key: np.asarray(row[key]) for key in PARTITION}


def read_inputs(case):
    arrays = {}
    for key, item in source_inputs(case).items():
        path = Path(item["path"])
        if not path.is_file() or not 0 < path.stat().st_size <= item["max_bytes"]:
            raise ValueError("missing or oversized training input: " + key)
        if key == "partition":
            arrays.update(epa_partition(CASES[case], json.loads(path.read_text(encoding="utf-8"))))
        else:
            arrays[key] = np.load(path, mmap_mode="r", allow_pickle=False)
    return arrays


def check_axes(s, arrays):
    for key, (shape, dtype) in array_contract(s).items():
        a = arrays[key]
        if a.shape != shape or a.dtype != np.dtype(dtype):
            raise ValueError("training shape or dtype differs: " + key)
    ids = arrays["id"]
    positions = np.concatenate((arrays["candidate_row_positions"], arrays["fixed_sentinel_row_positions"]))
    if (len(np.unique(ids)) != s["N"] or positions.dtype != np.int64
            or len(arrays["candidate_row_positions"]) != s["n_candidate"]
            or len(arrays["fixed_sentinel_row_positions"]) != s["n_sentinel"]
            or not np.array_equal(np.sort(positions), np.arange(s["N"]))
            or not np.array_equal(arrays["candidate_physical_ids"], ids[arrays["candidate_row_positions"]])
            or not np.array_equal(arrays["fixed_sentinel_physical_ids"], ids[arrays["fixed_sentinel_row_positions"]])
            or ("center_ids" in arrays and not np.array_equal(arrays["center_ids"], ids))):
        raise ValueError("training physical axis or fixed partition differs")
    step = s["step_minutes"] * 60_000_000
    if "first_timestamp_us" in s:
        first, last = s["first_timestamp_us"], s["last_timestamp_us_inclusive"]
    else:
        first = int(np.datetime64(s["first"], "us").astype(np.int64))
        end = s.get("end_exclusive") or s["last_inclusive"]
        last = int(np.datetime64(end, "us").astype(np.int64)) - (step if "end_exclusive" in s else 0)
    if arrays["time"][-1] != last or not np.array_equal(arrays["time"], first + step * np.arange(s["training_rows"])):
        raise ValueError("training calendar differs")
    for key in ("center", "scale", "model_center", "model"):
        if key in arrays and not np.isfinite(arrays[key]).all():
            raise ValueError("non-finite training parameter or signal: " + key)
    if "scale" in arrays and np.any(arrays["scale"] <= 0):
        raise ValueError("invalid training scale")


def observed_scale(s, arrays):
    """The mask applies to original-unit deviations, not to model covariance."""
    t, n = arrays["model"].shape
    simulated_voltage = s["source_group"] == "simbench"
    count, sum_sq = 0, 0.0
    for start in range(0, t, 1024):
        block = slice(start, start + 1024)
        model = arrays["model"][block]
        if simulated_voltage:
            deviations = model * arrays["scale"]
        else:
            raw, observed = arrays["raw"][block], arrays["mask"][block]
            if np.isinf(raw).any() or not np.array_equal(np.isfinite(raw), observed):
                raise ValueError("original training observations disagree with mask")
            delta = raw - arrays["center"]
            # Check coordinate identity only on observed rows; retain the saved fill elsewhere.
            if s["holdout_family"] == "WebTRIS":
                expected = np.log1p(raw) - arrays["model_center"]
            elif "scale" in arrays:
                expected = delta / arrays["scale"]
            else:
                expected = delta
            if not np.allclose(expected[observed], model[observed], rtol=1e-11, atol=1e-12):
                raise ValueError("observed model coordinates disagree with saved transform")
            deviations = delta[observed]
        count += deviations.size
        sum_sq += float(np.sum(np.square(deviations), dtype=np.float64))
    if count != s["observed_cells"] or not count or not np.isfinite(sum_sq):
        raise ValueError("original training count or scale differs")
    return dict(raw_missing_fraction=1 - count / (t * n), observed_centered_sum_squares=sum_sq,
                s_tr=float(np.sqrt(sum_sq / count)) if sum_sq > 0 else None)


def spectral_entropy(eigenvalues, rows):
    n = eigenvalues.size
    tolerance = np.finfo(np.float64).eps * max(rows, n) * np.abs(eigenvalues).max()
    if not np.isfinite(eigenvalues).all() or eigenvalues.min() < -tolerance:
        raise ValueError("invalid training covariance spectrum")
    positive = eigenvalues[eigenvalues > 0]
    rank = None
    if positive.size:
        p = positive / positive.sum()
        rank = float(np.exp(-np.dot(p, np.log(p))))
    return dict(covariance_effective_rank=rank, covariance_effective_rank_ratio=None if rank is None else rank / n,
                negative_eigenvalue_tolerance=float(tolerance), min_eigenvalue=float(eigenvalues.min()),
                roundoff_negative_count=int(np.count_nonzero(eigenvalues < 0)), positive_count=int(positive.size))


def extract_scalars(s, arrays):
    check_axes(s, arrays)
    scale = observed_scale(s, arrays)
    # Same pre-shrinkage population as fit_training_covariance: all saved model rows.
    model = arrays["model"]
    centered = model - np.mean(model, axis=0, dtype=np.float64)
    sample = centered.T @ centered / float(model.shape[0])
    sample = (sample + sample.T) * 0.5
    trace = float(np.trace(sample))
    spectrum = spectral_entropy(np.linalg.eigvalsh(sample), model.shape[0])
    unavailable = []
    if scale["s_tr"] is None:
        unavailable.append("zero_observed_training_variation")
    if spectrum["covariance_effective_rank"] is None:
        unavailable.append("zero_training_covariance_trace")
    return dict(**scale, **spectrum, covariance_trace=trace, spherical_variance=trace / model.shape[1],
                first_timestamp_us=int(arrays["time"][0]), last_timestamp_us_inclusive=int(arrays["time"][-1]),
                physical_partition_aligned=True, unavailable=unavailable)


def run(case, *, task, node):
    import resource
    started = time.monotonic()
    spec = specification(case)
    directory = Path(spec["output"])
    directory.mkdir(parents=True, exist_ok=False)
    result = extract_scalars(CASES[case], read_inputs(case))
    report = dict(**spec["expected_complete"], **result, scheduler_task_id=task, node=node, uid=1004, gid=1008,
                  source_inputs=source_inputs(case), runtime=dict(python=sys.version.split()[0], numpy=np.__version__),
                  elapsed_seconds=time.monotonic() - started, max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    body = (json.dumps(report, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()
    if len(body) > 32768:
        raise ValueError("training scalar report exceeds 32 KiB")
    with Path(spec["complete"]).open("xb") as stream:
        stream.write(body)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, choices=tuple(CASES))
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    spec = specification(args.case)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", target=spec)))
        return 0
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008)
            or not re.fullmatch(r"t\d+", task) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path.cwd().resolve() != Path(str(ROOT)).resolve()
            or Path(__file__).resolve() != Path(str(SNAPSHOT / (NAME + ".py"))).resolve()
            or Path(sys.executable).resolve() != Path(str(PYTHON)).resolve()
            or (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3")
            or any(os.environ.get(k) != "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm compute-node/runtime/source/BLAS1 context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                  if line.startswith("MemAvailable:"))
    if memory < MEMORY_BYTES // 1024 or not os.sched_getaffinity(0):
        raise RuntimeError("training scalar extraction requires 1 CPU and 4 GiB available")
    import resource
    _, hard = resource.getrlimit(resource.RLIMIT_AS)
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, hard))
    report = run(args.case, task=task, node=node)
    print(json.dumps(dict(state=report["state"], case=args.case, complete=spec["complete"])), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
