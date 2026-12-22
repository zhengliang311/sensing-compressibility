"""Prepare the real PeMS paired-producer isolation route, never a proof grant.

The existing py310 runtime and every validation payload require explicit,
reviewed file bindings.  No binding, runtime or scientific output is constructed
by default.  The producer's package interface has no fixed file-size ceiling;
completed packages are published by streaming, not a selection-record cap.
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

SCHEMA = "stage2_pems_l1_paired_isolated_exec_20261001_v1"
BINDING_SCHEMA = "stage2_pems_l1_paired_isolation_binding_v1"
WORKER_MODULE = "scripts.revision.stage2_pems_l1_validation_resample_file_worker"
PROCESS_MEMORY_LIMIT_BYTES = 160 * 1024**3
PY310_ROOT = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310"
OUTPUT = "/scope/output/paired"
RUN_UID, RUN_GID = 1004, 1008
CODE_IDENTITIES = {
    name: namespace_tools.CODE_IDENTITIES[name]
    for name in (
        "stage2_pems_l1_validation_resample_file_worker.py",
        "stage2_validation_curve_resample_bundle.py",
        "stage2_stage1_guided_complete_ranking.py",
        "hpc_compute_guard.py",
    )
}
CODE_IDENTITIES["stage2_retention_service_validation.py"] = (
    "2db0a86ef16ff97c7a68db98ed81b3c7d" "b6b2ecd0bf95ecd42dc52f556359730"
)
DECODERS = namespace_tools.DECODERS
INPUT_FILES = ("service_manifest", "service_binding", "scientific_requirements")


class PairedIsolationError(RuntimeError):
    """The paired execution binding or isolated producer publication is incomplete."""


def _require(value: bool, message: str) -> None:
    if not value:
        raise PairedIsolationError(message)


def validate_binding(binding: dict[str, Any]) -> dict[str, Any]:
    path = namespace_tools.absolute_path
    _require(binding.get("schema") == BINDING_SCHEMA
             and binding.get("reviewed_for_paired_production") is True
             and binding.get("runtime_file_closure_reviewed") is True
             and binding.get("input_file_closure_reviewed") is True,
             "complete reviewed paired source/runtime/input closure is required")
    _require(binding.get("runtime_source_root") == PY310_ROOT
             and binding.get("runtime_python_version") == "3.10",
             "paired production must use the existing scomp-py310 runtime")
    _require(binding.get("run_uid") == RUN_UID and binding.get("run_gid") == RUN_GID,
             "run identity must be UID1004/GID1008")
    forbidden_hosts, forbidden_virtuals = binding.get("forbidden_host_paths"), binding.get("forbidden_virtual_paths")
    _require(type(forbidden_hosts) is list and bool(forbidden_hosts)
             and type(forbidden_virtuals) is list and bool(forbidden_virtuals),
             "actual forbidden host and virtual paths must be supplied")
    for value in [*forbidden_hosts, *forbidden_virtuals]:
        path(value)
    files = binding.get("files")
    _require(type(files) is list and bool(files), "explicit allowed file bindings are missing")
    virtuals = {}
    for record in files:
        _require(type(record) is dict and set(record) == {
            "role", "source_path", "virtual_path", "byte_count", "sha256", "device", "inode"},
            "reviewed file binding identity is incomplete")
        source, virtual = path(record["source_path"]), path(record["virtual_path"])
        role = record["role"]
        _require(role in {"code", "runtime", "metadata", "validation_payload"}, "unapproved paired file role")
        _require(virtual not in virtuals and virtual != "/proc"
                 and not virtual.startswith(("/proc/", "/scope/output/")), "duplicate or disallowed virtual path")
        _require(type(record["byte_count"]) is int and record["byte_count"] > 0
                 and type(record["device"]) is int and type(record["inode"]) is int
                 and len(str(record["sha256"])) == 64
                 and all(ch in "0123456789abcdef" for ch in str(record["sha256"])),
                 "reviewed allowed-file identity is incomplete")
        for value in forbidden_hosts:
            _require(not PurePosixPath(source).is_relative_to(value), "allowed source is a forbidden host input")
        for value in forbidden_virtuals:
            _require(not PurePosixPath(virtual).is_relative_to(value), "allowed target is a forbidden virtual input")
        if role == "code":
            name = PurePosixPath(virtual).name
            _require(virtual == f"/scope/code/scripts/revision/{name}"
                     and CODE_IDENTITIES.get(name) == record["sha256"], "paired code closure identity differs")
        if role in {"metadata", "validation_payload"}:
            suffix = ".json" if role == "metadata" else ".npz"
            _require(source.endswith(suffix) and virtual.startswith("/scope/inputs/")
                     and virtual.endswith(suffix), "paired input binding has the wrong file role")
        virtuals[virtual] = record
    _require({PurePosixPath(value).name for value, record in virtuals.items() if record["role"] == "code"}
             == set(CODE_IDENTITIES), "the original five-module paired source closure is required")
    python = path(binding.get("python_virtual_path"))
    _require(python in virtuals and virtuals[python]["role"] == "runtime"
             and PurePosixPath(virtuals[python]["source_path"]).is_relative_to(PY310_ROOT),
             "Python must be bound from the existing py310 environment")
    path(binding.get("python_home_virtual_path"))
    inputs = binding.get("inputs")
    _require(type(inputs) is dict and set(inputs) == {*INPUT_FILES, "prediction_directories"},
             "exact paired input paths are required")
    for name in INPUT_FILES:
        value = path(inputs[name])
        _require(value in virtuals and virtuals[value]["role"] == "metadata", f"missing {name} metadata")
    directories = inputs["prediction_directories"]
    _require(type(directories) is list and len(directories) == 17 and len(set(directories)) == 17,
             "the 17 accepted prediction directories are required")
    for directory in directories:
        path(directory)
        inventory = virtuals.get(directory + "/inventory.json")
        _require(inventory is not None and inventory["role"] == "metadata", "prediction inventory is not bound")
        _require(any(record["role"] == "validation_payload" and PurePosixPath(value).parent == PurePosixPath(directory)
                     for value, record in virtuals.items()), "validation payload closure is absent for a prediction run")
    _require(all(str(PurePosixPath(value).parent) in directories for value, record in virtuals.items()
                 if record["role"] == "validation_payload"), "payload is outside the accepted prediction directories")
    return binding


def producer_command(binding: dict[str, Any]) -> list[str]:
    inputs = binding["inputs"]
    command = [binding["python_virtual_path"], "-B", "-s", "-u", "-m", WORKER_MODULE]
    for name in INPUT_FILES:
        command.extend(["--" + name.replace("_", "-"), inputs[name]])
    for directory in inputs["prediction_directories"]:
        command.extend(["--prediction-directory", directory])
    return [*command, "--output-directory", OUTPUT, "--process-memory-limit-bytes",
            str(PROCESS_MEMORY_LIMIT_BYTES), "--run"]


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
        descriptor = p._open_reviewed_file(identity, "paired allowed source")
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
    p._clear_and_verify_capabilities(cap_last)
    _require((os.getuid(), os.geteuid(), os.getgid(), os.getegid(), os.getgroups())
             == (RUN_UID, RUN_UID, RUN_GID, RUN_GID, []), "exact paired run identity was not established")
    for number, name in enumerate(("stdin.empty", "stdout.log", "stderr.log")):
        flags = os.O_RDONLY | os.O_CREAT if number == 0 else os.O_WRONLY | os.O_CREAT | os.O_EXCL
        descriptor = os.open(f"/scope/output/{name}", flags, 0o600)
        os.dup2(descriptor, number)
        if descriptor != number:
            os.close(descriptor)
    for record in binding["files"]:
        # Production-only identity checks include the allowed validation payloads.
        _require(p._hash_visible_file(record["virtual_path"]) == (record["byte_count"], record["sha256"]),
                 "mounted paired file identity differs")
        _require(bool(os.statvfs(record["virtual_path"]).f_flag & p.MS_RDONLY), "paired mount is not read-only")
    forbidden = [*binding["forbidden_host_paths"], *binding["forbidden_virtual_paths"], "/proc/self/root", "/proc/1/root"]
    denials = {value: p._assert_denied(value) for value in forbidden}
    receipt = {"schema": SCHEMA, "phase": "paired_production", "uid": RUN_UID, "gid": RUN_GID,
               "mount_namespace": child_namespace, "forbidden_denial_errno": denials,
               "same_namespace_direct_execve": True, "future_observations_read": False}
    with Path("/scope/output/isolation_receipt.json").open("xb") as stream:
        stream.write(namespace_tools.canonical(receipt))
    environment = {name: os.environ[name] for name in ("SLURM_JOB_ID", "SLURMD_NODENAME", "SLURM_NODELIST") if name in os.environ}
    environment.update(PYTHONHOME=binding["python_home_virtual_path"], PYTHONPATH="/scope/code",
                       PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="12",
                       OPENBLAS_NUM_THREADS="12", MKL_NUM_THREADS="12")
    os.chdir("/scope/code")
    command = producer_command(binding)
    os.execve(command[0], command, environment)
    raise PairedIsolationError("execve unexpectedly returned")


def launch_child(binding: dict[str, Any], private_root: Path, p: Any) -> None:
    pid = os.fork()
    if pid == 0:
        try:
            namespace_child(binding, private_root, p)
        except BaseException:
            os._exit(1)
        os._exit(1)
    _pid, status = os.waitpid(pid, 0)
    _require(os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0,
             "isolated paired child did not complete; preserve private output and do not publish")


def publish_results(private_root: Path, output_directory: Path) -> None:
    root = private_root / OUTPUT.lstrip("/")
    raw = (root / "inventory.json").read_bytes()
    inventory = json.loads(raw)
    _require(inventory.get("schema") == "stage2_pems_l1_validation_resample_inventory_v1"
             and inventory.get("status") == "complete" and inventory.get("partition") == "validation"
             and inventory.get("expected_package_count") == 5 and inventory.get("completed_package_count") == 5
             and inventory.get("inventory_published_last") is True
             and inventory.get("failed_decoder_ids") == [] and inventory.get("missing_decoder_ids") == [],
             "paired producer inventory is incomplete")
    records = inventory.get("packages")
    _require(type(records) is list and len(records) == 5
             and {item["decoder_id"] for item in records} == DECODERS, "paired package panel is incomplete")
    for record in records:
        _require(record.get("path") == f"{record['decoder_id']}.resample_package.json", "paired package path differs")
    output_directory.mkdir(parents=False, exist_ok=False)
    for record in records:
        digest = hashlib.sha256()
        with (root / record["path"]).open("rb") as source, (output_directory / record["path"]).open("xb") as target:
            while chunk := source.read(1024 * 1024):
                target.write(chunk)
                digest.update(chunk)
            target.flush()
            os.fsync(target.fileno())
        _require(digest.hexdigest() == record.get("file_sha256"), "paired package differs; retain incomplete publication")
    receipt = (private_root / "scope/output/isolation_receipt.json").read_bytes()
    for name, payload in (("isolation_receipt.json", receipt), ("inventory.json", raw)):
        with (output_directory / name).open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())


def execute(binding_path: Path, expected_binding_sha256: str, private_root: Path, output_directory: Path) -> None:
    namespace_tools.assert_root_cpu_context()  # Guard before any binding/runtime/scientific read.
    raw = binding_path.read_bytes()
    _require(hashlib.sha256(raw).hexdigest() == expected_binding_sha256, "reviewed paired binding identity differs")
    binding = validate_binding(json.loads(raw))
    _require(not private_root.exists() and not output_directory.exists(), "new private/output paths are required")
    p = namespace_tools.primitives()  # Only low-level OS helpers; never static_preflight or proof.
    private_root.mkdir(parents=False, mode=0o700, exist_ok=False)
    launch_child(binding, private_root, p)
    publish_results(private_root, output_directory)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binding", type=Path)
    parser.add_argument("--expected-binding-sha256")
    parser.add_argument("--private-root", type=Path)
    parser.add_argument("--output-directory", type=Path)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args(argv)
    if not args.run:
        print(json.dumps({"schema": SCHEMA, "action": "plan", "status": "PREPARATION",
                          "input_read": False, "write_performed": False, "namespace_created": False,
                          "scientific_execution_started": False, "runtime": "existing_scomp_py310",
                          "process_memory_limit_bytes": PROCESS_MEMORY_LIMIT_BYTES,
                          "complete_reviewed_file_closure_required": True}, sort_keys=True))
        return 0
    if any(value is None for value in (args.binding, args.expected_binding_sha256, args.private_root, args.output_directory)):
        parser.error("--run requires complete reviewed paired bindings and new private/output paths")
    execute(args.binding, args.expected_binding_sha256, args.private_root, args.output_directory)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
