"""Check one stored EPA outage shard on its original node; no fit, truth or predictions."""
import argparse
import base64
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_stage2_epa_placement_fault_shard_20261213_r1 as verify


NAME = "stage2_epa_placement_fault_shard_check_20261213_r1"
STATE = "EPA_SHARD_STORED_VERIFIED_PENDING_ACCEPTANCE"
VERIFIER = "verify_stage2_epa_placement_fault_shard_20261213_r1"
SHARD = "stage2_epa_placement_fault_shard_worker_20261213_r1"
PILOT = "stage2_epa_placement_fault_pilots_20261213_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT, OUTPUT = ROOT/"code_snapshots"/NAME, ROOT/"data"/NAME
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
RUNTIME = dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1")


def load_worker():
    folder = ROOT/"code_snapshots"/SHARD
    loader = importlib.util.spec_from_file_location(SHARD, str(folder/(SHARD+".py")))
    worker = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(worker)
    if (worker.NAME != SHARD or worker.SNAPSHOT != folder or worker.RUNTIME != RUNTIME
            or Path(worker.shards.__file__).resolve() != Path(folder/(worker.shards.__name__+".py"))):
        raise ValueError("different installed shard worker")
    return worker


def original_request(case, task_id, node, copied, summary, req, worker):
    """Caller binds the receipt, collection disposition and accepted original map."""
    if (case, task_id, node) != (copied["case"], copied["task_id"], copied["node"]):
        raise ValueError("different shard receipt and first copy")
    request = dict(shard_request=req, first_copy=copied, expected=summary)
    specification(request, worker)
    return request


def encode_request(request):
    raw = json.dumps(request, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
    return base64.b64encode(zlib.compress(raw)).decode("ascii")


def specification(request, worker):
    part, copy, saved = request["shard_request"], request["first_copy"], request["expected"]
    case, task, node = copy["case"], copy["task_id"], copy["node"]
    wanted = worker.expected(case, part, task, node)
    shard = wanted["shard"]
    lineage = {k:wanted[k] for k in ("case", "node", "shard", "map_task_id", "pilot_task_id",
                                    "verification_task_id")}
    if (not 0 < copy["original_bytes"] <= 32768 or type(copy["original_exit_code"]) is not int
            or copy != dict(lineage, state="SHARD_FIRST_COPY_PENDING_STORED_CHECK", task_id=task,
                            original=f"logs/{SHARD}_originals/{case}/{shard}/complete.json",
                            original_bytes=copy["original_bytes"], original_exit_code=0,
                            original_exit_token_matches=True, first_copy_bytes_compared=True,
                            scientific_acceptance=False)
            or any(saved[k] != v for k, v in wanted.items())):
        raise ValueError("wrong shard original exit, copy or worker identity")
    output = OUTPUT/case/shard
    fields = ("budget", "start", "stop", "views", "method", "computed_owner_coordinates", "daily_columns",
              "valid_counts", "calendar_days", "nominal_reference_rows", "random_reference_rows",
              "leverage_reference_rows", "alias_rows", "diagnostic_maxima")
    expected = dict(lineage, **{k:saved[k] for k in fields}, schema=NAME, state=STATE, task_id=task,
                    original_bytes=copy["original_bytes"], output=str(output), uid=1004, gid=1008,
                    runtime=RUNTIME, prediction_recomputed=False, future_read=False,
                    inference_or_selection=False, scientific_acceptance=False)
    return dict(case=case, shard=shard, node=node, output=str(output),
                complete=str(output/"complete.json"), expected_complete=expected)


def _json(path, limit, exact=None):
    with path.open("rb") as stream:
        raw = stream.read(limit+1)
    if not 0 < len(raw) <= limit or (exact is not None and len(raw) != exact):
        raise ValueError("stored JSON size differs: "+path.name)
    return json.loads(raw)


def _array(folder, name, width):
    path = folder/(name+".npy")
    shape = (365,) if name == "day_start_us" else (365, width)
    dtype = "int64" if name in ("day_start_us", "valid_count") else "float64"
    if not 0 < path.stat().st_size <= 365 * 8 * (1 if len(shape) == 1 else width) + 512:
        raise ValueError("stored array size differs: "+name)
    a = verify.np.load(path, mmap_mode="r", allow_pickle=False)
    if a.shape != shape or a.dtype != verify.np.dtype(dtype):
        raise ValueError("stored array axes differ: "+name)
    return a


def _pilot_counts(mapping, m):
    """Use the first accepted pair only. Failed stations remain targets in every arm."""
    folder = ROOT/"data"/PILOT/m["case"]
    pair = dict(zip(verify.VIEWS, (0, 1)))
    first, = [r for r in mapping["owners"].values()
              if r["source"] == "placement_pilot" and r["daily_columns"] == pair]
    if (first["task"] != m["pilot_task_id"] or first["source_directory"] != str(folder)
            or not verify.np.array_equal(_array(Path(folder), "day_start_us", 1), verify.DAY)):
        raise ValueError("wrong pilot count source or GMT days")
    return _array(Path(folder), "valid_count", 2*m["owner_counts"]["placement_pilot"])[:, :2]


def check_saved(request, node, task, worker):
    spec = specification(request, worker)
    expected = spec["expected_complete"]
    if (node != spec["node"] or not re.fullmatch(r"t\d+", task)
            or task in (expected["task_id"], expected["map_task_id"], expected["pilot_task_id"],
                        expected["verification_task_id"])):
        raise ValueError("new verification ID on the original node required")
    part = request["shard_request"]
    m = part["map_report"]
    folder = Path(worker.OUTPUT/spec["case"]/spec["shard"])
    report = _json(folder/"complete.json", 32768, expected["original_bytes"])
    if report != request["expected"]:
        raise ValueError("stored shard differs from original first copy")
    maps = Path(ROOT/"data"/worker.MAP/spec["case"])
    if _json(maps/"complete.json", 32768) != m:
        raise ValueError("different accepted map report")
    mapping = _json(maps/"map.json", m["map_bytes"], m["map_bytes"])
    if (mapping["owner_counts"] != m["owner_counts"] or mapping["unavailable"] != m["unavailable"]
            or mapping["case"] != spec["case"] or mapping["pilot_task"] != m["pilot_task_id"]):
        raise ValueError("different ownership map")
    targets = _pilot_counts(mapping, m)
    arrays = {k:_array(folder, k, report["daily_columns"]) for k in ("day_start_us", "valid_count", *verify.LOSSES)}
    n = report["computed_owner_coordinates"]
    # Several nominal failures can alias a single owner at small budgets.
    ref_limit = 400 * len(m["controls"]) * 2048
    limits = dict(owner_records=8192*n, columns=1024*n, references=ref_limit)
    tables = {k:_json(folder/(k+".json"), limit) for k, limit in limits.items()}
    checked = verify.verify_values(part, mapping, report, arrays, tables, targets)
    if any(expected[k] != v for k, v in checked.items()):
        raise ValueError("stored verification differs from first-copy counts or diagnostics")
    return dict(expected, scheduler_task_id=task)


def main():
    import resource
    worker = load_worker()
    mapper = worker.load_mapper()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=worker.COUNTS, required=True)
    parser.add_argument("--request", type=mapper.decode_request, required=True)
    parser.add_argument("--write", action="store_true", required=True)
    args = parser.parse_args()
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (args.case != args.request["first_copy"]["case"] or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or (os.getuid(), os.getgid()) != (1004, 1008) or Path.cwd().resolve() != Path(ROOT)
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT/(NAME+".py"))
            or Path(verify.__file__).resolve() != Path(SNAPSHOT/(VERIFIER+".py"))
            or any(os.getenv(k) != "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("wrong Scheduleurm shard verification context")
    resource.setrlimit(resource.RLIMIT_AS, (4*1024**3, 4*1024**3))
    started = time.monotonic()
    import scipy
    if dict(python=sys.version.split()[0], numpy=verify.np.__version__, scipy=scipy.__version__) != RUNTIME:
        raise RuntimeError("verification runtime differs")
    result = check_saved(args.request, node, task, worker)
    result.update(elapsed_seconds=time.monotonic()-started,
                  worker_peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    body = mapper.encode(result, 32768)
    directory = Path(result["output"])
    directory.mkdir(parents=True, exist_ok=False)
    with (directory/"complete.json").open("xb") as stream:
        stream.write(body)
    print(json.dumps(dict(state=STATE, case=args.case, scheduler_task_id=task,
                          shard=result["shard"], task_id=result["task_id"])))


if __name__ == "__main__":
    main()
