"""Check only the original stored sample-LMMSE [0,54) statistics.

Preparation only. This is not a submitter, a resource release or authorization
to install. A separately admitted check needs the two successful original
records and a new task ID. No result is written under the paired snapshot.
"""
import argparse
import base64
import json
import math
import os
from pathlib import Path, PurePosixPath
import sys
import time
import zlib


NAME = "stage2_pems_first_statistics_worker_20261213_r1"
ATTEMPT = "stage2_pems_l1_ordinary_validation_20261017_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
ORIGINAL = ROOT/"code_snapshots"/ATTEMPT
SNAPSHOT, OUTPUT = ROOT/"code_snapshots"/NAME, ROOT/"data"/NAME
MEMBERS = tuple("scripts/revision/"+n+".py" for n in
                (NAME, "stage2_pems_first_statistics_binding_20261213_r1", "stage2_pems_first_statistics_check_20261213_r1"))
LIMIT = 32768


def _small(path):
    with path.open("rb") as f:
        raw = f.read(LIMIT+1)
    if not 0 < len(raw) <= LIMIT:
        raise ValueError("first-shard record outside size bound")
    return json.loads(raw)


def original_request():
    """Local handoff; use the saved objects, not the abbreviated CLI output."""
    from scripts.revision import stage2_pems_l1_ordinary_scheduleurm_coordinator_20261030 as c

    c.require_first_resource_authority()
    order = _small(c.LOCAL/c.scheduler.WORK_ORDER_RELATIVE)
    first = _small(Path(str(c.BASE)+".first_shard_receipt.json"))
    release = _small(Path(str(c.BASE)+".first_resource_release.json"))
    c.validate_first_observation(first, release)
    if (order["attempt_id"] != ATTEMPT or order["actual_execution_authorized"] is not True
            or order["future_confirmation_authorized"] is not False
            or order["process_memory_limit_bytes"] != 160*1024**3):
        raise ValueError("not the original validation-only order")
    argv = first["cli_argv"]
    nodes = [argv[i+1] for i,word in enumerate(argv) if word == "--allowed-node"]
    item, = c.scheduler.dispatch_descriptions(order, resource_proposal=dict(
        cpu_cores=12, ram_mib=168*1024, allowed_nodes=nodes))["shards"]
    # item retains description-time flags. Actual identity comes from the
    # coordinator's saved ID, matched exit, node and resource observation.
    if (first != dict(item, scheduler_task_id=first["scheduler_task_id"], scientific_acceptance=False)
            or release["original_exit"]["node"] not in nodes):
        raise ValueError("first shard command, resource request or original node differs")
    return dict(first_receipt=first, first_resource_release=release)


def encode_request(request):
    body = json.dumps(request, separators=(",", ":"), allow_nan=False).encode()
    if len(body) > LIMIT:
        raise ValueError("first-shard request too large")
    return base64.b64encode(zlib.compress(body)).decode("ascii")


def decode_request(argument):
    body = zlib.decompress(base64.b64decode(argument, validate=True))
    value = json.loads(body)
    if len(body) > LIMIT or set(value) != {"first_receipt","first_resource_release"}:
        raise ValueError("wrong first-shard handoff")
    return value


def check_sources(binding):
    """The selection entry belongs to the old snapshot but is not used here."""
    v = binding.validation
    original = (binding.layout, v, v.files, v.core, v.shards, v.files.service_core,
                v.files.service_core.guided_ranking)
    for module in original:
        path = Path(ORIGINAL)/"scripts/revision"/(module.__name__.split(".")[-1]+".py")
        if Path(module.__file__).resolve() != path:
            raise ValueError("paired module outside original installation")
    for mod, relative in zip((binding, binding.check), MEMBERS[1:], strict=True):
        if Path(mod.__file__).resolve() != Path(SNAPSHOT)/relative:
            raise ValueError("statistics module outside check installation")
    if not (Path(ORIGINAL)/"scripts/revision/stage2_pems_l1_minimum_deployment_file_worker_20261001.py").is_file():
        raise ValueError("incomplete original installation")


def load_binding():
    # Both isolated installations retain their original scripts/revision namespace.
    sys.path[:0] = [str(ORIGINAL), str(SNAPSHOT)]
    from scripts.revision import stage2_pems_first_statistics_binding_20261213_r1 as binding
    check_sources(binding)
    return binding


def check_saved(request, task, binding):
    first, release = request["first_receipt"], request["first_resource_release"]
    finished = release["original_exit"]["original_finished_epoch"]
    if (task == first["scheduler_task_id"] or first["scientific_acceptance"] is not False
            or not math.isfinite(finished) or finished <= 0):
        raise ValueError("need a distinct verifier and the original successful observation")
    # Only this one fixed shard, containing 54 x 16 projections, is eligible.
    path = binding.validation._shard_path(binding.OUTPUT, *binding.FIRST)
    size = path.stat().st_size
    if not 0 < size <= 8*1024**2:
        raise ValueError("first statistics file outside review size bound")
    result = binding.bind_first_statistics(verification_task_id=task, **request)
    return dict(result, schema=NAME, output=str(OUTPUT), original_shard_bytes=size)


def publish(result):
    body = (json.dumps(result, allow_nan=False, sort_keys=True, separators=(",", ":"))+"\n").encode()
    if len(body) > LIMIT:
        raise ValueError("first check summary too large")
    directory = Path(OUTPUT)
    directory.mkdir(parents=True, exist_ok=False)
    with (directory/"complete.json").open("xb") as stream:
        stream.write(body)


def main():
    import resource
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True, type=decode_request)
    parser.add_argument("--write", action="store_true", required=True)
    args = parser.parse_args()
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (Path.cwd().resolve() != Path(ROOT) or Path(__file__).resolve() != Path(SNAPSHOT)/MEMBERS[0]
            or Path(OUTPUT).exists() or not sys.dont_write_bytecode
            or any(os.getenv(k) != "1" for k in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS"))):
        raise ValueError("wrong verification context or occupied destination")
    started = time.monotonic()
    binding = load_binding()
    v = binding.validation
    v.assert_scheduleurm_context(task)
    if (sys.executable,sys.version.split()[0],v.np.__version__) != (
            v.PAIRED_PYTHON,v.PAIRED_PYTHON_VERSION,v.PAIRED_NUMPY_VERSION):
        raise ValueError("verification must use the paired runtime")
    result = check_saved(args.request, task, binding)
    result.update(verification_elapsed_seconds=time.monotonic()-started,
                  verification_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    publish(result)
    print(json.dumps(dict(state=result["state"], verification_task_id=task,
                          original_task_id=result["scheduler_task_id"], scientific_acceptance=False)))


if __name__ == "__main__":
    main()
