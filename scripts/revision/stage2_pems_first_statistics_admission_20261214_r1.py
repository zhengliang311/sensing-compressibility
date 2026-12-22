"""Node-local visibility only, for the separate PeMS first-statistics checker.

Use a fresh interpreter in the checker's working directory and environment.
The caller supplies the original prepared.installation.members and the new
three members in the same relative_path/byte_count format. This reads no
shard, input inventory or resource contents and makes no admission decision.
"""
import importlib.util
import os
from pathlib import Path
import socket
import sys


ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
ATTEMPT = "stage2_pems_l1_ordinary_validation_20261017_r1"
NAME = "stage2_pems_first_statistics_worker_20261213_r1"
ORIGINAL, SNAPSHOT = (ROOT/"code_snapshots"/name for name in (ATTEMPT, NAME))
ORIGINAL_MEMBERS = (
    "scripts/revision/stage2_pems_l1_scheduleurm_interfaces_20261017.py",
    "scripts/revision/stage2_pems_l1_user_validation_files_20261017.py",
    "scripts/revision/stage2_pems_l1_validation_resample_file_worker.py",
    "scripts/revision/stage2_validation_curve_resample_shards.py",
    "scripts/revision/stage2_validation_curve_resample_bundle.py",
    "scripts/revision/stage2_retention_service_validation.py",
    "scripts/revision/stage2_stage1_guided_complete_ranking.py",
    "scripts/revision/stage2_pems_l1_minimum_deployment_file_worker_20261001.py",
    "configs/stage2_pems_l1_validation_resample_plan_20260930.json",
    "logs/stage2_pems_l1_paired_input_file_identity_fragment_20261009_r4.json",
    "configs/"+ATTEMPT+".json",
)
CHECK_MEMBERS = tuple("scripts/revision/"+n+".py" for n in (
    NAME, "stage2_pems_first_statistics_binding_20261213_r1",
    "stage2_pems_first_statistics_check_20261213_r1"))


def _size(path):
    if not (path.is_file() and os.access(path, os.R_OK)):
        raise ValueError("missing or unreadable PeMS dependency: "+str(path))
    return path.stat().st_size


def inspect_node(node, original_members, check_members):
    if (socket.gethostname().split(".", 1)[0] != node or node not in
            ("node001", "node002", "node003", "node004", "node005", "node006")
            or (os.getuid(), os.getgid()) != (1004, 1008) or Path.cwd().resolve() != ROOT
            or not sys.dont_write_bytecode or any(os.getenv(k) != "1" for k in
                ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"))):
        raise ValueError("wrong PeMS check node, account or environment")
    for base, required, members in ((ORIGINAL, ORIGINAL_MEMBERS, original_members),
                                    (SNAPSHOT, CHECK_MEMBERS, check_members)):
        sizes = {m["relative_path"]: m["byte_count"] for m in members}
        if (len(members) != len(required) or set(sizes) != set(required)
                or any(not 0 < sizes[p] == _size(base/p) for p in required)):
            raise ValueError("incomplete or different PeMS installation")
    # Load by filename before touching scripts.revision. The original worker
    # joins the two namespace roots and checks the resolved module origins.
    spec = importlib.util.spec_from_file_location(NAME, SNAPSHOT/CHECK_MEMBERS[0])
    worker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)
    if (worker.MEMBERS != CHECK_MEMBERS or Path(worker.SNAPSHOT) != SNAPSHOT
            or Path(worker.ORIGINAL) != ORIGINAL or Path(worker.OUTPUT) != ROOT/"data"/NAME):
        raise ValueError("wrong statistics worker paths")
    binding = worker.load_binding()
    v = binding.validation
    runtime = (sys.executable, sys.version.split()[0], v.np.__version__)
    if (runtime != (v.PAIRED_PYTHON, v.PAIRED_PYTHON_VERSION, v.PAIRED_NUMPY_VERSION)
            or binding.SNAPSHOT != ORIGINAL or binding.FIRST != ("train_only_sample_lmmse", 0, 54)):
        raise ValueError("wrong paired runtime or first coordinate")
    shard = v._shard_path(binding.OUTPUT, *binding.FIRST)
    expected = ROOT/"data/stage2_pems_l1_validation_resample_user_20261017_r1/shards"
    if shard != expected/"train_only_sample_lmmse__r0000_0054/shard.json":
        raise ValueError("wrong first statistics path")
    output = Path(worker.OUTPUT)
    if output.exists() or not output.parent.is_dir() or not os.access(output.parent, os.W_OK | os.X_OK):
        raise ValueError("checker output occupied or unavailable")
    sizes = {}
    for path, limit in ((ORIGINAL/"ordinary_preparation.json", 65536),
                        (shard, 8*1024**2), (shard.parent/"resource.json", 4096)):
        size = _size(path)
        if not 0 < size <= limit:
            raise ValueError("PeMS first statistics dependency outside size bound: "+path.name)
        sizes[path.name] = size
    return dict(state="FIRST_STATISTICS_DEPENDENCIES_VISIBLE_ONLY", node=node,
                python=runtime[0], python_version=runtime[1], numpy_version=runtime[2],
                original_member_count=len(original_members), check_member_count=len(check_members),
                original_shard_path=str(shard), stored_bytes=sizes, output=str(output),
                output_absent=True, scientific_inputs_read=False, resource_admission=False,
                scientific_acceptance=False, remaining_59_released=False)
