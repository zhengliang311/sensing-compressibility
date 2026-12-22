"""Guarded entry point for the Stage 2 raw-boundary uploader.

This trust leaf never imports Paramiko and never opens a connection.  It runs
only under the fixed isolated controller, verifies its own caller-pinned
identity, reads the caller-pinned uploader through a stable descriptor, seals
the reviewed repository files against Windows write/delete sharing, and
executes only the bytes already reviewed.  The uploader owns the single
Paramiko closure.

The certified Windows OS and controller startup foundation are an explicit
infrastructure trust root; this file does not claim that the Python DLL or the
standard library self-attests before execution.  That boundary and the pinned
third-party transport closure are recorded in the fixed runtime contract.
Formal upload remains unreachable until that contract is explicitly approved.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import stat
import sys
import types
from pathlib import Path

ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REVISION = ROOT / "scripts/revision"
BOOTSTRAP = REVISION / "bootstrap_stage2_pems_raw_boundary_upload.py"
UPLOADER = REVISION / "upload_stage2_pems_raw_boundary_to_hpc.py"
RUNTIME_CONTRACT = ROOT / "configs/stage2_pems_raw_upload_runtime_contract_v1.json"
RUNTIME_CONTRACT_SCHEMA = "stage2_pems_raw_upload_runtime_contract_v1"
RUNTIME_CONTRACT_SHA256 = "39d7a8a523e80dc566dd1048128341d7b5e0cc0c666411930bbcb8414c3d0cec"
CONTROLLER_PYTHON = Path(r"D:\miniconda3\python.exe")
CONTROLLER_PYTHON_BYTES = 105_288
CONTROLLER_PYTHON_SHA256 = "f77193cf0405ab440c39324bdb2f8864596321c1df888adbbe357f3d760f4716"
SECURE_BOOTSTRAP_SCHEMA = "stage2_pems_raw_upload_guarded_file_seal_bootstrap_v2"
CHUNK_BYTES = 1024 * 1024


class BootstrapError(RuntimeError):
    """The local byte-sealed entry contract is not exact."""


def _sha256(value: object, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise BootstrapError(f"{label} is not a lower-case SHA-256")
    return value


def _canonical_file(path: Path, label: str) -> Path:
    try:
        absolute = Path(os.path.abspath(path))
        resolved = path.resolve(strict=True)
        observed = os.lstat(absolute)
    except OSError:
        raise BootstrapError(f"{label} cannot be resolved") from None
    attributes = getattr(observed, "st_file_attributes", 0)
    reparse_attribute = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    if (
        os.path.normcase(str(absolute)) != os.path.normcase(str(resolved))
        or stat.S_ISLNK(observed.st_mode)
        or bool(attributes & reparse_attribute)
        or not stat.S_ISREG(observed.st_mode)
    ):
        raise BootstrapError(f"{label} is not a canonical regular file")
    return absolute


def _stable_bytes(
    path: Path,
    expected_sha256: str,
    *,
    expected_bytes: int | None = None,
) -> bytes:
    expected_sha256 = _sha256(expected_sha256, "expected file identity")
    canonical = _canonical_file(path, "reviewed bootstrap file")
    before = os.lstat(canonical)
    if expected_bytes is not None and before.st_size != expected_bytes:
        raise BootstrapError("reviewed bootstrap file byte count differs")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(canonical, flags)
    except OSError:
        raise BootstrapError("reviewed bootstrap file cannot be opened") from None
    chunks: list[bytes] = []
    digest = hashlib.sha256()
    total = 0
    try:
        opened = os.fstat(descriptor)
        identity = (before.st_dev, before.st_ino, before.st_size)
        if (
            not stat.S_ISREG(opened.st_mode)
            or (
                opened.st_dev,
                opened.st_ino,
                opened.st_size,
            )
            != identity
        ):
            raise BootstrapError("reviewed bootstrap file changed before reading")
        while True:
            chunk = os.read(descriptor, CHUNK_BYTES)
            if not chunk:
                break
            chunks.append(chunk)
            digest.update(chunk)
            total += len(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    final = os.lstat(canonical)
    if (
        (after.st_dev, after.st_ino, after.st_size) != identity
        or (final.st_dev, final.st_ino, final.st_size) != identity
        or stat.S_ISLNK(final.st_mode)
        or total != before.st_size
        or digest.hexdigest() != expected_sha256
    ):
        raise BootstrapError("reviewed bootstrap file identity differs")
    return b"".join(chunks)


def _open_seal_handle(path: Path) -> int:
    if os.name != "nt":
        raise BootstrapError("byte-sealed upload bootstrap requires Windows")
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
    handle = create_file(str(path), 0x00000080, 0x00000001, None, 3, 0x00200000, None)
    if handle is None or handle == ctypes.c_void_p(-1).value:
        raise BootstrapError("reviewed bootstrap file cannot be write/delete sealed")
    return int(handle)


def _close_handle(handle: int) -> None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = (ctypes.c_void_p,)
    close_handle.restype = ctypes.c_int
    if close_handle(ctypes.c_void_p(handle)) == 0:
        raise BootstrapError("reviewed bootstrap handle could not be closed")


def _verify_controller() -> None:
    if os.name != "nt":
        raise BootstrapError("upload bootstrap requires the reviewed Windows controller")
    try:
        observed = Path(sys.executable).resolve(strict=True)
        expected = CONTROLLER_PYTHON.resolve(strict=True)
    except OSError:
        raise BootstrapError("fixed controller executable cannot be resolved") from None
    if observed != expected:
        raise BootstrapError("upload bootstrap requires the fixed controller executable")
    _stable_bytes(
        expected,
        CONTROLLER_PYTHON_SHA256,
        expected_bytes=CONTROLLER_PYTHON_BYTES,
    )
    flags = sys.flags
    if not (
        flags.isolated == 1
        and flags.ignore_environment == 1
        and flags.no_site == 1
        and flags.no_user_site == 1
        and sys.dont_write_bytecode
    ):
        raise BootstrapError("upload bootstrap requires controller flags -I -B -S")


def _verify_import_path() -> None:
    root = ROOT.resolve(strict=True)
    for entry in sys.path:
        if not entry:
            raise BootstrapError("upload bootstrap import path contains the current directory")
        try:
            candidate = Path(entry).resolve(strict=True)
        except OSError:
            continue
        if candidate == root or root in candidate.parents:
            raise BootstrapError("upload bootstrap import path contains repository code")


def _load_runtime_contract() -> tuple[dict[str, object], bytes]:
    payload = _stable_bytes(RUNTIME_CONTRACT, RUNTIME_CONTRACT_SHA256)
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise BootstrapError("runtime contract is invalid JSON") from None
    if (
        not isinstance(value, dict)
        or value.get("schema") != RUNTIME_CONTRACT_SCHEMA
        or type(value.get("formal_upload_approved")) is not bool
    ):
        raise BootstrapError("runtime contract header differs")
    trust = value.get("infrastructure_trust_boundary")
    if (
        not isinstance(trust, dict)
        or trust.get("system_tool_self_attestation_claimed") is not False
    ):
        raise BootstrapError("runtime trust boundary differs")
    return value, payload


def _parse(argv: list[str] | None = None) -> tuple[argparse.Namespace, list[str]]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-bootstrap-sha256", required=True)
    parser.add_argument("--expected-uploader-sha256", required=True)
    parser.add_argument("uploader_args", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    uploader_args = list(args.uploader_args)
    if uploader_args[:1] == ["--"]:
        uploader_args.pop(0)
    return args, uploader_args


def _seal_close_outcome(
    result: int, uploader_args: list[str], close_failed: bool
) -> tuple[int, str | None]:
    if not close_failed:
        return result, None
    if result == 4 and "--upload" in uploader_args:
        return 4, "stage2_raw_upload_unknown_or_partial_seal_close_failed_no_retry"
    if result == 0 and "--upload" in uploader_args:
        return 4, "stage2_raw_upload_bootstrap_post_upload_seal_close_failed_no_retry"
    return 2, "stage2_raw_upload_bootstrap_failed:HandleClose"


def main(argv: list[str] | None = None) -> int:
    handles: list[int] = []
    uploader_args: list[str] = []
    result = 2
    try:
        args, uploader_args = _parse(argv)
        expected_bootstrap = _sha256(args.expected_bootstrap_sha256, "expected bootstrap identity")
        expected_uploader = _sha256(args.expected_uploader_sha256, "expected uploader identity")
        if globals().get("__stage2_upload_bootstrap_payload_sha256__") != expected_bootstrap:
            raise BootstrapError("bootstrap was not started from caller-pinned bytes")
        _verify_controller()
        _verify_import_path()
        if Path.cwd().resolve(strict=True) != ROOT.resolve(strict=True):
            raise BootstrapError("current directory is not the canonical repository")
        if _canonical_file(Path(__file__), "bootstrap") != BOOTSTRAP:
            raise BootstrapError("bootstrap path is not the fixed reviewed path")
        bootstrap_bytes = _stable_bytes(BOOTSTRAP, expected_bootstrap)
        runtime_contract, runtime_contract_bytes = _load_runtime_contract()
        if "--upload" in uploader_args and runtime_contract["formal_upload_approved"] is not True:
            raise BootstrapError("formal upload runtime contract is not approved")
        uploader_bytes = _stable_bytes(UPLOADER, expected_uploader)
        handles.append(_open_seal_handle(BOOTSTRAP))
        handles.append(_open_seal_handle(UPLOADER))
        handles.append(_open_seal_handle(RUNTIME_CONTRACT))
        if _stable_bytes(BOOTSTRAP, expected_bootstrap) != bootstrap_bytes:
            raise BootstrapError("bootstrap changed while sealing")
        if _stable_bytes(UPLOADER, expected_uploader) != uploader_bytes:
            raise BootstrapError("uploader changed while sealing")
        if _stable_bytes(RUNTIME_CONTRACT, RUNTIME_CONTRACT_SHA256) != runtime_contract_bytes:
            raise BootstrapError("runtime contract changed while sealing")

        module = types.ModuleType("__main__")
        module.__file__ = str(UPLOADER)
        module.__package__ = ""
        module.__dict__["__stage2_secure_upload_bootstrap__"] = {
            "schema": SECURE_BOOTSTRAP_SCHEMA,
            "bootstrap_sha256": expected_bootstrap,
            "uploader_sha256": expected_uploader,
            "controller_python_sha256": CONTROLLER_PYTHON_SHA256,
            "runtime_contract_sha256": RUNTIME_CONTRACT_SHA256,
        }
        previous_argv = sys.argv
        try:
            sys.argv = [str(UPLOADER), *uploader_args]
            exec(
                compile(uploader_bytes, str(UPLOADER), "exec", dont_inherit=True),
                module.__dict__,
            )
        finally:
            sys.argv = previous_argv
        result = 0
    except SystemExit as exc:
        result = int(exc.code or 0) if isinstance(exc.code, int | type(None)) else 2
    except BaseException as exc:
        print(
            f"stage2_raw_upload_bootstrap_failed:{type(exc).__name__}",
            file=sys.stderr,
            flush=True,
        )
        result = 2
    close_failed = False
    for handle in reversed(handles):
        try:
            _close_handle(handle)
        except BaseException:
            close_failed = True
    final_result, close_message = _seal_close_outcome(result, uploader_args, close_failed)
    if close_message is not None:
        print(close_message, file=sys.stderr, flush=True)
    return final_result


if __name__ == "__main__":
    raise SystemExit(main())
