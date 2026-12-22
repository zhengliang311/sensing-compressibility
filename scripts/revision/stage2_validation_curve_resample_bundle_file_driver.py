"""File-bound driver candidate for the Stage 2 validation resample package.

The reviewed producer is intentionally an in-memory scientific contract.  This
module supplies the missing file boundary without weakening that contract:

* every input is a repository-relative regular file read through one descriptor
  and bound by open/fstat/read/fstat/path-stat evidence plus an independently
  supplied SHA-256;
* prediction artifacts use one canonical JSON metadata file and one constrained
  NPZ containing exactly the four observation-indexed arrays expected by the
  producer;
* the external receipt manifest and verifier implementation are separate,
  independently pinned inputs;
* the complete package is recomputed and verified before a single canonical JSON
  file is installed by a same-directory hard link with no-overwrite semantics;
  the installed pathname is then opened without following links and rechecked
  against the verified staging inode, size, digest, and anchored directory chain.

The POSIX publication boundary assumes that the runtime root and every publication
directory are controlled by the current uid and are not writable by group or world.
It detects pathname replacement by other users, but it is not a security boundary
against code running as the same uid or against an administrator.  Windows has no
equivalent descriptor-relative implementation here and remains production-disabled.

Production execution remains deliberately disabled.  The private reviewed-core
entry point exists for adversarial unit tests and for a later, separately pinned
HPC runtime/configuration wrapper.  The command-line default performs no reads,
writes, scientific computation, process launch, or network access.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import secrets
import stat
import struct
import types
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, NoReturn

import numpy as np

FILE_CONTRACT_SCHEMA = "stage2_validation_curve_resample_file_contract_v1"
FILE_DRIVER_RESULT_SCHEMA = "stage2_validation_curve_resample_file_driver_result_v1"
VERIFIER_ABI = "stage2_validation_artifact_verifier_file_abi_v1"
VERIFIER_IDENTITY_DOMAIN = "stage2_validation_artifact_verifier_implementation_v1"
MEMORY_ESTIMATOR = "stage2_validation_resample_preallocation_peak_upper_bound_v2"
BATCH_IDENTITY_POLICY = (
    "coordinate_io_batches_after_full_preflight;replicates_monolithic_for_identity"
)
PUBLICATION_FORMAT = "canonical_json_utf8_no_trailing_newline"
PUBLICATION_THREAT_MODEL = (
    "owner_controlled_posix_directory_chain;same_uid_and_administrator_non_adversarial"
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PRODUCER_RELATIVE_PATH = PurePosixPath(
    "scripts/revision/stage2_validation_curve_resample_bundle.py"
)
SELECTOR_RELATIVE_PATH = PurePosixPath(
    "scripts/revision/stage2_service_constrained_minimum_deployment.py"
)
TRANSFORMER_CONTRACT_RELATIVE_PATH = PurePosixPath(
    "scripts/revision/stage2_transformer_validation_contract.py"
)
PRODUCER_SOURCE_SHA256 = "f6750d102d2f00c10b0ef674ba71e05d0c4b999ae5a4c37aeba006bfffc302bc"
SELECTOR_SOURCE_SHA256 = "20bb3e61bf56ff7cc00c397578c61aeecc3f1c0b9826768591347f838cbd34a8"
TRANSFORMER_CONTRACT_SOURCE_SHA256 = (
    "a5ee7b23cc8cc6d3246395dab48afcc8047c64d5a7647faf71268584765fc98e"
)

MAX_CONTRACT_BYTES = 16 * 2**20
MAX_PLAN_BYTES = 64 * 2**20
MAX_RECEIPT_MANIFEST_BYTES = 64 * 2**20
MAX_METADATA_BYTES = 16 * 2**20
MAX_VERIFIER_SOURCE_BYTES = 4 * 2**20
MAX_NPZ_FILE_BYTES = 16 * 2**30
MAX_NPZ_MEMBER_BYTES = 8 * 2**30
MAX_NPZ_TOTAL_UNCOMPRESSED_BYTES = 16 * 2**30
MAX_PACKAGE_BYTES = 8 * 2**30
MAX_ESTIMATED_WORKING_SET_BYTES = 48 * 2**30
MAX_COORDINATE_LOAD_BATCH_SIZE = 64
MAX_ZIP_CENTRAL_DIRECTORY_BYTES = 2**20
MAX_NPY_HEADER_BYTES = 64 * 2**10
STREAM_CHUNK_BYTES = 8 * 2**20
JSON_PARSE_MEMORY_MULTIPLIER = 8
JSON_SERIALIZATION_MEMORY_MULTIPLIER = 3
NPZ_COMPRESSION_METHODS = frozenset({zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED})
EXPECTED_NPZ_MEMBERS = (
    "observation_mask.npy",
    "prediction_original.npy",
    "training_reference_mean_original.npy",
    "true_original.npy",
)
EXPECTED_ARRAY_KEYS = tuple(name.removesuffix(".npy") for name in EXPECTED_NPZ_MEMBERS)
_SHA256_CHARS = frozenset("0123456789abcdef")


class FileDriverError(RuntimeError):
    """The file driver contract or filesystem evidence is unsafe."""


def _reject_constant(value: str) -> NoReturn:
    raise FileDriverError(f"non-finite JSON token is forbidden: {value}")


def _reject_duplicate_key(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise FileDriverError(f"duplicate JSON key is forbidden: {key}")
        result[key] = value
    return result


def _plain_json(value: object, *, path: str = "$") -> None:
    if value is None or type(value) in {bool, int, str}:
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise FileDriverError(f"non-finite JSON number at {path}")
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _plain_json(item, path=f"{path}[{index}]")
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise FileDriverError(f"non-string JSON key at {path}")
            _plain_json(item, path=f"{path}.{key}")
        return
    raise FileDriverError(f"non-canonical JSON type at {path}")


def canonical_json_bytes(value: Mapping[str, Any]) -> bytes:
    if type(value) is not dict:
        raise FileDriverError("canonical JSON root must be a plain object")
    _plain_json(value)
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def canonical_sha256(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def _bounded_canonical_json_bytes(value: Mapping[str, Any], *, maximum_bytes: int) -> bytes:
    if type(value) is not dict:
        raise FileDriverError("canonical JSON root must be a plain object")
    if type(maximum_bytes) is not int or maximum_bytes <= 0 or maximum_bytes > MAX_PACKAGE_BYTES:
        raise FileDriverError("canonical JSON byte reservation is invalid")
    _plain_json(value)
    encoder = json.JSONEncoder(
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    output = bytearray()
    for text in encoder.iterencode(value):
        remaining = maximum_bytes - len(output)
        encoded_size = sum(
            1
            if ord(character) <= 0x7F
            else 2
            if ord(character) <= 0x7FF
            else 3
            if ord(character) <= 0xFFFF
            else 4
            for character in text
        )
        if encoded_size > remaining:
            raise FileDriverError("canonical package exceeds its precommitted byte reservation")
        encoded = text.encode("utf-8")
        if len(encoded) != encoded_size:
            raise FileDriverError("canonical package exceeds its precommitted byte reservation")
        output.extend(encoded)
    return bytes(output)


def load_canonical_json_bytes(raw: bytes, *, label: str) -> dict[str, Any]:
    if JSON_PARSE_MEMORY_MULTIPLIER * len(raw) > MAX_ESTIMATED_WORKING_SET_BYTES:
        raise FileDriverError(f"{label} exceeds the fixed JSON parse memory budget")
    try:
        text = raw.decode("utf-8", errors="strict")
        value = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_key,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FileDriverError(f"{label} is not strict UTF-8 JSON") from exc
    if type(value) is not dict:
        raise FileDriverError(f"{label} must be a plain JSON object")
    _plain_json(value)
    if raw != canonical_json_bytes(value):
        raise FileDriverError(f"{label} is not canonical JSON")
    return value


def _sha256(value: object, *, label: str) -> str:
    if (
        type(value) is not str
        or len(value) != 64
        or any(character not in _SHA256_CHARS for character in value)
    ):
        raise FileDriverError(f"{label} must be a lower-case SHA-256")
    return value


def _positive_int(value: object, *, label: str) -> int:
    if type(value) is not int or value <= 0:
        raise FileDriverError(f"{label} must be a positive exact integer")
    return value


def _nonnegative_int(value: object, *, label: str) -> int:
    if type(value) is not int or value < 0:
        raise FileDriverError(f"{label} must be a non-negative exact integer")
    return value


def _exact_dict(value: object, keys: set[str], *, label: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        raise FileDriverError(f"{label} differs from the frozen schema")
    return value


def _is_reparse(status: os.stat_result) -> bool:
    return bool(int(getattr(status, "st_file_attributes", 0) or 0) & 0x400)


def _stat_signature(status: os.stat_result) -> tuple[int, ...]:
    mtime_ns = getattr(status, "st_mtime_ns", None)
    ctime_ns = getattr(status, "st_ctime_ns", None)
    return (
        int(status.st_dev),
        int(status.st_ino),
        int(status.st_mode),
        int(status.st_nlink),
        int(status.st_uid),
        int(status.st_gid),
        int(status.st_size),
        int(status.st_mtime * 1_000_000_000 if mtime_ns is None else mtime_ns),
        int(status.st_ctime * 1_000_000_000 if ctime_ns is None else ctime_ns),
    )


def _path_descriptor_binding(left: os.stat_result, right: os.stat_result) -> tuple[int, ...]:
    """Return only fields whose semantics match across path-stat and fstat APIs."""

    return (
        int(left.st_dev) - int(right.st_dev),
        int(left.st_ino) - int(right.st_ino),
        stat.S_IFMT(left.st_mode) - stat.S_IFMT(right.st_mode),
        int(left.st_size) - int(right.st_size),
    )


def _directory_signature(status: os.stat_result) -> tuple[int, ...]:
    mtime_ns = getattr(status, "st_mtime_ns", None)
    ctime_ns = getattr(status, "st_ctime_ns", None)
    return (
        int(status.st_dev),
        int(status.st_ino),
        int(status.st_mode),
        int(status.st_nlink),
        int(status.st_uid),
        int(status.st_gid),
        int(status.st_mtime * 1_000_000_000 if mtime_ns is None else mtime_ns),
        int(status.st_ctime * 1_000_000_000 if ctime_ns is None else ctime_ns),
    )


def _same_file_identity(left: os.stat_result, right: os.stat_result) -> bool:
    return _path_descriptor_binding(left, right) == (0, 0, 0, 0)


def _same_inode(left: os.stat_result, right: os.stat_result) -> bool:
    return (
        int(left.st_dev),
        int(left.st_ino),
        stat.S_IFMT(left.st_mode),
    ) == (
        int(right.st_dev),
        int(right.st_ino),
        stat.S_IFMT(right.st_mode),
    )


def _validated_root(root: Path) -> Path:
    candidate = Path(root)
    if not candidate.is_absolute():
        raise FileDriverError("runtime root must be an absolute path")
    status = candidate.lstat()
    if stat.S_ISLNK(status.st_mode) or _is_reparse(status) or not stat.S_ISDIR(status.st_mode):
        raise FileDriverError("runtime root must be a real directory, not a link or reparse point")
    return candidate


def _relative_parts(value: object, *, label: str, suffix: str | None = None) -> tuple[str, ...]:
    if type(value) is not str or not value or value != value.strip() or "\x00" in value:
        raise FileDriverError(f"{label} must be a non-empty canonical relative path")
    if "\\" in value or ":" in value:
        raise FileDriverError(f"{label} must use relative POSIX path syntax")
    pure = PurePosixPath(value)
    parts = pure.parts
    if pure.is_absolute() or not parts or any(part in {"", ".", ".."} for part in parts):
        raise FileDriverError(f"{label} escapes or aliases the runtime root")
    if str(pure) != value:
        raise FileDriverError(f"{label} is not a canonical relative POSIX path")
    if suffix is not None and pure.suffix != suffix:
        raise FileDriverError(f"{label} must end in {suffix}")
    return parts


def _path_under_root(root: Path, value: object, *, label: str, suffix: str | None = None) -> Path:
    return root.joinpath(*_relative_parts(value, label=label, suffix=suffix))


def _directory_chain_status(root: Path, target_parent: Path) -> list[tuple[Path, tuple[int, ...]]]:
    try:
        relative = target_parent.relative_to(root)
    except ValueError as exc:
        raise FileDriverError("path parent escapes the runtime root") from exc
    chain = [root]
    current = root
    for part in relative.parts:
        current = current / part
        chain.append(current)
    evidence: list[tuple[Path, tuple[int, ...]]] = []
    for directory in chain:
        status = directory.lstat()
        if stat.S_ISLNK(status.st_mode) or _is_reparse(status):
            raise FileDriverError(f"directory path contains a link or reparse point: {directory}")
        if not stat.S_ISDIR(status.st_mode):
            raise FileDriverError(f"path component is not a directory: {directory}")
        evidence.append((directory, _directory_signature(status)))
    return evidence


def _verify_directory_chain(evidence: Sequence[tuple[Path, tuple[int, ...]]]) -> None:
    for directory, expected in evidence:
        observed = directory.lstat()
        if (
            stat.S_ISLNK(observed.st_mode)
            or _is_reparse(observed)
            or not stat.S_ISDIR(observed.st_mode)
            or _directory_signature(observed) != expected
        ):
            raise FileDriverError(f"directory path changed during stable read: {directory}")


def _stable_read(
    root: Path,
    relative_path: object,
    *,
    expected_sha256: object,
    maximum_bytes: int,
    label: str,
    expected_size: int | None = None,
) -> bytes:
    """Read one fixed regular file and bind descriptor and pathname evidence."""

    root = _validated_root(root)
    expected = _sha256(expected_sha256, label=f"expected {label} file identity")
    path = _path_under_root(root, relative_path, label=f"{label} path")
    chain = _directory_chain_status(root, path.parent)
    before_path = os.stat(path, follow_symlinks=False)
    if stat.S_ISLNK(before_path.st_mode) or _is_reparse(before_path):
        raise FileDriverError(f"{label} must not be a link or reparse point")
    if not stat.S_ISREG(before_path.st_mode):
        raise FileDriverError(f"{label} must be a regular file")
    if before_path.st_size > maximum_bytes:
        raise FileDriverError(f"{label} exceeds its fixed byte limit")
    if expected_size is not None and before_path.st_size != expected_size:
        raise FileDriverError(f"{label} size changed after preflight")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags)
    try:
        before_fd = os.fstat(descriptor)
        if not stat.S_ISREG(before_fd.st_mode) or not _same_file_identity(before_path, before_fd):
            raise FileDriverError(f"{label} pathname and opened descriptor differ")
        raw = _descriptor_snapshot(descriptor, size=int(before_fd.st_size), label=label)
        after_fd = os.fstat(descriptor)
        if _stat_signature(after_fd) != _stat_signature(before_fd):
            raise FileDriverError(f"{label} changed during descriptor read")
    finally:
        os.close(descriptor)
    after_path = os.stat(path, follow_symlinks=False)
    if _stat_signature(after_path) != _stat_signature(before_path):
        raise FileDriverError(f"{label} pathname changed during stable read")
    _verify_directory_chain(chain)
    if hashlib.sha256(raw).hexdigest() != expected:
        raise FileDriverError(f"{label} differs from its independent file identity")
    return raw


def _descriptor_snapshot(descriptor: int, *, size: int, label: str) -> bytes:
    """Read a size-bounded descriptor into one immutable snapshot without chunk joins."""

    if type(size) is not int or size < 0 or 2 * size > MAX_ESTIMATED_WORKING_SET_BYTES:
        raise FileDriverError(f"{label} exceeds the fixed snapshot memory budget")
    try:
        staging = bytearray(size)
    except (MemoryError, OverflowError) as exc:
        raise FileDriverError(f"{label} snapshot allocation failed") from exc
    view = memoryview(staging)
    os.lseek(descriptor, 0, os.SEEK_SET)
    offset = 0
    try:
        duplicate = os.dup(descriptor)
        try:
            stream = os.fdopen(duplicate, "rb", buffering=0)
        except BaseException:
            os.close(duplicate)
            raise
        with stream:
            while offset < size:
                count = stream.readinto(view[offset:])
                if count is None or count <= 0:
                    raise FileDriverError(f"short snapshot read from {label}")
                offset += count
            if stream.read(1):
                raise FileDriverError(f"{label} grew during snapshot read")
        try:
            frozen = bytes(staging)
        except (MemoryError, OverflowError) as exc:
            raise FileDriverError(f"{label} immutable snapshot allocation failed") from exc
    finally:
        view.release()
        os.lseek(descriptor, 0, os.SEEK_SET)
    return frozen


def _descriptor_sha256(descriptor: int, *, size: int, label: str) -> str:
    os.lseek(descriptor, 0, os.SEEK_SET)
    digest = hashlib.sha256()
    remaining = size
    while remaining:
        chunk = os.read(descriptor, min(STREAM_CHUNK_BYTES, remaining))
        if not chunk:
            raise FileDriverError(f"short streaming read from {label}")
        digest.update(chunk)
        remaining -= len(chunk)
    if os.read(descriptor, 1):
        raise FileDriverError(f"{label} grew during streaming read")
    os.lseek(descriptor, 0, os.SEEK_SET)
    return digest.hexdigest()


def _open_verified_descriptor(
    root: Path,
    relative_path: object,
    *,
    expected_sha256: object,
    maximum_bytes: int,
    label: str,
    expected_size: int | None = None,
) -> tuple[
    int,
    Path,
    os.stat_result,
    os.stat_result,
    list[tuple[Path, tuple[int, ...]]],
]:
    root = _validated_root(root)
    expected = _sha256(expected_sha256, label=f"expected {label} file identity")
    path = _path_under_root(root, relative_path, label=f"{label} path")
    chain = _directory_chain_status(root, path.parent)
    before_path = os.stat(path, follow_symlinks=False)
    if stat.S_ISLNK(before_path.st_mode) or _is_reparse(before_path):
        raise FileDriverError(f"{label} must not be a link or reparse point")
    if not stat.S_ISREG(before_path.st_mode):
        raise FileDriverError(f"{label} must be a regular file")
    if before_path.st_size > maximum_bytes:
        raise FileDriverError(f"{label} exceeds its fixed byte limit")
    if expected_size is not None and before_path.st_size != expected_size:
        raise FileDriverError(f"{label} size changed after preflight")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags)
    try:
        before_fd = os.fstat(descriptor)
        if not stat.S_ISREG(before_fd.st_mode) or not _same_file_identity(before_path, before_fd):
            raise FileDriverError(f"{label} pathname and opened descriptor differ")
        observed_sha = _descriptor_sha256(descriptor, size=int(before_fd.st_size), label=label)
        after_fd = os.fstat(descriptor)
        after_path = os.stat(path, follow_symlinks=False)
        if _stat_signature(after_fd) != _stat_signature(before_fd) or _stat_signature(
            after_path
        ) != _stat_signature(before_path):
            raise FileDriverError(f"{label} changed during streaming identity read")
        _verify_directory_chain(chain)
        if observed_sha != expected:
            raise FileDriverError(f"{label} differs from its independent file identity")
        return descriptor, path, before_fd, before_path, chain
    except BaseException:
        os.close(descriptor)
        raise


def _reviewed_dependency_contract() -> dict[str, str]:
    return {
        "producer_source_sha256": PRODUCER_SOURCE_SHA256,
        "selector_source_sha256": SELECTOR_SOURCE_SHA256,
        "transformer_validation_contract_source_sha256": TRANSFORMER_CONTRACT_SOURCE_SHA256,
    }


def _load_frozen_producer() -> types.ModuleType:
    raw = _stable_read(
        REPOSITORY_ROOT,
        str(PRODUCER_RELATIVE_PATH),
        expected_sha256=PRODUCER_SOURCE_SHA256,
        maximum_bytes=4 * 2**20,
        label="reviewed resample producer source",
    )
    for relative, expected, label in (
        (SELECTOR_RELATIVE_PATH, SELECTOR_SOURCE_SHA256, "reviewed selector source"),
        (
            TRANSFORMER_CONTRACT_RELATIVE_PATH,
            TRANSFORMER_CONTRACT_SOURCE_SHA256,
            "reviewed Transformer validation contract source",
        ),
    ):
        _stable_read(
            REPOSITORY_ROOT,
            str(relative),
            expected_sha256=expected,
            maximum_bytes=4 * 2**20,
            label=label,
        )
    module = types.ModuleType("_frozen_stage2_validation_curve_resample_bundle_f6750d10")
    module.__file__ = str(REPOSITORY_ROOT.joinpath(*PRODUCER_RELATIVE_PATH.parts))
    code = compile(raw, module.__file__, "exec", dont_inherit=True)
    exec(code, module.__dict__)
    if (
        module.BUNDLE_SCHEMA != "stage2_validation_curve_resample_bundle_v1"
        or module.PACKAGE_SCHEMA != "stage2_validation_curve_resample_package_v1"
    ):
        raise FileDriverError("reviewed producer schema differs from the file-driver contract")
    return module


def verifier_implementation_identity(source_sha256: str) -> str:
    source_sha = _sha256(source_sha256, label="artifact verifier source identity")
    return canonical_sha256(
        {
            "abi": VERIFIER_ABI,
            "domain": VERIFIER_IDENTITY_DOMAIN,
            "entrypoint": "verify_artifact",
            "source_sha256": source_sha,
        }
    )


def _load_verifier(source: bytes, *, expected_identity_sha256: str) -> Callable[..., object]:
    source_sha = hashlib.sha256(source).hexdigest()
    observed_identity = verifier_implementation_identity(source_sha)
    if observed_identity != _sha256(
        expected_identity_sha256,
        label="expected artifact verifier implementation identity",
    ):
        raise FileDriverError("artifact verifier implementation identity differs from source/ABI")
    filename = f"<stage2-artifact-verifier-{source_sha[:16]}>"
    try:
        code = compile(source, filename, "exec", dont_inherit=True)
    except (SyntaxError, ValueError) as exc:
        raise FileDriverError("artifact verifier source cannot be compiled") from exc
    namespace: dict[str, Any] = {
        "__builtins__": __builtins__,
        "__file__": filename,
        "__name__": f"_stage2_artifact_verifier_{source_sha[:16]}",
    }
    exec(code, namespace)
    verifier = namespace.get("verify_artifact")
    if not callable(verifier):
        raise FileDriverError("artifact verifier source lacks callable verify_artifact")

    def bound_verifier(
        metadata: Mapping[str, Any],
        payloads: Mapping[str, np.ndarray],
        expected_receipt: Mapping[str, Any],
    ) -> object:
        return verifier(
            metadata,
            payloads,
            expected_receipt,
            verifier_identity_sha256=observed_identity,
        )

    return bound_verifier


def _safe_zip_member(name: str) -> None:
    if (
        not name
        or "\x00" in name
        or "\\" in name
        or ":" in name
        or name.startswith("/")
        or PurePosixPath(name).is_absolute()
        or any(part in {"", ".", ".."} for part in PurePosixPath(name).parts)
    ):
        raise FileDriverError("NPZ member path is unsafe")


@dataclass(frozen=True, slots=True)
class _NpyPreflight:
    key: str
    member_name: str
    shape: tuple[int, ...]
    dtype_str: str
    member_bytes: int
    array_bytes: int


@dataclass(frozen=True, slots=True)
class _NpzPreflight:
    file_bytes: int
    total_uncompressed_bytes: int
    total_array_bytes: int
    arrays: tuple[_NpyPreflight, ...]

    @property
    def maximum_array_bytes(self) -> int:
        return max(item.array_bytes for item in self.arrays)


def _read_exact(stream: BinaryIO, count: int, *, label: str) -> bytes:
    if count < 0 or count > MAX_ZIP_CENTRAL_DIRECTORY_BYTES:
        raise FileDriverError(f"{label} requests an invalid bounded read")
    value = stream.read(count)
    if len(value) != count:
        raise FileDriverError(f"{label} is truncated")
    return value


def _read_at(stream: BinaryIO, offset: int, count: int, *, label: str) -> bytes:
    if offset < 0:
        raise FileDriverError(f"{label} has a negative offset")
    current = stream.tell()
    try:
        stream.seek(offset)
        return _read_exact(stream, count, label=label)
    finally:
        stream.seek(current)


def _zip_directory_preflight(stream: BinaryIO, *, file_bytes: int) -> None:
    if file_bytes <= 0 or file_bytes > MAX_NPZ_FILE_BYTES:
        raise FileDriverError("prediction NPZ exceeds its compressed byte limit")
    tail_count = min(file_bytes, 22 + 65_535 + 20)
    tail = _read_at(
        stream,
        file_bytes - tail_count,
        tail_count,
        label="prediction NPZ end-of-directory record",
    )
    relative_eocd = tail.rfind(b"PK\x05\x06")
    if relative_eocd < 0 or relative_eocd + 22 > len(tail):
        raise FileDriverError("prediction NPZ lacks a bounded end-of-directory record")
    eocd_offset = file_bytes - tail_count + relative_eocd
    (
        _signature,
        disk_number,
        directory_disk,
        entries_on_disk,
        total_entries,
        directory_bytes,
        directory_offset,
        comment_bytes,
    ) = struct.unpack("<4s4H2LH", tail[relative_eocd : relative_eocd + 22])
    if eocd_offset + 22 + comment_bytes != file_bytes:
        raise FileDriverError("prediction NPZ has trailing or ambiguous ZIP bytes")
    if disk_number != 0 or directory_disk != 0 or entries_on_disk != total_entries:
        raise FileDriverError("prediction NPZ cannot use a multi-disk ZIP directory")

    directory_end = eocd_offset
    if total_entries == 0xFFFF or directory_bytes == 0xFFFFFFFF or directory_offset == 0xFFFFFFFF:
        locator_offset = eocd_offset - 20
        locator = _read_at(
            stream,
            locator_offset,
            20,
            label="prediction NPZ ZIP64 locator",
        )
        locator_signature, locator_disk, zip64_offset, disk_count = struct.unpack("<4sLQL", locator)
        if locator_signature != b"PK\x06\x07" or locator_disk != 0 or disk_count != 1:
            raise FileDriverError("prediction NPZ has an invalid ZIP64 locator")
        zip64_header = _read_at(
            stream,
            zip64_offset,
            56,
            label="prediction NPZ ZIP64 directory record",
        )
        (
            zip64_signature,
            zip64_record_bytes,
            _made_by,
            _needed,
            zip64_disk,
            zip64_directory_disk,
            zip64_entries_on_disk,
            total_entries,
            directory_bytes,
            directory_offset,
        ) = struct.unpack("<4sQ2H2L4Q", zip64_header)
        if (
            zip64_signature != b"PK\x06\x06"
            or zip64_record_bytes < 44
            or zip64_record_bytes > MAX_ZIP_CENTRAL_DIRECTORY_BYTES
            or zip64_offset + 12 + zip64_record_bytes != locator_offset
            or zip64_disk != 0
            or zip64_directory_disk != 0
            or zip64_entries_on_disk != total_entries
        ):
            raise FileDriverError("prediction NPZ has an invalid ZIP64 directory record")
        directory_end = zip64_offset

    if total_entries != len(EXPECTED_NPZ_MEMBERS):
        raise FileDriverError(
            "prediction NPZ central directory has duplicate, extra, or missing entries"
        )
    if directory_bytes <= 0 or directory_bytes > MAX_ZIP_CENTRAL_DIRECTORY_BYTES:
        raise FileDriverError("prediction NPZ central directory exceeds its fixed byte limit")
    if directory_offset < 0 or directory_offset + directory_bytes != directory_end:
        raise FileDriverError("prediction NPZ central directory offsets are not canonical")


def _read_npy_preflight(member: BinaryIO, *, key: str, member_bytes: int) -> _NpyPreflight:
    label = f"NPZ member {key}"
    prefix = _read_exact(member, 8, label=f"{label} magic/version")
    if prefix[:6] != b"\x93NUMPY":
        raise FileDriverError(f"{label} has an invalid NPY magic value")
    version = (prefix[6], prefix[7])
    if version == (1, 0):
        length_width, length_format = 2, "<H"
    elif version in {(2, 0), (3, 0)}:
        length_width, length_format = 4, "<L"
    else:
        raise FileDriverError(f"{label} uses an unsupported NPY version")
    length_raw = _read_exact(member, length_width, label=f"{label} header length")
    header_bytes = int(struct.unpack(length_format, length_raw)[0])
    if header_bytes <= 0 or header_bytes > MAX_NPY_HEADER_BYTES:
        raise FileDriverError(f"{label} header exceeds its fixed byte limit")
    header = _read_exact(member, header_bytes, label=f"{label} header")
    checked = io.BytesIO(prefix + length_raw + header)
    try:
        observed_version = np.lib.format.read_magic(checked)
        if observed_version == (1, 0):
            shape, fortran_order, dtype = np.lib.format.read_array_header_1_0(
                checked, max_header_size=MAX_NPY_HEADER_BYTES
            )
        else:
            shape, fortran_order, dtype = np.lib.format.read_array_header_2_0(
                checked, max_header_size=MAX_NPY_HEADER_BYTES
            )
    except (EOFError, ValueError) as exc:
        raise FileDriverError(f"{label} has an invalid NPY header") from exc
    dtype = np.dtype(dtype)
    if dtype.hasobject or dtype.fields is not None or dtype.subdtype is not None:
        raise FileDriverError(f"{label} contains object or structured dtype")
    if (
        type(shape) is not tuple
        or not shape
        or any(type(item) is not int or item <= 0 for item in shape)
    ):
        raise FileDriverError(f"{label} has an invalid non-empty shape")
    if fortran_order is not False:
        raise FileDriverError(f"{label} must use canonical C-order storage")
    expected_dtype = np.dtype(np.bool_) if key == "observation_mask" else np.dtype("<f8")
    if dtype != expected_dtype:
        raise FileDriverError(f"{label} has a non-canonical dtype")
    array_bytes = math.prod(shape) * dtype.itemsize
    if array_bytes <= 0 or array_bytes > MAX_NPZ_MEMBER_BYTES:
        raise FileDriverError(f"{label} array exceeds its fixed byte limit")
    if checked.tell() + array_bytes != member_bytes:
        raise FileDriverError(f"{label} size differs from its NPY header")
    return _NpyPreflight(
        key=key,
        member_name=f"{key}.npy",
        shape=shape,
        dtype_str=dtype.str,
        member_bytes=member_bytes,
        array_bytes=array_bytes,
    )


def _npz_preflight(stream: BinaryIO, *, file_bytes: int) -> _NpzPreflight:
    _zip_directory_preflight(stream, file_bytes=file_bytes)
    stream.seek(0)
    try:
        archive = zipfile.ZipFile(stream, mode="r")
    except (OSError, zipfile.BadZipFile) as exc:
        raise FileDriverError("prediction payload is not a valid NPZ/ZIP archive") from exc
    with archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        for name in names:
            _safe_zip_member(name)
        if len(names) != len(set(names)):
            raise FileDriverError("prediction NPZ contains duplicate member names")
        if tuple(sorted(names)) != tuple(sorted(EXPECTED_NPZ_MEMBERS)):
            raise FileDriverError("prediction NPZ differs from the exact four-member schema")
        total_uncompressed = 0
        info_by_name: dict[str, zipfile.ZipInfo] = {}
        for info in infos:
            if info.is_dir() or info.flag_bits & 0x1:
                raise FileDriverError("prediction NPZ contains a directory or encrypted member")
            unix_mode = (info.external_attr >> 16) & 0xFFFF
            file_type = stat.S_IFMT(unix_mode)
            if file_type not in {0, stat.S_IFREG}:
                raise FileDriverError("prediction NPZ contains a non-regular archive member")
            if info.compress_type not in NPZ_COMPRESSION_METHODS:
                raise FileDriverError("prediction NPZ compression method is unsupported")
            if info.file_size <= 0 or info.file_size > MAX_NPZ_MEMBER_BYTES:
                raise FileDriverError("prediction NPZ member exceeds its fixed byte limit")
            if info.compress_size < 0 or info.header_offset < 0:
                raise FileDriverError("prediction NPZ member offsets are invalid")
            total_uncompressed += info.file_size
            if total_uncompressed > MAX_NPZ_TOTAL_UNCOMPRESSED_BYTES:
                raise FileDriverError("prediction NPZ exceeds its uncompressed byte limit")
            info_by_name[info.filename] = info
        specifications: list[_NpyPreflight] = []
        for member_name in EXPECTED_NPZ_MEMBERS:
            info = info_by_name[member_name]
            key = member_name.removesuffix(".npy")
            try:
                with archive.open(info, mode="r") as member:
                    specifications.append(
                        _read_npy_preflight(member, key=key, member_bytes=info.file_size)
                    )
            except FileDriverError:
                raise
            except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                raise FileDriverError("prediction NPZ header decompression failed") from exc
    by_key = {item.key: item for item in specifications}
    truth = by_key["true_original"]
    prediction = by_key["prediction_original"]
    mask = by_key["observation_mask"]
    reference = by_key["training_reference_mean_original"]
    if len(truth.shape) != 2 or prediction.shape != truth.shape or mask.shape != truth.shape:
        raise FileDriverError("prediction NPZ truth/prediction/mask dimensions differ")
    if reference.shape != (truth.shape[1],):
        raise FileDriverError("prediction NPZ training reference dimension differs")
    return _NpzPreflight(
        file_bytes=file_bytes,
        total_uncompressed_bytes=total_uncompressed,
        total_array_bytes=sum(item.array_bytes for item in specifications),
        arrays=tuple(specifications),
    )


def _load_preflighted_npz(stream: BinaryIO, preflight: _NpzPreflight) -> dict[str, np.ndarray]:
    stream.seek(0)
    try:
        archive = zipfile.ZipFile(stream, mode="r")
    except (OSError, zipfile.BadZipFile) as exc:
        raise FileDriverError("prediction payload is not a valid NPZ/ZIP archive") from exc
    specifications = {item.member_name: item for item in preflight.arrays}
    arrays: dict[str, np.ndarray] = {}
    with archive:
        info_by_name = {info.filename: info for info in archive.infolist()}
        for member_name in EXPECTED_NPZ_MEMBERS:
            specification = specifications[member_name]
            info = info_by_name[member_name]
            try:
                with archive.open(info, mode="r") as member:
                    value = np.load(
                        member,
                        allow_pickle=False,
                        max_header_size=MAX_NPY_HEADER_BYTES,
                    )
                    trailing = member.read(1)
            except (EOFError, OSError, RuntimeError, ValueError, zipfile.BadZipFile) as exc:
                raise FileDriverError(
                    f"NPZ member {specification.key} failed bounded load/CRC checks"
                ) from exc
            expected_dtype = np.dtype(specification.dtype_str)
            if (
                type(value) is not np.ndarray
                or value.shape != specification.shape
                or value.dtype != expected_dtype
                or int(value.nbytes) != specification.array_bytes
                or not value.flags.c_contiguous
            ):
                raise FileDriverError(
                    f"NPZ member {specification.key} differs from its checked header"
                )
            if trailing:
                raise FileDriverError(f"NPZ member {specification.key} contains trailing bytes")
            value.setflags(write=False)
            arrays[specification.key] = value
    return arrays


def load_prediction_npz_bytes(raw: bytes) -> dict[str, np.ndarray]:
    """Load an already-resident exact NPZ after bounded central/header preflight."""

    if type(raw) is not bytes or not raw or len(raw) > MAX_NPZ_FILE_BYTES:
        raise FileDriverError("prediction NPZ bytes exceed the fixed compressed byte limit")
    stream = io.BytesIO(raw)
    preflight = _npz_preflight(stream, file_bytes=len(raw))
    required = 2 * len(raw) + preflight.total_array_bytes + preflight.maximum_array_bytes
    if required > MAX_ESTIMATED_WORKING_SET_BYTES:
        raise FileDriverError("prediction NPZ exceeds the fixed pre-allocation memory budget")
    return _load_preflighted_npz(stream, preflight)


def _preflight_regular_file_size(
    root: Path,
    relative_path: object,
    *,
    expected_sha256: object,
    maximum_bytes: int,
    label: str,
) -> int:
    descriptor, _path, before_fd, _before_path, _chain = _open_verified_descriptor(
        root,
        relative_path,
        expected_sha256=expected_sha256,
        maximum_bytes=maximum_bytes,
        label=label,
    )
    try:
        return int(before_fd.st_size)
    finally:
        os.close(descriptor)


_DEPENDENCY_KEYS = {
    "producer_source_sha256",
    "selector_source_sha256",
    "transformer_validation_contract_source_sha256",
}
_VERIFIER_KEYS = {
    "abi",
    "entrypoint",
    "implementation_identity_sha256",
    "source_file_sha256",
    "source_path",
}
_RECEIPT_KEYS = {"file_sha256", "manifest_identity_sha256", "path"}
_PLAN_KEYS = {
    "block_definition_sha256",
    "cross_bundle_scope_sha256",
    "file_sha256",
    "path",
    "resample_plan_sha256",
    "validation_time_axis_sha256",
}
_ARTIFACT_FILE_KEYS = {
    "artifact_identity_sha256",
    "k",
    "metadata_file_sha256",
    "metadata_path",
    "model_seed",
    "payload_file_sha256",
    "payload_path",
}
_PRODUCER_ARGUMENT_KEYS = {
    "K_op",
    "decoder_stochasticity",
    "deployable_capacity",
    "expected_evaluation_identity_collection_sha256",
    "expected_ranking_sha256",
    "expected_sealed_holdout_index_sha256",
    "expected_service_manifest_identity_sha256",
    "expected_service_plan_identity_sha256",
    "expected_source_identity_sha256",
    "expected_split_identity_sha256",
    "expected_stage1_guidance_identity_sha256",
    "model_seeds",
    "ranking",
    "requirements",
}
_BATCHING_KEYS = {"coordinate_load_batch_size", "identity_policy", "replicate_batch_size"}
_MEMORY_KEYS = {"estimator", "maximum_estimated_working_set_bytes"}
_PUBLICATION_KEYS = {
    "canonical_package_is_last_publish",
    "format",
    "no_overwrite",
    "package_path",
}
_EXPECTED_PACKAGE_KEYS = {
    "bundle_identity_sha256",
    "construction_evidence_identity_sha256",
    "package_file_bytes",
    "package_file_sha256",
}
_CONTRACT_KEYS = {
    "artifact_receipt_manifest",
    "artifact_verifier",
    "artifacts",
    "batching",
    "contract_identity_sha256",
    "expected_package",
    "memory_contract",
    "network_access",
    "partition",
    "producer_arguments",
    "publication",
    "reviewed_dependencies",
    "resample_plan",
    "schema",
    "scientific_operation",
}


def seal_file_contract(body: Mapping[str, Any]) -> dict[str, Any]:
    frozen = load_canonical_json_bytes(canonical_json_bytes(dict(body)), label="file contract body")
    if "contract_identity_sha256" in frozen:
        raise FileDriverError("unsealed file contract body already contains an identity")
    frozen["contract_identity_sha256"] = canonical_sha256(frozen)
    return frozen


def _validated_file_contract(
    value: Mapping[str, Any], *, expected_contract_identity_sha256: str
) -> dict[str, Any]:
    contract = _exact_dict(dict(value), _CONTRACT_KEYS, label="file driver contract")
    claimed = _sha256(contract["contract_identity_sha256"], label="file contract identity")
    if claimed != _sha256(
        expected_contract_identity_sha256,
        label="independently expected file contract identity",
    ):
        raise FileDriverError("file contract identity differs from its independent expectation")
    body = dict(contract)
    del body["contract_identity_sha256"]
    if canonical_sha256(body) != claimed:
        raise FileDriverError("file contract identity differs from its content")
    if (
        contract["schema"] != FILE_CONTRACT_SCHEMA
        or contract["partition"] != "validation"
        or contract["network_access"] is not False
        or contract["scientific_operation"]
        != "construct_resample_package_from_existing_validation_predictions"
    ):
        raise FileDriverError("file contract execution scope differs")
    dependencies = _exact_dict(
        contract["reviewed_dependencies"],
        _DEPENDENCY_KEYS,
        label="reviewed dependency identities",
    )
    if dependencies != _reviewed_dependency_contract():
        raise FileDriverError("reviewed dependency identities differ from the frozen driver")
    verifier = _exact_dict(contract["artifact_verifier"], _VERIFIER_KEYS, label="verifier contract")
    if verifier["abi"] != VERIFIER_ABI or verifier["entrypoint"] != "verify_artifact":
        raise FileDriverError("artifact verifier ABI differs")
    source_sha = _sha256(verifier["source_file_sha256"], label="verifier source file identity")
    expected_verifier_identity = verifier_implementation_identity(source_sha)
    if verifier["implementation_identity_sha256"] != expected_verifier_identity:
        raise FileDriverError("verifier implementation identity is not bound to source and ABI")
    _relative_parts(verifier["source_path"], label="verifier source path", suffix=".py")

    receipt = _exact_dict(
        contract["artifact_receipt_manifest"],
        _RECEIPT_KEYS,
        label="artifact receipt manifest file contract",
    )
    _relative_parts(receipt["path"], label="artifact receipt manifest path", suffix=".json")
    _sha256(receipt["file_sha256"], label="artifact receipt manifest file identity")
    _sha256(receipt["manifest_identity_sha256"], label="artifact receipt manifest identity")

    plan = _exact_dict(contract["resample_plan"], _PLAN_KEYS, label="resample plan file contract")
    _relative_parts(plan["path"], label="resample plan path", suffix=".json")
    for field in _PLAN_KEYS - {"path"}:
        _sha256(plan[field], label=f"resample plan {field}")

    arguments = _exact_dict(
        contract["producer_arguments"],
        _PRODUCER_ARGUMENT_KEYS,
        label="producer arguments",
    )
    _positive_int(arguments["K_op"], label="K_op")
    _positive_int(arguments["deployable_capacity"], label="deployable capacity")
    if type(arguments["ranking"]) is not list or not arguments["ranking"]:
        raise FileDriverError("ranking must be a non-empty plain list")
    if type(arguments["model_seeds"]) is not list or not arguments["model_seeds"]:
        raise FileDriverError("model seeds must be a non-empty plain list")
    if type(arguments["requirements"]) is not list or not arguments["requirements"]:
        raise FileDriverError("requirements must be a non-empty plain list")
    if type(arguments["decoder_stochasticity"]) is not str:
        raise FileDriverError("decoder stochasticity must be explicit")
    for field in _PRODUCER_ARGUMENT_KEYS:
        if field.startswith("expected_"):
            _sha256(arguments[field], label=f"producer argument {field}")

    artifacts = contract["artifacts"]
    if type(artifacts) is not list or not artifacts:
        raise FileDriverError("artifact file matrix must be a non-empty plain list")
    seen_coordinates: set[tuple[int, int]] = set()
    seen_paths: set[str] = {plan["path"], receipt["path"], verifier["source_path"]}
    previous: tuple[int, int] | None = None
    for index, value_record in enumerate(artifacts):
        record = _exact_dict(
            value_record,
            _ARTIFACT_FILE_KEYS,
            label=f"artifact file record {index}",
        )
        coordinate = (
            _positive_int(record["k"], label="artifact budget k"),
            _nonnegative_int(record["model_seed"], label="artifact model seed"),
        )
        if coordinate in seen_coordinates or (previous is not None and coordinate <= previous):
            raise FileDriverError("artifact records must use unique canonical coordinate order")
        seen_coordinates.add(coordinate)
        previous = coordinate
        _sha256(record["artifact_identity_sha256"], label="artifact identity")
        for path_field, hash_field, suffix in (
            ("metadata_path", "metadata_file_sha256", ".json"),
            ("payload_path", "payload_file_sha256", ".npz"),
        ):
            path_value = record[path_field]
            _relative_parts(path_value, label=f"artifact {path_field}", suffix=suffix)
            _sha256(record[hash_field], label=f"artifact {hash_field}")
            if path_value in seen_paths:
                raise FileDriverError("input files must have unique paths")
            seen_paths.add(path_value)

    batching = _exact_dict(contract["batching"], _BATCHING_KEYS, label="batching contract")
    coordinate_batch = _positive_int(
        batching["coordinate_load_batch_size"], label="coordinate load batch size"
    )
    _positive_int(batching["replicate_batch_size"], label="replicate batch size")
    if coordinate_batch > MAX_COORDINATE_LOAD_BATCH_SIZE:
        raise FileDriverError("coordinate load batch size exceeds the frozen limit")
    if batching["identity_policy"] != BATCH_IDENTITY_POLICY:
        raise FileDriverError("batching result-identity policy differs")

    memory = _exact_dict(contract["memory_contract"], _MEMORY_KEYS, label="memory contract")
    if (
        memory["estimator"] != MEMORY_ESTIMATOR
        or memory["maximum_estimated_working_set_bytes"] != MAX_ESTIMATED_WORKING_SET_BYTES
    ):
        raise FileDriverError("memory contract differs from the fixed driver budget")

    publication = _exact_dict(
        contract["publication"], _PUBLICATION_KEYS, label="publication contract"
    )
    _relative_parts(publication["package_path"], label="package path", suffix=".json")
    if (
        publication["format"] != PUBLICATION_FORMAT
        or publication["no_overwrite"] is not True
        or publication["canonical_package_is_last_publish"] is not True
    ):
        raise FileDriverError("publication contract differs from canonical no-overwrite mode")
    if publication["package_path"] in seen_paths:
        raise FileDriverError("package path aliases an input file")
    expected_package = _exact_dict(
        contract["expected_package"],
        _EXPECTED_PACKAGE_KEYS,
        label="independently expected package identities",
    )
    for field in (
        "bundle_identity_sha256",
        "construction_evidence_identity_sha256",
        "package_file_sha256",
    ):
        _sha256(expected_package[field], label=f"expected package {field}")
    package_file_bytes = _positive_int(
        expected_package["package_file_bytes"], label="expected package file bytes"
    )
    if package_file_bytes > MAX_PACKAGE_BYTES:
        raise FileDriverError("expected package exceeds its fixed byte limit")
    return contract


@dataclass(frozen=True, slots=True)
class _ArtifactFileSizes:
    metadata_bytes: int
    payload_bytes: int


@dataclass(frozen=True, slots=True)
class _ArtifactSnapshot:
    metadata_raw: bytes
    payload_raw: bytes
    payload: _NpzPreflight


def _preflight_artifact_sizes(root: Path, record: Mapping[str, Any]) -> _ArtifactFileSizes:
    metadata_bytes = _preflight_regular_file_size(
        root,
        record["metadata_path"],
        expected_sha256=record["metadata_file_sha256"],
        maximum_bytes=MAX_METADATA_BYTES,
        label=f"artifact ({record['k']},{record['model_seed']}) metadata",
    )
    payload_bytes = _preflight_regular_file_size(
        root,
        record["payload_path"],
        expected_sha256=record["payload_file_sha256"],
        maximum_bytes=MAX_NPZ_FILE_BYTES,
        label=f"artifact ({record['k']},{record['model_seed']}) payload",
    )
    return _ArtifactFileSizes(
        metadata_bytes=metadata_bytes,
        payload_bytes=payload_bytes,
    )


def _snapshot_capture_peak_bytes(
    sizes: Sequence[_ArtifactFileSizes], *, retained_small_input_bytes: int
) -> int:
    if not sizes:
        raise FileDriverError("artifact size preflight matrix is empty")
    file_sizes = [size for item in sizes for size in (item.metadata_bytes, item.payload_bytes)]
    return int(
        sum(file_sizes)
        + max(file_sizes)
        + JSON_PARSE_MEMORY_MULTIPLIER * retained_small_input_bytes
        + 2 * STREAM_CHUNK_BYTES
    )


def _capture_artifact_snapshot(
    root: Path,
    record: Mapping[str, Any],
    *,
    sizes: _ArtifactFileSizes,
) -> _ArtifactSnapshot:
    coordinate = f"({record['k']},{record['model_seed']})"
    metadata_raw = _stable_read(
        root,
        record["metadata_path"],
        expected_sha256=record["metadata_file_sha256"],
        maximum_bytes=MAX_METADATA_BYTES,
        expected_size=sizes.metadata_bytes,
        label=f"artifact {coordinate} metadata",
    )
    payload_raw = _stable_read(
        root,
        record["payload_path"],
        expected_sha256=record["payload_file_sha256"],
        maximum_bytes=MAX_NPZ_FILE_BYTES,
        expected_size=sizes.payload_bytes,
        label=f"artifact {coordinate} payload",
    )
    payload = _npz_preflight(io.BytesIO(payload_raw), file_bytes=len(payload_raw))
    return _ArtifactSnapshot(
        metadata_raw=metadata_raw,
        payload_raw=payload_raw,
        payload=payload,
    )


def _load_artifact(
    record: Mapping[str, Any],
    *,
    snapshot: _ArtifactSnapshot,
) -> dict[str, Any]:
    metadata = load_canonical_json_bytes(
        snapshot.metadata_raw,
        label="prediction artifact metadata",
    )
    if (
        metadata.get("k") != record["k"]
        or metadata.get("model_seed") != record["model_seed"]
        or metadata.get("artifact_identity_sha256") != record["artifact_identity_sha256"]
    ):
        raise FileDriverError("artifact metadata differs from its independent coordinate/identity")
    arrays = _load_preflighted_npz(
        io.BytesIO(snapshot.payload_raw),
        snapshot.payload,
    )
    return {"metadata": metadata, **arrays}


def _estimate_peak_bytes(
    snapshots: Sequence[_ArtifactSnapshot],
    *,
    replicate_count: int,
    budget_count: int,
    seed_count: int,
    package_file_bytes: int,
    retained_small_input_bytes: int,
) -> int:
    if not snapshots:
        raise FileDriverError("artifact preflight matrix is empty")
    total_input = sum(item.payload.total_array_bytes for item in snapshots)
    total_metadata = sum(len(item.metadata_raw) for item in snapshots)
    total_snapshot = sum(len(item.metadata_raw) + len(item.payload_raw) for item in snapshots)
    maximum_snapshot = max(max(len(item.metadata_raw), len(item.payload_raw)) for item in snapshots)
    first_specs = {item.key: item for item in snapshots[0].payload.arrays}
    observations, nodes = first_specs["true_original"].shape
    if any(
        {item.key: item for item in snapshot.payload.arrays}["true_original"].shape
        != (observations, nodes)
        for snapshot in snapshots
    ):
        raise FileDriverError("artifact observation/node shapes differ during preflight")
    coordinate_count = len(snapshots)
    python_tensor_allowance = replicate_count * budget_count * 24 * 96
    numeric_workspace = (
        replicate_count * observations * 8
        + replicate_count * nodes * (4 + budget_count) * 8
        + replicate_count * budget_count * seed_count * 8 * 8
        + observations * nodes * 6 * 8
    )
    verifier_copy_peak = max(item.payload.total_array_bytes for item in snapshots)
    metadata_and_allocator_allowance = (
        512 * 2**20
        + coordinate_count * 2**20
        + JSON_PARSE_MEMORY_MULTIPLIER * total_metadata
        + JSON_PARSE_MEMORY_MULTIPLIER * retained_small_input_bytes
    )
    construction_peak = int(
        2 * total_input
        + verifier_copy_peak
        + numeric_workspace
        + python_tensor_allowance
        + metadata_and_allocator_allowance
        + JSON_SERIALIZATION_MEMORY_MULTIPLIER * package_file_bytes
    )
    ingest_peak = int(
        total_snapshot
        + maximum_snapshot
        + total_input
        + verifier_copy_peak
        + JSON_PARSE_MEMORY_MULTIPLIER * total_metadata
        + JSON_PARSE_MEMORY_MULTIPLIER * retained_small_input_bytes
        + 2 * STREAM_CHUNK_BYTES
        + MAX_ZIP_CENTRAL_DIRECTORY_BYTES
        + MAX_NPY_HEADER_BYTES
    )
    return max(construction_peak, ingest_peak)


def _write_all(descriptor: int, payload: bytes) -> None:
    view = memoryview(payload)
    offset = 0
    while offset < len(view):
        written = os.write(descriptor, view[offset:])
        if written <= 0:
            raise FileDriverError("short write while staging canonical package")
        offset += written


class PublicationStateError(FileDriverError):
    """A publication operation ended in an explicit non-retryable filesystem state."""

    def __init__(
        self,
        message: str,
        *,
        publication_status: str,
        cleanup_pending: bool,
    ) -> None:
        super().__init__(message)
        self.publication_status = publication_status
        self.cleanup_pending = cleanup_pending


def _directory_identity(status: os.stat_result) -> tuple[int, ...]:
    return (
        int(status.st_dev),
        int(status.st_ino),
        int(status.st_mode),
        int(status.st_nlink),
        int(status.st_uid),
        int(status.st_gid),
    )


def _require_trusted_publication_directory(path: Path, status: os.stat_result) -> None:
    if stat.S_ISLNK(status.st_mode) or _is_reparse(status) or not stat.S_ISDIR(status.st_mode):
        raise FileDriverError(f"publication path component must be a real directory: {path}")
    if os.name != "nt" and (int(status.st_uid) != int(os.geteuid()) or int(status.st_mode) & 0o022):
        raise FileDriverError(
            "every publication path component must be current-uid owned and not "
            f"group/world writable: {path}"
        )


def _publication_directory_descriptors(
    chain: Sequence[tuple[Path, tuple[int, ...]]],
    *,
    allow_unanchored_windows_review: bool,
) -> tuple[tuple[int, ...], tuple[os.stat_result, ...]]:
    if os.name == "nt":
        if not allow_unanchored_windows_review:
            raise FileDriverError(
                "canonical publication requires descriptor-relative POSIX directory anchoring"
            )
        for path, _signature in chain:
            _require_trusted_publication_directory(path, path.lstat())
        return (), ()

    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptors: list[int] = []
    descriptor_statuses: list[os.stat_result] = []
    try:
        for path, signature in chain:
            path_status = path.lstat()
            _require_trusted_publication_directory(path, path_status)
            if _directory_signature(path_status) != signature:
                raise FileDriverError("publication directory changed during anchor construction")
            descriptor = os.open(path, flags)
            descriptors.append(descriptor)
            descriptor_status = os.fstat(descriptor)
            _require_trusted_publication_directory(path, descriptor_status)
            if _directory_identity(path_status) != _directory_identity(descriptor_status):
                raise FileDriverError("publication directory pathname and descriptor differ")
            descriptor_statuses.append(descriptor_status)
        return tuple(descriptors), tuple(descriptor_statuses)
    except BaseException:
        for descriptor in reversed(descriptors):
            try:
                os.close(descriptor)
            except OSError:
                pass
        raise


def _child_stat(parent: Path, parent_descriptor: int | None, name: str) -> os.stat_result:
    if parent_descriptor is None:
        return os.stat(parent / name, follow_symlinks=False)
    return os.stat(name, dir_fd=parent_descriptor, follow_symlinks=False)


def _child_unlink(parent: Path, parent_descriptor: int | None, name: str) -> None:
    if parent_descriptor is None:
        os.unlink(parent / name)
    else:
        os.unlink(name, dir_fd=parent_descriptor)


def _child_exists(parent: Path, parent_descriptor: int | None, name: str) -> bool:
    try:
        _child_stat(parent, parent_descriptor, name)
    except FileNotFoundError:
        return False
    return True


def _open_child_exclusive(
    parent: Path,
    parent_descriptor: int | None,
    name: str,
    flags: int,
) -> int:
    if parent_descriptor is None:
        return os.open(parent / name, flags, 0o600)
    return os.open(name, flags, 0o600, dir_fd=parent_descriptor)


def _link_child_no_replace(
    parent: Path,
    parent_descriptor: int | None,
    source_name: str,
    destination_name: str,
) -> None:
    if parent_descriptor is None:
        os.link(
            parent / source_name,
            parent / destination_name,
            follow_symlinks=False,
        )
    else:
        os.link(
            source_name,
            destination_name,
            src_dir_fd=parent_descriptor,
            dst_dir_fd=parent_descriptor,
            follow_symlinks=False,
        )


@dataclass(slots=True)
class _PublicationAnchor:
    root: Path
    path: Path
    relative_path: str
    initial_chain: list[tuple[Path, tuple[int, ...]]]
    directory_descriptors: tuple[int, ...]
    initial_directory_descriptors: tuple[os.stat_result, ...]
    parent_descriptor: int | None
    initial_parent_path: os.stat_result
    initial_parent_descriptor: os.stat_result
    review_only_unanchored_windows: bool
    closed: bool = False

    def close(self) -> bool:
        if self.closed:
            return True
        self.closed = True
        closed = True
        for descriptor in reversed(self.directory_descriptors):
            try:
                os.close(descriptor)
            except BaseException:
                closed = False
        return closed


def _prepare_publication(
    root: Path,
    relative_path: str,
    *,
    allow_unanchored_windows_review: bool,
) -> _PublicationAnchor:
    path = _path_under_root(root, relative_path, label="package path", suffix=".json")
    chain = _directory_chain_status(root, path.parent)
    descriptors, descriptor_statuses = _publication_directory_descriptors(
        chain,
        allow_unanchored_windows_review=allow_unanchored_windows_review,
    )
    descriptor = descriptors[-1] if descriptors else None
    parent_path = path.parent.lstat()
    parent_fd = descriptor_statuses[-1] if descriptor_statuses else parent_path
    try:
        if _child_exists(path.parent, descriptor, path.name):
            raise FileExistsError(f"refusing to overwrite canonical package: {path}")
        return _PublicationAnchor(
            root=root,
            path=path,
            relative_path=relative_path,
            initial_chain=chain,
            directory_descriptors=descriptors,
            initial_directory_descriptors=descriptor_statuses,
            parent_descriptor=descriptor,
            initial_parent_path=parent_path,
            initial_parent_descriptor=parent_fd,
            review_only_unanchored_windows=allow_unanchored_windows_review,
        )
    except BaseException:
        for opened in reversed(descriptors):
            try:
                os.close(opened)
            except OSError:
                pass
        raise


def _verify_initial_publication_anchor(anchor: _PublicationAnchor) -> None:
    if anchor.closed:
        raise FileDriverError("publication directory anchor is closed")
    _verify_directory_chain(anchor.initial_chain)
    if len(anchor.directory_descriptors) != len(anchor.initial_directory_descriptors):
        raise FileDriverError("publication directory descriptor evidence is incomplete")
    if anchor.directory_descriptors:
        if len(anchor.directory_descriptors) != len(anchor.initial_chain):
            raise FileDriverError("publication directory descriptor chain is incomplete")
        for (path, _signature), descriptor, initial_fd in zip(
            anchor.initial_chain,
            anchor.directory_descriptors,
            anchor.initial_directory_descriptors,
            strict=True,
        ):
            current_path = path.lstat()
            current_fd = os.fstat(descriptor)
            _require_trusted_publication_directory(path, current_path)
            _require_trusted_publication_directory(path, current_fd)
            if _stat_signature(current_fd) != _stat_signature(initial_fd) or _directory_identity(
                current_path
            ) != _directory_identity(current_fd):
                raise FileDriverError(
                    "publication directory descriptor changed after initial preflight"
                )
    current_path = anchor.path.parent.lstat()
    if _stat_signature(current_path) != _stat_signature(anchor.initial_parent_path):
        raise FileDriverError("publication parent changed after initial preflight")
    if anchor.parent_descriptor is not None:
        current_fd = os.fstat(anchor.parent_descriptor)
        if _stat_signature(current_fd) != _stat_signature(
            anchor.initial_parent_descriptor
        ) or _directory_identity(current_path) != _directory_identity(current_fd):
            raise FileDriverError("publication parent descriptor changed after initial preflight")


def _verify_precommit_publication_anchor(
    anchor: _PublicationAnchor,
    *,
    staged_parent_path: os.stat_result,
    staged_parent_descriptor: os.stat_result,
) -> None:
    _verify_directory_chain(anchor.initial_chain[:-1])
    if anchor.directory_descriptors:
        for index, ((path, _signature), descriptor, initial_fd) in enumerate(
            zip(
                anchor.initial_chain,
                anchor.directory_descriptors,
                anchor.initial_directory_descriptors,
                strict=True,
            )
        ):
            current_path = path.lstat()
            current_fd = os.fstat(descriptor)
            _require_trusted_publication_directory(path, current_path)
            _require_trusted_publication_directory(path, current_fd)
            expected_fd = (
                staged_parent_descriptor if index == len(anchor.initial_chain) - 1 else initial_fd
            )
            if _stat_signature(current_fd) != _stat_signature(expected_fd) or _directory_identity(
                current_path
            ) != _directory_identity(current_fd):
                raise FileDriverError("publication directory descriptor changed before commit")
    current_path = anchor.path.parent.lstat()
    if _stat_signature(current_path) != _stat_signature(staged_parent_path) or _directory_identity(
        current_path
    ) != _directory_identity(anchor.initial_parent_path):
        raise FileDriverError("publication parent pathname changed before commit")
    if anchor.parent_descriptor is not None:
        current_fd = os.fstat(anchor.parent_descriptor)
        if _stat_signature(current_fd) != _stat_signature(
            staged_parent_descriptor
        ) or _directory_identity(current_path) != _directory_identity(current_fd):
            raise FileDriverError("publication parent descriptor changed before commit")


def _verify_publication_chain_identity(anchor: _PublicationAnchor) -> None:
    if anchor.closed:
        raise FileDriverError("publication directory anchor is closed")
    if anchor.directory_descriptors and len(anchor.directory_descriptors) != len(
        anchor.initial_chain
    ):
        raise FileDriverError("publication directory descriptor chain is incomplete")
    for index, (path, expected_signature) in enumerate(anchor.initial_chain):
        current_path = path.lstat()
        _require_trusted_publication_directory(path, current_path)
        if _directory_identity(current_path) != expected_signature[:6]:
            raise FileDriverError("publication directory pathname identity changed")
        if anchor.directory_descriptors:
            current_fd = os.fstat(anchor.directory_descriptors[index])
            _require_trusted_publication_directory(path, current_fd)
            if _directory_identity(current_fd) != _directory_identity(
                anchor.initial_directory_descriptors[index]
            ) or _directory_identity(current_path) != _directory_identity(current_fd):
                raise FileDriverError("publication directory descriptor identity changed")


def _fsync_publication_directories(anchor: _PublicationAnchor) -> None:
    for descriptor in anchor.directory_descriptors:
        os.fsync(descriptor)


def _open_child_readonly(
    parent: Path,
    parent_descriptor: int | None,
    name: str,
) -> int:
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    if parent_descriptor is None:
        return os.open(parent / name, flags)
    return os.open(name, flags, dir_fd=parent_descriptor)


def _verify_committed_canonical_path(
    anchor: _PublicationAnchor,
    *,
    expected_inode: os.stat_result,
    expected_size: int,
    expected_sha256: str,
) -> None:
    _verify_publication_chain_identity(anchor)
    before_path = _child_stat(anchor.path.parent, anchor.parent_descriptor, anchor.path.name)
    if (
        stat.S_ISLNK(before_path.st_mode)
        or _is_reparse(before_path)
        or not stat.S_ISREG(before_path.st_mode)
        or not _same_inode(before_path, expected_inode)
        or int(before_path.st_size) != expected_size
    ):
        raise FileDriverError("canonical package pathname is not the verified staging inode")
    descriptor = _open_child_readonly(
        anchor.path.parent,
        anchor.parent_descriptor,
        anchor.path.name,
    )
    try:
        before_fd = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before_fd.st_mode)
            or not _same_file_identity(before_path, before_fd)
            or not _same_inode(before_fd, expected_inode)
            or int(before_fd.st_size) != expected_size
        ):
            raise FileDriverError("canonical package descriptor differs from verified staging")
        observed_sha256 = _descriptor_sha256(
            descriptor,
            size=expected_size,
            label="canonical package",
        )
        after_fd = os.fstat(descriptor)
        after_path = _child_stat(anchor.path.parent, anchor.parent_descriptor, anchor.path.name)
        if (
            _stat_signature(after_fd) != _stat_signature(before_fd)
            or _stat_signature(after_path) != _stat_signature(before_path)
            or not _same_file_identity(after_path, after_fd)
            or not _same_inode(after_path, expected_inode)
            or observed_sha256 != expected_sha256
        ):
            raise FileDriverError("canonical package changed during post-commit verification")
    finally:
        os.close(descriptor)
    _verify_publication_chain_identity(anchor)
    _fsync_publication_directories(anchor)
    _verify_publication_chain_identity(anchor)


def _cleanup_verified_staging(
    anchor: _PublicationAnchor,
    *,
    temp_name: str,
    created: os.stat_result | None,
) -> bool:
    if created is None:
        return True
    try:
        current = _child_stat(anchor.path.parent, anchor.parent_descriptor, temp_name)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    if not _same_inode(created, current):
        return False
    try:
        _child_unlink(anchor.path.parent, anchor.parent_descriptor, temp_name)
    except OSError:
        return False
    try:
        return not _child_exists(anchor.path.parent, anchor.parent_descriptor, temp_name)
    except OSError:
        return False


def _publish_canonical_package(
    anchor: _PublicationAnchor,
    payload: bytes,
) -> tuple[Path, str, dict[str, Any]]:
    path = anchor.path
    payload_sha = hashlib.sha256(payload).hexdigest()
    temp_name = f".{path.name}.{os.getpid()}.{secrets.token_hex(12)}.staging"
    flags = (
        os.O_RDWR
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
    )
    _verify_initial_publication_anchor(anchor)
    if _child_exists(path.parent, anchor.parent_descriptor, path.name):
        raise FileExistsError(f"refusing to overwrite canonical package: {path}")
    descriptor: int | None = None
    created: os.stat_result | None = None
    try:
        descriptor = _open_child_exclusive(
            path.parent,
            anchor.parent_descriptor,
            temp_name,
            flags,
        )
        staged_parent_path = path.parent.lstat()
        staged_parent_fd = (
            staged_parent_path
            if anchor.parent_descriptor is None
            else os.fstat(anchor.parent_descriptor)
        )
        created = os.fstat(descriptor)
        if not stat.S_ISREG(created.st_mode) or created.st_size != 0:
            raise FileDriverError("staging path is not a newly created empty regular file")
        _write_all(descriptor, payload)
        os.fsync(descriptor)
        observed_sha = _descriptor_sha256(
            descriptor,
            size=len(payload),
            label="staged canonical package",
        )
        if hasattr(os, "fchmod"):
            os.fchmod(descriptor, 0o400)
        os.fsync(descriptor)
        final_temp = os.fstat(descriptor)
        if (
            not _same_inode(created, final_temp)
            or final_temp.st_size != len(payload)
            or observed_sha != payload_sha
        ):
            raise FileDriverError("staged canonical package differs after fsync/reread")
        staged_path = _child_stat(path.parent, anchor.parent_descriptor, temp_name)
        if not _same_file_identity(final_temp, staged_path):
            raise FileDriverError("staging pathname is not the verified package inode")
        if _child_exists(path.parent, anchor.parent_descriptor, path.name):
            raise FileExistsError(f"refusing to overwrite canonical package: {path}")
        _verify_precommit_publication_anchor(
            anchor,
            staged_parent_path=staged_parent_path,
            staged_parent_descriptor=staged_parent_fd,
        )
        if anchor.parent_descriptor is not None:
            os.fsync(anchor.parent_descriptor)
    except BaseException as exc:
        descriptor_closed = True
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                descriptor_closed = False
        try:
            cleaned = _cleanup_verified_staging(
                anchor,
                temp_name=temp_name,
                created=created,
            )
        except BaseException:
            cleaned = False
        try:
            anchor_closed = anchor.close()
        except BaseException:
            anchor_closed = False
        if not descriptor_closed or not cleaned or not anchor_closed:
            raise PublicationStateError(
                "publication stopped before commit but staging cleanup is incomplete",
                publication_status="PRECOMMIT_CLEANUP_FAILED",
                cleanup_pending=True,
            ) from exc
        raise

    link_exception: BaseException | None = None
    try:
        # The hard link is the only operation allowed to expose the canonical
        # pathname.  Its result is not called COMMITTED until the installed name
        # is independently reopened and checked below.
        _link_child_no_replace(
            path.parent,
            anchor.parent_descriptor,
            temp_name,
            path.name,
        )
    except BaseException as exc:
        link_exception = exc

    try:
        if created is None:
            raise FileDriverError("verified staging inode is unavailable after hard-link intent")
        _verify_committed_canonical_path(
            anchor,
            expected_inode=created,
            expected_size=len(payload),
            expected_sha256=payload_sha,
        )
    except BaseException as verification_error:
        descriptor_closed = True
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                descriptor_closed = False
        try:
            cleaned = _cleanup_verified_staging(
                anchor,
                temp_name=temp_name,
                created=created,
            )
        except BaseException:
            cleaned = False
        try:
            anchor_closed = anchor.close()
        except BaseException:
            anchor_closed = False
        cause = link_exception if link_exception is not None else verification_error
        raise PublicationStateError(
            "canonical package exposure occurred or was attempted but commit state is unknown",
            publication_status="UNKNOWN_COMMIT",
            cleanup_pending=not (descriptor_closed and cleaned and anchor_closed),
        ) from cause

    cleanup_pending = False
    if descriptor is not None:
        try:
            os.close(descriptor)
        except BaseException:
            cleanup_pending = True
    try:
        staging_cleaned = _cleanup_verified_staging(
            anchor,
            temp_name=temp_name,
            created=created,
        )
    except BaseException:
        staging_cleaned = False
    if not staging_cleaned:
        cleanup_pending = True
    if anchor.parent_descriptor is not None:
        try:
            os.fsync(anchor.parent_descriptor)
        except BaseException:
            cleanup_pending = True
    try:
        anchor_closed = anchor.close()
    except BaseException:
        anchor_closed = False
    if not anchor_closed:
        cleanup_pending = True
    return (
        path,
        payload_sha,
        {
            "cleanup_pending": cleanup_pending,
            "canonical_path_verified": True,
            "directory_anchor_mode": (
                "review_only_unanchored_windows"
                if anchor.review_only_unanchored_windows
                else "posix_full_chain_dirfds"
            ),
            "link_exception_observed": link_exception is not None,
            "status": "COMMITTED",
            "threat_model": PUBLICATION_THREAT_MODEL,
        },
    )


def _execute_pinned_file_contract_review_core(
    runtime_root: Path,
    contract_relative_path: str,
    *,
    expected_contract_file_sha256: str,
    expected_contract_identity_sha256: str,
    expected_publication_relative_path: str,
    _allow_unanchored_windows_review: bool = False,
) -> dict[str, Any]:
    """Exercise the reviewed file core; production callers remain disabled below."""

    root = _validated_root(runtime_root)
    anchor = _prepare_publication(
        root,
        expected_publication_relative_path,
        allow_unanchored_windows_review=_allow_unanchored_windows_review,
    )
    try:
        result = _execute_after_publication_preflight(
            root,
            contract_relative_path,
            expected_contract_file_sha256=expected_contract_file_sha256,
            expected_contract_identity_sha256=expected_contract_identity_sha256,
            publication_anchor=anchor,
        )
    except BaseException as exc:
        if not anchor.close():
            raise PublicationStateError(
                "publication directory anchor could not be closed after failure",
                publication_status="PRECOMMIT_CLEANUP_FAILED",
                cleanup_pending=True,
            ) from exc
        raise
    if not anchor.close():
        raise PublicationStateError(
            "publication completed but its directory anchor could not be closed",
            publication_status="COMMITTED",
            cleanup_pending=True,
        )
    return result


def _execute_after_publication_preflight(
    root: Path,
    contract_relative_path: str,
    *,
    expected_contract_file_sha256: str,
    expected_contract_identity_sha256: str,
    publication_anchor: _PublicationAnchor,
) -> dict[str, Any]:
    contract_raw = _stable_read(
        root,
        contract_relative_path,
        expected_sha256=expected_contract_file_sha256,
        maximum_bytes=MAX_CONTRACT_BYTES,
        label="file driver contract",
    )
    contract = _validated_file_contract(
        load_canonical_json_bytes(contract_raw, label="file driver contract"),
        expected_contract_identity_sha256=expected_contract_identity_sha256,
    )
    if contract["publication"]["package_path"] != publication_anchor.relative_path:
        raise FileDriverError(
            "contract publication path differs from its independent preflight path"
        )
    producer = _load_frozen_producer()

    plan_record = contract["resample_plan"]
    plan_raw = _stable_read(
        root,
        plan_record["path"],
        expected_sha256=plan_record["file_sha256"],
        maximum_bytes=MAX_PLAN_BYTES,
        label="resample plan",
    )
    resample_plan = load_canonical_json_bytes(plan_raw, label="resample plan")
    for field in (
        "block_definition_sha256",
        "cross_bundle_scope_sha256",
        "resample_plan_sha256",
    ):
        if resample_plan.get(field) != plan_record[field]:
            raise FileDriverError(f"resample plan {field} differs from independent contract")
    block = resample_plan.get("block_definition")
    if (
        type(block) is not dict
        or block.get("validation_time_axis_sha256") != plan_record["validation_time_axis_sha256"]
    ):
        raise FileDriverError(
            "resample plan validation time axis differs from independent contract"
        )

    receipt_record = contract["artifact_receipt_manifest"]
    receipt_raw = _stable_read(
        root,
        receipt_record["path"],
        expected_sha256=receipt_record["file_sha256"],
        maximum_bytes=MAX_RECEIPT_MANIFEST_BYTES,
        label="external artifact receipt manifest",
    )
    receipt_manifest = load_canonical_json_bytes(
        receipt_raw, label="external artifact receipt manifest"
    )
    if (
        receipt_manifest.get("manifest_identity_sha256")
        != receipt_record["manifest_identity_sha256"]
    ):
        raise FileDriverError(
            "external receipt manifest identity differs from independent contract"
        )

    verifier_record = contract["artifact_verifier"]
    verifier_source = _stable_read(
        root,
        verifier_record["source_path"],
        expected_sha256=verifier_record["source_file_sha256"],
        maximum_bytes=MAX_VERIFIER_SOURCE_BYTES,
        label="artifact verifier source",
    )
    artifact_records = contract["artifacts"]
    replicate_count = _positive_int(resample_plan.get("replicate_count"), label="replicate count")
    if contract["batching"]["replicate_batch_size"] != replicate_count:
        raise FileDriverError(
            "replicate batching is disabled until it reproduces the monolithic package identity"
        )
    arguments = dict(contract["producer_arguments"])
    budget_count = len(
        producer.formal_budget_grid(
            arguments["ranking"],
            K_op=arguments["K_op"],
            deployable_capacity=arguments["deployable_capacity"],
        )
    )
    expected_package = contract["expected_package"]

    retained_small_input_bytes = (
        len(contract_raw) + len(plan_raw) + len(receipt_raw) + len(verifier_source)
    )
    artifact_sizes = [_preflight_artifact_sizes(root, record) for record in artifact_records]
    snapshot_capture_peak = _snapshot_capture_peak_bytes(
        artifact_sizes,
        retained_small_input_bytes=retained_small_input_bytes,
    )
    if snapshot_capture_peak > MAX_ESTIMATED_WORKING_SET_BYTES:
        raise FileDriverError("artifact snapshots exceed the fixed memory budget")

    # Each NPZ is captured exactly once into immutable bytes.  Header preflight and
    # NumPy loading subsequently consume those same bytes; no artifact path is reopened.
    artifact_snapshots = [
        _capture_artifact_snapshot(root, record, sizes=sizes)
        for record, sizes in zip(artifact_records, artifact_sizes, strict=True)
    ]
    estimated_peak = _estimate_peak_bytes(
        artifact_snapshots,
        replicate_count=replicate_count,
        budget_count=budget_count,
        seed_count=len(arguments["model_seeds"]),
        package_file_bytes=expected_package["package_file_bytes"],
        retained_small_input_bytes=retained_small_input_bytes,
    )
    if estimated_peak > MAX_ESTIMATED_WORKING_SET_BYTES:
        raise FileDriverError("estimated package construction exceeds the fixed memory budget")

    verifier = _load_verifier(
        verifier_source,
        expected_identity_sha256=verifier_record["implementation_identity_sha256"],
    )
    load_batch_size = contract["batching"]["coordinate_load_batch_size"]
    artifacts: list[dict[str, Any]] = []
    for start in range(0, len(artifact_records), load_batch_size):
        stop = min(start + load_batch_size, len(artifact_records))
        for index in range(start, stop):
            snapshot = artifact_snapshots[index]
            artifacts.append(_load_artifact(artifact_records[index], snapshot=snapshot))
            artifact_snapshots[index] = None  # type: ignore[assignment]
            del snapshot
    del artifact_snapshots

    expected_artifact_identities = {
        (record["k"], record["model_seed"]): record["artifact_identity_sha256"]
        for record in artifact_records
    }
    producer_contract = {
        **arguments,
        "artifact_receipt_manifest": receipt_manifest,
        "artifact_verifier": verifier,
        "expected_artifact_identities": expected_artifact_identities,
        "expected_artifact_receipt_manifest_sha256": receipt_record["manifest_identity_sha256"],
        "expected_artifact_verifier_identity_sha256": verifier_record[
            "implementation_identity_sha256"
        ],
        "expected_block_definition_sha256": plan_record["block_definition_sha256"],
        "expected_cross_bundle_scope_sha256": plan_record["cross_bundle_scope_sha256"],
        "expected_resample_plan_sha256": plan_record["resample_plan_sha256"],
        "expected_validation_time_axis_sha256": plan_record["validation_time_axis_sha256"],
        "resample_plan": resample_plan,
    }
    try:
        package = producer.build_validation_curve_resample_package(artifacts, **producer_contract)
    except producer.ResampleBundleError as exc:
        raise FileDriverError(f"reviewed producer rejected package inputs: {exc}") from exc
    package_raw = _bounded_canonical_json_bytes(
        package,
        maximum_bytes=expected_package["package_file_bytes"],
    )
    if len(package_raw) != expected_package["package_file_bytes"]:
        raise FileDriverError("constructed package byte length differs from its precommitment")
    bundle = package.get("bundle")
    evidence = package.get("construction_evidence")
    if type(bundle) is not dict or type(evidence) is not dict:
        raise FileDriverError("producer returned an incomplete package")
    if (
        bundle.get("bundle_identity_sha256") != expected_package["bundle_identity_sha256"]
        or evidence.get("evidence_identity_sha256")
        != expected_package["construction_evidence_identity_sha256"]
        or hashlib.sha256(package_raw).hexdigest() != expected_package["package_file_sha256"]
    ):
        raise FileDriverError(
            "constructed package differs from independently precommitted identities"
        )
    try:
        producer.verify_validation_curve_resample_package(
            package,
            artifacts,
            expected_bundle_identity_sha256=expected_package["bundle_identity_sha256"],
            expected_construction_evidence_identity_sha256=expected_package[
                "construction_evidence_identity_sha256"
            ],
            **producer_contract,
        )
    except producer.ResampleBundleError as exc:
        raise FileDriverError(f"reviewed producer package verification failed: {exc}") from exc
    path, package_file_sha, publication = _publish_canonical_package(
        publication_anchor,
        package_raw,
    )
    return {
        "bundle_identity_sha256": bundle["bundle_identity_sha256"],
        "construction_evidence_identity_sha256": evidence["evidence_identity_sha256"],
        "estimated_peak_working_set_bytes": estimated_peak,
        "network_access": False,
        "package_file_sha256": package_file_sha,
        "package_path": str(path),
        "publication": publication,
        "schema": FILE_DRIVER_RESULT_SCHEMA,
        "scientific_computation_started": True,
        "writes_performed": True,
    }


def execute_production_file_contract(*_args: object, **_kwargs: object) -> NoReturn:
    """Fail closed until the separate HPC runtime and configuration pins exist."""

    raise FileDriverError(
        "production execution is disabled until runtime, driver, verifier, and config pins "
        "are reviewed"
    )


def default_local_plan() -> dict[str, Any]:
    return {
        "bundle_built": False,
        "file_driver_candidate_implemented": True,
        "files_read": False,
        "network_access": False,
        "production_use_authorized": False,
        "scientific_computation_started": False,
        "writes_performed": False,
    }


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--production",
        action="store_true",
        help="Reserved; always fails closed until reviewed runtime/config pins exist.",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.production:
        execute_production_file_contract()
    print(canonical_json_bytes(default_local_plan()).decode("utf-8"))


if __name__ == "__main__":
    main()
