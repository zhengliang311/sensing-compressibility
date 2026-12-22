"""Prepared retained-only CPU namespace control for fixed-lambda Tikhonov.

One already-root Slurm CPU controller mounts a caller's independently reviewed
six-code/nine-input closure. Its one child closes inherited descriptors, drops
to UID1004/GID1008 without groups/capabilities, checks forbidden paths, then
directly executes the fixed worker. The parent reads only small output metadata.
Actual selected-budget/operator/source/runtime/dependency bindings and root
bootstrap remain missing. Original resource admission, memory protection and
one-shot release-to-decoder orchestration remain separate requirements; this
control does not prove a preceding release child has exited. No graph fitting,
lambda tuning, future metric, scientific acceptance or allocation is supplied.
Default CLI invocation performs no action.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
from typing import Any

from scripts.revision import stage2_pems_l1_selection_isolated_exec_20261001 as namespace_tools

WORKER_MODULE = "scripts.revision.stage2_pems_l1_tikhonov_retained_namespace_worker_20261008"
RUNTIME_SOURCE_ROOT = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310"
OUTPUT = "/scope/output/tikhonov"
RUN_UID, RUN_GID = 1004, 1008
CODE_FILES = frozenset({
    "stage2_pems_l1_tikhonov_retained_namespace_worker_20261008.py",
    "stage2_pems_l1_frozen_tikhonov_20261008.py",
    "stage2_pems_l1_future_retained_file_input_20261008.py",
    "stage2_pems_l1_frozen_retained_input_20261008.py",
    "stage2_train_only_graph_signal_validation.py", "hpc_compute_guard.py",
})
INPUTS = {"/scope/decoder/coordinates.json": "coordinates", **{
    f"/scope/decoder/training/{name}.npy": "training_statistics" for name in
    ("train_impute_log1p", "train_center_log1p", "train_scale_log1p")},
    "/scope/decoder/graph/normalized_laplacian.npz": "normalized_laplacian",
    "/scope/decoder/model/selected_budget.diagnostics.json": "published_lambda_diagnostics", **{
    f"/scope/decoder/retained/{name}.npy": "retained_input" for name in
    ("selected_flow", "selected_observation_mask", "timestamps_us")},
}
REQUIRED_REVIEWS = (
    "reviewed_for_tikhonov_production", "source_file_closure_reviewed", "runtime_file_closure_reviewed",
    "input_file_closure_reviewed", "validation_selection_frozen", "accepted_models_bound",
    "scientific_dependencies_reconciled", "allocation_root_route_confirmed", "allocation_cpu_threads_reviewed",
)
NPY_NAMES = {"prediction_original.npy", "timestamps_us.npy"}


class TikhonovRetainedIsolationError(RuntimeError):
    """The final retained-only interface or output closure is incomplete."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise TikhonovRetainedIsolationError(message)


def validate_binding(binding: dict[str, Any]) -> dict[str, Any]:
    """Require actual caller reviews; never construct or promote a candidate."""
    path = namespace_tools.absolute_path
    _require(type(binding) is dict and all(binding.get(name) is True for name in REQUIRED_REVIEWS),
             "complete actual binding reviews, frozen selection, dependencies and root route are required")
    _require(binding.get("runtime_source_root") == RUNTIME_SOURCE_ROOT, "the dedicated py310 runtime is required")
    _require(all(type(binding.get(name)) is str and bool(binding[name]) for name in
                 ("runtime_python_version", "runtime_numpy_version")), "direct observed exact runtime versions are required")
    _require(type(binding.get("allocation_cpu_threads")) is int and binding["allocation_cpu_threads"] > 0,
             "explicit reviewed capacity-derived CPU threads are required")
    _require(binding.get("run_uid") == RUN_UID and binding.get("run_gid") == RUN_GID, "UID1004/GID1008 is required")
    hosts, forbidden_virtuals = binding.get("forbidden_host_paths"), binding.get("forbidden_virtual_paths")
    _require(type(hosts) is list and bool(hosts) and type(forbidden_virtuals) is list and bool(forbidden_virtuals),
             "retained-only forbidden paths must be explicit")
    for value in [*hosts, *forbidden_virtuals]: path(value)
    files = binding.get("files")
    _require(type(files) is list and bool(files), "explicit reviewed file closure is missing")
    virtuals: dict[str, Any] = {}
    for record in files:
        _require(type(record) is dict and set(record) == {
            "role", "source_path", "virtual_path", "byte_count", "sha256", "device", "inode"}, "FileIdentity fields differ")
        source, virtual = path(record["source_path"]), path(record["virtual_path"])
        role = record["role"]
        _require(role in {"code", "runtime", *INPUTS.values()}, "unapproved retained-only role")
        _require(virtual not in virtuals and not any(PurePosixPath(virtual).is_relative_to(value)
                 for value in ("/proc", "/scope/output")), "duplicate or disallowed target")
        _require(type(record["byte_count"]) is int and record["byte_count"] > 0
                 and type(record["device"]) is int and type(record["inode"]) is int
                 and type(record["sha256"]) is str and len(record["sha256"]) == 64
                 and all(ch in "0123456789abcdef" for ch in record["sha256"]), "reviewed FileIdentity is incomplete")
        _require(not any(PurePosixPath(source).is_relative_to(value) for value in hosts)
                 and not any(PurePosixPath(virtual).is_relative_to(value) for value in forbidden_virtuals),
                 "allowed file overlaps forbidden scope")
        if role == "code":
            _require(PurePosixPath(virtual).name in CODE_FILES
                     and virtual == f"/scope/code/scripts/revision/{PurePosixPath(virtual).name}", "exact six-code closure is required")
        elif role != "runtime":
            _require(INPUTS.get(virtual) == role, "only the fixed nine retained-only inputs are allowed")
        else:
            _require(not any(PurePosixPath(virtual).is_relative_to(value)
                     for value in ("/scope/code", "/scope/decoder")), "runtime must not occupy code or scientific input scope")
        virtuals[virtual] = record
    _require({PurePosixPath(value).name for value, record in virtuals.items() if record["role"] == "code"} == CODE_FILES,
             "complete six-code closure is required")
    _require({value: record["role"] for value, record in virtuals.items() if record["role"] not in {"code", "runtime"}} == INPUTS,
             "exact nine scientific inputs are required")
    python = path(binding.get("python_virtual_path"))
    _require(python in virtuals and virtuals[python]["role"] == "runtime"
             and virtuals[python]["source_path"] == RUNTIME_SOURCE_ROOT + "/bin/python", "fixed dedicated Python executable is required")
    _require(path(binding.get("python_home_virtual_path")).startswith("/scope/runtime/"), "explicit virtual Python home is required")
    return binding


def namespace_child(binding: dict[str, Any], private_root: Path, p: Any) -> None:
    parent_namespace = os.readlink("/proc/self/ns/mnt")
    cap_last = int(Path("/proc/sys/kernel/cap_last_cap").read_text().strip())
    _require(0 <= cap_last <= 63, "kernel capability range is unavailable")
    if p._libc().unshare(ctypes.c_int(namespace_tools.CLONE_NEWNS)) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    child_namespace = os.readlink("/proc/self/ns/mnt")
    _require(child_namespace != parent_namespace, "mount namespace did not change")
    p._mount(None, "/", p.MS_REC | p.MS_PRIVATE)
    for record in binding["files"]:
        identity = p.FileIdentity(path=record["source_path"], byte_count=record["byte_count"],
                                  sha256=record["sha256"], device=record["device"], inode=record["inode"])
        descriptor = p._open_reviewed_file(identity, "Tikhonov allowed source")
        try:
            target = private_root / record["virtual_path"].lstrip("/")
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb"): pass
            p._mount(f"/proc/self/fd/{descriptor}", str(target), p.MS_BIND)
            flags = p.MS_BIND | p.MS_REMOUNT | p.MS_RDONLY | p.MS_NOSUID | p.MS_NODEV
            if record["role"] != "runtime": flags |= p.MS_NOEXEC
            p._mount(None, str(target), flags)
        finally: os.close(descriptor)
    output_parent = private_root / "scope/output"
    output_parent.mkdir(parents=True, exist_ok=False)
    os.chown(output_parent, RUN_UID, RUN_GID)
    for directory, _children, _files in os.walk(private_root):
        if Path(directory) != output_parent: os.chmod(directory, 0o555)
    os.chmod(output_parent, 0o700)
    fd_upper = max(int(name) for name in os.listdir("/proc/self/fd")) + 1
    os.chroot(private_root)
    os.chdir("/")
    os.closerange(0, fd_upper)
    p._prepare_irreversible_privilege_drop(cap_last)
    os.setgroups([])
    os.setgid(RUN_GID)
    os.setuid(RUN_UID)
    capabilities = p._clear_and_verify_capabilities(cap_last)
    _require((os.getuid(), os.geteuid(), os.getgid(), os.getegid(), os.getgroups())
             == (RUN_UID, RUN_UID, RUN_GID, RUN_GID, []), "exact decoder identity was not established")
    for number, name in enumerate(("stdin.empty", "stdout.log", "stderr.log")):
        flags = os.O_RDONLY | os.O_CREAT if number == 0 else os.O_WRONLY | os.O_CREAT | os.O_EXCL
        descriptor = os.open(f"/scope/output/{name}", flags, 0o600)
        os.dup2(descriptor, number)
        if descriptor != number: os.close(descriptor)
    with Path("/scope/output/tikhonov_isolation_receipt.json").open("xb") as stream:
        stream.write(namespace_tools.canonical({"phase": "tikhonov_retained_child_ready", "uid": RUN_UID,
                     "gid": RUN_GID, "mount_namespace": child_namespace, "capabilities": capabilities}))
    for record in binding["files"]:
        descriptor = os.open(record["virtual_path"], os.O_RDONLY)
        os.close(descriptor)
        _require(bool(os.statvfs(record["virtual_path"]).f_flag & p.MS_RDONLY), "decoder file mount is not read-only")
    environment = {name: os.environ[name] for name in
                   ("SLURM_JOB_ID", "SLURMD_NODENAME", "SLURM_NODELIST", "SLURM_CPUS_PER_TASK") if name in os.environ}
    threads = str(binding["allocation_cpu_threads"])
    environment.update(PYTHONHOME=binding["python_home_virtual_path"], PYTHONPATH="/scope/code",
                       PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS=threads,
                       OPENBLAS_NUM_THREADS=threads, MKL_NUM_THREADS=threads)
    command = [binding["python_virtual_path"], "-B", "-s", "-u", "-m", WORKER_MODULE, "--run"]
    os.chdir("/scope/code")
    for value in [*binding["forbidden_host_paths"], *binding["forbidden_virtual_paths"], "/scope/release", "/proc/self/root", "/proc/1/root"]:
        p._assert_denied(value)
    os.execve(command[0], command, environment)
    raise TikhonovRetainedIsolationError("execve unexpectedly returned")


def launch_child(binding: dict[str, Any], private_root: Path, p: Any) -> None:
    pid = os.fork()
    if pid == 0:
        try: namespace_child(binding, private_root, p)
        except BaseException: os._exit(1)
        os._exit(1)
    _pid, status = os.waitpid(pid, 0)
    _require(os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, "decoder child failed; preserve partial output without retry")


def prediction_closure(private_root: Path) -> dict[str, str]:
    root = private_root / OUTPUT.lstrip("/")
    inventory_path = root / "inventory.json"
    _require(0 < inventory_path.stat().st_size <= 65536, "small original decoder inventory is absent or oversized")
    inventory = json.loads(inventory_path.read_bytes())
    _require(type(inventory) is dict and inventory.get("status") == "PREDICTIONS_PUBLISHED_NOT_REVIEWED"
             and inventory.get("decoder_id") == "train_only_laplacian_tikhonov" and inventory.get("model_run_coordinate") == 0,
             "original deterministic decoder inventory is incomplete")
    records = inventory.get("files")
    _require(type(records) is list and len(records) == 2 and all(type(record) is dict for record in records)
             and {record.get("path") for record in records} == NPY_NAMES, "exact two prediction NPY names are required")
    for record in records:
        _require(type(record.get("bytes")) is int and record["bytes"] > 0
                 and (root / record["path"]).stat().st_size == record["bytes"], "prediction file byte count differs")
    return {"status": "PREDICTIONS_PUBLISHED_NOT_REVIEWED", "prediction_directory": str(root)}


def execute(binding_path: str | Path, expected_binding_sha256: str, private_root: str | Path) -> dict[str, str]:
    namespace_tools.assert_root_cpu_context()
    raw = Path(binding_path).read_bytes()
    _require(hashlib.sha256(raw).hexdigest() == expected_binding_sha256, "externally reviewed final binding differs")
    binding = validate_binding(json.loads(raw))
    root = Path(namespace_tools.absolute_path(str(private_root)))
    _require(not root.exists(), "unique unoccupied private root is required")
    p = namespace_tools.primitives()
    root.mkdir(parents=False, mode=0o700, exist_ok=False)
    launch_child(binding, root, p)
    return prediction_closure(root)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binding")
    parser.add_argument("--expected-binding-sha256")
    parser.add_argument("--private-root")
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args(argv)
    if args.run:
        if any(value is None for value in (args.binding, args.expected_binding_sha256, args.private_root)):
            parser.error("--run requires an externally reviewed binding and new private root")
        print(json.dumps(execute(args.binding, args.expected_binding_sha256, args.private_root), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
