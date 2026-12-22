"""Safely stage the fixed PeMS D04 raw-boundary inputs on the HPC filesystem.

The default mode is a local, read-only inventory verification.  ``--upload``
is the only mutating mode.  It connects once through the pinned GPU2 -> HPC
transport, never overwrites or removes a remote object, and never launches a
scientific process.  An ambiguous transfer is deliberately left in place for
manual reconciliation and is never retried by this program.
"""

from __future__ import annotations

import argparse
import ast
import atexit
import base64
import ctypes
import hashlib
import importlib
import importlib.machinery
import json
import os
import posixpath
import re
import secrets
import shlex
import stat
import subprocess
import sys
import types
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path, PurePosixPath
from typing import Any

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
MATERIALIZER_REL = "scripts/revision/stage2_pems_l1_raw_boundary_materializer.py"
MATERIALIZER_SHA256 = "0a06c7d9ce632feae631b39e4d4194e2f4783b6ac269c2aaa9fcffd7400cb5c9"
SOURCE_INVENTORY_SHA256 = "c360c6236e1f6e5f183750ab3097ff39eddce0bc51dee75f1777be3015d02606"
DISPATCHER_REL = "scripts/revision/dispatch_stage1_v10k_parallel_v3_via_gpu2.py"
DISPATCHER_SHA256 = "d6a145b9df56bab72171dceb1db9dcd105f1a82ea1a74e9d1556daffe2371ce3"
TRANSPORT_HELPER_REL = "scripts/revision/deploy_stage2_masked_st_transformer_unified_to_hpc.py"
TRANSPORT_HELPER_SHA256 = "e5f61671a231c11fb3e2513a7c7cc17a8b656532ce3fa7cf44cf30223fa617bc"
CONTROLLER_PYTHON = Path(r"D:\miniconda3\python.exe")
CONTROLLER_PYTHON_BYTES = 105_288
CONTROLLER_PYTHON_SHA256 = "f77193cf0405ab440c39324bdb2f8864596321c1df888adbbe357f3d760f4716"
GIT_EXECUTABLE = Path(r"D:\Git\cmd\git.exe")
GIT_EXECUTABLE_BYTES = 46_464
GIT_EXECUTABLE_SHA256 = "37c5725818d602e951ba2563b870d62763322956b73373da4c33a0b566a80bc9"
SECURE_BOOTSTRAP_SCHEMA = "stage2_pems_raw_upload_guarded_file_seal_bootstrap_v2"
RUNTIME_CONTRACT_REL = "configs/stage2_pems_raw_upload_runtime_contract_v1.json"
RUNTIME_CONTRACT_SCHEMA = "stage2_pems_raw_upload_runtime_contract_v1"
RUNTIME_CONTRACT_SHA256 = "39d7a8a523e80dc566dd1048128341d7b5e0cc0c666411930bbcb8414c3d0cec"
PARAMIKO_VERSION = "4.0.0"
CONTROLLER_SITE_PACKAGES = Path(r"D:\miniconda3\Lib\site-packages")
TRANSPORT_CLOSURE_SCHEMA = "stage2_paramiko_transport_closure_v1"
TRANSPORT_CLOSURE_SHA256 = "7fb1265012014765212183a549f7af8c0f221c31acf75746a070d758adf25b29"
TRANSPORT_CLOSURE_DIRECTORY_COUNT = 78
TRANSPORT_CLOSURE_FILE_COUNT = 556
TRANSPORT_CLOSURE_TOTAL_BYTES = 11_333_013
TRANSPORT_CLOSURE_ROOTS = (
    "paramiko",
    "paramiko-4.0.0.dist-info",
    "bcrypt",
    "bcrypt-5.0.0.dist-info",
    "cryptography",
    "cryptography-46.0.5.dist-info",
    "nacl",
    "pynacl-1.6.2.dist-info",
    "invoke",
    "invoke-3.0.3.dist-info",
    "cffi",
    "cffi-2.0.0.dist-info",
    "pycparser",
    "pycparser-2.23.dist-info",
)
TRANSPORT_CLOSURE_SINGLE_FILES = ("_cffi_backend.cp313-win_amd64.pyd",)
TRANSPORT_MODULE_ROOTS = (
    "paramiko",
    "bcrypt",
    "cryptography",
    "nacl",
    "invoke",
    "cffi",
    "pycparser",
    "_cffi_backend",
    "_sodium",
)
TRANSPORT_RECORD_SHA256 = {
    "paramiko-4.0.0.dist-info/RECORD": (
        "6f02f2566537e7784507b21bc79263f0bf0394d8a41550f65ad6e2ba761f837a"
    ),
    "bcrypt-5.0.0.dist-info/RECORD": (
        "e33539c6e9985f530a246d9849ac28cc76afe55476f4eb7842383d952d9fc6bf"
    ),
    "cryptography-46.0.5.dist-info/RECORD": (
        "4e720cc71acfdd3d8a1819a1f87cb06d92c3bd02679af75ea0463a6ed4239296"
    ),
    "pynacl-1.6.2.dist-info/RECORD": (
        "ea04c9ab69b912bf4d69c6cd7c697c5c0c3f33b7b3128bea0fe8bce8c8773ffc"
    ),
    "invoke-3.0.3.dist-info/RECORD": (
        "24626c34270c98360a42c5e37ad462f89723ca2d62360c3b9a25792aefdcad4e"
    ),
    "cffi-2.0.0.dist-info/RECORD": (
        "015de6d92d45e963e5f3beee3ef5c152e80e96a85f278d5f4a0953e1df997aba"
    ),
    "pycparser-2.23.dist-info/RECORD": (
        "0f733560b850866ea8849495f5985af5c25ef40ac954714130498dfbf49f980e"
    ),
}
REMOTE_ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
REMOTE_PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
VERIFY_NODE = "node006"
EXPECTED_SOURCE_COUNT = 29
CHUNK_BYTES = 1024 * 1024
STAGING_ROOT = posixpath.join(
    REMOTE_ROOT, ".input_staging", f"pems_raw_boundary_{SOURCE_INVENTORY_SHA256}"
)
STAGING_REL = posixpath.relpath(STAGING_ROOT, REMOTE_ROOT)


class UploadError(RuntimeError):
    """A fail-closed local or remote contract failure."""


class RemotePartialError(UploadError):
    """Remote state may have changed and must be preserved without retry."""


@dataclass(frozen=True, slots=True)
class FileIdentity:
    relative_path: str
    path: Path
    byte_count: int
    sha256: str
    device: int
    inode: int


@dataclass(frozen=True, slots=True)
class UploadPlan:
    files: tuple[FileIdentity, ...]
    source_inventory_sha256: str
    materializer_sha256: str


@dataclass(frozen=True, slots=True)
class RemoteIdentity:
    byte_count: int
    sha256: str
    device: int
    inode: int


@dataclass(slots=True)
class MutationLatch:
    possible_remote_mutation: bool = False

    def arm(self) -> None:
        self.possible_remote_mutation = True


@dataclass(slots=True)
class TransportClosureSeal:
    """Pinned Windows handles and import guard retained for process lifetime."""

    handles: list[int]
    allowed_origins: frozenset[Path]
    allowed_directories: frozenset[Path]
    guard: Any | None = None

    def close(self) -> None:
        first_error: BaseException | None = None
        if self.guard is not None:
            try:
                sys.meta_path.remove(self.guard)
            except ValueError:
                pass
            except BaseException as exc:
                first_error = exc
            self.guard = None
        if os.name == "nt":
            for handle in reversed(self.handles):
                try:
                    _close_windows_seal_handle(handle)
                except BaseException as exc:
                    if first_error is None:
                        first_error = exc
        self.handles.clear()
        if first_error is not None:
            raise first_error


_ACTIVE_TRANSPORT_SEAL: TransportClosureSeal | None = None
_ACTIVE_RUNTIME_CONTRACT: Mapping[str, Any] | None = None


def require_sha256(value: object, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise UploadError(f"{label} is not a lower-case SHA-256")
    return value


def safe_relative_path(value: object) -> str:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise UploadError("inventory contains an unsafe relative path")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise UploadError("inventory contains an unsafe relative path")
    normalized = path.as_posix()
    if normalized != value:
        raise UploadError("inventory path is not canonical")
    return normalized


def canonical_json_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _confined_local_path(root: Path, relative_path: str) -> Path:
    relative_path = safe_relative_path(relative_path)
    trusted_root = root.resolve(strict=True)
    candidate = (trusted_root / Path(*PurePosixPath(relative_path).parts)).absolute()
    parent = candidate.parent.resolve(strict=True)
    try:
        parent.relative_to(trusted_root)
    except ValueError as exc:
        raise UploadError("local source escapes the trusted repository") from exc
    if candidate.parent.absolute() != parent:
        raise UploadError("local source parent traverses a symlink")
    return candidate


def _read_stable(
    path: Path,
    *,
    expected_bytes: int | None = None,
    expected_sha256: str | None = None,
    retain_bytes: bool = False,
) -> tuple[FileIdentity, bytes | None]:
    if expected_sha256 is not None:
        require_sha256(expected_sha256, "expected file identity")
    try:
        before = os.lstat(path)
    except OSError as exc:
        raise UploadError("required local file is absent") from exc
    if _is_reparse_path(path, before) or not stat.S_ISREG(before.st_mode):
        raise UploadError("required local object is not a real regular file")
    if expected_bytes is not None and before.st_size != expected_bytes:
        raise UploadError("required local file has an unexpected byte count")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise UploadError("required local file cannot be opened safely") from exc
    chunks: list[bytes] | None = [] if retain_bytes else None
    digest = hashlib.sha256()
    total = 0
    try:
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode) or (
            opened.st_dev,
            opened.st_ino,
            opened.st_size,
        ) != (before.st_dev, before.st_ino, before.st_size):
            raise UploadError("required local file changed before hashing")
        while True:
            chunk = os.read(descriptor, CHUNK_BYTES)
            if not chunk:
                break
            digest.update(chunk)
            total += len(chunk)
            if chunks is not None:
                chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    final = os.lstat(path)
    stable = (opened.st_dev, opened.st_ino, opened.st_size)
    if (
        (after.st_dev, after.st_ino, after.st_size) != stable
        or (final.st_dev, final.st_ino, final.st_size) != stable
        or _is_reparse_path(path, final)
        or total != opened.st_size
    ):
        raise UploadError("required local file changed while hashing")
    observed_sha256 = digest.hexdigest()
    if expected_sha256 is not None and observed_sha256 != expected_sha256:
        raise UploadError("required local file has an unexpected SHA-256")
    identity = FileIdentity("", path, total, observed_sha256, opened.st_dev, opened.st_ino)
    return identity, None if chunks is None else b"".join(chunks)


def _import_reviewed_bytes(name: str, source: bytes, source_path: Path) -> types.ModuleType:
    """Execute only caller-supplied bytes whose review hash was checked already."""

    module = types.ModuleType(name)
    module.__file__ = str(source_path)
    module.__package__ = ""
    previous = sys.modules.get(name)
    sys.modules[name] = module
    try:
        exec(compile(source, str(source_path), "exec"), module.__dict__)
    except BaseException:
        raise UploadError("reviewed module could not be imported") from None
    finally:
        if previous is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous
    return module


def load_reviewed_materializer(root: Path = LOCAL_ROOT) -> types.ModuleType:
    path = _confined_local_path(root, MATERIALIZER_REL)
    _identity, payload = _read_stable(path, expected_sha256=MATERIALIZER_SHA256, retain_bytes=True)
    if payload is None:  # pragma: no cover - structural invariant
        raise UploadError("reviewed materializer bytes are unavailable")
    return _import_reviewed_bytes("_reviewed_stage2_raw_materializer", payload, path)


def _source_records(module: types.ModuleType) -> tuple[dict[str, Any], ...]:
    try:
        specs = tuple(module.FIXED_SOURCE_SPECS)
        records = tuple(dict(module.source_record(spec)) for spec in specs)
        inventory_sha = module.source_inventory_sha256(records)
    except BaseException:
        raise UploadError("reviewed materializer inventory API failed") from None
    if len(records) != EXPECTED_SOURCE_COUNT or inventory_sha != SOURCE_INVENTORY_SHA256:
        raise UploadError("reviewed materializer inventory identity is unexpected")
    seen: set[str] = set()
    for record in records:
        if set(record) != {"path", "bytes", "sha256", "role", "date"}:
            raise UploadError("reviewed inventory record has an unexpected schema")
        relative_path = safe_relative_path(record["path"])
        if not relative_path.startswith("data/pems/") or relative_path in seen:
            raise UploadError("reviewed inventory contains an unexpected source path")
        seen.add(relative_path)
        if not isinstance(record["bytes"], int) or record["bytes"] <= 0:
            raise UploadError("reviewed inventory contains an invalid byte count")
        require_sha256(record["sha256"], "source identity")
    return records


def _reviewed_source_records(root: Path = LOCAL_ROOT) -> tuple[dict[str, Any], ...]:
    """Extract the fixed manifest without importing NumPy/Pandas or site code."""

    path = _confined_local_path(root, MATERIALIZER_REL)
    _identity, payload = _read_stable(path, expected_sha256=MATERIALIZER_SHA256, retain_bytes=True)
    if payload is None:  # pragma: no cover - structural invariant
        raise UploadError("reviewed materializer bytes are unavailable")
    try:
        tree = ast.parse(payload, filename=str(path))
        assignments: dict[str, object] = {}
        for node in tree.body:
            if (
                isinstance(node, ast.Assign)
                and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id
                in {
                    "_SOURCE_IDENTITIES",
                    "START_DATE",
                    "TRAIN_END_DATE",
                    "VALIDATION_END_DATE",
                    "END_DATE",
                }
            ):
                assignments[node.targets[0].id] = ast.literal_eval(node.value)
        identities = assignments["_SOURCE_IDENTITIES"]
        start = date.fromisoformat(assignments["START_DATE"])
        train_end = date.fromisoformat(assignments["TRAIN_END_DATE"])
        validation_end = date.fromisoformat(assignments["VALIDATION_END_DATE"])
        end = date.fromisoformat(assignments["END_DATE"])
    except (KeyError, SyntaxError, TypeError, ValueError):
        raise UploadError("reviewed materializer manifest cannot be decoded safely") from None
    if not isinstance(identities, dict) or (start, train_end, validation_end, end) != (
        date(2026, 4, 13),
        date(2026, 4, 26),
        date(2026, 5, 3),
        date(2026, 5, 10),
    ):
        raise UploadError("reviewed materializer manifest boundaries are unexpected")

    metadata_name = "d04_text_meta_2026_04_08.txt"
    expected_names = {metadata_name}
    day = start
    while day <= end:
        expected_names.add(f"d04_text_station_5min_{day:%Y_%m_%d}.txt.gz")
        day += timedelta(days=1)
    if set(identities) != expected_names or len(identities) != EXPECTED_SOURCE_COUNT:
        raise UploadError("reviewed materializer manifest file set is unexpected")

    records: list[dict[str, Any]] = []

    def identity_for(name: str) -> tuple[int, str]:
        value = identities.get(name)
        if (
            not isinstance(value, tuple)
            or len(value) != 2
            or not isinstance(value[0], int)
            or value[0] <= 0
        ):
            raise UploadError("reviewed materializer contains an invalid source identity")
        return value[0], require_sha256(value[1], "source identity")

    byte_count, sha256 = identity_for(metadata_name)
    records.append(
        {
            "path": f"data/pems/{metadata_name}",
            "bytes": byte_count,
            "sha256": sha256,
            "role": "metadata",
            "date": None,
        }
    )
    day = start
    while day <= end:
        name = f"d04_text_station_5min_{day:%Y_%m_%d}.txt.gz"
        byte_count, sha256 = identity_for(name)
        if day <= train_end:
            role = "training"
        elif day <= validation_end:
            role = "validation"
        else:
            role = "future"
        records.append(
            {
                "path": f"data/pems/{name}",
                "bytes": byte_count,
                "sha256": sha256,
                "role": role,
                "date": day.isoformat(),
            }
        )
        day += timedelta(days=1)
    observed_inventory = hashlib.sha256(
        canonical_json_bytes({"schema": "stage2_fixed_source_inventory_v1", "files": records})
    ).hexdigest()
    if observed_inventory != SOURCE_INVENTORY_SHA256:
        raise UploadError("reviewed materializer source inventory identity is unexpected")
    return _source_records(
        types.SimpleNamespace(
            FIXED_SOURCE_SPECS=records,
            source_record=lambda record: record,
            source_inventory_sha256=lambda _records: observed_inventory,
        )
    )


def verify_execution_context(root: Path = LOCAL_ROOT) -> None:
    expected = root.resolve(strict=True)
    if Path.cwd().resolve(strict=True) != expected:
        raise UploadError("current directory is not the canonical repository")
    git_path = GIT_EXECUTABLE.resolve(strict=True)
    if git_path != GIT_EXECUTABLE or _is_reparse_path(GIT_EXECUTABLE):
        raise UploadError("fixed git executable path is not canonical")
    _read_stable(
        git_path,
        expected_bytes=GIT_EXECUTABLE_BYTES,
        expected_sha256=GIT_EXECUTABLE_SHA256,
    )
    git_handle = _open_windows_seal_handle(git_path, directory=False)
    try:
        _read_stable(
            git_path,
            expected_bytes=GIT_EXECUTABLE_BYTES,
            expected_sha256=GIT_EXECUTABLE_SHA256,
        )
        clean_environment = {
            key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if os.environ.get(key)
        }
        clean_environment.update({"LANG": "C", "LC_ALL": "C"})
        result = subprocess.run(
            [str(git_path), "rev-parse", "--show-toplevel"],
            cwd=expected,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=30,
            shell=False,
            close_fds=True,
            env=clean_environment,
        )
    except BaseException:
        raise UploadError("canonical git-root verification failed") from None
    finally:
        _close_windows_seal_handle(git_handle)
    if result.returncode != 0 or Path(result.stdout.strip()).resolve(strict=True) != expected:
        raise UploadError("git top-level is not the canonical repository")


def build_local_plan(root: Path = LOCAL_ROOT) -> UploadPlan:
    """Hash every complete input before a transport module is imported."""

    records = _reviewed_source_records(root)
    files: list[FileIdentity] = []
    for record in records:
        relative_path = safe_relative_path(record["path"])
        path = _confined_local_path(root, relative_path)
        identity, _payload = _read_stable(
            path,
            expected_bytes=record["bytes"],
            expected_sha256=record["sha256"],
        )
        files.append(
            FileIdentity(
                relative_path,
                path,
                identity.byte_count,
                identity.sha256,
                identity.device,
                identity.inode,
            )
        )
    materializer_path = _confined_local_path(root, MATERIALIZER_REL)
    materializer_identity, _payload = _read_stable(
        materializer_path, expected_sha256=MATERIALIZER_SHA256
    )
    files.append(
        FileIdentity(
            MATERIALIZER_REL,
            materializer_path,
            materializer_identity.byte_count,
            materializer_identity.sha256,
            materializer_identity.device,
            materializer_identity.inode,
        )
    )
    unique_paths = {item.relative_path for item in files}
    if len(files) != EXPECTED_SOURCE_COUNT + 1 or len(unique_paths) != len(files):
        raise UploadError("complete upload inventory is not exact")
    return UploadPlan(tuple(files), SOURCE_INVENTORY_SHA256, MATERIALIZER_SHA256)


def _is_transport_module(name: str) -> bool:
    return any(name == root or name.startswith(root + ".") for root in TRANSPORT_MODULE_ROOTS)


def _reject_transport_module_pollution() -> None:
    if any(_is_transport_module(name) for name in tuple(sys.modules)):
        raise UploadError("transport dependency was preloaded before verification")


def _verify_controller_identity() -> None:
    try:
        executable = Path(sys.executable).resolve(strict=True)
        expected = CONTROLLER_PYTHON.resolve(strict=True)
    except OSError:
        raise UploadError("controller executable cannot be resolved") from None
    if executable != expected:
        raise UploadError("upload requires the fixed controller executable")
    _identity, _payload = _read_stable(
        expected,
        expected_bytes=CONTROLLER_PYTHON_BYTES,
        expected_sha256=CONTROLLER_PYTHON_SHA256,
    )
    flags = sys.flags
    if not (
        flags.isolated == 1
        and flags.ignore_environment == 1
        and flags.no_site == 1
        and flags.no_user_site == 1
        and sys.dont_write_bytecode
    ):
        raise UploadError("upload controller requires isolated no-site no-bytecode mode")


def _is_reparse_path(path: Path, observed: os.stat_result | None = None) -> bool:
    if observed is None:
        observed = os.lstat(path)
    attributes = getattr(observed, "st_file_attributes", 0)
    reparse_attribute = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    is_junction = getattr(os.path, "isjunction", lambda _path: False)
    return (
        stat.S_ISLNK(observed.st_mode)
        or bool(attributes & reparse_attribute)
        or bool(is_junction(path))
    )


def _transport_tree_snapshot(
    site_root: Path,
) -> tuple[str, tuple[Path, ...], tuple[Path, ...]]:
    try:
        fixed_root = site_root.resolve(strict=True)
    except OSError:
        raise UploadError("fixed transport package root is absent") from None
    if fixed_root != CONTROLLER_SITE_PACKAGES:
        raise UploadError("transport package root identity is unexpected")
    root_stat = os.lstat(site_root)
    if not stat.S_ISDIR(root_stat.st_mode) or _is_reparse_path(site_root, root_stat):
        raise UploadError("transport package root is not a real directory")

    directories: list[Path] = []
    files: list[Path] = []

    def visit(directory: Path) -> None:
        observed = os.lstat(directory)
        if not stat.S_ISDIR(observed.st_mode) or _is_reparse_path(directory, observed):
            raise UploadError("transport closure contains a non-real directory")
        directories.append(directory)
        try:
            entries = sorted(os.scandir(directory), key=lambda item: item.name)
        except OSError:
            raise UploadError("transport closure cannot be enumerated") from None
        for entry in entries:
            path = Path(entry.path)
            try:
                entry_stat = entry.stat(follow_symlinks=False)
            except OSError:
                raise UploadError("transport closure entry cannot be inspected") from None
            if _is_reparse_path(path, entry_stat):
                raise UploadError("transport closure contains a reparse point")
            if stat.S_ISDIR(entry_stat.st_mode):
                visit(path)
            elif stat.S_ISREG(entry_stat.st_mode):
                files.append(path)
            else:
                raise UploadError("transport closure contains a non-regular entry")

    for name in TRANSPORT_CLOSURE_ROOTS:
        candidate = site_root / name
        if not candidate.exists():
            raise UploadError("transport closure root is absent")
        visit(candidate)
    for name in TRANSPORT_CLOSURE_SINGLE_FILES:
        candidate = site_root / name
        observed = os.lstat(candidate)
        if not stat.S_ISREG(observed.st_mode) or _is_reparse_path(candidate, observed):
            raise UploadError("transport closure native module is not a real file")
        files.append(candidate)

    directory_records = sorted(path.relative_to(site_root).as_posix() for path in directories)
    file_records = []
    total_bytes = 0
    for path in sorted(files, key=lambda item: item.relative_to(site_root).as_posix()):
        identity, _payload = _read_stable(path)
        relative = path.relative_to(site_root).as_posix()
        file_records.append(
            {"path": relative, "bytes": identity.byte_count, "sha256": identity.sha256}
        )
        total_bytes += identity.byte_count
    if (
        len(directory_records) != TRANSPORT_CLOSURE_DIRECTORY_COUNT
        or len(file_records) != TRANSPORT_CLOSURE_FILE_COUNT
        or total_bytes != TRANSPORT_CLOSURE_TOTAL_BYTES
    ):
        raise UploadError("transport dependency closure inventory is unexpected")
    for relative, expected_sha256 in TRANSPORT_RECORD_SHA256.items():
        matching = [item for item in file_records if item["path"] == relative]
        if len(matching) != 1 or matching[0]["sha256"] != expected_sha256:
            raise UploadError("transport distribution RECORD identity is unexpected")
    payload = json.dumps(
        {
            "schema": TRANSPORT_CLOSURE_SCHEMA,
            "directories": directory_records,
            "files": file_records,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    aggregate = hashlib.sha256(payload).hexdigest()
    if aggregate != TRANSPORT_CLOSURE_SHA256:
        raise UploadError("transport dependency closure identity is unexpected")
    return aggregate, tuple(directories), tuple(files)


def _open_windows_seal_handle(path: Path, *, directory: bool) -> int:
    if os.name != "nt":
        raise UploadError("transport closure sealing requires Windows")
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel32.CreateFileW
    create_file.argtypes = (
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
    )
    create_file.restype = ctypes.c_void_p
    flags = 0x00200000 | (0x02000000 if directory else 0)
    handle = create_file(str(path), 0x00000080, 0x00000001, None, 3, flags, None)
    invalid = ctypes.c_void_p(-1).value
    if handle is None or handle == invalid:
        raise UploadError("transport closure cannot be sealed")
    return int(handle)


def _close_windows_seal_handle(handle: int) -> None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = (ctypes.c_void_p,)
    close_handle.restype = ctypes.c_int
    if close_handle(ctypes.c_void_p(handle)) == 0:
        raise UploadError("transport closure handle could not be closed")


def _seal_transport_closure(*, retain: bool) -> TransportClosureSeal:
    _verify_controller_identity()
    first_hash, directories, files = _transport_tree_snapshot(CONTROLLER_SITE_PACKAGES)
    handles: list[int] = []
    try:
        # Denying write/delete sharing keeps each reviewed file and directory
        # immutable while native and Python import loaders consume it.
        handles.append(_open_windows_seal_handle(CONTROLLER_SITE_PACKAGES, directory=True))
        for path in directories:
            handles.append(_open_windows_seal_handle(path, directory=True))
        for path in files:
            handles.append(_open_windows_seal_handle(path, directory=False))
        second_hash, second_directories, second_files = _transport_tree_snapshot(
            CONTROLLER_SITE_PACKAGES
        )
        if (
            first_hash != second_hash
            or tuple(path.resolve(strict=True) for path in directories)
            != tuple(path.resolve(strict=True) for path in second_directories)
            or tuple(path.resolve(strict=True) for path in files)
            != tuple(path.resolve(strict=True) for path in second_files)
        ):
            raise UploadError("transport dependency closure changed while sealing")
        seal = TransportClosureSeal(
            handles=handles,
            allowed_origins=frozenset(path.resolve(strict=True) for path in files),
            allowed_directories=frozenset(path.resolve(strict=True) for path in directories),
        )
        handles = []
        if not retain:
            seal.close()
        return seal
    finally:
        if handles:
            temporary = TransportClosureSeal(handles, frozenset(), frozenset())
            temporary.close()


class _PinnedTransportFinder:
    def __init__(self, seal: TransportClosureSeal):
        self.seal = seal

    def find_spec(self, fullname: str, path=None, target=None):
        if not _is_transport_module(fullname):
            return None
        if "." not in fullname:
            search_path = [str(CONTROLLER_SITE_PACKAGES)]
        else:
            try:
                search_directories = tuple(Path(item).resolve(strict=True) for item in path)
            except (OSError, TypeError):
                raise UploadError("transport package search path is invalid") from None
            if not search_directories or any(
                item not in self.seal.allowed_directories for item in search_directories
            ):
                raise UploadError("transport package search path is outside the reviewed closure")
            search_path = [str(item) for item in search_directories]
        spec = importlib.machinery.PathFinder.find_spec(fullname, search_path, target)
        origin = None if spec is None else spec.origin
        if not isinstance(origin, str) or origin in {"built-in", "frozen"}:
            raise UploadError("transport import has no reviewed disk origin")
        try:
            resolved = Path(origin).resolve(strict=True)
        except OSError:
            raise UploadError("transport import origin cannot be resolved") from None
        if resolved not in self.seal.allowed_origins:
            raise UploadError("transport import origin is outside the reviewed closure")
        return spec


def _purge_transport_modules() -> None:
    for name in tuple(sys.modules):
        if _is_transport_module(name):
            sys.modules.pop(name, None)


def _validate_loaded_transport_modules(seal: TransportClosureSeal) -> None:
    related = [(name, module) for name, module in sys.modules.items() if _is_transport_module(name)]
    if not related or not any(name == "paramiko" for name, _module in related):
        raise UploadError("reviewed Paramiko module was not loaded")
    for name, module in related:
        if name == "_sodium.lib":
            sodium = sys.modules.get("_sodium")
            if sodium is None or module is not getattr(sodium, "lib", None):
                raise UploadError("loaded transport native alias is unexpected")
            continue
        origin = getattr(getattr(module, "__spec__", None), "origin", None)
        if not isinstance(origin, str):
            origin = getattr(module, "__file__", None)
        if not isinstance(origin, str):
            raise UploadError("loaded transport module has no disk origin")
        try:
            resolved = Path(origin).resolve(strict=True)
        except OSError:
            raise UploadError("loaded transport module origin cannot be resolved") from None
        if resolved not in seal.allowed_origins:
            raise UploadError("loaded transport module is outside the reviewed closure")
        for package_path in tuple(getattr(module, "__path__", ())):
            try:
                resolved_directory = Path(package_path).resolve(strict=True)
            except OSError:
                raise UploadError("loaded transport package path cannot be resolved") from None
            if resolved_directory not in seal.allowed_directories:
                raise UploadError("loaded transport package path is outside the reviewed closure")


def _load_verified_paramiko() -> types.ModuleType:
    global _ACTIVE_TRANSPORT_SEAL
    _reject_transport_module_pollution()
    if _ACTIVE_TRANSPORT_SEAL is not None:
        raise UploadError("transport dependency seal is already active")
    seal = _seal_transport_closure(retain=True)
    guard = _PinnedTransportFinder(seal)
    seal.guard = guard
    sys.meta_path.insert(0, guard)
    site_text = str(CONTROLLER_SITE_PACKAGES)
    if site_text in sys.path:
        _purge_transport_modules()
        seal.close()
        raise UploadError("fixed site-packages was unexpectedly active before import")
    sys.path.insert(0, site_text)
    try:
        module = importlib.import_module("paramiko")
        if getattr(module, "__version__", None) != PARAMIKO_VERSION:
            raise UploadError("fixed controller has an unexpected Paramiko version")
        _validate_loaded_transport_modules(seal)
    except BaseException:
        _purge_transport_modules()
        seal.close()
        raise UploadError("reviewed transport dependency import failed") from None
    finally:
        try:
            sys.path.remove(site_text)
        except ValueError:
            pass
    _ACTIVE_TRANSPORT_SEAL = seal
    atexit.register(seal.close)
    return module


def _release_active_transport_seal() -> None:
    global _ACTIVE_TRANSPORT_SEAL
    seal = _ACTIVE_TRANSPORT_SEAL
    _ACTIVE_TRANSPORT_SEAL = None
    _purge_transport_modules()
    if seal is not None:
        seal.close()


def verify_controller_environment() -> None:
    _reject_transport_module_pollution()
    _seal_transport_closure(retain=False)


def _env_secret(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"missing environment variable {name}")
    return value


def _exact_mapping(
    value: object,
    expected_keys: set[str],
    label: str,
) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != expected_keys:
        raise UploadError(f"{label} schema differs")
    return value


def load_runtime_contract(root: Path = LOCAL_ROOT) -> Mapping[str, Any]:
    path = _confined_local_path(root, RUNTIME_CONTRACT_REL)
    _identity, payload = _read_stable(
        path,
        expected_sha256=RUNTIME_CONTRACT_SHA256,
        retain_bytes=True,
    )
    if payload is None:  # pragma: no cover - structural invariant
        raise UploadError("runtime contract bytes are unavailable")
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise UploadError("runtime contract is invalid JSON") from None
    contract = _exact_mapping(
        value,
        {
            "schema",
            "document_class",
            "formal_upload_approved",
            "infrastructure_trust_boundary",
            "local_controller",
            "remote_helper_runtime",
            "internal_node_ssh",
        },
        "runtime contract",
    )
    if (
        contract["schema"] != RUNTIME_CONTRACT_SCHEMA
        or contract["document_class"] != "internal_reproducibility_control_only"
        or type(contract["formal_upload_approved"]) is not bool
    ):
        raise UploadError("runtime contract header differs")
    trust = _exact_mapping(
        contract["infrastructure_trust_boundary"],
        {
            "local_windows_os_and_python_startup",
            "gpu2_hpc_os_sshd_login_shell_and_system_tools",
            "system_tool_self_attestation_claimed",
        },
        "infrastructure trust boundary",
    )
    if trust != {
        "local_windows_os_and_python_startup": "externally_certified_infrastructure",
        "gpu2_hpc_os_sshd_login_shell_and_system_tools": ("externally_certified_infrastructure"),
        "system_tool_self_attestation_claimed": False,
    }:
        raise UploadError("infrastructure trust boundary differs")
    local = _exact_mapping(
        contract["local_controller"],
        {
            "python_executable",
            "python_executable_bytes",
            "python_executable_sha256",
            "required_flags",
            "transport_closure_sha256",
        },
        "local controller contract",
    )
    if local != {
        "python_executable": CONTROLLER_PYTHON.as_posix(),
        "python_executable_bytes": CONTROLLER_PYTHON_BYTES,
        "python_executable_sha256": CONTROLLER_PYTHON_SHA256,
        "required_flags": ["-I", "-B", "-S"],
        "transport_closure_sha256": TRANSPORT_CLOSURE_SHA256,
    }:
        raise UploadError("local controller contract differs")
    remote = _exact_mapping(
        contract["remote_helper_runtime"],
        {
            "python_executable",
            "python_executable_bytes",
            "python_executable_sha256",
            "runtime_manifest_path",
            "runtime_manifest_bytes",
            "runtime_manifest_sha256",
            "required_flags",
            "clean_environment",
        },
        "remote helper runtime contract",
    )
    if (
        remote["python_executable"] != REMOTE_PYTHON
        or remote["required_flags"] != ["-I", "-B", "-S"]
        or remote["clean_environment"] != {"LANG": "C", "LC_ALL": "C", "PATH": "/usr/bin:/bin"}
    ):
        raise UploadError("remote helper runtime policy differs")
    internal = _exact_mapping(
        contract["internal_node_ssh"],
        {
            "node",
            "algorithm",
            "fingerprint_sha256",
            "known_hosts_path",
            "known_hosts_bytes",
            "known_hosts_sha256",
            "sudo_path",
            "env_path",
            "ssh_path",
            "runuser_path",
            "bash_path",
            "sha256sum_path",
            "stat_path",
            "test_path",
            "ssh_config_path",
            "global_known_hosts_path",
        },
        "internal node SSH contract",
    )
    expected_internal_paths = {
        "node": VERIFY_NODE,
        "algorithm": "ssh-ed25519",
        "known_hosts_path": "/root/.ssh/known_hosts",
        "sudo_path": "/usr/bin/sudo",
        "env_path": "/usr/bin/env",
        "ssh_path": "/usr/bin/ssh",
        "runuser_path": "/usr/sbin/runuser",
        "bash_path": "/bin/bash",
        "sha256sum_path": "/usr/bin/sha256sum",
        "stat_path": "/usr/bin/stat",
        "test_path": "/usr/bin/test",
        "ssh_config_path": "/dev/null",
        "global_known_hosts_path": "/dev/null",
    }
    if any(internal[key] != expected for key, expected in expected_internal_paths.items()):
        raise UploadError("internal node SSH policy differs")
    return contract


def require_formal_runtime_contract(root: Path = LOCAL_ROOT) -> Mapping[str, Any]:
    contract = load_runtime_contract(root)
    if contract["formal_upload_approved"] is not True:
        raise UploadError("formal upload runtime contract is not approved")
    remote = contract["remote_helper_runtime"]
    internal = contract["internal_node_ssh"]
    for key in ("python_executable_bytes", "runtime_manifest_bytes"):
        if type(remote[key]) is not int or remote[key] <= 0:
            raise UploadError("remote helper runtime size pin is absent")
    for key in ("python_executable_sha256", "runtime_manifest_sha256"):
        require_sha256(remote[key], "remote helper runtime identity")
    if not isinstance(remote["runtime_manifest_path"], str) or not remote[
        "runtime_manifest_path"
    ].startswith(REMOTE_ROOT + "/"):
        raise UploadError("remote runtime manifest path is not anchored")
    if type(internal["known_hosts_bytes"]) is not int or internal["known_hosts_bytes"] <= 0:
        raise UploadError("internal known-hosts size pin is absent")
    require_sha256(internal["known_hosts_sha256"], "internal known-hosts identity")
    fingerprint = internal["fingerprint_sha256"]
    if (
        not isinstance(fingerprint, str)
        or re.fullmatch(r"SHA256:[A-Za-z0-9+/]+={0,2}", fingerprint) is None
    ):
        raise UploadError("internal node host-key fingerprint is absent")
    return contract


def load_reviewed_session(root: Path = LOCAL_ROOT) -> type[Any]:
    _reject_transport_module_pollution()
    dispatcher_path = _confined_local_path(root, DISPATCHER_REL)
    _identity, dispatcher_payload = _read_stable(
        dispatcher_path,
        expected_sha256=DISPATCHER_SHA256,
        retain_bytes=True,
    )
    helper_path = _confined_local_path(root, TRANSPORT_HELPER_REL)
    _helper_identity, helper_payload = _read_stable(
        helper_path,
        expected_sha256=TRANSPORT_HELPER_SHA256,
        retain_bytes=True,
    )
    if dispatcher_payload is None or helper_payload is None:  # pragma: no cover
        raise UploadError("reviewed transport bytes are unavailable")
    verified_paramiko = _load_verified_paramiko()

    # The reviewed v3 dispatcher imports only env_secret from this helper.  Pin
    # the helper bytes, but expose a minimal in-memory module so no mutable disk
    # module is executed transitively during dispatcher import.
    helper_name = "deploy_stage2_masked_st_transformer_unified_to_hpc"
    synthetic_helper = types.ModuleType(helper_name)
    synthetic_helper.env_secret = _env_secret
    previous_helper = sys.modules.get(helper_name)
    sys.modules[helper_name] = synthetic_helper
    try:
        module = _import_reviewed_bytes(
            "_reviewed_stage1_dispatcher", dispatcher_payload, dispatcher_path
        )
        if getattr(module, "paramiko", None) is not verified_paramiko:
            raise UploadError("reviewed dispatcher did not consume the sealed Paramiko module")
    except BaseException:
        _release_active_transport_seal()
        raise UploadError("reviewed dispatcher import failed") from None
    finally:
        if previous_helper is None:
            sys.modules.pop(helper_name, None)
        else:
            sys.modules[helper_name] = previous_helper
    session = getattr(module, "Session", None)
    if not isinstance(session, type):
        _release_active_transport_seal()
        raise UploadError("reviewed dispatcher does not expose Session")
    return session


def _remote_path(relative_path: str) -> str:
    relative_path = safe_relative_path(relative_path)
    result = posixpath.join(REMOTE_ROOT, relative_path)
    if posixpath.normpath(result) != result or not result.startswith(REMOTE_ROOT + "/"):
        raise UploadError("remote target escapes the fixed repository")
    return result


REMOTE_ANCHORED_HELPER = r"""
import hashlib, json, os, stat, sys

DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW

def emit(value):
    print(json.dumps(value, sort_keys=True, separators=(",", ":")), flush=True)

def parts(value, absolute=False):
    if not value or "\\" in value or "\x00" in value:
        raise RuntimeError("bad_path")
    if absolute != value.startswith("/"):
        raise RuntimeError("bad_path")
    result = tuple(item for item in value.split("/") if item)
    if not result or any(item in (".", "..") for item in result):
        raise RuntimeError("bad_path")
    return result

def descend(start_fd, names, create):
    current = os.dup(start_fd)
    try:
        for name in names:
            try:
                following = os.open(name, DIR_FLAGS, dir_fd=current)
            except FileNotFoundError:
                if not create:
                    os.close(current)
                    return None
                os.mkdir(name, 0o700, dir_fd=current)
                os.fsync(current)
                following = os.open(name, DIR_FLAGS, dir_fd=current)
            os.close(current)
            current = following
        return current
    except BaseException:
        os.close(current)
        raise

def open_root(root):
    top = os.open("/", DIR_FLAGS)
    try:
        result = descend(top, parts(root, absolute=True), False)
    finally:
        os.close(top)
    if result is None:
        raise RuntimeError("root_absent")
    return result

def entry_stat(parent_fd, name):
    try:
        return os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        return None

def hash_entry(parent_fd, name):
    before = entry_stat(parent_fd, name)
    if before is None or not stat.S_ISREG(before.st_mode):
        raise RuntimeError("not_regular")
    fd = os.open(name, FILE_FLAGS, dir_fd=parent_fd)
    try:
        opened = os.fstat(fd)
        first = (before.st_dev, before.st_ino, before.st_size)
        identity = (opened.st_dev, opened.st_ino, opened.st_size)
        if not stat.S_ISREG(opened.st_mode) or first != identity:
            raise RuntimeError("identity_before")
        digest = hashlib.sha256()
        total = 0
        while True:
            chunk = os.read(fd, 1048576)
            if not chunk:
                break
            digest.update(chunk)
            total += len(chunk)
        after = os.fstat(fd)
    finally:
        os.close(fd)
    final = entry_stat(parent_fd, name)
    if final is None:
        raise RuntimeError("identity_after")
    if identity != (after.st_dev, after.st_ino, after.st_size):
        raise RuntimeError("identity_after")
    if identity != (final.st_dev, final.st_ino, final.st_size):
        raise RuntimeError("identity_after")
    if total != opened.st_size:
        raise RuntimeError("short_read")
    return {
        "bytes": total,
        "sha256": digest.hexdigest(),
        "device": opened.st_dev,
        "inode": opened.st_ino,
    }

def same_expected(value, expected_bytes, expected_sha):
    return value["bytes"] == expected_bytes and value["sha256"] == expected_sha

def inspect(root_fd, relative, expected_bytes, expected_sha):
    names = parts(relative)
    parent = descend(root_fd, names[:-1], False)
    if parent is None:
        emit({"state": "absent"})
        return
    try:
        observed = entry_stat(parent, names[-1])
        if observed is None:
            emit({"state": "absent"})
        elif not stat.S_ISREG(observed.st_mode):
            emit({"state": "conflict"})
        else:
            identity = hash_entry(parent, names[-1])
            state = "exact" if same_expected(identity, expected_bytes, expected_sha) else "mismatch"
            emit({"state": state, "identity": identity})
    finally:
        os.close(parent)

def write_all(fd, payload):
    offset = 0
    while offset < len(payload):
        count = os.write(fd, payload[offset:])
        if count <= 0:
            raise RuntimeError("short_write")
        offset += count

def put(root_fd, relative, expected_bytes, expected_sha, staging_relative, token):
    target_names = parts(relative)
    staging_names = parts(staging_relative)
    target_parent = descend(root_fd, target_names[:-1], True)
    staging_parent = descend(root_fd, staging_names, True)
    target_name = target_names[-1]
    temp_name = token + ".part"
    try:
        if entry_stat(target_parent, target_name) is not None:
            emit({"state": "race_existing"})
            raise SystemExit(74)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        temp_fd = os.open(temp_name, flags, 0o600, dir_fd=staging_parent)
        emit({"state": "ready"})
        digest = hashlib.sha256()
        total = 0
        try:
            while True:
                chunk = sys.stdin.buffer.read(1048576)
                if not chunk:
                    break
                write_all(temp_fd, chunk)
                digest.update(chunk)
                total += len(chunk)
            os.fsync(temp_fd)
            temp_stat = os.fstat(temp_fd)
        finally:
            os.close(temp_fd)
        os.fsync(staging_parent)
        if total != expected_bytes or digest.hexdigest() != expected_sha:
            raise SystemExit(75)
        if not stat.S_ISREG(temp_stat.st_mode) or temp_stat.st_size != expected_bytes:
            raise SystemExit(75)
        staged = hash_entry(staging_parent, temp_name)
        if not same_expected(staged, expected_bytes, expected_sha):
            raise SystemExit(75)
        try:
            os.link(
                temp_name,
                target_name,
                src_dir_fd=staging_parent,
                dst_dir_fd=target_parent,
                follow_symlinks=False,
            )
        except FileExistsError:
            emit({"state": "race_existing"})
            raise SystemExit(74)
        os.fsync(target_parent)
        published = hash_entry(target_parent, target_name)
        staged_after = hash_entry(staging_parent, temp_name)
        if published != staged_after:
            raise SystemExit(76)
        emit({"state": "published", "identity": published})
    finally:
        os.close(staging_parent)
        os.close(target_parent)

def main():
    mode, root, relative = sys.argv[1:4]
    expected_bytes = int(sys.argv[4])
    expected_sha = sys.argv[5]
    root_fd = open_root(root)
    try:
        if mode == "inspect":
            inspect(root_fd, relative, expected_bytes, expected_sha)
        elif mode == "put":
            put(root_fd, relative, expected_bytes, expected_sha, sys.argv[6], sys.argv[7])
        else:
            raise RuntimeError("bad_mode")
    finally:
        os.close(root_fd)

try:
    main()
except SystemExit:
    raise
except BaseException:
    raise SystemExit(79)
"""


def _remote_python(source: str, *arguments: str) -> str:
    payload = base64.b64encode(source.encode("utf-8")).decode("ascii")
    driver = f"import base64;exec(compile(base64.b64decode('{payload}'),'<stage2-upload>','exec'))"
    return shlex.join(
        (
            "/usr/bin/env",
            "-i",
            "PATH=/usr/bin:/bin",
            "LC_ALL=C",
            "LANG=C",
            REMOTE_PYTHON,
            "-I",
            "-B",
            "-S",
            "-c",
            driver,
            *arguments,
        )
    )


def _active_runtime_contract() -> Mapping[str, Any]:
    if _ACTIVE_RUNTIME_CONTRACT is None:
        raise UploadError("formal runtime contract is not active")
    return _ACTIVE_RUNTIME_CONTRACT


def verify_remote_runtime_contract(session: Any, contract: Mapping[str, Any]) -> None:
    remote = contract["remote_helper_runtime"]
    internal = contract["internal_node_ssh"]
    runtime_paths = (remote["python_executable"], remote["runtime_manifest_path"])
    runtime_expected = (
        (remote["python_executable_sha256"], remote["python_executable_bytes"]),
        (remote["runtime_manifest_sha256"], remote["runtime_manifest_bytes"]),
    )
    runtime_script = "; ".join(
        f"{internal['sha256sum_path']} -- {shlex.quote(path)}; "
        f"{internal['stat_path']} --format=%s -- {shlex.quote(path)}"
        for path in runtime_paths
    )
    runtime_command = shlex.join(
        (
            internal["env_path"],
            "-i",
            "PATH=/usr/bin:/bin",
            "LC_ALL=C",
            "LANG=C",
            internal["bash_path"],
            "--noprofile",
            "--norc",
            "-c",
            "set -eu; " + runtime_script,
        )
    )
    known_hosts_script = (
        f"{internal['sha256sum_path']} -- {shlex.quote(internal['known_hosts_path'])}; "
        f"{internal['stat_path']} --format=%s -- {shlex.quote(internal['known_hosts_path'])}"
    )
    known_hosts_command = shlex.join(
        (
            internal["sudo_path"],
            "-n",
            internal["env_path"],
            "-i",
            "PATH=/usr/bin:/bin",
            "LC_ALL=C",
            "LANG=C",
            internal["bash_path"],
            "--noprofile",
            "--norc",
            "-c",
            "set -eu; " + known_hosts_script,
        )
    )
    try:
        runtime_result = session.login(runtime_command, timeout=600)
        known_hosts_result = session.login(known_hosts_command, timeout=600)
    except BaseException:
        raise UploadError("remote runtime contract inspection failed") from None
    if (
        getattr(runtime_result, "returncode", None) != 0
        or getattr(known_hosts_result, "returncode", None) != 0
    ):
        raise UploadError("remote runtime contract inspection failed")

    def parse_pairs(text: object, count: int) -> tuple[tuple[str, int], ...]:
        if not isinstance(text, str):
            raise UploadError("remote runtime contract output is invalid")
        lines = text.splitlines()
        if len(lines) != count * 2:
            raise UploadError("remote runtime contract output is incomplete")
        observed: list[tuple[str, int]] = []
        for index in range(count):
            digest_fields = lines[index * 2].split()
            size_text = lines[index * 2 + 1].strip()
            if len(digest_fields) != 2 or not size_text.isdecimal():
                raise UploadError("remote runtime contract output is invalid")
            observed.append(
                (require_sha256(digest_fields[0], "remote runtime identity"), int(size_text))
            )
        return tuple(observed)

    if parse_pairs(runtime_result.stdout, 2) != runtime_expected:
        raise UploadError("remote helper runtime identity differs")
    known_hosts_expected = ((internal["known_hosts_sha256"], internal["known_hosts_bytes"]),)
    if parse_pairs(known_hosts_result.stdout, 1) != known_hosts_expected:
        raise UploadError("internal known-hosts identity differs")


def _pinned_internal_node_command(node: str, command: str) -> str:
    contract = _active_runtime_contract()
    internal = contract["internal_node_ssh"]
    if node != internal["node"] or node != VERIFY_NODE:
        raise UploadError("internal verification node differs")
    user = "zhengliang01"
    child = shlex.join(
        (
            internal["runuser_path"],
            "-u",
            user,
            "--",
            internal["env_path"],
            "-i",
            f"HOME=/home/{user}",
            f"USER={user}",
            f"LOGNAME={user}",
            "PATH=/usr/bin:/bin",
            "LC_ALL=C",
            "LANG=C",
            internal["bash_path"],
            "--noprofile",
            "--norc",
            "-c",
            command,
        )
    )
    ssh = shlex.join(
        (
            internal["sudo_path"],
            "-n",
            internal["env_path"],
            "-i",
            "PATH=/usr/bin:/bin",
            "LC_ALL=C",
            "LANG=C",
            internal["ssh_path"],
            "-F",
            internal["ssh_config_path"],
            "-o",
            "BatchMode=yes",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            f"HostKeyAlgorithms={internal['algorithm']}",
            "-o",
            f"UserKnownHostsFile={internal['known_hosts_path']}",
            "-o",
            f"GlobalKnownHostsFile={internal['global_known_hosts_path']}",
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
        )
    )
    verify_known_hosts = (
        f"observed=$({internal['sudo_path']} -n {internal['env_path']} -i "
        "PATH=/usr/bin:/bin LC_ALL=C LANG=C "
        f"{internal['sha256sum_path']} -- {shlex.quote(internal['known_hosts_path'])}); "
        "observed=${observed%% *}; "
        f'{internal["test_path"]} "$observed" = '
        f"{shlex.quote(internal['known_hosts_sha256'])}"
    )
    return verify_known_hosts + " && exec " + ssh


def _identity_from_payload(payload: object) -> RemoteIdentity:
    try:
        if not isinstance(payload, dict):
            raise ValueError
        if set(payload) != {"bytes", "sha256", "device", "inode"}:
            raise ValueError
        require_sha256(payload["sha256"], "remote identity")
        values = (payload["bytes"], payload["device"], payload["inode"])
        if any(not isinstance(value, int) or value < 0 for value in values):
            raise ValueError
    except BaseException:
        raise UploadError("remote identity payload is invalid") from None
    return RemoteIdentity(payload["bytes"], payload["sha256"], payload["device"], payload["inode"])


def inspect_remote(
    session: Any,
    expected: FileIdentity,
    *,
    node: str | None = None,
) -> tuple[str, RemoteIdentity | None]:
    command = _remote_python(
        REMOTE_ANCHORED_HELPER,
        "inspect",
        REMOTE_ROOT,
        expected.relative_path,
        str(expected.byte_count),
        expected.sha256,
    )
    try:
        if node is None:
            result = session.login(command, timeout=600)
        else:
            result = session.login(_pinned_internal_node_command(node, command), timeout=600)
    except BaseException:
        raise UploadError("remote identity inspection transport failed") from None
    if getattr(result, "returncode", None) != 0:
        raise UploadError("remote identity inspection failed")
    try:
        payload = json.loads(result.stdout.strip())
    except BaseException:
        raise UploadError("remote identity payload is invalid") from None
    if not isinstance(payload, dict) or payload.get("state") not in {
        "absent",
        "conflict",
        "mismatch",
        "exact",
    }:
        raise UploadError("remote inspection state is invalid")
    state = payload["state"]
    if state in {"absent", "conflict"}:
        if set(payload) != {"state"}:
            raise UploadError("remote inspection payload has unexpected fields")
        return state, None
    if set(payload) != {"state", "identity"}:
        raise UploadError("remote inspection payload has unexpected fields")
    return state, _identity_from_payload(payload["identity"])


def _require_expected_remote(observed: RemoteIdentity, expected: FileIdentity) -> None:
    if observed.byte_count != expected.byte_count or observed.sha256 != expected.sha256:
        raise UploadError("remote object differs from the fixed local identity")


def _open_local_for_transfer(expected: FileIdentity) -> tuple[int, os.stat_result]:
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(expected.path, flags)
    except OSError:
        raise UploadError("local source cannot be reopened safely") from None
    try:
        observed = os.fstat(descriptor)
    except BaseException:
        os.close(descriptor)
        raise UploadError("local source cannot be inspected safely") from None
    if not stat.S_ISREG(observed.st_mode) or (
        observed.st_dev,
        observed.st_ino,
        observed.st_size,
    ) != (expected.device, expected.inode, expected.byte_count):
        os.close(descriptor)
        raise UploadError("local source identity changed after planning")
    return descriptor, observed


def _channel_text(value: bytes | str) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    raise RemotePartialError("remote helper returned an invalid stream")


def _parse_protocol_line(value: bytes | str, expected_state: str) -> dict[str, Any]:
    try:
        payload = json.loads(_channel_text(value).strip())
    except BaseException:
        raise RemotePartialError("remote helper protocol is ambiguous") from None
    if not isinstance(payload, dict) or payload.get("state") != expected_state:
        raise RemotePartialError("remote helper protocol is ambiguous")
    return payload


def stream_anchored_put(
    session: Any,
    expected: FileIdentity,
    token: str,
) -> RemoteIdentity:
    command = _remote_python(
        REMOTE_ANCHORED_HELPER,
        "put",
        REMOTE_ROOT,
        expected.relative_path,
        str(expected.byte_count),
        expected.sha256,
        STAGING_REL,
        token,
    )
    hpc = getattr(session, "hpc", None)
    if hpc is None:
        raise RemotePartialError("reviewed HPC transport is unavailable")
    try:
        stdin, stdout, stderr = hpc.exec_command(command, timeout=7200)
        first_line = stdout.readline()
        ready = _parse_protocol_line(first_line, "ready")
        if set(ready) != {"state"}:
            raise RemotePartialError("remote helper ready payload is invalid")
    except RemotePartialError:
        raise
    except BaseException:
        raise RemotePartialError("anchored remote helper did not become ready") from None

    descriptor, initial = _open_local_for_transfer(expected)
    digest = hashlib.sha256()
    total = 0
    try:
        try:
            while True:
                chunk = os.read(descriptor, CHUNK_BYTES)
                if not chunk:
                    break
                stdin.write(chunk)
                digest.update(chunk)
                total += len(chunk)
            stdin.flush()
        except BaseException:
            raise RemotePartialError("remote transfer is partial or uncertain") from None
        finally:
            try:
                stdin.close()
            except BaseException:
                raise RemotePartialError("remote input close is uncertain") from None
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    final = os.lstat(expected.path)
    stable = (initial.st_dev, initial.st_ino, initial.st_size)
    if (
        (after.st_dev, after.st_ino, after.st_size) != stable
        or (final.st_dev, final.st_ino, final.st_size) != stable
        or stat.S_ISLNK(final.st_mode)
        or total != expected.byte_count
        or digest.hexdigest() != expected.sha256
    ):
        raise RemotePartialError("local source changed during remote transfer")
    try:
        remainder = _channel_text(stdout.read())
        _channel_text(stderr.read())
        returncode = stdout.channel.recv_exit_status()
    except BaseException:
        raise RemotePartialError("remote publication outcome is uncertain") from None
    if returncode != 0:
        raise RemotePartialError("remote anchored publication failed")
    published = _parse_protocol_line(remainder, "published")
    if set(published) != {"state", "identity"}:
        raise RemotePartialError("remote publication payload is invalid")
    return _identity_from_payload(published["identity"])


def _same_inode(left: RemoteIdentity, right: RemoteIdentity) -> bool:
    return (left.device, left.inode) == (right.device, right.inode)


def upload_one(
    session: Any,
    expected: FileIdentity,
    latch: MutationLatch,
    *,
    token_factory: Callable[[], str] = lambda: secrets.token_hex(16),
) -> str:
    _remote_path(expected.relative_path)
    state, login_identity = inspect_remote(session, expected)
    if state == "exact":
        if login_identity is None:  # pragma: no cover
            raise UploadError("remote exact identity is absent")
        node_state, node_identity = inspect_remote(session, expected, node=VERIFY_NODE)
        if node_state != "exact" or node_identity is None:
            raise UploadError("remote target is not exact on the verification node")
        _require_expected_remote(login_identity, expected)
        _require_expected_remote(node_identity, expected)
        if not _same_inode(login_identity, node_identity):
            raise UploadError("remote target inode is not shared consistently")
        return "skipped_exact"
    if state in {"conflict", "mismatch"}:
        raise UploadError("remote target conflicts with the fixed local identity")
    if state != "absent":  # pragma: no cover
        raise UploadError("remote target state is invalid")

    token = token_factory()
    invalid_token = (
        not isinstance(token, str)
        or len(token) < 16
        or any(ch not in "0123456789abcdef" for ch in token)
    )
    if invalid_token:
        raise UploadError("staging token is invalid")
    # The helper can create parent directories and its exclusive staging inode
    # before it sends the ready handshake, so the latch must be armed first.
    latch.arm()
    published = stream_anchored_put(session, expected, token)
    _require_expected_remote(published, expected)
    node_state, node_identity = inspect_remote(session, expected, node=VERIFY_NODE)
    if node_state != "exact" or node_identity is None:
        raise RemotePartialError("published target is not exact on the verification node")
    _require_expected_remote(node_identity, expected)
    if not _same_inode(published, node_identity):
        raise RemotePartialError("shared-filesystem inode verification failed")
    return "uploaded_verified"


def execute_upload(
    session: Any,
    plan: UploadPlan,
    latch: MutationLatch,
) -> dict[str, int]:
    counts = {"uploaded_verified": 0, "skipped_exact": 0}
    try:
        for expected in plan.files:
            outcome = upload_one(session, expected, latch)
            counts[outcome] += 1
    except RemotePartialError:
        raise
    except BaseException:
        if latch.possible_remote_mutation:
            raise RemotePartialError("upload batch is partial or uncertain") from None
        raise
    return counts


def _close_session_best_effort(
    session: Any,
    failure: tuple[type[BaseException], BaseException, Any] | tuple[None, None, None],
) -> None:
    first_error: BaseException | None = None
    clients: list[Any] = []
    for name in ("hpc", "gateway"):
        client = getattr(session, name, None)
        if client is not None and all(client is not existing for existing in clients):
            clients.append(client)
    if clients:
        for client in clients:
            try:
                client.close()
            except BaseException as exc:
                if first_error is None:
                    first_error = exc
    else:
        try:
            session.__exit__(*failure)
        except BaseException as exc:
            first_error = exc
    if first_error is not None:
        raise first_error


def _close_runtime_resources(
    session: Any | None,
    failure: tuple[type[BaseException], BaseException, Any] | tuple[None, None, None],
    *,
    transport_loaded: bool,
) -> BaseException | None:
    global _ACTIVE_RUNTIME_CONTRACT
    first_error: BaseException | None = None
    if session is not None:
        try:
            _close_session_best_effort(session, failure)
        except BaseException as exc:
            first_error = exc
    if transport_loaded:
        try:
            _release_active_transport_seal()
        except BaseException as exc:
            if first_error is None:
                first_error = exc
    _ACTIVE_RUNTIME_CONTRACT = None
    return first_error


def _self_sha256(root: Path = LOCAL_ROOT) -> str:
    path = _confined_local_path(root, "scripts/revision/upload_stage2_pems_raw_boundary_to_hpc.py")
    identity, _payload = _read_stable(path)
    return identity.sha256


def _require_secure_upload_bootstrap(expected_uploader_sha256: str) -> None:
    marker = globals().get("__stage2_secure_upload_bootstrap__")
    required = {
        "schema",
        "bootstrap_sha256",
        "uploader_sha256",
        "controller_python_sha256",
        "runtime_contract_sha256",
    }
    if not isinstance(marker, dict) or set(marker) != required:
        raise UploadError("mutating upload requires the byte-sealed bootstrap")
    if marker.get("schema") != SECURE_BOOTSTRAP_SCHEMA:
        raise UploadError("secure bootstrap schema is unexpected")
    require_sha256(marker.get("bootstrap_sha256"), "secure bootstrap identity")
    marker_uploader = require_sha256(
        marker.get("uploader_sha256"), "secure bootstrap uploader identity"
    )
    if marker_uploader != expected_uploader_sha256:
        raise UploadError("secure bootstrap uploader identity differs")
    if marker.get("controller_python_sha256") != CONTROLLER_PYTHON_SHA256:
        raise UploadError("secure bootstrap controller identity differs")
    if marker.get("runtime_contract_sha256") != RUNTIME_CONTRACT_SHA256:
        raise UploadError("secure bootstrap runtime contract identity differs")


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upload", action="store_true")
    parser.add_argument("--expected-uploader-sha256")
    parser.add_argument("--expected-materializer-sha256")
    return parser


def _emit_stdout_line(value: str) -> None:
    sys.stdout.write(value + "\n")
    sys.stdout.flush()


def run(
    argv: Sequence[str] | None = None,
    *,
    emit: Callable[[str], None] = _emit_stdout_line,
) -> int:
    global _ACTIVE_RUNTIME_CONTRACT
    args = make_parser().parse_args(argv)
    latch = MutationLatch()
    try:
        verify_execution_context()
        plan = build_local_plan()
        if not args.upload:
            try:
                emit(
                    json.dumps(
                        {
                            "event": "stage2_pems_raw_upload_local_plan",
                            "connection_opened": False,
                            "file_count": len(plan.files),
                            "materializer_sha256": plan.materializer_sha256,
                            "source_inventory_sha256": plan.source_inventory_sha256,
                            "upload_performed": False,
                        },
                        sort_keys=True,
                    )
                )
            except BaseException:
                return 3
            return 0
        expected_uploader = require_sha256(
            args.expected_uploader_sha256, "expected uploader identity"
        )
        _require_secure_upload_bootstrap(expected_uploader)
        if _self_sha256() != expected_uploader:
            raise UploadError("uploader identity differs from the caller-reviewed identity")
        if args.expected_materializer_sha256 != MATERIALIZER_SHA256:
            raise UploadError("materializer identity differs from the caller-reviewed identity")
        runtime_contract = require_formal_runtime_contract()
        _ACTIVE_RUNTIME_CONTRACT = runtime_contract
        verify_controller_environment()
        session_type = load_reviewed_session()
        transport_loaded = True
        session: Any | None = None
        try:
            session = session_type()
            entered = session.__enter__()
            if entered is not session:
                raise UploadError("reviewed Session context returned an unexpected object")
            verify_remote_runtime_contract(session, runtime_contract)
            counts = execute_upload(session, plan, latch)
        except BaseException:
            failure = sys.exc_info()
            close_error = _close_runtime_resources(
                session,
                failure,
                transport_loaded=transport_loaded,
            )
            session = None
            transport_loaded = False
            if latch.possible_remote_mutation:
                raise RemotePartialError("upload batch is partial or uncertain") from None
            if close_error is not None:
                raise UploadError("runtime resources could not be closed") from None
            raise
        close_error = _close_runtime_resources(
            session,
            (None, None, None),
            transport_loaded=transport_loaded,
        )
        session = None
        transport_loaded = False
        if close_error is not None:
            if latch.possible_remote_mutation:
                raise RemotePartialError("runtime resources could not be closed") from None
            raise UploadError("runtime resources could not be closed") from None
        completion = json.dumps(
            {
                "event": "stage2_pems_raw_upload_complete",
                "file_count": len(plan.files),
                "source_inventory_sha256": plan.source_inventory_sha256,
                "upload_performed": True,
                **counts,
            },
            sort_keys=True,
        )
        try:
            emit(completion)
        except BaseException:
            if latch.possible_remote_mutation:
                raise RemotePartialError("completion reporting failed after mutation") from None
            return 3
        return 0
    except BaseException as exc:
        normalized: BaseException = exc
        if latch.possible_remote_mutation and not isinstance(exc, RemotePartialError):
            normalized = RemotePartialError("upload batch is partial or uncertain")
        event = (
            "stage2_pems_raw_upload_unknown_or_partial"
            if isinstance(normalized, RemotePartialError)
            else "stage2_pems_raw_upload_blocked"
        )
        try:
            emit(
                json.dumps(
                    {"event": event, "error_type": type(normalized).__name__},
                    sort_keys=True,
                )
            )
        except BaseException:
            pass
        return 4 if isinstance(normalized, RemotePartialError) else 2
    finally:
        _ACTIVE_RUNTIME_CONTRACT = None


if __name__ == "__main__":
    sys.exit(run())
