"""One-round, first-failure diagnostic for the HPC host-key root helper.

The default mode is local-only.  Explicit ``--diagnose`` verifies this file,
the reviewed host-key collector v2, its controller and Paramiko closure, and
both outer SSH host keys.  It then sends the sudo password once through the
HPC channel to one fixed in-memory helper.  The helper follows the original
first-round command order and stops at the first failure.  Its stdout contains
only a bounded canonical diagnostic; it cannot create a candidate, reviewed
inventory, formal host-key evidence, or scientific result.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import math
import os
import re
import shlex
import stat
import sys
import threading
import time
import types
from collections.abc import Sequence
from pathlib import Path
from typing import Any, NoReturn

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REVISION = LOCAL_ROOT / "scripts/revision"
DIAGNOSTIC_PATH = REVISION / "diagnose_hpc_internal_hostkey_one_round_v1.py"
COLLECTOR_V2_PATH = REVISION / "collect_hpc_internal_hostkey_candidates_v2.py"
COLLECTOR_V2_SHA256 = "924818a446364bd9c77da2866e983c23df14ea5b10399e4f8e1b5a817e5edcf0"
V1_COLLECTOR_SHA256 = "bc23a03c7c49707573373de2e8cd239eff7870d11f07f07440cb3090bdba7e51"
CONTROLLER_PYTHON = Path(r"D:\miniconda3\python.exe")
CONTROLLER_PYTHON_BYTES = 105_288
CONTROLLER_PYTHON_SHA256 = "f77193cf0405ab440c39324bdb2f8864596321c1df888adbbe357f3d760f4716"
TRANSPORT_CLOSURE_SHA256 = "7fb1265012014765212183a549f7af8c0f221c31acf75746a070d758adf25b29"
OUTER_HOST_KEY_TYPE = "ssh-ed25519"
OUTER_HOST_KEY_SHA256 = {
    "gateway": "257b961fc4fe419da51800831827dd024f529c5ecb2e91f6537bfaee5bbaa2e5",
    "hpc": "9c461d38cbaa1213f500ae78f504e236942eec6fa6af7663d4538526370d4a01",
}
NODES = tuple(f"node{number:03d}" for number in range(1, 8))

SCHEMA = "hpc_internal_hostkey_one_round_diagnostic_v1"
HELPER_SCHEMA = "hpc_internal_hostkey_one_round_root_helper_v1"
EVENT = "hpc_internal_hostkey_one_round_diagnostic"
SECRET_ENV = "HPC_PASSWORD"
SECRET_ENV_NAMES = ("GPU2_PASSWORD", "HPC_PASSWORD")
MAX_SECRET_BYTES = 4096
MAX_HELPER_STDOUT_BYTES = 128 * 1024
MAX_HELPER_STDERR_BYTES = 64 * 1024
MAX_INLINE_STREAM_BYTES = 4096
COMMAND_TIMEOUT_SECONDS = 1800
CHANNEL_DEADLINE_SECONDS = 1800.0
STDIN_CLOSE_SECONDS = 5.0
SHUTDOWN_CHANNEL_SECONDS = 5.0
SHUTDOWN_HPC_SECONDS = 15.0
SHUTDOWN_GATEWAY_SECONDS = 25.0
SHUTDOWN_SEAL_SECONDS = 30.0
SCAN_MAX_DEPTH = 8
SCAN_MAX_TOTAL_BYTES = 1024 * 1024
SCAN_MAX_NODES = 4096
EXPECTED_OPERATION_COUNT = 32
HASH_RE = re.compile(r"[0-9a-f]{64}")


class DiagnosticError(RuntimeError):
    """A fixed local, transport, execution, or diagnostic contract failed."""


class ExecutionFailureError(DiagnosticError):
    """A fixed post-intent failure with no exception-derived text."""

    def __init__(
        self,
        primary: str,
        *,
        unknown_active: bool,
        secondary: Sequence[str] = (),
        command_channel_closed: bool,
    ) -> None:
        super().__init__("one-round diagnostic execution failed")
        self.primary = primary
        self.unknown_active = unknown_active
        self.secondary = tuple(secondary)
        self.command_channel_closed = command_channel_closed


class _AbortExecutionError(Exception):
    """Internal fixed-control-flow sentinel; never emitted."""


class _StdoutOnlyParser(argparse.ArgumentParser):
    def error(self, _message: str) -> NoReturn:
        raise DiagnosticError("command-line arguments differ")


# The fixed helper uses only the isolated Python standard library.  It never
# receives a credential: the verifier closes fd 0 before executing this source.
ROOT_HELPER_SOURCE = r"""import base64
import hashlib
import json
import os
import selectors
import subprocess
import sys
import time

SCHEMA = "hpc_internal_hostkey_one_round_root_helper_v1"
NODES = ("node001", "node002", "node003", "node004", "node005", "node006", "node007")
KNOWN_HOSTS = "/root/.ssh/known_hosts"
SYSTEM_KEY = "/etc/ssh/ssh_host_ed25519_key.pub"
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "LANG": "C"}
TOOL_LIMIT = 64 * 1024
KNOWN_LIMIT = 4 * 1024 * 1024
INLINE_LIMIT = 4096
JSON_LIMIT = 128 * 1024
TIMEOUT = 45
SSH_BASE = (
    "/usr/bin/ssh", "-n", "-T", "-F", "/dev/null",
    "-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
    "-o", "ConnectionAttempts=1", "-o", "StrictHostKeyChecking=yes",
    "-o", "HostKeyAlgorithms=ssh-ed25519",
    "-o", "UserKnownHostsFile=/root/.ssh/known_hosts",
    "-o", "GlobalKnownHostsFile=/dev/null", "-o", "UpdateHostKeys=no",
    "-o", "ControlMaster=no", "-o", "ControlPath=none",
    "-o", "ControlPersist=no", "-o", "PasswordAuthentication=no",
    "-o", "KbdInteractiveAuthentication=no", "-o", "IdentitiesOnly=yes",
    "-o", "VerifyHostKeyDNS=no", "-o", "CanonicalizeHostname=no",
    "-o", "ClearAllForwardings=yes", "-o", "PermitLocalCommand=no",
    "-o", "ForwardAgent=no", "--",
)
REMOTE_HOSTNAME = "/usr/bin/env -i PATH=/usr/bin:/bin LC_ALL=C LANG=C /usr/bin/hostname --short"
REMOTE_SYSTEM_KEY = (
    "/usr/bin/env -i PATH=/usr/bin:/bin LC_ALL=C LANG=C "
    "/usr/bin/cat -- /etc/ssh/ssh_host_ed25519_key.pub"
)
STAT = ("/usr/bin/stat", "--format=%d|%i|%s|%Y|%f|%u|%g", "--", KNOWN_HOSTS)
SHA = ("/usr/bin/sha256sum", "--", KNOWN_HOSTS)
CAT = ("/usr/bin/cat", "--", KNOWN_HOSTS)


def _node_commands(node):
    return (
        SSH_BASE + (node, REMOTE_HOSTNAME),
        ("/usr/bin/ssh-keygen", "-F", node, "-f", KNOWN_HOSTS),
        ("/usr/bin/ssh-keyscan", "-T", "10", "-t", "ed25519", node),
        SSH_BASE + (node, REMOTE_SYSTEM_KEY),
    )


def _plan():
    result = [
        (1, "known_hosts", None, "stat_before", STAT, TOOL_LIMIT),
        (2, "known_hosts", None, "sha256", SHA, TOOL_LIMIT),
        (3, "known_hosts", None, "cat", CAT, KNOWN_LIMIT),
    ]
    index = 4
    for node in NODES:
        commands = _node_commands(node)
        for operation, command in zip(
            ("hostname", "ssh_keygen", "ssh_keyscan", "system_public_key"),
            commands,
        ):
            result.append((index, "node", node, operation, command, TOOL_LIMIT))
            index += 1
    result.append((index, "known_hosts", None, "stat_after", STAT, TOOL_LIMIT))
    return tuple(result)


PLAN = _plan()
ALLOWED = frozenset(item[4] for item in PLAN)
EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
CURRENT = (0, "helper", None, "initialization")
COMPLETED = 0


def _stream_record(raw):
    if type(raw) is not bytes:
        raise RuntimeError("stream_type")
    included = len(raw) <= INLINE_LIMIT
    return {
        "bytes": len(raw),
        "content_b64": base64.b64encode(raw).decode("ascii") if included else None,
        "content_included": included,
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def _failure(
    item,
    failure_kind,
    failure_phase,
    returncode,
    stdout,
    stderr,
    cleanup_attempted,
    cleanup_confirmed,
    child_started,
    child_exit_confirmed,
    secondary_status,
):
    index, stage, node, operation, _argv, _limit = item
    return {
        "candidate_collected": False,
        "child_exit_confirmed": child_exit_confirmed,
        "child_started": child_started,
        "command_sequence_completed": False,
        "completed_operation_count": index - 1,
        "failure_kind": failure_kind,
        "failure_phase": failure_phase,
        "formal_hostkey_evidence": False,
        "node": node,
        "operation": operation,
        "operation_index": index,
        "own_child_cleanup_attempted": cleanup_attempted,
        "own_child_cleanup_confirmed": cleanup_confirmed,
        "read_only": True,
        "returncode": returncode,
        "schema": SCHEMA,
        "scientific_use": False,
        "secondary_status": secondary_status,
        "semantic_validation_performed": False,
        "stage": stage,
        "status": "operation_failed",
        "stderr": _stream_record(stderr),
        "stdout": _stream_record(stdout),
    }


def _cleanup(process):
    if process is None:
        return False, False, False
    try:
        returncode = process.poll()
    except BaseException:
        returncode = None
    if type(returncode) is int:
        return False, False, True
    attempted = True
    confirmed = False
    try:
        process.kill()
        process.wait(timeout=1)
    except BaseException:
        pass
    try:
        returncode = process.poll()
        confirmed = type(returncode) is int
    except BaseException:
        confirmed = False
    return attempted, confirmed, confirmed


def _run(item):
    index, stage, node, operation, argv, stdout_limit = item
    if (
        type(index) is not int
        or stage not in ("known_hosts", "node")
        or node not in (None,) + NODES
        or type(operation) is not str
        or type(argv) is not tuple
        or argv not in ALLOWED
        or not argv[0].startswith("/usr/bin/")
    ):
        raise RuntimeError("plan")
    process = None
    child_started = False
    selector = None
    streams = ()
    buffers = {}
    failure_kind = None
    failure_phase = "spawn"
    secondary_status = []
    returncode = None
    cleanup_attempted = False
    cleanup_confirmed = False
    child_exit_confirmed = False
    close_failed = False
    try:
        process = subprocess.Popen(
            argv,
            close_fds=True,
            env=ENV,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        child_started = True
        failure_phase = "capture"
        selector = selectors.DefaultSelector()
        streams = ((process.stdout, stdout_limit), (process.stderr, TOOL_LIMIT))
        buffers = {process.stdout: bytearray(), process.stderr: bytearray()}
        deadline = time.monotonic() + TIMEOUT
        for stream, limit in streams:
            if stream is None:
                raise RuntimeError("pipe")
            os.set_blocking(stream.fileno(), False)
            selector.register(stream, selectors.EVENT_READ, limit)
        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                failure_kind = "timeout"
                break
            for key, _mask in selector.select(min(remaining, 1.0)):
                chunk = os.read(key.fileobj.fileno(), 65536)
                if not chunk:
                    selector.unregister(key.fileobj)
                    continue
                buffer = buffers[key.fileobj]
                buffer.extend(chunk)
                if len(buffer) > key.data:
                    failure_kind = "stream_too_large"
                    break
            if failure_kind is not None:
                break
        if failure_kind is None:
            failure_phase = "wait"
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                failure_kind = "timeout"
            else:
                try:
                    returncode = process.wait(timeout=remaining)
                except subprocess.TimeoutExpired:
                    failure_kind = "timeout"
                if failure_kind is None and (
                    type(returncode) is not int or not -(2**31) <= returncode < 2**31
                ):
                    returncode = None
                    failure_kind = "returncode_invalid"
                elif failure_kind is None and returncode != 0:
                    failure_kind = "operation_nonzero"
                elif failure_kind is None:
                    child_exit_confirmed = True
    except BaseException:
        if failure_kind is None:
            failure_kind = "runner_exception"
    finally:
        if failure_kind is not None:
            (
                cleanup_attempted,
                cleanup_confirmed,
                child_exit_confirmed,
            ) = _cleanup(process)
            if child_started and not child_exit_confirmed:
                secondary_status.append("child_exit_unconfirmed")
        if selector is not None:
            try:
                selector.close()
            except BaseException:
                close_failed = True
        for stream, _limit in streams:
            if stream is not None:
                try:
                    stream.close()
                except BaseException:
                    close_failed = True
    stdout = bytes(buffers.get(getattr(process, "stdout", None), b""))
    stderr = bytes(buffers.get(getattr(process, "stderr", None), b""))
    if close_failed:
        if failure_kind is None:
            failure_kind = "stream_close_failure"
            failure_phase = "close"
        else:
            secondary_status.append("stream_close_failure")
    if failure_kind is None:
        return None
    return _failure(
        item,
        failure_kind,
        failure_phase,
        returncode,
        stdout,
        stderr,
        cleanup_attempted,
        cleanup_confirmed,
        child_started,
        child_exit_confirmed,
        secondary_status,
    )


def _emit(value):
    raw = json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    if len(raw) + 1 > JSON_LIMIT:
        raise RuntimeError("json")
    sys.stdout.buffer.write(raw + b"\n")
    sys.stdout.buffer.flush()


def main():
    global CURRENT, COMPLETED
    if len(PLAN) != 32 or len(ALLOWED) != 31:
        raise RuntimeError("plan")
    for item in PLAN:
        CURRENT = item[:4]
        failure = _run(item)
        if failure is not None:
            _emit(failure)
            return
        COMPLETED = item[0]
    CURRENT = (0, "helper", None, "finalize")
    _emit({
        "candidate_collected": False,
        "child_exit_confirmed": True,
        "child_started": True,
        "command_sequence_completed": True,
        "completed_operation_count": 32,
        "formal_hostkey_evidence": False,
        "read_only": True,
        "schema": SCHEMA,
        "scientific_use": False,
        "semantic_validation_performed": False,
        "status": "command_sequence_completed",
    })


try:
    main()
except BaseException:
    try:
        index, stage, node, operation = CURRENT
        item = (index, stage, node, operation, ("/usr/bin/false",), TOOL_LIMIT)
        value = _failure(
            item,
            "helper_internal_error",
            "helper",
            None,
            b"",
            b"",
            False,
            False,
            index != 0,
            False,
            ["child_exit_unconfirmed"] if index != 0 else [],
        )
        value["completed_operation_count"] = COMPLETED
        _emit(value)
    except BaseException:
        pass
"""

ROOT_HELPER_SOURCE_SHA256 = "38dd55dbb61aadc2c17bd13fdf625fea09695ebaf961441729a685038febbc67"
VERIFIER_SOURCE = (
    "import base64,hashlib,os,sys;"
    "\ntry: os.close(0)"
    "\nexcept OSError: pass"
    "\ntry:"
    "\n if len(sys.argv)!=3: raise ValueError()"
    "\n s=base64.b64decode(sys.argv[1].encode('ascii'),validate=True)"
    "\n if len(s)>32768 or hashlib.sha256(s).hexdigest()!=sys.argv[2]: raise ValueError()"
    "\nexcept BaseException: raise SystemExit(93)"
    "\nexec(compile(s,'<hpc-hostkey-one-round-diagnostic-v1>','exec',dont_inherit=True),"
    "{'__name__':'__main__','__helper_sha256__':sys.argv[2]})"
)
VERIFIER_SOURCE_SHA256 = "75a1143bb26350e3de2b0e861ba51857444e4013a1ba3662f436debea529b551"
ROOT_HELPER_SOURCE_BYTES = ROOT_HELPER_SOURCE.encode("utf-8")
ROOT_HELPER_SOURCE_B64 = base64.b64encode(ROOT_HELPER_SOURCE_BYTES).decode("ascii")
EXPECTED_COMMAND_ARGV = (
    "/usr/bin/sudo",
    "-S",
    "-p",
    "",
    "/usr/bin/env",
    "-i",
    "PATH=/usr/bin:/bin",
    "LC_ALL=C",
    "LANG=C",
    "/usr/bin/python3",
    "-I",
    "-B",
    "-S",
    "-c",
    VERIFIER_SOURCE,
    ROOT_HELPER_SOURCE_B64,
    ROOT_HELPER_SOURCE_SHA256,
)
EXPECTED_COMMAND = shlex.join(EXPECTED_COMMAND_ARGV)
EXPECTED_COMMAND_SHA256 = "3b58af1431851112e71902054b52b8cb79db3d5d6111bf2e68cbfb962d923153"
EXPECTED_COMMAND_ARGV_SHA256 = "c308d5652fec280feadff548e5e39c893a7a946dcd265572ba07098028dbff4d"
FAILURE_KINDS = frozenset(
    {
        "operation_nonzero",
        "timeout",
        "stream_too_large",
        "returncode_invalid",
        "runner_exception",
        "stream_close_failure",
        "helper_internal_error",
    }
)
HELPER_SECONDARY_STATUSES = ("child_exit_unconfirmed", "stream_close_failure")
KNOWN_HOSTS_OPERATIONS = frozenset({"stat_before", "sha256", "cat", "stat_after"})
NODE_OPERATIONS = ("hostname", "ssh_keygen", "ssh_keyscan", "system_public_key")


def _operation_descriptors() -> dict[int, tuple[str, str | None, str]]:
    result: dict[int, tuple[str, str | None, str]] = {
        1: ("known_hosts", None, "stat_before"),
        2: ("known_hosts", None, "sha256"),
        3: ("known_hosts", None, "cat"),
    }
    index = 4
    for node in NODES:
        for operation in NODE_OPERATIONS:
            result[index] = ("node", node, operation)
            index += 1
    result[index] = ("known_hosts", None, "stat_after")
    return result


OPERATION_DESCRIPTORS = _operation_descriptors()


def _canonical_bytes(value: object) -> bytes:
    try:
        return json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    except (TypeError, ValueError):
        raise DiagnosticError("value is not canonical JSON data") from None


def _require_sha256(value: object, label: str) -> str:
    if not isinstance(value, str) or HASH_RE.fullmatch(value) is None:
        raise DiagnosticError(f"{label} is not a lower-case SHA-256")
    return value


def _stable_file(path: Path, expected_sha256: str) -> bytes:
    expected_sha256 = _require_sha256(expected_sha256, "expected file identity")
    if path.is_symlink():
        raise DiagnosticError("reviewed local file is a symlink")
    try:
        resolved = path.resolve(strict=True)
    except OSError:
        raise DiagnosticError("reviewed local file is unavailable") from None
    lexical = Path(os.path.abspath(path))
    if os.path.normcase(str(resolved)) != os.path.normcase(str(lexical)):
        raise DiagnosticError("reviewed local file traverses a reparse point")
    try:
        descriptor = os.open(
            resolved,
            os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0),
        )
    except OSError:
        raise DiagnosticError("reviewed local file could not be opened") from None
    try:
        before = os.fstat(descriptor)
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    payload = b"".join(chunks)
    identity = (before.st_dev, before.st_ino, before.st_size)
    if (
        not stat.S_ISREG(before.st_mode)
        or (after.st_dev, after.st_ino, after.st_size) != identity
        or len(payload) != before.st_size
        or hashlib.sha256(payload).hexdigest() != expected_sha256
    ):
        raise DiagnosticError("reviewed local file identity differs")
    return payload


def _load_reviewed_runtime() -> tuple[
    types.ModuleType, types.ModuleType, types.ModuleType, type[Any]
]:
    source = _stable_file(COLLECTOR_V2_PATH, COLLECTOR_V2_SHA256)
    module = types.ModuleType("_one_round_diagnostic_reviewed_collector_v2")
    module.__file__ = str(COLLECTOR_V2_PATH)
    module.__package__ = ""
    previous = sys.modules.get(module.__name__)
    sys.modules[module.__name__] = module
    transport: types.ModuleType | None = None
    try:
        exec(compile(source, str(COLLECTOR_V2_PATH), "exec", dont_inherit=True), module.__dict__)
        if (
            getattr(module, "V1_COLLECTOR_SHA256", None) != V1_COLLECTOR_SHA256
            or getattr(module, "CONTROLLER_PYTHON", None) != CONTROLLER_PYTHON
            or getattr(module, "CONTROLLER_PYTHON_BYTES", None) != CONTROLLER_PYTHON_BYTES
            or getattr(module, "CONTROLLER_PYTHON_SHA256", None) != CONTROLLER_PYTHON_SHA256
            or getattr(module, "TRANSPORT_CLOSURE_SHA256", None) != TRANSPORT_CLOSURE_SHA256
            or getattr(module, "OUTER_HOST_KEY_TYPE", None) != OUTER_HOST_KEY_TYPE
            or getattr(module, "OUTER_HOST_KEY_SHA256", None) != OUTER_HOST_KEY_SHA256
        ):
            raise DiagnosticError("reviewed collector runtime pins differ")
        v1, transport, session_type = module._load_collection_runtime()
        if (
            not isinstance(v1, types.ModuleType)
            or not isinstance(transport, types.ModuleType)
            or not isinstance(session_type, type)
            or not callable(getattr(transport, "_close_session_best_effort", None))
        ):
            raise DiagnosticError("reviewed transport contract differs")
        return module, v1, transport, session_type
    except BaseException as exc:
        if transport is not None:
            try:
                transport._release_active_transport_seal()
            except BaseException:
                pass
        if type(exc) is DiagnosticError:
            raise
        raise DiagnosticError("reviewed diagnostic runtime could not be loaded") from None
    finally:
        if previous is None:
            sys.modules.pop(module.__name__, None)
        else:
            sys.modules[module.__name__] = previous


def _verify_embedded_contract() -> None:
    argv_raw = _canonical_bytes(list(EXPECTED_COMMAND_ARGV))
    if (
        hashlib.sha256(ROOT_HELPER_SOURCE_BYTES).hexdigest() != ROOT_HELPER_SOURCE_SHA256
        or hashlib.sha256(VERIFIER_SOURCE.encode("utf-8")).hexdigest() != VERIFIER_SOURCE_SHA256
        or hashlib.sha256(EXPECTED_COMMAND.encode("utf-8")).hexdigest() != EXPECTED_COMMAND_SHA256
        or hashlib.sha256(argv_raw).hexdigest() != EXPECTED_COMMAND_ARGV_SHA256
        or tuple(shlex.split(EXPECTED_COMMAND)) != EXPECTED_COMMAND_ARGV
        or len(ROOT_HELPER_SOURCE_BYTES) > 32_768
        or max(len(item.encode("utf-8")) for item in EXPECTED_COMMAND_ARGV) > 32_768
        or len(OPERATION_DESCRIPTORS) != EXPECTED_OPERATION_COUNT
        or any("\x00" in item or "\r" in item for item in EXPECTED_COMMAND_ARGV)
        or any("\n" in item for item in EXPECTED_COMMAND_ARGV[:14])
        or any("\n" in item for item in EXPECTED_COMMAND_ARGV[15:])
    ):
        raise DiagnosticError("embedded diagnostic helper identity differs")


def _read_secret_buffers() -> dict[str, bytearray]:
    result: dict[str, bytearray] = {}
    created: list[bytearray | None] = [None] * len(SECRET_ENV_NAMES)
    complete = False
    try:
        for index, name in enumerate(SECRET_ENV_NAMES):
            value = os.environ.get(name)
            if (
                type(value) is not str
                or not value
                or any(character in value for character in "\x00\r\n")
            ):
                raise DiagnosticError("required secret environment is absent or unsafe")
            secret = bytearray(value, "utf-8")
            created[index] = secret
            if not 0 < len(secret) <= MAX_SECRET_BYTES:
                raise DiagnosticError("required secret environment is absent or unsafe")
            result[name] = secret
        if len({id(value) for value in result.values()}) != len(SECRET_ENV_NAMES):
            raise DiagnosticError("required secret buffers alias")
        complete = True
        return result
    except DiagnosticError:
        raise
    except UnicodeEncodeError:
        raise DiagnosticError("required secret environment is absent or unsafe") from None
    except BaseException:
        raise DiagnosticError("required secret environment could not be read") from None
    finally:
        if not complete:
            for secret in created:
                _wipe_secret(secret)
            result.clear()


def _purge_secret_environment() -> None:
    try:
        for name in SECRET_ENV_NAMES:
            os.environ.pop(name, None)
    except BaseException:
        raise DiagnosticError("secret environment could not be removed") from None
    if any(name in os.environ for name in SECRET_ENV_NAMES):
        raise DiagnosticError("secret environment could not be removed")


def _wipe_secret(secret: bytearray | None) -> None:
    if secret is None:
        return
    try:
        for index in range(len(secret)):
            secret[index] = 0
        secret.clear()
    except BaseException:
        pass


def _wipe_secrets(secrets: dict[str, bytearray] | None) -> None:
    if secrets is None:
        return
    for secret in secrets.values():
        _wipe_secret(secret)
    secrets.clear()


def _secret_patterns(secret: bytearray, length: int) -> list[bytearray]:
    view = memoryview(secret)[:length]
    patterns: list[bytearray] = []
    created: list[bytearray] = []
    try:
        created.append(bytearray(view))
        created.append(bytearray(base64.b64encode(view)))
        created.append(bytearray(base64.b64encode(view).rstrip(b"=")))
        created.append(bytearray(base64.urlsafe_b64encode(view)))
        created.append(bytearray(base64.urlsafe_b64encode(view).rstrip(b"=")))
        created.append(bytearray(view.hex(), "ascii"))
        created.append(bytearray(view.hex().upper(), "ascii"))
        digest = bytearray(hashlib.sha256(view).digest())
        created.append(digest)
        created.append(bytearray(digest.hex(), "ascii"))
        created.append(bytearray(digest.hex().upper(), "ascii"))
        for candidate in created:
            if candidate and not any(candidate == prior for prior in patterns):
                patterns.append(candidate)
            else:
                _wipe_secret(candidate)
        return patterns
    except BaseException:
        for candidate in created:
            _wipe_secret(candidate)
        raise
    finally:
        view.release()


class _ScanPairs(list[tuple[str, Any]]):
    pass


def _scan_consume(budget: dict[str, int], *, byte_count: int, node_count: int = 1) -> None:
    budget["bytes"] += byte_count
    budget["nodes"] += node_count
    if budget["bytes"] > SCAN_MAX_TOTAL_BYTES or budget["nodes"] > SCAN_MAX_NODES:
        raise DiagnosticError("credential scan budget exceeded")


def _has_pattern(raw: bytes | bytearray, patterns: Sequence[bytearray]) -> bool:
    return any(raw.find(pattern) >= 0 for pattern in patterns)


def _decode_content_b64(value: str) -> list[bytearray]:
    try:
        encoded = value.encode("ascii")
    except UnicodeEncodeError:
        raise DiagnosticError("credential scan content encoding differs") from None
    if len(encoded) > SCAN_MAX_TOTAL_BYTES * 2:
        raise DiagnosticError("credential scan budget exceeded")
    padded = encoded + b"=" * (-len(encoded) % 4)
    results: list[bytearray] = []
    try:
        for altchars in (None, b"-_"):
            try:
                decoded = bytearray(base64.b64decode(padded, altchars=altchars, validate=True))
            except (binascii.Error, ValueError):
                continue
            if not any(decoded == prior for prior in results):
                results.append(decoded)
            else:
                _wipe_secret(decoded)
        if not results:
            raise DiagnosticError("credential scan content encoding differs")
        return results
    except BaseException:
        for decoded in results:
            _wipe_secret(decoded)
        raise


def _scan_json_value(
    value: object,
    patterns: Sequence[bytearray],
    budget: dict[str, int],
    depth: int,
) -> bool:
    if depth > SCAN_MAX_DEPTH:
        raise DiagnosticError("credential scan depth exceeded")
    _scan_consume(budget, byte_count=0)
    if isinstance(value, _ScanPairs):
        for key, nested in value:
            if type(key) is not str:
                raise DiagnosticError("credential scan JSON key differs")
            key_raw = key.encode("utf-8")
            _scan_consume(budget, byte_count=len(key_raw))
            if _has_pattern(key_raw, patterns):
                return True
            if key == "content_b64" and nested is not None:
                if type(nested) is not str:
                    raise DiagnosticError("credential scan content encoding differs")
                decoded_values = _decode_content_b64(nested)
                try:
                    for decoded in decoded_values:
                        if _scan_blob(decoded, patterns, budget, depth + 1, parse_json=True):
                            return True
                finally:
                    for decoded in decoded_values:
                        _wipe_secret(decoded)
            if _scan_json_value(nested, patterns, budget, depth + 1):
                return True
        return False
    if type(value) is list:
        return any(_scan_json_value(item, patterns, budget, depth + 1) for item in value)
    if type(value) is str:
        raw = value.encode("utf-8")
        _scan_consume(budget, byte_count=len(raw))
        return _has_pattern(raw, patterns)
    return False


def _scan_blob(
    raw: bytes | bytearray,
    patterns: Sequence[bytearray],
    budget: dict[str, int],
    depth: int,
    *,
    parse_json: bool,
    require_json: bool = False,
) -> bool:
    if depth > SCAN_MAX_DEPTH:
        raise DiagnosticError("credential scan depth exceeded")
    _scan_consume(budget, byte_count=len(raw))
    if _has_pattern(raw, patterns):
        return True
    if not parse_json:
        return False
    try:
        value = json.loads(
            bytes(raw).decode("utf-8"),
            object_pairs_hook=_ScanPairs,
            parse_constant=lambda _value: (_ for _ in ()).throw(ValueError()),
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        if require_json:
            raise DiagnosticError("credential scan helper envelope is not JSON") from None
        return False
    return _scan_json_value(value, patterns, budget, depth + 1)


def _scan_helper_envelope_for_secrets(
    stdout: bytes,
    stderr: bytes,
    secrets: dict[str, bytearray],
    lengths: dict[str, int],
) -> bool:
    if set(secrets) != set(SECRET_ENV_NAMES) or set(lengths) != set(SECRET_ENV_NAMES):
        raise DiagnosticError("credential scan inputs differ")
    patterns: list[bytearray] = []
    try:
        for name in SECRET_ENV_NAMES:
            patterns.extend(_secret_patterns(secrets[name], lengths[name]))
        budget = {"bytes": 0, "nodes": 0}
        if _scan_blob(stdout, patterns, budget, 0, parse_json=True, require_json=True):
            return True
        return _scan_blob(stderr, patterns, budget, 0, parse_json=True)
    finally:
        for pattern in patterns:
            _wipe_secret(pattern)


def _deadline_is_open(absolute_deadline: float) -> bool:
    if type(absolute_deadline) not in (int, float) or not math.isfinite(absolute_deadline):
        return False
    try:
        observed_at = time.monotonic()
        return bool(
            type(observed_at) in (int, float)
            and math.isfinite(observed_at)
            and observed_at < absolute_deadline
        )
    except BaseException:
        return False


def _invoke_before_deadline(
    callback: Any,
    absolute_deadline: float,
) -> tuple[str, object | None, float | None]:
    if type(absolute_deadline) not in (int, float) or not math.isfinite(absolute_deadline):
        return "expired_not_called", None, None
    try:
        observed_at = time.monotonic()
    except BaseException:
        return "clock_failed_not_called", None, None
    if (
        type(observed_at) not in (int, float)
        or not math.isfinite(observed_at)
        or observed_at >= absolute_deadline
    ):
        return "expired_not_called", None, None
    try:
        value = callback()
    except BaseException:
        return "callback_failed", None, None
    try:
        finished_at = time.monotonic()
        if (
            type(finished_at) not in (int, float)
            or not math.isfinite(finished_at)
            or finished_at >= absolute_deadline
        ):
            return "completed_after_deadline", value, None
    except BaseException:
        return "completion_clock_failed", value, None
    return "succeeded", value, finished_at


def _bounded_call(callback: Any, absolute_deadline: float) -> bool:
    if not _deadline_is_open(absolute_deadline):
        return False
    try:
        state_lock = threading.Lock()
    except BaseException:
        return False
    state: dict[str, object] = {
        "outcome": "not_started",
        "finished_at": None,
    }

    def invoke() -> None:
        outcome, _value, finished_at = _invoke_before_deadline(
            callback,
            absolute_deadline,
        )
        with state_lock:
            state["outcome"] = outcome
            state["finished_at"] = finished_at

    try:
        thread = threading.Thread(target=invoke, daemon=True)
        thread.start()
        if not _deadline_is_open(absolute_deadline):
            return False
        observed_at = time.monotonic()
        if type(observed_at) not in (int, float) or not math.isfinite(observed_at):
            return False
        remaining = absolute_deadline - observed_at
        if not math.isfinite(remaining):
            return False
        if remaining > 0:
            thread.join(remaining)
        alive = thread.is_alive()
        with state_lock:
            outcome = state["outcome"]
            finished_at = state["finished_at"]
    except BaseException:
        return False
    return (
        not alive
        and outcome == "succeeded"
        and type(finished_at) in (int, float)
        and finished_at <= absolute_deadline
    )


def _close_stream(stream: Any, absolute_deadline: float) -> bool:
    if stream is None:
        return False

    def close_and_confirm() -> None:
        stream.close()
        if getattr(stream, "closed", None) is not True:
            raise RuntimeError("stream close was not confirmed")

    return _bounded_call(close_and_confirm, absolute_deadline)


def _close_channel(channel: Any, absolute_deadline: float) -> bool:
    if channel is None:
        return False

    def close_and_confirm() -> None:
        channel.close()
        if getattr(channel, "closed", None) is not True:
            raise RuntimeError("channel close was not confirmed")

    return _bounded_call(close_and_confirm, absolute_deadline)


def _close_command_resources(
    stdin: Any,
    stdout: Any,
    stderr: Any,
    channel: Any,
    *,
    stdin_close_attempted: bool,
    stdin_close_confirmed: bool,
    absolute_deadline: float,
) -> tuple[bool, tuple[str, ...]]:
    secondary: list[str] = []
    streams_confirmed = True
    seen: list[object] = []
    for stream in (stdin, stdout, stderr):
        if stream is None or any(stream is prior for prior in seen):
            continue
        seen.append(stream)
        if stream is stdin and stdin_close_attempted:
            confirmed = stdin_close_confirmed
        else:
            confirmed = _close_stream(stream, absolute_deadline)
        streams_confirmed = streams_confirmed and confirmed
    if not streams_confirmed:
        secondary.append("command_stream_close_unconfirmed")
    channel_confirmed = _close_channel(channel, absolute_deadline)
    if not channel_confirmed:
        secondary.append("command_channel_close_unconfirmed")
    return streams_confirmed and channel_confirmed, tuple(secondary)


def _parallel_reads(stdout: Any, stderr: Any, deadline: float) -> tuple[bytes, bytes]:
    results: list[object] = [None, None]

    def read_one(index: int, stream: Any, limit: int) -> None:
        outcome, value, _finished_at = _invoke_before_deadline(
            lambda: stream.read(limit + 1),
            deadline,
        )
        if outcome == "succeeded":
            results[index] = value
        else:
            results[index] = DiagnosticError("root helper channel read failed")

    try:
        threads = (
            threading.Thread(
                target=read_one,
                args=(0, stdout, MAX_HELPER_STDOUT_BYTES),
                daemon=True,
            ),
            threading.Thread(
                target=read_one,
                args=(1, stderr, MAX_HELPER_STDERR_BYTES),
                daemon=True,
            ),
        )
        for thread in threads:
            thread.start()
        for thread in threads:
            observed_at = time.monotonic()
            if type(observed_at) not in (int, float) or not math.isfinite(observed_at):
                raise RuntimeError("channel clock differs")
            remaining = deadline - observed_at
            if remaining > 0:
                thread.join(remaining)
        alive = [thread.is_alive() for thread in threads]
    except BaseException:
        raise DiagnosticError("root helper channel orchestration failed") from None
    if any(alive):
        raise DiagnosticError("root helper channel deadline exceeded")
    if any(isinstance(item, BaseException) for item in results):
        raise DiagnosticError("root helper channel read failed")
    stdout_raw, stderr_raw = results
    if type(stdout_raw) is not bytes or type(stderr_raw) is not bytes:
        raise DiagnosticError("root helper channel stream type differs")
    if len(stdout_raw) > MAX_HELPER_STDOUT_BYTES or len(stderr_raw) > MAX_HELPER_STDERR_BYTES:
        raise DiagnosticError("root helper channel stream is too large")
    return stdout_raw, stderr_raw


def _exit_status(channel: Any, deadline: float) -> int:
    result: list[object] = [None]

    def receive() -> None:
        outcome, value, _finished_at = _invoke_before_deadline(
            lambda: channel.recv_exit_status(),
            deadline,
        )
        if outcome == "succeeded":
            result[0] = value
        else:
            result[0] = DiagnosticError("root helper exit status failed")

    try:
        thread = threading.Thread(target=receive, daemon=True)
        thread.start()
        observed_at = time.monotonic()
        if type(observed_at) not in (int, float) or not math.isfinite(observed_at):
            raise RuntimeError("channel clock differs")
        remaining = deadline - observed_at
        if remaining > 0:
            thread.join(remaining)
        alive = thread.is_alive()
    except BaseException:
        raise DiagnosticError("root helper exit status orchestration failed") from None
    if alive:
        raise DiagnosticError("root helper exit status deadline exceeded")
    returncode = result[0]
    if isinstance(returncode, BaseException):
        raise DiagnosticError("root helper exit status failed")
    if type(returncode) is not int or not -(2**31) <= returncode < 2**31:
        raise DiagnosticError("root helper exit status differs")
    return returncode


def execute_single_helper(
    hpc: Any,
    secrets: dict[str, bytearray],
    *,
    attempts: dict[str, int] | None = None,
    lifecycle: dict[str, Any] | None = None,
) -> tuple[bytes, bytes, int, bool]:
    stdin: Any | None = None
    stdout: Any | None = None
    stderr: Any | None = None
    channel: Any | None = None
    stdin_close_attempted = False
    stdin_close_confirmed = False
    primary: str | None = None
    primary_unknown = False
    secondary: list[str] = []
    pre_intent_error: DiagnosticError | None = None
    exec_intent = False
    stdout_raw = b""
    stderr_raw = b""
    returncode = 0
    lengths: dict[str, int] = {}

    def fail(code: str, *, unknown: bool) -> NoReturn:
        nonlocal primary, primary_unknown
        if primary is None:
            primary = code
            primary_unknown = unknown
        raise _AbortExecutionError()

    try:
        if type(secrets) is not dict or set(secrets) != set(SECRET_ENV_NAMES):
            raise DiagnosticError("required secret buffers differ")
        for name in SECRET_ENV_NAMES:
            secret = secrets[name]
            if (
                type(secret) is not bytearray
                or not 0 < len(secret) <= MAX_SECRET_BYTES
                or any(byte in secret for byte in (0x00, 0x0A, 0x0D))
            ):
                raise DiagnosticError("required secret buffer is absent or unsafe")
            lengths[name] = len(secret)
        _verify_embedded_contract()
        if attempts is not None:
            attempts["exec_command_attempt_count"] = 1
        exec_intent = True
        if lifecycle is not None:
            lifecycle["exec_intent"] = True
        try:
            returned = hpc.exec_command(EXPECTED_COMMAND, timeout=COMMAND_TIMEOUT_SECONDS)
        except BaseException:
            fail("exec_command_ambiguous", unknown=True)
        if type(returned) is not tuple or len(returned) != 3:
            fail("command_channel_contract_ambiguous", unknown=True)
        stdin, stdout, stderr = returned
        if stdin is stdout or stdin is stderr or stdout is stderr:
            fail("command_channel_contract_ambiguous", unknown=True)
        try:
            channel = stdin.channel
            if stdout.channel is not channel or stderr.channel is not channel:
                fail("command_channel_contract_ambiguous", unknown=True)
        except _AbortExecutionError:
            raise
        except BaseException:
            fail("command_channel_contract_ambiguous", unknown=True)
        sudo_secret = secrets[SECRET_ENV]
        try:
            sudo_secret.append(0x0A)
            if attempts is not None:
                attempts["stdin_write_attempt_count"] = 1
            if stdin.write(sudo_secret) is not None:
                fail("sudo_stdin_write_ambiguous", unknown=True)
        except _AbortExecutionError:
            raise
        except BaseException:
            fail("sudo_stdin_write_ambiguous", unknown=True)
        try:
            stdin.flush()
        except BaseException:
            fail("sudo_stdin_flush_ambiguous", unknown=True)
        stdin_close_attempted = True
        stdin_close_confirmed = _close_stream(
            stdin,
            time.monotonic() + STDIN_CLOSE_SECONDS,
        )
        if not stdin_close_confirmed:
            fail("sudo_stdin_close_ambiguous", unknown=True)
        deadline = time.monotonic() + CHANNEL_DEADLINE_SECONDS
        try:
            stdout_raw, stderr_raw = _parallel_reads(stdout, stderr, deadline)
        except DiagnosticError:
            fail("helper_stream_read_ambiguous", unknown=True)
        try:
            returncode = _exit_status(channel, deadline)
        except DiagnosticError:
            fail("helper_exit_status_ambiguous", unknown=True)
        try:
            reflected = _scan_helper_envelope_for_secrets(
                stdout_raw,
                stderr_raw,
                secrets,
                lengths,
            )
        except DiagnosticError:
            fail("credential_scan_incomplete", unknown=True)
        if reflected:
            helper_state_safe = False
            try:
                helper = _parse_helper_diagnostic(stdout_raw)
                helper_state_safe = returncode == 0 and not (
                    helper["child_started"] and not helper["child_exit_confirmed"]
                )
            except DiagnosticError:
                pass
            fail("credential_material_detected", unknown=not helper_state_safe)
    except _AbortExecutionError:
        pass
    except DiagnosticError as exc:
        if exec_intent:
            if primary is None:
                primary = "execution_contract_ambiguous"
                primary_unknown = True
        else:
            pre_intent_error = exc
    except BaseException:
        if exec_intent:
            if primary is None:
                primary = "execution_internal_ambiguous"
                primary_unknown = True
        else:
            pre_intent_error = DiagnosticError("local execution preparation failed")
    finally:
        command_closed = not exec_intent
        close_secondary: tuple[str, ...] = ()
        try:
            if exec_intent:
                shutdown_started = time.monotonic()
                if lifecycle is not None:
                    lifecycle["shutdown_started"] = shutdown_started
                command_closed, close_secondary = _close_command_resources(
                    stdin,
                    stdout,
                    stderr,
                    channel,
                    stdin_close_attempted=stdin_close_attempted,
                    stdin_close_confirmed=stdin_close_confirmed,
                    absolute_deadline=shutdown_started + SHUTDOWN_CHANNEL_SECONDS,
                )
                secondary.extend(item for item in close_secondary if item not in secondary)
                if not command_closed:
                    primary_unknown = True
                    if primary is None:
                        primary = "command_channel_close_ambiguous"
        except BaseException:
            command_closed = False
            if "command_close_orchestration_ambiguous" not in secondary:
                secondary.append("command_close_orchestration_ambiguous")
            if exec_intent:
                primary_unknown = True
                if primary is None:
                    primary = "command_channel_close_ambiguous"
        finally:
            _wipe_secrets(secrets)
            if lifecycle is not None:
                lifecycle["command_channel_closed"] = command_closed
    if pre_intent_error is not None:
        raise pre_intent_error
    if primary is not None:
        raise ExecutionFailureError(
            primary,
            unknown_active=primary_unknown,
            secondary=secondary,
            command_channel_closed=command_closed,
        )
    return stdout_raw, stderr_raw, returncode, command_closed


def _close_client(client: Any, absolute_deadline: float) -> bool:
    if client is None:
        return False

    def close_and_confirm() -> None:
        client.close()
        transport = client.get_transport()
        if transport is not None and transport.is_active() is not False:
            raise RuntimeError("client transport closure was not confirmed")

    return _bounded_call(close_and_confirm, absolute_deadline)


def _shutdown_outer_transports(
    *,
    hpc_clients: Sequence[Any],
    gateway_clients: Sequence[Any],
    transport: types.ModuleType,
    lifecycle: dict[str, Any],
) -> dict[str, bool]:
    command_closed = False
    identity_complete = False
    hpc_closed = False
    gateway_closed = False
    seal_released = False
    try:
        command_closed = lifecycle.get("command_channel_closed") is True
        identity_complete = lifecycle.get("identity_complete") is True
        started = lifecycle.get("shutdown_started")
        if type(started) not in (int, float) or not math.isfinite(started):
            started = time.monotonic()
            if not math.isfinite(started):
                raise RuntimeError("shutdown clock differs")
            lifecycle["shutdown_started"] = started
    except BaseException:
        return {
            "command_channel_closed": command_closed,
            "identity_complete": identity_complete,
            "hpc_closed": False,
            "gateway_closed": False,
            "seal_released": False,
        }
    results: dict[int, bool] = {}
    hpc_results: list[bool] = []
    for client in hpc_clients:
        identity = id(client)
        if identity not in results:
            try:
                results[identity] = _close_client(
                    client,
                    started + SHUTDOWN_HPC_SECONDS,
                )
            except BaseException:
                results[identity] = False
        hpc_results.append(results[identity])
    gateway_results: list[bool] = []
    for client in gateway_clients:
        identity = id(client)
        if identity not in results:
            try:
                results[identity] = _close_client(
                    client,
                    started + SHUTDOWN_GATEWAY_SECONDS,
                )
            except BaseException:
                results[identity] = False
        gateway_results.append(results[identity])
    hpc_closed = bool(hpc_results) and all(hpc_results)
    gateway_closed = bool(gateway_results) and all(gateway_results)
    if identity_complete and command_closed and hpc_closed and gateway_closed:
        try:
            release = getattr(transport, "_release_active_transport_seal", None)
            if callable(release):
                seal_released = _bounded_call(release, started + SHUTDOWN_SEAL_SECONDS)
        except BaseException:
            seal_released = False
    return {
        "command_channel_closed": command_closed,
        "identity_complete": identity_complete,
        "hpc_closed": hpc_closed,
        "gateway_closed": gateway_closed,
        "seal_released": seal_released,
    }


def _strict_json_line(raw: bytes) -> dict[str, Any]:
    if type(raw) is not bytes or not raw.endswith(b"\n") or raw.count(b"\n") != 1:
        raise DiagnosticError("root helper stdout is not one canonical JSON line")
    payload = raw[:-1]

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if key in result:
                raise DiagnosticError("root helper stdout has duplicate JSON keys")
            result[key] = value
        return result

    try:
        value = json.loads(
            payload.decode("utf-8"),
            object_pairs_hook=pairs,
            parse_constant=lambda _value: (_ for _ in ()).throw(ValueError()),
        )
    except DiagnosticError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        raise DiagnosticError("root helper stdout is not strict JSON") from None
    if type(value) is not dict or _canonical_bytes(value) != payload:
        raise DiagnosticError("root helper stdout is not exact canonical JSON")
    return value


def _exact_dict(value: object, keys: set[str], label: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        raise DiagnosticError(f"{label} schema differs")
    return value


def _decode_stream_record(value: object, label: str, *, limit: int) -> dict[str, Any]:
    record = _exact_dict(
        value,
        {"bytes", "content_b64", "content_included", "sha256"},
        label,
    )
    size = record["bytes"]
    included = record["content_included"]
    digest = _require_sha256(record["sha256"], label + " sha256")
    if type(size) is not int or not 0 <= size <= limit:
        raise DiagnosticError(f"{label} byte count differs")
    if type(included) is not bool or included is not (size <= MAX_INLINE_STREAM_BYTES):
        raise DiagnosticError(f"{label} inclusion flag differs")
    content = record["content_b64"]
    if not included:
        if content is not None:
            raise DiagnosticError(f"{label} content differs")
        return dict(record)
    if type(content) is not str:
        raise DiagnosticError(f"{label} content differs")
    try:
        raw = base64.b64decode(content, validate=True)
    except binascii.Error:
        raise DiagnosticError(f"{label} content differs") from None
    if (
        base64.b64encode(raw).decode("ascii") != content
        or len(raw) != size
        or hashlib.sha256(raw).hexdigest() != digest
    ):
        raise DiagnosticError(f"{label} content differs")
    return dict(record)


def _parse_helper_diagnostic(raw: bytes) -> dict[str, Any]:
    value = _strict_json_line(raw)
    common = {
        "candidate_collected",
        "child_exit_confirmed",
        "child_started",
        "command_sequence_completed",
        "completed_operation_count",
        "formal_hostkey_evidence",
        "read_only",
        "schema",
        "scientific_use",
        "semantic_validation_performed",
        "status",
    }
    status = value.get("status")
    if status == "command_sequence_completed":
        record = _exact_dict(value, common, "root helper command sequence completion")
        if (
            record["schema"] != HELPER_SCHEMA
            or record["candidate_collected"] is not False
            or record["child_exit_confirmed"] is not True
            or record["child_started"] is not True
            or record["command_sequence_completed"] is not True
            or record["formal_hostkey_evidence"] is not False
            or record["read_only"] is not True
            or record["scientific_use"] is not False
            or record["semantic_validation_performed"] is not False
            or type(record["completed_operation_count"]) is not int
            or record["completed_operation_count"] != EXPECTED_OPERATION_COUNT
        ):
            raise DiagnosticError("root helper command sequence completion differs")
        return dict(record)
    failure_keys = common | {
        "failure_kind",
        "failure_phase",
        "node",
        "operation",
        "operation_index",
        "own_child_cleanup_attempted",
        "own_child_cleanup_confirmed",
        "returncode",
        "secondary_status",
        "stage",
        "stderr",
        "stdout",
    }
    record = _exact_dict(value, failure_keys, "root helper diagnostic failure")
    index = record["operation_index"]
    if type(index) is not int:
        raise DiagnosticError("root helper operation index differs")
    if index == 0:
        expected = ("helper", None, "initialization")
        if record["operation"] == "finalize":
            expected = ("helper", None, "finalize")
    else:
        expected = OPERATION_DESCRIPTORS.get(index)
    failure_kind = record["failure_kind"]
    completed = record["completed_operation_count"]
    cleanup_attempted = record["own_child_cleanup_attempted"]
    cleanup_confirmed = record["own_child_cleanup_confirmed"]
    child_exit_confirmed = record["child_exit_confirmed"]
    child_started = record["child_started"]
    secondary_status = record["secondary_status"]
    failure_phase = record["failure_phase"]
    if (
        record["schema"] != HELPER_SCHEMA
        or record["status"] != "operation_failed"
        or record["candidate_collected"] is not False
        or type(child_exit_confirmed) is not bool
        or type(child_started) is not bool
        or record["command_sequence_completed"] is not False
        or record["formal_hostkey_evidence"] is not False
        or record["read_only"] is not True
        or record["scientific_use"] is not False
        or record["semantic_validation_performed"] is not False
        or expected is None
        or (record["stage"], record["node"], record["operation"]) != expected
        or type(failure_kind) is not str
        or failure_kind not in FAILURE_KINDS
        or type(failure_phase) is not str
        or failure_phase not in {"spawn", "capture", "wait", "close", "helper"}
        or type(completed) is not int
        or not 0 <= completed <= EXPECTED_OPERATION_COUNT
        or type(cleanup_attempted) is not bool
        or type(cleanup_confirmed) is not bool
        or (cleanup_confirmed and not cleanup_attempted)
        or (cleanup_confirmed and not child_exit_confirmed)
        or type(secondary_status) is not list
        or len(secondary_status) > len(HELPER_SECONDARY_STATUSES)
        or any(type(item) is not str for item in secondary_status)
        or secondary_status
        != [item for item in HELPER_SECONDARY_STATUSES if item in secondary_status]
        or len(set(secondary_status)) != len(secondary_status)
        or (
            ("child_exit_unconfirmed" in secondary_status)
            is not (child_started and not child_exit_confirmed)
        )
    ):
        raise DiagnosticError("root helper diagnostic failure differs")
    expected_completed = (
        EXPECTED_OPERATION_COUNT
        if index == 0 and record["operation"] == "finalize"
        else max(0, index - 1)
    )
    if completed != expected_completed or (index == 0 and failure_kind != "helper_internal_error"):
        raise DiagnosticError("root helper completed operation count differs")
    returncode = record["returncode"]
    if returncode is not None and (
        type(returncode) is not int or not -(2**31) <= returncode < 2**31
    ):
        raise DiagnosticError("root helper operation return code differs")
    settle = (cleanup_attempted, cleanup_confirmed, child_exit_confirmed)
    active_settles = {
        (False, False, True),
        (True, True, True),
        (True, False, False),
    }
    expected_phase = {
        "operation_nonzero": {"wait"},
        "timeout": {"capture", "wait"},
        "stream_too_large": {"capture"},
        "returncode_invalid": {"wait"},
        "runner_exception": {"spawn", "capture", "wait"},
        "stream_close_failure": {"close"},
        "helper_internal_error": {"helper"},
    }[failure_kind]
    state_valid = failure_phase in expected_phase
    if failure_kind == "operation_nonzero":
        state_valid = state_valid and (
            type(returncode) is int
            and returncode != 0
            and child_started
            and settle == (False, False, True)
        )
    elif failure_kind in {"timeout", "stream_too_large", "returncode_invalid"}:
        state_valid = (
            state_valid and returncode is None and child_started and settle in active_settles
        )
    elif failure_kind == "runner_exception":
        if failure_phase == "spawn":
            state_valid = state_valid and (
                returncode is None
                and not child_started
                and settle == (False, False, False)
                and secondary_status == []
            )
        else:
            state_valid = (
                state_valid and returncode is None and child_started and settle in active_settles
            )
    elif failure_kind == "stream_close_failure":
        state_valid = state_valid and (
            returncode == 0
            and child_started
            and settle == (False, False, True)
            and "stream_close_failure" not in secondary_status
        )
    else:
        state_valid = state_valid and (
            returncode is None
            and child_started is (index != 0)
            and not child_exit_confirmed
            and not cleanup_attempted
            and not cleanup_confirmed
            and secondary_status == (["child_exit_unconfirmed"] if child_started else [])
        )
    if not state_valid:
        raise DiagnosticError("root helper failure state is unreachable")
    stdout_limit = 4 * 1024 * 1024 if record["operation"] == "cat" else 64 * 1024
    overshoot = 64 * 1024 if failure_kind == "stream_too_large" else 0
    stdout_record = _decode_stream_record(
        record["stdout"],
        "root helper operation stdout",
        limit=stdout_limit + overshoot,
    )
    stderr_record = _decode_stream_record(
        record["stderr"],
        "root helper operation stderr",
        limit=64 * 1024 + overshoot,
    )
    if failure_kind == "helper_internal_error" and (
        stdout_record["bytes"] != 0 or stderr_record["bytes"] != 0
    ):
        raise DiagnosticError("root helper internal-error streams differ")
    return dict(record)


def _outer_stream_record(raw: bytes) -> dict[str, Any]:
    included = len(raw) <= MAX_INLINE_STREAM_BYTES
    return {
        "bytes": len(raw),
        "content_b64": base64.b64encode(raw).decode("ascii") if included else None,
        "content_included": included,
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def interpret_helper_result(stdout: bytes, stderr: bytes, returncode: int) -> dict[str, Any]:
    result: dict[str, Any] = {
        "outer_helper_returncode": returncode,
        "outer_stderr": _outer_stream_record(stderr),
        "outer_stdout": {
            "bytes": len(stdout),
            "sha256": hashlib.sha256(stdout).hexdigest(),
        },
    }
    try:
        helper = _parse_helper_diagnostic(stdout)
    except DiagnosticError:
        result.update(
            {
                "result_kind": "unknown_active",
                "classification": "helper_stdout_not_canonical_diagnostic",
                "helper_diagnostic": None,
            }
        )
        return result
    result["helper_diagnostic"] = helper
    if type(returncode) is not int or returncode != 0:
        classification = "outer_returncode_conflicts_with_helper_diagnostic"
        result_kind = "unknown_active"
    elif helper["child_started"] and not helper["child_exit_confirmed"]:
        classification = "helper_child_exit_unconfirmed"
        result_kind = "unknown_active"
    elif helper["status"] == "command_sequence_completed":
        if stderr == b"":
            classification = "command_sequence_completed_without_semantic_validation"
        else:
            classification = "command_sequence_completed_with_outer_stderr"
        result_kind = "diagnostic_result"
    elif stderr != b"":
        classification = "operation_failure_with_outer_stderr"
        result_kind = "diagnostic_result"
    else:
        classification = "operation_failure"
        result_kind = "diagnostic_result"
    result["classification"] = classification
    result["result_kind"] = result_kind
    return result


def _base_payload(self_sha256: str | None) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "event": EVENT,
        "diagnostic_sha256": self_sha256,
        "collector_v2_sha256": COLLECTOR_V2_SHA256,
        "root_helper_sha256": ROOT_HELPER_SOURCE_SHA256,
        "command_sha256": EXPECTED_COMMAND_SHA256,
        "diagnostic_only": True,
        "connection_attempted": False,
        "connection_opened": False,
        "outer_transport_verified": False,
        "outer_client_identity_complete": False,
        "secret_environment_removed": False,
        "secret_buffer_wipe_attempted": False,
        "exec_command_attempt_count": 0,
        "stdin_write_attempt_count": 0,
        "command_channel_closed": False,
        "hpc_closed": False,
        "gateway_closed": False,
        "transport_seal_released": False,
        "transport_closed": False,
        "retry_allowed": False,
        "retry_performed": False,
        "candidate_collected": False,
        "reviewed_inventory_written": False,
        "formal_hostkey_evidence": False,
        "scientific_use": False,
        "remote_project_file_write_performed": False,
    }


def _parser() -> argparse.ArgumentParser:
    parser = _StdoutOnlyParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--diagnose", action="store_true")
    parser.add_argument("--expected-diagnostic-sha256")
    return parser


def run(argv: Sequence[str] | None = None) -> int:
    try:
        args = _parser().parse_args(argv)
    except DiagnosticError:
        payload = _base_payload(None)
        payload["event"] = EVENT + "_blocked"
        payload["reason"] = "command-line arguments differ"
        print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
        return 2
    if not args.diagnose:
        payload = _base_payload(None)
        payload["event"] = EVENT + "_local_plan"
        print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
        return 0

    payload = _base_payload(None)
    transport: types.ModuleType | None = None
    session: Any | None = None
    secret_buffers: dict[str, bytearray] | None = None
    diagnostic: dict[str, Any] | None = None
    primary: str | None = None
    unknown_active = False
    secondary: list[str] = []
    attempts = {"exec_command_attempt_count": 0, "stdin_write_attempt_count": 0}
    lifecycle: dict[str, Any] = {
        "exec_intent": False,
        "command_channel_closed": True,
    }
    hpc_clients: list[Any] = []
    gateway_clients: list[Any] = []
    client_identity_complete = True

    def record_primary(code: str, *, unknown: bool) -> None:
        nonlocal primary, unknown_active
        if primary is None:
            primary = code
        unknown_active = unknown_active or unknown

    def record_secondary(code: str, *, unknown: bool = False) -> None:
        nonlocal unknown_active
        if code not in secondary:
            secondary.append(code)
        unknown_active = unknown_active or unknown

    def remember_client(collection: list[Any], client: Any, label: str) -> None:
        nonlocal client_identity_complete
        if client is None:
            client_identity_complete = False
            record_secondary(label + "_client_identity_unavailable", unknown=True)
            return
        if all(client is not prior for prior in collection):
            if collection:
                client_identity_complete = False
                record_secondary(label + "_client_replaced", unknown=True)
            collection.append(client)

    def remember_session_clients() -> None:
        nonlocal client_identity_complete
        if session is None:
            return
        try:
            remember_client(hpc_clients, getattr(session, "hpc", None), "hpc")
        except BaseException:
            client_identity_complete = False
            record_secondary("hpc_client_identity_unavailable", unknown=True)
        try:
            remember_client(
                gateway_clients,
                getattr(session, "gateway", None),
                "gateway",
            )
        except BaseException:
            client_identity_complete = False
            record_secondary("gateway_client_identity_unavailable", unknown=True)

    try:
        expected_self = _require_sha256(
            args.expected_diagnostic_sha256,
            "expected diagnostic identity",
        )
        payload["diagnostic_sha256"] = expected_self
        self_path = Path(__file__).resolve(strict=True)
        if os.path.normcase(str(self_path)) != os.path.normcase(
            str(DIAGNOSTIC_PATH.resolve(strict=True))
        ):
            raise DiagnosticError("diagnostic path is not canonical")
        _stable_file(self_path, expected_self)
        _verify_embedded_contract()
        collector, v1, transport, session_type = _load_reviewed_runtime()
        payload["connection_attempted"] = True
        try:
            session = session_type()
            remember_session_clients()
            if session.__enter__() is not session:
                raise DiagnosticError("reviewed transport context differs")
            remember_session_clients()
            payload["connection_opened"] = True
            if not client_identity_complete or not hpc_clients or not gateway_clients:
                raise DiagnosticError("reviewed outer transport objects are unavailable")
            hpc = hpc_clients[-1]
            try:
                observed = collector._observe_outer(v1, session)
            except BaseException:
                remember_session_clients()
                raise DiagnosticError("reviewed outer observer is unavailable") from None
            remember_session_clients()
            if not client_identity_complete:
                raise DiagnosticError("reviewed outer transport identity is incomplete")
            if observed != OUTER_HOST_KEY_SHA256:
                raise DiagnosticError("outer transport identity differs")
            payload["outer_transport_verified"] = True
            secret_buffers = _read_secret_buffers()
            _purge_secret_environment()
            payload["secret_environment_removed"] = True
            remember_session_clients()
            if not client_identity_complete or hpc_clients[-1] is not hpc:
                raise DiagnosticError("reviewed outer transport object changed")
            try:
                stdout, stderr, returncode, command_closed = execute_single_helper(
                    hpc,
                    secret_buffers,
                    attempts=attempts,
                    lifecycle=lifecycle,
                )
                payload["secret_buffer_wipe_attempted"] = True
                secret_buffers = None
                lifecycle["command_channel_closed"] = command_closed
                diagnostic = interpret_helper_result(stdout, stderr, returncode)
                if diagnostic["result_kind"] == "unknown_active":
                    record_primary("helper_protocol_or_activity_ambiguous", unknown=True)
            except ExecutionFailureError as exc:
                payload["secret_buffer_wipe_attempted"] = True
                secret_buffers = None
                record_primary(exc.primary, unknown=exc.unknown_active)
                lifecycle["command_channel_closed"] = exc.command_channel_closed
                for code in exc.secondary:
                    record_secondary(code, unknown=True)
        except DiagnosticError:
            if primary is None:
                record_primary("outer_transport_or_diagnostic_safety_check_failed", unknown=False)
        except BaseException:
            record_primary("outer_transport_or_diagnostic_internal_failure", unknown=True)
    except DiagnosticError:
        record_primary("local_diagnostic_safety_check_failed", unknown=False)
    except BaseException:
        record_primary("local_diagnostic_internal_failure", unknown=False)
    finally:
        payload.update(attempts)
        remember_session_clients()
        lifecycle["identity_complete"] = bool(
            session is not None and client_identity_complete and hpc_clients and gateway_clients
        )
        payload["outer_client_identity_complete"] = lifecycle["identity_complete"]
        if session is not None and not lifecycle["identity_complete"]:
            record_secondary("outer_client_identity_incomplete", unknown=True)
        if secret_buffers is not None:
            _wipe_secrets(secret_buffers)
            payload["secret_buffer_wipe_attempted"] = True
        try:
            _purge_secret_environment()
            payload["secret_environment_removed"] = True
        except DiagnosticError:
            record_secondary("secret_environment_removal_failed", unknown=False)
            if primary is None:
                record_primary("secret_environment_removal_failed", unknown=False)

        if transport is not None and payload["connection_attempted"]:
            if session is None:
                record_secondary("outer_session_construction_ambiguous", unknown=True)
            else:
                try:
                    shutdown = _shutdown_outer_transports(
                        hpc_clients=hpc_clients,
                        gateway_clients=gateway_clients,
                        transport=transport,
                        lifecycle=lifecycle,
                    )
                except BaseException:
                    shutdown = {
                        "command_channel_closed": False,
                        "identity_complete": False,
                        "hpc_closed": False,
                        "gateway_closed": False,
                        "seal_released": False,
                    }
                    record_secondary("outer_shutdown_orchestration_ambiguous", unknown=True)
                payload["command_channel_closed"] = shutdown["command_channel_closed"]
                payload["outer_client_identity_complete"] = shutdown["identity_complete"]
                payload["hpc_closed"] = shutdown["hpc_closed"]
                payload["gateway_closed"] = shutdown["gateway_closed"]
                payload["transport_seal_released"] = shutdown["seal_released"]
                for field, code in (
                    ("command_channel_closed", "command_channel_close_unconfirmed"),
                    ("hpc_closed", "hpc_close_unconfirmed"),
                    ("gateway_closed", "gateway_close_unconfirmed"),
                    ("seal_released", "transport_seal_release_unconfirmed"),
                ):
                    if not shutdown[field]:
                        record_secondary(code, unknown=True)
        elif transport is not None:
            try:
                started = time.monotonic()
                released = _bounded_call(
                    transport._release_active_transport_seal,
                    started + SHUTDOWN_SEAL_SECONDS,
                )
            except BaseException:
                released = False
            payload["transport_seal_released"] = released
            if not released:
                record_secondary("transport_seal_release_unconfirmed", unknown=False)
                if primary is None:
                    record_primary("local_transport_seal_release_failed", unknown=False)
        payload["transport_closed"] = bool(
            payload["command_channel_closed"]
            and payload["outer_client_identity_complete"]
            and payload["hpc_closed"]
            and payload["gateway_closed"]
            and payload["transport_seal_released"]
        )

    if unknown_active:
        payload["event"] = EVENT + "_unknown_active"
        payload["status"] = "UNKNOWN_ACTIVE"
        payload["primary_classification"] = primary or "remote_activity_could_not_be_excluded"
        payload["secondary_status"] = secondary
        if primary != "credential_material_detected" and diagnostic is not None:
            payload.update(diagnostic)
        print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
        return 3
    if primary is not None or diagnostic is None:
        payload["event"] = EVENT + "_blocked"
        payload["status"] = "blocked"
        payload["reason"] = primary or "one-round diagnostic did not complete"
        payload["secondary_status"] = secondary
        print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
        return 2
    payload.update(diagnostic)
    payload["event"] = EVENT + "_completed"
    payload["status"] = "diagnostic_result"
    payload["secondary_status"] = secondary
    print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
