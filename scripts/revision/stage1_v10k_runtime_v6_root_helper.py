"""Root-side immutable runtime preparer/auditor for Stage-1 V6.

This helper is intentionally not a general privileged command runner.  It
accepts only four canonically encoded, independently hashed documents and one
fixed action.  Formal transport must invoke this exact reviewed file directly;
credentials are never accepted in argv or environment.

The module is a local candidate.  It is not enabled by any formal dispatcher
until its hash, sudo rule, storage mount and node capabilities are reviewed.
"""

from __future__ import annotations

import argparse
import ctypes
import errno
import hashlib
import json
import os
import re
import secrets
import stat
import sys
from pathlib import Path, PurePosixPath
from types import ModuleType
from typing import Any

APPROVED_RUNTIME_PARENT = Path("/var/lib/sensing-compressibility/runtime-v6")
APPROVED_ROOT_HELPER = Path(
    "/usr/local/libexec/sensing-compressibility/stage1_v10k_runtime_v6_root_helper.py"
)
CONTRACT_FILE = APPROVED_ROOT_HELPER.with_name("stage1_v10k_runtime_v6_contract.py")
CONTRACT_SHA256 = "65c965e49ba89db0cfab79ca6b733080539f96f5ae5333b814940864c0fb202e"
INTERNAL_INDEX = ".stage1-runtime-index.json"
INTERNAL_COLLECTION = ".stage1-runtime-collection.json"
INTERNAL_REVIEW = ".stage1-external-review.json"
INTERNAL_MANIFEST = ".stage1-reviewed-manifest.json"
INTERNAL_RECEIPT = ".stage1-seal-receipt.json"
INTERNAL_NAMES = {
    INTERNAL_INDEX,
    INTERNAL_COLLECTION,
    INTERNAL_REVIEW,
    INTERNAL_MANIFEST,
    INTERNAL_RECEIPT,
}
RENAME_NOREPLACE = 1


class HelperError(RuntimeError):
    """The privileged immutable-runtime operation is not safe to continue."""


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _stable_read(path: Path, expected_sha256: str) -> bytes:
    if not path.is_absolute() or path.is_symlink():
        raise HelperError("reviewed document path is not an absolute regular path")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise HelperError("reviewed document is not regular")
        digest = hashlib.sha256()
        chunks: list[bytes] = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            chunks.append(chunk)
        after = os.fstat(descriptor)
        if (
            before.st_dev,
            before.st_ino,
            before.st_mode,
            before.st_size,
        ) != (after.st_dev, after.st_ino, after.st_mode, after.st_size):
            raise HelperError("reviewed document changed during read")
        payload = b"".join(chunks)
        if len(payload) != before.st_size or digest.hexdigest() != expected_sha256:
            raise HelperError("reviewed document fingerprint differs")
        return payload
    finally:
        os.close(descriptor)


def _load_contract() -> ModuleType:
    if len(CONTRACT_SHA256) != 64:
        raise HelperError("V6 contract fingerprint is not pinned")
    contract_path = CONTRACT_FILE.absolute()
    if CONTRACT_FILE.is_symlink():
        raise HelperError("V6 contract path is a symlink")
    payload = _stable_read(contract_path, CONTRACT_SHA256)
    module = ModuleType("stage1_v10k_runtime_v6_contract_for_root_helper")
    module.__file__ = str(CONTRACT_FILE)
    module.__package__ = ""
    exec(compile(payload, str(CONTRACT_FILE), "exec", dont_inherit=True), module.__dict__)
    return module


def _verify_bootstrap_file(
    path: Path,
    expected_sha256: str,
    *,
    expected_mode: int,
    label: str,
) -> None:
    if re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is None:
        raise HelperError(f"{label} fingerprint is not pinned")
    if not path.is_absolute() or path.is_symlink():
        raise HelperError(f"{label} path is not exact and non-symlink")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != 0
            or before.st_gid != 0
            or before.st_nlink != 1
            or stat.S_IMODE(before.st_mode) != expected_mode
        ):
            raise HelperError(f"{label} privileged metadata differs")
        _reject_posix_acl_fd(descriptor, label)
        digest = hashlib.sha256()
        while block := os.read(descriptor, 1024 * 1024):
            digest.update(block)
        after = os.fstat(descriptor)
        if (
            before.st_dev,
            before.st_ino,
            before.st_mode,
            before.st_size,
            before.st_nlink,
        ) != (
            after.st_dev,
            after.st_ino,
            after.st_mode,
            after.st_size,
            after.st_nlink,
        ) or digest.hexdigest() != expected_sha256:
            raise HelperError(f"{label} changed or its fingerprint differs")
    finally:
        os.close(descriptor)


def _verify_privileged_bootstrap(args: argparse.Namespace) -> None:
    if (
        Path(__file__).absolute() != APPROVED_ROOT_HELPER
        or Path(sys.argv[0]).absolute() != APPROVED_ROOT_HELPER
    ):
        raise HelperError("root helper was not invoked through its exact reviewed path")
    if args.expected_contract_sha256 != CONTRACT_SHA256:
        raise HelperError("root helper contract bootstrap fingerprint differs")
    _verify_root_owned_ancestry(APPROVED_ROOT_HELPER.parent)
    _verify_bootstrap_file(
        APPROVED_ROOT_HELPER,
        args.expected_root_helper_sha256,
        expected_mode=0o555,
        label="root helper",
    )
    _verify_bootstrap_file(
        CONTRACT_FILE,
        args.expected_contract_sha256,
        expected_mode=0o444,
        label="root helper contract",
    )


def _json(payload: bytes, label: str) -> Any:
    try:
        return json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HelperError(f"{label} is not JSON") from exc


def _load_documents(args: argparse.Namespace) -> tuple[ModuleType, dict[str, Any], dict[str, Any]]:
    contract = _load_contract()
    for label, digest in (
        ("runtime index", args.expected_runtime_index_sha256),
        ("collection", args.expected_collection_sha256),
        ("external review", args.expected_review_sha256),
        ("reviewed manifest", args.expected_manifest_sha256),
    ):
        try:
            contract.require_digest(digest, f"{label} SHA256")
        except contract.ContractError as exc:
            raise HelperError(str(exc)) from exc
    index_payload = _stable_read(args.runtime_index, args.expected_runtime_index_sha256)
    collection_payload = _stable_read(args.collection, args.expected_collection_sha256)
    review_payload = _stable_read(args.review, args.expected_review_sha256)
    manifest_payload = _stable_read(args.manifest, args.expected_manifest_sha256)
    try:
        index = contract.validate_runtime_index_payload(
            _json(index_payload, "runtime index"), index_payload
        )
        collection = contract.validate_collection_payload(
            _json(collection_payload, "runtime collection"),
            collection_payload,
            index=index,
            index_payload=index_payload,
        )
        review = contract.validate_review_record(
            _json(review_payload, "external review"),
            review_payload,
            collection_payload=collection_payload,
            index_payload=index_payload,
        )
        derived = contract.derive_reviewed_manifest(
            index=index,
            index_payload=index_payload,
            collection=collection,
            collection_payload=collection_payload,
            review=review,
            review_payload=review_payload,
        )
        manifest = contract.validate_reviewed_manifest(
            _json(manifest_payload, "reviewed manifest"),
            manifest_payload,
            derived=derived,
        )
    except contract.ContractError as exc:
        raise HelperError(f"reviewed runtime documents differ: {exc}") from exc
    if Path(manifest["storage_policy"]["runtime_parent"]) != APPROVED_RUNTIME_PARENT:
        raise HelperError("reviewed runtime parent is not the fixed root-owned path")
    payloads = {
        INTERNAL_INDEX: index_payload,
        INTERNAL_COLLECTION: collection_payload,
        INTERNAL_REVIEW: review_payload,
        INTERNAL_MANIFEST: manifest_payload,
    }
    return contract, {"index": index, "manifest": manifest}, payloads


def _path_components(path: PurePosixPath) -> tuple[str, ...]:
    if not path.is_absolute() or path == PurePosixPath("/"):
        raise HelperError("absolute directory path is invalid")
    if "." in path.parts or ".." in path.parts:
        raise HelperError("directory path is not canonical")
    return tuple(part for part in path.parts if part != "/")


def _open_absolute_directory_nofollow(path: str) -> int:
    descriptor = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for component in _path_components(PurePosixPath(path)):
            child = os.open(
                component,
                os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0),
                dir_fd=descriptor,
            )
            os.close(descriptor)
            descriptor = child
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def _open_parent_nofollow(root_descriptor: int, relative: str) -> tuple[int, str]:
    parts = PurePosixPath(relative).parts
    descriptor = os.dup(root_descriptor)
    try:
        for component in parts[:-1]:
            child = os.open(
                component,
                os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0),
                dir_fd=descriptor,
            )
            os.close(descriptor)
            descriptor = child
        return descriptor, parts[-1]
    except BaseException:
        os.close(descriptor)
        raise


def _ensure_parent_directories(root_descriptor: int, relative: str) -> tuple[int, str]:
    parts = PurePosixPath(relative).parts
    descriptor = os.dup(root_descriptor)
    try:
        for component in parts[:-1]:
            try:
                os.mkdir(component, 0o700, dir_fd=descriptor)
            except FileExistsError:
                pass
            child = os.open(
                component,
                os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0),
                dir_fd=descriptor,
            )
            observed = os.fstat(child)
            if observed.st_uid != 0 or observed.st_gid != 0 or not stat.S_ISDIR(observed.st_mode):
                os.close(child)
                raise HelperError("destination parent directory ownership differs")
            _reject_posix_acl_fd(child, "destination parent directory")
            os.close(descriptor)
            descriptor = child
        return descriptor, parts[-1]
    except BaseException:
        os.close(descriptor)
        raise


def _copy_regular_entry(
    source_root: int,
    destination_root: int,
    entry: dict[str, Any],
) -> None:
    source_parent, source_name = _open_parent_nofollow(source_root, entry["source_relpath"])
    destination_parent, destination_name = _ensure_parent_directories(
        destination_root, entry["runtime_relpath"]
    )
    source = destination = None
    try:
        source = os.open(
            source_name,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0),
            dir_fd=source_parent,
        )
        before = os.fstat(source)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise HelperError("source file is not a single-link regular file")
        if before.st_size != entry["bytes"]:
            raise HelperError("source file size differs from the reviewed index")
        destination = os.open(
            destination_name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
            0o500 if entry["executable"] else 0o400,
            dir_fd=destination_parent,
        )
        digest = hashlib.sha256()
        copied = 0
        while True:
            block = os.read(source, 1024 * 1024)
            if not block:
                break
            digest.update(block)
            copied += len(block)
            view = memoryview(block)
            while view:
                written = os.write(destination, view)
                if written <= 0:
                    raise HelperError("destination write did not progress")
                view = view[written:]
        after = os.fstat(source)
        if (
            before.st_dev,
            before.st_ino,
            before.st_mode,
            before.st_size,
            before.st_nlink,
        ) != (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_nlink):
            raise HelperError("source file changed during stable copy")
        if copied != entry["bytes"] or digest.hexdigest() != entry["sha256"]:
            raise HelperError("source file fingerprint differs from the reviewed index")
        os.fsync(destination)
        os.fchown(destination, 0, 0)
        os.fchmod(destination, 0o555 if entry["executable"] else 0o444)
        final = os.fstat(destination)
        if final.st_uid != 0 or final.st_gid != 0 or final.st_nlink != 1:
            raise HelperError("destination file seal differs")
        _reject_posix_acl_fd(destination, "destination file")
        os.fsync(destination)
    finally:
        if destination is not None:
            os.close(destination)
        if source is not None:
            os.close(source)
        os.close(destination_parent)
        os.close(source_parent)


def _copy_symlink_entry(
    source_root: int,
    destination_root: int,
    entry: dict[str, Any],
) -> None:
    source_parent, source_name = _open_parent_nofollow(source_root, entry["source_relpath"])
    destination_parent, destination_name = _ensure_parent_directories(
        destination_root, entry["runtime_relpath"]
    )
    try:
        observed = os.stat(source_name, dir_fd=source_parent, follow_symlinks=False)
        if not stat.S_ISLNK(observed.st_mode):
            raise HelperError("reviewed symlink source is not a symlink")
        target = os.readlink(source_name, dir_fd=source_parent)
        if target != entry["target"]:
            raise HelperError("reviewed symlink target differs")
        os.symlink(target, destination_name, dir_fd=destination_parent)
        os.chown(destination_name, 0, 0, dir_fd=destination_parent, follow_symlinks=False)
        final = os.stat(destination_name, dir_fd=destination_parent, follow_symlinks=False)
        if final.st_uid != 0 or final.st_gid != 0 or final.st_nlink != 1:
            raise HelperError("destination symlink seal differs")
        _reject_posix_acl_path(
            Path(f"/proc/self/fd/{destination_parent}") / destination_name,
            "destination symlink",
            follow_symlinks=False,
        )
    finally:
        os.close(destination_parent)
        os.close(source_parent)


def _write_internal(root_descriptor: int, name: str, payload: bytes) -> None:
    descriptor = os.open(
        name,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o400,
        dir_fd=root_descriptor,
    )
    try:
        view = memoryview(payload)
        while view:
            written = os.write(descriptor, view)
            if written <= 0:
                raise HelperError("internal document write did not progress")
            view = view[written:]
        os.fsync(descriptor)
        os.fchown(descriptor, 0, 0)
        os.fchmod(descriptor, 0o444)
        _reject_posix_acl_fd(descriptor, "internal runtime document")
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _seal_directories(staging: Path) -> None:
    directories: list[Path] = []
    for directory, names, _files in os.walk(staging, topdown=True, followlinks=False):
        base = Path(directory)
        directories.append(base)
        for name in names:
            path = base / name
            if path.is_symlink():
                raise HelperError("destination contains a directory symlink")
    for directory in sorted(directories, key=lambda item: len(item.parts), reverse=True):
        observed = os.lstat(directory)
        if not stat.S_ISDIR(observed.st_mode):
            raise HelperError("destination directory identity differs")
        os.chown(directory, 0, 0, follow_symlinks=False)
        os.chmod(directory, 0o555, follow_symlinks=False)
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
        try:
            _reject_posix_acl_fd(descriptor, "sealed runtime directory")
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def _rename_noreplace(source: Path, destination: Path) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    function = getattr(libc, "renameat2", None)
    if function is None:
        raise HelperError("renameat2(RENAME_NOREPLACE) is unavailable")
    function.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    ]
    function.restype = ctypes.c_int
    result = function(
        -100,
        os.fsencode(source),
        -100,
        os.fsencode(destination),
        RENAME_NOREPLACE,
    )
    if result != 0:
        code = ctypes.get_errno()
        if code == errno.EEXIST:
            raise HelperError("content-addressed runtime destination already exists")
        raise HelperError(f"renameat2(RENAME_NOREPLACE) failed with errno {code}")


def _mount_record(path: Path) -> dict[str, Any]:
    try:
        lines = Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise HelperError("cannot read the kernel mount table") from exc
    resolved = str(path.resolve(strict=True))
    candidates: list[tuple[int, str, str]] = []
    for line in lines:
        left, separator, right = line.partition(" - ")
        if not separator:
            continue
        fields = left.split()
        trailing = right.split()
        if len(fields) < 6 or len(trailing) < 3:
            continue
        mountpoint = fields[4].replace("\\040", " ")
        if resolved == mountpoint or resolved.startswith(mountpoint.rstrip("/") + "/"):
            candidates.append((len(mountpoint), fields[0], trailing[0]))
    if not candidates:
        raise HelperError("runtime parent mount is not identifiable")
    _length, mount_id, filesystem = max(candidates)
    return {"mount_id": mount_id, "filesystem": filesystem}


def _reject_posix_acl_fd(descriptor: int, label: str) -> None:
    try:
        attributes = set(os.listxattr(descriptor))
    except (AttributeError, OSError) as exc:
        raise HelperError(f"cannot prove that {label} has no POSIX ACL") from exc
    if {"system.posix_acl_access", "system.posix_acl_default"} & attributes:
        raise HelperError(f"{label} has an extended POSIX ACL")


def _reject_posix_acl_path(path: Path, label: str, *, follow_symlinks: bool) -> None:
    try:
        attributes = set(os.listxattr(path, follow_symlinks=follow_symlinks))
    except (AttributeError, OSError) as exc:
        raise HelperError(f"cannot prove that {label} has no POSIX ACL") from exc
    if {"system.posix_acl_access", "system.posix_acl_default"} & attributes:
        raise HelperError(f"{label} has an extended POSIX ACL")


def _verify_root_owned_ancestry(path: Path) -> None:
    if not path.is_absolute():
        raise HelperError("runtime path is not absolute")
    descriptor = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    current = PurePosixPath("/")
    try:
        for component in ("", *_path_components(PurePosixPath(path))):
            if component:
                child = os.open(
                    component,
                    os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0),
                    dir_fd=descriptor,
                )
                os.close(descriptor)
                descriptor = child
                current /= component
            status = os.fstat(descriptor)
            if (
                not stat.S_ISDIR(status.st_mode)
                or status.st_uid != 0
                or status.st_gid != 0
                or status.st_mode & 0o022
            ):
                raise HelperError(
                    f"runtime path ancestor is not root-owned and immutable: {current}"
                )
            _reject_posix_acl_fd(descriptor, f"runtime path ancestor {current}")
    finally:
        os.close(descriptor)


def _audit_file(path: Path, entry: dict[str, Any]) -> None:
    observed = os.lstat(path)
    if entry["kind"] == "symlink":
        if not stat.S_ISLNK(observed.st_mode) or os.readlink(path) != entry["target"]:
            raise HelperError("published runtime symlink differs")
        if observed.st_uid != 0 or observed.st_gid != 0 or observed.st_nlink != 1:
            raise HelperError("published runtime symlink ownership differs")
        _reject_posix_acl_path(path, "published runtime symlink", follow_symlinks=False)
        return
    expected_mode = 0o555 if entry["executable"] else 0o444
    if (
        not stat.S_ISREG(observed.st_mode)
        or observed.st_uid != 0
        or observed.st_gid != 0
        or stat.S_IMODE(observed.st_mode) != expected_mode
        or observed.st_nlink != 1
        or observed.st_size != entry["bytes"]
    ):
        raise HelperError("published runtime file metadata differs")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        _reject_posix_acl_fd(descriptor, "published runtime file")
        digest = hashlib.sha256()
        while block := os.read(descriptor, 1024 * 1024):
            digest.update(block)
        if digest.hexdigest() != entry["sha256"]:
            raise HelperError("published runtime file fingerprint differs")
    finally:
        os.close(descriptor)


def audit_runtime(
    contract: ModuleType,
    documents: dict[str, Any],
    payloads: dict[str, bytes],
    manifest_sha256: str,
) -> dict[str, Any]:
    index = documents["index"]
    manifest = documents["manifest"]
    root = APPROVED_RUNTIME_PARENT / manifest_sha256
    _verify_root_owned_ancestry(root)
    mount = _mount_record(root)
    if mount["filesystem"] not in manifest["storage_policy"]["allowed_filesystems"]:
        raise HelperError("published runtime filesystem is not reviewed")
    expected_paths = {entry["runtime_relpath"] for entry in index["entries"]}
    expected_paths.update(INTERNAL_NAMES)
    observed_paths: set[str] = set()
    for directory, directories, files in os.walk(root, topdown=True, followlinks=False):
        base = Path(directory)
        relative_base = base.relative_to(root)
        status = os.lstat(base)
        if status.st_uid != 0 or status.st_gid != 0 or stat.S_IMODE(status.st_mode) != 0o555:
            raise HelperError("published runtime directory seal differs")
        for name in [*directories, *files]:
            path = base / name
            relative = (relative_base / name).as_posix()
            if relative == ".":
                continue
            if path.is_dir() and not path.is_symlink():
                continue
            observed_paths.add(relative)
    if observed_paths != expected_paths:
        raise HelperError("published runtime tree contains missing or extra entries")
    for entry in index["entries"]:
        _audit_file(root / entry["runtime_relpath"], entry)
    for name, payload in payloads.items():
        _audit_file(
            root / name,
            {
                "kind": "file",
                "executable": False,
                "bytes": len(payload),
                "sha256": _sha256(payload),
            },
        )
    receipt_payload = (root / INTERNAL_RECEIPT).read_bytes()
    try:
        receipt = json.loads(receipt_payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HelperError("published runtime receipt is invalid") from exc
    expected_receipt = {
        "schema": "stage1_root_owned_runtime_seal_v6",
        "runtime_root": str(root),
        "reviewed_manifest_sha256": manifest_sha256,
        "runtime_index_sha256": manifest["runtime_index_sha256"],
        "entry_count": len(index["entries"]),
        "owner_uid": 0,
        "owner_gid": 0,
        "file_mode": "0444-or-0555",
        "directory_mode": "0555",
        "rename_policy": "RENAME_NOREPLACE",
    }
    if receipt != expected_receipt or contract.canonical_document(receipt) != receipt_payload:
        raise HelperError("published runtime receipt differs")
    return {
        "schema": "stage1_root_owned_runtime_audit_v6",
        "runtime_root": str(root),
        "reviewed_manifest_sha256": manifest_sha256,
        "runtime_index_sha256": manifest["runtime_index_sha256"],
        "entry_count": len(index["entries"]),
        "mount_id": mount["mount_id"],
        "filesystem": mount["filesystem"],
        "read_only_audit": True,
    }


def _isolate_failed_staging(staging: Path, manifest_sha256: str) -> None:
    """Make an unpublished partial tree inaccessible without deleting evidence."""

    expected_prefix = f".staging-{manifest_sha256}-"
    if staging.parent != APPROVED_RUNTIME_PARENT or not staging.name.startswith(expected_prefix):
        raise HelperError("failed staging path is outside the exact isolation boundary")
    try:
        descriptor = os.open(
            staging,
            os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0),
        )
    except FileNotFoundError:
        return
    try:
        observed = os.fstat(descriptor)
        if not stat.S_ISDIR(observed.st_mode) or observed.st_uid != 0 or observed.st_gid != 0:
            raise HelperError("failed staging directory identity differs")
        os.fchown(descriptor, 0, 0)
        os.fchmod(descriptor, 0o000)
        _reject_posix_acl_fd(descriptor, "failed staging directory")
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    parent_descriptor = os.open(
        APPROVED_RUNTIME_PARENT,
        os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0),
    )
    try:
        os.fsync(parent_descriptor)
    finally:
        os.close(parent_descriptor)


def prepare_runtime(
    contract: ModuleType,
    documents: dict[str, Any],
    payloads: dict[str, bytes],
    manifest_sha256: str,
) -> dict[str, Any]:
    if os.name != "posix" or os.geteuid() != 0:
        raise HelperError("runtime preparation requires the reviewed root helper on Linux")
    _verify_root_owned_ancestry(APPROVED_RUNTIME_PARENT)
    mount = _mount_record(APPROVED_RUNTIME_PARENT)
    allowed = documents["manifest"]["storage_policy"]["allowed_filesystems"]
    if mount["filesystem"] not in allowed:
        raise HelperError("runtime parent is not on a reviewed node-local filesystem")
    destination = APPROVED_RUNTIME_PARENT / manifest_sha256
    if destination.exists() or destination.is_symlink():
        raise HelperError("content-addressed runtime destination already exists")
    staging = APPROVED_RUNTIME_PARENT / (
        f".staging-{manifest_sha256}-{os.getpid()}-{secrets.token_hex(8)}"
    )
    staging_created = False
    published = False
    try:
        os.mkdir(staging, 0o700)
        staging_created = True
        os.chown(staging, 0, 0)
        staging_descriptor = os.open(
            staging,
            os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0),
        )
        source_descriptors: dict[str, int] = {}
        try:
            staging_status = os.fstat(staging_descriptor)
            if (
                staging_status.st_uid != 0
                or staging_status.st_gid != 0
                or stat.S_IMODE(staging_status.st_mode) != 0o700
            ):
                raise HelperError("new staging directory metadata differs")
            _reject_posix_acl_fd(staging_descriptor, "new staging directory")
            for root in documents["index"]["source_roots"]:
                descriptor = _open_absolute_directory_nofollow(root["path"])
                observed_path = os.path.realpath(f"/proc/self/fd/{descriptor}")
                if observed_path != root["realpath"]:
                    os.close(descriptor)
                    raise HelperError("source root descriptor identity differs")
                source_descriptors[root["id"]] = descriptor
            for entry in documents["index"]["entries"]:
                if entry["kind"] == "file":
                    _copy_regular_entry(
                        source_descriptors[entry["source_root"]], staging_descriptor, entry
                    )
                else:
                    _copy_symlink_entry(
                        source_descriptors[entry["source_root"]], staging_descriptor, entry
                    )
            for name, payload in payloads.items():
                _write_internal(staging_descriptor, name, payload)
            receipt = {
                "schema": "stage1_root_owned_runtime_seal_v6",
                "runtime_root": str(destination),
                "reviewed_manifest_sha256": manifest_sha256,
                "runtime_index_sha256": documents["manifest"]["runtime_index_sha256"],
                "entry_count": len(documents["index"]["entries"]),
                "owner_uid": 0,
                "owner_gid": 0,
                "file_mode": "0444-or-0555",
                "directory_mode": "0555",
                "rename_policy": "RENAME_NOREPLACE",
            }
            _write_internal(
                staging_descriptor,
                INTERNAL_RECEIPT,
                contract.canonical_document(receipt),
            )
            os.fsync(staging_descriptor)
        finally:
            for descriptor in source_descriptors.values():
                os.close(descriptor)
            os.close(staging_descriptor)
        _seal_directories(staging)
        _rename_noreplace(staging, destination)
        published = True
        parent_descriptor = os.open(
            APPROVED_RUNTIME_PARENT,
            os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0),
        )
        try:
            os.fsync(parent_descriptor)
        finally:
            os.close(parent_descriptor)
        return audit_runtime(contract, documents, payloads, manifest_sha256)
    except BaseException:
        if staging_created and not published:
            try:
                _isolate_failed_staging(staging, manifest_sha256)
            except BaseException as isolation_error:
                raise HelperError(
                    "runtime preparation failed and staging isolation could not be proven"
                ) from isolation_error
        raise


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--action", choices=("prepare", "audit", "probe-namespace"), required=True)
    parser.add_argument("--expected-root-helper-sha256", required=True)
    parser.add_argument("--expected-contract-sha256", required=True)
    parser.add_argument("--runtime-index", type=Path, required=True)
    parser.add_argument("--expected-runtime-index-sha256", required=True)
    parser.add_argument("--collection", type=Path, required=True)
    parser.add_argument("--expected-collection-sha256", required=True)
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--expected-review-sha256", required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--expected-manifest-sha256", required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        _verify_privileged_bootstrap(args)
        contract, documents, payloads = _load_documents(args)
        if args.action == "probe-namespace":
            result = {
                "schema": "stage1_private_mount_namespace_capability_candidate_v6",
                "supported_by_candidate": False,
                "reason": "requires_separate_live_capability_review",
                "remote_mutation_performed": False,
            }
        elif args.action == "prepare":
            result = prepare_runtime(contract, documents, payloads, args.expected_manifest_sha256)
        else:
            result = audit_runtime(contract, documents, payloads, args.expected_manifest_sha256)
        print(json.dumps(result, sort_keys=True, separators=(",", ":")), flush=True)
        return 0
    except (HelperError, OSError, ValueError) as exc:
        print(
            json.dumps(
                {
                    "schema": "stage1_runtime_root_helper_blocked_v6",
                    "error": str(exc),
                    "science_started": False,
                },
                sort_keys=True,
                separators=(",", ":"),
            ),
            flush=True,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
