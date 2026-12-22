"""Lineage-sealed wrapper around the frozen parallel-v3 scientific runner.

The reviewed v3 runner bytes are read once, hashed, and executed from those
same bytes.  This wrapper does not alter scientific arguments or algorithms;
it only requires one exact v5 lineage contract and copies that contract into
the immutable receipt and runner records created by the v3 implementation.
"""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
import math
import os
import re
import shlex
import stat
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from importlib.machinery import EXTENSION_SUFFIXES, ExtensionFileLoader, ModuleSpec
from pathlib import Path
from types import ModuleType
from typing import Any

CANONICAL_ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
BASE_RUNNER_PATH = CANONICAL_ROOT / "scripts/revision/stage1_v10k_parallel_runner_v3.py"
BASE_RUNNER_SHA256 = "79213ab96763aea48d267dae53d435a4810674d49800bf75946cbfadb7c9925f"
EXPECTED_SOLVER_SHA256 = "450459815d115f22a819183c1c8420529ab4c75b51083eea831d62e787d81390"
EXECUTION_PROTOCOL = "parallel_v3"
RESOURCE_LOCK_PROTOCOL = "one_v10k_per_node_plus_12_cpu_locks_v1"
BATCH_ID = "stage1_v10k_parallel_v3_20260901"
HEARTBEAT_SECONDS = 300
WATCHDOG_SECONDS = 82800
CONTROL_PROTOCOL = "parallel_v5_terminal_and_claim_recovery"
LINEAGE_SCHEMA = "stage1_v10k_parallel_v5_runtime_lineage_v1"
APPROVED_BATCH_SHA256 = "42787f0051b204355e8fc87db6c4bdf0fe8831222031f3b58a331656256ae632"
EXECUTION_POLICY = "bounded_parallel_v3_one_v10k_per_node"
SELECTION_POLICY = "parallel_v3_node001_node006_live_resource_rank"
REMOTE_PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
BASH_PATH = "/bin/bash"
SHA256SUM_PATH = "/usr/bin/sha256sum"
NICE_PATH = "/usr/bin/nice"
TASKSET_PATH = "/usr/bin/taskset"
TIME_PATH = "/usr/bin/time"
ENV_PATH = "/usr/bin/env"
REMOTE_PYTHON_SHA256 = ""
REMOTE_PYTHON_VERSION = ""
SCIENTIFIC_RUNTIME_MANIFEST_SHA256 = ""
SCIENTIFIC_RUNTIME_MANIFEST_BUNDLE_NAME = "stage1_scientific_runtime_reviewed_v2.json"
REMOTE_ENV_ROOT = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310")
PETSC_DIR = "/cm/shared/apps/petsc-3.14.0"
PETSC_ARCH = "test"
SLEPC_DIR = "/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2"
SLEPC_PYTHON = "/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current"
EXPECTED_NUMPY_VERSION = "2.1.3"
NUMPY_SITE_PACKAGES = REMOTE_ENV_ROOT / "lib/python3.10/site-packages"
NUMPY_PACKAGE_ROOT = NUMPY_SITE_PACKAGES / "numpy"
NUMPY_DIST_INFO = NUMPY_SITE_PACKAGES / "numpy-2.1.3.dist-info"
LAUNCH_INTENT_SHA256_PLACEHOLDER = "__STAGE1_V5_LAUNCH_INTENT_SHA256__"
# These three values must be filled only from an independently reviewed remote
# inventory.  Until then formal science fails before the frozen v3 bytes run.
EXPECTED_NUMPY_INIT_SHA256 = ""
EXPECTED_NUMPY_METADATA_SHA256 = ""
EXPECTED_NUMPY_RECORD_SHA256 = ""
PETSC_VERSION_HEADER = Path(f"{PETSC_DIR}/include/petscversion.h")
SLEPC_VERSION_HEADER = Path(f"{SLEPC_DIR}/include/slepcversion.h")
SLEPC4PY_INIT = Path(f"{SLEPC_PYTHON}/slepc4py/__init__.py")
EXPECTED_PETSC_VERSION_HEADER_SHA256 = ""
EXPECTED_SLEPC_VERSION_HEADER_SHA256 = ""
EXPECTED_SLEPC4PY_INIT_SHA256 = ""
_RUN_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_PREFIX = re.compile(r"^all4_w10_(\d{8})_(\d{8})_recert_r([1-9][0-9]*)$")
_NODE = re.compile(r"^node00[1-7]$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_CANONICAL_UTC = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")
_INFRASTRUCTURE_VERIFIED_EXEC_WRAPPER = r"""
set -Eeuo pipefail
target_path=$1
target_expected=$2
shift 2
test -f "$target_path"
test ! -L "$target_path"
observed=$(/usr/bin/sha256sum -- "$target_path")
observed=${observed%% *}
test "$observed" = "$target_expected"
exec -a "$target_path" "$target_path" "$@"
""".strip()

# Bash and sha256sum are part of the declared host-infrastructure trust root.
# Every scientific-runtime file is hashed before Python is considered.  The
# Python executable is deliberately the final object hashed, immediately
# followed by the shell builtin ``exec``; no Python process can reach the
# runtime driver through a path-only check.
_SEALED_RUNTIME_FILE_VERIFIER = r"""
set -Eeuo pipefail
count=$1
shift
case "$count" in
  ''|*[!0-9]*) exit 70 ;;
esac
test "$count" -gt 0
i=0
while test "$i" -lt "$count"; do
  target_path=$1
  target_expected=$2
  shift 2
  test -f "$target_path"
  test ! -L "$target_path"
  observed=$(/usr/bin/sha256sum -- "$target_path")
  observed=${observed%% *}
  test "$observed" = "$target_expected"
  i=$((i + 1))
done
python_path=$1
python_expected=$2
shift 2
# Bash adds PWD/SHLVL bookkeeping even under env -i.  Remove those shell-only
# names before the final executable check so Python receives exactly the
# reviewed scientific environment and nothing inherited from the supervisor.
export -n PWD OLDPWD SHLVL _ 2>/dev/null || true
unset PWD OLDPWD SHLVL _ 2>/dev/null || true
test -f "$python_path"
test ! -L "$python_path"
python_observed=$(/usr/bin/sha256sum -- "$python_path")
python_observed=${python_observed%% *}
test "$python_observed" = "$python_expected"
exec -a "$python_path" "$python_path" "$@"
""".strip()

# This source is executed only by the just-rehashed Python with -I -B -S.  It
# repeats every file check while retaining descriptors, imports the complete
# numerical stack, closes the declared native-library mapping, and executes
# the already-opened solver bytes.  Keeping it as a literal makes the driver
# part of the independently pinned v5 runner fingerprint.
_SEALED_RUNTIME_DRIVER = r"""\
import hashlib, importlib, json, os, stat, sys, types

SHA = set("0123456789abcdef")
SYSTEM_PREFIXES = ("/lib/", "/lib64/", "/usr/lib/", "/usr/lib64/")

def fail(message):
    raise RuntimeError("stage1_v5_runtime:" + message)

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")

def digest_ok(value):
    return isinstance(value, str) and len(value) == 64 and not (set(value) - SHA)

def stable_open(path, expected, expected_size=None):
    if not isinstance(path, str) or not path.startswith("/") or ".." in path.split("/"):
        fail("noncanonical_path")
    if os.path.islink(path) or os.path.realpath(path) != path:
        fail("symlink_or_alias:" + path)
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            fail("not_regular:" + path)
        h = hashlib.sha256()
        size = 0
        while True:
            block = os.read(fd, 1024 * 1024)
            if not block:
                break
            h.update(block)
            size += len(block)
        after = os.fstat(fd)
        if (after.st_dev, after.st_ino, after.st_size) != (before.st_dev, before.st_ino, before.st_size):
            fail("changed_while_reading:" + path)
        if size != before.st_size or h.hexdigest() != expected:
            fail("fingerprint_differs:" + path)
        if expected_size is not None and size != expected_size:
            fail("size_differs:" + path)
        os.lseek(fd, 0, os.SEEK_SET)
        return fd, (before.st_dev, before.st_ino, before.st_size), h.hexdigest()
    except BaseException:
        os.close(fd)
        raise

def module_origin(module):
    specification = getattr(module, "__spec__", None)
    origin = getattr(specification, "origin", None) or getattr(module, "__file__", None)
    return os.path.realpath(origin) if isinstance(origin, str) and origin.startswith("/") else origin

def mapped_paths():
    paths = set()
    with open("/proc/self/maps", "r", encoding="utf-8") as handle:
        for line in handle:
            fields = line.rstrip("\n").split(None, 5)
            if len(fields) < 6 or not fields[5].startswith("/"):
                continue
            if fields[5].endswith(" (deleted)"):
                fail("deleted_mapping")
            paths.add(os.path.realpath(fields[5]))
    return paths

def main():
    if len(sys.argv) < 7:
        fail("argv")
    mode, manifest_path, expected_manifest, node, solver_path, expected_solver = sys.argv[1:7]
    solver_args = sys.argv[7:]
    if mode not in {"smoke", "solve"} or node not in {"node001", "node002", "node003", "node004", "node005", "node006", "node007"}:
        fail("mode_or_node")
    if not (sys.flags.isolated == 1 and sys.flags.no_site == 1 and sys.flags.no_user_site == 1 and sys.dont_write_bytecode):
        fail("python_flags")
    if "sitecustomize" in sys.modules or "usercustomize" in sys.modules:
        fail("customization")
    if not digest_ok(expected_manifest):
        fail("manifest_pin")
    manifest_fd, manifest_identity, _ = stable_open(manifest_path, expected_manifest)
    raw = b""
    while True:
        block = os.read(manifest_fd, 1024 * 1024)
        if not block:
            break
        raw += block
    if hashlib.sha256(raw).hexdigest() != expected_manifest:
        fail("manifest_fingerprint")
    manifest = json.loads(raw)
    if canonical(manifest) + b"\n" != raw:
        fail("manifest_not_canonical")
    if manifest.get("schema") != "stage1_scientific_runtime_reviewed_v2" or manifest.get("human_review_approved") is not True:
        fail("manifest_contract")
    if node not in manifest.get("observed_hosts", []):
        fail("host_not_reviewed")
    expected_environment = manifest.get("environment")
    if not isinstance(expected_environment, dict) or dict(os.environ) != expected_environment:
        fail("environment")
    python = manifest.get("python")
    if not isinstance(python, dict) or sys.executable != python.get("path") or ".".join(map(str, sys.version_info[:3])) != python.get("version"):
        fail("python_identity")
    expected_stdlib = os.path.realpath(os.path.join(os.path.dirname(os.path.dirname(sys.executable)), "lib", "python" + str(sys.version_info.major) + "." + str(sys.version_info.minor)))
    if manifest.get("standard_library_root") != expected_stdlib:
        fail("standard_library_root")
    if not digest_ok(python.get("sha256")):
        fail("python_pin")
    python_fd, python_identity, _ = stable_open(sys.executable, python["sha256"], python.get("bytes"))
    descriptors = [manifest_fd, python_fd]
    descriptor_by_path = {manifest_path: (manifest_fd, expected_manifest), sys.executable: (python_fd, python["sha256"])}
    identities = {manifest_path: manifest_identity, sys.executable: python_identity}
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        fail("empty_file_closure")
    indexed = {}
    try:
        for item in files:
            if not isinstance(item, dict) or set(item) != {"path", "realpath", "bytes", "sha256", "roles"}:
                fail("file_schema")
            path = item["path"]
            realpath = item["realpath"]
            if path != realpath or path in indexed or not digest_ok(item["sha256"]):
                fail("file_identity")
            if type(item["bytes"]) is not int or item["bytes"] < 0 or not isinstance(item["roles"], list) or not item["roles"]:
                fail("file_metadata")
            fd, identity, _ = stable_open(path, item["sha256"], item["bytes"])
            descriptors.append(fd)
            descriptor_by_path[path] = (fd, item["sha256"])
            identities[path] = identity
            indexed[path] = item
        paths = manifest.get("python_paths")
        if not isinstance(paths, list) or not paths or any(not isinstance(item, str) or not item.startswith("/") for item in paths):
            fail("python_paths")
        preserved = [entry for entry in sys.path if isinstance(entry, str) and entry and "site-packages" not in entry]
        sys.path[:] = preserved + paths
        modules = manifest.get("modules")
        if not isinstance(modules, dict) or set(modules) != {"numpy", "scipy", "petsc4py", "slepc4py"}:
            fail("module_set")
        loaded = {}
        for name in ("numpy", "scipy", "petsc4py", "slepc4py"):
            module = importlib.import_module(name)
            expected = modules[name]
            if not isinstance(expected, dict) or set(expected) != {"origin", "version"}:
                fail("module_schema:" + name)
            if module_origin(module) != expected["origin"] or str(getattr(module, "__version__", "")) != expected["version"]:
                fail("module_identity:" + name)
            if expected["origin"] not in indexed:
                fail("module_origin_not_closed:" + name)
            loaded[name] = module
        from petsc4py import PETSc
        from slepc4py import SLEPc
        if PETSc is None or SLEPc is None:
            fail("petsc_slepc_import")
        maps = mapped_paths()
        declared_native = manifest.get("native_dependencies")
        if not isinstance(declared_native, dict) or set(declared_native) != {"petsc", "slepc", "mpi", "blas_lapack"}:
            fail("native_schema")
        for role, required in declared_native.items():
            if not isinstance(required, list) or not required:
                fail("native_role_empty:" + role)
            for path in required:
                if path not in indexed or path not in maps:
                    fail("native_not_mapped:" + role + ":" + str(path))
        allowed_mapped = set(indexed) | {sys.executable}
        for path in maps:
            if path.startswith(SYSTEM_PREFIXES):
                continue
            if path not in allowed_mapped:
                fail("unreviewed_mapping:" + path)
        roots = tuple(root.rstrip("/") + "/" for root in manifest["non_system_roots"])
        for name, module in tuple(sys.modules.items()):
            origin = module_origin(module)
            if not isinstance(origin, str) or not origin.startswith("/"):
                continue
            if origin.startswith(roots) and origin not in indexed:
                fail("unreviewed_loaded_module_before_science:" + name + ":" + origin)
        for path, identity in identities.items():
            observed = os.stat(path, follow_symlinks=False)
            if (observed.st_dev, observed.st_ino, observed.st_size) != identity:
                fail("identity_changed_before_science:" + path)
        if mode == "smoke":
            print(json.dumps({"schema": "stage1_scientific_runtime_smoke_v2", "node": node, "manifest_sha256": expected_manifest, "read_only": True, "imports": sorted(loaded), "mapped_native": declared_native}, sort_keys=True, separators=(",", ":")), flush=True)
            return 0
        if not digest_ok(expected_solver) or expected_solver != manifest.get("solver_sha256"):
            fail("solver_pin")
        solver_fd, solver_identity, _ = stable_open(solver_path, expected_solver)
        descriptors.append(solver_fd)
        descriptor_by_path[solver_path] = (solver_fd, expected_solver)
        identities[solver_path] = solver_identity
        source = b""
        while True:
            block = os.read(solver_fd, 1024 * 1024)
            if not block:
                break
            source += block
        namespace = {"__name__": "__main__", "__file__": solver_path, "__package__": None, "__cached__": None}
        sys.argv[:] = [solver_path, *solver_args]
        try:
            exec(compile(source, solver_path, "exec", dont_inherit=True), namespace)
        finally:
            for name, module in tuple(sys.modules.items()):
                origin = module_origin(module)
                if not isinstance(origin, str) or not origin.startswith("/"):
                    continue
                if origin.startswith(roots) and origin not in indexed and origin != solver_path:
                    fail("unreviewed_loaded_module:" + name + ":" + origin)
            final_maps = mapped_paths()
            for path in final_maps:
                if path.startswith(SYSTEM_PREFIXES):
                    continue
                if path not in allowed_mapped and path != solver_path:
                    fail("unreviewed_final_mapping:" + path)
            for path, (fd, expected) in descriptor_by_path.items():
                observed = os.stat(path, follow_symlinks=False)
                if (observed.st_dev, observed.st_ino, observed.st_size) != identities[path]:
                    fail("path_identity_changed_during_science:" + path)
                os.lseek(fd, 0, os.SEEK_SET)
                h = hashlib.sha256()
                while True:
                    block = os.read(fd, 1024 * 1024)
                    if not block:
                        break
                    h.update(block)
                if h.hexdigest() != expected:
                    fail("opened_file_changed_during_science:" + path)
        return 0
    finally:
        for fd in reversed(descriptors):
            try:
                os.close(fd)
            except OSError:
                pass

raise SystemExit(main())
"""


class RunnerContractError(RuntimeError):
    """The frozen runner or v5 lineage envelope differs."""


def _fresh_canonical_utc(value: object, label: str) -> datetime:
    if not isinstance(value, str) or _CANONICAL_UTC.fullmatch(value) is None:
        raise RunnerContractError(f"{label} is not canonical UTC")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except ValueError as exc:
        raise RunnerContractError(f"{label} is not valid canonical UTC") from exc
    age = datetime.now(UTC) - parsed
    if not -timedelta(minutes=1) <= age <= timedelta(minutes=15):
        raise RunnerContractError(f"{label} is stale or future-dated")
    return parsed


def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _stable_source(path: Path, expected_sha256: str) -> tuple[Path, bytes]:
    if path.is_symlink():
        raise RunnerContractError("frozen v3 runner must not be a symlink")
    resolved = path.resolve(strict=True)
    lexical = Path(os.path.abspath(path))
    if os.path.normcase(str(resolved)) != os.path.normcase(str(lexical)):
        raise RunnerContractError("frozen v3 runner path traverses a symlink")
    descriptor = os.open(
        resolved,
        os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0),
    )
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise RunnerContractError("frozen v3 runner is not a regular file")
        chunks: list[bytes] = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    final = os.lstat(resolved)
    identity = (before.st_dev, before.st_ino, before.st_size)
    if (after.st_dev, after.st_ino, after.st_size) != identity or (
        final.st_dev,
        final.st_ino,
        final.st_size,
    ) != identity:
        raise RunnerContractError("frozen v3 runner changed during stable read")
    payload = b"".join(chunks)
    if len(payload) != before.st_size or hashlib.sha256(payload).hexdigest() != expected_sha256:
        raise RunnerContractError("frozen v3 runner fingerprint differs")
    return resolved, payload


def _bundle_manifest_sha256(expected_runner_sha256: str) -> str:
    manifest = json.dumps(
        [
            {
                "name": "stage1_v10k_parallel_runner_v5.py",
                "sha256": expected_runner_sha256,
            },
            {
                "name": "stage1_slepc_spectrum_slice.py",
                "sha256": EXPECTED_SOLVER_SHA256,
            },
            {
                "name": SCIENTIFIC_RUNTIME_MANIFEST_BUNDLE_NAME,
                "sha256": SCIENTIFIC_RUNTIME_MANIFEST_SHA256,
            },
        ],
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(manifest).hexdigest()


def _expected_science_environment() -> dict[str, str]:
    return {
        "HOME": "/home/zhengliang01",
        "USER": "zhengliang01",
        "LOGNAME": "zhengliang01",
        "PATH": "/usr/bin:/bin",
        "LC_ALL": "C",
        "LANG": "C",
        "DIRECT_EXECUTION_MODE": "guarded_direct_ssh",
        "PETSC_DIR": PETSC_DIR,
        "PETSC_ARCH": PETSC_ARCH,
        "SLEPC_DIR": SLEPC_DIR,
        "LD_LIBRARY_PATH": f"{SLEPC_DIR}/{PETSC_ARCH}/lib:{PETSC_DIR}/{PETSC_ARCH}/lib",
        "MPICH_CC": "/usr/bin/gcc",
        "MPICH_CXX": "/usr/bin/g++",
        "MPICH_FC": "/usr/bin/gfortran",
        "OMP_NUM_THREADS": "12",
        "MKL_NUM_THREADS": "12",
        "OPENBLAS_NUM_THREADS": "12",
        "PYTHONOPTIMIZE": "0",
        "SENSINGCOMPRESS_REPO_ROOT": str(CANONICAL_ROOT),
    }


def _validate_reviewed_runtime_manifest(
    manifest: Any,
    payload: bytes,
    node: str,
) -> dict[str, Any]:
    """Validate the complete reviewed Python/native closure without importing it."""

    expected_hosts = ["login", *(f"node{index:03d}" for index in range(1, 8))]
    required_keys = {
        "schema",
        "human_review_approved",
        "infrastructure_trust_root",
        "python",
        "standard_library_root",
        "environment",
        "python_paths",
        "modules",
        "files",
        "native_dependencies",
        "non_system_roots",
        "observed_hosts",
        "collection_sha256",
        "solver_sha256",
    }
    if (
        not isinstance(manifest, dict)
        or set(manifest) != required_keys
        or manifest.get("schema") != "stage1_scientific_runtime_reviewed_v2"
        or manifest.get("human_review_approved") is not True
        or manifest.get("infrastructure_trust_root")
        != "authenticated_hpc_os_sshd_login_shell_standard_system_tools_v1"
        or manifest.get("observed_hosts") != expected_hosts
        or node not in expected_hosts[1:]
        or manifest.get("environment") != _expected_science_environment()
        or manifest.get("standard_library_root") != str(REMOTE_ENV_ROOT / "lib/python3.10")
        or manifest.get("solver_sha256") != EXPECTED_SOLVER_SHA256
        or _SHA256.fullmatch(str(manifest.get("collection_sha256", ""))) is None
        or _canonical_bytes(manifest) + b"\n" != payload
    ):
        raise RunnerContractError("reviewed scientific runtime manifest contract differs")
    python = manifest.get("python")
    if (
        not isinstance(python, dict)
        or set(python) != {"path", "realpath", "bytes", "sha256", "version"}
        or python.get("path") != str(REMOTE_PYTHON)
        or python.get("realpath") != str(REMOTE_PYTHON)
        or python.get("sha256") != REMOTE_PYTHON_SHA256
        or python.get("version") != REMOTE_PYTHON_VERSION
        or type(python.get("bytes")) is not int
        or python["bytes"] <= 0
    ):
        raise RunnerContractError("reviewed scientific Python manifest identity differs")
    paths = manifest.get("python_paths")
    if (
        not isinstance(paths, list)
        or len(paths) != len(set(paths))
        or paths != sorted(paths)
        or any(
            not isinstance(path, str) or not path.startswith("/") or ".." in path.split("/")
            for path in paths
        )
        or str(NUMPY_SITE_PACKAGES) not in paths
        or SLEPC_PYTHON not in paths
        or str(CANONICAL_ROOT) not in paths
    ):
        raise RunnerContractError("reviewed scientific Python search path differs")
    modules = manifest.get("modules")
    if not isinstance(modules, dict) or set(modules) != {
        "numpy",
        "scipy",
        "petsc4py",
        "slepc4py",
    }:
        raise RunnerContractError("reviewed scientific module set differs")
    for name, item in modules.items():
        if (
            not isinstance(item, dict)
            or set(item) != {"origin", "version"}
            or not isinstance(item.get("origin"), str)
            or not item["origin"].startswith("/")
            or not isinstance(item.get("version"), str)
            or not item["version"]
        ):
            raise RunnerContractError(f"reviewed scientific module identity differs: {name}")
    if modules["numpy"]["version"] != EXPECTED_NUMPY_VERSION:
        raise RunnerContractError("reviewed NumPy version differs")
    roots = manifest.get("non_system_roots")
    if (
        not isinstance(roots, list)
        or roots != sorted(set(roots))
        or any(not isinstance(root, str) or not root.startswith("/") for root in roots)
        or not {str(REMOTE_ENV_ROOT), PETSC_DIR, SLEPC_DIR, SLEPC_PYTHON}.issubset(roots)
    ):
        raise RunnerContractError("reviewed non-system runtime roots differ")
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise RunnerContractError("reviewed scientific runtime file closure is empty")
    indexed: dict[str, dict[str, Any]] = {}
    all_roles: set[str] = set()
    for item in files:
        if (
            not isinstance(item, dict)
            or set(item) != {"path", "realpath", "bytes", "sha256", "roles"}
            or not isinstance(item.get("path"), str)
            or item.get("path") != item.get("realpath")
            or not item["path"].startswith("/")
            or ".." in item["path"].split("/")
            or item["path"] in indexed
            or type(item.get("bytes")) is not int
            or item["bytes"] < 0
            or _SHA256.fullmatch(str(item.get("sha256", ""))) is None
            or not isinstance(item.get("roles"), list)
            or not item["roles"]
            or item["roles"] != sorted(set(item["roles"]))
            or any(not isinstance(role, str) or not role for role in item["roles"])
        ):
            raise RunnerContractError("reviewed scientific runtime file identity differs")
        indexed[item["path"]] = item
        all_roles.update(item["roles"])
    required_roles = {
        "numpy_distribution",
        "scipy_distribution",
        "petsc4py_distribution",
        "slepc4py_distribution",
        "petsc_native",
        "slepc_native",
        "mpi_native",
        "blas_lapack_native",
        "project_science_source",
        "python_standard_library",
    }
    if not required_roles.issubset(all_roles):
        raise RunnerContractError("reviewed scientific runtime role closure is incomplete")
    for name, item in modules.items():
        if item["origin"] not in indexed:
            raise RunnerContractError(f"reviewed module origin is absent from closure: {name}")
    native = manifest.get("native_dependencies")
    if not isinstance(native, dict) or set(native) != {"petsc", "slepc", "mpi", "blas_lapack"}:
        raise RunnerContractError("reviewed native dependency schema differs")
    role_for_group = {
        "petsc": "petsc_native",
        "slepc": "slepc_native",
        "mpi": "mpi_native",
        "blas_lapack": "blas_lapack_native",
    }
    for group, members in native.items():
        if (
            not isinstance(members, list)
            or not members
            or members != sorted(set(members))
            or any(
                path not in indexed or role_for_group[group] not in indexed[path]["roles"]
                for path in members
            )
        ):
            raise RunnerContractError(f"reviewed native dependency closure differs: {group}")
    required_files = {
        str(PETSC_VERSION_HEADER): EXPECTED_PETSC_VERSION_HEADER_SHA256,
        str(SLEPC_VERSION_HEADER): EXPECTED_SLEPC_VERSION_HEADER_SHA256,
        str(SLEPC4PY_INIT): EXPECTED_SLEPC4PY_INIT_SHA256,
        str(NUMPY_PACKAGE_ROOT / "__init__.py"): EXPECTED_NUMPY_INIT_SHA256,
        str(NUMPY_DIST_INFO / "METADATA"): EXPECTED_NUMPY_METADATA_SHA256,
        str(NUMPY_DIST_INFO / "RECORD"): EXPECTED_NUMPY_RECORD_SHA256,
    }
    for path, expected in required_files.items():
        if _SHA256.fullmatch(expected) is None or indexed.get(path, {}).get("sha256") != expected:
            raise RunnerContractError(f"reviewed runtime component pin differs: {path}")
    return manifest


def _load_bundled_runtime_manifest(
    remaining: list[str], node: str
) -> tuple[dict[str, Any], bytes, Path]:
    if _SHA256.fullmatch(SCIENTIFIC_RUNTIME_MANIFEST_SHA256) is None:
        raise RunnerContractError("scientific runtime manifest fingerprint is not pinned")
    runner_sha256 = _argument(remaining, "--expected-runner-sha256")
    bundle_dir = (
        CANONICAL_ROOT / ".direct_uploads/stage1_v10k" / _bundle_manifest_sha256(runner_sha256)
    )
    path = bundle_dir / SCIENTIFIC_RUNTIME_MANIFEST_BUNDLE_NAME
    _resolved, payload = _stable_source(path, SCIENTIFIC_RUNTIME_MANIFEST_SHA256)
    try:
        manifest = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RunnerContractError("reviewed scientific runtime manifest is invalid JSON") from None
    return _validate_reviewed_runtime_manifest(manifest, payload, node), payload, path


def _sealed_science_argv(
    *,
    original_command: list[str],
    manifest: dict[str, Any],
    manifest_payload: bytes,
    manifest_path: Path,
    node: str,
) -> tuple[list[str], tuple[str, ...], tuple[str, ...]]:
    """Translate exactly one frozen-v3 spawn into the reviewed v5 science chain."""

    if (
        not isinstance(original_command, list)
        or len(original_command) < 25
        or original_command[:6] != ["nice", "-n", "5", "taskset", "-c", original_command[5]]
        or original_command[6:10] != ["/usr/bin/time", "-v", "-o", original_command[9]]
        or original_command[10] != str(REMOTE_PYTHON)
        or original_command[11] != "-u"
        or original_command[12]
        != str(Path(__file__).resolve().with_name("stage1_slepc_spectrum_slice.py"))
        or "--force" in original_command
    ):
        raise RunnerContractError("frozen v3 solver spawn shape differs")
    cpu_text = original_command[5]
    time_path = original_command[9]
    solver_path = original_command[12]
    solver_arguments = original_command[13:]
    files = sorted(manifest["files"], key=lambda item: item["path"])
    closure: list[tuple[str, str]] = [
        (str(manifest_path), SCIENTIFIC_RUNTIME_MANIFEST_SHA256),
        *((item["path"], item["sha256"]) for item in files),
        (solver_path, EXPECTED_SOLVER_SHA256),
    ]
    if len({path for path, _digest in closure}) != len(closure):
        raise RunnerContractError("sealed science file closure contains duplicate paths")
    python_argv = (
        str(REMOTE_PYTHON),
        "-I",
        "-B",
        "-S",
        "-u",
        "-c",
        _SEALED_RUNTIME_DRIVER,
        "solve",
        str(manifest_path),
        SCIENTIFIC_RUNTIME_MANIFEST_SHA256,
        node,
        solver_path,
        EXPECTED_SOLVER_SHA256,
        *solver_arguments,
    )
    verifier_arguments: list[str] = [str(len(closure))]
    for path, digest in closure:
        verifier_arguments.extend((path, digest))
    verifier_arguments.extend((str(REMOTE_PYTHON), REMOTE_PYTHON_SHA256, *python_argv[1:]))
    environment = manifest["environment"]
    time_wrapper = (
        TIME_PATH,
        "-v",
        "-o",
        time_path,
        ENV_PATH,
        "-i",
        *(f"{key}={value}" for key, value in sorted(environment.items())),
        BASH_PATH,
        "--noprofile",
        "--norc",
        "-c",
        _SEALED_RUNTIME_FILE_VERIFIER,
        "stage1-v5-sealed-science",
        *verifier_arguments,
    )
    command = [NICE_PATH, "-n", "5", TASKSET_PATH, "-c", cpu_text, *time_wrapper]
    if len(shlex.join(command).encode("utf-8")) > 1_500_000:
        raise RunnerContractError("sealed science argv exceeds the reviewed ARG_MAX budget")
    return command, time_wrapper, python_argv


class _SealedSubprocessProxy:
    """Delegate all subprocess operations except the sole scientific Popen."""

    def __init__(
        self,
        base: Any,
        manifest: dict[str, Any],
        manifest_payload: bytes,
        manifest_path: Path,
        node: str,
    ) -> None:
        self._base = base
        self._manifest = manifest
        self._manifest_payload = manifest_payload
        self._manifest_path = manifest_path
        self._node = node
        self.original_solver_argv: tuple[str, ...] | None = None
        self.time_wrapper_argv: tuple[str, ...] | None = None
        self.python_solver_argv: tuple[str, ...] | None = None
        self.command: list[str] | None = None
        self.popen_count = 0

    def __getattr__(self, name: str) -> Any:
        return getattr(self._base, name)

    def preview(self, command: list[str]) -> list[str]:
        sealed, wrapper, solver = _sealed_science_argv(
            original_command=command,
            manifest=self._manifest,
            manifest_payload=self._manifest_payload,
            manifest_path=self._manifest_path,
            node=self._node,
        )
        self.original_solver_argv = tuple(command[10:])
        self.time_wrapper_argv = wrapper
        self.python_solver_argv = solver
        self.command = sealed
        return list(sealed)

    def Popen(self, command: list[str], *args: Any, **kwargs: Any) -> Any:  # noqa: N802
        if self.popen_count != 0:
            raise RunnerContractError("frozen v3 attempted more than one scientific spawn")
        if args:
            raise RunnerContractError("frozen v3 supplied positional Popen options")
        if (
            kwargs.get("cwd") != CANONICAL_ROOT
            or kwargs.get("start_new_session") is not True
            or kwargs.get("stdin") is not self._base.DEVNULL
            or kwargs.get("stdout") is None
            or kwargs.get("stderr") is None
            or not isinstance(kwargs.get("pass_fds"), tuple)
            or len(kwargs["pass_fds"]) != 13
            or len(set(kwargs["pass_fds"])) != 13
            or any(type(fd) is not int or fd < 0 for fd in kwargs["pass_fds"])
        ):
            raise RunnerContractError("frozen v3 Popen/FD contract differs")
        sealed = self.preview(command)
        command[:] = sealed
        clean_wrapper_environment = {
            key: self._manifest["environment"][key]
            for key in (
                "HOME",
                "USER",
                "LOGNAME",
                "PATH",
                "LC_ALL",
                "LANG",
                "DIRECT_EXECUTION_MODE",
            )
        }
        kwargs["env"] = clean_wrapper_environment
        self.popen_count += 1
        return self._base.Popen(command, **kwargs)


def _load_lineage(encoded: str, expected_sha256: str) -> dict[str, Any]:
    try:
        raw = base64.b64decode(encoded, validate=True)
        value = json.loads(raw)
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RunnerContractError("v5 lineage envelope is invalid") from exc
    if not isinstance(value, dict) or _canonical_bytes(value) != raw:
        raise RunnerContractError("v5 lineage envelope is not canonical JSON")
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise RunnerContractError("v5 lineage envelope fingerprint differs")
    required = {
        "supersedes",
        "recovery_of_prefix",
        "recovery_of_run_id",
        "recovery_of_transition_id",
        "recovery_disposition",
        "recovery_depth",
        "recovery_amendment_sha256",
        "reconciliation_ledger_sha256",
        "dispatcher_control_protocol",
        "maximum_concurrent_executions",
    }
    if set(value) != required or value["dispatcher_control_protocol"] != CONTROL_PROTOCOL:
        raise RunnerContractError("v5 lineage envelope schema or protocol differs")
    return value


def _argument(arguments: list[str], name: str) -> str:
    if arguments.count(name) != 1:
        raise RunnerContractError(f"runner argument {name} must occur exactly once")
    index = arguments.index(name)
    if index + 1 >= len(arguments):
        raise RunnerContractError(f"runner argument {name} lacks a value")
    return arguments[index + 1]


def _canonical_positive_int(value: str, label: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]*", value):
        raise RunnerContractError(f"{label} is not a canonical positive integer")
    return int(value)


def _validate_v3_control_semantics(args: argparse.Namespace, lineage: dict[str, Any]) -> None:
    """Preserve every v3 token/claim check replaced by the sealed validator."""

    if args.execution_protocol != EXECUTION_PROTOCOL or args.batch_id != BATCH_ID:
        raise RunnerContractError("v3 execution protocol or batch identity differs")
    if not _RUN_TOKEN.fullmatch(args.run_id):
        raise RunnerContractError("v3 run ID is invalid")
    if not _NODE.fullmatch(args.expected_node):
        raise RunnerContractError("v3 node token is invalid")
    if not _SHA256.fullmatch(args.transition_id):
        raise RunnerContractError("transition ID must be 64 lowercase hexadecimal digits")
    if not _SHA256.fullmatch(args.transition_evidence_sha256):
        raise RunnerContractError("transition evidence SHA256 is invalid")
    if not _SHA256.fullmatch(args.transition_claim_payload_sha256):
        raise RunnerContractError("transition claim payload SHA256 is invalid")
    if not _SHA256.fullmatch(args.expected_runner_sha256):
        raise RunnerContractError("expected runner SHA256 is invalid")
    if args.transition_generation <= 0:
        raise RunnerContractError("transition generation must be positive")
    if args.max_concurrent_executions not in {3, 6}:
        raise RunnerContractError("maximum concurrent executions must be 3 or 6")
    lineage_capacity = lineage.get("maximum_concurrent_executions")
    if type(lineage_capacity) is not int or lineage_capacity != args.max_concurrent_executions:
        raise RunnerContractError("v5 lineage capacity differs from runner arguments")
    match = _PREFIX.fullmatch(args.prefix)
    if match is None:
        raise RunnerContractError("prefix must follow the exact v3 canonical grammar")
    if (
        not math.isfinite(args.lower)
        or not math.isfinite(args.upper)
        or not args.lower < args.upper
    ):
        raise RunnerContractError("runner interval is not finite and increasing")
    encoded_lower = f"{round(args.lower * 10_000_000):08d}"
    encoded_upper = f"{round(args.upper * 10_000_000):08d}"
    if (match.group(1), match.group(2)) != (encoded_lower, encoded_upper):
        raise RunnerContractError("prefix and interval differ")


def _preopen_control_arguments(remaining: list[str], lineage: dict[str, Any]) -> argparse.Namespace:
    """Parse and validate path-bearing control tokens before any anchored open."""

    try:
        generation_text = _argument(remaining, "--transition-generation")
        capacity_text = _argument(remaining, "--max-concurrent-executions")
        args = argparse.Namespace(
            execution_protocol=_argument(remaining, "--execution-protocol"),
            run_id=_argument(remaining, "--run-id"),
            prefix=_argument(remaining, "--prefix"),
            lower=float(_argument(remaining, "--lower")),
            upper=float(_argument(remaining, "--upper")),
            expected_node=_argument(remaining, "--expected-node"),
            expected_runner_sha256=_argument(remaining, "--expected-runner-sha256"),
            batch_id=_argument(remaining, "--batch-id"),
            transition_id=_argument(remaining, "--transition-id"),
            transition_evidence_sha256=_argument(remaining, "--transition-evidence-sha256"),
            transition_generation=_canonical_positive_int(generation_text, "transition generation"),
            transition_claim_payload_sha256=_argument(
                remaining, "--transition-claim-payload-sha256"
            ),
            launch_intent_sha256=_argument(remaining, "--launch-intent-sha256"),
            max_concurrent_executions=_canonical_positive_int(
                capacity_text, "maximum concurrent executions"
            ),
        )
    except ValueError:
        raise RunnerContractError("runner control number is invalid") from None
    _validate_v3_control_semantics(args, lineage)
    if _SHA256.fullmatch(args.launch_intent_sha256) is None:
        raise RunnerContractError("launch intent SHA256 is invalid")
    return args


def _reject_numpy_pollution() -> None:
    if any(name == "numpy" or name.startswith("numpy.") for name in sys.modules):
        raise RunnerContractError("NumPy was preloaded before runtime verification")


def _read_descriptor(descriptor: int) -> bytes:
    position = os.lseek(descriptor, 0, os.SEEK_CUR)
    try:
        os.lseek(descriptor, 0, os.SEEK_SET)
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.lseek(descriptor, position, os.SEEK_SET)


@dataclass(frozen=True)
class _SealedNumpyMember:
    relative: Path
    canonical: Path
    descriptor: int
    identity: tuple[int, int, int, int]
    payload: bytes
    module_name: str | None
    is_package: bool
    is_extension: bool


class _SealedPythonLoader:
    def __init__(self, member: _SealedNumpyMember) -> None:
        self.member = member

    def create_module(self, _spec: ModuleSpec) -> None:
        return None

    def exec_module(self, module: ModuleType) -> None:
        member = self.member
        observed = os.fstat(member.descriptor)
        if (
            observed.st_dev,
            observed.st_ino,
            observed.st_mode,
            observed.st_size,
        ) != member.identity:
            raise ImportError("sealed NumPy source descriptor identity changed")
        if (
            hashlib.sha256(member.payload).hexdigest()
            != hashlib.sha256(_read_descriptor(member.descriptor)).hexdigest()
        ):
            raise ImportError("sealed NumPy source descriptor bytes changed")
        module.__file__ = str(member.canonical)
        module.__loader__ = self
        exec(
            compile(member.payload, str(member.canonical), "exec", dont_inherit=True),
            module.__dict__,
        )


class _SealedNumpyClosure:
    def __init__(
        self,
        *,
        site_descriptor: int,
        directory_descriptors: list[int],
        members: dict[Path, _SealedNumpyMember],
    ) -> None:
        self.site_descriptor = site_descriptor
        self.directory_descriptors = directory_descriptors
        self.members = members
        self.modules = {
            member.module_name: member
            for member in members.values()
            if member.module_name is not None
        }
        self.closed = False

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        for member in reversed(list(self.members.values())):
            os.close(member.descriptor)
        for descriptor in reversed(self.directory_descriptors):
            os.close(descriptor)
        os.close(self.site_descriptor)

    def find_spec(self, fullname: str, _path: Any = None, _target: Any = None) -> ModuleSpec:
        if self.closed:
            raise ImportError("sealed NumPy closure is closed")
        member = self.modules.get(fullname)
        if member is None:
            raise ImportError(f"NumPy module is absent from the sealed closure: {fullname}")
        if member.is_extension:
            fd_path = f"/proc/self/fd/{member.descriptor}"
            observed = os.fstat(member.descriptor)
            if (
                observed.st_dev,
                observed.st_ino,
                observed.st_mode,
                observed.st_size,
            ) != member.identity:
                raise ImportError("sealed NumPy extension descriptor identity changed")
            if (
                hashlib.sha256(_read_descriptor(member.descriptor)).digest()
                != hashlib.sha256(member.payload).digest()
            ):
                raise ImportError("sealed NumPy extension descriptor bytes changed")
            loader: Any = ExtensionFileLoader(fullname, fd_path)
            return ModuleSpec(fullname, loader, origin=fd_path, is_package=False)
        loader = _SealedPythonLoader(member)
        specification = ModuleSpec(
            fullname,
            loader,
            origin=str(member.canonical),
            is_package=member.is_package,
        )
        if member.is_package:
            specification.submodule_search_locations = [str(member.canonical.parent)]
        return specification

    def validate_loaded(self, name: str, module: Any) -> None:
        member = self.modules.get(name)
        if member is None:
            raise RunnerContractError(f"loaded NumPy module is outside sealed closure: {name}")
        specification = getattr(module, "__spec__", None)
        loader = getattr(module, "__loader__", None)
        if specification is None or getattr(specification, "loader", None) is not loader:
            raise RunnerContractError(f"NumPy module loader identity differs: {name}")
        if member.is_extension:
            if not isinstance(loader, ExtensionFileLoader):
                raise RunnerContractError(f"NumPy extension loader differs: {name}")
            if getattr(specification, "origin", None) != f"/proc/self/fd/{member.descriptor}":
                raise RunnerContractError(f"NumPy extension FD origin differs: {name}")
        elif not isinstance(loader, _SealedPythonLoader) or loader.member is not member:
            raise RunnerContractError(f"NumPy sealed source loader differs: {name}")


def _verify_numpy_origin_closure(numpy_module: ModuleType, closure: _SealedNumpyClosure) -> None:
    expected_root = NUMPY_PACKAGE_ROOT.resolve(strict=True)
    expected_init = (expected_root / "__init__.py").resolve(strict=True)
    if (
        getattr(numpy_module, "__version__", None) != EXPECTED_NUMPY_VERSION
        or getattr(numpy_module, "__file__", None) != str(expected_init)
        or list(getattr(numpy_module, "__path__", ()) or ()) != [str(expected_root)]
    ):
        raise RunnerContractError("NumPy package root or import identity differs")
    observed = {
        name: value
        for name, value in sys.modules.items()
        if name == "numpy" or name.startswith("numpy.")
    }
    if observed.get("numpy") is not numpy_module:
        raise RunnerContractError("NumPy root module cache identity differs")
    for name, value in observed.items():
        closure.validate_loaded(name, value)


def _record_digest(text: str) -> str:
    if not text.startswith("sha256="):
        raise RunnerContractError("NumPy RECORD member lacks sha256")
    encoded = text.removeprefix("sha256=")
    try:
        return base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).hex()
    except ValueError:
        raise RunnerContractError("NumPy RECORD member digest is invalid") from None


def _anchored_directory(path: Path) -> int:
    if os.name != "posix" or not path.is_absolute() or ".." in path.parts:
        raise RunnerContractError("NumPy directory cannot be anchored")
    flags = os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open("/", flags)
    try:
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=descriptor)
            status = os.fstat(child)
            if not stat.S_ISDIR(status.st_mode):
                os.close(child)
                raise RunnerContractError("NumPy directory component is not a directory")
            os.close(descriptor)
            descriptor = child
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def _numpy_module_identity(relative: Path) -> tuple[str | None, bool, bool]:
    if relative.parts[:1] != ("numpy",):
        return None, False, False
    suffix = relative.suffix
    if relative.name == "__init__.py":
        return ".".join(relative.parent.parts), True, False
    if suffix == ".py":
        return ".".join((*relative.parent.parts, relative.stem)), False, False
    for extension_suffix in sorted(EXTENSION_SUFFIXES, key=len, reverse=True):
        if relative.name.endswith(extension_suffix):
            stem = relative.name[: -len(extension_suffix)]
            return ".".join((*relative.parent.parts, stem)), False, True
    return None, False, False


def _verify_numpy_distribution_closure() -> _SealedNumpyClosure:
    for label, expected in (
        ("NumPy __init__", EXPECTED_NUMPY_INIT_SHA256),
        ("NumPy METADATA", EXPECTED_NUMPY_METADATA_SHA256),
        ("NumPy RECORD", EXPECTED_NUMPY_RECORD_SHA256),
    ):
        if _SHA256.fullmatch(expected) is None:
            raise RunnerContractError(f"reviewed {label} fingerprint is not pinned")
    site_descriptor = _anchored_directory(NUMPY_SITE_PACKAGES)
    directories: list[int] = []
    members: dict[Path, _SealedNumpyMember] = {}

    def open_directory(parent: int, name: str) -> int:
        descriptor = os.open(
            name,
            os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0),
            dir_fd=parent,
        )
        if not stat.S_ISDIR(os.fstat(descriptor).st_mode):
            os.close(descriptor)
            raise RunnerContractError("NumPy closure member directory differs")
        directories.append(descriptor)
        return descriptor

    def seal_member(descriptor: int, relative: Path) -> _SealedNumpyMember:
        status = os.fstat(descriptor)
        if not stat.S_ISREG(status.st_mode):
            os.close(descriptor)
            raise RunnerContractError(f"NumPy member is not regular: {relative}")
        payload = _read_descriptor(descriptor)
        identity = (status.st_dev, status.st_ino, status.st_mode, status.st_size)
        observed = os.fstat(descriptor)
        if (
            identity != (observed.st_dev, observed.st_ino, observed.st_mode, observed.st_size)
            or len(payload) != status.st_size
        ):
            os.close(descriptor)
            raise RunnerContractError(f"NumPy member changed while opened: {relative}")
        module_name, is_package, is_extension = _numpy_module_identity(relative)
        member = _SealedNumpyMember(
            relative=relative,
            canonical=NUMPY_SITE_PACKAGES / relative,
            descriptor=descriptor,
            identity=identity,
            payload=payload,
            module_name=module_name,
            is_package=is_package,
            is_extension=is_extension,
        )
        if relative in members:
            os.close(descriptor)
            raise RunnerContractError(f"duplicate NumPy member: {relative}")
        members[relative] = member
        return member

    def open_member(parent: int, name: str, relative: Path) -> _SealedNumpyMember:
        descriptor = os.open(
            name,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0),
            dir_fd=parent,
        )
        return seal_member(descriptor, relative)

    try:
        try:
            competing = os.open(
                "numpy.py",
                os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0),
                dir_fd=site_descriptor,
            )
        except FileNotFoundError:
            pass
        else:
            os.close(competing)
            raise RunnerContractError("competing top-level numpy.py exists")
        dist_descriptor = open_directory(site_descriptor, NUMPY_DIST_INFO.name)
        metadata = open_member(
            dist_descriptor,
            "METADATA",
            Path(NUMPY_DIST_INFO.name) / "METADATA",
        )
        record = open_member(
            dist_descriptor,
            "RECORD",
            Path(NUMPY_DIST_INFO.name) / "RECORD",
        )
        if hashlib.sha256(metadata.payload).hexdigest() != EXPECTED_NUMPY_METADATA_SHA256:
            raise RunnerContractError("reviewed NumPy METADATA identity differs")
        if hashlib.sha256(record.payload).hexdigest() != EXPECTED_NUMPY_RECORD_SHA256:
            raise RunnerContractError("reviewed NumPy RECORD identity differs")
        record_payload = record.payload
    except BaseException:
        for member in reversed(list(members.values())):
            os.close(member.descriptor)
        for descriptor in reversed(directories):
            os.close(descriptor)
        os.close(site_descriptor)
        raise
    try:
        rows = list(csv.reader(io.StringIO(record_payload.decode("utf-8"))))
    except (UnicodeDecodeError, csv.Error):
        raise RunnerContractError("NumPy RECORD is unreadable") from None
    reviewed: dict[Path, tuple[str, int]] = {}
    distribution_name = NUMPY_DIST_INFO.name
    for row in rows:
        if len(row) != 3:
            raise RunnerContractError("NumPy RECORD row schema differs")
        relative = Path(row[0])
        if relative.is_absolute() or ".." in relative.parts:
            raise RunnerContractError("NumPy RECORD path escapes site-packages")
        relevant = relative.parts[:1] in {("numpy",), ("numpy.libs",)} or (
            relative.parts[:1] == (distribution_name,) and relative.name in {"METADATA", "RECORD"}
        )
        if not relevant:
            continue
        if relative.name == "RECORD":
            continue
        try:
            size = int(row[2])
        except ValueError:
            raise RunnerContractError("NumPy RECORD size is invalid") from None
        if size < 0 or relative in reviewed:
            raise RunnerContractError("NumPy RECORD member identity is ambiguous")
        reviewed[relative] = (_record_digest(row[1]), size)
    observed: set[Path] = set()

    def walk(descriptor: int, relative_directory: Path) -> None:
        for name in sorted(os.listdir(descriptor)):
            if name in {"", ".", "..", "__pycache__"} or "/" in name:
                raise RunnerContractError("NumPy closure contains an unsafe member name")
            relative = relative_directory / name
            try:
                child = os.open(
                    name,
                    os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0),
                    dir_fd=descriptor,
                )
            except OSError as exc:
                raise RunnerContractError(
                    f"NumPy closure member cannot be opened without following links: {relative}"
                ) from exc
            status = os.fstat(child)
            if stat.S_ISDIR(status.st_mode):
                directories.append(child)
                walk(child, relative)
                continue
            if not stat.S_ISREG(status.st_mode) or name.endswith((".pyc", ".pyo")):
                os.close(child)
                raise RunnerContractError(f"NumPy closure member type differs: {relative}")
            identity = reviewed.get(relative)
            if identity is None:
                os.close(child)
                raise RunnerContractError(f"unreviewed NumPy member exists: {relative}")
            member = seal_member(child, relative)
            if (
                len(member.payload) != identity[1]
                or hashlib.sha256(member.payload).hexdigest() != identity[0]
            ):
                raise RunnerContractError(f"NumPy member identity differs: {relative}")
            observed.add(relative)

    try:
        numpy_descriptor = open_directory(site_descriptor, "numpy")
        walk(numpy_descriptor, Path("numpy"))
        numpy_libs_descriptor = open_directory(site_descriptor, "numpy.libs")
        walk(numpy_libs_descriptor, Path("numpy.libs"))
    except BaseException:
        for member in reversed(list(members.values())):
            os.close(member.descriptor)
        for descriptor in reversed(directories):
            os.close(descriptor)
        os.close(site_descriptor)
        raise
    required = {
        relative for relative in reviewed if relative.parts[:1] in {("numpy",), ("numpy.libs",)}
    }
    if observed != required:
        for member in reversed(list(members.values())):
            os.close(member.descriptor)
        for descriptor in reversed(directories):
            os.close(descriptor)
        os.close(site_descriptor)
        raise RunnerContractError("NumPy distribution closure is incomplete")
    init = members.get(Path("numpy/__init__.py"))
    if init is None or hashlib.sha256(init.payload).hexdigest() != EXPECTED_NUMPY_INIT_SHA256:
        for member in reversed(list(members.values())):
            os.close(member.descriptor)
        for descriptor in reversed(directories):
            os.close(descriptor)
        os.close(site_descriptor)
        raise RunnerContractError("reviewed NumPy __init__ identity differs")
    module_names = [
        member.module_name for member in members.values() if member.module_name is not None
    ]
    if len(module_names) != len(set(module_names)):
        for member in reversed(list(members.values())):
            os.close(member.descriptor)
        for descriptor in reversed(directories):
            os.close(descriptor)
        os.close(site_descriptor)
        raise RunnerContractError("NumPy import member identity is ambiguous")
    return _SealedNumpyClosure(
        site_descriptor=site_descriptor,
        directory_descriptors=directories,
        members=members,
    )


class _ScientificImportGuard:
    """Reject third-party top-level imports outside the reviewed NumPy roots."""

    def __init__(self, closure: _SealedNumpyClosure) -> None:
        self.closure = closure

    def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> ModuleSpec | None:
        top_level = fullname.split(".", 1)[0]
        if top_level == "numpy":
            return self.closure.find_spec(fullname, path, target)
        if path is None and top_level not in sys.stdlib_module_names:
            raise ImportError(f"unreviewed scientific top-level import: {fullname}")
        return None


def _verify_scientific_runtime_preexec() -> tuple[int, _ScientificImportGuard, _SealedNumpyClosure]:
    executable = Path(sys.executable)
    if (
        executable != REMOTE_PYTHON
        or executable.is_symlink()
        or executable.resolve(strict=True) != REMOTE_PYTHON
    ):
        raise RunnerContractError("scientific Python executable identity differs")
    if not (
        sys.flags.isolated == 1
        and sys.flags.no_site == 1
        and sys.flags.no_user_site == 1
        and sys.dont_write_bytecode
    ):
        raise RunnerContractError("scientific Python requires -I -B -S")
    if "sitecustomize" in sys.modules or "usercustomize" in sys.modules:
        raise RunnerContractError("scientific Python customization was preloaded")
    if (
        _SHA256.fullmatch(SCIENTIFIC_RUNTIME_MANIFEST_SHA256) is None
        or not re.fullmatch(r"3[.][0-9]+[.][0-9]+", REMOTE_PYTHON_VERSION)
        or ".".join(map(str, sys.version_info[:3])) != REMOTE_PYTHON_VERSION
    ):
        raise RunnerContractError("scientific runtime manifest or Python version differs")
    expected_environment = {
        "HOME": "/home/zhengliang01",
        "USER": "zhengliang01",
        "LOGNAME": "zhengliang01",
        "PATH": "/usr/bin:/bin",
        "LC_ALL": "C",
        "LANG": "C",
        "DIRECT_EXECUTION_MODE": "guarded_direct_ssh",
    }
    if dict(os.environ) != expected_environment:
        raise RunnerContractError("scientific Python environment is not the minimal closure")
    allowed_meta = {
        ("_frozen_importlib", "BuiltinImporter"),
        ("_frozen_importlib", "FrozenImporter"),
        ("_frozen_importlib_external", "PathFinder"),
    }
    if {
        (getattr(item, "__module__", ""), getattr(item, "__name__", "")) for item in sys.meta_path
    } != allowed_meta:
        raise RunnerContractError("scientific Python import hooks differ")
    runtime_root = Path(os.path.abspath(REMOTE_ENV_ROOT))
    for entry in sys.path:
        if not entry:
            raise RunnerContractError("scientific Python path contains current directory")
        lexical = Path(os.path.abspath(entry))
        canonical_root = Path(os.path.abspath(CANONICAL_ROOT))
        if canonical_root == lexical or canonical_root in lexical.parents:
            raise RunnerContractError("scientific Python path contains the bundle/repository")
        if "site-packages" in lexical.parts:
            raise RunnerContractError("scientific Python loaded site-packages before verification")
        if lexical != runtime_root and runtime_root not in lexical.parents:
            raise RunnerContractError("scientific Python path escapes the fixed runtime")
        for candidate in (lexical / "numpy.py", lexical / "numpy/__init__.py"):
            try:
                candidate_status = os.lstat(candidate)
            except FileNotFoundError:
                continue
            except OSError as exc:
                raise RunnerContractError(
                    "scientific Python search path cannot be closed over NumPy"
                ) from exc
            if stat.S_ISREG(candidate_status.st_mode) or stat.S_ISLNK(candidate_status.st_mode):
                raise RunnerContractError(
                    "competing NumPy search candidate precedes the reviewed package"
                )
    if _SHA256.fullmatch(REMOTE_PYTHON_SHA256) is None:
        raise RunnerContractError("scientific Python executable fingerprint is not pinned")
    descriptor = os.open(executable, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise RunnerContractError("scientific Python executable is not regular")
        digest = hashlib.sha256()
        size = 0
        while chunk := os.read(descriptor, 1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
        after = os.fstat(descriptor)
        final = os.lstat(executable)
        identity = (before.st_dev, before.st_ino, before.st_size)
        if (
            (after.st_dev, after.st_ino, after.st_size) != identity
            or (final.st_dev, final.st_ino, final.st_size) != identity
            or size != before.st_size
            or digest.hexdigest() != REMOTE_PYTHON_SHA256
        ):
            raise RunnerContractError("scientific Python executable fingerprint differs")
        os.lseek(descriptor, 0, os.SEEK_SET)
        for path, expected, label in (
            (
                PETSC_VERSION_HEADER,
                EXPECTED_PETSC_VERSION_HEADER_SHA256,
                "PETSc version header",
            ),
            (
                SLEPC_VERSION_HEADER,
                EXPECTED_SLEPC_VERSION_HEADER_SHA256,
                "SLEPc version header",
            ),
            (SLEPC4PY_INIT, EXPECTED_SLEPC4PY_INIT_SHA256, "slepc4py init"),
        ):
            if _SHA256.fullmatch(expected) is None:
                raise RunnerContractError(f"{label} identity is not pinned")
            try:
                _stable_source(path, expected)
            except (OSError, RunnerContractError) as exc:
                raise RunnerContractError(f"{label} identity differs") from exc
        closure = _verify_numpy_distribution_closure()
    except BaseException:
        os.close(descriptor)
        raise
    guard = _ScientificImportGuard(closure)
    sys.meta_path.insert(0, guard)
    return descriptor, guard, closure


def _open_anchored_json(
    path: Path, expected: Path, label: str
) -> tuple[int, bytes, dict[str, Any]]:
    """Open one canonical Linux path through dirfds and retain its final FD."""

    try:
        expected.relative_to(CANONICAL_ROOT)
    except ValueError:
        raise RunnerContractError(f"{label} escapes the canonical root") from None
    if (
        os.name != "posix"
        or path != expected
        or not path.is_absolute()
        or ".." in path.parts
        or ".." in expected.parts
    ):
        raise RunnerContractError(f"{label} path differs from its canonical identity")
    flags_dir = os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open("/", flags_dir)
    try:
        for part in expected.parts[1:-1]:
            next_descriptor = os.open(part, flags_dir, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = next_descriptor
        file_descriptor = os.open(
            expected.name,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0),
            dir_fd=descriptor,
        )
    except OSError as exc:
        raise RunnerContractError(f"{label} cannot be opened through canonical dirfds") from exc
    finally:
        os.close(descriptor)
    try:
        before = os.fstat(file_descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise RunnerContractError(f"{label} is not a regular file")
        chunks: list[bytes] = []
        while chunk := os.read(file_descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(file_descriptor)
        payload = b"".join(chunks)
        if (after.st_dev, after.st_ino, after.st_size) != (
            before.st_dev,
            before.st_ino,
            before.st_size,
        ) or len(payload) != before.st_size:
            raise RunnerContractError(f"{label} changed during anchored read")
        value = json.loads(payload)
        if not isinstance(value, dict):
            raise RunnerContractError(f"{label} is not a JSON object")
        os.lseek(file_descriptor, 0, os.SEEK_SET)
        return file_descriptor, payload, value
    except BaseException:
        os.close(file_descriptor)
        raise


def _expected_launch_intent_identity(
    remaining: list[str],
    lineage: dict[str, Any],
) -> dict[str, Any]:
    args = _preopen_control_arguments(remaining, lineage)
    cpu_text = _argument(remaining, "--cpu-set")
    try:
        cpus = tuple(int(value) for value in cpu_text.split(","))
    except ValueError:
        raise RunnerContractError("runner CPU set is invalid") from None
    if (
        len(cpus) != 12
        or len(set(cpus)) != 12
        or any(value < 0 for value in cpus)
        or cpu_text != ",".join(str(value) for value in cpus)
    ):
        raise RunnerContractError("runner CPU set is not canonical")
    manifest_sha256 = _bundle_manifest_sha256(args.expected_runner_sha256)
    bundle_dir = CANONICAL_ROOT / ".direct_uploads/stage1_v10k" / manifest_sha256
    runner_path = bundle_dir / "stage1_v10k_parallel_runner_v5.py"
    lineage_payload = _canonical_bytes(lineage)
    template_remaining = list(remaining)
    intent_index = template_remaining.index("--launch-intent-sha256")
    template_remaining[intent_index + 1] = LAUNCH_INTENT_SHA256_PLACEHOLDER
    full_arguments = [
        "/usr/bin/env",
        "-i",
        "HOME=/home/zhengliang01",
        "USER=zhengliang01",
        "LOGNAME=zhengliang01",
        "PATH=/usr/bin:/bin",
        "LC_ALL=C",
        "LANG=C",
        "DIRECT_EXECUTION_MODE=guarded_direct_ssh",
        BASH_PATH,
        "--noprofile",
        "--norc",
        "-c",
        _INFRASTRUCTURE_VERIFIED_EXEC_WRAPPER,
        "stage1-v5-infrastructure-verified-exec",
        str(REMOTE_PYTHON),
        REMOTE_PYTHON_SHA256,
        "-I",
        "-B",
        "-S",
        "-u",
        str(runner_path),
        *template_remaining,
        "--v5-lineage-base64",
        base64.b64encode(lineage_payload).decode("ascii"),
        "--v5-lineage-sha256",
        hashlib.sha256(lineage_payload).hexdigest(),
    ]
    dispatch_dir = CANONICAL_ROOT / ".direct_dispatches/stage1_v10k" / args.run_id
    stdout_path = dispatch_dir / "supervisor.stdout.log"
    stderr_path = dispatch_dir / "supervisor.stderr.log"
    science = shlex.join(full_arguments)
    script = "\n".join(
        (
            "set -Eeuo pipefail",
            "umask 027",
            "test " + shlex.quote(args.expected_node) + ' = "$(hostname -s)"',
            "cd " + shlex.quote(str(CANONICAL_ROOT)),
            "mkdir -p -- " + shlex.quote(str(dispatch_dir.parent)),
            "mkdir -- " + shlex.quote(str(dispatch_dir)),
            "set -o noclobber",
            (
                "nohup setsid taskset -c "
                + shlex.quote(cpu_text)
                + " env DIRECT_EXECUTION_MODE=guarded_direct_ssh "
                + science
                + " >"
                + shlex.quote(str(stdout_path))
                + " 2>"
                + shlex.quote(str(stderr_path))
                + " </dev/null &"
            ),
            "pid=$!",
            "sleep 5",
            'kill -0 "$pid"',
            "ticks=$(awk '{print $22}' \"/proc/$pid/stat\")",
            "boot=$(tr -d '\\n' </proc/sys/kernel/random/boot_id)",
            "affinity=$(awk '/^Cpus_allowed_list:/{print $2}' \"/proc/$pid/status\")",
            "sid=$(ps -o sid= -p \"$pid\" | tr -d ' ')",
            (
                "printf '%s|%s|%s|%s|%s|%s|%s\\n' "
                '"$pid" "$ticks" "$boot" "$affinity" "$sid" '
                + shlex.quote(str(stdout_path))
                + " "
                + shlex.quote(str(stderr_path))
            ),
        )
    )
    claim_path = str(
        CANONICAL_ROOT / ".direct_transition_claims/stage1_v10k" / f"{args.transition_id}.json"
    )
    prefix_index = str(
        CANONICAL_ROOT / ".direct_transition_claims/stage1_v10k_by_prefix" / f"{args.prefix}.json"
    )
    exact = {
        "state": "LAUNCH_INTENT",
        "run_id": args.run_id,
        "recovery_of_prefix": lineage["recovery_of_prefix"],
        "recovery_of_run_id": lineage["recovery_of_run_id"],
        "recovery_of_transition_id": lineage["recovery_of_transition_id"],
        "recovery_disposition": lineage["recovery_disposition"],
        "recovery_depth": lineage["recovery_depth"],
        "recovery_amendment_sha256": lineage["recovery_amendment_sha256"],
        "claim_only_reconciliation_ledger_sha256": lineage["reconciliation_ledger_sha256"],
        "dispatcher_control_protocol": lineage["dispatcher_control_protocol"],
        "supersedes": lineage["supersedes"],
        "lineage_contract": lineage,
        "batch_id": args.batch_id,
        "approved_batch_sha256": APPROVED_BATCH_SHA256,
        "transition_id": args.transition_id,
        "transition_evidence_sha256": args.transition_evidence_sha256,
        "transition_generation": args.transition_generation,
        "transition_claim_path": claim_path,
        "transition_claim_prefix_index_path": prefix_index,
        "transition_claim_payload_sha256": args.transition_claim_payload_sha256,
        "execution_policy": EXECUTION_POLICY,
        "execution_protocol": EXECUTION_PROTOCOL,
        "resource_lock_protocol": RESOURCE_LOCK_PROTOCOL,
        "maximum_concurrent_executions": args.max_concurrent_executions,
        "prefix": args.prefix,
        "interval": [args.lower, args.upper],
        "node": args.expected_node,
        "cpu_set": list(cpus),
        "runner_sha256": args.expected_runner_sha256,
        "solver_sha256": EXPECTED_SOLVER_SHA256,
        "bundle_manifest_sha256": manifest_sha256,
        "scientific_runtime_manifest_sha256": SCIENTIFIC_RUNTIME_MANIFEST_SHA256,
        "launch_script_sha256": hashlib.sha256(script.encode()).hexdigest(),
        "automatic_retry_forbidden": True,
        "selection_policy": SELECTION_POLICY,
    }
    return exact


def _validate_launch_intent(
    remaining: list[str],
    lineage: dict[str, Any],
    claim_value: dict[str, Any],
    intent_payload: bytes,
    intent_value: dict[str, Any],
) -> None:
    exact = _expected_launch_intent_identity(remaining, lineage)
    dynamic = {
        "created_at_utc",
        "launch_intent_canonical_body_sha256",
        "preintent_cpu_state",
        "preintent_lock_state",
    }
    if set(intent_value) != set(exact) | dynamic or any(
        intent_value.get(key) != value for key, value in exact.items()
    ):
        raise RunnerContractError("launch intent exact runtime identity differs")
    _fresh_canonical_utc(intent_value.get("created_at_utc"), "launch intent timestamp")
    body = dict(intent_value)
    declared_body_sha256 = body.pop("launch_intent_canonical_body_sha256", None)
    if (
        not isinstance(declared_body_sha256, str)
        or _SHA256.fullmatch(declared_body_sha256) is None
        or declared_body_sha256 != hashlib.sha256(_canonical_bytes(body)).hexdigest()
        or intent_payload != _canonical_bytes(intent_value) + b"\n"
    ):
        raise RunnerContractError("launch intent canonical bytes fingerprint differs")
    cpu = intent_value.get("preintent_cpu_state")
    expected_cpu_keys = {
        "schema",
        "node",
        "selected_cpus",
        "logical_mean_busy",
        "logical_max_busy",
        "physical_core_mean_of_max",
        "physical_core_max_of_max",
        "load_1m",
        "logical_cpus",
    }
    if (
        not isinstance(cpu, dict)
        or set(cpu) != expected_cpu_keys
        or cpu.get("schema") != "stage1_v10k_preintent_cpu_v1"
        or cpu.get("node") != exact["node"]
        or cpu.get("selected_cpus") != exact["cpu_set"]
        or type(cpu.get("logical_cpus")) is not int
        or cpu["logical_cpus"] <= max(exact["cpu_set"])
    ):
        raise RunnerContractError("launch intent pre-intent CPU evidence differs")
    for key in (
        "logical_mean_busy",
        "logical_max_busy",
        "physical_core_mean_of_max",
        "physical_core_max_of_max",
    ):
        value = cpu.get(key)
        if not isinstance(value, int | float) or not math.isfinite(value) or not 0 <= value <= 1:
            raise RunnerContractError(f"launch intent CPU metric differs: {key}")
    load = cpu.get("load_1m")
    if not isinstance(load, int | float) or not math.isfinite(load) or load < 0:
        raise RunnerContractError("launch intent CPU load differs")
    locks = intent_value.get("preintent_lock_state")
    lock_keys = {
        "schema",
        "node",
        "path",
        "resource",
        "available",
        "expected_available",
        "owner",
        "identity",
        "read_only",
    }
    expected_paths = [
        str(CANONICAL_ROOT / ".direct_locks/resources" / f"{exact['node']}.v10k.lock")
    ] + [
        str(CANONICAL_ROOT / ".direct_locks/resources" / f"{exact['node']}.cpu{cpu_id:03d}.lock")
        for cpu_id in exact["cpu_set"]
    ]
    if not isinstance(locks, list) or len(locks) != 13:
        raise RunnerContractError("launch intent pre-intent lock evidence differs")
    for index, (record, expected_path) in enumerate(zip(locks, expected_paths, strict=True)):
        resource = (
            "global_v10k" if index == 0 else f"{exact['node']}.cpu{exact['cpu_set'][index - 1]:03d}"
        )
        if (
            not isinstance(record, dict)
            or set(record) != lock_keys
            or record.get("schema") != "stage1_v10k_preintent_lock_v1"
            or record.get("node") != exact["node"]
            or record.get("path") != expected_path
            or record.get("resource") != resource
            or record.get("available") is not True
            or record.get("expected_available") is not True
            or record.get("read_only") is not True
            or not isinstance(record.get("owner"), dict)
            or set(record["owner"]) != {"uid", "gid"}
            or any(type(record["owner"].get(key)) is not int for key in ("uid", "gid"))
            or not isinstance(record.get("identity"), dict)
            or set(record["identity"]) != {"device", "inode", "mode", "size"}
            or any(
                type(record["identity"].get(key)) is not int
                for key in ("device", "inode", "mode", "size")
            )
        ):
            raise RunnerContractError(f"launch intent lock evidence differs at index {index}")
    claim_expected = {
        "state": "TRANSITION_CLAIMED",
        "transition_id": exact["transition_id"],
        "transition_evidence_sha256": exact["transition_evidence_sha256"],
        "transition_generation": exact["transition_generation"],
        "batch_id": exact["batch_id"],
        "approved_batch_sha256": exact["approved_batch_sha256"],
        "prefix": exact["prefix"],
        "interval": exact["interval"],
        "run_id": exact["run_id"],
        "node": exact["node"],
        "cpu_set": exact["cpu_set"],
        "maximum_concurrent_executions": exact["maximum_concurrent_executions"],
        "execution_protocol": exact["execution_protocol"],
        "execution_policy": exact["execution_policy"],
        "resource_lock_protocol": exact["resource_lock_protocol"],
        "transition_claim_path": exact["transition_claim_path"],
        "transition_claim_prefix_index_path": exact["transition_claim_prefix_index_path"],
        "automatic_retry_forbidden": True,
        "dispatcher_control_protocol": exact["dispatcher_control_protocol"],
        "supersedes": exact["supersedes"],
        "lineage_contract": exact["lineage_contract"],
    }
    claim_dynamic = {"claimed_at_utc", "transition_facts_sha256"}
    if set(claim_value) != set(claim_expected) | claim_dynamic or any(
        claim_value.get(key) != value for key, value in claim_expected.items()
    ):
        raise RunnerContractError("launch intent and transition claim differ")
    if (
        claim_value.get("transition_facts_sha256") is None
        or _SHA256.fullmatch(str(claim_value["transition_facts_sha256"])) is None
    ):
        raise RunnerContractError("transition claim facts fingerprint differs")
    _fresh_canonical_utc(claim_value.get("claimed_at_utc"), "transition claim timestamp")
    external_intent_sha256 = _argument(remaining, "--launch-intent-sha256")
    if (
        _SHA256.fullmatch(external_intent_sha256) is None
        or hashlib.sha256(intent_payload).hexdigest() != external_intent_sha256
    ):
        raise RunnerContractError("external launch intent fingerprint differs")


def _execute_with_records(
    *,
    remaining: list[str],
    lineage: dict[str, Any],
    expected_claim_path: Path,
    claim_payload: bytes,
    claim_value: dict[str, Any],
    intent_payload: bytes,
    intent_value: dict[str, Any],
) -> int:
    _validate_launch_intent(remaining, lineage, claim_value, intent_payload, intent_value)
    if claim_value.get("lineage_contract") != lineage:
        raise RunnerContractError("transition claim v5 lineage differs")
    if intent_value.get("lineage_contract") != lineage:
        raise RunnerContractError("launch intent v5 lineage object differs")
    intent_lineage = {
        "supersedes": intent_value.get("supersedes"),
        "recovery_of_prefix": intent_value.get("recovery_of_prefix"),
        "recovery_of_run_id": intent_value.get("recovery_of_run_id"),
        "recovery_of_transition_id": intent_value.get("recovery_of_transition_id"),
        "recovery_disposition": intent_value.get("recovery_disposition"),
        "recovery_depth": intent_value.get("recovery_depth"),
        "recovery_amendment_sha256": intent_value.get("recovery_amendment_sha256"),
        "reconciliation_ledger_sha256": intent_value.get("claim_only_reconciliation_ledger_sha256"),
        "dispatcher_control_protocol": intent_value.get("dispatcher_control_protocol"),
        "maximum_concurrent_executions": intent_value.get("maximum_concurrent_executions"),
    }
    if intent_lineage != lineage:
        raise RunnerContractError("launch intent v5 lineage differs")

    control = _preopen_control_arguments(remaining, lineage)
    runtime_manifest, runtime_manifest_payload, runtime_manifest_path = (
        _load_bundled_runtime_manifest(remaining, control.expected_node)
    )
    runtime_fd, import_guard, numpy_closure = _verify_scientific_runtime_preexec()
    try:
        _resolved, source = _stable_source(BASE_RUNNER_PATH, BASE_RUNNER_SHA256)
        module = ModuleType("stage1_v10k_parallel_runner_v3_for_v5")
        module.__file__ = str(Path(__file__).resolve(strict=True))
        module.__package__ = ""
        sys.modules[module.__name__] = module
        exec(compile(source, module.__file__, "exec", dont_inherit=True), module.__dict__)
        _verify_numpy_origin_closure(getattr(module, "np", None), numpy_closure)
        base_write = module.atomic_json_no_replace
        base_emit = module.emit
        base_discover = module.discover_python_solver
        base_validate_chain = module.validate_compute_chain
        base_heartbeat = module.heartbeat
        subprocess_proxy = _SealedSubprocessProxy(
            module.subprocess,
            runtime_manifest,
            runtime_manifest_payload,
            runtime_manifest_path,
            control.expected_node,
        )
        module.subprocess = subprocess_proxy

        def _actual_solver_argv(value: tuple[str, ...]) -> tuple[str, ...]:
            if subprocess_proxy.python_solver_argv is None:
                raise RunnerContractError("sealed solver argv is unavailable before spawn")
            if value not in {
                subprocess_proxy.original_solver_argv,
                subprocess_proxy.python_solver_argv,
            }:
                raise RunnerContractError("frozen v3 solver argv escaped the sealed adapter")
            return subprocess_proxy.python_solver_argv

        def _actual_wrapper_argv(value: tuple[str, ...]) -> tuple[str, ...]:
            if subprocess_proxy.time_wrapper_argv is None:
                raise RunnerContractError("sealed time-wrapper argv is unavailable before spawn")
            # v3's original wrapper starts at /usr/bin/time and contains its
            # original Python solver.  It is accepted only when it closes over
            # the one original solver argv observed by the adapter.
            original = subprocess_proxy.original_solver_argv
            if value == subprocess_proxy.time_wrapper_argv:
                return value
            if original is None or tuple(value[-len(original) :]) != original:
                raise RunnerContractError("frozen v3 wrapper argv escaped the sealed adapter")
            return subprocess_proxy.time_wrapper_argv

        def sealed_discover_python_solver(
            process: Any,
            solver_argv: tuple[str, ...],
            timeout_seconds: float = 30.0,
        ) -> tuple[int, int]:
            return base_discover(
                process,
                _actual_solver_argv(solver_argv),
                timeout_seconds,
            )

        def sealed_validate_compute_chain(**kwargs: Any) -> dict[str, object]:
            values = dict(kwargs)
            values["wrapper_argv"] = _actual_wrapper_argv(tuple(values["wrapper_argv"]))
            values["solver_argv"] = _actual_solver_argv(tuple(values["solver_argv"]))
            return base_validate_chain(**values)

        def sealed_heartbeat(
            process: Any,
            run_id: str,
            wrapper_start_ticks: int,
            wrapper_argv: tuple[str, ...],
            solver_pid: int,
            solver_start_ticks: int,
            solver_argv: tuple[str, ...],
            cpus: tuple[int, ...],
            expected_locks: tuple[dict[str, object], ...],
            transition: dict[str, object],
        ) -> None:
            base_heartbeat(
                process,
                run_id,
                wrapper_start_ticks,
                _actual_wrapper_argv(wrapper_argv),
                solver_pid,
                solver_start_ticks,
                _actual_solver_argv(solver_argv),
                cpus,
                expected_locks,
                transition,
            )

        def sealed_emit(event: str, **fields: object) -> None:
            values = dict(fields)
            if event == "runner_command":
                command = values.get("command")
                if not isinstance(command, list):
                    raise RunnerContractError("frozen v3 runner command record differs")
                values["command"] = subprocess_proxy.preview(command)
                values["scientific_runtime_manifest_sha256"] = SCIENTIFIC_RUNTIME_MANIFEST_SHA256
                values["runtime_file_count"] = len(runtime_manifest["files"])
            base_emit(event, **values)

        module.discover_python_solver = sealed_discover_python_solver
        module.validate_compute_chain = sealed_validate_compute_chain
        module.heartbeat = sealed_heartbeat
        module.emit = sealed_emit

        def sealed_validate_transition_claim(
            args: argparse.Namespace, cpus: tuple[int, ...]
        ) -> dict[str, object]:
            _validate_v3_control_semantics(args, lineage)
            if hashlib.sha256(claim_payload).hexdigest() != args.transition_claim_payload_sha256:
                raise RunnerContractError("anchored transition claim fingerprint differs")
            exact = {
                "state": "TRANSITION_CLAIMED",
                "transition_id": args.transition_id,
                "transition_evidence_sha256": args.transition_evidence_sha256,
                "transition_generation": args.transition_generation,
                "batch_id": args.batch_id,
                "prefix": args.prefix,
                "interval": [args.lower, args.upper],
                "run_id": args.run_id,
                "node": args.expected_node,
                "cpu_set": list(cpus),
                "maximum_concurrent_executions": args.max_concurrent_executions,
                "execution_protocol": module.EXECUTION_PROTOCOL,
                "resource_lock_protocol": module.RESOURCE_LOCK_PROTOCOL,
                "automatic_retry_forbidden": True,
            }
            if args.batch_id != module.BATCH_ID or any(
                claim_value.get(key) != value for key, value in exact.items()
            ):
                raise RunnerContractError("anchored transition claim identity differs")
            return {
                **exact,
                "transition_claim_path": str(expected_claim_path),
                "transition_claim_payload_sha256": args.transition_claim_payload_sha256,
            }

        module.validate_transition_claim = sealed_validate_transition_claim

        def lineage_sealed_write(path: Path, payload: dict[str, Any]) -> None:
            if path.name in {"receipt.json", "runner.json"}:
                if "lineage_contract" in payload:
                    raise RunnerContractError("base runner unexpectedly supplied v5 lineage")
                payload["lineage_contract"] = lineage
                payload["scientific_runtime_manifest_sha256"] = SCIENTIFIC_RUNTIME_MANIFEST_SHA256
                payload["runtime_file_count"] = len(runtime_manifest["files"])
                if path.name == "runner.json":
                    if (
                        subprocess_proxy.popen_count != 1
                        or subprocess_proxy.command is None
                        or subprocess_proxy.time_wrapper_argv is None
                        or subprocess_proxy.python_solver_argv is None
                    ):
                        raise RunnerContractError("sealed solver was not the unique Popen")
                    payload["command"] = list(subprocess_proxy.command)
                    payload["time_wrapper_argv"] = list(subprocess_proxy.time_wrapper_argv)
                    payload["python_solver_argv"] = list(subprocess_proxy.python_solver_argv)
            base_write(path, payload)

        module.atomic_json_no_replace = lineage_sealed_write
        previous = sys.argv
        try:
            sys.argv = [str(Path(__file__).resolve(strict=True)), *remaining]
            return int(module.main())
        finally:
            sys.argv = previous
    finally:
        try:
            sys.meta_path.remove(import_guard)
        except ValueError:
            pass
        numpy_closure.close()
        os.close(runtime_fd)


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments.count("--v5-lineage-base64") != 1 or arguments.count("--v5-lineage-sha256") != 1:
        raise RunnerContractError("each v5 lineage argument must occur exactly once")
    _reject_numpy_pollution()
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--v5-lineage-base64", required=True)
    parser.add_argument("--v5-lineage-sha256", required=True)
    outer, remaining = parser.parse_known_args(arguments)
    lineage = _load_lineage(outer.v5_lineage_base64, outer.v5_lineage_sha256)
    control = _preopen_control_arguments(remaining, lineage)
    prefix = control.prefix
    claim_path = Path(_argument(remaining, "--transition-claim-path"))
    transition_id = control.transition_id
    expected_claim_path = (
        CANONICAL_ROOT / ".direct_transition_claims/stage1_v10k" / f"{transition_id}.json"
    )
    intent_path = CANONICAL_ROOT / ".direct_launch_intents/stage1_v10k" / f"{prefix}.json"
    claim_fd, claim_payload, claim_value = _open_anchored_json(
        claim_path, expected_claim_path, "transition claim"
    )
    try:
        intent_fd, intent_payload, intent_value = _open_anchored_json(
            intent_path, intent_path, "launch intent"
        )
    except BaseException:
        os.close(claim_fd)
        raise
    try:
        return _execute_with_records(
            remaining=remaining,
            lineage=lineage,
            expected_claim_path=expected_claim_path,
            claim_payload=claim_payload,
            claim_value=claim_value,
            intent_payload=intent_payload,
            intent_value=intent_value,
        )
    finally:
        os.close(intent_fd)
        os.close(claim_fd)


if __name__ == "__main__":
    raise SystemExit(main())
