"""Same-namespace PeMS L1 selection execution, not a preflight proof.

No runtime paths or metadata allowlist are inferred.  Actual execution requires
an independently reviewed, complete file binding and an already-root Linux
Slurm CPU context.  Default invocation does not read, write or launch anything.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import importlib
import json
import os
import re
import socket
import sys
from pathlib import Path, PurePosixPath
from typing import Any

SCHEMA = "stage2_pems_l1_selection_isolated_exec_20261001_v1"
BINDING_SCHEMA = "stage2_pems_l1_selection_isolation_binding_v1"
WORKER_MODULE = "scripts.revision.stage2_pems_l1_minimum_deployment_file_worker_20261001"
RUN_UID, RUN_GID = 1004, 1008
CLONE_NEWNS = 0x00020000
PRIMITIVE_SHA256 = "30e00b1483ac3f36e9319a52f585b956b924ebc0c1f9fbce370160c2723ec1ae"
CODE_IDENTITIES = {
    "stage2_pems_l1_minimum_deployment_file_worker_20261001.py": (
        "9dcdde24edddd112045cc67de1bb24e9717809fc3e8a9a414203e1b82101325d"
    ),
    "stage2_service_constrained_minimum_deployment.py": (
        "20bb3e61bf56ff7cc00c397578c61aeecc3f1c0b9826768591347f838cbd34a8"
    ),
    "stage2_retention_service_validation.py": (
        "6941c6dfd0a3a200fe63d8c3736c9cae942394c10faf2b37be32b71325954c68"
    ),
    "stage2_stage1_guided_complete_ranking.py": (
        "3227c0732aa94139c8f9913142e813381929f9ac9bad028819eb1ed568178b1d"
    ),
    "stage2_pems_l1_validation_resample_file_worker.py": (
        "432346e7bc9c7d0ec2bbdbc01ae261eedc9da1b91b6948c8e1d0d2d679b34cbf"
    ),
    "stage2_validation_curve_resample_bundle.py": (
        "f6750d102d2f00c10b0ef674ba71e05d0c4b999ae5a4c37aeba006bfffc302bc"
    ),
    "hpc_compute_guard.py": "dc1156abc0d37deae3a570a960a000b54a189998d6014a3fca474800ba8f5ba2",
}
DECODERS = frozenset(
    {
        "train_only_sample_lmmse",
        "train_only_laplacian_tikhonov",
        "true_none",
        "spectral_only",
        "train_only_graph_support",
    }
)
INPUT_FILES = ("service_manifest", "service_binding", "scientific_requirements")
OUTPUT = "/scope/output/selection"


class SelectionIsolationError(RuntimeError):
    """The reviewed execution binding or actual isolated execution is incomplete."""


def _require(value: bool, message: str) -> None:
    if not value:
        raise SelectionIsolationError(message)


def canonical(value: Any) -> bytes:
    return json.dumps(
        value, allow_nan=False, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode("utf-8")


def absolute_path(value: Any) -> str:
    _require(type(value) is str, "binding path must be a string")
    path = PurePosixPath(value)
    _require(
        path.is_absolute() and str(path) == value and ".." not in path.parts,
        "binding paths must be explicit normalized Linux absolute paths",
    )
    return value


def primitives() -> Any:
    path = Path(__file__).with_name("stage2_os_isolation_preflight.py")
    _require(
        hashlib.sha256(path.read_bytes()).hexdigest() == PRIMITIVE_SHA256,
        "OS primitive source differs from the reviewed source",
    )
    return importlib.import_module("scripts.revision.stage2_os_isolation_preflight")


def assert_root_cpu_context() -> str:
    from scripts.revision.hpc_compute_guard import assert_slurm_compute_context

    node = assert_slurm_compute_context()
    _require(
        re.fullmatch(r"node00[1-6]", node) is not None
        and socket.gethostname().split(".", 1)[0] == node,
        "selection requires one approved Slurm CPU node",
    )
    _require(
        sys.platform == "linux" and os.geteuid() == 0,
        "selection isolation requires an already-established Linux root context",
    )
    return node


def validate_binding(binding: dict[str, Any]) -> dict[str, Any]:
    _require(
        binding.get("schema") == BINDING_SCHEMA
        and binding.get("reviewed_for_model_selection") is True
        and binding.get("runtime_file_closure_reviewed") is True,
        "complete reviewed model-selection/runtime binding is required",
    )
    _require(
        binding.get("run_uid") == RUN_UID and binding.get("run_gid") == RUN_GID,
        "run identity must be UID1004/GID1008",
    )
    allowed = binding.get("files")
    _require(type(allowed) is list and bool(allowed), "explicit file bindings are missing")
    virtuals: dict[str, dict[str, Any]] = {}
    forbidden_hosts = binding.get("forbidden_host_paths")
    forbidden_virtuals = binding.get("forbidden_virtual_paths")
    _require(
        type(forbidden_hosts) is list
        and bool(forbidden_hosts)
        and type(forbidden_virtuals) is list
        and bool(forbidden_virtuals),
        "actual forbidden host and virtual paths must be declared",
    )
    for path in [*forbidden_hosts, *forbidden_virtuals]:
        absolute_path(path)
    for record in allowed:
        _require(
            type(record) is dict
            and set(record)
            == {"role", "source_path", "virtual_path", "byte_count", "sha256", "device", "inode"},
            "file binding must contain the reviewed file identity",
        )
        source, virtual = (
            absolute_path(record["source_path"]),
            absolute_path(record["virtual_path"]),
        )
        role = record["role"]
        _require(
            role in {"code", "runtime", "metadata"}, "selection only accepts code/runtime/JSON"
        )
        _require(
            virtual not in virtuals and not virtual.startswith(("/proc/", "/scope/output/")),
            "duplicate or disallowed virtual binding",
        )
        for forbidden in forbidden_hosts:
            _require(
                not PurePosixPath(source).is_relative_to(PurePosixPath(forbidden)),
                "allowed source is inside a forbidden host path",
            )
        for forbidden in forbidden_virtuals:
            _require(
                not PurePosixPath(virtual).is_relative_to(PurePosixPath(forbidden)),
                "allowed target is inside a forbidden virtual path",
            )
        _require(
            type(record["byte_count"]) is int
            and record["byte_count"] > 0
            and type(record["device"]) is int
            and type(record["inode"]) is int
            and re.fullmatch(r"[0-9a-f]{64}", str(record["sha256"])) is not None,
            "reviewed file identity is incomplete",
        )
        if role == "metadata":
            _require(
                source.endswith(".json")
                and virtual.startswith("/scope/metadata/")
                and virtual.endswith(".json"),
                "metadata binding must be an approved JSON file",
            )
        if role == "code":
            name = PurePosixPath(virtual).name
            _require(
                virtual == f"/scope/code/scripts/revision/{name}"
                and CODE_IDENTITIES.get(name) == record["sha256"],
                "selection code closure differs from approved source identities",
            )
        virtuals[virtual] = record
    _require(
        {PurePosixPath(path).name for path, item in virtuals.items() if item["role"] == "code"}
        == set(CODE_IDENTITIES),
        "selection code closure is incomplete",
    )
    python = absolute_path(binding.get("python_virtual_path"))
    _require(
        python in virtuals and virtuals[python]["role"] == "runtime",
        "Python executable is absent from the reviewed runtime closure",
    )
    absolute_path(binding.get("python_home_virtual_path"))
    inputs = binding.get("inputs")
    _require(
        type(inputs) is dict
        and set(inputs) == {*INPUT_FILES, "prediction_directories", "paired_directory"},
        "exact selection input paths are required",
    )
    for field in INPUT_FILES:
        path = absolute_path(inputs[field])
        _require(
            path in virtuals and virtuals[path]["role"] == "metadata",
            f"missing {field} JSON binding",
        )
    directories = inputs["prediction_directories"]
    _require(
        type(directories) is list and len(directories) == 17 and len(set(directories)) == 17,
        "the 17 accepted prediction inventory directories are required",
    )
    for directory in [*directories, inputs["paired_directory"]]:
        absolute_path(directory)
        _require(f"{directory}/inventory.json" in virtuals, "input inventory is not bound")
    for decoder in DECODERS:
        _require(
            f"{inputs['paired_directory']}/{decoder}.resample_package.json" in virtuals,
            "one of the five paired packages is not bound",
        )
    return binding


def selection_command(binding: dict[str, Any]) -> list[str]:
    inputs = binding["inputs"]
    command = [
        binding["python_virtual_path"],
        "-B",
        "-s",
        "-u",
        "-m",
        WORKER_MODULE,
        "--selector-snapshot",
        "/scope/code",
    ]
    for name in INPUT_FILES:
        command.extend(["--" + name.replace("_", "-"), inputs[name]])
    for directory in inputs["prediction_directories"]:
        command.extend(["--prediction-directory", directory])
    return [
        *command,
        "--paired-directory",
        inputs["paired_directory"],
        "--output-directory",
        OUTPUT,
        "--run",
    ]


def namespace_child(binding: dict[str, Any], private_root: Path, p: Any) -> None:
    """Unshare, chroot, irreversibly drop privileges, deny paths, then exec directly."""

    parent_namespace = os.readlink("/proc/self/ns/mnt")
    cap_last = int(Path("/proc/sys/kernel/cap_last_cap").read_text().strip())
    _require(0 <= cap_last <= 63, "kernel capability range is unavailable")
    if p._libc().unshare(ctypes.c_int(CLONE_NEWNS)) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    child_namespace = os.readlink("/proc/self/ns/mnt")
    _require(parent_namespace != child_namespace, "mount namespace did not change")
    p._mount(None, "/", p.MS_REC | p.MS_PRIVATE)
    for record in binding["files"]:
        identity = p.FileIdentity(
            path=record["source_path"],
            byte_count=record["byte_count"],
            sha256=record["sha256"],
            device=record["device"],
            inode=record["inode"],
        )
        descriptor = p._open_reviewed_file(identity, "selection allowed source")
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
    _require(
        (os.getuid(), os.geteuid(), os.getgid(), os.getegid(), os.getgroups())
        == (RUN_UID, RUN_UID, RUN_GID, RUN_GID, []),
        "exact run identity was not established",
    )
    for number, name in enumerate(("stdin.empty", "stdout.log", "stderr.log")):
        flags = os.O_RDONLY | os.O_CREAT if number == 0 else os.O_WRONLY | os.O_CREAT | os.O_EXCL
        descriptor = os.open(f"/scope/output/{name}", flags, 0o600)
        os.dup2(descriptor, number)
        if descriptor != number:
            os.close(descriptor)
    for record in binding["files"]:
        _require(
            p._hash_visible_file(record["virtual_path"])
            == (record["byte_count"], record["sha256"]),
            "mounted allowed file identity differs",
        )
        _require(
            bool(os.statvfs(record["virtual_path"]).f_flag & p.MS_RDONLY),
            "allowed mount is not read-only",
        )
    forbidden = [
        *binding["forbidden_host_paths"],
        *binding["forbidden_virtual_paths"],
        "/proc/self/root",
        "/proc/1/root",
    ]
    denial = {path: p._assert_denied(path) for path in forbidden}
    receipt = {
        "schema": SCHEMA,
        "phase": "model_selection",
        "uid": RUN_UID,
        "gid": RUN_GID,
        "mount_namespace": child_namespace,
        "forbidden_denial_errno": denial,
        "same_namespace_direct_execve": True,
        "future_observations_read": False,
    }
    with Path("/scope/output/isolation_receipt.json").open("xb") as stream:
        stream.write(canonical(receipt))
    environment = {
        name: os.environ[name]
        for name in ("SLURM_JOB_ID", "SLURMD_NODENAME", "SLURM_NODELIST")
        if name in os.environ
    }
    environment.update(
        PYTHONHOME=binding["python_home_virtual_path"],
        PYTHONPATH="/scope/code",
        PYTHONNOUSERSITE="1",
        PYTHONDONTWRITEBYTECODE="1",
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
    )
    os.chdir("/scope/code")
    command = selection_command(binding)
    os.execve(command[0], command, environment)
    raise SelectionIsolationError("execve unexpectedly returned")


def launch_child(binding: dict[str, Any], private_root: Path, p: Any) -> None:
    pid = os.fork()
    if pid == 0:
        try:
            namespace_child(binding, private_root, p)
        except BaseException:
            os._exit(1)
        os._exit(1)
    _pid, status = os.waitpid(pid, 0)
    _require(
        os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0,
        "isolated selection did not complete; preserve its private output",
    )


def publish_results(private_root: Path, output_directory: Path) -> None:
    root = private_root / OUTPUT.lstrip("/")
    inventory_raw = (root / "inventory.json").read_bytes()
    _require(
        len(inventory_raw) <= 2 * 1024 * 1024, "selection inventory is not a small JSON result"
    )
    inventory = json.loads(inventory_raw)
    _require(
        inventory.get("schema") == "stage2_pems_l1_minimum_deployment_inventory_v1"
        and inventory.get("status") == "complete"
        and inventory.get("completed_record_count") == 5
        and inventory.get("inventory_published_last") is True,
        "selection result inventory is incomplete",
    )
    records = inventory.get("records")
    _require(
        type(records) is list
        and len(records) == 5
        and {item["decoder_id"] for item in records} == DECODERS,
        "selection results do not cover the five decoder bundles",
    )
    pending = []
    for record in records:
        name = f"{record['decoder_id']}.minimum_deployment.json"
        _require(record.get("path") == name, "selection record path differs")
        raw = (root / name).read_bytes()
        _require(
            len(raw) <= 2 * 1024 * 1024
            and hashlib.sha256(raw).hexdigest() == record.get("file_sha256")
            and record.get("selection_status") in {"selected", "not_identified"},
            "selection record is incomplete or differs from its inventory",
        )
        pending.append((name, raw))
    receipt = (private_root / "scope/output/isolation_receipt.json").read_bytes()
    _require(len(receipt) <= 2 * 1024 * 1024, "isolation receipt is not small")
    output_directory.mkdir(parents=False, exist_ok=False)
    for name, raw in [
        *pending,
        ("isolation_receipt.json", receipt),
        ("inventory.json", inventory_raw),
    ]:
        with (output_directory / name).open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())


def execute(
    binding_path: Path, expected_binding_sha256: str, private_root: Path, output_directory: Path
) -> None:
    assert_root_cpu_context()  # Guard before binding, runtime, metadata or namespace work.
    raw = binding_path.read_bytes()
    _require(
        hashlib.sha256(raw).hexdigest() == expected_binding_sha256,
        "reviewed binding identity differs",
    )
    binding = validate_binding(json.loads(raw))
    _require(
        not private_root.exists() and not output_directory.exists(),
        "new private/output paths are required",
    )
    p = primitives()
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
        print(
            json.dumps(
                {
                    "schema": SCHEMA,
                    "action": "plan",
                    "input_read": False,
                    "write_performed": False,
                    "namespace_created": False,
                    "scientific_execution_started": False,
                    "runtime_full_closure_required": True,
                },
                sort_keys=True,
            )
        )
        return 0
    if any(
        value is None
        for value in (
            args.binding,
            args.expected_binding_sha256,
            args.private_root,
            args.output_directory,
        )
    ):
        parser.error(
            "--run requires an explicit reviewed binding identity and new private/output paths"
        )
    execute(args.binding, args.expected_binding_sha256, args.private_root, args.output_directory)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
