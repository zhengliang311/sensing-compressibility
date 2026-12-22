"""Fail-closed OS-visibility preflight for formal Stage 2 model selection.

This module is a launcher *precursor*, not a scientific launcher.  Its default
mode validates an exact raw-boundary package, an exact model-entry script, and
an explicit file-level code/runtime allowlist.  It emits a deterministic plan
whose conclusion is always ``os_level_future_isolation_proven=false`` and
``scientific_launch_permitted=false``.

An optional ``--execute-proof`` mode is provided for a separately authorized
HPC check.  It never runs model code.  It creates a new mount namespace and a
new chroot containing only individually bind-mounted, read-only allowlisted
files.  A privilege-dropped probe must read and re-hash every allowed file,
must fail to open every sealed/audit/raw-source path with EACCES or ENOENT,
must be unable to write an allowed file, and must have no effective,
permitted, inheritable, ambient, or bounding capabilities.  The proof root is
created exclusively and deliberately preserved; this module never overwrites,
resumes, deletes, changes affinity, or starts scientific computation.  A
bounded timeout may terminate only this module's own non-scientific proof
child; it never signals unrelated processes.

The proof demonstrates the mechanism and exact plan only.  It cannot authorize
a later process in a different namespace.  A future scientific launcher must
repeat the same checks in the same namespace immediately before ``execve``.
That launcher is intentionally not implemented here.
"""

from __future__ import annotations

import argparse
import ctypes
import errno
import hashlib
import json
import os
import signal
import socket
import stat
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Any

POLICY_SCHEMA = "stage2_os_isolation_policy_v1"
PLAN_SCHEMA = "stage2_os_isolation_plan_v1"
PROOF_SCHEMA = "stage2_os_isolation_mechanism_proof_v1"
RAW_BOUNDARY_CONTRACT = "stage2_pems_l1_raw_boundary_materialization_v1"
TRAINING_SCHEMA = f"{RAW_BOUNDARY_CONTRACT}_training_graph_input"
VALIDATION_SCHEMA = f"{RAW_BOUNDARY_CONTRACT}_validation_visible"
FUTURE_SCHEMA = f"{RAW_BOUNDARY_CONTRACT}_sealed_future_preparatory"
AUDIT_SCHEMA = f"{RAW_BOUNDARY_CONTRACT}_source_audit"
COMPLETE_SCHEMA = f"{RAW_BOUNDARY_CONTRACT}_complete"
SHA256_LENGTH = 64
MAX_JSON_BYTES = 32 * 1024 * 1024
PROOF_TIMEOUT_SECONDS = 180
PROC_SUPER_MAGIC = 0x9FA0
ALLOWED_NODES = tuple(f"node{index:03d}" for index in range(1, 8))
ALLOWED_VIRTUAL_PREFIXES = {
    "code": PurePosixPath("/scope/code"),
    "runtime": PurePosixPath("/scope/runtime"),
    "training_graph_input": PurePosixPath("/scope/training_graph_input"),
    "validation_visible": PurePosixPath("/scope/validation_visible"),
}
RESERVED_VIRTUAL_PATHS = (
    PurePosixPath("/scope/sealed_future"),
    PurePosixPath("/scope/audit_not_for_model_process"),
    PurePosixPath("/scope/complete.json"),
    PurePosixPath("/scope/raw_sources"),
    PurePosixPath("/proc/self/status"),
    PurePosixPath("/proc/self/root"),
    PurePosixPath("/proc/1/root"),
)
EXPECTED_SCALE_ID = "pems_d4_all_mainline_L1"
EXPECTED_TRAINING_ARTIFACTS = frozenset(
    {
        "detector_ids.npy",
        "detector_latitude.npy",
        "detector_longitude.npy",
        "detector_freeway.npy",
        "detector_direction.npy",
        "detector_absolute_postmile.npy",
        "detector_district.npy",
        "detector_lanes.npy",
        "candidate_detector_ids.npy",
        "candidate_training_observed_counts.npy",
        "candidate_eligible_mask.npy",
        "eligibility_observed_counts.npy",
        "eligibility_rank_detector_ids.npy",
        "train_timestamps_us.npy",
        "train_target_flow.npy",
        "train_observation_mask.npy",
        "train_percent_observed.npy",
        "train_model_input_z.npy",
        "train_impute_log1p.npy",
        "train_center_log1p.npy",
        "train_scale_log1p.npy",
    }
)
EXPECTED_VALIDATION_ARTIFACTS = frozenset(
    {
        "validation_timestamps_us.npy",
        "validation_target_flow.npy",
        "validation_observation_mask.npy",
        "validation_percent_observed.npy",
        "validation_model_input_z.npy",
    }
)
EXPECTED_FUTURE_ARTIFACTS = frozenset(
    {
        "detector_ids.npy",
        "future_timestamps_us.npy",
        "future_target_flow.npy",
        "future_observation_mask.npy",
        "future_percent_observed.npy",
        "future_model_input_z.npy",
    }
)


class IsolationContractError(RuntimeError):
    """The isolation policy, identity, context, or proof is unsafe."""


@dataclass(frozen=True, slots=True)
class FileIdentity:
    path: str
    byte_count: int
    sha256: str
    device: int
    inode: int


@dataclass(frozen=True, slots=True)
class Binding:
    role: str
    source_path: str
    virtual_path: str
    byte_count: int
    sha256: str
    device: int
    inode: int


@dataclass(frozen=True, slots=True)
class DirectoryIdentity:
    path: str
    device: int
    inode: int
    mtime_ns: int
    ctime_ns: int
    entries: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class StaticPreflight:
    policy_sha256: str
    verifier_sha256: str
    boundary_complete_sha256: str
    training_manifest_sha256: str
    validation_manifest_sha256: str
    sealed_future_manifest_sha256: str
    source_audit_manifest_sha256: str
    materializer_script_sha256: str
    model_entry_script_sha256: str
    repository_git_sha256: str | None
    bindings: tuple[Binding, ...]
    forbidden_files: tuple[FileIdentity, ...]
    guarded_directories: tuple[DirectoryIdentity, ...]
    forbidden_host_paths: tuple[str, ...]
    forbidden_virtual_paths: tuple[str, ...]
    run_uid: int
    run_gid: int
    plan_sha256: str


@dataclass(frozen=True, slots=True)
class ProcfsIdentity:
    magic: int
    mount_id: int
    self_fd_mount_id: int
    device: int
    inode: int


@dataclass(frozen=True, slots=True)
class ProofMaterialization:
    proof_root: Path
    plan_path: Path
    namespace_plan_sha256: str
    temp_fd: int
    root_fd: int
    plan_fd: int
    plan_identity: FileIdentity
    root_device: int
    root_inode: int


def _canonical_bytes(value: Any) -> bytes:
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise IsolationContractError("value is not canonical-JSON compatible") from exc


def _canonical_sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _raw_boundary_canonical_bytes(value: Any) -> bytes:
    """Match the frozen raw-boundary materializer's newline-terminated JSON."""

    return _canonical_bytes(value) + b"\n"


def _raw_boundary_canonical_sha256(value: Any) -> str:
    return hashlib.sha256(_raw_boundary_canonical_bytes(value)).hexdigest()


def _require_sha256(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != SHA256_LENGTH
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise IsolationContractError(f"{label} must be a lowercase SHA-256")
    return value


def _require_exact_keys(value: Any, required: set[str], label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise IsolationContractError(f"{label} must be an object with string keys")
    missing = sorted(required.difference(value))
    extra = sorted(set(value).difference(required))
    if missing or extra:
        raise IsolationContractError(
            f"{label} schema mismatch; missing={missing}, extra={extra}"
        )
    return value


def _normalized_absolute(path_value: Any, label: str) -> Path:
    if not isinstance(path_value, str) or not path_value:
        raise IsolationContractError(f"{label} must be a non-empty absolute path")
    path = Path(path_value)
    if not path.is_absolute():
        raise IsolationContractError(f"{label} must be absolute")
    return Path(os.path.abspath(path))


def _same_path(left: Path, right: Path) -> bool:
    return os.path.normcase(str(left)) == os.path.normcase(str(right))


def _resolved_without_symlink(path_value: Any, label: str, *, directory: bool) -> Path:
    lexical = _normalized_absolute(path_value, label)
    try:
        resolved = lexical.resolve(strict=True)
    except OSError as exc:
        raise IsolationContractError(f"{label} does not exist") from exc
    if not _same_path(lexical, resolved):
        raise IsolationContractError(f"{label} traverses a symlink")
    info = os.lstat(resolved)
    expected = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if resolved.is_symlink() or not expected:
        kind = "directory" if directory else "regular file"
        raise IsolationContractError(f"{label} must be a non-symlink {kind}")
    return resolved


def audit_regular_file(path_value: Any, label: str) -> FileIdentity:
    """Hash one stable, non-symlink regular-file inode without pathname races."""

    path = _resolved_without_symlink(path_value, label, directory=False)
    initial = os.lstat(path)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags)
    digest = hashlib.sha256()
    total = 0
    try:
        opened = os.fstat(descriptor)
        expected = (initial.st_dev, initial.st_ino, initial.st_size)
        if (opened.st_dev, opened.st_ino, opened.st_size) != expected:
            raise IsolationContractError(f"{label} changed before anchored read")
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            total += len(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    final = os.lstat(path)
    identity = (opened.st_dev, opened.st_ino, opened.st_size)
    if (
        (after.st_dev, after.st_ino, after.st_size) != identity
        or (final.st_dev, final.st_ino, final.st_size) != identity
        or total != opened.st_size
        or path.is_symlink()
    ):
        raise IsolationContractError(f"{label} changed during anchored read")
    return FileIdentity(
        path=str(path),
        byte_count=total,
        sha256=digest.hexdigest(),
        device=int(opened.st_dev),
        inode=int(opened.st_ino),
    )


def _open_reviewed_file(identity: FileIdentity, label: str) -> int:
    """Re-hash and pin a reviewed file descriptor for a race-free bind source."""

    path = _resolved_without_symlink(identity.path, label, directory=False)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags)
    digest = hashlib.sha256()
    total = 0
    try:
        opened = os.fstat(descriptor)
        if (opened.st_dev, opened.st_ino, opened.st_size) != (
            identity.device,
            identity.inode,
            identity.byte_count,
        ):
            raise IsolationContractError(f"{label} changed before anchored reopen")
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            total += len(chunk)
        after = os.fstat(descriptor)
        final = os.lstat(path)
        if (
            (after.st_dev, after.st_ino, after.st_size)
            != (identity.device, identity.inode, identity.byte_count)
            or (final.st_dev, final.st_ino, final.st_size)
            != (identity.device, identity.inode, identity.byte_count)
            or total != identity.byte_count
            or digest.hexdigest() != identity.sha256
            or path.is_symlink()
        ):
            raise IsolationContractError(f"{label} changed during anchored reopen")
        os.lseek(descriptor, 0, os.SEEK_SET)
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def _identity_from_open_fd(
    descriptor: int,
    label: str,
    *,
    path: str,
    rewind: bool = True,
) -> FileIdentity:
    """Hash an already-open regular file without consulting its pathname."""

    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise IsolationContractError(f"{label} descriptor is not a regular file")
        os.lseek(descriptor, 0, os.SEEK_SET)
        digest = hashlib.sha256()
        total = 0
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            total += len(chunk)
        after = os.fstat(descriptor)
        if (
            (after.st_dev, after.st_ino, after.st_size)
            != (before.st_dev, before.st_ino, before.st_size)
            or total != before.st_size
        ):
            raise IsolationContractError(f"{label} descriptor changed during hashing")
        if rewind:
            os.lseek(descriptor, 0, os.SEEK_SET)
        return FileIdentity(
            path=path,
            byte_count=total,
            sha256=digest.hexdigest(),
            device=int(before.st_dev),
            inode=int(before.st_ino),
        )
    except OSError as exc:
        raise IsolationContractError(f"{label} descriptor could not be audited") from exc


def _verify_open_file_identity(
    descriptor: int,
    expected: FileIdentity,
    label: str,
) -> None:
    observed = _identity_from_open_fd(
        descriptor,
        label,
        path=expected.path,
    )
    if observed != expected:
        raise IsolationContractError(f"{label} open descriptor identity differs")


def _read_json_fd(
    descriptor: int,
    expected: FileIdentity,
    label: str,
) -> dict[str, Any]:
    _verify_open_file_identity(descriptor, expected, label)
    if expected.byte_count > MAX_JSON_BYTES:
        raise IsolationContractError(f"{label} is too large for a contract JSON")
    payload = bytearray()
    os.lseek(descriptor, 0, os.SEEK_SET)
    while True:
        chunk = os.read(descriptor, 1024 * 1024)
        if not chunk:
            break
        payload.extend(chunk)
    os.lseek(descriptor, 0, os.SEEK_SET)
    if len(payload) != expected.byte_count or hashlib.sha256(payload).hexdigest() != (
        expected.sha256
    ):
        raise IsolationContractError(f"{label} changed before JSON decoding")
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise IsolationContractError(f"{label} is invalid JSON") from exc
    if not isinstance(value, dict):
        raise IsolationContractError(f"{label} must be a JSON object")
    return value


def audit_directory_exact(
    path_value: Any,
    label: str,
    *,
    expected_files: set[str] | frozenset[str],
) -> DirectoryIdentity:
    """Audit one non-symlink directory as a closed set of regular files."""

    path = _resolved_without_symlink(path_value, label, directory=True)
    initial = os.lstat(path)
    observed_names: list[str] = []
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                if entry.name in {".", ".."}:
                    raise IsolationContractError(f"{label} has an invalid directory entry")
                info = entry.stat(follow_symlinks=False)
                if entry.is_symlink() or not stat.S_ISREG(info.st_mode):
                    raise IsolationContractError(
                        f"{label} contains a symlink or non-regular object: {entry.name}"
                    )
                observed_names.append(entry.name)
    except OSError as exc:
        raise IsolationContractError(f"{label} cannot be enumerated safely") from exc
    final = os.lstat(path)
    identity = (initial.st_dev, initial.st_ino, initial.st_mtime_ns, initial.st_ctime_ns)
    if (
        (final.st_dev, final.st_ino, final.st_mtime_ns, final.st_ctime_ns) != identity
        or path.is_symlink()
    ):
        raise IsolationContractError(f"{label} changed during directory enumeration")
    observed = tuple(sorted(observed_names))
    expected = tuple(sorted(expected_files))
    if observed != expected:
        raise IsolationContractError(
            f"{label} is not an exact closed file set; expected={list(expected)}, "
            f"observed={list(observed)}"
        )
    return DirectoryIdentity(
        path=str(path),
        device=int(initial.st_dev),
        inode=int(initial.st_ino),
        mtime_ns=int(initial.st_mtime_ns),
        ctime_ns=int(initial.st_ctime_ns),
        entries=observed,
    )


def _reaudit_directory(identity: DirectoryIdentity, label: str) -> None:
    observed = audit_directory_exact(
        identity.path,
        label,
        expected_files=set(identity.entries),
    )
    if observed != identity:
        raise IsolationContractError(f"{label} identity changed after static preflight")


def _reaudit_forbidden_files(
    forbidden_files: tuple[FileIdentity, ...] | list[FileIdentity],
) -> tuple[set[tuple[int, int]], set[tuple[int, str]]]:
    """Re-anchor forbidden files and return inode and byte-content deny-sets."""

    if not forbidden_files:
        raise IsolationContractError("forbidden file identity inventory is empty")
    refreshed: list[FileIdentity] = []
    for index, forbidden in enumerate(forbidden_files):
        observed = audit_regular_file(
            forbidden.path,
            f"namespace forbidden file {index}",
        )
        if observed != forbidden:
            raise IsolationContractError("forbidden file changed after static preflight")
        refreshed.append(observed)
    forbidden_inodes = {(item.device, item.inode) for item in refreshed}
    if len(forbidden_inodes) != len(refreshed):
        raise IsolationContractError("forbidden files alias after static preflight")
    forbidden_content = {(item.byte_count, item.sha256) for item in refreshed}
    return forbidden_inodes, forbidden_content


def _read_json_file(
    path_value: Any,
    label: str,
    *,
    expected_sha256: str | None = None,
) -> tuple[dict[str, Any], FileIdentity]:
    identity = audit_regular_file(path_value, label)
    if expected_sha256 is not None and identity.sha256 != _require_sha256(
        expected_sha256, f"expected {label} SHA-256"
    ):
        raise IsolationContractError(f"{label} SHA-256 differs from the reviewed identity")
    if identity.byte_count > MAX_JSON_BYTES:
        raise IsolationContractError(f"{label} is too large for a contract JSON")
    path = Path(identity.path)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags)
    try:
        opened = os.fstat(descriptor)
        if (opened.st_dev, opened.st_ino, opened.st_size) != (
            identity.device,
            identity.inode,
            identity.byte_count,
        ):
            raise IsolationContractError(f"{label} changed before JSON decoding")
        payload = bytearray()
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            payload.extend(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    if (after.st_dev, after.st_ino, after.st_size) != (
        identity.device,
        identity.inode,
        identity.byte_count,
    ):
        raise IsolationContractError(f"{label} changed during JSON decoding")
    if hashlib.sha256(payload).hexdigest() != identity.sha256:
        raise IsolationContractError(f"{label} bytes changed between anchored reads")
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise IsolationContractError(f"{label} is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise IsolationContractError(f"{label} must contain a JSON object")
    return value, identity


def _verify_self_hash(manifest: dict[str, Any], expected_schema: str, label: str) -> None:
    if manifest.get("schema") != expected_schema:
        raise IsolationContractError(f"{label} has the wrong schema")
    declared = _require_sha256(manifest.get("manifest_payload_sha256"), f"{label} payload")
    payload = dict(manifest)
    del payload["manifest_payload_sha256"]
    if _raw_boundary_canonical_sha256(payload) != declared:
        raise IsolationContractError(f"{label} self-hash is invalid")


def _safe_relative_path(value: Any, label: str) -> PurePosixPath:
    if not isinstance(value, str) or not value:
        raise IsolationContractError(f"{label} path must be a non-empty string")
    path = PurePosixPath(value)
    if (
        path.is_absolute()
        or ".." in path.parts
        or "." in path.parts
        or value != str(path)
    ):
        raise IsolationContractError(f"{label} path is not a safe relative path")
    return path


def _record_file(
    boundary_root: Path,
    record_value: Any,
    label: str,
    *,
    expected_relative: str | None = None,
    expected_parent: str | None = None,
) -> tuple[dict[str, Any], FileIdentity]:
    record = _require_exact_keys(
        record_value,
        {"path", "bytes", "file_sha256", "semantic_sha256"},
        f"{label} record",
    )
    relative = _safe_relative_path(record["path"], label)
    if expected_relative is not None and relative != PurePosixPath(expected_relative):
        raise IsolationContractError(f"{label} points to the wrong boundary path")
    if expected_parent is not None:
        parent = PurePosixPath(expected_parent)
        if relative.parent != parent and parent not in relative.parents:
            raise IsolationContractError(f"{label} escapes its contracted partition")
    byte_count = record["bytes"]
    if type(byte_count) is not int or byte_count < 0:
        raise IsolationContractError(f"{label} byte count is invalid")
    file_sha256 = _require_sha256(record["file_sha256"], f"{label} file")
    _require_sha256(record["semantic_sha256"], f"{label} semantic")
    path = boundary_root.joinpath(*relative.parts)
    identity = audit_regular_file(str(path), label)
    if identity.byte_count != byte_count or identity.sha256 != file_sha256:
        raise IsolationContractError(f"{label} file identity differs from its manifest record")
    return dict(record), identity


def _record_for_json(identity: FileIdentity, boundary_root: Path) -> dict[str, Any]:
    relative = Path(identity.path).relative_to(boundary_root).as_posix()
    return {
        "path": relative,
        "bytes": identity.byte_count,
        "file_sha256": identity.sha256,
        "semantic_sha256": identity.sha256,
    }


def _verify_materializer_identity(manifest: dict[str, Any], expected: str, label: str) -> None:
    if manifest.get("materializer_sha256") != expected:
        raise IsolationContractError(f"{label} materializer identity differs")


def _verify_source_scope(
    manifest: dict[str, Any],
    *,
    allowed_roles: set[str],
    label: str,
) -> tuple[dict[str, Any], ...]:
    sources = manifest.get("source_files")
    if not isinstance(sources, list):
        raise IsolationContractError(f"{label} source_files must be a list")
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(sources):
        if not isinstance(raw, dict):
            raise IsolationContractError(f"{label} source {index} must be an object")
        role = raw.get("role")
        if role not in allowed_roles:
            raise IsolationContractError(f"{label} includes a disallowed source role")
        relative = str(_safe_relative_path(raw.get("path"), f"{label} source {index}"))
        if relative in seen:
            raise IsolationContractError(f"{label} repeats a source path")
        seen.add(relative)
        byte_count = raw.get("bytes")
        if type(byte_count) is not int or byte_count <= 0:
            raise IsolationContractError(f"{label} source byte count is invalid")
        _require_sha256(raw.get("sha256"), f"{label} source SHA-256")
        result.append(dict(raw))
    return tuple(result)


def _verify_artifact_map(
    boundary_root: Path,
    value: Any,
    label: str,
    *,
    expected_parent: str,
) -> tuple[tuple[str, dict[str, Any], FileIdentity], ...]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise IsolationContractError(f"{label} artifacts must be an object")
    if not value:
        raise IsolationContractError(f"{label} artifacts must not be empty")
    results = []
    for name in sorted(value):
        if name != PurePosixPath(name).name or name in {".", ".."}:
            raise IsolationContractError(f"{label} artifact key is unsafe")
        record, identity = _record_file(
            boundary_root,
            value[name],
            f"{label} artifact {name}",
            expected_parent=expected_parent,
        )
        if PurePosixPath(record["path"]).name != name:
            raise IsolationContractError(f"{label} artifact key/path mismatch")
        results.append((name, record, identity))
    return tuple(results)


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def _locate_git() -> FileIdentity:
    if sys.platform == "linux":
        candidates = (Path("/usr/bin/git"), Path("/bin/git"))
    elif sys.platform == "win32":
        candidates = (
            Path("C:/Program Files/Git/cmd/git.exe"),
            Path("C:/Program Files/Git/bin/git.exe"),
        )
    else:
        candidates = ()
    for candidate in candidates:
        if candidate.is_file() and not candidate.is_symlink():
            return audit_regular_file(str(candidate), "git executable")
    raise IsolationContractError("git is unavailable at a fixed trusted system path")


def _validate_repository(repository_root: Path) -> FileIdentity:
    if Path.cwd().resolve(strict=True) != repository_root:
        raise IsolationContractError("cwd must be the reviewed repository root")
    git = _locate_git()
    clean_environment = {
        "PATH": str(Path(git.path).parent),
        "LANG": "C",
        "LC_ALL": "C",
    }
    for key in ("SYSTEMROOT", "WINDIR"):
        if os.environ.get(key):
            clean_environment[key] = os.environ[key]
    completed = subprocess.run(
        [git.path, "-C", str(repository_root), "rev-parse", "--show-toplevel"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        timeout=30,
        check=False,
        shell=False,
        close_fds=True,
        env=clean_environment,
    )
    if completed.returncode != 0:
        raise IsolationContractError("git rev-parse failed")
    try:
        observed = Path(completed.stdout.strip()).resolve(strict=True)
    except OSError as exc:
        raise IsolationContractError("git top-level is not resolvable") from exc
    if observed != repository_root:
        raise IsolationContractError("git top-level differs from the reviewed repository root")
    return git


def _load_policy(
    policy_path: Path,
    *,
    expected_policy_sha256: str,
) -> tuple[dict[str, Any], FileIdentity]:
    policy, identity = _read_json_file(
        str(Path(os.path.abspath(policy_path))),
        "isolation policy",
        expected_sha256=expected_policy_sha256,
    )
    _require_exact_keys(
        policy,
        {
            "schema",
            "repository_root",
            "boundary_root",
            "boundary_manifests",
            "materializer_script",
            "model_entry_script",
            "code_files",
            "runtime_files",
            "run_identity",
        },
        "isolation policy",
    )
    if policy["schema"] != POLICY_SCHEMA:
        raise IsolationContractError("isolation policy schema differs")
    return policy, identity


def _declared_file(
    value: Any,
    label: str,
    *,
    virtual_role: str | None,
) -> tuple[FileIdentity, str | None]:
    required = {"source_path", "bytes", "sha256"}
    if virtual_role is not None:
        required.add("virtual_path")
    declaration = _require_exact_keys(value, required, label)
    identity = audit_regular_file(declaration["source_path"], label)
    byte_count = declaration["bytes"]
    if type(byte_count) is not int or byte_count < 0:
        raise IsolationContractError(f"{label} declared byte count is invalid")
    sha256 = _require_sha256(declaration["sha256"], f"{label} declared")
    if identity.byte_count != byte_count or identity.sha256 != sha256:
        raise IsolationContractError(f"{label} differs from its reviewed declaration")
    if virtual_role is None:
        return identity, None
    virtual_value = declaration["virtual_path"]
    if not isinstance(virtual_value, str):
        raise IsolationContractError(f"{label} virtual_path must be a string")
    virtual = PurePosixPath(virtual_value)
    prefix = ALLOWED_VIRTUAL_PREFIXES[virtual_role]
    if (
        not virtual.is_absolute()
        or virtual == prefix
        or prefix not in virtual.parents
        or ".." in virtual.parts
        or "." in virtual.parts
    ):
        raise IsolationContractError(f"{label} virtual path escapes /scope/{virtual_role}")
    for reserved in RESERVED_VIRTUAL_PATHS:
        if virtual == reserved or virtual in reserved.parents or reserved in virtual.parents:
            raise IsolationContractError(f"{label} overlaps a reserved virtual path")
    return identity, str(virtual)


def _binding(role: str, identity: FileIdentity, virtual_path: str) -> Binding:
    return Binding(
        role=role,
        source_path=identity.path,
        virtual_path=virtual_path,
        byte_count=identity.byte_count,
        sha256=identity.sha256,
        device=identity.device,
        inode=identity.inode,
    )


def _artifact_binding(
    role: str,
    identity: FileIdentity,
) -> Binding:
    name = Path(identity.path).name
    prefix = ALLOWED_VIRTUAL_PREFIXES[role]
    return _binding(role, identity, str(prefix / name))


def _validate_boolean(manifest: dict[str, Any], key: str, expected: bool, label: str) -> None:
    if type(manifest.get(key)) is not bool or manifest[key] is not expected:
        raise IsolationContractError(f"{label} requires {key}={expected}")


def static_preflight(
    policy_path: Path,
    *,
    expected_policy_sha256: str,
    expected_verifier_sha256: str,
    verify_repository: bool = True,
) -> StaticPreflight:
    """Validate exact inputs and return a non-authorizing isolation plan."""

    verifier = audit_regular_file(str(Path(__file__).resolve(strict=True)), "isolation verifier")
    if verifier.sha256 != _require_sha256(
        expected_verifier_sha256, "reviewed isolation verifier"
    ):
        raise IsolationContractError("isolation verifier differs from reviewed identity")
    policy, policy_identity = _load_policy(
        policy_path,
        expected_policy_sha256=expected_policy_sha256,
    )
    repository_root = _resolved_without_symlink(
        policy["repository_root"], "repository root", directory=True
    )
    repository_git = _validate_repository(repository_root) if verify_repository else None
    boundary_root = _resolved_without_symlink(
        policy["boundary_root"], "raw boundary root", directory=True
    )
    if not _is_within(boundary_root, repository_root) or boundary_root == repository_root:
        raise IsolationContractError("raw boundary root must be strictly inside the repository")

    manifests = _require_exact_keys(
        policy["boundary_manifests"],
        {
            "training_sha256",
            "validation_sha256",
            "complete_sha256",
            "source_inventory_sha256",
        },
        "boundary manifests",
    )
    training_expected = _require_sha256(
        manifests["training_sha256"], "reviewed training manifest"
    )
    validation_expected = _require_sha256(
        manifests["validation_sha256"], "reviewed validation manifest"
    )
    complete_expected = _require_sha256(
        manifests["complete_sha256"], "reviewed complete manifest"
    )
    source_inventory_expected = _require_sha256(
        manifests["source_inventory_sha256"], "reviewed source inventory"
    )

    materializer, _ = _declared_file(
        policy["materializer_script"], "materializer script", virtual_role=None
    )
    if not _is_within(Path(materializer.path), repository_root):
        raise IsolationContractError("materializer script must be inside the repository")
    model_entry, _ = _declared_file(
        policy["model_entry_script"], "model entry script", virtual_role=None
    )
    if not _is_within(Path(model_entry.path), repository_root):
        raise IsolationContractError("model entry script must be inside the repository")

    complete, complete_identity = _read_json_file(
        str(boundary_root / "complete.json"),
        "boundary complete manifest",
        expected_sha256=complete_expected,
    )
    _verify_self_hash(complete, COMPLETE_SCHEMA, "boundary complete manifest")
    for key in (
        "canonical_manifest_published_last",
        "overwrite_or_resume_performed",
        "scientific_jobs_started",
        "future_evaluation_started",
        "os_level_isolation_established",
    ):
        expected = key == "canonical_manifest_published_last"
        _validate_boolean(complete, key, expected, "boundary complete manifest")

    validation_record, validation_record_identity = _record_file(
        boundary_root,
        complete.get("validation_visible_manifest"),
        "validation visible manifest",
        expected_relative="validation_visible/manifest.json",
    )
    if validation_record_identity.sha256 != validation_expected:
        raise IsolationContractError("validation manifest differs from reviewed identity")
    future_record, future_identity = _record_file(
        boundary_root,
        complete.get("sealed_future_preparatory_manifest"),
        "sealed future manifest",
        expected_relative="sealed_future_preparatory/manifest.json",
    )
    audit_record, audit_identity = _record_file(
        boundary_root,
        complete.get("audit_manifest"),
        "source audit manifest",
        expected_relative="audit_not_for_model_process/source_inventory_manifest.json",
    )
    validation, validation_identity = _read_json_file(
        validation_record_identity.path,
        "validation manifest",
        expected_sha256=validation_record_identity.sha256,
    )
    future, _future_json_identity = _read_json_file(
        future_identity.path,
        "sealed future manifest",
        expected_sha256=future_identity.sha256,
    )
    audit, _audit_json_identity = _read_json_file(
        audit_identity.path,
        "source audit manifest",
        expected_sha256=audit_identity.sha256,
    )
    _verify_self_hash(validation, VALIDATION_SCHEMA, "validation manifest")
    _verify_self_hash(future, FUTURE_SCHEMA, "sealed future manifest")
    _verify_self_hash(audit, AUDIT_SCHEMA, "source audit manifest")

    training_record, training_record_identity = _record_file(
        boundary_root,
        validation.get("training_graph_input_manifest"),
        "training graph input manifest",
        expected_relative="training_graph_input/manifest.json",
    )
    if training_record_identity.sha256 != training_expected:
        raise IsolationContractError("training manifest differs from reviewed identity")
    training, training_identity = _read_json_file(
        training_record_identity.path,
        "training graph input manifest",
        expected_sha256=training_record_identity.sha256,
    )
    _verify_self_hash(training, TRAINING_SCHEMA, "training graph input manifest")

    for manifest, label in (
        (training, "training graph input manifest"),
        (validation, "validation manifest"),
        (future, "sealed future manifest"),
        (audit, "source audit manifest"),
        (complete, "boundary complete manifest"),
    ):
        if manifest.get("scale_id") != EXPECTED_SCALE_ID:
            raise IsolationContractError(f"{label} has the wrong scale identity")

    materializer_sha256 = materializer.sha256
    for manifest, label in (
        (future, "sealed future manifest"),
        (audit, "source audit manifest"),
    ):
        _verify_materializer_identity(manifest, materializer_sha256, label)
    for manifest, label in (
        (training, "training graph input manifest"),
        (validation, "validation manifest"),
    ):
        _validate_boolean(manifest, "full_materializer_identity_included", False, label)
        if "materializer_sha256" in manifest:
            raise IsolationContractError(
                f"{label} leaks the full materializer identity into the model-visible view"
            )

    _validate_boolean(
        training,
        "validation_observation_identity_included",
        False,
        "training graph input manifest",
    )
    _validate_boolean(
        training,
        "future_observation_identity_included",
        False,
        "training graph input manifest",
    )
    _validate_boolean(training, "scientific_jobs_started", False, "training graph input manifest")
    if training.get("permitted_use") != (
        "training_graph_fit_and_training_only_spectral_structure"
    ):
        raise IsolationContractError("training manifest permitted-use contract differs")
    _validate_boolean(
        validation, "future_observation_identity_included", False, "validation manifest"
    )
    _validate_boolean(validation, "future_evaluation_permitted", False, "validation manifest")
    _validate_boolean(validation, "validation_selection_permitted", True, "validation manifest")
    _validate_boolean(validation, "scientific_jobs_started", False, "validation manifest")
    _validate_boolean(
        validation, "os_level_future_isolation_established", False, "validation manifest"
    )
    _validate_boolean(
        validation, "sealed_future_directory_must_not_be_mounted", True, "validation manifest"
    )
    if validation.get("formal_runner_allowed_input_directories") != [
        "training_graph_input",
        "validation_visible",
    ]:
        raise IsolationContractError("validation manifest allowed-directory contract differs")
    _validate_boolean(future, "preparatory_only", True, "sealed future manifest")
    _validate_boolean(
        future, "future_observation_identity_included", True, "sealed future manifest"
    )
    _validate_boolean(future, "future_evaluation_started", False, "sealed future manifest")
    _validate_boolean(future, "authorization_for_test_once", False, "sealed future manifest")
    _validate_boolean(
        future, "os_level_isolation_established", False, "sealed future manifest"
    )
    _validate_boolean(audit, "scientific_jobs_started", False, "source audit manifest")
    _validate_boolean(audit, "no_pickle_used", True, "source audit manifest")
    _validate_boolean(audit, "overwrite_or_resume_performed", False, "source audit manifest")
    _validate_boolean(audit, "os_level_isolation_established", False, "source audit manifest")

    training_sources = _verify_source_scope(
        training,
        allowed_roles={"metadata", "training"},
        label="training graph input manifest",
    )
    validation_sources = _verify_source_scope(
        validation,
        allowed_roles={"metadata", "training", "validation"},
        label="validation manifest",
    )
    future_sources = _verify_source_scope(
        future,
        allowed_roles={"future"},
        label="sealed future manifest",
    )
    expected_source_counts = {
        "training": {"training": 14, "validation": 0, "future": 0},
        "validation": {"training": 14, "validation": 7, "future": 0},
        "future": {"training": 0, "validation": 0, "future": 7},
    }
    for manifest, label in (
        (training, "training"),
        (validation, "validation"),
        (future, "future"),
    ):
        if manifest.get("source_observation_identity_counts") != expected_source_counts[label]:
            raise IsolationContractError(f"{label} source identity counts differ")
    full_inventory = audit.get("full_source_inventory")
    if not isinstance(full_inventory, list) or not full_inventory:
        raise IsolationContractError("source audit manifest lacks its full source inventory")
    inventory_roles = {entry.get("role") for entry in full_inventory if isinstance(entry, dict)}
    if inventory_roles != {"metadata", "training", "validation", "future"}:
        raise IsolationContractError("source audit inventory does not cover all split roles")
    inventory_role_counts = {
        role: sum(entry.get("role") == role for entry in full_inventory if isinstance(entry, dict))
        for role in ("metadata", "training", "validation", "future")
    }
    if inventory_role_counts != {"metadata": 1, "training": 14, "validation": 7, "future": 7}:
        raise IsolationContractError("source audit inventory has the wrong split counts")
    for entry in full_inventory:
        if not isinstance(entry, dict):
            raise IsolationContractError("source audit inventory entry must be an object")
        _safe_relative_path(entry.get("path"), "source audit inventory")
        _require_sha256(entry.get("sha256"), "source audit inventory")
        if type(entry.get("bytes")) is not int or entry["bytes"] <= 0:
            raise IsolationContractError("source audit inventory byte count is invalid")
    expected_inventory_sha = _raw_boundary_canonical_sha256(
        {
            "schema": "stage2_fixed_source_inventory_v1",
            "files": [dict(record) for record in full_inventory],
        }
    )
    if audit.get("full_source_inventory_sha256") != expected_inventory_sha:
        raise IsolationContractError("source audit inventory self-identity differs")
    if expected_inventory_sha != source_inventory_expected:
        raise IsolationContractError("source audit inventory differs from the reviewed identity")
    expected_training_sources = tuple(
        dict(entry) for entry in full_inventory if entry.get("role") in {"metadata", "training"}
    )
    expected_validation_sources = tuple(
        dict(entry)
        for entry in full_inventory
        if entry.get("role") in {"metadata", "training", "validation"}
    )
    expected_future_sources = tuple(
        dict(entry) for entry in full_inventory if entry.get("role") == "future"
    )
    if training_sources != expected_training_sources:
        raise IsolationContractError("training manifest source view differs from source audit")
    if validation_sources != expected_validation_sources:
        raise IsolationContractError("validation manifest source view differs from source audit")
    if future_sources != expected_future_sources:
        raise IsolationContractError("future manifest source view differs from source audit")

    raw_source_identities: list[FileIdentity] = []
    raw_source_paths: set[str] = set()
    for index, source_record in enumerate(full_inventory):
        relative = _safe_relative_path(
            source_record["path"], f"raw source inventory entry {index}"
        )
        source_path = repository_root.joinpath(*relative.parts)
        identity = audit_regular_file(str(source_path), f"raw source file {index}")
        if (
            identity.byte_count != source_record["bytes"]
            or identity.sha256 != source_record["sha256"]
        ):
            raise IsolationContractError(
                f"raw source file {index} differs from the reviewed inventory"
            )
        if identity.path in raw_source_paths:
            raise IsolationContractError("raw source inventory repeats one real path")
        raw_source_paths.add(identity.path)
        raw_source_identities.append(identity)

    if validation.get("training_graph_input_manifest") != training_record:
        raise IsolationContractError("validation/training manifest record disagreement")
    if future.get("frozen_training_graph_manifest_sha256") != training_identity.sha256:
        raise IsolationContractError("sealed future is not bound to the training manifest")
    if audit.get("validation_visible_manifest") != validation_record:
        raise IsolationContractError("source audit/validation manifest record disagreement")
    if audit.get("sealed_future_preparatory_manifest") != future_record:
        raise IsolationContractError("source audit/future manifest record disagreement")

    training_artifacts = _verify_artifact_map(
        boundary_root,
        training.get("artifacts"),
        "training",
        expected_parent="training_graph_input",
    )
    validation_artifacts = _verify_artifact_map(
        boundary_root,
        validation.get("validation_artifacts"),
        "validation",
        expected_parent="validation_visible",
    )
    future_artifacts = _verify_artifact_map(
        boundary_root,
        future.get("artifacts"),
        "sealed future",
        expected_parent="sealed_future_preparatory",
    )
    if validation.get("training_artifacts") != training.get("artifacts"):
        raise IsolationContractError("validation manifest changes the training artifact records")
    for observed, expected, label in (
        ({name for name, _, _ in training_artifacts}, EXPECTED_TRAINING_ARTIFACTS, "training"),
        (
            {name for name, _, _ in validation_artifacts},
            EXPECTED_VALIDATION_ARTIFACTS,
            "validation",
        ),
        ({name for name, _, _ in future_artifacts}, EXPECTED_FUTURE_ARTIFACTS, "future"),
    ):
        if observed != expected:
            raise IsolationContractError(f"{label} artifact inventory is not exact")

    sealed_directory = audit_directory_exact(
        str(boundary_root / "sealed_future_preparatory"),
        "sealed future directory",
        expected_files={"manifest.json", *EXPECTED_FUTURE_ARTIFACTS},
    )
    source_audit_directory = audit_directory_exact(
        str(boundary_root / "audit_not_for_model_process"),
        "source audit directory",
        expected_files={"source_inventory_manifest.json"},
    )

    run_identity = _require_exact_keys(
        policy["run_identity"], {"uid", "gid"}, "run identity"
    )
    run_uid = run_identity["uid"]
    run_gid = run_identity["gid"]
    if type(run_uid) is not int or run_uid < 1 or type(run_gid) is not int or run_gid < 1:
        raise IsolationContractError("run uid/gid must be positive non-root integers")

    bindings: list[Binding] = [
        _artifact_binding("training_graph_input", training_identity),
        _artifact_binding("validation_visible", validation_identity),
    ]
    bindings.extend(
        _artifact_binding("training_graph_input", identity)
        for _name, _record, identity in training_artifacts
    )
    bindings.extend(
        _artifact_binding("validation_visible", identity)
        for _name, _record, identity in validation_artifacts
    )

    declared_code = policy["code_files"]
    declared_runtime = policy["runtime_files"]
    if not isinstance(declared_code, list) or not declared_code:
        raise IsolationContractError("code_files must be a non-empty list")
    if not isinstance(declared_runtime, list) or not declared_runtime:
        raise IsolationContractError("runtime_files must be a non-empty list")
    for role, declarations in (("code", declared_code), ("runtime", declared_runtime)):
        for index, declaration in enumerate(declarations):
            identity, virtual = _declared_file(
                declaration,
                f"{role} file {index}",
                virtual_role=role,
            )
            assert virtual is not None
            if role == "code" and not _is_within(Path(identity.path), repository_root):
                raise IsolationContractError("every code file must be inside the repository")
            bindings.append(_binding(role, identity, virtual))

    code_identities = {
        (binding.source_path, binding.byte_count, binding.sha256)
        for binding in bindings
        if binding.role == "code"
    }
    if (model_entry.path, model_entry.byte_count, model_entry.sha256) not in code_identities:
        raise IsolationContractError("model entry script must appear in the exact code allowlist")

    forbidden_files_unsorted = [
        *raw_source_identities,
        future_identity,
        *(identity for _name, _record, identity in future_artifacts),
        audit_identity,
        complete_identity,
    ]
    forbidden_files_by_path = {identity.path: identity for identity in forbidden_files_unsorted}
    if len(forbidden_files_by_path) != len(forbidden_files_unsorted):
        raise IsolationContractError("forbidden file inventory repeats one real path")
    forbidden_files = tuple(
        sorted(forbidden_files_by_path.values(), key=lambda identity: identity.path)
    )
    forbidden_paths = {
        sealed_directory.path,
        source_audit_directory.path,
        *(identity.path for identity in forbidden_files),
    }
    forbidden_resolved = {Path(os.path.abspath(path)) for path in forbidden_paths}

    virtual_seen: set[str] = set()
    source_seen: set[str] = set()
    inode_seen: set[tuple[int, int]] = set()
    forbidden_inodes = {(identity.device, identity.inode) for identity in forbidden_files}
    forbidden_content = {
        (identity.byte_count, identity.sha256) for identity in forbidden_files
    }
    if len(forbidden_inodes) != len(forbidden_files):
        raise IsolationContractError("two forbidden files unexpectedly alias one inode")
    for binding in bindings:
        if binding.virtual_path in virtual_seen:
            raise IsolationContractError("two allowlisted files share one virtual path")
        if binding.source_path in source_seen:
            raise IsolationContractError("one host file is allowlisted more than once")
        if (binding.device, binding.inode) in inode_seen:
            raise IsolationContractError("two allowlisted paths alias one inode")
        if (binding.device, binding.inode) in forbidden_inodes:
            raise IsolationContractError("an allowlisted file aliases a forbidden inode")
        if (binding.byte_count, binding.sha256) in forbidden_content:
            raise IsolationContractError("an allowlisted file copies forbidden content")
        binding_path = Path(binding.source_path)
        if any(
            binding_path == forbidden
            or _is_within(binding_path, forbidden)
            or _is_within(forbidden, binding_path)
            for forbidden in forbidden_resolved
        ):
            raise IsolationContractError("an allowlisted file overlaps a forbidden host path")
        virtual_seen.add(binding.virtual_path)
        source_seen.add(binding.source_path)
        inode_seen.add((binding.device, binding.inode))

    ordered_bindings = tuple(sorted(bindings, key=lambda item: item.virtual_path))
    forbidden_host = tuple(sorted(str(path) for path in forbidden_resolved))
    forbidden_virtual = tuple(str(path) for path in RESERVED_VIRTUAL_PATHS)
    plan_payload = {
        "schema": PLAN_SCHEMA,
        "policy_sha256": policy_identity.sha256,
        "verifier_sha256": verifier.sha256,
        "boundary_complete_sha256": complete_identity.sha256,
        "training_manifest_sha256": training_identity.sha256,
        "validation_manifest_sha256": validation_identity.sha256,
        "sealed_future_manifest_sha256": future_identity.sha256,
        "source_audit_manifest_sha256": audit_identity.sha256,
        "materializer_script_sha256": materializer.sha256,
        "model_entry_script_sha256": model_entry.sha256,
        "repository_git_sha256": repository_git.sha256 if repository_git else None,
        "bindings": [asdict(binding) for binding in ordered_bindings],
        "forbidden_files": [asdict(identity) for identity in forbidden_files],
        "guarded_directories": [
            asdict(sealed_directory),
            asdict(source_audit_directory),
        ],
        "forbidden_host_paths": list(forbidden_host),
        "forbidden_virtual_paths": list(forbidden_virtual),
        "run_uid": run_uid,
        "run_gid": run_gid,
        "scientific_command_included": False,
    }
    plan_sha256 = _canonical_sha256(plan_payload)
    return StaticPreflight(
        policy_sha256=policy_identity.sha256,
        verifier_sha256=verifier.sha256,
        boundary_complete_sha256=complete_identity.sha256,
        training_manifest_sha256=training_identity.sha256,
        validation_manifest_sha256=validation_identity.sha256,
        sealed_future_manifest_sha256=future_identity.sha256,
        source_audit_manifest_sha256=audit_identity.sha256,
        materializer_script_sha256=materializer.sha256,
        model_entry_script_sha256=model_entry.sha256,
        repository_git_sha256=repository_git.sha256 if repository_git else None,
        bindings=ordered_bindings,
        forbidden_files=forbidden_files,
        guarded_directories=(sealed_directory, source_audit_directory),
        forbidden_host_paths=forbidden_host,
        forbidden_virtual_paths=forbidden_virtual,
        run_uid=run_uid,
        run_gid=run_gid,
        plan_sha256=plan_sha256,
    )


def static_preflight_record(preflight: StaticPreflight) -> dict[str, Any]:
    """Return a deterministic, explicitly non-authorizing static result."""

    return {
        "event": "stage2_os_isolation_static_preflight_passed",
        "schema": PLAN_SCHEMA,
        "plan_sha256": preflight.plan_sha256,
        "policy_sha256": preflight.policy_sha256,
        "verifier_sha256": preflight.verifier_sha256,
        "boundary_complete_sha256": preflight.boundary_complete_sha256,
        "training_manifest_sha256": preflight.training_manifest_sha256,
        "validation_manifest_sha256": preflight.validation_manifest_sha256,
        "sealed_future_manifest_sha256": preflight.sealed_future_manifest_sha256,
        "source_audit_manifest_sha256": preflight.source_audit_manifest_sha256,
        "materializer_script_sha256": preflight.materializer_script_sha256,
        "model_entry_script_sha256": preflight.model_entry_script_sha256,
        "repository_git_sha256": preflight.repository_git_sha256,
        "allowed_file_count": len(preflight.bindings),
        "forbidden_file_identity_count": len(preflight.forbidden_files),
        "guarded_directory_count": len(preflight.guarded_directories),
        "forbidden_host_path_count": len(preflight.forbidden_host_paths),
        "forbidden_virtual_paths": list(preflight.forbidden_virtual_paths),
        "file_level_allowlist_complete_for_proof": True,
        "os_level_future_isolation_proven": False,
        "scientific_launch_permitted": False,
        "scientific_command_included": False,
        "proof_execution_performed": False,
        "runtime_execve_tested": False,
        "runtime_dependency_closure_proven": False,
        "network_namespace_isolated": False,
        "ipc_namespace_isolated": False,
        "required_next_action": (
            "separately_authorized_execute_proof_on_node001_through_node007"
        ),
    }


def _write_exclusive_at(
    parent_fd: int,
    name: str,
    payload: bytes,
    mode: int,
    *,
    label: str,
) -> int:
    if not name or name in {".", ".."} or "/" in name or "\x00" in name:
        raise IsolationContractError(f"{label} has an unsafe dirfd-relative name")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(name, flags, mode, dir_fd=parent_fd)
    try:
        os.fchmod(descriptor, mode)
        written = 0
        while written < len(payload):
            count = os.write(descriptor, payload[written:])
            if count <= 0:
                raise IsolationContractError("exclusive proof artifact write made no progress")
            written += count
        os.fsync(descriptor)
        observed = os.fstat(descriptor)
        if not stat.S_ISREG(observed.st_mode) or observed.st_size != len(payload):
            raise IsolationContractError("exclusive proof artifact identity is invalid")
        read_flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
        if hasattr(os, "O_NOFOLLOW"):
            read_flags |= os.O_NOFOLLOW
        read_descriptor = os.open(name, read_flags, dir_fd=parent_fd)
        read_info = os.fstat(read_descriptor)
        if (
            read_info.st_dev,
            read_info.st_ino,
            read_info.st_size,
        ) != (observed.st_dev, observed.st_ino, observed.st_size):
            os.close(read_descriptor)
            raise IsolationContractError("exclusive proof artifact changed before reopen")
        os.close(descriptor)
        return read_descriptor
    except BaseException:
        try:
            os.close(descriptor)
        except OSError:
            pass
        raise


def _directory_open_flags() -> int:
    return (
        os.O_RDONLY
        | getattr(os, "O_DIRECTORY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
    )


def _audit_proof_tree_exact_fd(
    root_fd: int,
    bindings: tuple[Binding, ...],
    *,
    mounted: bool,
) -> None:
    """Audit the proof tree through its pinned root descriptor only."""

    expected_by_path = {
        PurePosixPath(binding.virtual_path).relative_to("/").as_posix(): binding
        for binding in bindings
    }
    expected_directories = {""}
    for file_name in expected_by_path:
        parent = PurePosixPath(file_name).parent
        while str(parent) != ".":
            expected_directories.add(str(parent))
            parent = parent.parent
    observed_files: set[str] = set()
    observed_directories = {""}

    def scan(directory_fd: int, relative: PurePosixPath) -> None:
        try:
            names = sorted(os.listdir(directory_fd))
        except OSError as exc:
            raise IsolationContractError("proof tree directory cannot be listed by fd") from exc
        for name in names:
            if not name or name in {".", ".."} or "/" in name:
                raise IsolationContractError("proof tree contains an unsafe entry name")
            info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
            child_relative = relative / name
            relative_text = child_relative.as_posix()
            if stat.S_ISDIR(info.st_mode):
                child_fd = os.open(name, _directory_open_flags(), dir_fd=directory_fd)
                try:
                    observed_directories.add(relative_text)
                    scan(child_fd, child_relative)
                finally:
                    os.close(child_fd)
                continue
            if not stat.S_ISREG(info.st_mode):
                raise IsolationContractError("proof tree contains a symlink/non-regular file")
            binding = expected_by_path.get(relative_text)
            if binding is None:
                raise IsolationContractError("proof root tree differs from exact mount targets")
            if not mounted and info.st_size != 0:
                raise IsolationContractError("proof tree mount placeholder is not empty")
            if mounted and (info.st_dev, info.st_ino, info.st_size) != (
                binding.device,
                binding.inode,
                binding.byte_count,
            ):
                raise IsolationContractError("mounted proof-tree inode identity differs")
            observed_files.add(relative_text)

    scan(root_fd, PurePosixPath("."))
    if observed_files != set(expected_by_path) or observed_directories != (
        expected_directories
    ):
        raise IsolationContractError("proof root tree differs from the exact mount-target tree")


def _audit_proof_tree_exact(proof_root: Path, bindings: tuple[Binding, ...]) -> None:
    if sys.platform == "linux":
        root = _resolved_without_symlink(str(proof_root), "proof root", directory=True)
        descriptor = os.open(root, _directory_open_flags())
        try:
            _audit_proof_tree_exact_fd(descriptor, bindings, mounted=False)
        finally:
            os.close(descriptor)
        return
    root = _resolved_without_symlink(str(proof_root), "proof root", directory=True)
    expected_files = {
        PurePosixPath(binding.virtual_path).relative_to("/").as_posix()
        for binding in bindings
    }
    expected_directories = {""}
    for file_name in expected_files:
        parent = PurePosixPath(file_name).parent
        while str(parent) != ".":
            expected_directories.add(str(parent))
            parent = parent.parent
    observed_files: set[str] = set()
    observed_directories = {""}
    for current, directory_names, file_names in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        relative_current = current_path.relative_to(root)
        for name in directory_names:
            path = current_path / name
            info = os.lstat(path)
            if path.is_symlink() or not stat.S_ISDIR(info.st_mode):
                raise IsolationContractError("proof tree contains a symlink/non-directory")
            observed_directories.add((relative_current / name).as_posix())
        for name in file_names:
            path = current_path / name
            info = os.lstat(path)
            if path.is_symlink() or not stat.S_ISREG(info.st_mode):
                raise IsolationContractError("proof tree contains a symlink/non-regular file")
            if info.st_size != 0:
                raise IsolationContractError("proof tree mount placeholder is not empty")
            observed_files.add((relative_current / name).as_posix())
    if observed_files != expected_files or observed_directories != expected_directories:
        raise IsolationContractError("proof root tree differs from the exact mount-target tree")


def _preflight_payload(preflight: StaticPreflight) -> dict[str, Any]:
    return {
        "schema": PLAN_SCHEMA,
        "plan_sha256": preflight.plan_sha256,
        "policy_sha256": preflight.policy_sha256,
        "verifier_sha256": preflight.verifier_sha256,
        "boundary_complete_sha256": preflight.boundary_complete_sha256,
        "training_manifest_sha256": preflight.training_manifest_sha256,
        "validation_manifest_sha256": preflight.validation_manifest_sha256,
        "sealed_future_manifest_sha256": preflight.sealed_future_manifest_sha256,
        "source_audit_manifest_sha256": preflight.source_audit_manifest_sha256,
        "materializer_script_sha256": preflight.materializer_script_sha256,
        "model_entry_script_sha256": preflight.model_entry_script_sha256,
        "repository_git_sha256": preflight.repository_git_sha256,
        "bindings": [asdict(binding) for binding in preflight.bindings],
        "forbidden_files": [asdict(identity) for identity in preflight.forbidden_files],
        "guarded_directories": [
            asdict(identity) for identity in preflight.guarded_directories
        ],
        "forbidden_host_paths": list(preflight.forbidden_host_paths),
        "forbidden_virtual_paths": list(preflight.forbidden_virtual_paths),
        "run_uid": preflight.run_uid,
        "run_gid": preflight.run_gid,
        "scientific_command_included": False,
    }


def _locate_unshare() -> FileIdentity:
    for candidate in (Path("/usr/bin/unshare"), Path("/bin/unshare")):
        if candidate.is_file() and not candidate.is_symlink():
            return audit_regular_file(str(candidate), "unshare executable")
    raise IsolationContractError("unshare is unavailable at a fixed trusted system path")


def _verify_proof_root_path_identity(
    proof_root: Path,
    root_fd: int,
    *,
    expected_device: int,
    expected_inode: int,
) -> None:
    """Reject a rename/replacement of the direct /tmp child behind a pinned fd."""

    anchored = _resolved_without_symlink(str(proof_root), "proof root", directory=True)
    opened = os.fstat(root_fd)
    named = os.lstat(anchored)
    expected = (expected_device, expected_inode)
    if (
        (opened.st_dev, opened.st_ino) != expected
        or (named.st_dev, named.st_ino) != expected
        or not stat.S_ISDIR(opened.st_mode)
        or not stat.S_ISDIR(named.st_mode)
        or opened.st_uid != 0
        or named.st_uid != 0
    ):
        raise IsolationContractError("proof root pathname and pinned identity differ")


def _prepare_proof_root(
    preflight: StaticPreflight,
    proof_root_value: str,
    *,
    backend: str,
    verifier: FileIdentity,
    controller_python: FileIdentity,
    unshare: FileIdentity,
) -> ProofMaterialization:
    proof_root = _normalized_absolute(proof_root_value, "proof root")
    temp_root = _resolved_without_symlink("/tmp", "trusted temporary root", directory=True)
    if not _same_path(proof_root.parent, temp_root):
        raise IsolationContractError("proof root must be a direct new child of /tmp")
    if proof_root.name in {"", ".", ".."}:
        raise IsolationContractError("proof root name is invalid")
    plan_path = proof_root.with_name(f"{proof_root.name}.namespace_plan.json")
    temp_fd = os.open(temp_root, _directory_open_flags())
    temp_info = os.fstat(temp_fd)
    if not stat.S_ISDIR(temp_info.st_mode) or temp_info.st_uid != 0:
        os.close(temp_fd)
        raise IsolationContractError("trusted /tmp descriptor is not a root-owned directory")
    for name, label in (
        (proof_root.name, "proof root"),
        (plan_path.name, "proof namespace plan"),
    ):
        try:
            os.stat(name, dir_fd=temp_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            os.close(temp_fd)
            raise IsolationContractError(f"{label} already exists")
    try:
        os.mkdir(proof_root.name, mode=0o700, dir_fd=temp_fd)
    except OSError as exc:
        os.close(temp_fd)
        raise IsolationContractError("proof root could not be created exclusively") from exc
    root_fd: int | None = None
    try:
        root_fd = os.open(proof_root.name, _directory_open_flags(), dir_fd=temp_fd)
        root_info = os.fstat(root_fd)
    except BaseException:
        if root_fd is not None:
            os.close(root_fd)
        os.close(temp_fd)
        raise
    if not stat.S_ISDIR(root_info.st_mode) or root_info.st_uid != 0:
        os.close(root_fd)
        os.close(temp_fd)
        raise IsolationContractError("new proof root is not a root-owned directory")

    try:
        procfs = _procfs_identity()
        proof_root_mount_id = _fd_mount_id(root_fd)
        parent_mount_namespace = os.readlink("/proc/self/ns/mnt")
        parent_user_namespace = os.readlink("/proc/self/ns/user")
    except BaseException:
        os.close(root_fd)
        os.close(temp_fd)
        raise

    namespace_plan = {
        **_preflight_payload(preflight),
        "proof_root": str(proof_root),
        "backend": backend,
        "controller_python_sha256": controller_python.sha256,
        "unshare_sha256": unshare.sha256,
        "verifier_identity": asdict(verifier),
        "controller_python_identity": asdict(controller_python),
        "unshare_identity": asdict(unshare),
        "proof_root_device": int(root_info.st_dev),
        "proof_root_inode": int(root_info.st_ino),
        "proof_root_mount_id": proof_root_mount_id,
        "procfs_magic": procfs.magic,
        "procfs_mount_id": procfs.mount_id,
        "proc_self_fd_mount_id": procfs.self_fd_mount_id,
        "procfs_device": procfs.device,
        "procfs_inode": procfs.inode,
        "parent_mount_namespace": parent_mount_namespace,
        "parent_user_namespace": parent_user_namespace,
    }
    namespace_plan_sha256 = _canonical_sha256(namespace_plan)
    plan_fd: int | None = None
    try:
        plan_fd = _write_exclusive_at(
            temp_fd,
            plan_path.name,
            _canonical_bytes(namespace_plan),
            0o400,
            label="proof namespace plan",
        )
        plan_identity = _identity_from_open_fd(
            plan_fd,
            "proof namespace plan",
            path=str(plan_path),
        )
        directory_fds: dict[str, int] = {"": os.dup(root_fd)}
        directories = {
            PurePosixPath(binding.virtual_path).relative_to("/").parent.as_posix()
            for binding in preflight.bindings
        }
        expanded_directories = {""}
        for directory in directories:
            cursor = PurePosixPath(directory)
            while str(cursor) != ".":
                expanded_directories.add(cursor.as_posix())
                cursor = cursor.parent
        try:
            for relative in sorted(
                expanded_directories - {""},
                key=lambda item: len(PurePosixPath(item).parts),
            ):
                relative_path = PurePosixPath(relative)
                parent_text = relative_path.parent.as_posix()
                if parent_text == ".":
                    parent_text = ""
                parent_fd = directory_fds[parent_text]
                os.mkdir(relative_path.name, mode=0o700, dir_fd=parent_fd)
                directory_fds[relative] = os.open(
                    relative_path.name,
                    _directory_open_flags(),
                    dir_fd=parent_fd,
                )
            for binding in preflight.bindings:
                relative = PurePosixPath(binding.virtual_path).relative_to("/")
                parent_text = relative.parent.as_posix()
                if parent_text == ".":
                    parent_text = ""
                placeholder_fd = _write_exclusive_at(
                    directory_fds[parent_text],
                    relative.name,
                    b"",
                    0o400,
                    label="proof mount placeholder",
                )
                os.close(placeholder_fd)
            for descriptor in directory_fds.values():
                os.fchmod(descriptor, 0o555)
        finally:
            for descriptor in directory_fds.values():
                os.close(descriptor)
        _audit_proof_tree_exact_fd(root_fd, preflight.bindings, mounted=False)
        _verify_proof_root_path_identity(
            proof_root,
            root_fd,
            expected_device=int(root_info.st_dev),
            expected_inode=int(root_info.st_ino),
        )
        if _fd_mount_id(root_fd) != namespace_plan["proof_root_mount_id"]:
            raise IsolationContractError("proof root mount identity changed during materialization")
        return ProofMaterialization(
            proof_root=proof_root,
            plan_path=plan_path,
            namespace_plan_sha256=namespace_plan_sha256,
            temp_fd=temp_fd,
            root_fd=root_fd,
            plan_fd=plan_fd,
            plan_identity=plan_identity,
            root_device=int(root_info.st_dev),
            root_inode=int(root_info.st_ino),
        )
    except BaseException:
        if plan_fd is not None:
            os.close(plan_fd)
        os.close(root_fd)
        os.close(temp_fd)
        raise


MS_RDONLY = 1
MS_NOSUID = 2
MS_NODEV = 4
MS_NOEXEC = 8
MS_REMOUNT = 32
MS_BIND = 4096
MS_REC = 16384
MS_PRIVATE = 1 << 18
PR_CAPBSET_READ = 23
PR_CAPBSET_DROP = 24
PR_SET_NO_NEW_PRIVS = 38
PR_GET_NO_NEW_PRIVS = 39
PR_CAP_AMBIENT = 47
PR_CAP_AMBIENT_IS_SET = 1
PR_CAP_AMBIENT_CLEAR_ALL = 4
LINUX_CAPABILITY_VERSION_3 = 0x20080522


class _CapabilityHeader(ctypes.Structure):
    _fields_ = [("version", ctypes.c_uint32), ("pid", ctypes.c_int)]


class _CapabilityData(ctypes.Structure):
    _fields_ = [
        ("effective", ctypes.c_uint32),
        ("permitted", ctypes.c_uint32),
        ("inheritable", ctypes.c_uint32),
    ]


class _StatFS(ctypes.Structure):
    _fields_ = [
        ("f_type", ctypes.c_long),
        ("f_bsize", ctypes.c_long),
        ("f_blocks", ctypes.c_ulong),
        ("f_bfree", ctypes.c_ulong),
        ("f_bavail", ctypes.c_ulong),
        ("f_files", ctypes.c_ulong),
        ("f_ffree", ctypes.c_ulong),
        ("f_fsid", ctypes.c_int * 2),
        ("f_namelen", ctypes.c_long),
        ("f_frsize", ctypes.c_long),
        ("f_flags", ctypes.c_long),
        ("f_spare", ctypes.c_long * 4),
    ]


def _libc() -> ctypes.CDLL:
    return ctypes.CDLL(None, use_errno=True)


def _fstatfs_magic(descriptor: int) -> int:
    observed = _StatFS()
    if _libc().fstatfs(ctypes.c_int(descriptor), ctypes.byref(observed)) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    return int(observed.f_type)


def _fd_mount_id(descriptor: int) -> int:
    """Return Linux's kernel-assigned mount id for an already-open descriptor."""

    try:
        payload = Path(f"/proc/self/fdinfo/{descriptor}").read_text(
            encoding="ascii", errors="strict"
        )
    except (OSError, UnicodeError) as exc:
        raise IsolationContractError("open descriptor mount identity is unavailable") from exc
    values = [
        line.split(":", 1)[1].strip()
        for line in payload.splitlines()
        if line.startswith("mnt_id:")
    ]
    if len(values) != 1:
        raise IsolationContractError("open descriptor has no unique mount identity")
    try:
        mount_id = int(values[0])
    except ValueError as exc:
        raise IsolationContractError("open descriptor mount identity is invalid") from exc
    if mount_id <= 0:
        raise IsolationContractError("open descriptor mount identity is not positive")
    return mount_id


def _procfs_identity() -> ProcfsIdentity:
    """Prove that the fd bridge is the same genuine procfs mount as /proc."""

    proc_fd = os.open("/proc", _directory_open_flags())
    self_fd = os.open("/proc/self/fd", _directory_open_flags())
    try:
        proc_info = os.fstat(proc_fd)
        proc_magic = _fstatfs_magic(proc_fd)
        self_magic = _fstatfs_magic(self_fd)
        proc_mount_id = _fd_mount_id(proc_fd)
        self_mount_id = _fd_mount_id(self_fd)
        if proc_magic != PROC_SUPER_MAGIC or self_magic != PROC_SUPER_MAGIC:
            raise IsolationContractError("/proc fd bridge is not backed by procfs")
        if proc_mount_id != self_mount_id:
            raise IsolationContractError("/proc/self/fd is not on the reviewed /proc mount")
        if not stat.S_ISDIR(proc_info.st_mode):
            raise IsolationContractError("/proc descriptor is not a directory")
        return ProcfsIdentity(
            magic=proc_magic,
            mount_id=proc_mount_id,
            self_fd_mount_id=self_mount_id,
            device=int(proc_info.st_dev),
            inode=int(proc_info.st_ino),
        )
    finally:
        os.close(self_fd)
        os.close(proc_fd)


def _prctl(option: int, arg2: int = 0, arg3: int = 0) -> int:
    result = _libc().prctl(
        ctypes.c_int(option),
        ctypes.c_ulong(arg2),
        ctypes.c_ulong(arg3),
        ctypes.c_ulong(0),
        ctypes.c_ulong(0),
    )
    if result == -1:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    return int(result)


def _mount(source: str | None, target: str, flags: int) -> None:
    source_bytes = None if source is None else os.fsencode(source)
    result = _libc().mount(
        ctypes.c_char_p(source_bytes),
        ctypes.c_char_p(os.fsencode(target)),
        ctypes.c_char_p(None),
        ctypes.c_ulong(flags),
        ctypes.c_char_p(None),
    )
    if result != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def _prepare_irreversible_privilege_drop(cap_last: int) -> None:
    for capability in range(cap_last + 1):
        _prctl(PR_CAPBSET_DROP, capability)
    try:
        _prctl(PR_CAP_AMBIENT, PR_CAP_AMBIENT_CLEAR_ALL)
    except OSError as exc:
        if exc.errno != errno.EINVAL:
            raise
    _prctl(PR_SET_NO_NEW_PRIVS, 1)


def _clear_and_verify_capabilities(cap_last: int) -> dict[str, int]:
    header = _CapabilityHeader(version=LINUX_CAPABILITY_VERSION_3, pid=0)
    empty = (_CapabilityData * 2)()
    if _libc().capset(ctypes.byref(header), ctypes.byref(empty)) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    observed = (_CapabilityData * 2)()
    if _libc().capget(ctypes.byref(header), ctypes.byref(observed)) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    effective = int(observed[0].effective | (observed[1].effective << 32))
    permitted = int(observed[0].permitted | (observed[1].permitted << 32))
    inheritable = int(observed[0].inheritable | (observed[1].inheritable << 32))
    bounding = 0
    for capability in range(cap_last + 1):
        bounding |= _prctl(PR_CAPBSET_READ, capability) << capability
    ambient = 0
    try:
        for capability in range(cap_last + 1):
            ambient |= (
                _prctl(PR_CAP_AMBIENT, PR_CAP_AMBIENT_IS_SET, capability) << capability
            )
    except OSError as exc:
        if exc.errno != errno.EINVAL:
            raise
        ambient = 0
    no_new_privs = _prctl(PR_GET_NO_NEW_PRIVS)
    if any((effective, permitted, inheritable, ambient, bounding)) or no_new_privs != 1:
        raise IsolationContractError("probe privileges were not irreversibly removed")
    return {
        "effective": effective,
        "permitted": permitted,
        "inheritable": inheritable,
        "ambient": ambient,
        "bounding": bounding,
        "no_new_privs": no_new_privs,
    }


def _hash_visible_file(path: str) -> tuple[int, str]:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    digest = hashlib.sha256()
    total = 0
    try:
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            total += len(chunk)
    finally:
        os.close(descriptor)
    return total, digest.hexdigest()


def _assert_denied(path: str) -> int:
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError as exc:
        if exc.errno not in {errno.EACCES, errno.ENOENT}:
            raise IsolationContractError(
                "forbidden path failed with a non-contracted errno"
            ) from exc
        return int(exc.errno)
    os.close(descriptor)
    raise IsolationContractError("a forbidden path is readable inside the namespace")


def _namespace_child(
    plan: dict[str, Any],
    plan_sha256: str,
    *,
    root_fd: int,
) -> dict[str, Any]:
    if sys.platform != "linux" or os.geteuid() != 0:
        raise IsolationContractError("namespace child requires Linux namespace root")
    proof_root = _normalized_absolute(plan.get("proof_root"), "proof root")
    expected_root_device = plan.get("proof_root_device")
    expected_root_inode = plan.get("proof_root_inode")
    expected_root_mount_id = plan.get("proof_root_mount_id")
    if any(
        type(value) is not int or value <= 0
        for value in (
            expected_root_device,
            expected_root_inode,
            expected_root_mount_id,
        )
    ):
        raise IsolationContractError("namespace plan has invalid proof-root identity")
    _verify_proof_root_path_identity(
        proof_root,
        root_fd,
        expected_device=expected_root_device,
        expected_inode=expected_root_inode,
    )
    if _fd_mount_id(root_fd) != expected_root_mount_id:
        raise IsolationContractError("proof root mount identity differs in namespace child")
    procfs = _procfs_identity()
    if (
        procfs.magic != plan.get("procfs_magic")
        or procfs.mount_id != plan.get("procfs_mount_id")
        or procfs.self_fd_mount_id != plan.get("proc_self_fd_mount_id")
        or procfs.device != plan.get("procfs_device")
        or procfs.inode != plan.get("procfs_inode")
    ):
        raise IsolationContractError("namespace child /proc identity differs from the plan")
    bindings_raw = plan.get("bindings")
    if not isinstance(bindings_raw, list) or not bindings_raw:
        raise IsolationContractError("namespace plan has no bindings")
    bindings: list[Binding] = []
    for raw in bindings_raw:
        value = _require_exact_keys(
            raw,
            {"role", "source_path", "virtual_path", "byte_count", "sha256", "device", "inode"},
            "namespace binding",
        )
        bindings.append(Binding(**value))
    forbidden_raw = plan.get("forbidden_files")
    if not isinstance(forbidden_raw, list) or not forbidden_raw:
        raise IsolationContractError("namespace plan has no forbidden file identities")
    forbidden_files: list[FileIdentity] = []
    for raw in forbidden_raw:
        value = _require_exact_keys(
            raw,
            {"path", "byte_count", "sha256", "device", "inode"},
            "namespace forbidden file",
        )
        forbidden_files.append(FileIdentity(**value))
    guarded_raw = plan.get("guarded_directories")
    if not isinstance(guarded_raw, list) or not guarded_raw:
        raise IsolationContractError("namespace plan has no guarded directories")
    guarded_directories: list[DirectoryIdentity] = []
    for raw in guarded_raw:
        value = _require_exact_keys(
            raw,
            {"path", "device", "inode", "mtime_ns", "ctime_ns", "entries"},
            "namespace guarded directory",
        )
        entries = value["entries"]
        if not isinstance(entries, list):
            raise IsolationContractError("guarded directory entries must be a list")
        guarded_directories.append(
            DirectoryIdentity(
                path=value["path"],
                device=value["device"],
                inode=value["inode"],
                mtime_ns=value["mtime_ns"],
                ctime_ns=value["ctime_ns"],
                entries=tuple(entries),
            )
        )
    backend = plan.get("backend")
    if backend != "root_mount_namespace":
        raise IsolationContractError("only an explicitly checked root mount namespace is sound")
    child_mount_namespace = os.readlink("/proc/self/ns/mnt")
    child_user_namespace = os.readlink("/proc/self/ns/user")
    if child_mount_namespace == plan.get("parent_mount_namespace"):
        raise IsolationContractError("unshare did not create a distinct mount namespace")
    user_namespace_distinct = child_user_namespace != plan.get("parent_user_namespace")

    binding_tuple = tuple(bindings)
    _audit_proof_tree_exact_fd(root_fd, binding_tuple, mounted=False)
    for directory in guarded_directories:
        _reaudit_directory(directory, "namespace guarded directory")
    forbidden_inodes, forbidden_content = _reaudit_forbidden_files(forbidden_files)

    _mount(None, "/", MS_REC | MS_PRIVATE)
    source_descriptors: list[tuple[Binding, FileIdentity, int]] = []
    target_mount_ids: set[int] = set()
    target_mount_by_relative: dict[str, int] = {}
    try:
        for binding in bindings:
            reviewed_source = FileIdentity(
                path=binding.source_path,
                byte_count=binding.byte_count,
                sha256=binding.sha256,
                device=binding.device,
                inode=binding.inode,
            )
            if (reviewed_source.device, reviewed_source.inode) in forbidden_inodes:
                raise IsolationContractError("namespace binding aliases a forbidden inode")
            if (reviewed_source.byte_count, reviewed_source.sha256) in forbidden_content:
                raise IsolationContractError("namespace binding copies forbidden content")
            descriptor = _open_reviewed_file(
                reviewed_source,
                "namespace binding source",
            )
            source_descriptors.append((binding, reviewed_source, descriptor))

        refreshed_inodes, refreshed_content = _reaudit_forbidden_files(forbidden_files)
        if refreshed_inodes != forbidden_inodes or refreshed_content != forbidden_content:
            raise IsolationContractError("forbidden identity sets changed before bind mounts")
        for directory in guarded_directories:
            _reaudit_directory(directory, "namespace guarded directory")
        _verify_proof_root_path_identity(
            proof_root,
            root_fd,
            expected_device=expected_root_device,
            expected_inode=expected_root_inode,
        )
        _audit_proof_tree_exact_fd(root_fd, binding_tuple, mounted=False)
        if _procfs_identity() != procfs:
            raise IsolationContractError("/proc fd bridge changed before bind mounts")

        for binding, reviewed_source, descriptor in source_descriptors:
            _verify_open_file_identity(
                descriptor,
                reviewed_source,
                "namespace binding source",
            )
            relative = PurePosixPath(binding.virtual_path).relative_to("/").as_posix()
            target_bridge = f"/proc/self/fd/{root_fd}/{relative}"
            _mount(f"/proc/self/fd/{descriptor}", target_bridge, MS_BIND)
            remount_flags = MS_BIND | MS_REMOUNT | MS_RDONLY | MS_NOSUID | MS_NODEV
            if binding.role != "runtime":
                remount_flags |= MS_NOEXEC
            _mount(None, target_bridge, remount_flags)
            target_fd = os.open(
                relative,
                os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0),
                dir_fd=root_fd,
            )
            try:
                mounted = os.fstat(target_fd)
                target_mount_id = _fd_mount_id(target_fd)
            finally:
                os.close(target_fd)
            if (mounted.st_dev, mounted.st_ino, mounted.st_size) != (
                binding.device,
                binding.inode,
                binding.byte_count,
            ):
                raise IsolationContractError(
                    "bind-mounted inode differs from the reviewed source"
                )
            if target_mount_id == expected_root_mount_id:
                raise IsolationContractError("allowed target is not a distinct bind mount")
            if target_mount_id in target_mount_ids:
                raise IsolationContractError("allowed targets do not have distinct mount ids")
            target_mount_ids.add(target_mount_id)
            target_mount_by_relative[relative] = target_mount_id

        _audit_proof_tree_exact_fd(root_fd, binding_tuple, mounted=True)
        for binding in bindings:
            relative = PurePosixPath(binding.virtual_path).relative_to("/").as_posix()
            target_fd = os.open(
                relative,
                os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0),
                dir_fd=root_fd,
            )
            try:
                target_info = os.fstat(target_fd)
                target_mount_id = _fd_mount_id(target_fd)
            finally:
                os.close(target_fd)
            if (
                target_info.st_dev,
                target_info.st_ino,
                target_info.st_size,
            ) != (binding.device, binding.inode, binding.byte_count):
                raise IsolationContractError("allowed target changed after all bind mounts")
            if target_mount_id != target_mount_by_relative.get(relative):
                raise IsolationContractError("allowed target mount identity changed")
        _verify_proof_root_path_identity(
            proof_root,
            root_fd,
            expected_device=expected_root_device,
            expected_inode=expected_root_inode,
        )
        if _fd_mount_id(root_fd) != expected_root_mount_id:
            raise IsolationContractError("proof root mount identity changed after bind mounts")
        if _procfs_identity() != procfs:
            raise IsolationContractError("/proc fd bridge changed after bind mounts")
        final_inodes, final_content = _reaudit_forbidden_files(forbidden_files)
        if final_inodes != forbidden_inodes or final_content != forbidden_content:
            raise IsolationContractError("forbidden identity sets changed after bind mounts")
        for directory in guarded_directories:
            _reaudit_directory(directory, "namespace guarded directory")
        for _binding, reviewed_source, descriptor in source_descriptors:
            _verify_open_file_identity(
                descriptor,
                reviewed_source,
                "namespace binding source",
            )
    finally:
        for _binding, _reviewed_source, descriptor in source_descriptors:
            os.close(descriptor)

    cap_last = 63
    try:
        cap_last = min(63, int(Path("/proc/sys/kernel/cap_last_cap").read_text().strip()))
    except (OSError, ValueError):
        pass
    os.fchdir(root_fd)
    os.chroot(".")
    os.chdir("/")
    os.close(root_fd)
    try:
        soft_limit = int(__import__("resource").getrlimit(__import__("resource").RLIMIT_NOFILE)[0])
    except (ImportError, OSError, ValueError):
        soft_limit = 65536
    os.closerange(3, min(max(soft_limit, 3), 1_048_576))
    _prepare_irreversible_privilege_drop(cap_last)
    os.setgroups([])
    os.setgid(int(plan["run_gid"]))
    os.setuid(int(plan["run_uid"]))
    capabilities = _clear_and_verify_capabilities(cap_last)
    if (
        os.getuid() != int(plan["run_uid"])
        or os.geteuid() != int(plan["run_uid"])
        or os.getgid() != int(plan["run_gid"])
        or os.getegid() != int(plan["run_gid"])
        or os.getgroups()
    ):
        raise IsolationContractError("probe did not assume the exact unprivileged run identity")
    try:
        os.chroot(".")
    except OSError as exc:
        if exc.errno not in {errno.EPERM, errno.EACCES}:
            raise IsolationContractError("chroot re-entry denial has unexpected errno") from exc
        chroot_reentry_denied = True
    else:
        raise IsolationContractError("probe retained permission to invoke chroot")
    try:
        _mount(None, "/", MS_REC | MS_PRIVATE)
    except OSError as exc:
        if exc.errno not in {errno.EPERM, errno.EACCES}:
            raise IsolationContractError("mount re-entry denial has unexpected errno") from exc
        mount_reentry_denied = True
    else:
        raise IsolationContractError("probe retained permission to change mounts")

    allowed_read = 0
    allowed_read_only = 0
    for binding in bindings:
        count, digest = _hash_visible_file(binding.virtual_path)
        if count != binding.byte_count or digest != binding.sha256:
            raise IsolationContractError("allowed file identity differs inside the namespace")
        allowed_read += 1
        if not (os.statvfs(binding.virtual_path).f_flag & getattr(os, "ST_RDONLY", 1)):
            raise IsolationContractError("allowed bind mount is not read-only")
        try:
            descriptor = os.open(binding.virtual_path, os.O_WRONLY)
        except OSError as exc:
            if exc.errno not in {errno.EACCES, errno.EROFS, errno.EPERM}:
                raise IsolationContractError(
                    "allowed-file write denial has unexpected errno"
                ) from exc
            allowed_read_only += 1
        else:
            os.close(descriptor)
            raise IsolationContractError("an allowed file is writable inside the namespace")

    forbidden = list(plan.get("forbidden_virtual_paths", [])) + list(
        plan.get("forbidden_host_paths", [])
    )
    if not forbidden:
        raise IsolationContractError("namespace plan has no forbidden paths")
    denial_errno = [_assert_denied(path) for path in forbidden]
    return {
        "schema": PROOF_SCHEMA,
        "event": "stage2_os_isolation_mechanism_proved",
        "plan_sha256": plan_sha256,
        "verifier_sha256": plan["verifier_sha256"],
        "controller_python_sha256": plan["controller_python_sha256"],
        "unshare_sha256": plan["unshare_sha256"],
        "backend": backend,
        "allowed_file_count": len(bindings),
        "allowed_file_read_count": allowed_read,
        "allowed_file_read_only_count": allowed_read_only,
        "forbidden_path_count": len(forbidden),
        "forbidden_path_denied_count": len(denial_errno),
        "forbidden_errno_set": sorted(set(denial_errno)),
        "effective_capabilities": capabilities["effective"],
        "permitted_capabilities": capabilities["permitted"],
        "inheritable_capabilities": capabilities["inheritable"],
        "ambient_capabilities": capabilities["ambient"],
        "bounding_capabilities": capabilities["bounding"],
        "no_new_privs": capabilities["no_new_privs"] == 1,
        "mount_namespace_distinct": True,
        "user_namespace_distinct": user_namespace_distinct,
        "chroot_reentry_denied": chroot_reentry_denied,
        "mount_reentry_denied": mount_reentry_denied,
        "run_uid": os.getuid(),
        "run_gid": os.getgid(),
        "supplementary_group_count": len(os.getgroups()),
        "procfs_magic": procfs.magic,
        "procfs_mount_id": procfs.mount_id,
        "proc_self_fd_mount_id": procfs.self_fd_mount_id,
        "proc_self_fd_same_mount": procfs.mount_id == procfs.self_fd_mount_id,
        "proc_mounted_inside_chroot": False,
        "scientific_command_included": False,
        "scientific_job_started": False,
        "runtime_execve_tested": False,
        "runtime_dependency_closure_proven": False,
        "network_namespace_isolated": False,
        "ipc_namespace_isolated": False,
        "os_level_future_isolation_proven": True,
        "scientific_launch_permitted": False,
    }


def validate_proof_record(
    record_value: Any,
    *,
    preflight: StaticPreflight,
    backend: str,
    controller_python_sha256: str,
    unshare_sha256: str,
) -> dict[str, Any]:
    required = {
        "schema",
        "event",
        "plan_sha256",
        "verifier_sha256",
        "controller_python_sha256",
        "unshare_sha256",
        "backend",
        "allowed_file_count",
        "allowed_file_read_count",
        "allowed_file_read_only_count",
        "forbidden_path_count",
        "forbidden_path_denied_count",
        "forbidden_errno_set",
        "effective_capabilities",
        "permitted_capabilities",
        "inheritable_capabilities",
        "ambient_capabilities",
        "bounding_capabilities",
        "no_new_privs",
        "mount_namespace_distinct",
        "user_namespace_distinct",
        "chroot_reentry_denied",
        "mount_reentry_denied",
        "run_uid",
        "run_gid",
        "supplementary_group_count",
        "procfs_magic",
        "procfs_mount_id",
        "proc_self_fd_mount_id",
        "proc_self_fd_same_mount",
        "proc_mounted_inside_chroot",
        "scientific_command_included",
        "scientific_job_started",
        "runtime_execve_tested",
        "runtime_dependency_closure_proven",
        "network_namespace_isolated",
        "ipc_namespace_isolated",
        "os_level_future_isolation_proven",
        "scientific_launch_permitted",
    }
    record = _require_exact_keys(record_value, required, "namespace proof record")
    if record["schema"] != PROOF_SCHEMA or record["event"] != (
        "stage2_os_isolation_mechanism_proved"
    ):
        raise IsolationContractError("namespace proof schema/event differs")
    if record["plan_sha256"] != preflight.plan_sha256:
        raise IsolationContractError("namespace proof plan identity differs")
    if record["verifier_sha256"] != preflight.verifier_sha256:
        raise IsolationContractError("namespace proof verifier identity differs")
    if record["controller_python_sha256"] != controller_python_sha256:
        raise IsolationContractError("namespace proof Python-controller identity differs")
    if record["unshare_sha256"] != unshare_sha256:
        raise IsolationContractError("namespace proof unshare identity differs")
    if record["backend"] != backend:
        raise IsolationContractError("namespace proof backend differs")
    allowed_count = len(preflight.bindings)
    forbidden_count = len(preflight.forbidden_host_paths) + len(
        preflight.forbidden_virtual_paths
    )
    for key in (
        "allowed_file_count",
        "allowed_file_read_count",
        "allowed_file_read_only_count",
    ):
        if record[key] != allowed_count:
            raise IsolationContractError("namespace proof did not verify every allowed file")
    for key in ("forbidden_path_count", "forbidden_path_denied_count"):
        if record[key] != forbidden_count:
            raise IsolationContractError("namespace proof did not deny every forbidden path")
    denied_errno = record["forbidden_errno_set"]
    if (
        not isinstance(denied_errno, list)
        or not denied_errno
        or any(value not in {errno.EACCES, errno.ENOENT} for value in denied_errno)
    ):
        raise IsolationContractError("namespace proof has an invalid denial errno set")
    for key in (
        "effective_capabilities",
        "permitted_capabilities",
        "inheritable_capabilities",
        "ambient_capabilities",
        "bounding_capabilities",
    ):
        if record[key] != 0:
            raise IsolationContractError("namespace proof retained a capability")
    exact_booleans = {
        "no_new_privs": True,
        "mount_namespace_distinct": True,
        "chroot_reentry_denied": True,
        "mount_reentry_denied": True,
        "proc_self_fd_same_mount": True,
        "proc_mounted_inside_chroot": False,
        "scientific_command_included": False,
        "scientific_job_started": False,
        "runtime_execve_tested": False,
        "runtime_dependency_closure_proven": False,
        "network_namespace_isolated": False,
        "ipc_namespace_isolated": False,
        "os_level_future_isolation_proven": True,
        "scientific_launch_permitted": False,
    }
    for key, expected in exact_booleans.items():
        if type(record[key]) is not bool or record[key] is not expected:
            raise IsolationContractError(f"namespace proof requires {key}={expected}")
    if type(record["user_namespace_distinct"]) is not bool:
        raise IsolationContractError("namespace proof user-namespace flag must be boolean")
    if (
        record["procfs_magic"] != PROC_SUPER_MAGIC
        or type(record["procfs_mount_id"]) is not int
        or record["procfs_mount_id"] <= 0
        or record["proc_self_fd_mount_id"] != record["procfs_mount_id"]
    ):
        raise IsolationContractError("namespace proof /proc identity is invalid")
    if (
        record["run_uid"] != preflight.run_uid
        or record["run_gid"] != preflight.run_gid
        or record["supplementary_group_count"] != 0
    ):
        raise IsolationContractError("namespace proof run identity differs")
    return dict(record)


def _process_table() -> dict[int, tuple[str, int, int]]:
    table: dict[int, tuple[str, int, int]] = {}
    for candidate in Path("/proc").iterdir():
        if not candidate.name.isdecimal():
            continue
        try:
            payload = (candidate / "stat").read_text(encoding="ascii")
            closing = payload.rfind(")")
            fields = payload[closing + 1 :].split()
            if closing > 0 and len(fields) >= 3:
                table[int(candidate.name)] = (
                    fields[0],
                    int(fields[1]),
                    int(fields[2]),
                )
        except (FileNotFoundError, PermissionError, UnicodeError, ValueError):
            continue
    return table


def _proof_descendants(root_pid: int) -> set[int]:
    table = _process_table()
    descendants: set[int] = set()
    frontier = {root_pid}
    while frontier:
        children = {
            pid
            for pid, (state, parent, _group) in table.items()
            if state != "Z" and parent in frontier and pid not in descendants
        }
        descendants.update(children)
        frontier = children
    return descendants


def _confirm_private_group_gone(
    process_group: int,
    *,
    known_descendants: set[int] | None = None,
) -> None:
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        table = _process_table()
        group_members = {
            pid
            for pid, (state, _parent, group) in table.items()
            if state != "Z" and group == process_group
        }
        live_known = {
            pid
            for pid in known_descendants or set()
            if pid in table and table[pid][0] != "Z"
        }
        if not group_members and not live_known:
            return
        time.sleep(0.05)
    table = _process_table()
    members = sorted(
        pid
        for pid, (state, _parent, group) in table.items()
        if state != "Z" and (group == process_group or pid in (known_descendants or set()))
    )
    if members:
        raise IsolationContractError(
            f"private proof process group still has descendants: {members}"
        )


def _run_proof_command(
    command: list[str],
    *,
    pass_fds: tuple[int, ...],
    timeout: float,
    environment: dict[str, str],
    label: str,
) -> subprocess.CompletedProcess[str]:
    """Execute one pinned non-scientific tool in a new, exclusively owned session."""

    process = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        shell=False,
        close_fds=True,
        pass_fds=pass_fds,
        start_new_session=True,
        env=environment,
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        descendants = _proof_descendants(process.pid)
        try:
            if os.getpgid(process.pid) != process.pid:
                raise IsolationContractError(
                    f"{label} did not retain its private process-group identity"
                )
        except ProcessLookupError:
            process.communicate(timeout=10)
            _confirm_private_group_gone(
                process.pid,
                known_descendants=descendants,
            )
            raise IsolationContractError(
                f"{label} timed out after its private process-group leader exited"
            ) from exc
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            process.communicate(timeout=10)
        except subprocess.TimeoutExpired as reap_exc:
            raise IsolationContractError(
                f"{label} private process group could not be reaped"
            ) from reap_exc
        _confirm_private_group_gone(
            process.pid,
            known_descendants=descendants,
        )
        raise IsolationContractError(
            f"{label} exceeded {timeout:g} seconds; only its private process group was "
            "terminated and confirmed absent"
        ) from exc
    _confirm_private_group_gone(process.pid)
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def _verify_unshare_support(descriptor: int, identity: FileIdentity) -> None:
    _verify_open_file_identity(descriptor, identity, "pinned unshare executable")
    completed = _run_proof_command(
        [f"/proc/self/fd/{descriptor}", "--help"],
        pass_fds=(descriptor,),
        timeout=10,
        environment={
            "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
            "LANG": "C",
            "LC_ALL": "C",
        },
        label="unshare feature probe",
    )
    help_text = f"{completed.stdout}\n{completed.stderr}"
    if (
        completed.returncode != 0
        or "--fork" not in help_text
        or "--kill-child" not in help_text
    ):
        raise IsolationContractError(
            "reviewed unshare lacks required --fork/--kill-child support"
        )


def execute_mechanism_proof(
    preflight: StaticPreflight,
    *,
    proof_root: str,
    expected_verifier_sha256: str,
    expected_controller_python_sha256: str,
    expected_unshare_sha256: str,
) -> dict[str, Any]:
    """Run only the separately authorized, non-scientific namespace proof."""

    if sys.platform != "linux":
        raise IsolationContractError("namespace proof is supported only on Linux")
    hostname = socket.gethostname().split(".", 1)[0]
    if hostname not in ALLOWED_NODES:
        raise IsolationContractError("namespace proof requires node001 through node007")
    verifier_pin = _require_sha256(expected_verifier_sha256, "expected verifier")
    controller_pin = _require_sha256(
        expected_controller_python_sha256, "expected Python controller"
    )
    unshare_pin = _require_sha256(expected_unshare_sha256, "expected unshare")
    if verifier_pin != preflight.verifier_sha256:
        raise IsolationContractError("proof verifier pin differs from static preflight")
    verifier = audit_regular_file(str(Path(__file__).resolve(strict=True)), "proof verifier")
    unshare = _locate_unshare()
    controller_python = audit_regular_file(
        str(Path(sys.executable).resolve(strict=True)),
        "proof controller Python executable",
    )
    for observed, expected, label in (
        (verifier.sha256, verifier_pin, "verifier"),
        (controller_python.sha256, controller_pin, "Python controller"),
        (unshare.sha256, unshare_pin, "unshare"),
    ):
        if observed != expected:
            raise IsolationContractError(f"{label} SHA-256 differs from the caller pin")
    if os.geteuid() != 0:
        raise IsolationContractError(
            "proof requires an already-established root context so it can drop to the exact "
            "reviewed uid/gid; this tool never invokes sudo"
        )

    descriptors: list[int] = []
    materialization: ProofMaterialization | None = None
    try:
        verifier_fd = _open_reviewed_file(verifier, "proof verifier")
        descriptors.append(verifier_fd)
        controller_fd = _open_reviewed_file(
            controller_python, "proof controller Python executable"
        )
        descriptors.append(controller_fd)
        unshare_fd = _open_reviewed_file(unshare, "unshare executable")
        descriptors.append(unshare_fd)
        _procfs_identity()
        _verify_unshare_support(unshare_fd, unshare)

        backend = "root_mount_namespace"
        materialization = _prepare_proof_root(
            preflight,
            proof_root,
            backend=backend,
            verifier=verifier,
            controller_python=controller_python,
            unshare=unshare,
        )
        command = [
            f"/proc/self/fd/{unshare_fd}",
            "--mount",
            "--kill-child=KILL",
            "--fork",
            "--",
            f"/proc/self/fd/{controller_fd}",
            f"/proc/self/fd/{verifier_fd}",
            "--internal-namespace-child",
            "--namespace-plan-fd",
            str(materialization.plan_fd),
            "--proof-root-fd",
            str(materialization.root_fd),
            "--verifier-fd",
            str(verifier_fd),
            "--controller-python-fd",
            str(controller_fd),
            "--unshare-fd",
            str(unshare_fd),
            "--expected-namespace-plan-sha256",
            materialization.namespace_plan_sha256,
            "--expected-verifier-sha256",
            verifier_pin,
            "--expected-controller-python-sha256",
            controller_pin,
            "--expected-unshare-sha256",
            unshare_pin,
        ]
        for descriptor, identity, label in (
            (verifier_fd, verifier, "proof verifier"),
            (controller_fd, controller_python, "proof controller"),
            (unshare_fd, unshare, "unshare executable"),
            (materialization.plan_fd, materialization.plan_identity, "namespace plan"),
        ):
            _verify_open_file_identity(descriptor, identity, label)
        _verify_proof_root_path_identity(
            materialization.proof_root,
            materialization.root_fd,
            expected_device=materialization.root_device,
            expected_inode=materialization.root_inode,
        )
        completed = _run_proof_command(
            command,
            pass_fds=(
                unshare_fd,
                controller_fd,
                verifier_fd,
                materialization.plan_fd,
                materialization.root_fd,
            ),
            timeout=PROOF_TIMEOUT_SECONDS,
            environment={
                "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
                "LANG": "C",
                "LC_ALL": "C",
                "PYTHONNOUSERSITE": "1",
            },
            label="namespace proof",
        )
        if completed.returncode != 0:
            raise IsolationContractError(
                f"namespace proof failed closed with exit status {completed.returncode}; "
                "proof root is preserved and must not be retried in place"
            )
        try:
            raw = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise IsolationContractError(
                "namespace proof did not emit one valid JSON record"
            ) from exc
        record = validate_proof_record(
            raw,
            preflight=preflight,
            backend=backend,
            controller_python_sha256=controller_python.sha256,
            unshare_sha256=unshare.sha256,
        )
        return {
            **record,
            "namespace_plan_sha256": materialization.namespace_plan_sha256,
            "unshare_sha256": unshare.sha256,
            "controller_python_sha256": controller_python.sha256,
            "proof_root": str(materialization.proof_root),
            "mechanism_proof_only": True,
            "requires_same_namespace_reproof_before_future_execve": True,
        }
    finally:
        if materialization is not None:
            for descriptor in (
                materialization.plan_fd,
                materialization.root_fd,
                materialization.temp_fd,
            ):
                try:
                    os.close(descriptor)
                except OSError:
                    pass
        for descriptor in descriptors:
            try:
                os.close(descriptor)
            except OSError:
                pass


def _emit(value: dict[str, Any], stream: Any) -> None:
    stream.write(_canonical_bytes(value).decode("utf-8") + "\n")
    stream.flush()


def _internal_child_main(args: argparse.Namespace) -> int:
    expected_plan = _require_sha256(
        args.expected_namespace_plan_sha256, "internal expected namespace plan"
    )
    expected_verifier = _require_sha256(
        args.expected_verifier_sha256, "internal expected verifier"
    )
    expected_controller = _require_sha256(
        args.expected_controller_python_sha256,
        "internal expected Python controller",
    )
    expected_unshare = _require_sha256(
        args.expected_unshare_sha256,
        "internal expected unshare",
    )
    plan_identity = _identity_from_open_fd(
        args.namespace_plan_fd,
        "namespace plan",
        path=f"/proc/self/fd/{args.namespace_plan_fd}",
    )
    if plan_identity.sha256 != expected_plan:
        raise IsolationContractError("internal namespace plan descriptor differs")
    plan = _read_json_fd(args.namespace_plan_fd, plan_identity, "namespace plan")

    identities: dict[str, FileIdentity] = {}
    for key, descriptor, expected_sha in (
        ("verifier_identity", args.verifier_fd, expected_verifier),
        ("controller_python_identity", args.controller_python_fd, expected_controller),
        ("unshare_identity", args.unshare_fd, expected_unshare),
    ):
        value = _require_exact_keys(
            plan.get(key),
            {"path", "byte_count", "sha256", "device", "inode"},
            f"internal {key}",
        )
        reviewed = FileIdentity(**value)
        _verify_open_file_identity(descriptor, reviewed, f"internal {key}")
        if reviewed.sha256 != expected_sha:
            raise IsolationContractError(f"internal {key} differs from caller pin")
        identities[key] = reviewed
    if (
        plan.get("schema") != PLAN_SCHEMA
        or plan.get("verifier_sha256") != identities["verifier_identity"].sha256
    ):
        raise IsolationContractError("internal namespace plan identity differs")
    if plan.get("controller_python_sha256") != identities[
        "controller_python_identity"
    ].sha256:
        raise IsolationContractError("internal namespace plan Python identity differs")
    if plan.get("unshare_sha256") != identities["unshare_identity"].sha256:
        raise IsolationContractError("internal namespace plan unshare identity differs")
    if plan.get("plan_sha256") is None:
        raise IsolationContractError("internal namespace plan lacks static plan identity")
    for descriptor in (
        args.namespace_plan_fd,
        args.verifier_fd,
        args.controller_python_fd,
        args.unshare_fd,
    ):
        os.close(descriptor)
    record = _namespace_child(
        plan,
        str(plan["plan_sha256"]),
        root_fd=args.proof_root_fd,
    )
    _emit(record, sys.stdout)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy")
    parser.add_argument("--expected-policy-sha256")
    parser.add_argument("--expected-verifier-sha256")
    parser.add_argument("--execute-proof", action="store_true")
    parser.add_argument("--proof-root")
    parser.add_argument("--internal-namespace-child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--namespace-plan-fd", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--proof-root-fd", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--verifier-fd", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--controller-python-fd", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--unshare-fd", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--expected-namespace-plan-sha256", help=argparse.SUPPRESS)
    parser.add_argument("--expected-controller-python-sha256")
    parser.add_argument("--expected-unshare-sha256")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.internal_namespace_child:
            if (
                args.namespace_plan_fd is None
                or args.proof_root_fd is None
                or args.verifier_fd is None
                or args.controller_python_fd is None
                or args.unshare_fd is None
                or args.expected_namespace_plan_sha256 is None
                or args.expected_verifier_sha256 is None
                or args.expected_controller_python_sha256 is None
                or args.expected_unshare_sha256 is None
            ):
                raise IsolationContractError("internal namespace invocation is incomplete")
            inherited_fds = (
                args.namespace_plan_fd,
                args.proof_root_fd,
                args.verifier_fd,
                args.controller_python_fd,
                args.unshare_fd,
            )
            if any(descriptor < 3 for descriptor in inherited_fds) or len(
                set(inherited_fds)
            ) != len(inherited_fds):
                raise IsolationContractError(
                    "internal namespace descriptors must be unique non-stdio fds"
                )
            return _internal_child_main(args)
        if (
            args.policy is None
            or args.expected_policy_sha256 is None
            or args.expected_verifier_sha256 is None
        ):
            raise IsolationContractError(
                "static preflight requires --policy, --expected-policy-sha256, "
                "and --expected-verifier-sha256"
            )
        if args.proof_root is not None and not args.execute_proof:
            raise IsolationContractError("--proof-root is only valid with --execute-proof")
        if args.execute_proof and args.proof_root is None:
            raise IsolationContractError("--execute-proof requires one new --proof-root below /tmp")
        if args.execute_proof and (
            args.expected_controller_python_sha256 is None
            or args.expected_unshare_sha256 is None
        ):
            raise IsolationContractError(
                "--execute-proof requires caller-pinned controller and unshare SHA-256"
            )
        preflight = static_preflight(
            Path(args.policy),
            expected_policy_sha256=args.expected_policy_sha256,
            expected_verifier_sha256=args.expected_verifier_sha256,
        )
        record = (
            execute_mechanism_proof(
                preflight,
                proof_root=args.proof_root,
                expected_verifier_sha256=args.expected_verifier_sha256,
                expected_controller_python_sha256=args.expected_controller_python_sha256,
                expected_unshare_sha256=args.expected_unshare_sha256,
            )
            if args.execute_proof
            else static_preflight_record(preflight)
        )
        _emit(record, sys.stdout)
        return 0
    except BaseException as exc:
        _emit(
            {
                "event": "stage2_os_isolation_preflight_failed_closed",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "os_level_future_isolation_proven": False,
                "scientific_launch_permitted": False,
                "scientific_job_started": False,
            },
            sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
