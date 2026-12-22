"""One-shot, read-only observation of HPC internal host-key scope.

The default invocation is local-only.  Explicit ``--diagnose`` reuses the
reviewed GPU2-to-HPC transport and shutdown machinery from the frozen
first-failure diagnostic, but executes a new fixed root helper.  The helper
only snapshots ``/root/.ssh/known_hosts`` and observes ``node001`` through
``node007`` with ``ssh-keygen -F`` and ``ssh-keyscan -t ed25519`` twice.  It
makes at most fourteen bounded keyscan process invocations.  One invocation
may probe multiple resolved addresses, so the exact number of unauthenticated
network connections is not observed.  It never authenticates to an internal
node or executes an internal remote command.  It does not edit ``known_hosts``
or project data and does not start a scientific process.  Sudo, SSH daemons,
and audit services may still update credential caches or infrastructure logs;
the observer does not claim that those side effects are absent.

The result can localize stored-versus-presented key differences.  Network
presentation is not an independent trust root, so even a stable observation
cannot approve a key or authorize a scientific launch.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import shlex
import stat
import types
from collections.abc import Sequence
from pathlib import Path
from typing import Any, NoReturn

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REVISION = LOCAL_ROOT / "scripts/revision"
OBSERVER_PATH = REVISION / "observe_hpc_internal_hostkey_scope_v1.py"
BASE_DIAGNOSTIC_PATH = REVISION / "diagnose_hpc_internal_hostkey_one_round_v1.py"
BASE_DIAGNOSTIC_SHA256 = "440b0f837cc666bdf00db2e6aadb29474c3b7f5eabbe898c8060fd3421ea6493"
PRECONNECTION_BLOCKED_PREDECESSOR_SHA256 = (
    "da665923d20397559b922d0b408baa2c007f9742ef3c3fba4936e6464d8eae3b"
)
PRECONNECTION_BLOCKED_STDOUT_SHA256 = (
    "049f34b90924d4da57ed9977e0f65abff0997df636887afd97cabb7aeaf3dc76"
)

SCHEMA = "hpc_internal_hostkey_scope_observation_v1"
HELPER_SCHEMA = "hpc_internal_hostkey_scope_root_helper_v1"
EVENT = "hpc_internal_hostkey_scope_observation"
NODES = tuple(f"node{number:03d}" for number in range(1, 8))
ROUNDS = (1, 2)
MAX_HELPER_STDOUT_BYTES = 128 * 1024
MAX_HELPER_STDERR_BYTES = 64 * 1024
MAX_INLINE_STREAM_BYTES = 4096
HASH_RE = re.compile(r"[0-9a-f]{64}")


class ScopeObservationError(RuntimeError):
    """The fixed observation or its local interpretation failed closed."""


ROOT_HELPER_SOURCE = r"""import base64
import hashlib
import json
import os
import selectors
import stat
import subprocess
import sys
import time

SCHEMA = "hpc_internal_hostkey_scope_root_helper_v1"
NODES = ("node001", "node002", "node003", "node004", "node005", "node006", "node007")
ROUNDS = (1, 2)
KNOWN_HOSTS = "/root/.ssh/known_hosts"
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "LANG": "C"}
KEYGEN = "/usr/bin/ssh-keygen"
KEYSCAN = "/usr/bin/ssh-keyscan"
STREAM_LIMIT = 8192
FILE_LIMIT = 4 * 1024 * 1024
TOOL_LIMIT = 16 * 1024 * 1024
JSON_LIMIT = 120 * 1024
TIMEOUT = 20.0


def _canonical(value):
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def _stream(raw):
    if type(raw) is not bytes or len(raw) > STREAM_LIMIT:
        raise RuntimeError("stream")
    return {
        "bytes": len(raw),
        "content_b64": base64.b64encode(raw).decode("ascii"),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def _read_identity(path, limit):
    before = os.lstat(path)
    if not stat.S_ISREG(before.st_mode):
        raise RuntimeError("file_type")
    flags = os.O_RDONLY
    if hasattr(os, "O_CLOEXEC"):
        flags |= os.O_CLOEXEC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags)
    try:
        opened = os.fstat(fd)
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            raise RuntimeError("file_identity")
        digest = hashlib.sha256()
        total = 0
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            total += len(chunk)
            if total > limit:
                raise RuntimeError("file_size")
            digest.update(chunk)
        after_fd = os.fstat(fd)
    finally:
        os.close(fd)
    after = os.lstat(path)
    identity_before = (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_mode,
        before.st_uid,
        before.st_gid,
    )
    identity_after = (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_mode,
        after.st_uid,
        after.st_gid,
    )
    identity_fd = (
        after_fd.st_dev,
        after_fd.st_ino,
        after_fd.st_size,
        after_fd.st_mtime_ns,
        after_fd.st_mode,
        after_fd.st_uid,
        after_fd.st_gid,
    )
    if (
        identity_before != identity_after
        or identity_before != identity_fd
        or total != before.st_size
    ):
        raise RuntimeError("file_changed")
    return {
        "device": before.st_dev,
        "gid": before.st_gid,
        "inode": before.st_ino,
        "mode": before.st_mode,
        "mtime_ns": before.st_mtime_ns,
        "sha256": digest.hexdigest(),
        "size": before.st_size,
        "uid": before.st_uid,
    }


def _argv_sha256(argv):
    return hashlib.sha256(b"\x00".join(item.encode("utf-8") for item in argv)).hexdigest()


def _commands():
    result = []
    index = 1
    for round_index in ROUNDS:
        for node in NODES:
            result.append((
                index,
                round_index,
                node,
                "ssh_keygen",
                (KEYGEN, "-F", node, "-f", KNOWN_HOSTS),
            ))
            index += 1
            result.append((
                index,
                round_index,
                node,
                "ssh_keyscan",
                (KEYSCAN, "-T", "10", "-t", "ed25519", node),
            ))
            index += 1
    return tuple(result)


COMMANDS = _commands()
ALLOWED = frozenset(item[4] for item in COMMANDS)


def _run(item):
    index, round_index, node, operation, argv = item
    process = None
    selector = None
    stdout_raw = b""
    stderr_raw = b""
    failure_kind = None
    child_started = False
    child_exit_confirmed = False
    cleanup_attempted = False
    try:
        if argv not in ALLOWED or argv[0] not in (KEYGEN, KEYSCAN):
            raise RuntimeError("command")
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
        selector = selectors.DefaultSelector()
        streams = (process.stdout, process.stderr)
        buffers = {process.stdout: bytearray(), process.stderr: bytearray()}
        for stream in streams:
            if stream is None:
                raise RuntimeError("pipe")
            os.set_blocking(stream.fileno(), False)
            selector.register(stream, selectors.EVENT_READ)
        deadline = time.monotonic() + TIMEOUT
        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                failure_kind = "timeout"
                break
            for key, _mask in selector.select(min(remaining, 0.5)):
                chunk = os.read(key.fileobj.fileno(), 4096)
                if not chunk:
                    selector.unregister(key.fileobj)
                    continue
                buffer = buffers[key.fileobj]
                buffer.extend(chunk)
                if len(buffer) > STREAM_LIMIT:
                    failure_kind = "stream_too_large"
                    break
            if failure_kind is not None:
                break
        if failure_kind is None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                failure_kind = "timeout"
            else:
                process.wait(timeout=remaining)
                child_exit_confirmed = process.poll() is not None
        stdout_raw = bytes(buffers.get(process.stdout, b""))
        stderr_raw = bytes(buffers.get(process.stderr, b""))
    except subprocess.TimeoutExpired:
        failure_kind = "timeout"
    except BaseException:
        failure_kind = "runner_exception"
    finally:
        if process is not None and process.poll() is None:
            cleanup_attempted = True
            try:
                process.kill()
                process.wait(timeout=2)
            except BaseException:
                pass
        if process is not None:
            child_exit_confirmed = process.poll() is not None
        if selector is not None:
            try:
                selector.close()
            except BaseException:
                if failure_kind is None:
                    failure_kind = "stream_close_failure"
        for stream in (
            getattr(process, "stdout", None),
            getattr(process, "stderr", None),
        ):
            if stream is not None:
                try:
                    stream.close()
                except BaseException:
                    if failure_kind is None:
                        failure_kind = "stream_close_failure"
    return {
        "argv_sha256": _argv_sha256(argv),
        "child_exit_confirmed": child_exit_confirmed,
        "child_started": child_started,
        "cleanup_attempted": cleanup_attempted,
        "failure_kind": failure_kind,
        "index": index,
        "node": node,
        "operation": operation,
        "returncode": process.returncode if child_exit_confirmed else None,
        "round": round_index,
        "stderr": _stream(stderr_raw),
        "stdout": _stream(stdout_raw),
    }


def _emit(value):
    raw = _canonical(value)
    if len(raw) + 1 > JSON_LIMIT:
        raise RuntimeError("json_size")
    sys.stdout.buffer.write(raw + b"\n")
    sys.stdout.buffer.flush()


def main():
    operations = []
    rounds = []
    status = "observation_completed"
    failure = None
    tools_before = {
        KEYGEN: _read_identity(KEYGEN, TOOL_LIMIT),
        KEYSCAN: _read_identity(KEYSCAN, TOOL_LIMIT),
    }
    for round_index in ROUNDS:
        before = _read_identity(KNOWN_HOSTS, FILE_LIMIT)
        for item in COMMANDS:
            if item[1] != round_index:
                continue
            record = _run(item)
            operations.append(record)
            if record["failure_kind"] is not None:
                status = "operation_failure"
                failure = record
                break
        after = _read_identity(KNOWN_HOSTS, FILE_LIMIT)
        rounds.append({
            "index": round_index,
            "known_hosts_after": after,
            "known_hosts_before": before,
        })
        if failure is not None:
            break
    tools_after = {
        KEYGEN: _read_identity(KEYGEN, TOOL_LIMIT),
        KEYSCAN: _read_identity(KEYSCAN, TOOL_LIMIT),
    }
    _emit({
        "command_count": 28,
        "completed_operation_count": len(operations),
        "failure": failure,
        "helper_sha256": __helper_sha256__,
        "internal_authenticated_ssh_or_remote_command_attempted": False,
        "internal_keyscan_invocation_count": sum(
            1
            for record in operations
            if record["operation"] == "ssh_keyscan" and record["child_started"]
        ),
        "internal_keyscan_network_connection_count_observed": False,
        "internal_keyscan_network_connections_may_have_occurred": any(
            record["operation"] == "ssh_keyscan" and record["child_started"]
            for record in operations
        ),
        "operations": operations,
        "direct_known_hosts_or_project_file_write_performed": False,
        "infrastructure_logging_side_effects_excluded": False,
        "observation_payload_targets_read_only": True,
        "preexisting_process_control_performed": False,
        "rounds": rounds,
        "schema": SCHEMA,
        "scientific_process_started": False,
        "scientific_use": False,
        "status": status,
        "tools_after": tools_after,
        "tools_before": tools_before,
        "sudo_credential_cache_side_effects_excluded": False,
        "trust_approval_performed": False,
    })


try:
    main()
except BaseException:
    try:
        _emit({
            "child_exit_confirmed": False,
            "helper_sha256": __helper_sha256__,
            "internal_authenticated_ssh_or_remote_command_attempted": False,
            "internal_keyscan_invocation_count": None,
            "internal_keyscan_network_connection_count_observed": False,
            "internal_keyscan_network_connections_may_have_occurred": None,
            "direct_known_hosts_or_project_file_write_performed": False,
            "infrastructure_logging_side_effects_excluded": False,
            "observation_payload_targets_read_only": True,
            "schema": SCHEMA + "_blocked",
            "scientific_process_started": False,
            "scientific_use": False,
            "sudo_credential_cache_side_effects_excluded": False,
            "trust_approval_performed": False,
        })
    except BaseException:
        pass
    raise SystemExit(70)
"""

ROOT_HELPER_SOURCE_BYTES = ROOT_HELPER_SOURCE.encode("utf-8")
ROOT_HELPER_SOURCE_SHA256 = hashlib.sha256(ROOT_HELPER_SOURCE_BYTES).hexdigest()
VERIFIER_SOURCE = (
    "import base64,hashlib,os,sys;"
    "\ntry: os.close(0)"
    "\nexcept OSError: pass"
    "\ntry:"
    "\n if len(sys.argv)!=3: raise ValueError()"
    "\n s=base64.b64decode(sys.argv[1].encode('ascii'),validate=True)"
    "\n if len(s)>32768 or hashlib.sha256(s).hexdigest()!=sys.argv[2]: raise ValueError()"
    "\nexcept BaseException: raise SystemExit(93)"
    "\nexec(compile(s,'<hpc-hostkey-scope-observer-v1>','exec',dont_inherit=True),"
    "{'__name__':'__main__','__helper_sha256__':sys.argv[2]})"
)
VERIFIER_SOURCE_SHA256 = hashlib.sha256(VERIFIER_SOURCE.encode("utf-8")).hexdigest()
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
EXPECTED_COMMAND_SHA256 = hashlib.sha256(EXPECTED_COMMAND.encode("utf-8")).hexdigest()
EXPECTED_COMMAND_ARGV_SHA256 = hashlib.sha256(
    json.dumps(
        list(EXPECTED_COMMAND_ARGV),
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
).hexdigest()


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
        raise ScopeObservationError("value is not canonical JSON") from None


def _reject_constant(_value: str) -> NoReturn:
    raise ScopeObservationError("JSON constant is not finite")


def _object_without_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ScopeObservationError("JSON object has duplicate keys")
        result[key] = value
    return result


def _strict_json_line(raw: bytes) -> dict[str, Any]:
    if type(raw) is not bytes or not raw.endswith(b"\n") or raw.count(b"\n") != 1:
        raise ScopeObservationError("helper stdout is not one JSON line")
    payload = raw[:-1]
    try:
        value = json.loads(
            payload.decode("utf-8", errors="strict"),
            object_pairs_hook=_object_without_duplicates,
            parse_constant=_reject_constant,
        )
    except ScopeObservationError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ScopeObservationError("helper stdout is not strict JSON") from None
    if type(value) is not dict or _canonical_bytes(value) != payload:
        raise ScopeObservationError("helper stdout is not canonical JSON")
    return value


def _exact_dict(value: object, keys: set[str], label: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        raise ScopeObservationError(f"{label} fields differ")
    return value


def _require_sha256(value: object, label: str) -> str:
    if type(value) is not str or HASH_RE.fullmatch(value) is None:
        raise ScopeObservationError(f"{label} is not SHA-256")
    return value


def _decode_stream(value: object, label: str) -> bytes:
    record = _exact_dict(value, {"bytes", "content_b64", "sha256"}, label)
    if type(record["bytes"]) is not int or not 0 <= record["bytes"] <= 8192:
        raise ScopeObservationError(f"{label} byte count differs")
    _require_sha256(record["sha256"], f"{label} hash")
    if type(record["content_b64"]) is not str:
        raise ScopeObservationError(f"{label} content differs")
    try:
        raw = base64.b64decode(record["content_b64"].encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error):
        raise ScopeObservationError(f"{label} base64 differs") from None
    if len(raw) != record["bytes"] or hashlib.sha256(raw).hexdigest() != record["sha256"]:
        raise ScopeObservationError(f"{label} identity differs")
    return raw


def _file_identity(value: object, label: str) -> dict[str, Any]:
    record = _exact_dict(
        value,
        {"device", "gid", "inode", "mode", "mtime_ns", "sha256", "size", "uid"},
        label,
    )
    for field in ("device", "gid", "inode", "mode", "mtime_ns", "size", "uid"):
        if type(record[field]) is not int or record[field] < 0:
            raise ScopeObservationError(f"{label} {field} differs")
    if not stat.S_ISREG(record["mode"]):
        raise ScopeObservationError(f"{label} is not regular")
    _require_sha256(record["sha256"], f"{label} hash")
    return dict(record)


def _expected_operations() -> list[tuple[int, int, str, str, tuple[str, ...]]]:
    result: list[tuple[int, int, str, str, tuple[str, ...]]] = []
    index = 1
    for round_index in ROUNDS:
        for node in NODES:
            result.append(
                (
                    index,
                    round_index,
                    node,
                    "ssh_keygen",
                    ("/usr/bin/ssh-keygen", "-F", node, "-f", "/root/.ssh/known_hosts"),
                )
            )
            index += 1
            result.append(
                (
                    index,
                    round_index,
                    node,
                    "ssh_keyscan",
                    ("/usr/bin/ssh-keyscan", "-T", "10", "-t", "ed25519", node),
                )
            )
            index += 1
    return result


EXPECTED_OPERATIONS = _expected_operations()


def _argv_sha256(argv: Sequence[str]) -> str:
    return hashlib.sha256(b"\x00".join(item.encode("utf-8") for item in argv)).hexdigest()


def _ssh_wire_fields(blob: bytes, key_type: str, label: str) -> list[bytes]:
    fields: list[bytes] = []
    offset = 0
    while offset < len(blob):
        if offset + 4 > len(blob):
            raise ScopeObservationError(f"{label} SSH wire length is truncated")
        length = int.from_bytes(blob[offset : offset + 4], "big")
        offset += 4
        if length > len(blob) - offset:
            raise ScopeObservationError(f"{label} SSH wire field is truncated")
        fields.append(blob[offset : offset + length])
        offset += length
    if not fields:
        raise ScopeObservationError(f"{label} SSH wire fields are empty")
    try:
        embedded_type = fields[0].decode("ascii", errors="strict")
    except UnicodeDecodeError:
        raise ScopeObservationError(f"{label} embedded key type is not ASCII") from None
    if embedded_type != key_type:
        raise ScopeObservationError(f"{label} embedded key type differs")
    body = fields[1:]
    if key_type == "ssh-ed25519":
        valid = len(body) == 1 and len(body[0]) == 32
    elif key_type.startswith("ecdsa-sha2-"):
        curve = key_type.removeprefix("ecdsa-sha2-").encode("ascii")
        valid = len(body) == 2 and body[0] == curve and len(body[1]) >= 33
    elif key_type == "ssh-rsa":
        valid = len(body) == 2 and all(body)
    elif key_type == "ssh-dss":
        valid = len(body) == 4 and all(body)
    elif key_type == "sk-ssh-ed25519@openssh.com":
        valid = len(body) == 2 and len(body[0]) == 32 and bool(body[1])
    elif key_type == "sk-ecdsa-sha2-nistp256@openssh.com":
        valid = len(body) == 3 and body[0] == b"nistp256" and len(body[1]) >= 33 and bool(body[2])
    else:
        valid = False
    if not valid:
        raise ScopeObservationError(f"{label} SSH wire structure differs")
    return fields


def _public_key_entries(raw: bytes, label: str) -> list[dict[str, str | None]]:
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise ScopeObservationError(f"{label} is not UTF-8") from None
    result: list[dict[str, str | None]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        fields = stripped.split()
        marker: str | None = None
        if fields[0].startswith("@"):
            if len(fields) < 4:
                raise ScopeObservationError(f"{label} marked key line differs")
            marker, host, key_type, encoded = fields[:4]
        else:
            if len(fields) < 3:
                raise ScopeObservationError(f"{label} key line differs")
            host, key_type, encoded = fields[:3]
        if not host or not (
            key_type.startswith("ssh-")
            or key_type.startswith("ecdsa-")
            or key_type.startswith("sk-")
        ):
            raise ScopeObservationError(f"{label} key fields differ")
        try:
            blob = base64.b64decode(encoded.encode("ascii"), validate=True)
        except (UnicodeEncodeError, binascii.Error):
            raise ScopeObservationError(f"{label} key material differs") from None
        if not blob:
            raise ScopeObservationError(f"{label} key material is empty")
        _ssh_wire_fields(blob, key_type, label)
        fingerprint = "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode(
            "ascii"
        ).rstrip("=")
        entry = {
            "fingerprint": fingerprint,
            "host_field_sha256": hashlib.sha256(host.encode("utf-8")).hexdigest(),
            "key_type": key_type,
            "marker": marker,
        }
        if entry not in result:
            result.append(entry)
    return sorted(
        result,
        key=lambda item: (
            str(item["key_type"]),
            str(item["fingerprint"]),
            str(item["marker"]),
            str(item["host_field_sha256"]),
        ),
    )


def _parse_completed_helper(raw: bytes) -> dict[str, Any]:
    value = _strict_json_line(raw)
    keys = {
        "command_count",
        "completed_operation_count",
        "direct_known_hosts_or_project_file_write_performed",
        "failure",
        "helper_sha256",
        "internal_authenticated_ssh_or_remote_command_attempted",
        "internal_keyscan_invocation_count",
        "internal_keyscan_network_connection_count_observed",
        "internal_keyscan_network_connections_may_have_occurred",
        "infrastructure_logging_side_effects_excluded",
        "observation_payload_targets_read_only",
        "operations",
        "preexisting_process_control_performed",
        "rounds",
        "schema",
        "scientific_process_started",
        "scientific_use",
        "status",
        "sudo_credential_cache_side_effects_excluded",
        "tools_after",
        "tools_before",
        "trust_approval_performed",
    }
    record = _exact_dict(value, keys, "helper")
    if (
        record["schema"] != HELPER_SCHEMA
        or record["helper_sha256"] != ROOT_HELPER_SOURCE_SHA256
        or record["command_count"] != 28
        or record["direct_known_hosts_or_project_file_write_performed"] is not False
        or record["infrastructure_logging_side_effects_excluded"] is not False
        or record["observation_payload_targets_read_only"] is not True
        or record["internal_authenticated_ssh_or_remote_command_attempted"] is not False
        or type(record["internal_keyscan_invocation_count"]) is not int
        or not 0 <= record["internal_keyscan_invocation_count"] <= 14
        or record["internal_keyscan_network_connection_count_observed"] is not False
        or type(record["internal_keyscan_network_connections_may_have_occurred"]) is not bool
        or record["scientific_process_started"] is not False
        or record["scientific_use"] is not False
        or record["preexisting_process_control_performed"] is not False
        or record["sudo_credential_cache_side_effects_excluded"] is not False
        or record["trust_approval_performed"] is not False
        or record["status"] not in ("observation_completed", "operation_failure")
        or type(record["operations"]) is not list
        or type(record["rounds"]) is not list
        or type(record["completed_operation_count"]) is not int
        or record["completed_operation_count"] != len(record["operations"])
        or not 0 <= len(record["operations"]) <= len(EXPECTED_OPERATIONS)
    ):
        raise ScopeObservationError("helper contract differs")
    tool_keys = {"/usr/bin/ssh-keygen", "/usr/bin/ssh-keyscan"}
    before_tools = _exact_dict(record["tools_before"], tool_keys, "tools before")
    after_tools = _exact_dict(record["tools_after"], tool_keys, "tools after")
    tools: dict[str, dict[str, Any]] = {}
    for path in sorted(tool_keys):
        before = _file_identity(before_tools[path], f"{path} before")
        after = _file_identity(after_tools[path], f"{path} after")
        if before != after:
            raise ScopeObservationError("remote observation tool changed")
        tools[path] = before

    expected = EXPECTED_OPERATIONS[: len(record["operations"])]
    parsed_operations: dict[tuple[int, str, str], dict[str, Any]] = {}
    child_unconfirmed = False
    for value_operation, descriptor in zip(record["operations"], expected, strict=True):
        operation = _exact_dict(
            value_operation,
            {
                "argv_sha256",
                "child_exit_confirmed",
                "child_started",
                "cleanup_attempted",
                "failure_kind",
                "index",
                "node",
                "operation",
                "returncode",
                "round",
                "stderr",
                "stdout",
            },
            "operation",
        )
        index, round_index, node, operation_name, argv = descriptor
        if (
            operation["index"] != index
            or operation["round"] != round_index
            or operation["node"] != node
            or operation["operation"] != operation_name
            or operation["argv_sha256"] != _argv_sha256(argv)
            or type(operation["child_started"]) is not bool
            or type(operation["child_exit_confirmed"]) is not bool
            or type(operation["cleanup_attempted"]) is not bool
            or (
                operation["failure_kind"] is not None
                and operation["failure_kind"]
                not in {"timeout", "stream_too_large", "runner_exception", "stream_close_failure"}
            )
            or (operation["returncode"] is not None and type(operation["returncode"]) is not int)
            or (operation["child_exit_confirmed"] and type(operation["returncode"]) is not int)
            or (not operation["child_exit_confirmed"] and operation["returncode"] is not None)
            or (
                operation["failure_kind"] is None
                and (not operation["child_started"] or not operation["child_exit_confirmed"])
            )
        ):
            raise ScopeObservationError("operation identity differs")
        stdout = _decode_stream(operation["stdout"], "operation stdout")
        stderr = _decode_stream(operation["stderr"], "operation stderr")
        child_unconfirmed = child_unconfirmed or (
            operation["child_started"] and not operation["child_exit_confirmed"]
        )
        parsed_operations[(round_index, node, operation_name)] = {
            "failure_kind": operation["failure_kind"],
            "returncode": operation["returncode"],
            "stderr_sha256": hashlib.sha256(stderr).hexdigest(),
            "stdout": stdout,
        }

    if record["status"] == "observation_completed":
        if (
            record["failure"] is not None
            or len(record["operations"]) != len(EXPECTED_OPERATIONS)
            or len(record["rounds"]) != 2
            or any(operation["failure_kind"] is not None for operation in record["operations"])
        ):
            raise ScopeObservationError("completed helper coverage differs")
    else:
        if (
            record["failure"] is None
            or not record["operations"]
            or record["failure"] != record["operations"][-1]
            or record["operations"][-1]["failure_kind"] is None
            or len(record["rounds"]) != record["operations"][-1]["round"]
        ):
            raise ScopeObservationError("failed helper record differs")

    observed_keyscan_attempts = sum(
        1
        for operation in record["operations"]
        if operation["operation"] == "ssh_keyscan" and operation["child_started"]
    )
    if observed_keyscan_attempts != record["internal_keyscan_invocation_count"] or record[
        "internal_keyscan_network_connections_may_have_occurred"
    ] is not (observed_keyscan_attempts > 0):
        raise ScopeObservationError("keyscan invocation accounting differs")

    known_rounds: list[dict[str, Any]] = []
    if len(record["rounds"]) not in (1, 2):
        raise ScopeObservationError("round coverage differs")
    expected_rounds = ROUNDS[: len(record["rounds"])]
    for expected_round, value_round in zip(expected_rounds, record["rounds"], strict=True):
        round_record = _exact_dict(
            value_round,
            {"index", "known_hosts_after", "known_hosts_before"},
            "round",
        )
        if round_record["index"] != expected_round:
            raise ScopeObservationError("round index differs")
        before = _file_identity(round_record["known_hosts_before"], "known_hosts before")
        after = _file_identity(round_record["known_hosts_after"], "known_hosts after")
        if before != after:
            raise ScopeObservationError("known_hosts changed within observation round")
        known_rounds.append(before)
    known_hosts_stable = len(known_rounds) == 2 and known_rounds[0] == known_rounds[1]

    nodes: dict[str, dict[str, Any]] = {}
    diagnostic_complete = record["status"] == "observation_completed" and known_hosts_stable
    for node in NODES:
        round_values: list[dict[str, Any]] = []
        for round_index in ROUNDS:
            keygen = parsed_operations.get((round_index, node, "ssh_keygen"))
            keyscan = parsed_operations.get((round_index, node, "ssh_keyscan"))
            if keygen is None or keyscan is None:
                diagnostic_complete = False
                continue
            stored = _public_key_entries(keygen["stdout"], f"{node} stored keys")
            offered = _public_key_entries(keyscan["stdout"], f"{node} offered keys")
            offered_ed25519 = {
                str(item["fingerprint"]) for item in offered if item["key_type"] == "ssh-ed25519"
            }
            command_complete = (
                keygen["failure_kind"] is None
                and (
                    (keygen["returncode"] == 0 and bool(stored))
                    or (keygen["returncode"] == 1 and not stored and keygen["stdout"] == b"")
                )
                and keyscan["failure_kind"] is None
                and keyscan["returncode"] == 0
                and len(offered_ed25519) == 1
                and all(
                    item["key_type"] == "ssh-ed25519" and item["marker"] is None for item in offered
                )
            )
            diagnostic_complete = diagnostic_complete and command_complete
            round_values.append(
                {
                    "command_complete": command_complete,
                    "offered": offered,
                    "stored": stored,
                }
            )
        stable = len(round_values) == 2 and round_values[0] == round_values[1]
        diagnostic_complete = diagnostic_complete and stable
        if not round_values:
            nodes[node] = {"relation": "not_observed", "stable": False}
            continue
        final = round_values[-1]
        offered_ed25519 = {
            str(item["fingerprint"])
            for item in final["offered"]
            if item["key_type"] == "ssh-ed25519"
        }
        stored_unmarked_ed25519 = {
            str(item["fingerprint"])
            for item in final["stored"]
            if item["key_type"] == "ssh-ed25519" and item["marker"] is None
        }
        stored_revoked_ed25519 = {
            str(item["fingerprint"])
            for item in final["stored"]
            if item["key_type"] == "ssh-ed25519" and item["marker"] == "@revoked"
        }
        if not final["command_complete"] or not stable:
            relation = "incomplete_or_unstable"
        elif offered_ed25519 & stored_revoked_ed25519:
            relation = "presented_ed25519_is_revoked_by_stored_entry"
        elif offered_ed25519 & stored_unmarked_ed25519:
            relation = "presented_ed25519_matches_stored_ed25519"
        elif not final["stored"]:
            relation = "no_stored_entry"
        elif not stored_unmarked_ed25519:
            relation = "stored_entry_has_no_unmarked_matching_ed25519"
        else:
            relation = "presented_ed25519_differs_from_stored_ed25519"
        nodes[node] = {
            "offered_ed25519_fingerprints": sorted(offered_ed25519),
            "relation": relation,
            "stable": stable,
            "stored_entries": final["stored"],
        }
    return {
        "child_exit_unconfirmed": child_unconfirmed,
        "diagnostic_complete": diagnostic_complete,
        "helper_status": record["status"],
        "internal_keyscan_invocation_count": observed_keyscan_attempts,
        "internal_keyscan_network_connection_count_observed": False,
        "internal_keyscan_network_connections_may_have_occurred": (observed_keyscan_attempts > 0),
        "known_hosts": known_rounds[0] if known_hosts_stable else None,
        "known_hosts_stable": known_hosts_stable,
        "nodes": nodes,
        "tools": tools,
    }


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
        "outer_stdout": {"bytes": len(stdout), "sha256": hashlib.sha256(stdout).hexdigest()},
    }
    if type(returncode) is not int or returncode != 0:
        result.update(
            {
                "classification": "outer_returncode_or_helper_state_ambiguous",
                "observation": None,
                "result_kind": "unknown_active",
            }
        )
        return result
    try:
        observation = _parse_completed_helper(stdout)
    except ScopeObservationError:
        result.update(
            {
                "classification": "helper_stdout_not_valid_scope_observation",
                "observation": None,
                "result_kind": "unknown_active",
            }
        )
        return result
    if observation["child_exit_unconfirmed"]:
        classification = "helper_child_exit_unconfirmed"
        result_kind = "unknown_active"
    elif observation["diagnostic_complete"]:
        mismatches = [
            node
            for node, value in observation["nodes"].items()
            if value["relation"] != "presented_ed25519_matches_stored_ed25519"
        ]
        classification = (
            "stable_scope_observation_with_differences"
            if mismatches
            else "stable_scope_observation_all_presentations_match_stored_ed25519"
        )
        result_kind = "diagnostic_result"
    else:
        classification = "partial_scope_observation_without_unconfirmed_child"
        result_kind = "diagnostic_result"
    result.update(
        {
            "classification": classification,
            "direct_known_hosts_or_project_file_write_performed": False,
            "formal_hostkey_evidence": False,
            "internal_authenticated_ssh_or_remote_command_attempted": False,
            "internal_keyscan_invocation_count": observation["internal_keyscan_invocation_count"],
            "internal_keyscan_network_connection_count_observed": False,
            "internal_keyscan_network_connections_may_have_occurred": observation[
                "internal_keyscan_network_connections_may_have_occurred"
            ],
            "independent_trust_root": False,
            "infrastructure_logging_side_effects_excluded": False,
            "observation": observation,
            "result_kind": result_kind,
            "scope_observation_collected": result_kind == "diagnostic_result",
            "sudo_credential_cache_side_effects_excluded": False,
            "trust_approval_performed": False,
        }
    )
    return result


def _stable_file(path: Path, expected_sha256: str) -> bytes:
    try:
        resolved = path.resolve(strict=True)
        before = resolved.stat()
        if not stat.S_ISREG(before.st_mode):
            raise ScopeObservationError("reviewed dependency is not regular")
        payload = resolved.read_bytes()
        after = resolved.stat()
    except (OSError, RuntimeError):
        raise ScopeObservationError("reviewed dependency is unavailable") from None
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
        or hashlib.sha256(payload).hexdigest() != expected_sha256
    ):
        raise ScopeObservationError("reviewed dependency identity differs")
    return payload


def _load_base_diagnostic() -> types.ModuleType:
    source = _stable_file(BASE_DIAGNOSTIC_PATH, BASE_DIAGNOSTIC_SHA256)
    module = types.ModuleType("_reviewed_hostkey_one_round_base")
    module.__file__ = str(BASE_DIAGNOSTIC_PATH)
    module.__package__ = ""
    exec(compile(source, str(BASE_DIAGNOSTIC_PATH), "exec", dont_inherit=True), module.__dict__)
    return module


def _prepare_runtime() -> types.ModuleType:
    module = _load_base_diagnostic()
    module.DIAGNOSTIC_PATH = OBSERVER_PATH
    module.__file__ = str(OBSERVER_PATH)
    module.__doc__ = __doc__
    module.SCHEMA = SCHEMA
    module.HELPER_SCHEMA = HELPER_SCHEMA
    module.EVENT = EVENT
    module.ROOT_HELPER_SOURCE = ROOT_HELPER_SOURCE
    module.ROOT_HELPER_SOURCE_BYTES = ROOT_HELPER_SOURCE_BYTES
    module.ROOT_HELPER_SOURCE_B64 = ROOT_HELPER_SOURCE_B64
    module.ROOT_HELPER_SOURCE_SHA256 = ROOT_HELPER_SOURCE_SHA256
    module.VERIFIER_SOURCE = VERIFIER_SOURCE
    module.VERIFIER_SOURCE_SHA256 = VERIFIER_SOURCE_SHA256
    module.EXPECTED_COMMAND_ARGV = EXPECTED_COMMAND_ARGV
    module.EXPECTED_COMMAND = EXPECTED_COMMAND
    module.EXPECTED_COMMAND_SHA256 = EXPECTED_COMMAND_SHA256
    module.EXPECTED_COMMAND_ARGV_SHA256 = EXPECTED_COMMAND_ARGV_SHA256
    module.MAX_HELPER_STDOUT_BYTES = MAX_HELPER_STDOUT_BYTES
    module.MAX_HELPER_STDERR_BYTES = MAX_HELPER_STDERR_BYTES
    module.interpret_helper_result = interpret_helper_result
    original_base_payload = module._base_payload

    def base_payload(self_sha256: str | None) -> dict[str, Any]:
        payload = original_base_payload(self_sha256)
        payload.update(
            {
                "direct_known_hosts_or_project_file_write_performed": False,
                "formal_hostkey_evidence": False,
                "internal_authenticated_ssh_or_remote_command_attempted": False,
                "internal_keyscan_invocation_count": None,
                "internal_keyscan_network_connection_count_observed": False,
                "internal_keyscan_network_connections_may_have_occurred": None,
                "independent_trust_root": False,
                "infrastructure_logging_side_effects_excluded": False,
                "preconnection_blocked_predecessor_sha256": (
                    PRECONNECTION_BLOCKED_PREDECESSOR_SHA256
                ),
                "preconnection_blocked_stdout_sha256": PRECONNECTION_BLOCKED_STDOUT_SHA256,
                "scope_observation_collected": False,
                "sudo_credential_cache_side_effects_excluded": False,
                "trust_approval_performed": False,
            }
        )
        return payload

    module._base_payload = base_payload
    return module


def run(argv: Sequence[str] | None = None) -> int:
    try:
        runtime = _prepare_runtime()
    except ScopeObservationError:
        payload = {
            "direct_known_hosts_or_project_file_write_performed": False,
            "event": EVENT + "_blocked",
            "formal_hostkey_evidence": False,
            "internal_authenticated_ssh_or_remote_command_attempted": False,
            "internal_keyscan_invocation_count": None,
            "internal_keyscan_network_connection_count_observed": False,
            "internal_keyscan_network_connections_may_have_occurred": None,
            "independent_trust_root": False,
            "infrastructure_logging_side_effects_excluded": False,
            "reason": "reviewed local dependency identity differs",
            "remote_project_file_write_performed": False,
            "schema": SCHEMA,
            "scientific_use": False,
            "scope_observation_collected": False,
            "status": "blocked",
            "sudo_credential_cache_side_effects_excluded": False,
            "trust_approval_performed": False,
        }
        print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
        return 2
    return runtime.run(argv)


if __name__ == "__main__":
    raise SystemExit(run())
