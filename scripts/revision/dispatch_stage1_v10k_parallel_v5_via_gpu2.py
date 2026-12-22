"""Exact v5 dispatcher for the terminal-failed slot-1 r3 replacement.

This wrapper composes the reviewed v4 late-check and claim-aware engine.  It
retains the independent closure of the older slot-2 pre-intent claim while it
binds the new transition to the exact slot-1 terminal-failure ledger.  Default
execution is a read-only full preflight; only ``--launch`` can start science.
"""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import ast
import base64
import csv
import hashlib
import io
import json
import math
import os
import posixpath
import re
import secrets
import shlex
import stat
import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from types import ModuleType
from typing import Any

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REVISION_DIR = LOCAL_ROOT / "scripts/revision"
V4_DISPATCHER_PATH = REVISION_DIR / "dispatch_stage1_v10k_parallel_v4_via_gpu2.py"
V4_DISPATCHER_SHA256 = "d38ff6c0c2f3f62bcf5b668b14a3cc3bdc81b98870a9e27f9a69444efaa9cf3c"
V3_DISPATCHER_PATH = REVISION_DIR / "dispatch_stage1_v10k_parallel_v3_via_gpu2.py"
V3_DISPATCHER_SHA256 = "d6a145b9df56bab72171dceb1db9dcd105f1a82ea1a74e9d1556daffe2371ce3"
ENV_SECRET_HELPER_PATH = REVISION_DIR / "deploy_stage2_masked_st_transformer_unified_to_hpc.py"
ENV_SECRET_HELPER_SHA256 = "e5f61671a231c11fb3e2513a7c7cc17a8b656532ce3fa7cf44cf30223fa617bc"
CONTRACT_PATH = REVISION_DIR / "stage1_v10k_parallel_v5_contract.py"
CONTRACT_SHA256 = "cf7238b17eccb59bf0648d3c3540cc993077644817c675c471308f8c54037863"
V5_RUNNER_PATH = REVISION_DIR / "stage1_v10k_parallel_runner_v5.py"
V5_RUNNER_SHA256 = "3d0397f29421bbef4f86abc5837215ee61fc0c0525e51086ddeeba804aae7308"
V5_RUNNER_REL = Path("scripts/revision/stage1_v10k_parallel_runner_v5.py")


class BootstrapError(RuntimeError):
    """A frozen local dependency failed before dispatcher configuration."""


def _stable_source(path: Path, expected_sha256: str) -> tuple[Path, bytes]:
    if path.is_symlink():
        raise BootstrapError(f"{path.name} must not be a symlink")
    resolved = path.resolve(strict=True)
    lexical = Path(os.path.abspath(path))
    if os.path.normcase(str(resolved)) != os.path.normcase(str(lexical)):
        raise BootstrapError(f"{path.name} path traverses a symlink")
    try:
        resolved.relative_to(REVISION_DIR.resolve(strict=True))
    except ValueError as exc:
        raise BootstrapError(f"{path.name} is outside the canonical revision directory") from exc
    descriptor = os.open(
        resolved,
        os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0),
    )
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise BootstrapError(f"{path.name} is not a regular file")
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
        raise BootstrapError(f"{path.name} changed during stable read")
    source = b"".join(chunks)
    if len(source) != before.st_size or hashlib.sha256(source).hexdigest() != expected_sha256:
        raise BootstrapError(f"{path.name} fingerprint differs")
    return resolved, source


def _exec_verified(name: str, path: Path, expected_sha256: str) -> ModuleType:
    resolved, source = _stable_source(path, expected_sha256)
    module = ModuleType(name)
    module.__file__ = str(resolved)
    module.__package__ = ""
    sys.modules[name] = module
    try:
        exec(compile(source, str(resolved), "exec", dont_inherit=True), module.__dict__)
    except BaseException:
        if sys.modules.get(name) is module:
            del sys.modules[name]
        raise
    return module


# Under the isolated bootstrap the legacy v3 module has already consumed the
# sealed Paramiko closure and synthetic secret helper.  Ordinary imports are
# retained for pure unit inspection only; direct execution is rejected below.
_SECURE_RUNTIME = sys.modules.get("stage1_v5_secure_runtime")

# Replace, rather than trust, any same-name cached project module.  Each
# executable dependency is compiled from the exact byte string that was hashed.
CONTRACT = _exec_verified(
    "stage1_v10k_parallel_v5_contract_for_dispatcher", CONTRACT_PATH, CONTRACT_SHA256
)
if _SECURE_RUNTIME is None:
    _exec_verified(
        "deploy_stage2_masked_st_transformer_unified_to_hpc",
        ENV_SECRET_HELPER_PATH,
        ENV_SECRET_HELPER_SHA256,
    )
    _exec_verified(
        "dispatch_stage1_v10k_parallel_v3_via_gpu2",
        V3_DISPATCHER_PATH,
        V3_DISPATCHER_SHA256,
    )
else:
    secure_sources = getattr(_SECURE_RUNTIME, "project_sources", {})
    expected_v3 = secure_sources.get(V3_DISPATCHER_PATH)
    if expected_v3 is None or hashlib.sha256(expected_v3).hexdigest() != V3_DISPATCHER_SHA256:
        raise BootstrapError("secure runtime lacks the exact v3 dispatcher bytes")
    loaded_v3 = sys.modules.get("dispatch_stage1_v10k_parallel_v3_via_gpu2")
    if loaded_v3 is None or getattr(loaded_v3, "paramiko", None) is not getattr(
        _SECURE_RUNTIME, "paramiko", None
    ):
        raise BootstrapError("v3 dispatcher did not consume sealed Paramiko")
V4 = _exec_verified(
    "stage1_v10k_parallel_dispatcher_v4_for_v5",
    V4_DISPATCHER_PATH,
    V4_DISPATCHER_SHA256,
)
_V5_RUNNER_RESOLVED, _V5_RUNNER_SOURCE = _stable_source(V5_RUNNER_PATH, V5_RUNNER_SHA256)

SafetyError = V4.SafetyError
DISPATCHER_CONTROL_PROTOCOL = CONTRACT.CONTROL_PROTOCOL
CURRENT_ROW: Any | None = None
CURRENT_DISPOSITION = ""
CURRENT_RECOVERY_DEPTH = 0

TRANSITION_EVIDENCE_PATH: Path | None = None
TRANSITION_EVIDENCE_SHA256 = ""
TRANSITION_ID = ""
TRANSITION_GENERATION = 0
TRANSITION_EVIDENCE: dict[str, Any] = {}
CURRENT_RUNTIME_LINEAGE: dict[str, Any] = {}
PREPARATION_ATTEMPT_DIR = LOCAL_ROOT / "logs/stage1_v10k_runtime_preparation_attempts"
INVOCATION_CLAIM_DIR = LOCAL_ROOT / "logs/stage1_v10k_launch_invocation_claims"
NODE_KNOWN_HOSTS = "/root/.ssh/known_hosts"
NODE_HOSTKEY_INVENTORY = LOCAL_ROOT / "configs/stage1_internal_node_hostkeys_reviewed_v1.json"
# Deliberately unset until a separately reviewed, dual-source inventory exists.
# Never replace this with ssh-keyscan/TOFU output inside a launch/preflight process.
NODE_HOSTKEY_INVENTORY_SHA256 = ""
SQUEUE_PATH = "/usr/bin/squeue"
# Deliberately unset until the executable is independently inventoried on the
# HPC login node.  Collector queue access fails before opening a transport.
SQUEUE_SHA256 = ""
PGREP_PATH = "/usr/bin/pgrep"
# Deliberately unset until the executable is independently inventoried on every
# compute node.  No collector transport is opened while either tool pin is absent.
PGREP_SHA256 = ""
BASH_PATH = "/bin/bash"
# The authenticated HPC/GPU2 hosts' OS, sshd, login shell and absolute-path
# standard system tools are the infrastructure trust root.  They are not
# claimed to cryptographically prove themselves from inside the same host.
SHA256SUM_PATH = "/usr/bin/sha256sum"
REMOTE_PYTHON_SHA256 = ""
REMOTE_PYTHON_VERSION = ""
SCIENTIFIC_RUNTIME_MANIFEST = LOCAL_ROOT / "configs/stage1_scientific_runtime_reviewed_v2.json"
SCIENTIFIC_RUNTIME_MANIFEST_SHA256 = ""
LAUNCH_INTENT_SHA256_PLACEHOLDER = "__STAGE1_V5_LAUNCH_INTENT_SHA256__"
_CANONICAL_UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
_NODE_HOSTKEY_CONTEXT: dict[str, Any] = {}
_READ_ONLY_PROBE_COMMANDS: set[str] = set()
_SCIENTIFIC_RUNTIME_MANIFEST_PAYLOAD = b""
_RUNTIME_SMOKE_MANIFEST_SHA256 = ""

_BASE_SESSION = V4._v3.Session
_BASE_PYTHON_COMMAND = V4._v3.python_command


def _source_string_literal(source: bytes, name: str) -> str:
    """Read one exact top-level string assignment without importing the source."""

    tree = ast.parse(source)
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == name
        ):
            expression = node.value
            if (
                isinstance(expression, ast.Call)
                and not expression.args
                and not expression.keywords
                and isinstance(expression.func, ast.Attribute)
                and expression.func.attr == "strip"
            ):
                value = ast.literal_eval(expression.func.value).strip()
            else:
                value = ast.literal_eval(expression)
            if isinstance(value, str):
                return value
    raise BootstrapError(f"v5 runner lacks literal {name}")


for _identity_name, _identity_value in {
    "BASH_PATH": BASH_PATH,
    "SHA256SUM_PATH": SHA256SUM_PATH,
    "REMOTE_PYTHON_SHA256": REMOTE_PYTHON_SHA256,
    "REMOTE_PYTHON_VERSION": REMOTE_PYTHON_VERSION,
    "SCIENTIFIC_RUNTIME_MANIFEST_SHA256": SCIENTIFIC_RUNTIME_MANIFEST_SHA256,
}.items():
    if _source_string_literal(_V5_RUNNER_SOURCE, _identity_name) != _identity_value:
        raise BootstrapError(f"v5 runner remote execution identity differs: {_identity_name}")

_SEALED_RUNTIME_FILE_VERIFIER = _source_string_literal(
    _V5_RUNNER_SOURCE, "_SEALED_RUNTIME_FILE_VERIFIER"
)
_SEALED_RUNTIME_DRIVER = _source_string_literal(_V5_RUNNER_SOURCE, "_SEALED_RUNTIME_DRIVER")
_SCIENTIFIC_RUNTIME_MANIFEST_BUNDLE_NAME = _source_string_literal(
    _V5_RUNNER_SOURCE, "SCIENTIFIC_RUNTIME_MANIFEST_BUNDLE_NAME"
)
_V5_SOLVER_SHA256 = _source_string_literal(_V5_RUNNER_SOURCE, "EXPECTED_SOLVER_SHA256")


# Host pathname stability is part of the explicit infrastructure trust root.
# This wrapper therefore makes the narrower, auditable claim that every formal
# target is hashed immediately before execution in the same non-interactive,
# clean-environment shell.  It deliberately does not claim recursive/self
# attestation of Bash or sha256sum.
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

RUNTIME_IDENTITY_CANDIDATE_PROBE = r"""
import hashlib, importlib, importlib.metadata, json, os, stat, sys

(
    label, shell_python_sha256, python_path, site_packages, petsc_dir,
    petsc_arch, slepc_dir, slepc_python, repo_root, solver_sha256,
) = sys.argv[1:11]
python_paths = sorted({site_packages, slepc_python, repo_root})
stdlib_root = os.path.realpath(os.path.join(
    os.path.dirname(os.path.dirname(python_path)),
    "lib",
    "python" + str(sys.version_info.major) + "." + str(sys.version_info.minor),
))
if os.path.realpath(os.path.dirname(site_packages)) != stdlib_root:
    raise RuntimeError("standard_library_root_differs")
sys.path[:] = [entry for entry in sys.path if entry and "site-packages" not in entry] + python_paths

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")

def observe(path):
    resolved = os.path.realpath(os.path.abspath(path))
    if not resolved.startswith("/") or os.path.islink(resolved):
        raise RuntimeError("noncanonical_runtime_path")
    fd = os.open(resolved, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        opened = os.fstat(fd)
        digest = hashlib.sha256()
        size = 0
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
        after = os.fstat(fd)
    finally:
        os.close(fd)
    identity = (opened.st_dev, opened.st_ino, opened.st_size)
    if not stat.S_ISREG(opened.st_mode) or (after.st_dev, after.st_ino, after.st_size) != identity or size != opened.st_size:
        raise RuntimeError("identity_changed_during_read")
    return {"path": resolved, "realpath": resolved, "bytes": size, "sha256": digest.hexdigest()}

files = {}
def add(path, *roles):
    resolved = os.path.realpath(os.path.abspath(path))
    if not os.path.isfile(resolved):
        raise RuntimeError("runtime_member_not_regular:" + resolved)
    if resolved not in files:
        files[resolved] = {**observe(resolved), "roles": []}
    files[resolved]["roles"] = sorted(set(files[resolved]["roles"]) | set(roles))

def walk(root, role, excluded=()):
    resolved_root = os.path.realpath(root)
    if not os.path.isdir(resolved_root):
        raise RuntimeError("distribution_root_missing:" + resolved_root)
    excluded_roots = {os.path.realpath(path) for path in excluded}
    for directory, directories, names in os.walk(resolved_root, followlinks=False):
        directories[:] = sorted(
            name for name in directories
            if os.path.realpath(os.path.join(directory, name)) not in excluded_roots
        )
        for name in sorted(names):
            path = os.path.join(directory, name)
            if os.path.islink(path):
                add(os.path.realpath(path), role)
            elif os.path.isfile(path):
                add(path, role)

loaded = {}
for name in ("numpy", "scipy", "petsc4py", "slepc4py"):
    module = importlib.import_module(name)
    origin = os.path.realpath(module.__spec__.origin or module.__file__)
    loaded[name] = {"origin": origin, "version": str(getattr(module, "__version__", ""))}
from petsc4py import PETSc
from slepc4py import SLEPc
if PETSc is None or SLEPc is None:
    raise RuntimeError("petsc_slepc_import_failed")

for name, role in (
    ("numpy", "numpy_distribution"),
    ("scipy", "scipy_distribution"),
    ("petsc4py", "petsc4py_distribution"),
    ("slepc4py", "slepc4py_distribution"),
):
    module = sys.modules[name]
    locations = list(getattr(module.__spec__, "submodule_search_locations", None) or [])
    if not locations:
        raise RuntimeError("package_search_root_missing:" + name)
    for location in locations:
        walk(location, role)
    try:
        distribution = importlib.metadata.distribution(name)
    except importlib.metadata.PackageNotFoundError:
        distribution = None
    if distribution is not None:
        metadata_root = os.path.realpath(str(distribution._path))
        walk(metadata_root, role)

for sibling, role in (("numpy.libs", "numpy_distribution"), ("scipy.libs", "scipy_distribution")):
    path = os.path.join(site_packages, sibling)
    if os.path.isdir(path):
        walk(path, role)

# ``-B`` forbids new bytecode but deliberately does not disable reading an
# existing cache.  Seal both source and pre-existing bytecode for the complete
# non-site standard library so later imports cannot escape the reviewed file
# closure.  Third-party site-packages remain covered distribution-by-
# distribution above.
walk(stdlib_root, "python_standard_library", (site_packages,))

# PETSc/SLEPc can lazily dlopen solver backends only after EPS setup.  Seal all
# shared-library candidates in their configured private lib trees up front;
# the exact baseline mappings are still recorded separately below.
for native_root, role in (
    (os.path.join(petsc_dir, petsc_arch, "lib"), "petsc_native"),
    (os.path.join(slepc_dir, petsc_arch, "lib"), "slepc_native"),
):
    if not os.path.isdir(native_root):
        raise RuntimeError("native_library_root_missing:" + os.path.realpath(native_root))
    for directory, directories, names in os.walk(native_root, followlinks=False):
        directories[:] = sorted(directories)
        for name in sorted(names):
            if ".so" in name:
                add(os.path.join(directory, name), role)

add(os.path.join(petsc_dir, "include", "petscversion.h"), "petsc_header")
add(os.path.join(slepc_dir, "include", "slepcversion.h"), "slepc_header")
for relative in (
    "scripts/revision/stage1_fullscale_sweep.py",
    "scripts/revision/stage2_temporal_split.py",
    "sensingcompress/__init__.py",
    "sensingcompress/theory/__init__.py",
    "sensingcompress/theory/multilayer_gsp.py",
    "sensingcompress/theory/gsp.py",
    "sensingcompress/theory/directed_gsp.py",
):
    add(os.path.join(repo_root, relative), "project_science_source")

mapped = set()
with open("/proc/self/maps", "r", encoding="utf-8") as handle:
    for line in handle:
        fields = line.rstrip("\n").split(None, 5)
        if len(fields) >= 6 and fields[5].startswith("/"):
            if fields[5].endswith(" (deleted)"):
                raise RuntimeError("deleted_runtime_mapping")
            mapped.add(os.path.realpath(fields[5]))

system_prefixes = ("/lib/", "/lib64/", "/usr/lib/", "/usr/lib64/")
native = {"petsc": [], "slepc": [], "mpi": [], "blas_lapack": []}
for path in sorted(mapped):
    if path.startswith(system_prefixes) or path == os.path.realpath(python_path):
        continue
    lower = os.path.basename(path).lower()
    roles = ["mapped_non_system"]
    groups = []
    if "slepc" in lower:
        roles.append("slepc_native"); groups.append("slepc")
    if "petsc" in lower:
        roles.append("petsc_native"); groups.append("petsc")
    if "mpi" in lower:
        roles.append("mpi_native"); groups.append("mpi")
    if any(token in lower for token in ("blas", "lapack", "mkl", "openblas")):
        roles.append("blas_lapack_native"); groups.append("blas_lapack")
    add(path, *roles)
    for group in groups:
        native[group].append(path)

for group in native:
    native[group] = sorted(set(native[group]))
    if not native[group]:
        raise RuntimeError("non_system_native_group_missing:" + group)

python = observe(python_path)
python.update({"version": ".".join(map(str, sys.version_info[:3]))})
if python["sha256"] != shell_python_sha256:
    raise RuntimeError("shell_and_python_hash_observations_differ")
environment = {
    "HOME": "/home/zhengliang01", "USER": "zhengliang01", "LOGNAME": "zhengliang01",
    "PATH": "/usr/bin:/bin", "LC_ALL": "C", "LANG": "C",
    "DIRECT_EXECUTION_MODE": "guarded_direct_ssh", "PETSC_DIR": petsc_dir,
    "PETSC_ARCH": petsc_arch, "SLEPC_DIR": slepc_dir,
    "LD_LIBRARY_PATH": slepc_dir + "/" + petsc_arch + "/lib:" + petsc_dir + "/" + petsc_arch + "/lib",
    "MPICH_CC": "/usr/bin/gcc", "MPICH_CXX": "/usr/bin/g++", "MPICH_FC": "/usr/bin/gfortran",
    "OMP_NUM_THREADS": "12", "MKL_NUM_THREADS": "12", "OPENBLAS_NUM_THREADS": "12",
    "PYTHONOPTIMIZE": "0",
    "SENSINGCOMPRESS_REPO_ROOT": "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007",
}
runtime = {
    "python": python,
    "standard_library_root": stdlib_root,
    "environment": environment,
    "python_paths": python_paths,
    "modules": loaded,
    "files": [files[path] for path in sorted(files)],
    "native_dependencies": native,
    "non_system_roots": sorted({
        os.path.realpath(os.path.dirname(os.path.dirname(python_path))),
        os.path.realpath(petsc_dir), os.path.realpath(slepc_dir), os.path.realpath(slepc_python),
        os.path.realpath(repo_root),
    }),
    "solver_sha256": solver_sha256,
}
print(json.dumps({
    "schema": "stage1_scientific_runtime_identity_candidate_v2",
    "observation_label": label,
    "infrastructure_trust_root": "authenticated_hpc_os_sshd_login_shell_standard_system_tools_v1",
    "runtime": runtime,
    "runtime_identity_sha256": hashlib.sha256(canonical(runtime)).hexdigest(),
    "read_only": True,
    "scientific_use": False,
    "remote_objects_created": False,
}, sort_keys=True, separators=(",", ":")))
"""


def _runtime_identity_candidate_command(label: str) -> str:
    """Build the separately authorized, stdout-only identity acquisition command."""

    if label not in {"login", *V4._v3.ALL_NODES}:
        raise SafetyError("runtime identity observation label is invalid")
    payload = base64.b64encode(RUNTIME_IDENTITY_CANDIDATE_PROBE.encode()).decode("ascii")
    driver = (
        "import base64;"
        f"exec(compile(base64.b64decode({payload!r},validate=True),"
        "'<stage1-runtime-identity-candidate>','exec'))"
    )
    python = V4._v3.REMOTE_PYTHON
    site_packages = (
        "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/lib/python3.10/site-packages"
    )
    environment = (
        "HOME=/home/zhengliang01 USER=zhengliang01 LOGNAME=zhengliang01 "
        "PATH=/usr/bin:/bin LC_ALL=C LANG=C DIRECT_EXECUTION_MODE=guarded_direct_ssh "
        f"PETSC_DIR={shlex.quote(V4._v3.PETSC_DIR)} "
        f"PETSC_ARCH={shlex.quote(V4._v3.PETSC_ARCH)} "
        f"SLEPC_DIR={shlex.quote(V4._v3.SLEPC_DIR)} "
        f"LD_LIBRARY_PATH={shlex.quote(f'{V4._v3.SLEPC_DIR}/{V4._v3.PETSC_ARCH}/lib:{V4._v3.PETSC_DIR}/{V4._v3.PETSC_ARCH}/lib')} "
        "MPICH_CC=/usr/bin/gcc MPICH_CXX=/usr/bin/g++ MPICH_FC=/usr/bin/gfortran "
        "OMP_NUM_THREADS=12 MKL_NUM_THREADS=12 OPENBLAS_NUM_THREADS=12 "
        "PYTHONOPTIMIZE=0 "
        f"SENSINGCOMPRESS_REPO_ROOT={shlex.quote(V4.REMOTE_ROOT)} "
    )
    shell = (
        "set -Eeuo pipefail; "
        f"target={shlex.quote(python)}; "
        'test -f "$target"; '
        'observed=$(/usr/bin/sha256sum -- "$target"); '
        "observed=${observed%% *}; "
        "exec /usr/bin/env -i "
        + environment
        + shlex.join(
            [
                python,
                "-I",
                "-B",
                "-S",
                "-c",
                driver,
                label,
                "$observed",
                python,
                site_packages,
                V4._v3.PETSC_DIR,
                V4._v3.PETSC_ARCH,
                V4._v3.SLEPC_DIR,
                V4._v3.SLEPC_PYTHON,
                V4.REMOTE_ROOT,
                _V5_SOLVER_SHA256,
            ]
        )
    )
    # shlex.join quotes '$observed'; replace exactly one inert argv token with
    # the shell value after all other arguments have been safely quoted.
    shell = shell.replace("'$observed'", '"$observed"')
    return shlex.join([BASH_PATH, "--noprofile", "--norc", "-c", shell])


def collect_runtime_identity_candidate() -> int:
    """Collect candidate identities only; never create a remote or local record."""

    _node_hostkey_context()
    observations: dict[str, Any] = {}
    with _SecureNodeSession() as session:
        commands = {"login": (session.login, None)}
        for node in V4._v3.ALL_NODES:
            commands[node] = (session.node, node)
        for label, (invoke, node) in commands.items():
            command = _runtime_identity_candidate_command(label)
            result = (
                invoke(command, timeout=180) if node is None else invoke(node, command, timeout=180)
            ).require(f"read-only runtime identity candidate on {label}")
            record = V4._v3.json_output(result.stdout, f"runtime identity {label}")
            if (
                record.get("schema") != "stage1_scientific_runtime_identity_candidate_v2"
                or record.get("observation_label") != label
                or record.get("read_only") is not True
                or record.get("scientific_use") is not False
                or record.get("remote_objects_created") is not False
                or not isinstance(record.get("runtime"), dict)
                or record.get("runtime_identity_sha256")
                != hashlib.sha256(CONTRACT.canonical_bytes(record["runtime"])).hexdigest()
            ):
                raise SafetyError(f"runtime identity candidate differs on {label}")
            observations[label] = record
    identities = {record["runtime_identity_sha256"] for record in observations.values()}
    if len(identities) != 1:
        raise SafetyError("scientific runtime identity differs across login and compute nodes")
    payload = {
        "schema": "stage1_scientific_runtime_identity_collection_v2",
        "collected_at_utc": _canonical_utc_now(),
        "infrastructure_trust_root": (
            "authenticated_hpc_os_sshd_login_shell_standard_system_tools_v1"
        ),
        "observations": observations,
        "read_only": True,
        "scientific_use": False,
        "remote_objects_created": False,
        "local_record_created": False,
        "human_review_approved": False,
    }
    print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
    return 0


def _canonical_utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_canonical_utc(value: object, label: str) -> datetime:
    if not isinstance(value, str) or _CANONICAL_UTC.fullmatch(value) is None:
        raise SafetyError(f"{label} is not canonical UTC")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except ValueError as exc:
        raise SafetyError(f"{label} is not valid canonical UTC") from exc


def _require_read_only_tool_pins() -> None:
    if not re.fullmatch(r"[0-9a-f]{64}", REMOTE_PYTHON_SHA256):
        raise SafetyError("reviewed remote Python executable identity is not pinned")
    if not re.fullmatch(r"[0-9a-f]{64}", SCIENTIFIC_RUNTIME_MANIFEST_SHA256):
        raise SafetyError("reviewed scientific runtime manifest is not pinned")
    if not re.fullmatch(r"3[.][0-9]+[.][0-9]+", REMOTE_PYTHON_VERSION):
        raise SafetyError("reviewed remote Python version is not pinned")
    if not re.fullmatch(r"[0-9a-f]{64}", SQUEUE_SHA256):
        raise SafetyError("reviewed absolute squeue executable identity is not pinned")
    if not re.fullmatch(r"[0-9a-f]{64}", PGREP_SHA256):
        raise SafetyError("reviewed absolute pgrep executable identity is not pinned")


def _infrastructure_verified_exec_arguments(
    target_path: str,
    target_sha256: str,
    target_arguments: list[str],
    *,
    environment: Mapping[str, str],
) -> list[str]:
    """Hash one formal target immediately before execution under the OS trust root."""

    _require_read_only_tool_pins()
    if not target_path.startswith("/") or not re.fullmatch(r"[0-9a-f]{64}", target_sha256):
        raise SafetyError("remote target identity is not canonical")
    user = V4._v3.HPC[2]
    values = dict(environment)
    if values.get("LC_ALL", "C") != "C" or values.get("LANG", "C") != "C":
        raise SafetyError("remote executable locale differs")
    words = [
        "/usr/bin/env",
        "-i",
        f"HOME={values.pop('HOME', f'/home/{user}')}",
        f"USER={values.pop('USER', user)}",
        f"LOGNAME={values.pop('LOGNAME', user)}",
        f"PATH={values.pop('PATH', '/usr/bin:/bin')}",
        f"LC_ALL={values.pop('LC_ALL', 'C')}",
        f"LANG={values.pop('LANG', 'C')}",
    ]
    words.extend(f"{key}={value}" for key, value in sorted(values.items()))
    words.extend(
        [
            BASH_PATH,
            "--noprofile",
            "--norc",
            "-c",
            _INFRASTRUCTURE_VERIFIED_EXEC_WRAPPER,
            "stage1-v5-infrastructure-verified-exec",
            target_path,
            target_sha256,
            *target_arguments,
        ]
    )
    return words


def _read_only_python_command(
    source: str,
    *arguments: str,
    environment: dict[str, str] | None = None,
) -> str:
    """Run remote probes with bytecode writes disabled.

    ``-I``/``-S`` are intentionally not used: the reviewed SLEPc check needs
    the fixed conda site-packages and its explicit PETSc/SLEPc ``PYTHONPATH``.
    """

    payload = base64.b64encode(source.encode())
    driver = (
        "import base64;"
        f"exec(compile(base64.b64decode({payload!r}),"
        "'<stage1-direct-preflight>','exec'))"
    )
    additions = dict(environment or {})
    allowed_additions = {
        "PETSC_DIR",
        "PETSC_ARCH",
        "SLEPC_DIR",
        "PYTHONPATH",
        "SENSINGCOMPRESS_REPO_ROOT",
        "LD_LIBRARY_PATH",
    }
    if set(additions) - allowed_additions - {"PATH", "LC_ALL", "LANG"}:
        raise SafetyError("remote Python probe environment contains an unreviewed key")
    if additions.get("LC_ALL", "C") != "C" or additions.get("LANG", "C") != "C":
        raise SafetyError("remote Python probe locale differs")
    words = _infrastructure_verified_exec_arguments(
        V4._v3.REMOTE_PYTHON,
        REMOTE_PYTHON_SHA256,
        ["-B", "-c", driver, *arguments],
        environment=additions,
    )
    command = shlex.join(words)
    _READ_ONLY_PROBE_COMMANDS.add(command)
    return command


def _load_node_hostkey_inventory() -> dict[str, Any]:
    """Load the independently reviewed internal-node host-key closure.

    Candidate creation is a separate, read-only remote acquisition step.  Its
    canonical record must bind each node's system public key to an independent
    login-side observation, the exact known_hosts bytes/path, an aggregate
    digest, and an explicit human-review approval before this constant is set.
    """

    if not re.fullmatch(r"[0-9a-f]{64}", NODE_HOSTKEY_INVENTORY_SHA256):
        raise SafetyError(
            "reviewed internal-node host-key inventory is not pinned; collect and "
            "independently review the dual-source candidate before remote access"
        )
    path = _canonical_repo_file(NODE_HOSTKEY_INVENTORY, "node host-key inventory")
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != NODE_HOSTKEY_INVENTORY_SHA256:
        raise SafetyError("internal-node host-key inventory fingerprint differs")
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise SafetyError("internal-node host-key inventory is invalid JSON") from None
    nodes = value.get("nodes") if isinstance(value, dict) else None
    expected = set(V4._v3.ALL_NODES)
    if (
        value.get("schema") != "stage1_internal_node_hostkeys_reviewed_v1"
        or value.get("human_review_approved") is not True
        or value.get("known_hosts_path") != NODE_KNOWN_HOSTS
        or not re.fullmatch(r"[0-9a-f]{64}", str(value.get("known_hosts_sha256", "")))
        or not isinstance(nodes, list)
        or {item.get("node") for item in nodes if isinstance(item, dict)} != expected
        or len(nodes) != len(expected)
    ):
        raise SafetyError("internal-node host-key inventory contract differs")
    indexed: dict[str, Any] = {}
    for item in nodes:
        if not isinstance(item, dict):
            raise SafetyError("internal-node host-key entry is invalid")
        node = item.get("node")
        sources = item.get("sources")
        algorithm = item.get("algorithm")
        public_key = item.get("public_key")
        fingerprint = item.get("fingerprint_sha256")
        if (
            node not in expected
            or algorithm not in {"ssh-ed25519", "rsa-sha2-512", "rsa-sha2-256"}
            or not isinstance(public_key, str)
            or not public_key
            or not re.fullmatch(r"SHA256:[A-Za-z0-9+/]+={0,2}", str(fingerprint))
            or not isinstance(sources, dict)
            or sources.get("system_public_key") != public_key
            or sources.get("login_observation_public_key") != public_key
        ):
            raise SafetyError(f"internal-node host-key entry differs: {node}")
        indexed[str(node)] = item
    value["nodes_by_name"] = indexed
    return value


def _node_hostkey_context() -> dict[str, Any]:
    if not _NODE_HOSTKEY_CONTEXT:
        _NODE_HOSTKEY_CONTEXT.update(_load_node_hostkey_inventory())
    return _NODE_HOSTKEY_CONTEXT


def _pinned_wrap_node(node: str, command: str) -> str:
    if node not in V4._v3.ALL_NODES:
        raise SafetyError(f"unapproved node: {node}")
    inventory = _node_hostkey_context()
    entry = inventory["nodes_by_name"][node]
    known_hosts_sha256 = inventory["known_hosts_sha256"]
    user = V4._v3.HPC[2]
    child = shlex.join(
        [
            "/usr/sbin/runuser",
            "-u",
            user,
            "--",
            "/usr/bin/env",
            "-i",
            f"HOME=/home/{user}",
            f"USER={user}",
            f"LOGNAME={user}",
            "PATH=/usr/bin:/bin",
            "LC_ALL=C",
            "LANG=C",
            "/bin/bash",
            "--noprofile",
            "--norc",
            "-c",
            command,
        ]
    )
    ssh = [
        "/usr/bin/sudo",
        "-n",
        "/usr/bin/env",
        "-i",
        "PATH=/usr/bin:/bin",
        "LC_ALL=C",
        "LANG=C",
        "/usr/bin/ssh",
        "-F",
        "/dev/null",
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        f"HostKeyAlgorithms={entry['algorithm']}",
        "-o",
        f"UserKnownHostsFile={NODE_KNOWN_HOSTS}",
        "-o",
        "GlobalKnownHostsFile=/dev/null",
        "-o",
        "UpdateHostKeys=no",
        "-o",
        "ControlMaster=no",
        "-o",
        "ControlPath=none",
        "-o",
        "ControlPersist=no",
        "-o",
        "PasswordAuthentication=no",
        "-o",
        "KbdInteractiveAuthentication=no",
        "-o",
        "ForwardAgent=no",
        "--",
        node,
        child,
    ]
    verify_known_hosts = (
        "observed=$(/usr/bin/sudo -n /usr/bin/env -i PATH=/usr/bin:/bin "
        f"LC_ALL=C LANG=C /usr/bin/sha256sum -- {shlex.quote(NODE_KNOWN_HOSTS)}); "
        "observed=${observed%% *}; "
        f'/usr/bin/test "$observed" = {shlex.quote(known_hosts_sha256)}'
    )
    return verify_known_hosts + " && exec " + shlex.join(ssh)


READ_ONLY_BUNDLE_AUDIT = r"""
import base64, hashlib, json, os, stat, sys
directory = sys.argv[1]
expected = json.loads(base64.b64decode(sys.argv[2], validate=True))
status = os.lstat(directory)
if stat.S_ISLNK(status.st_mode) or not stat.S_ISDIR(status.st_mode):
    raise RuntimeError("bundle_directory_invalid")
names = sorted(os.listdir(directory))
if names != sorted(expected):
    raise RuntimeError("bundle_directory_not_closed")
observed = {}
for name, wanted in expected.items():
    path = os.path.join(directory, name)
    before = os.lstat(path)
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
        raise RuntimeError("bundle_member_invalid")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        opened = os.fstat(fd)
        digest = hashlib.sha256()
        size = 0
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
        after = os.fstat(fd)
    finally:
        os.close(fd)
    identity = (before.st_dev, before.st_ino, before.st_size)
    if (
        (opened.st_dev, opened.st_ino, opened.st_size) != identity
        or (after.st_dev, after.st_ino, after.st_size) != identity
    ):
        raise RuntimeError("bundle_member_changed")
    if size != before.st_size or digest.hexdigest() != wanted:
        raise RuntimeError("bundle_member_identity_differs")
    observed[name] = {
        "bytes": size, "sha256": digest.hexdigest(),
        "device": before.st_dev, "inode": before.st_ino,
    }
print(json.dumps({"directory": directory, "members": observed, "read_only": True}, sort_keys=True))
"""


READ_ONLY_LOCK_AUDIT = r"""
import base64, json, os, socket, stat, sys
requested = json.loads(base64.b64decode(sys.argv[1], validate=True))
expectation = sys.argv[2]
expected_node = sys.argv[3]
if expectation not in ("available", "held"):
    raise RuntimeError("bad_expectation")
if socket.gethostname().split(".")[0] != expected_node:
    raise RuntimeError("lock_audit_node_differs")
if not isinstance(requested, list) or any(
    not isinstance(item, dict) or set(item) != {"path", "resource"}
    for item in requested
):
    raise RuntimeError("lock_request_schema_differs")
lines = open("/proc/locks", "r", encoding="utf-8").read().splitlines()
records = []
for request in requested:
    path, resource = request["path"], request["resource"]
    before = os.lstat(path)
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
        raise RuntimeError("lock_path_invalid")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        opened = os.fstat(fd)
    finally:
        os.close(fd)
    if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
        raise RuntimeError("lock_identity_changed")
    key = "%02x:%02x:%d" % (os.major(before.st_dev), os.minor(before.st_dev), before.st_ino)
    held = any(len(line.split()) > 5 and line.split()[5].lower() == key.lower() for line in lines)
    if held != (expectation == "held"):
        raise RuntimeError("read_only_lock_state_differs")
    records.append({
        "schema": "stage1_v10k_preintent_lock_v1",
        "node": expected_node, "path": path, "resource": resource,
        "available": not held, "expected_available": expectation == "available",
        "owner": {"uid": before.st_uid, "gid": before.st_gid},
        "identity": {
            "device": before.st_dev, "inode": before.st_ino,
            "mode": stat.S_IMODE(before.st_mode), "size": before.st_size,
        },
        "read_only": True,
    })
print(json.dumps({
    "expectation": expectation, "records": records, "read_only": True,
}, sort_keys=True))
"""


READ_ONLY_NFS_PROOF_AUDIT = r"""
import base64, datetime, hashlib, json, os, stat, sys
path = sys.argv[1]
expected = json.loads(base64.b64decode(sys.argv[2], validate=True))
status = os.lstat(path)
if stat.S_ISLNK(status.st_mode) or not stat.S_ISREG(status.st_mode):
    raise RuntimeError("nfs_receipt_not_regular")
with open(path, "rb") as handle:
    raw = handle.read()
value = json.loads(raw)
if (
    not isinstance(value, dict)
    or set(value) != set(expected) | {"created_at_utc", "receipt_sha256"}
):
    raise RuntimeError("nfs_receipt_schema_differs")
created = datetime.datetime.fromisoformat(value["created_at_utc"].replace("Z", "+00:00"))
now = datetime.datetime.now(datetime.timezone.utc)
if (
    created.tzinfo is None
    or not datetime.timedelta(0) <= now - created <= datetime.timedelta(days=30)
):
    raise RuntimeError("nfs_receipt_not_fresh")
body = dict(value)
declared = body.pop("receipt_sha256")
canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
if declared != hashlib.sha256(canonical).hexdigest():
    raise RuntimeError("nfs_receipt_digest_differs")
for key, wanted in expected.items():
    if value.get(key) != wanted:
        raise RuntimeError("nfs_receipt_identity_differs:" + key)
print(json.dumps({"read_only": True, "receipt": value,
                  "file_sha256": hashlib.sha256(raw).hexdigest(),
                  "device": status.st_dev, "inode": status.st_ino}, sort_keys=True))
"""


READ_ONLY_EXACT_FILE_AUDIT = r"""
import hashlib, json, os, stat, sys
path, expected_sha256, expected_size = sys.argv[1], sys.argv[2], int(sys.argv[3])
before_path = os.lstat(path)
if stat.S_ISLNK(before_path.st_mode) or not stat.S_ISREG(before_path.st_mode):
    raise RuntimeError("exact_file_not_regular")
fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
try:
    before = os.fstat(fd)
    digest = hashlib.sha256()
    size = 0
    while True:
        chunk = os.read(fd, 1024 * 1024)
        if not chunk:
            break
        digest.update(chunk)
        size += len(chunk)
    after = os.fstat(fd)
finally:
    os.close(fd)
after_path = os.lstat(path)
identity = (before.st_dev, before.st_ino, before.st_mode, before.st_size)
if (
    identity != (after.st_dev, after.st_ino, after.st_mode, after.st_size)
    or identity != (
        before_path.st_dev, before_path.st_ino, before_path.st_mode, before_path.st_size
    )
    or identity != (
        after_path.st_dev, after_path.st_ino, after_path.st_mode, after_path.st_size
    )
    or size != expected_size
    or digest.hexdigest() != expected_sha256
):
    raise RuntimeError("exact_file_identity_differs")
print(json.dumps({
    "read_only": True, "path": path, "sha256": digest.hexdigest(),
    "size": size, "device": before.st_dev, "inode": before.st_ino,
}, sort_keys=True))
"""


READ_ONLY_SURFACE_SNAPSHOT = r"""
import hashlib, json, os, stat, sys
roots = json.loads(sys.argv[1])
records = []
def visit(path):
    try:
        item = os.lstat(path)
    except FileNotFoundError:
        records.append([path, "absent"])
        return
    if stat.S_ISLNK(item.st_mode):
        raise RuntimeError("snapshot_symlink")
    if stat.S_ISDIR(item.st_mode):
        records.append([path, "dir", item.st_dev, item.st_ino, item.st_mode])
        for name in sorted(os.listdir(path)):
            visit(os.path.join(path, name))
        return
    if not stat.S_ISREG(item.st_mode):
        raise RuntimeError("snapshot_nonregular")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        opened = os.fstat(fd)
        digest = hashlib.sha256()
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
        after = os.fstat(fd)
    finally:
        os.close(fd)
    identity = (item.st_dev, item.st_ino, item.st_size)
    if (
        (opened.st_dev, opened.st_ino, opened.st_size) != identity
        or (after.st_dev, after.st_ino, after.st_size) != identity
    ):
        raise RuntimeError("snapshot_file_changed")
    records.append([
        path, "file", item.st_dev, item.st_ino, item.st_mode,
        item.st_size, item.st_mtime_ns, digest.hexdigest(),
    ])
for root in roots:
    visit(root)
print(json.dumps({"records": records, "read_only": True}, sort_keys=True))
"""


@dataclass(frozen=True)
class DispatchRow:
    sequence: int
    prefix: str
    lower: Decimal
    upper: Decimal
    parent_prefix: str
    parent_json_sha256: str
    child_index: int
    cpu_count: int = 12
    tol: Decimal = Decimal("1e-9")
    residual_gate: Decimal = Decimal("1e-7")
    eligible_nodes: tuple[str, ...] = tuple(f"node{index:03d}" for index in range(1, 7))
    max_parallel_jobs: int = 6


DISPATCH_ROWS = tuple(
    DispatchRow(
        sequence=item[0],
        prefix=item[1],
        lower=Decimal(item[2]),
        upper=Decimal(item[3]),
        parent_prefix=item[4],
        parent_json_sha256=item[5],
        child_index=item[6],
        max_parallel_jobs=(3 if item[0] in {3, 5, 7} else 6),
    )
    for item in CONTRACT.ROW_IDENTITIES
)
V5_AMENDMENT = LOCAL_ROOT / "configs/stage1_v10k_parallel_recovery_v5_amendment_20260908.json"
TERMINAL_LEDGER = (
    LOCAL_ROOT / "logs/stage1_v10k_terminal_failure_reconciliation_"
    "all4_w10_10500000_10531250_recert_r2_v1.json"
)


def _canonical_repo_file(path: Path, label: str) -> Path:
    if path.is_symlink():
        raise SafetyError(f"{label} must not be a symlink")
    try:
        resolved = path.resolve(strict=True)
        resolved.relative_to(LOCAL_ROOT.resolve(strict=True))
    except (OSError, ValueError) as exc:
        raise SafetyError(f"{label} must be inside the canonical repo") from exc
    if not resolved.is_file():
        raise SafetyError(f"{label} must be a regular file")
    return resolved


def _load_reviewed_scientific_runtime_manifest() -> dict[str, Any]:
    """Validate the independently reviewed scientific-runtime identity record."""

    global _SCIENTIFIC_RUNTIME_MANIFEST_PAYLOAD
    _require_read_only_tool_pins()
    path = _canonical_repo_file(SCIENTIFIC_RUNTIME_MANIFEST, "scientific runtime manifest")
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != SCIENTIFIC_RUNTIME_MANIFEST_SHA256:
        raise SafetyError("scientific runtime manifest fingerprint differs")
    try:
        manifest = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise SafetyError("scientific runtime manifest is invalid JSON") from None
    expected_hosts = ["login", *V4._v3.ALL_NODES]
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
    expected_environment = {
        "HOME": "/home/zhengliang01",
        "USER": "zhengliang01",
        "LOGNAME": "zhengliang01",
        "PATH": "/usr/bin:/bin",
        "LC_ALL": "C",
        "LANG": "C",
        "DIRECT_EXECUTION_MODE": "guarded_direct_ssh",
        "PETSC_DIR": V4._v3.PETSC_DIR,
        "PETSC_ARCH": V4._v3.PETSC_ARCH,
        "SLEPC_DIR": V4._v3.SLEPC_DIR,
        "LD_LIBRARY_PATH": (
            f"{V4._v3.SLEPC_DIR}/{V4._v3.PETSC_ARCH}/lib:{V4._v3.PETSC_DIR}/{V4._v3.PETSC_ARCH}/lib"
        ),
        "MPICH_CC": "/usr/bin/gcc",
        "MPICH_CXX": "/usr/bin/g++",
        "MPICH_FC": "/usr/bin/gfortran",
        "OMP_NUM_THREADS": "12",
        "MKL_NUM_THREADS": "12",
        "OPENBLAS_NUM_THREADS": "12",
        "PYTHONOPTIMIZE": "0",
        "SENSINGCOMPRESS_REPO_ROOT": V4.REMOTE_ROOT,
    }
    if (
        not isinstance(manifest, dict)
        or set(manifest) != required_keys
        or manifest.get("schema") != "stage1_scientific_runtime_reviewed_v2"
        or manifest.get("human_review_approved") is not True
        or manifest.get("infrastructure_trust_root")
        != "authenticated_hpc_os_sshd_login_shell_standard_system_tools_v1"
        or manifest.get("observed_hosts") != expected_hosts
        or manifest.get("standard_library_root")
        != "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/lib/python3.10"
        or manifest.get("environment") != expected_environment
        or manifest.get("solver_sha256") != _V5_SOLVER_SHA256
        or re.fullmatch(r"[0-9a-f]{64}", str(manifest.get("collection_sha256", ""))) is None
        or CONTRACT.canonical_bytes(manifest) + b"\n" != payload
    ):
        raise SafetyError("scientific runtime manifest contract differs")
    python = manifest.get("python")
    if (
        not isinstance(python, dict)
        or set(python) != {"path", "realpath", "bytes", "sha256", "version"}
        or python.get("path") != V4._v3.REMOTE_PYTHON
        or python.get("realpath") != V4._v3.REMOTE_PYTHON
        or python.get("sha256") != REMOTE_PYTHON_SHA256
        or python.get("version") != REMOTE_PYTHON_VERSION
        or type(python.get("bytes")) is not int
        or python["bytes"] <= 0
    ):
        raise SafetyError("scientific runtime Python identity differs")
    paths = manifest.get("python_paths")
    site_packages = (
        "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/lib/python3.10/site-packages"
    )
    if (
        not isinstance(paths, list)
        or paths != sorted(set(paths))
        or site_packages not in paths
        or V4._v3.SLEPC_PYTHON not in paths
        or V4.REMOTE_ROOT not in paths
        or any(not isinstance(item, str) or not item.startswith("/") for item in paths)
    ):
        raise SafetyError("scientific runtime Python search path differs")
    modules = manifest.get("modules")
    if not isinstance(modules, dict) or set(modules) != {
        "numpy",
        "scipy",
        "petsc4py",
        "slepc4py",
    }:
        raise SafetyError("scientific runtime module set differs")
    for name, item in modules.items():
        if (
            not isinstance(item, dict)
            or set(item) != {"origin", "version"}
            or not isinstance(item.get("origin"), str)
            or not item["origin"].startswith("/")
            or not isinstance(item.get("version"), str)
            or not item["version"]
        ):
            raise SafetyError(f"scientific runtime module identity differs: {name}")
    if modules["numpy"]["version"] != _source_string_literal(
        _V5_RUNNER_SOURCE, "EXPECTED_NUMPY_VERSION"
    ):
        raise SafetyError("scientific runtime NumPy version differs")
    files = manifest.get("files")
    indexed: dict[str, dict[str, Any]] = {}
    roles: set[str] = set()
    if not isinstance(files, list) or not files:
        raise SafetyError("scientific runtime file closure is empty")
    for item in files:
        if (
            not isinstance(item, dict)
            or set(item) != {"path", "realpath", "bytes", "sha256", "roles"}
            or not isinstance(item.get("path"), str)
            or item.get("path") != item.get("realpath")
            or not item["path"].startswith("/")
            or item["path"] in indexed
            or type(item.get("bytes")) is not int
            or item["bytes"] < 0
            or re.fullmatch(r"[0-9a-f]{64}", str(item.get("sha256", ""))) is None
            or not isinstance(item.get("roles"), list)
            or item["roles"] != sorted(set(item["roles"]))
            or not item["roles"]
        ):
            raise SafetyError("scientific runtime file identity differs")
        indexed[item["path"]] = item
        roles.update(item["roles"])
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
    if not required_roles.issubset(roles):
        raise SafetyError("scientific runtime role closure is incomplete")
    for name, item in modules.items():
        if item["origin"] not in indexed:
            raise SafetyError(f"scientific runtime module origin is not closed: {name}")
    native = manifest.get("native_dependencies")
    native_roles = {
        "petsc": "petsc_native",
        "slepc": "slepc_native",
        "mpi": "mpi_native",
        "blas_lapack": "blas_lapack_native",
    }
    if not isinstance(native, dict) or set(native) != set(native_roles):
        raise SafetyError("scientific runtime native dependency schema differs")
    for group, members in native.items():
        if (
            not isinstance(members, list)
            or members != sorted(set(members))
            or not members
            or any(
                path not in indexed or native_roles[group] not in indexed[path]["roles"]
                for path in members
            )
        ):
            raise SafetyError(f"scientific runtime native closure differs: {group}")
    roots = manifest.get("non_system_roots")
    required_roots = {
        "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310",
        V4._v3.PETSC_DIR,
        V4._v3.SLEPC_DIR,
        V4._v3.SLEPC_PYTHON,
        V4.REMOTE_ROOT,
    }
    if (
        not isinstance(roots, list)
        or roots != sorted(set(roots))
        or not required_roots.issubset(roots)
    ):
        raise SafetyError("scientific runtime non-system roots differ")
    expected_components = {
        f"{site_packages}/numpy/__init__.py": "EXPECTED_NUMPY_INIT_SHA256",
        f"{site_packages}/numpy-2.1.3.dist-info/METADATA": "EXPECTED_NUMPY_METADATA_SHA256",
        f"{site_packages}/numpy-2.1.3.dist-info/RECORD": "EXPECTED_NUMPY_RECORD_SHA256",
        f"{V4._v3.PETSC_DIR}/include/petscversion.h": "EXPECTED_PETSC_VERSION_HEADER_SHA256",
        f"{V4._v3.SLEPC_DIR}/include/slepcversion.h": "EXPECTED_SLEPC_VERSION_HEADER_SHA256",
        f"{V4._v3.SLEPC_PYTHON}/slepc4py/__init__.py": "EXPECTED_SLEPC4PY_INIT_SHA256",
    }
    for component, literal in expected_components.items():
        expected = _source_string_literal(_V5_RUNNER_SOURCE, literal)
        if (
            re.fullmatch(r"[0-9a-f]{64}", expected) is None
            or indexed.get(component, {}).get("sha256") != expected
        ):
            raise SafetyError(f"scientific runtime component identity differs: {component}")
    _SCIENTIFIC_RUNTIME_MANIFEST_PAYLOAD = payload
    return manifest


def _runtime_smoke_command(node: str, manifest: dict[str, Any], manifest_path: str) -> str:
    """Build the same clean shell/Python closure used by the real solver."""

    if node not in V4._v3.ALL_NODES:
        raise SafetyError("runtime smoke node is invalid")
    if not _SCIENTIFIC_RUNTIME_MANIFEST_PAYLOAD:
        raise SafetyError("runtime smoke lacks the reviewed manifest bytes")
    files = sorted(manifest["files"], key=lambda item: item["path"])
    closure = [(item["path"], item["sha256"]) for item in files]
    if len({path for path, _digest in closure}) != len(closure):
        raise SafetyError("runtime smoke file closure contains duplicate paths")
    solver_path = posixpath.join(
        V4.REMOTE_ROOT,
        "scripts/revision/stage1_slepc_spectrum_slice.py",
    )
    python_arguments = [
        "-I",
        "-B",
        "-S",
        "-u",
        "-c",
        _SEALED_RUNTIME_DRIVER,
        "smoke",
        manifest_path,
        SCIENTIFIC_RUNTIME_MANIFEST_SHA256,
        node,
        solver_path,
        _V5_SOLVER_SHA256,
    ]
    closure.insert(0, (manifest_path, SCIENTIFIC_RUNTIME_MANIFEST_SHA256))
    verifier_arguments: list[str] = [str(len(closure))]
    for path, digest in closure:
        verifier_arguments.extend((path, digest))
    verifier_arguments.extend(
        (
            V4._v3.REMOTE_PYTHON,
            REMOTE_PYTHON_SHA256,
            *python_arguments,
        )
    )
    environment = manifest["environment"]
    command = [
        "/usr/bin/nice",
        "-n",
        "5",
        "/usr/bin/taskset",
        "-c",
        "0",
        "/usr/bin/time",
        "-v",
        "-o",
        "/dev/null",
        "/usr/bin/env",
        "-i",
        *(f"{key}={value}" for key, value in sorted(environment.items())),
        BASH_PATH,
        "--noprofile",
        "--norc",
        "-c",
        _SEALED_RUNTIME_FILE_VERIFIER,
        "stage1-v5-runtime-smoke",
        *verifier_arguments,
    ]
    rendered = shlex.join(command)
    if len(rendered.encode("utf-8")) > 1_500_000:
        raise SafetyError("runtime smoke argv exceeds the reviewed ARG_MAX budget")
    return rendered


def _formal_runtime_smoke_all_nodes(manifest: dict[str, Any]) -> str:
    """Run one stdout-only import/maps proof per node before any durable claim."""

    global _RUNTIME_SMOKE_MANIFEST_SHA256
    _node_hostkey_context()
    observations: list[dict[str, Any]] = []
    with _SecureNodeSession() as session:
        bundle = _v5_local_bundle()
        bundle_dir, _expected = _read_only_install_bundle(session, bundle)
        manifest_path = posixpath.join(bundle_dir, _SCIENTIFIC_RUNTIME_MANIFEST_BUNDLE_NAME)
        for node in V4._v3.ALL_NODES:
            command = _runtime_smoke_command(node, manifest, manifest_path)
            result = session.node(node, command, timeout=900).require(
                f"sealed scientific runtime import smoke on {node}"
            )
            record = V4._v3.json_output(result.stdout, f"runtime smoke {node}")
            if (
                not isinstance(record, dict)
                or record.get("schema") != "stage1_scientific_runtime_smoke_v2"
                or record.get("node") != node
                or record.get("manifest_sha256") != SCIENTIFIC_RUNTIME_MANIFEST_SHA256
                or record.get("read_only") is not True
                or record.get("imports") != ["numpy", "petsc4py", "scipy", "slepc4py"]
                or record.get("mapped_native") != manifest["native_dependencies"]
            ):
                raise SafetyError(f"scientific runtime smoke identity differs on {node}")
            observations.append(record)
    digest = hashlib.sha256(CONTRACT.canonical_bytes(observations)).hexdigest()
    _RUNTIME_SMOKE_MANIFEST_SHA256 = SCIENTIFIC_RUNTIME_MANIFEST_SHA256
    return digest


def _supersedes_lineage() -> dict[str, Any]:
    if CURRENT_ROW is None:
        raise SafetyError("current v5 pilot row is not configured")
    return CONTRACT.expected_lineage_for(CURRENT_ROW)


def configure_contract(args: argparse.Namespace) -> None:
    global CURRENT_ROW, CURRENT_DISPOSITION, CURRENT_RECOVERY_DEPTH
    global TRANSITION_EVIDENCE_PATH, TRANSITION_EVIDENCE_SHA256
    global TRANSITION_ID, TRANSITION_GENERATION, TRANSITION_EVIDENCE
    global CURRENT_RUNTIME_LINEAGE

    try:
        lower = Decimal(str(args.lower))
        upper = Decimal(str(args.upper))
    except InvalidOperation as exc:
        raise SafetyError("interval endpoints are invalid") from exc
    matches = [row for row in DISPATCH_ROWS if row.prefix == args.prefix]
    if len(matches) != 1 or matches[0].sequence == 1:
        raise SafetyError("v5 dispatcher target is not one exact effective nonlegacy row")
    target = matches[0]
    if (lower, upper) != (target.lower, target.upper):
        raise SafetyError("v5 pilot interval differs")
    if target.sequence == 3:
        recovery = (
            CONTRACT.FAILED_PREFIX,
            CONTRACT.FAILED_RUN_ID,
            CONTRACT.FAILED_TRANSITION_ID,
            CONTRACT.FAILED_DISPOSITION,
            1,
        )
    elif target.sequence == 5:
        recovery = (
            CONTRACT.CONSUMED_PREFIX,
            CONTRACT.CONSUMED_RUN_ID,
            CONTRACT.CONSUMED_TRANSITION_ID,
            CONTRACT.CONSUMED_DISPOSITION,
            1,
        )
    else:
        recovery = (
            f"fresh_parent:{target.parent_prefix}",
            "not_applicable_fresh_child",
            "not_applicable_fresh_child",
            "fresh_base_child",
            0,
        )
    exact = {
        "batch_id": CONTRACT.BATCH_ID,
        "recovery_of_prefix": recovery[0],
        "recovery_of_run_id": recovery[1],
        "recovery_of_transition_id": recovery[2],
        "recovery_disposition": recovery[3],
        "recovery_depth": recovery[4],
        "recovery_amendment_sha256": CONTRACT.V5_AMENDMENT_SHA256,
        "terminal_reconciliation_ledger_sha256": CONTRACT.TERMINAL_LEDGER_SHA256,
    }
    if any(getattr(args, key, None) != value for key, value in exact.items()):
        raise SafetyError("v5 pilot CLI identity differs")
    if args.recovery_amendment_json.resolve(strict=False) != V5_AMENDMENT.resolve(strict=False):
        raise SafetyError("v5 amendment path differs")
    if args.terminal_reconciliation_ledger.resolve(strict=False) != TERMINAL_LEDGER.resolve(
        strict=False
    ):
        raise SafetyError("terminal reconciliation ledger path differs")
    if not (
        target.cpu_count == 12
        and target.tol == Decimal("1e-9")
        and target.residual_gate == Decimal("1e-7")
        and target.eligible_nodes == tuple(f"node{index:03d}" for index in range(1, 7))
        and target.max_parallel_jobs in {3, 6}
    ):
        raise SafetyError("effective v5 target resource/scientific contract differs")

    # Keep v4's certified claim-only closure configured for its global audits.
    V4.RECOVERY_CONTRACT = V4.load_recovery_contract(
        V4.RECOVERY_AMENDMENT,
        V4.RECOVERY_AMENDMENT_SHA256,
        V4.CLAIM_ONLY_RECONCILIATION,
        V4.CLAIM_ONLY_RECONCILIATION_SHA256,
    )
    CURRENT_ROW = target
    CURRENT_DISPOSITION = str(recovery[3])
    CURRENT_RECOVERY_DEPTH = int(recovery[4])
    V4.PREFIX = target.prefix
    V4.LOWER = float(lower)
    V4.UPPER = float(upper)
    V4.RECOVERY_OF_PREFIX = str(recovery[0])
    V4.RECOVERY_OF_RUN_ID = str(recovery[1])
    V4.RECOVERY_OF_TRANSITION_ID = str(recovery[2])
    V4.BATCH_ID = CONTRACT.BATCH_ID
    V4.MAX_CONCURRENT_EXECUTIONS = (
        CONTRACT.PILOT_CAPACITY if target.sequence in {3, 5, 7} else CONTRACT.POST_PILOT_CAPACITY
    )
    V4._sync_v3_contract()

    TRANSITION_EVIDENCE_PATH = None
    TRANSITION_EVIDENCE_SHA256 = ""
    TRANSITION_ID = ""
    TRANSITION_GENERATION = 0
    TRANSITION_EVIDENCE = {}
    CURRENT_RUNTIME_LINEAGE = CONTRACT.runtime_lineage_for(target, V4.MAX_CONCURRENT_EXECUTIONS)


def load_transition_context(evidence_path: Path, expected_sha256: str) -> dict[str, Any]:
    if re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is None:
        raise SafetyError("transition evidence SHA256 is invalid")
    resolved = _canonical_repo_file(evidence_path, "transition evidence")
    before = resolved.read_bytes()
    if hashlib.sha256(before).hexdigest() != expected_sha256:
        raise SafetyError("transition evidence fingerprint differs")
    try:
        parsed = json.loads(before)
    except (UnicodeDecodeError, ValueError) as exc:
        raise SafetyError("transition evidence is invalid JSON") from exc
    if not isinstance(parsed, dict):
        raise SafetyError("transition evidence root is not an object")
    if resolved.read_bytes() != before:
        raise SafetyError("transition evidence changed while validated")
    if CURRENT_ROW is None:
        raise SafetyError("configured v5 row is absent")
    fixed = {
        "schema": "stage1_v10k_parallel_v5_evidence_v1",
        "batch_id": CONTRACT.BATCH_ID,
        "base_batch_id": CONTRACT.BASE_BATCH_ID,
        "batch_csv_sha256": CONTRACT.BASE_BATCH_SHA256,
        "v5_recovery_amendment_sha256": CONTRACT.V5_AMENDMENT_SHA256,
        "terminal_reconciliation_ledger_sha256": CONTRACT.TERMINAL_LEDGER_SHA256,
    }
    if any(parsed.get(key) != value for key, value in fixed.items()):
        raise SafetyError("transition evidence fixed contract differs")
    generated_at = parsed.get("generated_at_utc")
    generated = _parse_canonical_utc(generated_at, "transition evidence timestamp")
    now = datetime.now(UTC)
    if generated > now + timedelta(minutes=1) or now - generated > timedelta(minutes=15):
        raise SafetyError("transition evidence is future-dated or stale")
    generation = parsed.get("generation")
    if type(generation) is not int or generation <= 0:
        raise SafetyError("transition evidence generation is invalid")
    collector = parsed.get("collector")
    snapshot_sha256 = collector.get("snapshot_sha256") if isinstance(collector, Mapping) else None
    if (
        not isinstance(snapshot_sha256, str)
        or re.fullmatch(r"[0-9a-f]{64}", snapshot_sha256) is None
    ):
        raise SafetyError("transition snapshot fingerprint is invalid")
    transition = parsed.get("transition")
    if not isinstance(transition, Mapping):
        raise SafetyError("single-use transition is absent")
    capacity = transition.get("maximum_concurrent_executions")
    expected_capacity = (
        CONTRACT.PILOT_CAPACITY
        if CURRENT_ROW.sequence in {3, 5, 7}
        else CONTRACT.POST_PILOT_CAPACITY
    )
    if capacity != expected_capacity:
        raise SafetyError("v5 transition capacity differs")
    derivation = CONTRACT.transition_derivation(
        snapshot_sha256=snapshot_sha256,
        generation=generation,
        row=CURRENT_ROW,
    )
    transition_id = CONTRACT.transition_id_for(derivation)
    runtime_lineage = CONTRACT.runtime_lineage_for(CURRENT_ROW, capacity)
    exact_transition = {
        "transition_id": transition_id,
        "state": "approved_once",
        "batch_id": CONTRACT.BATCH_ID,
        "base_batch_id": CONTRACT.BASE_BATCH_ID,
        "batch_csv_sha256": CONTRACT.BASE_BATCH_SHA256,
        "v5_recovery_amendment_sha256": CONTRACT.V5_AMENDMENT_SHA256,
        "terminal_reconciliation_ledger_sha256": CONTRACT.TERMINAL_LEDGER_SHA256,
        "evidence_generation": generation,
        "prefix": CURRENT_ROW.prefix,
        "interval": [str(CURRENT_ROW.lower), str(CURRENT_ROW.upper)],
        "unknown_active": False,
        "single_use": True,
        "consumed": False,
        "launch_attempts": 0,
        "automatic_retry": False,
        "supersedes": CONTRACT.expected_lineage_for(CURRENT_ROW),
        "maximum_concurrent_executions": capacity,
        "runtime_lineage": runtime_lineage,
        "derivation": derivation,
    }
    if set(transition) != set(exact_transition) or any(
        transition.get(key) != value for key, value in exact_transition.items()
    ):
        raise SafetyError("transition exact identity or canonical derivation differs")
    runs = parsed.get("runs")
    if not isinstance(runs, Mapping) or CURRENT_ROW.prefix in runs:
        raise SafetyError("selected prefix is already consumed or run evidence is invalid")
    release = parsed.get("pilot_release")
    released = isinstance(release, Mapping) and release.get("approved") is True
    if (capacity == CONTRACT.POST_PILOT_CAPACITY) is not released:
        raise SafetyError("transition capacity and pilot release differ")
    return {
        "path": resolved,
        "sha256": expected_sha256,
        "transition_id": transition_id,
        "generation": generation,
        "capacity": capacity,
        "evidence": dict(parsed),
        "selected_sequence": CURRENT_ROW.sequence,
        "runtime_lineage": runtime_lineage,
    }


def configure_transition_context(context: Mapping[str, Any]) -> None:
    global TRANSITION_EVIDENCE_PATH, TRANSITION_EVIDENCE_SHA256
    global TRANSITION_ID, TRANSITION_GENERATION, TRANSITION_EVIDENCE
    global CURRENT_RUNTIME_LINEAGE

    TRANSITION_EVIDENCE_PATH = Path(str(context["path"]))
    TRANSITION_EVIDENCE_SHA256 = str(context["sha256"])
    TRANSITION_ID = str(context["transition_id"])
    TRANSITION_GENERATION = int(context["generation"])
    TRANSITION_EVIDENCE = dict(context["evidence"])
    CURRENT_RUNTIME_LINEAGE = dict(context["runtime_lineage"])
    V4.TRANSITION_EVIDENCE_PATH = TRANSITION_EVIDENCE_PATH
    V4.TRANSITION_EVIDENCE_SHA256 = TRANSITION_EVIDENCE_SHA256
    V4.TRANSITION_ID = TRANSITION_ID
    V4.TRANSITION_GENERATION = TRANSITION_GENERATION
    V4.TRANSITION_EVIDENCE = dict(TRANSITION_EVIDENCE)
    V4.MAX_CONCURRENT_EXECUTIONS = int(context["capacity"])
    V4._sync_v3_contract()


def revalidate_transition_context() -> dict[str, Any]:
    if TRANSITION_EVIDENCE_PATH is None:
        raise SafetyError("transition context is absent")
    fresh = load_transition_context(TRANSITION_EVIDENCE_PATH, TRANSITION_EVIDENCE_SHA256)
    expected = (
        TRANSITION_ID,
        TRANSITION_GENERATION,
        V4.MAX_CONCURRENT_EXECUTIONS,
        TRANSITION_EVIDENCE,
        CURRENT_RUNTIME_LINEAGE,
    )
    actual = (
        fresh["transition_id"],
        fresh["generation"],
        fresh["capacity"],
        fresh["evidence"],
        fresh["runtime_lineage"],
    )
    if actual != expected:
        raise SafetyError("transition context changed after initial validation")
    return fresh


def _invocation_row_identity(row: Any) -> dict[str, Any]:
    path = _canonical_repo_file(V4.APPROVED_BATCH, "approved batch CSV")
    descriptor = os.open(
        path,
        os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0),
    )
    try:
        before = os.fstat(descriptor)
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    raw = b"".join(chunks)
    if (
        not stat.S_ISREG(before.st_mode)
        or (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or hashlib.sha256(raw).hexdigest() != CONTRACT.BASE_BATCH_SHA256
    ):
        raise SafetyError("approved batch CSV stable identity differs")
    records = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")))
    matches = [item for item in records if int(item["sequence"]) == row.sequence]
    if len(matches) != 1:
        raise SafetyError("approved batch row is not unique")
    item = matches[0]
    prefix = item["proposed_prefix"]
    role = item["execution_role"]
    depends = item["depends_on"]
    if row.sequence == 3:
        prefix = CONTRACT.RECOVERY_PREFIX
        role = "parallel_v5_pilot_slot1_recovery"
    elif row.sequence == 4:
        depends = f"{CONTRACT.RECOVERY_PREFIX}:child_pass_and_boundary_review"
    elif row.sequence == 5:
        prefix = CONTRACT.SLOT2_PREFIX
        role = "parallel_v3_pilot_slot2_recovery"
        depends = (
            f"active_legacy_terminal_evidence|{CONTRACT.RECOVERY_PREFIX}:first_heartbeat_verified"
        )
    elif row.sequence == 6:
        depends = f"{CONTRACT.SLOT2_PREFIX}:child_pass_and_boundary_review"
    elif row.sequence == 7:
        depends = (
            f"active_legacy_terminal_evidence|{CONTRACT.SLOT2_PREFIX}:first_heartbeat_verified"
        )
    identity = {
        "sequence": int(item["sequence"]),
        "phase": item["phase"],
        "parent_prefix": item["parent_prefix"],
        "parent_interval": [
            str(Decimal(item["parent_lower"])),
            str(Decimal(item["parent_upper"])),
        ],
        "parent_json_sha256": item["parent_json_sha256"],
        "child_index": int(item["child_index"]),
        "interval": [str(Decimal(item["lower"])), str(Decimal(item["upper"]))],
        "width": str(Decimal(item["width"])),
        "execution_role": role,
        "depends_on": depends,
        "eligible_nodes": item["eligible_nodes"].split("|"),
        "max_parallel_jobs": int(item["max_parallel_jobs"]),
        "cpu_count": int(item["cpu_count"]),
        "tol": str(Decimal(item["tol"])),
        "residual_gate": str(Decimal(item["residual_gate"])),
    }
    expected_contract = CONTRACT.row_identity(row)
    if {
        "sequence": identity["sequence"],
        "prefix": prefix,
        "lower": identity["interval"][0],
        "upper": identity["interval"][1],
        "parent_prefix": identity["parent_prefix"],
        "parent_json_sha256": identity["parent_json_sha256"],
        "child_index": identity["child_index"],
    } != expected_contract:
        raise SafetyError("approved batch row differs from the pure v5 contract")
    return identity


def consume_coordinator_invocation_claim(payload_arguments: list[str]) -> dict[str, Any]:
    """Validate and consume the coordinator's one-use local authorization."""

    if not CURRENT_ROW or not TRANSITION_ID or not TRANSITION_EVIDENCE_SHA256:
        raise SafetyError("formal invocation context is incomplete")
    root = LOCAL_ROOT.resolve(strict=True)
    parent = INVOCATION_CLAIM_DIR.resolve(strict=True)
    if (
        parent.parent.resolve(strict=True) != (root / "logs").resolve(strict=True)
        or parent.is_symlink()
        or not parent.is_dir()
    ):
        raise SafetyError("coordinator invocation-claim directory is unsafe")
    claim_path = parent / f"{TRANSITION_ID}.json"
    if claim_path.is_symlink() or claim_path.parent != parent:
        raise SafetyError("coordinator invocation-claim path is unsafe")
    descriptor = os.open(
        claim_path,
        os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0),
    )
    try:
        before = os.fstat(descriptor)
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    raw = b"".join(chunks)
    if (
        not stat.S_ISREG(before.st_mode)
        or (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(raw) != before.st_size
    ):
        raise SafetyError("coordinator invocation claim changed during stable read")
    try:
        claim = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise SafetyError("coordinator invocation claim is invalid JSON") from None
    if not isinstance(claim, dict) or CONTRACT.canonical_bytes(claim) + b"\n" != raw:
        raise SafetyError("coordinator invocation claim is not canonical")
    marker = _SECURE_RUNTIME
    dispatcher_sha256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    created_text = claim.get("created_at_utc")
    if (
        not isinstance(created_text, str)
        or re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
            created_text,
        )
        is None
    ):
        raise SafetyError("coordinator invocation-claim timestamp is not canonical UTC")
    created = datetime.strptime(created_text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    age = datetime.now(UTC) - created
    expected = {
        "schema": "stage1_v10k_parallel_v5_launch_invocation_claim_v1",
        "state": "INVOCATION_CLAIMED",
        "transition_id": TRANSITION_ID,
        "transition_evidence_sha256": TRANSITION_EVIDENCE_SHA256,
        "prefix": V4.PREFIX,
        "selected_row": _invocation_row_identity(CURRENT_ROW),
        "supersedes": _supersedes_lineage(),
        "runtime_lineage": CURRENT_RUNTIME_LINEAGE,
        "maximum_concurrent_executions": V4.MAX_CONCURRENT_EXECUTIONS,
        "dispatcher_payload_argv_sha256": hashlib.sha256(
            CONTRACT.canonical_bytes(payload_arguments)
        ).hexdigest(),
        "bootstrap_sha256": getattr(marker, "bootstrap_sha256", None),
        "dispatcher_sha256": dispatcher_sha256,
        "automatic_retry_forbidden": True,
        "fresh_transition_required_after_any_outcome": True,
    }
    if (
        set(claim)
        != set(expected)
        | {"created_at_utc", "attempt_uuid", "canonical_argv_sha256", "coordinator_sha256"}
        or not timedelta(0) <= age <= timedelta(minutes=15)
        or not re.fullmatch(r"[0-9a-f]{32}", str(claim.get("attempt_uuid", "")))
        or not re.fullmatch(r"[0-9a-f]{64}", str(claim.get("canonical_argv_sha256", "")))
        or not re.fullmatch(r"[0-9a-f]{64}", str(claim.get("coordinator_sha256", "")))
        or any(claim.get(key) != value for key, value in expected.items())
    ):
        raise SafetyError("coordinator invocation claim identity differs")
    consumed = parent / f"{TRANSITION_ID}.dispatcher-consumed.json"
    record = {
        "schema": "stage1_v10k_parallel_v5_dispatcher_invocation_consumed_v1",
        "state": "DISPATCHER_INVOCATION_CONSUMED",
        "consumed_at_utc": _canonical_utc_now(),
        "transition_id": TRANSITION_ID,
        "claim_sha256": hashlib.sha256(raw).hexdigest(),
        "dispatcher_payload_argv_sha256": expected["dispatcher_payload_argv_sha256"],
        "automatic_retry_forbidden": True,
    }
    encoded = CONTRACT.canonical_bytes(record) + b"\n"
    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
    )
    try:
        output = os.open(consumed, flags, 0o440)
    except FileExistsError:
        raise SafetyError(
            "dispatcher invocation was already consumed; retry is forbidden"
        ) from None
    try:
        if os.write(output, encoded) != len(encoded):
            raise SafetyError("dispatcher invocation-consumption write was incomplete")
        os.fsync(output)
    finally:
        os.close(output)
    return record


_BASE_BUILD_RUNNER_ARGUMENTS = V4._v3.build_runner_arguments
_BASE_TRANSITION_CLAIM_PAYLOAD = V4.transition_claim_payload
_BASE_LOCAL_BUNDLE = V4._v3.local_bundle


def _v5_local_bundle() -> Any:
    """Add the exact reviewed runtime manifest to the immutable science bundle."""

    manifest = _load_reviewed_scientific_runtime_manifest()
    del manifest
    if not _SCIENTIFIC_RUNTIME_MANIFEST_PAYLOAD:
        raise SafetyError("reviewed scientific runtime payload is unavailable")
    base = _BASE_LOCAL_BUNDLE()
    name = _source_string_literal(_V5_RUNNER_SOURCE, "SCIENTIFIC_RUNTIME_MANIFEST_BUNDLE_NAME")
    member = V4._v3.Member(
        name,
        _SCIENTIFIC_RUNTIME_MANIFEST_PAYLOAD,
        SCIENTIFIC_RUNTIME_MANIFEST_SHA256,
    )
    members = (*base.members, member)
    manifest_payload = json.dumps(
        [{"name": item.name, "sha256": item.sha256} for item in members],
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return V4._v3.Bundle(
        members,
        hashlib.sha256(manifest_payload).hexdigest(),
        base.runner_sha256,
        base.solver_sha256,
    )


def _v5_build_runner_arguments(*args: Any, **kwargs: Any) -> list[str]:
    _require_read_only_tool_pins()
    if not CURRENT_RUNTIME_LINEAGE:
        raise SafetyError("v5 runtime lineage is absent before runner construction")
    base_arguments = list(_BASE_BUILD_RUNNER_ARGUMENTS(*args, **kwargs))
    if base_arguments[:2] != [V4._v3.REMOTE_PYTHON, "-u"]:
        raise SafetyError("base runner interpreter arguments differ")
    user = V4._v3.HPC[2]
    arguments = _infrastructure_verified_exec_arguments(
        V4._v3.REMOTE_PYTHON,
        REMOTE_PYTHON_SHA256,
        ["-I", "-B", "-S", "-u", *base_arguments[2:]],
        environment={
            "HOME": f"/home/{user}",
            "USER": user,
            "LOGNAME": user,
            "PATH": "/usr/bin:/bin",
            "LC_ALL": "C",
            "LANG": "C",
            "DIRECT_EXECUTION_MODE": "guarded_direct_ssh",
        },
    )
    payload = CONTRACT.canonical_bytes(CURRENT_RUNTIME_LINEAGE)
    arguments.extend(
        [
            "--launch-intent-sha256",
            LAUNCH_INTENT_SHA256_PLACEHOLDER,
            "--v5-lineage-base64",
            base64.b64encode(payload).decode("ascii"),
            "--v5-lineage-sha256",
            hashlib.sha256(payload).hexdigest(),
        ]
    )
    return arguments


def _v5_transition_claim_payload(*args: Any, **kwargs: Any) -> dict[str, Any]:
    if not CURRENT_RUNTIME_LINEAGE:
        raise SafetyError("v5 runtime lineage is absent before claim construction")
    payload = dict(_BASE_TRANSITION_CLAIM_PAYLOAD(*args, **kwargs))
    # The frozen v3 producer uses a filename-oriented compact clock.  Replace it
    # before these bytes can be durably consumed, and validate the same grammar
    # used by the intent and runner TTL checks.
    payload["claimed_at_utc"] = _canonical_utc_now()
    _parse_canonical_utc(payload["claimed_at_utc"], "transition claim timestamp")
    payload["lineage_contract"] = dict(CURRENT_RUNTIME_LINEAGE)
    return payload


def _strict_preintent_cpu_state(
    value: dict[str, Any], node: str, cpus: tuple[int, ...]
) -> dict[str, Any]:
    expected_keys = {
        "selected_cpus",
        "logical_mean_busy",
        "logical_max_busy",
        "physical_core_mean_of_max",
        "physical_core_max_of_max",
        "load_1m",
        "logical_cpus",
    }
    if set(value) != expected_keys or value.get("selected_cpus") != list(cpus):
        raise SafetyError("pre-intent CPU evidence schema or CPU set differs")
    if type(value.get("logical_cpus")) is not int or value["logical_cpus"] <= max(cpus):
        raise SafetyError("pre-intent CPU logical capacity differs")
    for key in (
        "logical_mean_busy",
        "logical_max_busy",
        "physical_core_mean_of_max",
        "physical_core_max_of_max",
    ):
        number = value.get(key)
        if not isinstance(number, int | float) or not math.isfinite(number) or not 0 <= number <= 1:
            raise SafetyError(f"pre-intent CPU metric differs: {key}")
    load = value.get("load_1m")
    if not isinstance(load, int | float) or not math.isfinite(load) or load < 0:
        raise SafetyError("pre-intent node load differs")
    return {
        "schema": "stage1_v10k_preintent_cpu_v1",
        "node": node,
        **value,
    }


def _strict_preintent_lock_state(
    records: list[dict[str, Any]], node: str, cpus: tuple[int, ...]
) -> list[dict[str, Any]]:
    expected_paths = [V4._v3.GLOBAL_LOCK] + [
        posixpath.join(
            V4.REMOTE_ROOT,
            ".direct_locks/resources",
            f"{node}.cpu{cpu:03d}.lock",
        )
        for cpu in cpus
    ]
    if len(records) != 13 or [record.get("path") for record in records] != expected_paths:
        raise SafetyError("pre-intent 13-lock path set differs")
    required = {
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
    for index, record in enumerate(records):
        expected_resource = "global_v10k" if index == 0 else f"{node}.cpu{cpus[index - 1]:03d}"
        if (
            set(record) != required
            or record.get("schema") != "stage1_v10k_preintent_lock_v1"
            or record.get("node") != node
            or record.get("resource") != expected_resource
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
            raise SafetyError(f"pre-intent lock evidence differs at index {index}")
    return records


def _v5_create_launch_intent(
    session: Any,
    node: str,
    cpus: tuple[int, ...],
    run_id: str,
    bundle: Any,
    launch_script_sha256: str,
    preintent_cpu_state: dict[str, Any],
    preintent_lock_state: list[dict[str, Any]],
    transition_claim: dict[str, Any],
) -> dict[str, Any]:
    """Create the v4 intent with one exact, non-ambiguous v5 lineage object."""

    if not CURRENT_RUNTIME_LINEAGE:
        raise SafetyError("v5 runtime lineage is absent before intent construction")
    claim_payload = transition_claim.get("payload")
    if (
        not isinstance(claim_payload, dict)
        or claim_payload.get("lineage_contract") != CURRENT_RUNTIME_LINEAGE
        or claim_payload.get("supersedes") != _supersedes_lineage()
        or claim_payload.get("dispatcher_control_protocol") != DISPATCHER_CONTROL_PROTOCOL
    ):
        raise SafetyError("transition claim does not carry exact v5 lineage")
    path = posixpath.join(
        V4.REMOTE_ROOT,
        ".direct_launch_intents/stage1_v10k",
        f"{V4.PREFIX}.json",
    )
    strict_cpu_state = _strict_preintent_cpu_state(preintent_cpu_state, node, cpus)
    strict_lock_state = _strict_preintent_lock_state(preintent_lock_state, node, cpus)
    payload = {
        "state": "LAUNCH_INTENT",
        "created_at_utc": _canonical_utc_now(),
        "run_id": run_id,
        "recovery_of_prefix": V4.RECOVERY_OF_PREFIX,
        "recovery_of_run_id": V4.RECOVERY_OF_RUN_ID,
        "recovery_of_transition_id": V4.RECOVERY_OF_TRANSITION_ID,
        "recovery_disposition": V4.RECOVERY_DISPOSITION,
        "recovery_depth": V4.RECOVERY_DEPTH,
        "recovery_amendment_sha256": V4.RECOVERY_AMENDMENT_SHA256,
        "claim_only_reconciliation_ledger_sha256": (V4.CLAIM_ONLY_RECONCILIATION_SHA256),
        "dispatcher_control_protocol": V4.DISPATCHER_CONTROL_PROTOCOL,
        "supersedes": _supersedes_lineage(),
        "lineage_contract": dict(CURRENT_RUNTIME_LINEAGE),
        "batch_id": V4.BATCH_ID,
        "approved_batch_sha256": V4.APPROVED_BATCH_SHA256,
        "transition_id": V4.TRANSITION_ID,
        "transition_evidence_sha256": V4.TRANSITION_EVIDENCE_SHA256,
        "transition_generation": V4.TRANSITION_GENERATION,
        "transition_claim_path": transition_claim["path"],
        "transition_claim_prefix_index_path": transition_claim["prefix_index_path"],
        "transition_claim_payload_sha256": transition_claim["payload_sha256"],
        "execution_policy": V4.EXECUTION_POLICY,
        "execution_protocol": V4.EXECUTION_PROTOCOL,
        "resource_lock_protocol": V4.RESOURCE_LOCK_PROTOCOL,
        "maximum_concurrent_executions": V4.MAX_CONCURRENT_EXECUTIONS,
        "prefix": V4.PREFIX,
        "interval": [V4.LOWER, V4.UPPER],
        "node": node,
        "cpu_set": list(cpus),
        "runner_sha256": bundle.runner_sha256,
        "solver_sha256": bundle.solver_sha256,
        "bundle_manifest_sha256": bundle.manifest_sha256,
        "scientific_runtime_manifest_sha256": SCIENTIFIC_RUNTIME_MANIFEST_SHA256,
        "launch_script_sha256": launch_script_sha256,
        "preintent_cpu_state": strict_cpu_state,
        "automatic_retry_forbidden": True,
        "preintent_lock_state": strict_lock_state,
        "selection_policy": V4._v3.SELECTION_POLICY,
    }
    _parse_canonical_utc(payload["created_at_utc"], "launch-intent timestamp")
    payload["launch_intent_canonical_body_sha256"] = hashlib.sha256(
        CONTRACT.canonical_bytes(payload)
    ).hexdigest()
    intent_bytes = CONTRACT.canonical_bytes(payload) + b"\n"
    encoded = base64.b64encode(intent_bytes).decode("ascii")
    result = session.node(
        node,
        V4._v3.python_command(V4._v3.LAUNCH_INTENT, path, encoded),
        timeout=60,
    ).require("exclusive v5 recovery launch-intent creation")
    created = V4._v3.json_output(
        result.stdout,
        "exclusive v5 recovery launch-intent creation",
    )
    if created.get("created") is not True or created.get("payload") != payload:
        raise SafetyError(f"v5 recovery launch-intent identity differs: {created}")
    payload_sha256 = hashlib.sha256(intent_bytes).hexdigest()
    reread_result = session.node(
        node,
        _read_only_python_command(
            READ_ONLY_EXACT_FILE_AUDIT,
            path,
            payload_sha256,
            str(len(intent_bytes)),
        ),
        timeout=60,
    ).require("stable post-publication launch-intent audit")
    reread = V4._v3.json_output(reread_result.stdout, "stable post-publication launch-intent audit")
    if (
        reread.get("read_only") is not True
        or reread.get("path") != path
        or reread.get("sha256") != payload_sha256
        or reread.get("size") != len(intent_bytes)
        or type(reread.get("device")) is not int
        or type(reread.get("inode")) is not int
    ):
        raise SafetyError("stable launch-intent reread identity differs")
    return {
        "path": path,
        "payload": payload,
        "payload_sha256": payload_sha256,
        "stable_reread": reread,
    }


def _bind_intent_sha_to_prepared_launch(
    arguments: tuple[str, ...], script: str, intent_sha256: str
) -> tuple[list[str], str]:
    if re.fullmatch(r"[0-9a-f]{64}", intent_sha256) is None:
        raise SafetyError("launch-intent SHA256 is not canonical")
    values = list(arguments)
    if values.count("--launch-intent-sha256") != 1:
        raise SafetyError("prepared runner lacks one launch-intent SHA256 argument")
    index = values.index("--launch-intent-sha256")
    if index + 1 >= len(values) or values[index + 1] != LAUNCH_INTENT_SHA256_PLACEHOLDER:
        raise SafetyError("prepared runner launch-intent placeholder differs")
    if script.count(LAUNCH_INTENT_SHA256_PLACEHOLDER) != 1:
        raise SafetyError("prepared launch script intent placeholder is ambiguous")
    values[index + 1] = intent_sha256
    return values, script.replace(LAUNCH_INTENT_SHA256_PLACEHOLDER, intent_sha256)


def _v5_launch_direct_from_prepared(
    session: Any,
    node: str,
    cpus: tuple[int, ...],
    run_id: str,
    bundle: Any,
    bundle_dir: str,
    transition_claim: dict[str, Any],
) -> dict[str, Any]:
    """Publish, reread and bind the exact intent before the only science argv."""

    prepared = V4._PREPARED_LAUNCHES.get(run_id)
    if (
        prepared is None
        or prepared.node != node
        or prepared.cpu_set != cpus
        or prepared.bundle_dir != bundle_dir
        or prepared.runner_sha256 != bundle.runner_sha256
        or prepared.transition_claim_path != transition_claim.get("path")
        or prepared.transition_claim_payload_sha256 != transition_claim.get("payload_sha256")
    ):
        raise V4.UnknownActiveError(
            "UNKNOWN_ACTIVE because pre-claim launch preparation identity differs; "
            "automatic retry is forbidden"
        )
    try:
        intent = _v5_create_launch_intent(
            session,
            node,
            cpus,
            run_id,
            bundle,
            prepared.script_sha256,
            prepared.preclaim_cpu_state,
            prepared.preclaim_lock_state,
            transition_claim,
        )
        arguments, script = _bind_intent_sha_to_prepared_launch(
            prepared.arguments, prepared.script, intent["payload_sha256"]
        )
        actual_script_sha256 = hashlib.sha256(script.encode("utf-8")).hexdigest()
        encoded_script = base64.b64encode(script.encode("utf-8")).decode("ascii")
        audit_result = session.node(
            node,
            _read_only_python_command(
                V4._v3.LAUNCH_SCRIPT_AUDIT,
                encoded_script,
                actual_script_sha256,
            ),
            timeout=60,
        ).require("intent-bound launch-script audit")
        actual_script_audit = V4._v3.json_output(
            audit_result.stdout, "intent-bound launch-script audit"
        )
        if (
            actual_script_audit.get("sha256") != actual_script_sha256
            or int(actual_script_audit.get("syntax_returncode", -1)) != 0
        ):
            raise SafetyError("intent-bound launch-script audit differs")
    except (Exception, KeyboardInterrupt) as exc:
        reconciliation = V4._v3.reconcile_unknown_launch(session, node, run_id)
        raise V4.UnknownActiveError(
            "UNKNOWN_ACTIVE while recording/binding the exclusive launch intent; "
            f"automatic retry is forbidden; run_id={run_id}; reconciliation={reconciliation}"
        ) from exc
    try:
        result = session.node(node, script, timeout=90).require("nohup/setsid launch")
        fields = result.stdout.strip().splitlines()[-1].split("|", 6)
        if len(fields) != 7:
            raise SafetyError(f"invalid launch receipt: {result.stdout!r}")
        pid, ticks, boot_id, affinity, session_id, out_path, err_path = fields
        if not pid.isdigit() or not ticks.isdigit() or not session_id.isdigit():
            raise SafetyError(f"invalid PID identity receipt: {fields}")
        if int(pid) != int(session_id):
            raise SafetyError(f"setsid identity failed: pid={pid}, sid={session_id}")
    except (Exception, KeyboardInterrupt) as exc:
        reconciliation = V4._v3.reconcile_unknown_launch(session, node, run_id)
        raise V4.UnknownActiveError(
            "UNKNOWN_ACTIVE after exclusive launch intent; automatic retry is forbidden; "
            f"run_id={run_id}; reconciliation={reconciliation}"
        ) from exc
    V4._PREPARED_LAUNCHES.pop(run_id, None)
    return {
        "run_id": run_id,
        "node": node,
        "cpu_set": list(cpus),
        "pid": int(pid),
        "start_ticks": int(ticks),
        "boot_id": boot_id,
        "affinity_text": affinity,
        "session_id": int(session_id),
        "supervisor_argv": arguments,
        "stdout_path": out_path,
        "stderr_path": err_path,
        "dispatch_dir": prepared.dispatch_dir,
        "bundle_dir": bundle_dir,
        "launch_script_sha256": actual_script_sha256,
        "launch_script_template_sha256": prepared.script_sha256,
        "remote_launch_script_audit": actual_script_audit,
        "preintent_cpu_state": prepared.preclaim_cpu_state,
        "preintent_lock_state": prepared.preclaim_lock_state,
        "transition_id": V4.TRANSITION_ID,
        "transition_evidence_sha256": V4.TRANSITION_EVIDENCE_SHA256,
        "transition_generation": V4.TRANSITION_GENERATION,
        "transition_claim": transition_claim,
        "launch_intent": intent,
        "supersedes": _supersedes_lineage(),
        "late_checks_completed_before_claim": True,
        "intent_sha256_passed_as_unique_runner_argv": True,
    }


def _v5_process_scan(session: Any, node: str) -> list[str]:
    _require_read_only_tool_pins()
    pattern = (
        r"([s]tage1_slepc_spectrum_slice[.]py|"
        r"[s]tage1_v10k_(direct|parallel)_runner(_v3|_v5)?[.]py)"
    )
    command = shlex.join(
        _infrastructure_verified_exec_arguments(
            PGREP_PATH,
            PGREP_SHA256,
            ["-af", pattern],
            environment={},
        )
    )
    _READ_ONLY_PROBE_COMMANDS.add(command)
    result = session.node(node, command, timeout=60)
    if result.returncode not in (0, 1):
        raise SafetyError(f"process scan failed on {node}: {result.stderr!r}")
    return [line for line in result.stdout.splitlines() if line.strip()]


class _SecureNodeSession(_BASE_SESSION):
    wrap_node = staticmethod(_pinned_wrap_node)


class _CollectorReadOnlySession:
    """Composition-only, least-capability transport for evidence collection.

    The raw Paramiko clients and the base session's arbitrary command channel
    are never attributes of the object handed to legacy collector code.
    Commands must have been minted by one of this module's reviewed read-only
    probe builders before they can cross the transport boundary.
    """

    __slots__ = ("__transport",)

    def __init__(self) -> None:
        _node_hostkey_context()
        _require_read_only_tool_pins()
        object.__setattr__(self, "_CollectorReadOnlySession__transport", _SecureNodeSession())

    def __enter__(self) -> _CollectorReadOnlySession:
        try:
            transport = object.__getattribute__(self, "_CollectorReadOnlySession__transport")
        except AttributeError as exc:
            raise SafetyError("collector transport is not initialized") from exc
        transport.__enter__()
        return self

    def __exit__(self, *exc: object) -> None:
        transport = object.__getattribute__(self, "_CollectorReadOnlySession__transport")
        transport.__exit__(*exc)

    def transport_host_key_sha256(self) -> dict[str, str]:
        transport = object.__getattribute__(self, "_CollectorReadOnlySession__transport")

        def digest(client: Any, label: str) -> str:
            connection = client.get_transport()
            if connection is None or not connection.is_active():
                raise SafetyError(f"collector {label} transport is inactive")
            return hashlib.sha256(connection.get_remote_server_key().asbytes()).hexdigest()

        if transport.hpc is None:
            raise SafetyError("collector HPC transport is closed")
        return {
            "gateway": digest(transport.gateway, "gateway"),
            "hpc": digest(transport.hpc, "HPC"),
        }

    @staticmethod
    def _allow(command: str) -> None:
        if command not in _READ_ONLY_PROBE_COMMANDS:
            raise SafetyError("collector command is outside the sealed read-only allowlist")

    def login(self, command: str, timeout: int = 120) -> Any:
        self._allow(command)
        transport = object.__getattribute__(self, "_CollectorReadOnlySession__transport")
        return transport.login(command, timeout=timeout)

    def node(self, node: str, command: str, timeout: int = 120) -> Any:
        self._allow(command)
        transport = object.__getattribute__(self, "_CollectorReadOnlySession__transport")
        return transport.node(node, command, timeout=timeout)

    @property
    def gateway(self) -> Any:
        raise SafetyError("collector transport does not expose the raw gateway client")

    @property
    def hpc(self) -> Any:
        raise SafetyError("collector transport does not expose the raw HPC client")

    def sftp(self) -> Any:
        raise SafetyError("collector transport forbids SFTP")

    def start_node(self, *_args: Any, **_kwargs: Any) -> Any:
        raise SafetyError("collector transport forbids streaming node commands")

    def start_node_interactive(self, *_args: Any, **_kwargs: Any) -> Any:
        raise SafetyError("collector transport forbids interactive node commands")


def _read_only_queue_snapshot(session: Any) -> tuple[list[str], dict[str, list[str]]]:
    _require_read_only_tool_pins()
    format_spec = "%A|%u|%j|%T|%N|%R"

    def invoke(extra: list[str], label: str) -> list[str]:
        command = shlex.join(
            _infrastructure_verified_exec_arguments(
                SQUEUE_PATH,
                SQUEUE_SHA256,
                ["-h", *extra, "-o", format_spec],
                environment={},
            )
        )
        _READ_ONLY_PROBE_COMMANDS.add(command)
        result = session.login(command, timeout=60).require(label)
        return [line for line in result.stdout.splitlines() if line.strip()]

    queue = invoke([], "absolute sealed cluster queue audit")
    per_node = {
        node: invoke(["-w", node], f"absolute sealed queue audit {node}")
        for node in V4._v3.ALL_NODES
    }
    return queue, per_node


def _read_only_install_bundle(session: Any, bundle: Any) -> tuple[str, dict[str, str]]:
    bundle_dir = posixpath.join(
        V4.REMOTE_ROOT,
        ".direct_uploads/stage1_v10k",
        bundle.manifest_sha256,
    )
    expected = {member.name: member.sha256 for member in bundle.members}
    encoded = base64.b64encode(
        json.dumps(expected, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).decode("ascii")
    result = session.login(
        _read_only_python_command(READ_ONLY_BUNDLE_AUDIT, bundle_dir, encoded),
        timeout=180,
    ).require("read-only immutable bundle audit")
    payload = V4._v3.json_output(result.stdout, "read-only immutable bundle audit")
    if payload.get("read_only") is not True or set(payload.get("members", {})) != set(expected):
        raise SafetyError("read-only bundle audit identity differs")
    observed = {name: str(payload["members"][name].get("sha256")) for name in sorted(expected)}
    if observed != dict(sorted(expected.items())):
        raise SafetyError("read-only bundle hashes differ")
    return bundle_dir, expected


def _read_only_lock_paths(
    session: Any,
    node: str,
    paths: list[str],
    *,
    expected_available: bool,
    label: str,
) -> list[dict[str, Any]]:
    expected = "available" if expected_available else "held"
    requested = []
    for path in paths:
        name = posixpath.basename(path)
        if path == V4._v3.GLOBAL_LOCK:
            resource = "global_v10k"
        elif path == V4._v3.ADMISSION_LOCK:
            resource = "parallel_admission"
        elif re.fullmatch(r"node00[1-7][.]cpu[0-9]{3}[.]lock", name):
            resource = name.removesuffix(".lock")
        else:
            raise SafetyError(f"unreviewed lock resource path: {path}")
        requested.append({"path": path, "resource": resource})
    encoded = base64.b64encode(
        json.dumps(requested, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).decode("ascii")
    result = session.node(
        node,
        _read_only_python_command(READ_ONLY_LOCK_AUDIT, encoded, expected, node),
        timeout=60,
    ).require(label)
    payload = V4._v3.json_output(result.stdout, label)
    records = payload.get("records")
    if (
        payload.get("read_only") is not True
        or payload.get("expectation") != expected
        or not isinstance(records, list)
        or [item.get("path") for item in records] != paths
        or len(records) != len(requested)
    ):
        raise SafetyError(f"{label} identity differs")
    required = {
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
    for record, request in zip(records, requested, strict=True):
        if (
            set(record) != required
            or record["schema"] != "stage1_v10k_preintent_lock_v1"
            or record["node"] != node
            or record["path"] != request["path"]
            or record["resource"] != request["resource"]
            or record["available"] is not expected_available
            or record["expected_available"] is not expected_available
            or record["read_only"] is not True
            or not isinstance(record["owner"], dict)
            or set(record["owner"]) != {"uid", "gid"}
            or any(type(record["owner"][key]) is not int for key in ("uid", "gid"))
            or not isinstance(record["identity"], dict)
            or set(record["identity"]) != {"device", "inode", "mode", "size"}
            or any(
                type(record["identity"][key]) is not int
                for key in ("device", "inode", "mode", "size")
            )
        ):
            raise SafetyError(f"{label} record schema differs")
    return records


def _same_lock_observation(left: dict[str, Any], right: dict[str, Any]) -> bool:
    return {key: value for key, value in left.items() if key != "node"} == {
        key: value for key, value in right.items() if key != "node"
    }


def _read_only_nfs_flock_audit(
    session: Any, holder_node: str, contender_node: str, _run_id: str
) -> dict[str, Any]:
    receipt_path = posixpath.join(
        V4.REMOTE_ROOT,
        ".direct_preflight/stage1_v5_runtime_preparation_complete_v1.json",
    )
    bundle = V4._v3.local_bundle()
    expected = {
        "schema": "stage1_v10k_cross_node_nfs_preparation_receipt_v1",
        "state": "COMPLETE",
        "verified_nodes": list(V4._v3.ALL_NODES),
        "holder_and_contender_distinct": True,
        "holder_acquired": True,
        "contender_blocked_same_inode": True,
        "holder_released": True,
        "post_release_acquired": True,
        "bundle_manifest_sha256": bundle.manifest_sha256,
        "runner_sha256": bundle.runner_sha256,
        "solver_sha256": bundle.solver_sha256,
        "dispatcher_control_protocol": DISPATCHER_CONTROL_PROTOCOL,
    }
    encoded = base64.b64encode(
        json.dumps(expected, sort_keys=True, separators=(",", ":")).encode()
    ).decode("ascii")
    result = session.node(
        holder_node,
        _read_only_python_command(READ_ONLY_NFS_PROOF_AUDIT, receipt_path, encoded),
        timeout=60,
    ).require("read-only prior NFS-lock proof audit")
    payload = V4._v3.json_output(result.stdout, "read-only prior NFS-lock proof audit")
    receipt = payload.get("receipt")
    if (
        payload.get("read_only") is not True
        or not isinstance(receipt, dict)
        or {key: receipt.get(key) for key in expected} != expected
    ):
        raise SafetyError("canonical cross-node NFS preparation receipt differs")
    return {
        **payload,
        "holder_node": holder_node,
        "contender_node": contender_node,
        "live_write_lock_test_performed": False,
    }


def _read_only_global_lock_audit(
    session: Any, node: str, *, expected_available: bool
) -> dict[str, Any]:
    observations = [
        _read_only_lock_paths(
            session,
            candidate,
            [V4._v3.GLOBAL_LOCK],
            expected_available=expected_available,
            label=f"read-only node-lock audit on {candidate}",
        )[0]
        for candidate in V4._v3.ALL_NODES
    ]
    if any(not _same_lock_observation(item, observations[0]) for item in observations[1:]):
        raise SafetyError("cross-node global-lock observations differ")
    return observations[V4._v3.ALL_NODES.index(node)]


def _read_only_resource_lock_audit(
    session: Any,
    audit_node: str,
    compute_node: str,
    cpus: tuple[int, ...],
    *,
    expected_available: bool,
) -> list[dict[str, Any]]:
    paths = [V4._v3.GLOBAL_LOCK] + [
        posixpath.join(
            V4.REMOTE_ROOT,
            ".direct_locks/resources",
            f"{compute_node}.cpu{cpu:03d}.lock",
        )
        for cpu in cpus
    ]
    if len(paths) != 13 or len(set(paths)) != 13:
        raise SafetyError("read-only 13-lock path set differs")
    observations = [
        _read_only_lock_paths(
            session,
            candidate,
            paths,
            expected_available=expected_available,
            label=f"read-only 13-lock audit on {candidate}",
        )
        for candidate in V4._v3.ALL_NODES
    ]
    if any(
        len(item) != len(observations[0])
        or any(
            not _same_lock_observation(current, first)
            for current, first in zip(item, observations[0], strict=True)
        )
        for item in observations[1:]
    ):
        raise SafetyError("cross-node 13-lock observations differ")
    return observations[V4._v3.ALL_NODES.index(audit_node)]


def _read_only_admission_lock_audit(
    session: Any, node: str, *, expected_available: bool = True
) -> dict[str, Any]:
    observations = [
        _read_only_lock_paths(
            session,
            candidate,
            [V4._v3.ADMISSION_LOCK],
            expected_available=expected_available,
            label=f"read-only admission-lock audit on {candidate}",
        )[0]
        for candidate in V4._v3.ALL_NODES
    ]
    if any(not _same_lock_observation(item, observations[0]) for item in observations[1:]):
        raise SafetyError("cross-node admission-lock observations differ")
    return observations[V4._v3.ALL_NODES.index(node)]


def _surface_snapshot(session: Any, bundle_dir: str) -> dict[str, Any]:
    roots = [
        bundle_dir,
        posixpath.join(V4.REMOTE_ROOT, ".direct_preflight/nfs_flock"),
        posixpath.join(V4.REMOTE_ROOT, ".direct_locks/resources"),
        V4._v3.ADMISSION_LOCK,
        V4._v3.LEGACY_GLOBAL_LOCK,
    ]
    result = session.login(
        _read_only_python_command(
            READ_ONLY_SURFACE_SNAPSHOT,
            json.dumps(roots, sort_keys=True, separators=(",", ":")),
        ),
        timeout=600,
    ).require("read-only remote mutation-surface snapshot")
    payload = V4._v3.json_output(result.stdout, "read-only remote mutation-surface snapshot")
    if payload.get("read_only") is not True or not isinstance(payload.get("records"), list):
        raise SafetyError("remote mutation-surface snapshot differs")
    return payload


def _read_only_session_type(bundle_dir: str) -> type[_SecureNodeSession]:
    class ReadOnlySession(_SecureNodeSession):
        def __enter__(self) -> Any:
            entered = super().__enter__()
            try:
                if entered is not self:
                    raise SafetyError("read-only session context identity differs")
                self._read_only_before = _surface_snapshot(self, bundle_dir)
                return self
            except BaseException:
                # The base constructor already owns both live transports.  A
                # first-snapshot/JSON/SSH failure must not leak either one.
                super().__exit__(*sys.exc_info())
                raise

        def __exit__(self, *exc: object) -> None:
            failure: BaseException | None = None
            try:
                after = _surface_snapshot(self, bundle_dir)
                if after != self._read_only_before:
                    failure = SafetyError(
                        "default preflight changed the closed remote mutation surface"
                    )
            except BaseException as error:
                failure = error
            finally:
                super().__exit__(*exc)
            if failure is not None:
                raise failure

        def sftp(self) -> Any:
            raise SafetyError("default read-only preflight forbids SFTP")

    return ReadOnlySession


@contextmanager
def _v5_runtime(*, read_only: bool = False, bundle_dir: str = "") -> Iterator[None]:
    ledger_sha256 = (
        CURRENT_RUNTIME_LINEAGE.get("reconciliation_ledger_sha256")
        if CURRENT_RUNTIME_LINEAGE
        else CONTRACT.CLAIM_LEDGER_SHA256
    )
    replacements: tuple[tuple[Any, str, Any], ...] = (
        (V4, "_supersedes_lineage", _supersedes_lineage),
        (V4, "revalidate_transition_context", revalidate_transition_context),
        (V4, "transition_claim_payload", _v5_transition_claim_payload),
        (V4, "create_launch_intent", _v5_create_launch_intent),
        (V4, "_launch_direct_from_prepared", _v5_launch_direct_from_prepared),
        (V4, "DISPATCHER_CONTROL_PROTOCOL", DISPATCHER_CONTROL_PROTOCOL),
        (V4, "TARGET_PREFIX", V4.PREFIX),
        (V4, "TARGET_INTERVAL", (Decimal(str(V4.LOWER)), Decimal(str(V4.UPPER)))),
        (V4, "RECOVERY_DISPOSITION", CURRENT_DISPOSITION),
        (V4, "RECOVERY_DEPTH", CURRENT_RECOVERY_DEPTH),
        (V4, "RECOVERY_AMENDMENT_SHA256", CONTRACT.V5_AMENDMENT_SHA256),
        (V4, "CLAIM_ONLY_RECONCILIATION_SHA256", ledger_sha256),
        (V4, "RUNNER_REL", V5_RUNNER_REL),
        (V4._v3, "RUNNER_REL", V5_RUNNER_REL),
        (V4._v3, "local_bundle", _v5_local_bundle),
        (V4._v3, "build_runner_arguments", _v5_build_runner_arguments),
        (V4._v3, "process_scan", _v5_process_scan),
        (V4._v3, "python_command", _read_only_python_command),
        (V4._v3, "Session", _SecureNodeSession),
        (V4._v3, "global_lock_audit", _read_only_global_lock_audit),
        (V4._v3, "resource_lock_audit", _read_only_resource_lock_audit),
        (V4._v3, "admission_lock_audit", _read_only_admission_lock_audit),
    )
    if read_only:
        if not bundle_dir:
            raise SafetyError("read-only preflight bundle identity is absent")
        replacements += (
            (V4, "install_bundle", _read_only_install_bundle),
            (V4._v3, "nfs_flock_test", _read_only_nfs_flock_audit),
            (V4._v3, "Session", _read_only_session_type(bundle_dir)),
        )
    originals = [(module, name, getattr(module, name)) for module, name, _value in replacements]
    try:
        for module, name, value in replacements:
            setattr(module, name, value)
        yield
    finally:
        for module, name, value in reversed(originals):
            setattr(module, name, value)


def execute(launch: bool) -> int:
    _load_reviewed_scientific_runtime_manifest()
    _node_hostkey_context()
    if launch and _RUNTIME_SMOKE_MANIFEST_SHA256 != SCIENTIFIC_RUNTIME_MANIFEST_SHA256:
        raise SafetyError(
            "formal science launch lacks a same-invocation all-node runtime import smoke"
        )
    if not V4.RECOVERY_CONTRACT:
        raise SafetyError("v4 claim-only closure is not configured")
    bundle_dir = ""
    if not launch:
        bundle = _v5_local_bundle()
        bundle_dir = posixpath.join(
            V4.REMOTE_ROOT,
            ".direct_uploads/stage1_v10k",
            bundle.manifest_sha256,
        )
    with _v5_runtime(read_only=not launch, bundle_dir=bundle_dir):
        return int(V4.execute(launch))


def _consume_preparation_attempt(bundle: Any) -> Path:
    payload = {
        "schema": "stage1_v10k_runtime_preparation_attempt_v1",
        "state": "PREPARATION_ATTEMPT_CONSUMED",
        "created_at_utc": _canonical_utc_now(),
        "attempt_uuid": secrets.token_hex(16),
        "prefix": V4.PREFIX,
        "bundle_manifest_sha256": bundle.manifest_sha256,
        "runner_sha256": bundle.runner_sha256,
        "solver_sha256": bundle.solver_sha256,
        "automatic_retry_forbidden": True,
        "claim_or_intent_creation_forbidden": True,
        "science_launch_forbidden": True,
    }
    identity = hashlib.sha256(
        CONTRACT.canonical_bytes(
            {
                "schema": payload["schema"],
                "bundle_manifest_sha256": bundle.manifest_sha256,
                "runner_sha256": bundle.runner_sha256,
                "solver_sha256": bundle.solver_sha256,
            }
        )
    ).hexdigest()
    PREPARATION_ATTEMPT_DIR.mkdir(parents=True, exist_ok=True)
    if PREPARATION_ATTEMPT_DIR.is_symlink() or not PREPARATION_ATTEMPT_DIR.is_dir():
        raise SafetyError("preparation attempt directory is unsafe")
    path = PREPARATION_ATTEMPT_DIR / f"{identity}.json"
    encoded = CONTRACT.canonical_bytes(payload) + b"\n"
    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
    )
    try:
        descriptor = os.open(path, flags, 0o440)
    except FileExistsError:
        raise SafetyError(
            "runtime preparation identity was already consumed; automatic retry is forbidden"
        ) from None
    try:
        written = os.write(descriptor, encoded)
        os.fsync(descriptor)
        if written != len(encoded):
            raise SafetyError("preparation attempt record write was incomplete")
    finally:
        os.close(descriptor)
    return path


def prepare_runtime() -> int:
    """Explicitly prepare immutable bundle/lock prerequisites without science."""

    _node_hostkey_context()
    raise SafetyError(
        "--prepare-runtime is disabled until the separately reviewed O_EXCL bundle "
        "materializer and canonical cross-node NFS receipt publisher are pinned"
    )
    # This unreachable reference implementation is retained so the future
    # preparation contract remains reviewable; it must not be enabled in place.
    if not V4.RECOVERY_CONTRACT:
        raise SafetyError("v4 claim-only closure is not configured")
    bundle = V4._v3.local_bundle()
    claim = _consume_preparation_attempt(bundle)
    V4._v3.emit(
        "runtime_preparation_attempt_consumed",
        attempt_record=str(claim),
        automatic_retry_forbidden=True,
        claim_or_intent_creation_forbidden=True,
        science_launch_forbidden=True,
    )
    with _v5_runtime(read_only=False):
        result = int(V4.execute(False))
    V4._v3.emit(
        "runtime_preparation_complete",
        attempt_record=str(claim),
        claim_or_intent_created=False,
        science_launched=False,
    )
    return result


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--lower", required=True, type=float)
    parser.add_argument("--upper", required=True, type=float)
    parser.add_argument("--batch-id", default=CONTRACT.BATCH_ID)
    parser.add_argument("--recovery-of-prefix", default="")
    parser.add_argument("--recovery-of-run-id", default="")
    parser.add_argument("--recovery-of-transition-id", default="")
    parser.add_argument("--recovery-disposition", default="")
    parser.add_argument("--recovery-depth", default=0, type=int)
    parser.add_argument("--recovery-amendment-json", type=Path, default=V5_AMENDMENT)
    parser.add_argument("--recovery-amendment-sha256", default=CONTRACT.V5_AMENDMENT_SHA256)
    parser.add_argument("--terminal-reconciliation-ledger", type=Path, default=TERMINAL_LEDGER)
    parser.add_argument(
        "--terminal-reconciliation-ledger-sha256",
        default=CONTRACT.TERMINAL_LEDGER_SHA256,
    )
    parser.add_argument("--transition-evidence-json", type=Path)
    parser.add_argument("--transition-evidence-sha256")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--launch", action="store_true")
    action.add_argument(
        "--collect-runtime-identity",
        action="store_true",
        help=(
            "Collect stdout-only candidate runtime identities under the reviewed "
            "infrastructure trust root; never creates remote objects or science."
        ),
    )
    action.add_argument(
        "--prepare-runtime",
        action="store_true",
        help=(
            "Single-use immutable bundle and lock-capability preparation; never creates "
            "a transition claim, launch intent, or scientific process."
        ),
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if _SECURE_RUNTIME is None:
        print("error: isolated Stage1 v5 bootstrap is required", file=sys.stderr)
        return 2
    try:
        payload_arguments = list(sys.argv[1:] if argv is None else argv)
        args = parse_args(payload_arguments)
        configure_contract(args)
        supplied = (
            args.transition_evidence_json is not None or args.transition_evidence_sha256 is not None
        )
        if args.collect_runtime_identity:
            if supplied:
                raise SafetyError("runtime identity collection forbids transition evidence")
            return collect_runtime_identity_candidate()
        # No remote transport or single-use local invocation claim may be
        # consumed until the complete remote execution trust root is pinned.
        _require_read_only_tool_pins()
        runtime_manifest = _load_reviewed_scientific_runtime_manifest()
        if supplied:
            if args.transition_evidence_json is None or args.transition_evidence_sha256 is None:
                raise SafetyError("transition evidence path and SHA256 must be supplied together")
            configure_transition_context(
                load_transition_context(
                    args.transition_evidence_json, args.transition_evidence_sha256
                )
            )
        if args.launch and not supplied:
            raise SafetyError("--launch requires exact transition evidence")
        if args.launch:
            # This remains read-only and precedes the single-use invocation
            # claim, transition claim, launch intent, and scientific process.
            _formal_runtime_smoke_all_nodes(runtime_manifest)
            consume_coordinator_invocation_claim(payload_arguments)
        if args.prepare_runtime:
            if supplied:
                raise SafetyError("--prepare-runtime forbids transition evidence")
            return prepare_runtime()
        return execute(args.launch)
    except (BootstrapError, SafetyError, OSError, ValueError) as exc:
        print(
            json.dumps(
                {
                    "event": "stage1_v10k_parallel_v5_dispatch_blocked",
                    "error": str(exc),
                    "launch_performed": False,
                },
                sort_keys=True,
            ),
            flush=True,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
