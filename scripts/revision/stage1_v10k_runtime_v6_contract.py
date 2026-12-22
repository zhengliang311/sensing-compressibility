"""Pure Stage-1 V6 runtime contracts.

The V6 trust boundary deliberately separates three immutable documents:

* a file index, which contains every source-to-runtime copy operation;
* a read-only collection, which reports host/runtime observations; and
* an external review record, whose independently pinned bytes authorize one
  deterministic reviewed manifest.

No document is allowed to attest its own digest.  Digests are supplied by the
calling, byte-sealed controller and are recomputed over canonical bytes.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import posixpath
import re
from collections.abc import Mapping, Sequence
from pathlib import PurePosixPath
from typing import Any

INDEX_SCHEMA = "stage1_runtime_file_index_v6"
COLLECTION_SCHEMA = "stage1_runtime_collection_v6"
REVIEW_SCHEMA = "stage1_runtime_external_review_v6"
MANIFEST_SCHEMA = "stage1_runtime_reviewed_manifest_v6"
SMOKE_SCHEMA = "stage1_runtime_preclaim_smoke_v6"
MOUNT_TREE = "root_owned_tree_v1"
MOUNT_NAMESPACE = "private_mount_namespace_v1"
EXPECTED_NODES = tuple(f"node{index:03d}" for index in range(1, 8))
REQUIRED_MODULES = ("numpy", "petsc4py", "scipy", "slepc4py")
REQUIRED_FILE_ROLES = frozenset(
    {
        "python_executable",
        "python_standard_library",
        "numpy_distribution",
        "scipy_distribution",
        "petsc4py_distribution",
        "slepc4py_distribution",
        "petsc_native",
        "slepc_native",
        "mpi_native",
        "blas_lapack_native",
        "project_science_source",
        "stage1_solver",
        "stage1_runtime_contract",
        "stage1_runtime_driver",
        "stage1_supervisor",
        "stage1_root_helper",
    }
)
REQUIRED_MAPPING_ROLES = frozenset(
    {
        "python_runtime",
        "dynamic_loader",
        "libc_runtime",
        "petsc_native",
        "slepc_native",
        "mpi_native",
        "blas_lapack_native",
    }
)
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
TOKEN_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
ELF_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_+.-]{0,255}$")
VERSION_RE = re.compile(r"^[0-9]+(?:[.][0-9A-Za-z]+){1,5}$")
UTC_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")
MAX_SHORT_ARG_BYTES = 16_384
MIN_EXEC_SAFETY_MARGIN = 32_768
MAX_REVIEWED_RLIMIT_NOFILE = 4096
MIN_REVIEWED_RLIMIT_NOFILE = 128
RUNTIME_ROOT_TOKEN = "${RUNTIME_ROOT}"
SYSTEM_LIBRARY_PREFIXES = (
    PurePosixPath("/lib"),
    PurePosixPath("/lib64"),
    PurePosixPath("/usr/lib"),
    PurePosixPath("/usr/lib64"),
    PurePosixPath("/usr/local/lib"),
)


class ContractError(RuntimeError):
    """A V6 document or execution contract is not exact."""


def canonical_bytes(value: Any) -> bytes:
    """Return the one canonical JSON representation used by V6."""

    _reject_float_and_non_json(value, "document")
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ContractError("document is not canonical JSON") from exc


def canonical_document(value: Any) -> bytes:
    return canonical_bytes(value) + b"\n"


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def require_digest(value: object, label: str) -> str:
    if not isinstance(value, str) or SHA256_RE.fullmatch(value) is None:
        raise ContractError(f"{label} is not a lowercase SHA256")
    return value


def _reject_float_and_non_json(value: Any, label: str) -> None:
    if value is None or type(value) in {str, int, bool}:
        return
    if type(value) is float:
        raise ContractError(f"{label} contains a floating-point value")
    if isinstance(value, list):
        for index, item in enumerate(value):
            _reject_float_and_non_json(item, f"{label}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if type(key) is not str:
                raise ContractError(f"{label} contains a non-string key")
            _reject_float_and_non_json(item, f"{label}.{key}")
        return
    raise ContractError(f"{label} contains a non-JSON value")


def _exact_keys(value: object, expected: set[str], label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != expected:
        raise ContractError(f"{label} keys differ")
    return value


def _strict_int(value: object, label: str, *, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ContractError(f"{label} is not an exact integer")
    return value


def _strict_bool(value: object, label: str) -> bool:
    if type(value) is not bool:
        raise ContractError(f"{label} is not an exact boolean")
    return value


def _absolute_path(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.startswith("/") or "\x00" in value:
        raise ContractError(f"{label} is not an absolute POSIX path")
    path = PurePosixPath(value)
    if str(path) != value or "." in path.parts or ".." in path.parts:
        raise ContractError(f"{label} is not canonical")
    return value


def _relative_path(value: object, label: str) -> str:
    if not isinstance(value, str) or not value or value.startswith("/") or "\\" in value:
        raise ContractError(f"{label} is not a relative POSIX path")
    path = PurePosixPath(value)
    if str(path) != value or "." in path.parts or ".." in path.parts:
        raise ContractError(f"{label} is not canonical")
    if path.parts[0].startswith(".stage1-"):
        raise ContractError(f"{label} uses a reserved runtime path")
    return value


def _system_library_path(value: object, label: str) -> str:
    raw = _absolute_path(value, label)
    path = PurePosixPath(raw)
    if not any(path == prefix or prefix in path.parents for prefix in SYSTEM_LIBRARY_PREFIXES):
        raise ContractError(f"{label} is outside the root-owned system library prefixes")
    return raw


def _token(value: object, label: str) -> str:
    if not isinstance(value, str) or TOKEN_RE.fullmatch(value) is None:
        raise ContractError(f"{label} is not a canonical token")
    return value


def _roles(value: object, label: str) -> list[str]:
    if (
        not isinstance(value, list)
        or not value
        or value != sorted(set(value))
        or any(not isinstance(item, str) or TOKEN_RE.fullmatch(item) is None for item in value)
    ):
        raise ContractError(f"{label} is not a sorted unique role list")
    return value


def _string_list(value: object, label: str, *, nonempty: bool = False) -> list[str]:
    if (
        not isinstance(value, list)
        or (nonempty and not value)
        or value != sorted(set(value))
        or any(not isinstance(item, str) or not item or "\x00" in item for item in value)
    ):
        raise ContractError(f"{label} is not a sorted unique string list")
    return value


def _ordered_string_list(value: object, label: str, *, nonempty: bool = False) -> list[str]:
    """Validate a semantic-order list without silently sorting it.

    DT_NEEDED, RUNPATH and Python search paths are order-sensitive.  The
    collector must preserve their observed order while still rejecting
    duplicates and ambiguous values.
    """

    if (
        not isinstance(value, list)
        or (nonempty and not value)
        or len(value) != len(set(value))
        or any(not isinstance(item, str) or not item or "\x00" in item for item in value)
    ):
        raise ContractError(f"{label} is not an ordered unique string list")
    return value


def _validate_source_roots(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not value:
        raise ContractError("runtime index source_roots is empty")
    observed: list[str] = []
    for index, item in enumerate(value):
        row = _exact_keys(item, {"id", "path", "realpath"}, f"source_roots[{index}]")
        root_id = _token(row["id"], f"source_roots[{index}].id")
        path = _absolute_path(row["path"], f"source_roots[{index}].path")
        realpath = _absolute_path(row["realpath"], f"source_roots[{index}].realpath")
        if path != realpath:
            raise ContractError("source root traverses a symlink or alias")
        observed.append(root_id)
    if observed != sorted(set(observed)):
        raise ContractError("source_roots is not sorted and unique")
    return value


def validate_runtime_index(value: object) -> dict[str, Any]:
    index = _exact_keys(value, {"schema", "source_roots", "entries"}, "runtime index")
    if index["schema"] != INDEX_SCHEMA:
        raise ContractError("runtime index schema differs")
    roots = _validate_source_roots(index["source_roots"])
    root_ids = {item["id"] for item in roots}
    entries = index["entries"]
    if not isinstance(entries, list) or not entries:
        raise ContractError("runtime index entries is empty")
    runtime_paths: list[str] = []
    source_paths: list[tuple[str, str]] = []
    all_roles: set[str] = set()
    symlinks: list[tuple[str, str]] = []
    for position, item in enumerate(entries):
        if not isinstance(item, dict) or item.get("kind") not in {"file", "symlink"}:
            raise ContractError(f"runtime index entry {position} kind differs")
        common = {"kind", "source_root", "source_relpath", "runtime_relpath", "roles"}
        expected = common | (
            {"bytes", "sha256", "executable"} if item["kind"] == "file" else {"target"}
        )
        row = _exact_keys(item, expected, f"runtime index entry {position}")
        source_root = _token(row["source_root"], f"entry {position} source_root")
        if source_root not in root_ids:
            raise ContractError(f"runtime index entry {position} has an unknown source root")
        source_relpath = _relative_path(row["source_relpath"], f"entry {position} source")
        runtime_relpath = _relative_path(row["runtime_relpath"], f"entry {position} runtime")
        if runtime_relpath.endswith((".pyc", ".pyo")) or "/__pycache__/" in runtime_relpath:
            raise ContractError("runtime index contains executable Python bytecode")
        roles = _roles(row["roles"], f"entry {position} roles")
        all_roles.update(roles)
        runtime_paths.append(runtime_relpath)
        source_paths.append((source_root, source_relpath))
        if row["kind"] == "file":
            _strict_int(row["bytes"], f"entry {position} bytes")
            require_digest(row["sha256"], f"entry {position} SHA256")
            _strict_bool(row["executable"], f"entry {position} executable")
        else:
            target = row["target"]
            if (
                not isinstance(target, str)
                or not target
                or target.startswith("/")
                or "\x00" in target
            ):
                raise ContractError(f"entry {position} symlink target is not relative")
            resolved = posixpath.normpath(
                posixpath.join(posixpath.dirname(runtime_relpath), target)
            )
            if resolved == ".." or resolved.startswith("../") or resolved.startswith("/"):
                raise ContractError(f"entry {position} symlink escapes the runtime root")
            symlinks.append((runtime_relpath, resolved))
    if runtime_paths != sorted(set(runtime_paths)):
        raise ContractError("runtime index paths are not sorted and unique")
    if len(source_paths) != len(set(source_paths)):
        raise ContractError("runtime index repeats a source path")
    indexed = set(runtime_paths)
    for path, target in symlinks:
        if target not in indexed:
            raise ContractError(f"runtime symlink target is absent: {path}")
    if not REQUIRED_FILE_ROLES.issubset(all_roles):
        missing = sorted(REQUIRED_FILE_ROLES - all_roles)
        raise ContractError(f"runtime index role closure is incomplete: {missing}")
    return index


def validate_runtime_index_payload(value: object, payload: bytes) -> dict[str, Any]:
    index = validate_runtime_index(value)
    if canonical_document(index) != payload:
        raise ContractError("runtime index bytes are not canonical")
    return index


def _validate_python(value: object, index_files: Mapping[str, dict[str, Any]]) -> dict[str, Any]:
    python = _exact_keys(
        value,
        {"runtime_relpath", "sha256", "bytes", "version"},
        "collection Python",
    )
    path = _relative_path(python["runtime_relpath"], "Python runtime path")
    digest = require_digest(python["sha256"], "Python SHA256")
    size = _strict_int(python["bytes"], "Python bytes", minimum=1)
    if not isinstance(python["version"], str) or VERSION_RE.fullmatch(python["version"]) is None:
        raise ContractError("Python version differs")
    indexed = index_files.get(path)
    if (
        indexed is None
        or indexed["kind"] != "file"
        or indexed["sha256"] != digest
        or indexed["bytes"] != size
        or "python_executable" not in indexed["roles"]
        or indexed["executable"] is not True
    ):
        raise ContractError("Python is not bound to the runtime index")
    return python


def _validate_modules(
    value: object, index_files: Mapping[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) != len(REQUIRED_MODULES):
        raise ContractError("collection module set differs")
    names: list[str] = []
    for position, item in enumerate(value):
        module = _exact_keys(
            item,
            {"name", "runtime_relpath", "sha256", "version"},
            f"module {position}",
        )
        name = _token(module["name"], f"module {position} name")
        path = _relative_path(module["runtime_relpath"], f"module {name} path")
        digest = require_digest(module["sha256"], f"module {name} SHA256")
        if not isinstance(module["version"], str) or not module["version"]:
            raise ContractError(f"module {name} version differs")
        indexed = index_files.get(path)
        required_role = f"{name}_distribution"
        if (
            indexed is None
            or indexed.get("sha256") != digest
            or required_role not in indexed.get("roles", [])
        ):
            raise ContractError(f"module {name} is not bound to the runtime index")
        names.append(name)
    if names != list(REQUIRED_MODULES):
        raise ContractError("collection modules are not exact and sorted")
    return value


def _validate_native(
    value: object, index_files: Mapping[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not value:
        raise ContractError("native object closure is empty")
    identities: list[tuple[str, str]] = []
    roles_seen: set[str] = set()
    native_by_identity: dict[tuple[str, str], dict[str, Any]] = {}
    for position, item in enumerate(value):
        native = _exact_keys(
            item,
            {
                "location",
                "path",
                "sha256",
                "bytes",
                "soname",
                "needed",
                "runpath",
                "resolved_needed",
                "roles",
            },
            f"native object {position}",
        )
        location = native["location"]
        if location not in {"bundle", "system"}:
            raise ContractError(f"native object {position} location differs")
        path = (
            _relative_path(native["path"], f"native object {position} bundle path")
            if location == "bundle"
            else _system_library_path(native["path"], f"native object {position} system path")
        )
        digest = require_digest(native["sha256"], f"native object {position} SHA256")
        size = _strict_int(native["bytes"], f"native object {position} bytes", minimum=1)
        if (
            not isinstance(native["soname"], str)
            or "\x00" in native["soname"]
            or (native["soname"] and ELF_NAME_RE.fullmatch(native["soname"]) is None)
        ):
            raise ContractError(f"native object {position} soname differs")
        needed = _ordered_string_list(native["needed"], f"native object {position} needed")
        if any(ELF_NAME_RE.fullmatch(name) is None for name in needed):
            raise ContractError(f"native object {position} DT_NEEDED name differs")
        runpath = _ordered_string_list(native["runpath"], f"native object {position} runpath")
        roles = _roles(native["roles"], f"native object {position} roles")
        roles_seen.update(roles)
        for component in runpath:
            if ":" in component:
                raise ContractError("native runpath contains a colon-delimited injection")
            if component == "$ORIGIN":
                continue
            if component.startswith("$ORIGIN/"):
                suffix = component.removeprefix("$ORIGIN/")
                _relative_path(suffix, f"native object {position} $ORIGIN runpath")
                continue
            if component.startswith("/"):
                _system_library_path(component, f"native object {position} absolute runpath")
                if location == "bundle":
                    raise ContractError("bundle native object has an absolute runpath")
                continue
            raise ContractError("native runpath is neither confined $ORIGIN nor absolute")
        resolved = native["resolved_needed"]
        if not isinstance(resolved, list) or len(resolved) != len(needed):
            raise ContractError(f"native object {position} dependency resolution differs")
        resolved_names: list[str] = []
        for dependency_position, dependency_value in enumerate(resolved):
            dependency = _exact_keys(
                dependency_value,
                {"name", "location", "path", "sha256"},
                f"native object {position} dependency {dependency_position}",
            )
            if dependency["name"] not in needed:
                raise ContractError("resolved native dependency name is absent from DT_NEEDED")
            dependency_location = dependency["location"]
            if dependency_location not in {"bundle", "system"}:
                raise ContractError("resolved native dependency location differs")
            dependency_path = (
                _relative_path(dependency["path"], "resolved bundle dependency")
                if dependency_location == "bundle"
                else _system_library_path(dependency["path"], "resolved system dependency")
            )
            dependency_digest = require_digest(
                dependency["sha256"], "resolved native dependency SHA256"
            )
            if dependency_location == "bundle":
                indexed = index_files.get(dependency_path)
                if indexed is None or indexed.get("sha256") != dependency_digest:
                    raise ContractError("resolved bundle dependency is absent from the index")
            resolved_names.append(dependency["name"])
        if resolved_names != needed:
            raise ContractError("resolved native dependency order is not exact")
        if location == "bundle":
            indexed = index_files.get(path)
            if (
                indexed is None
                or indexed.get("sha256") != digest
                or indexed.get("bytes") != size
                or not set(roles).issubset(indexed.get("roles", []))
            ):
                raise ContractError("bundle native object is absent from the runtime index")
        identity = (location, path)
        identities.append(identity)
        native_by_identity[identity] = native
    if identities != sorted(set(identities)):
        raise ContractError("native objects are not sorted and unique")
    if not {
        "petsc_native",
        "slepc_native",
        "mpi_native",
        "blas_lapack_native",
        "dynamic_loader",
        "libc_runtime",
        "python_runtime",
    }.issubset(roles_seen):
        raise ContractError("native object role closure is incomplete")
    for position, native in enumerate(value):
        for dependency_position, dependency in enumerate(native["resolved_needed"]):
            identity = (dependency["location"], dependency["path"])
            target = native_by_identity.get(identity)
            if target is None or target["sha256"] != dependency["sha256"]:
                raise ContractError(
                    f"native object {position} dependency {dependency_position} "
                    "is absent from the reviewed native closure"
                )
            expected_name = target["soname"] or PurePosixPath(target["path"]).name
            if dependency["name"] != expected_name:
                raise ContractError("resolved native dependency SONAME differs")
    return value


def _validate_mapping_pin(
    value: object,
    index_files: Mapping[str, dict[str, Any]],
    label: str,
) -> dict[str, Any]:
    pin = _exact_keys(
        value,
        {"location", "path", "sha256", "bytes", "required", "roles"},
        label,
    )
    if pin["location"] not in {"bundle", "system"}:
        raise ContractError(f"{label} location differs")
    path = (
        _relative_path(pin["path"], f"{label} bundle path")
        if pin["location"] == "bundle"
        else _system_library_path(pin["path"], f"{label} system path")
    )
    digest = require_digest(pin["sha256"], f"{label} SHA256")
    size = _strict_int(pin["bytes"], f"{label} bytes", minimum=1)
    _strict_bool(pin["required"], f"{label} required")
    _roles(pin["roles"], f"{label} roles")
    if pin["location"] == "bundle":
        indexed = index_files.get(path)
        if (
            indexed is None
            or indexed.get("sha256") != digest
            or indexed.get("bytes") != size
            or not set(pin["roles"]).issubset(indexed.get("roles", []))
        ):
            raise ContractError(f"{label} is absent from the runtime index")
    return pin


def _validate_mapping_sets(
    value: object,
    index_files: Mapping[str, dict[str, Any]],
    native_objects: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) != len(EXPECTED_NODES):
        raise ContractError("mapping_pins_by_host does not cover every compute node")
    hosts: list[str] = []
    native_by_identity = {(item["location"], item["path"]): item for item in native_objects}
    for position, item in enumerate(value):
        host = _exact_keys(item, {"host", "pins"}, f"mapping host {position}")
        if host["host"] not in EXPECTED_NODES:
            raise ContractError(f"mapping host {position} differs")
        pins = host["pins"]
        if not isinstance(pins, list) or not pins:
            raise ContractError(f"mapping host {position} pin set is empty")
        identities: list[tuple[str, str]] = []
        roles: set[str] = set()
        for pin_position, pin_value in enumerate(pins):
            pin = _validate_mapping_pin(
                pin_value,
                index_files,
                f"mapping host {position} pin {pin_position}",
            )
            identities.append((pin["location"], pin["path"]))
            roles.update(pin["roles"])
            native = native_by_identity.get((pin["location"], pin["path"]))
            if (
                native is None
                or pin["sha256"] != native["sha256"]
                or pin["bytes"] != native["bytes"]
                or pin["roles"] != native["roles"]
            ):
                raise ContractError(
                    f"mapping host {position} pin {pin_position} is not bound to the native closure"
                )
        if identities != sorted(set(identities)):
            raise ContractError(f"mapping host {position} pins are not sorted and unique")
        if set(identities) != set(native_by_identity):
            raise ContractError(f"mapping host {position} does not pin the native closure")
        if not REQUIRED_MAPPING_ROLES.issubset(roles):
            raise ContractError(f"mapping host {position} role closure is incomplete")
        hosts.append(host["host"])
    if hosts != list(EXPECTED_NODES):
        raise ContractError("mapping hosts are not exact and sorted")
    return value


def _validate_hosts(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) != len(EXPECTED_NODES):
        raise ContractError("collection hosts do not cover every compute node")
    hosts: list[str] = []
    for position, item in enumerate(value):
        host = _exact_keys(
            item,
            {
                "host",
                "hostname",
                "arg_max",
                "page_size",
                "rlimit_nofile_hard",
                "storage_filesystem",
                "science_uid",
                "science_gid",
            },
            f"host {position}",
        )
        if host["host"] not in EXPECTED_NODES or host["hostname"] != host["host"]:
            raise ContractError(f"host {position} identity differs")
        _strict_int(host["arg_max"], f"host {position} ARG_MAX", minimum=131_072)
        page = _strict_int(host["page_size"], f"host {position} page size", minimum=4096)
        if page & (page - 1):
            raise ContractError(f"host {position} page size is not a power of two")
        _strict_int(host["rlimit_nofile_hard"], f"host {position} hard RLIMIT", minimum=1)
        if not isinstance(host["storage_filesystem"], str) or not host["storage_filesystem"]:
            raise ContractError(f"host {position} filesystem differs")
        _strict_int(host["science_uid"], f"host {position} uid", minimum=1)
        _strict_int(host["science_gid"], f"host {position} gid", minimum=1)
        hosts.append(host["host"])
    if hosts != list(EXPECTED_NODES):
        raise ContractError("collection hosts are not exact and sorted")
    return value


def _validate_environment(value: object) -> dict[str, str]:
    required = {
        "DIRECT_EXECUTION_MODE",
        "HOME",
        "LANG",
        "LC_ALL",
        "LD_LIBRARY_PATH",
        "LOGNAME",
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "PATH",
        "PETSC_ARCH",
        "PETSC_DIR",
        "PYTHONOPTIMIZE",
        "SENSINGCOMPRESS_REPO_ROOT",
        "SLEPC_DIR",
        "USER",
    }
    environment = _exact_keys(value, required, "science environment")
    if any(not isinstance(item, str) or "\x00" in item for item in environment.values()):
        raise ContractError("science environment contains a non-string value")
    if environment["LC_ALL"] != "C" or environment["LANG"] != "C":
        raise ContractError("science locale differs")
    if any(name in environment for name in ("PYTHONPATH", "PYTHONHOME", "LD_PRELOAD", "LD_AUDIT")):
        raise ContractError("science environment contains an unsafe loader override")
    runtime_bound = {
        "HOME",
        "LD_LIBRARY_PATH",
        "PETSC_DIR",
        "SENSINGCOMPRESS_REPO_ROOT",
        "SLEPC_DIR",
    }
    for name, item in environment.items():
        if name in runtime_bound:
            if item == RUNTIME_ROOT_TOKEN:
                continue
            prefix = f"{RUNTIME_ROOT_TOKEN}/"
            if not item.startswith(prefix) or "$" in item.removeprefix(prefix) or ":" in item:
                raise ContractError(f"science environment {name} is not runtime-root-bound")
            _relative_path(
                item.removeprefix(prefix),
                f"science environment {name} runtime-relative value",
            )
        elif "$" in item:
            raise ContractError(f"science environment {name} contains an expansion token")
    return environment


def materialize_science_environment(value: object, runtime_root: str) -> dict[str, str]:
    template = _validate_environment(value)
    root = _absolute_path(runtime_root, "materialized runtime root")
    materialized = {name: item.replace(RUNTIME_ROOT_TOKEN, root) for name, item in template.items()}
    if any(RUNTIME_ROOT_TOKEN in item or "$" in item for item in materialized.values()):
        raise ContractError("materialized science environment retains an expansion token")
    return materialized


def _validate_python_search_paths(
    value: object,
    index_files: Mapping[str, dict[str, Any]],
) -> list[str]:
    paths = _ordered_string_list(value, "Python search paths", nonempty=True)
    indexed_paths = tuple(PurePosixPath(path) for path in index_files)
    for position, raw in enumerate(paths):
        path = PurePosixPath(_relative_path(raw, f"Python search path {position}"))
        if not any(
            path == candidate.parent or path in candidate.parents for candidate in indexed_paths
        ):
            raise ContractError("Python search path does not contain an indexed file")
    return paths


def _validate_program(
    value: object,
    index_files: Mapping[str, dict[str, Any]],
    *,
    label: str,
    role: str,
) -> dict[str, Any]:
    program = _exact_keys(value, {"runtime_relpath", "sha256"}, label)
    path = _relative_path(program["runtime_relpath"], f"{label} runtime path")
    digest = require_digest(program["sha256"], f"{label} SHA256")
    indexed = index_files.get(path)
    if indexed is None or indexed.get("sha256") != digest or role not in indexed.get("roles", []):
        raise ContractError(f"{label} is not bound to the runtime index")
    return program


def _validate_storage(value: object) -> dict[str, Any]:
    storage = _exact_keys(
        value,
        {
            "runtime_parent",
            "mount_strategy",
            "namespace_fallback",
            "allowed_filesystems",
            "require_root_owned_ancestors",
            "require_no_write_acl",
        },
        "storage policy",
    )
    _absolute_path(storage["runtime_parent"], "runtime parent")
    if storage["mount_strategy"] != MOUNT_TREE or storage["namespace_fallback"] != MOUNT_NAMESPACE:
        raise ContractError("storage mount strategy differs")
    filesystems = _string_list(storage["allowed_filesystems"], "allowed filesystems", nonempty=True)
    if any(item in {"nfs", "nfs4", "cifs", "fuse", "overlay"} for item in filesystems):
        raise ContractError("storage policy includes a shared or overlay filesystem")
    if (
        _strict_bool(storage["require_root_owned_ancestors"], "root-owned ancestors") is not True
        or _strict_bool(storage["require_no_write_acl"], "no-write ACL") is not True
    ):
        raise ContractError("storage immutability requirements are disabled")
    return storage


def validate_collection(
    value: object,
    *,
    index: dict[str, Any],
    index_payload: bytes,
) -> dict[str, Any]:
    collection = _exact_keys(
        value,
        {
            "schema",
            "collected_at_utc",
            "runtime_index_sha256",
            "runtime_index_bytes",
            "runtime_index_entry_count",
            "observed_hosts",
            "python",
            "python_search_paths",
            "modules",
            "native_objects",
            "mapping_pins_by_host",
            "storage_policy",
            "rlimit_nofile",
            "science_environment",
            "runtime_contract",
            "solver",
            "runtime_driver",
            "supervisor",
            "root_helper",
        },
        "runtime collection",
    )
    if collection["schema"] != COLLECTION_SCHEMA:
        raise ContractError("runtime collection schema differs")
    if (
        not isinstance(collection["collected_at_utc"], str)
        or UTC_RE.fullmatch(collection["collected_at_utc"]) is None
    ):
        raise ContractError("collection timestamp differs")
    if collection["runtime_index_sha256"] != sha256_bytes(index_payload):
        raise ContractError("collection runtime index hash differs")
    if _strict_int(collection["runtime_index_bytes"], "collection runtime index bytes") != len(
        index_payload
    ):
        raise ContractError("collection runtime index size differs")
    if _strict_int(
        collection["runtime_index_entry_count"],
        "collection runtime index entry count",
    ) != len(index["entries"]):
        raise ContractError("collection runtime index count differs")
    index_files = {
        item["runtime_relpath"]: item for item in index["entries"] if item["kind"] == "file"
    }
    _validate_hosts(collection["observed_hosts"])
    _validate_python(collection["python"], index_files)
    _validate_python_search_paths(collection["python_search_paths"], index_files)
    _validate_modules(collection["modules"], index_files)
    native_objects = _validate_native(collection["native_objects"], index_files)
    _validate_mapping_sets(collection["mapping_pins_by_host"], index_files, native_objects)
    _validate_storage(collection["storage_policy"])
    rlimit = _strict_int(collection["rlimit_nofile"], "reviewed RLIMIT_NOFILE", minimum=1)
    if not MIN_REVIEWED_RLIMIT_NOFILE <= rlimit <= MAX_REVIEWED_RLIMIT_NOFILE:
        raise ContractError("reviewed RLIMIT_NOFILE is outside the V6 policy")
    if any(item["rlimit_nofile_hard"] < rlimit for item in collection["observed_hosts"]):
        raise ContractError("a compute node hard RLIMIT cannot satisfy the reviewed limit")
    _validate_environment(collection["science_environment"])
    _validate_program(
        collection["runtime_contract"],
        index_files,
        label="collection runtime contract",
        role="stage1_runtime_contract",
    )
    _validate_program(
        collection["solver"],
        index_files,
        label="collection solver",
        role="stage1_solver",
    )
    _validate_program(
        collection["runtime_driver"],
        index_files,
        label="collection runtime driver",
        role="stage1_runtime_driver",
    )
    _validate_program(
        collection["supervisor"],
        index_files,
        label="collection supervisor",
        role="stage1_supervisor",
    )
    _validate_program(
        collection["root_helper"],
        index_files,
        label="collection root helper",
        role="stage1_root_helper",
    )
    return collection


def validate_collection_payload(
    value: object,
    payload: bytes,
    *,
    index: dict[str, Any],
    index_payload: bytes,
) -> dict[str, Any]:
    collection = validate_collection(value, index=index, index_payload=index_payload)
    if canonical_document(collection) != payload:
        raise ContractError("runtime collection bytes are not canonical")
    return collection


def validate_review_record(
    value: object,
    payload: bytes,
    *,
    collection_payload: bytes,
    index_payload: bytes,
) -> dict[str, Any]:
    review = _exact_keys(
        value,
        {
            "schema",
            "decision",
            "reviewer_id",
            "reviewed_at_utc",
            "collection_payload_sha256",
            "runtime_index_sha256",
            "policy_id",
        },
        "external review record",
    )
    if review["schema"] != REVIEW_SCHEMA or review["decision"] != "approve":
        raise ContractError("external review decision differs")
    _token(review["reviewer_id"], "reviewer id")
    _token(review["policy_id"], "review policy id")
    if (
        not isinstance(review["reviewed_at_utc"], str)
        or UTC_RE.fullmatch(review["reviewed_at_utc"]) is None
    ):
        raise ContractError("review timestamp differs")
    if review["collection_payload_sha256"] != sha256_bytes(collection_payload):
        raise ContractError("review does not bind the collection bytes")
    if review["runtime_index_sha256"] != sha256_bytes(index_payload):
        raise ContractError("review does not bind the runtime index bytes")
    if canonical_document(review) != payload:
        raise ContractError("external review bytes are not canonical")
    return review


def derive_reviewed_manifest(
    *,
    index: dict[str, Any],
    index_payload: bytes,
    collection: dict[str, Any],
    collection_payload: bytes,
    review: dict[str, Any],
    review_payload: bytes,
) -> dict[str, Any]:
    """Derive the only valid reviewed manifest for exact input bytes."""

    validate_runtime_index_payload(index, index_payload)
    validate_collection_payload(
        collection,
        collection_payload,
        index=index,
        index_payload=index_payload,
    )
    validate_review_record(
        review,
        review_payload,
        collection_payload=collection_payload,
        index_payload=index_payload,
    )
    return {
        "schema": MANIFEST_SCHEMA,
        "collection_payload_sha256": sha256_bytes(collection_payload),
        "review_record_sha256": sha256_bytes(review_payload),
        "runtime_index_sha256": sha256_bytes(index_payload),
        "runtime_index_bytes": len(index_payload),
        "runtime_index_entry_count": len(index["entries"]),
        "observed_hosts": copy.deepcopy(collection["observed_hosts"]),
        "python": copy.deepcopy(collection["python"]),
        "python_search_paths": copy.deepcopy(collection["python_search_paths"]),
        "modules": copy.deepcopy(collection["modules"]),
        "native_objects": copy.deepcopy(collection["native_objects"]),
        "mapping_pins_by_host": copy.deepcopy(collection["mapping_pins_by_host"]),
        "storage_policy": copy.deepcopy(collection["storage_policy"]),
        "rlimit_nofile": collection["rlimit_nofile"],
        "science_environment": copy.deepcopy(collection["science_environment"]),
        "runtime_contract": copy.deepcopy(collection["runtime_contract"]),
        "solver": copy.deepcopy(collection["solver"]),
        "runtime_driver": copy.deepcopy(collection["runtime_driver"]),
        "supervisor": copy.deepcopy(collection["supervisor"]),
        "root_helper": copy.deepcopy(collection["root_helper"]),
        "execution_contract": {
            "maximum_concurrent_v10k": 1,
            "resource_lock_count": 13,
            "force_allowed": False,
            "intent_ambiguity_state": "UNKNOWN_ACTIVE",
            "smoke_must_precede_all_claims": True,
        },
    }


def validate_reviewed_manifest(
    value: object,
    payload: bytes,
    *,
    derived: dict[str, Any],
) -> dict[str, Any]:
    if (
        not isinstance(value, dict)
        or value != derived
        or canonical_document(value) != canonical_document(derived)
    ):
        raise ContractError("reviewed manifest is not the deterministic derivation")
    if set(value) != set(derived) or value.get("schema") != MANIFEST_SCHEMA:
        raise ContractError("reviewed manifest schema differs")
    if canonical_document(value) != payload:
        raise ContractError("reviewed manifest bytes are not canonical")
    contract = _exact_keys(
        value["execution_contract"],
        {
            "maximum_concurrent_v10k",
            "resource_lock_count",
            "force_allowed",
            "intent_ambiguity_state",
            "smoke_must_precede_all_claims",
        },
        "execution contract",
    )
    if (
        type(contract["maximum_concurrent_v10k"]) is not int
        or contract["maximum_concurrent_v10k"] != 1
        or type(contract["resource_lock_count"]) is not int
        or contract["resource_lock_count"] != 13
        or type(contract["force_allowed"]) is not bool
        or contract["force_allowed"] is not False
        or contract["intent_ambiguity_state"] != "UNKNOWN_ACTIVE"
        or type(contract["smoke_must_precede_all_claims"]) is not bool
        or contract["smoke_must_precede_all_claims"] is not True
    ):
        raise ContractError("reviewed execution contract differs")
    return value


def _validate_petsc_selftest(value: object, label: str) -> dict[str, Any]:
    record = _exact_keys(value, {"converged_reason", "eigenpair_count"}, label)
    _strict_int(record["converged_reason"], f"{label} converged reason", minimum=1)
    _strict_int(record["eigenpair_count"], f"{label} eigenpair count", minimum=1)
    return record


def _validate_result_selftest(value: object, label: str) -> dict[str, Any]:
    record = _exact_keys(value, {"eigenpair_count", "residual_scaled_ceiling"}, label)
    _strict_int(record["eigenpair_count"], f"{label} eigenpair count", minimum=1)
    residual = _strict_int(record["residual_scaled_ceiling"], f"{label} residual scaled ceiling")
    if residual > 1:
        raise ContractError(f"{label} exceeds the 1e-7 residual limit")
    return record


def _validate_base_selftest(value: object, label: str) -> dict[str, Any]:
    record = _exact_keys(
        value,
        {"petsc_slepc", "result_validator", "python_module_audit"},
        label,
    )
    _validate_petsc_selftest(record["petsc_slepc"], f"{label} PETSc/SLEPc")
    _validate_result_selftest(record["result_validator"], f"{label} result validator")
    audit = _exact_keys(
        record["python_module_audit"],
        {
            "path_module_count",
            "unique_module_file_count",
            "builtin_or_frozen_module_count",
        },
        f"{label} Python module audit",
    )
    for key, count in audit.items():
        _strict_int(count, f"{label} Python module audit {key}")
    return record


def _validate_mapping_audit(value: object, label: str) -> dict[str, Any]:
    record = _exact_keys(
        value,
        {"mapped_paths", "dl_iterate_paths", "mapping_count"},
        label,
    )
    mapped = _string_list(record["mapped_paths"], f"{label} mapped paths")
    dl_paths = _string_list(record["dl_iterate_paths"], f"{label} dl paths")
    if any(not path.startswith("/") for path in [*mapped, *dl_paths]):
        raise ContractError(f"{label} contains a non-absolute mapped path")
    count = _strict_int(record["mapping_count"], f"{label} mapping count", minimum=1)
    if count != len(set(mapped) | set(dl_paths)):
        raise ContractError(f"{label} mapping count differs")
    return record


def _validate_fd_budget(value: object, label: str) -> dict[str, Any]:
    expected = {
        "baseline_fds",
        "resource_locks",
        "control_fds",
        "runtime_fds",
        "solver_log_fds",
        "popen_transient_fds",
        "result_validation_fds",
        "native_loader_transient_fds",
        "fixed_peak_bound",
        "safety_margin",
        "required_rlimit_nofile",
        "configured_soft_hard_limit",
        "observed_peak_fds",
    }
    record = _exact_keys(value, expected, label)
    for key in expected:
        _strict_int(record[key], f"{label} {key}")
    recomputed = compute_rlimit_budget(
        baseline_fds=record["baseline_fds"],
        native_loader_transient=record["native_loader_transient_fds"],
    )
    for key, expected_value in recomputed.items():
        if record[key] != expected_value:
            raise ContractError(f"{label} static budget differs")
    if (
        record["configured_soft_hard_limit"] < record["required_rlimit_nofile"]
        or record["observed_peak_fds"] + record["safety_margin"]
        > record["configured_soft_hard_limit"]
    ):
        raise ContractError(f"{label} observed peak exhausts the FD margin")
    return record


def _validate_child_selftest(
    value: object,
    *,
    node: str,
    manifest_sha256: str,
    cpu_set: list[int],
) -> dict[str, Any]:
    child = _exact_keys(
        value,
        {
            "schema",
            "node",
            "manifest_sha256",
            "cpu_set",
            "anonymous_lock_fd_count",
            "base_selftest",
            "solver_selftest",
            "mappings",
            "fd_budget",
            "science_started",
        },
        "runtime driver self-test",
    )
    if (
        child["schema"] != "stage1_runtime_driver_selftest_v6"
        or child["node"] != node
        or child["manifest_sha256"] != manifest_sha256
        or child["cpu_set"] != cpu_set
        or type(child["anonymous_lock_fd_count"]) is not int
        or child["anonymous_lock_fd_count"] != 13
        or type(child["science_started"]) is not bool
        or child["science_started"] is not False
    ):
        raise ContractError("runtime driver self-test identity differs")
    _validate_base_selftest(child["base_selftest"], "driver base self-test")
    _validate_result_selftest(child["solver_selftest"], "driver solver self-test")
    _validate_mapping_audit(child["mappings"], "driver mapping audit")
    _validate_fd_budget(child["fd_budget"], "driver FD budget")
    return child


def validate_runtime_driver_receipt(
    value: object,
    payload: bytes,
    *,
    node: str,
    manifest_sha256: str,
    cpu_set: list[int],
) -> dict[str, Any]:
    child = _validate_child_selftest(
        value,
        node=node,
        manifest_sha256=manifest_sha256,
        cpu_set=cpu_set,
    )
    if canonical_document(child) != payload:
        raise ContractError("runtime driver self-test bytes are not canonical")
    return child


def validate_node_smoke_receipt(
    value: object,
    payload: bytes,
    *,
    node: str,
    manifest_sha256: str,
    runtime_index_sha256: str,
) -> dict[str, Any]:
    """Validate one canonical, claim-free supervisor-equivalent receipt."""

    if node not in EXPECTED_NODES:
        raise ContractError("smoke node differs")
    require_digest(manifest_sha256, "smoke manifest SHA256")
    require_digest(runtime_index_sha256, "smoke runtime index SHA256")
    receipt = _exact_keys(
        value,
        {
            "schema",
            "node",
            "observed_at_utc",
            "manifest_sha256",
            "runtime_index_sha256",
            "cpu_set",
            "outer_selftest",
            "outer_mappings",
            "child_selftest",
            "fd_budget",
            "lock_fd_protocol",
            "read_only",
            "science_started",
            "claim_created",
            "intent_created",
        },
        "node smoke receipt",
    )
    if (
        receipt["schema"] != SMOKE_SCHEMA
        or receipt["node"] != node
        or receipt["manifest_sha256"] != manifest_sha256
        or receipt["runtime_index_sha256"] != runtime_index_sha256
        or receipt["lock_fd_protocol"] != "13_anonymous_memfd_no_persistent_lock"
    ):
        raise ContractError("node smoke receipt identity differs")
    if (
        not isinstance(receipt["observed_at_utc"], str)
        or UTC_RE.fullmatch(receipt["observed_at_utc"]) is None
    ):
        raise ContractError("node smoke timestamp differs")
    cpu_set = receipt["cpu_set"]
    if (
        not isinstance(cpu_set, list)
        or len(cpu_set) != 12
        or cpu_set != sorted(set(cpu_set))
        or any(type(cpu) is not int or cpu < 0 for cpu in cpu_set)
    ):
        raise ContractError("node smoke CPU set differs")
    for key in ("read_only", "science_started", "claim_created", "intent_created"):
        expected = key == "read_only"
        if type(receipt[key]) is not bool or receipt[key] is not expected:
            raise ContractError("node smoke persistence assertion differs")
    _validate_base_selftest(receipt["outer_selftest"], "outer self-test")
    _validate_mapping_audit(receipt["outer_mappings"], "outer mapping audit")
    _validate_child_selftest(
        receipt["child_selftest"],
        node=node,
        manifest_sha256=manifest_sha256,
        cpu_set=cpu_set,
    )
    _validate_fd_budget(receipt["fd_budget"], "outer FD budget")
    if canonical_document(receipt) != payload:
        raise ContractError("node smoke receipt bytes are not canonical")
    return receipt


def derive_all_node_smoke_receipt(
    *,
    manifest_sha256: str,
    runtime_index_sha256: str,
    node_payloads: Mapping[str, bytes],
) -> dict[str, Any]:
    """Derive deterministic aggregate evidence from all seven node receipts."""

    require_digest(manifest_sha256, "aggregate manifest SHA256")
    require_digest(runtime_index_sha256, "aggregate runtime index SHA256")
    if set(node_payloads) != set(EXPECTED_NODES):
        raise ContractError("aggregate smoke does not contain every compute node")
    rows: list[dict[str, Any]] = []
    timestamps: list[str] = []
    for node in EXPECTED_NODES:
        payload = node_payloads[node]
        if not isinstance(payload, bytes):
            raise ContractError("node smoke payload is not bytes")
        try:
            parsed = json.loads(payload)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ContractError("node smoke payload is not JSON") from exc
        receipt = validate_node_smoke_receipt(
            parsed,
            payload,
            node=node,
            manifest_sha256=manifest_sha256,
            runtime_index_sha256=runtime_index_sha256,
        )
        timestamps.append(receipt["observed_at_utc"])
        rows.append(
            {
                "node": node,
                "receipt_bytes": len(payload),
                "receipt_sha256": sha256_bytes(payload),
            }
        )
    return {
        "schema": "stage1_runtime_all_node_preclaim_smoke_v6",
        "manifest_sha256": manifest_sha256,
        "runtime_index_sha256": runtime_index_sha256,
        "first_observed_at_utc": min(timestamps),
        "last_observed_at_utc": max(timestamps),
        "nodes": rows,
        "maximum_concurrent_v10k": 1,
        "resource_lock_count": 13,
        "force_allowed": False,
        "read_only": True,
        "science_started": False,
        "claim_created": False,
        "intent_created": False,
    }


def validate_all_node_smoke_receipt(
    value: object,
    payload: bytes,
    *,
    derived: dict[str, Any],
) -> dict[str, Any]:
    if (
        not isinstance(value, dict)
        or value != derived
        or canonical_document(value) != canonical_document(derived)
    ):
        raise ContractError("all-node smoke receipt is not the deterministic derivation")
    if canonical_document(value) != payload:
        raise ContractError("all-node smoke receipt bytes are not canonical")
    return value


def compute_rlimit_budget(
    *,
    baseline_fds: int,
    native_loader_transient: int = 16,
) -> dict[str, int]:
    """Compute the V6 no-long-FD budget with a deterministic safety margin."""

    baseline = _strict_int(baseline_fds, "baseline FD count", minimum=3)
    native = _strict_int(native_loader_transient, "native loader FD allowance", minimum=0)
    fixed = baseline + 13 + 2 + 2 + 3 + 4 + 3 + native
    margin = max(32, math.ceil(fixed / 4))
    target = fixed + margin
    required = max(MIN_REVIEWED_RLIMIT_NOFILE, 1 << (target - 1).bit_length())
    if required > MAX_REVIEWED_RLIMIT_NOFILE:
        raise ContractError("computed RLIMIT_NOFILE exceeds the V6 policy")
    return {
        "baseline_fds": baseline,
        "resource_locks": 13,
        "control_fds": 2,
        "runtime_fds": 2,
        "solver_log_fds": 3,
        "popen_transient_fds": 4,
        "result_validation_fds": 3,
        "native_loader_transient_fds": native,
        "fixed_peak_bound": fixed,
        "safety_margin": margin,
        "required_rlimit_nofile": required,
    }


def validate_linux_exec_budget(
    argv: Sequence[str],
    environment: Mapping[str, str],
    *,
    arg_max: int,
    page_size: int,
    safety_margin: int = MIN_EXEC_SAFETY_MARGIN,
) -> dict[str, int]:
    """Enforce both Linux MAX_ARG_STRLEN and aggregate ARG_MAX budgets."""

    if not argv or any(not isinstance(item, str) or "\x00" in item for item in argv):
        raise ContractError("exec argv is invalid")
    if any(
        not isinstance(key, str)
        or not isinstance(value, str)
        or "=" in key
        or "\x00" in key
        or "\x00" in value
        for key, value in environment.items()
    ):
        raise ContractError("exec environment is invalid")
    reviewed_arg_max = _strict_int(arg_max, "ARG_MAX", minimum=131_072)
    reviewed_page = _strict_int(page_size, "page size", minimum=4096)
    reviewed_margin = _strict_int(safety_margin, "exec safety margin", minimum=16_384)
    if reviewed_page & (reviewed_page - 1):
        raise ContractError("page size is not a power of two")
    max_single = 32 * reviewed_page
    argument_sizes = [len(os.fsencode(item)) + 1 for item in argv]
    environment_sizes = [
        len(os.fsencode(f"{key}={value}")) + 1 for key, value in environment.items()
    ]
    if max(argument_sizes) > max_single:
        raise ContractError("one exec argument exceeds Linux MAX_ARG_STRLEN")
    pointer_bytes = (len(argument_sizes) + len(environment_sizes) + 2) * 8
    total = sum(argument_sizes) + sum(environment_sizes) + pointer_bytes
    limit = reviewed_arg_max - reviewed_margin
    if limit <= 0 or total > limit:
        raise ContractError("exec argv/environment exceeds the reviewed ARG_MAX budget")
    if any(size > MAX_SHORT_ARG_BYTES for size in argument_sizes):
        raise ContractError("V6 control argv contains a non-short argument")
    return {
        "argc": len(argv),
        "environment_count": len(environment),
        "largest_argument_bytes": max(argument_sizes),
        "linux_max_arg_strlen": max_single,
        "aggregate_bytes": total,
        "aggregate_limit": limit,
    }
