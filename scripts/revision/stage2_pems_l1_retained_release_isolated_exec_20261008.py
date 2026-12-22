"""Prepared release-only namespace control; no actual binding is supplied here.

An already-root Slurm CPU controller mounts the exact reviewed release closure
in one child, then drops to UID1004/GID1008 and directly executes the fixed
worker after forbidden-path checks. The parent never loads future arrays.
Only a complete retained-file inventory is returned as RELEASED_NOT_REVIEWED.
No decoder is launched: its distinct retained-only namespace, final bindings,
allocation bootstrap and one-shot scheduler integration remain separate work.
Default invocation performs no reads, writes, namespace creation or execution.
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

WORKER_MODULE = "scripts.revision.stage2_pems_l1_retained_release_namespace_worker_20261008"
RUNTIME_SOURCE_ROOT = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310"
OUTPUT = "/scope/output/retained"
RUN_UID, RUN_GID = 1004, 1008
CODE_FILES = frozenset({
    "stage2_pems_l1_retained_release_namespace_worker_20261008.py",
    "stage2_pems_l1_future_retained_file_input_20261008.py",
    "stage2_pems_l1_retained_release_arrays_20261008.py",
    "stage2_pems_l1_retained_release_file_publisher_20261008.py",
    "stage2_pems_l1_frozen_retained_input_20261008.py", "hpc_compute_guard.py",
})
INPUTS = {"/scope/release/coordinates.json": "coordinates", **{
    f"/scope/release/future/{name}": "future_partition" for name in (
        "detector_ids.npy", "future_timestamps_us.npy", "future_target_flow.npy", "future_observation_mask.npy",
    )}}
REQUIRED_REVIEWS = (
    "reviewed_for_release_production", "source_file_closure_reviewed", "runtime_file_closure_reviewed",
    "input_file_closure_reviewed", "validation_selection_frozen", "accepted_models_bound",
    "scientific_dependencies_reconciled", "allocation_root_route_confirmed",
)
NPY_NAMES = {"selected_flow.npy", "selected_observation_mask.npy", "timestamps_us.npy"}


class RetainedReleaseIsolationError(RuntimeError):
    """The final release interface or isolated retained closure is incomplete."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RetainedReleaseIsolationError(message)


def validate_binding(binding: dict[str, Any]) -> dict[str, Any]:
    """Validate a caller's final interface; never construct or promote reviews."""

    path = namespace_tools.absolute_path
    _require(type(binding) is dict and all(binding.get(name) is True for name in REQUIRED_REVIEWS),
             "actual complete reviews, frozen selection, models, dependencies and root route are required")
    _require(binding.get("runtime_source_root") == RUNTIME_SOURCE_ROOT, "the lane's dedicated py310 runtime is required")
    _require(all(type(binding.get(name)) is str and bool(binding[name]) for name in
                 ("runtime_python_version", "runtime_numpy_version")), "direct observed exact runtime versions are required")
    _require(binding.get("run_uid") == RUN_UID and binding.get("run_gid") == RUN_GID, "UID1004/GID1008 is required")
    forbidden_hosts, forbidden_virtuals = binding.get("forbidden_host_paths"), binding.get("forbidden_virtual_paths")
    _require(type(forbidden_hosts) is list and bool(forbidden_hosts) and type(forbidden_virtuals) is list
             and bool(forbidden_virtuals), "release-specific forbidden paths must be explicit")
    for value in [*forbidden_hosts, *forbidden_virtuals]:
        path(value)
    files = binding.get("files")
    _require(type(files) is list and bool(files), "explicit reviewed file closure is missing")
    virtuals: dict[str, Any] = {}
    for record in files:
        _require(type(record) is dict and set(record) == {
            "role", "source_path", "virtual_path", "byte_count", "sha256", "device", "inode"}, "FileIdentity fields differ")
        source, virtual = path(record["source_path"]), path(record["virtual_path"])
        role = record["role"]
        _require(role in {"code", "runtime", "coordinates", "future_partition"}, "unapproved release role")
        _require(virtual not in virtuals and virtual != "/proc" and not virtual.startswith(("/proc/", "/scope/output/")), "duplicate or disallowed target")
        _require(type(record["byte_count"]) is int and record["byte_count"] > 0
                 and type(record["device"]) is int and type(record["inode"]) is int
                 and type(record["sha256"]) is str and len(record["sha256"]) == 64
                 and all(ch in "0123456789abcdef" for ch in record["sha256"]), "reviewed FileIdentity is incomplete")
        _require(not any(PurePosixPath(source).is_relative_to(value) for value in forbidden_hosts)
                 and not any(PurePosixPath(virtual).is_relative_to(value) for value in forbidden_virtuals), "allowed file overlaps a forbidden path")
        if role == "code":
            _require(PurePosixPath(virtual).name in CODE_FILES
                     and virtual == f"/scope/code/scripts/revision/{PurePosixPath(virtual).name}", "exact six-file release code closure is required")
        elif role != "runtime":
            _require(INPUTS.get(virtual) == role, "only the frozen coordinates and four original NPY inputs are allowed")
        else:
            _require(virtual not in INPUTS and not virtual.startswith(("/scope/code/", "/scope/release/")),
                     "runtime must not occupy the fixed code or scientific input paths")
        virtuals[virtual] = record
    _require({PurePosixPath(value).name for value, record in virtuals.items() if record["role"] == "code"} == CODE_FILES,
             "complete six-file source closure is required")
    _require({value: record["role"] for value, record in virtuals.items()
              if record["role"] in {"coordinates", "future_partition"}} == INPUTS, "exact five input files are required")
    python = path(binding.get("python_virtual_path"))
    _require(python in virtuals and virtuals[python]["role"] == "runtime"
             and PurePosixPath(virtuals[python]["source_path"]).is_relative_to(RUNTIME_SOURCE_ROOT), "Python must come from the dedicated runtime")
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
        descriptor = p._open_reviewed_file(identity, "release allowed source")
        try:
            target = private_root / record["virtual_path"].lstrip("/")
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb"):
                pass
            p._mount(f"/proc/self/fd/{descriptor}", str(target), p.MS_BIND)
            flags = p.MS_BIND | p.MS_REMOUNT | p.MS_RDONLY | p.MS_NOSUID | p.MS_NODEV
            if record["role"] != "runtime":
                flags |= p.MS_NOEXEC
            p._mount(None, str(target), flags)
        finally:
            os.close(descriptor)
    output_parent = private_root / "scope/output"
    output_parent.mkdir(parents=True, exist_ok=False)
    os.chown(output_parent, RUN_UID, RUN_GID)
    for directory, _children, _files in os.walk(private_root):
        if Path(directory) != output_parent:
            os.chmod(directory, 0o555)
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
             == (RUN_UID, RUN_UID, RUN_GID, RUN_GID, []), "exact release identity was not established")
    for number, name in enumerate(("stdin.empty", "stdout.log", "stderr.log")):
        flags = os.O_RDONLY | os.O_CREAT if number == 0 else os.O_WRONLY | os.O_CREAT | os.O_EXCL
        descriptor = os.open(f"/scope/output/{name}", flags, 0o600)
        os.dup2(descriptor, number)
        if descriptor != number:
            os.close(descriptor)
    with Path("/scope/output/release_isolation_receipt.json").open("xb") as stream:
        stream.write(namespace_tools.canonical({"phase": "release_only_child_ready", "uid": RUN_UID,
                     "gid": RUN_GID, "mount_namespace": child_namespace, "capabilities": capabilities}))
    for record in binding["files"]:
        descriptor = os.open(record["virtual_path"], os.O_RDONLY)
        os.close(descriptor)
        _require(bool(os.statvfs(record["virtual_path"]).f_flag & p.MS_RDONLY), "release file mount is not read-only")
    environment = {name: os.environ[name] for name in ("SLURM_JOB_ID", "SLURMD_NODENAME", "SLURM_NODELIST") if name in os.environ}
    environment.update(PYTHONHOME=binding["python_home_virtual_path"], PYTHONPATH="/scope/code",
                       PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1",
                       OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    command = [binding["python_virtual_path"], "-B", "-s", "-u", "-m", WORKER_MODULE, "--run"]
    os.chdir("/scope/code")
    for value in [*binding["forbidden_host_paths"], *binding["forbidden_virtual_paths"], "/proc/self/root", "/proc/1/root"]:
        p._assert_denied(value)
    os.execve(command[0], command, environment)
    raise RetainedReleaseIsolationError("execve unexpectedly returned")


def launch_child(binding: dict[str, Any], private_root: Path, p: Any) -> None:
    pid = os.fork()
    if pid == 0:
        try:
            namespace_child(binding, private_root, p)
        except BaseException:
            os._exit(1)
        os._exit(1)
    _pid, status = os.waitpid(pid, 0)
    _require(os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0, "release child failed; preserve partial output without retry")


def retained_closure(private_root: Path) -> dict[str, str]:
    root = private_root / OUTPUT.lstrip("/")
    inventory = json.loads((root / "inventory.json").read_bytes())
    _require(type(inventory) is dict and inventory.get("status") == "RETAINED_INPUT_FILES_PUBLISHED_NOT_REVIEWED"
             and inventory.get("inventory_published_last") is True, "retained inventory is absent or incomplete")
    records = inventory.get("files")
    _require(type(records) is list and len(records) == 3 and all(type(record) is dict for record in records)
             and {record.get("path") for record in records} == NPY_NAMES, "exact three retained NPY names are required")
    for record in records:
        _require(type(record.get("bytes")) is int and record["bytes"] > 0
                 and (root / record["path"]).stat().st_size == record["bytes"], "retained file byte count differs")
    return {"status": "RELEASED_NOT_REVIEWED", "retained_directory": str(root)}


def execute(binding_path: str | Path, expected_binding_sha256: str, private_root: str | Path) -> dict[str, str]:
    namespace_tools.assert_root_cpu_context()
    raw = Path(binding_path).read_bytes()
    _require(hashlib.sha256(raw).hexdigest() == expected_binding_sha256, "externally reviewed final binding differs")
    binding = validate_binding(json.loads(raw))
    root = Path(namespace_tools.absolute_path(str(private_root)))
    _require(not root.exists(), "a unique unoccupied private root is required")
    p = namespace_tools.primitives()
    root.mkdir(parents=False, mode=0o700, exist_ok=False)
    launch_child(binding, root, p)
    return retained_closure(root)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binding")
    parser.add_argument("--expected-binding-sha256")
    parser.add_argument("--private-root")
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args(argv)
    if args.run:
        if any(value is None for value in (args.binding, args.expected_binding_sha256, args.private_root)):
            parser.error("--run requires an externally bound final binding and new private root")
        print(json.dumps(execute(args.binding, args.expected_binding_sha256, args.private_root), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
