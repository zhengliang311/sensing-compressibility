# ruff: noqa: E501
"""One-shot diagnostic of HPC internal node-name and numeric-IP mapping.

The default invocation is a local-only plan.  Explicit ``--diagnose`` reuses
the hash-pinned, reviewed GPU2-to-HPC outer transport, then runs one fixed
in-memory helper as the unprivileged HPC login user.  The helper snapshots
``/etc/hosts``, ``/etc/nsswitch.conf`` and ``/etc/resolv.conf``; performs two
bounded ``getent ahosts`` rounds for ``node001`` through ``node007``; and, only
when those mappings are stable and contain no more than fourteen unique
numeric addresses, performs two ``ssh-keyscan`` rounds for both node names and
deduplicated numeric addresses.  Each scan requests ECDSA and ED25519; numeric
IPv4/IPv6 targets are explicitly constrained with ``-4``/``-6``.

The helper does not authenticate to an internal node, execute an internal
remote command, edit known_hosts or project data, elevate privilege, or start
a scientific process.  ``getent`` may query DNS/NSS and ``ssh-keyscan`` may
open unauthenticated network connections.  DNS/NSS answers and network key
presentations are observations from the same infrastructure, not an
independent trust root; this diagnostic cannot approve a fingerprint or
authorize a scientific launch.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import ipaddress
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
OBSERVER_PATH = REVISION / "observe_hpc_internal_node_mapping_v1.py"
BASE_DIAGNOSTIC_PATH = REVISION / "diagnose_hpc_internal_hostkey_one_round_v1.py"
BASE_DIAGNOSTIC_SHA256 = "440b0f837cc666bdf00db2e6aadb29474c3b7f5eabbe898c8060fd3421ea6493"

SCHEMA = "hpc_internal_node_mapping_observation_v1"
HELPER_SCHEMA = "hpc_internal_node_mapping_helper_v1"
EVENT = "hpc_internal_node_mapping_observation"
NODES = tuple(f"node{number:03d}" for number in range(1, 8))
ROUNDS = (1, 2)
MAX_UNIQUE_IPS = 14
MAX_HELPER_STDOUT_BYTES = 512 * 1024
MAX_HELPER_STDERR_BYTES = 64 * 1024
MAX_INLINE_STREAM_BYTES = 4096
HASH_RE = re.compile(r"[0-9a-f]{64}")


class MappingObservationError(RuntimeError):
    """The fixed observation or its local interpretation failed closed."""


ROOT_HELPER_SOURCE = r"""import base64
import hashlib
import ipaddress
import json
import os
import selectors
import stat
import subprocess
import sys
import time

SCHEMA = "hpc_internal_node_mapping_helper_v1"
NODES = ("node001", "node002", "node003", "node004", "node005", "node006", "node007")
ROUNDS = (1, 2)
MAX_UNIQUE_IPS = 14
FILES = ("/etc/hosts", "/etc/nsswitch.conf", "/etc/resolv.conf")
TOOLS = ("/usr/bin/getent", "/usr/bin/ssh-keyscan")
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "LANG": "C"}
STREAM_LIMIT = 4096
FILE_LIMIT = 1024 * 1024
TOOL_LIMIT = 16 * 1024 * 1024
JSON_LIMIT = 500 * 1024
TIMEOUT = 20.0


def _canonical(value):
    return json.dumps(value, allow_nan=False, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def _stat(value):
    return {"device": value.st_dev, "gid": value.st_gid, "inode": value.st_ino, "mode": value.st_mode,
            "mtime_ns": value.st_mtime_ns, "size": value.st_size, "uid": value.st_uid}


def _read(path, limit):
    before_name = os.lstat(path)
    link_target = os.readlink(path) if stat.S_ISLNK(before_name.st_mode) else None
    flags = os.O_RDONLY
    if hasattr(os, "O_CLOEXEC"):
        flags |= os.O_CLOEXEC
    fd = os.open(path, flags)
    try:
        before_fd = os.fstat(fd)
        if not stat.S_ISREG(before_fd.st_mode):
            raise RuntimeError("opened_type")
        chunks = []
        total = 0
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            total += len(chunk)
            if total > limit:
                raise RuntimeError("file_size")
            chunks.append(chunk)
        after_fd = os.fstat(fd)
    finally:
        os.close(fd)
    after_name = os.lstat(path)
    if _stat(before_name) != _stat(after_name) or _stat(before_fd) != _stat(after_fd) or total != before_fd.st_size:
        raise RuntimeError("file_changed")
    raw = b"".join(chunks)
    return {
        "content_sha256": hashlib.sha256(raw).hexdigest(),
        "opened": _stat(before_fd),
        "path": _stat(before_name),
        "symlink_target_sha256": (hashlib.sha256(link_target.encode("utf-8")).hexdigest() if link_target is not None else None),
    }, raw


def _stream(raw):
    if type(raw) is not bytes or len(raw) > STREAM_LIMIT:
        raise RuntimeError("stream")
    return {"bytes": len(raw), "content_b64": base64.b64encode(raw).decode("ascii"), "sha256": hashlib.sha256(raw).hexdigest()}


def _argv_sha256(argv):
    return hashlib.sha256(b"\0".join(item.encode("utf-8") for item in argv)).hexdigest()


def _run(index, phase, round_index, target_kind, target, family, argv):
    process = None
    selector = None
    stdout_raw = b""
    stderr_raw = b""
    failure_kind = None
    child_started = False
    child_exit_confirmed = False
    cleanup_attempted = False
    try:
        process = subprocess.Popen(argv, close_fds=True, env=ENV, shell=False, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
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
                buffers[key.fileobj].extend(chunk)
                if len(buffers[key.fileobj]) > STREAM_LIMIT:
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
        for stream in (getattr(process, "stdout", None), getattr(process, "stderr", None)):
            if stream is not None:
                try:
                    stream.close()
                except BaseException:
                    if failure_kind is None:
                        failure_kind = "stream_close_failure"
    return {
        "address_family": family, "argv_sha256": _argv_sha256(argv), "child_exit_confirmed": child_exit_confirmed,
        "child_started": child_started, "cleanup_attempted": cleanup_attempted, "failure_kind": failure_kind,
        "index": index, "phase": phase, "returncode": process.returncode if child_exit_confirmed else None,
        "round": round_index, "stderr": _stream(stderr_raw), "stdout": _stream(stdout_raw),
        "target": target, "target_kind": target_kind,
    }


def _parse_getent(raw):
    text = raw.decode("utf-8", errors="strict")
    result = set()
    for line in text.splitlines():
        fields = line.split()
        if len(fields) < 2 or fields[1] not in ("STREAM", "DGRAM", "RAW"):
            raise RuntimeError("getent_format")
        address = ipaddress.ip_address(fields[0])
        result.add(str(address))
    if not result:
        raise RuntimeError("getent_empty")
    return tuple(sorted(result, key=lambda item: (ipaddress.ip_address(item).version, int(ipaddress.ip_address(item)))))


def _hosts_nodes(raw):
    text = raw.decode("utf-8", errors="strict")
    result = {node: set() for node in NODES}
    for line in text.splitlines():
        fields = line.split("#", 1)[0].split()
        if len(fields) < 2:
            continue
        names = {item.lower() for item in fields[1:]}
        selected = names.intersection(NODES)
        if not selected:
            continue
        address = str(ipaddress.ip_address(fields[0]))
        for node in selected:
            result[node].add(address)
    return {node: sorted(values, key=lambda item: (ipaddress.ip_address(item).version, int(ipaddress.ip_address(item)))) for node, values in result.items()}


def _nsswitch_hosts(raw):
    text = raw.decode("utf-8", errors="strict")
    rows = []
    for line in text.splitlines():
        body = line.split("#", 1)[0].strip()
        if body.lower().startswith("hosts:"):
            rows.append(body.split(":", 1)[1].split())
    if len(rows) != 1 or not rows[0]:
        raise RuntimeError("nsswitch_hosts")
    return rows[0]


def _snapshot(limit):
    identities = {}
    contents = {}
    for path in FILES:
        identity, raw = _read(path, limit)
        identities[path] = identity
        contents[path] = raw
    return {
        "etc_hosts_nodes": _hosts_nodes(contents["/etc/hosts"]),
        "files": identities,
        "nsswitch_hosts_order": _nsswitch_hosts(contents["/etc/nsswitch.conf"]),
    }


def _tool_snapshot():
    return {path: _read(path, TOOL_LIMIT)[0] for path in TOOLS}


def _emit(value):
    raw = _canonical(value)
    if len(raw) + 1 > JSON_LIMIT:
        raise RuntimeError("json_size")
    sys.stdout.buffer.write(raw + b"\n")
    sys.stdout.buffer.flush()


def main():
    if os.geteuid() == 0:
        raise RuntimeError("root_forbidden")
    files_before = _snapshot(FILE_LIMIT)
    tools_before = _tool_snapshot()
    operations = []
    failure = None
    mappings = {node: [] for node in NODES}
    index = 1
    for round_index in ROUNDS:
        for node in NODES:
            argv = ("/usr/bin/getent", "ahosts", node)
            record = _run(index, "mapping", round_index, "node_name", node, None, argv)
            operations.append(record)
            index += 1
            if record["failure_kind"] is not None:
                failure = record
                break
            try:
                if record["returncode"] != 0:
                    record["failure_kind"] = "operation_nonzero"
                    failure = record
                    break
                if record["stderr"]["bytes"] != 0:
                    record["failure_kind"] = "unexpected_stderr"
                    failure = record
                    break
                mappings[node].append(_parse_getent(base64.b64decode(record["stdout"]["content_b64"])))
            except BaseException:
                record["failure_kind"] = "mapping_parse_failure"
                failure = record
                break
        if failure is not None:
            break
    mapping_stable = all(len(mappings[node]) == 2 and mappings[node][0] == mappings[node][1] for node in NODES)
    unique_ips = sorted({ip for values in mappings.values() for observed in values for ip in observed},
                        key=lambda item: (ipaddress.ip_address(item).version, int(ipaddress.ip_address(item))))
    mapping_admissible = mapping_stable and 0 < len(unique_ips) <= MAX_UNIQUE_IPS
    if failure is None and mapping_admissible:
        for round_index in ROUNDS:
            targets = [("node_name", node, None) for node in NODES]
            targets += [("numeric_ip", address, "ipv4" if ipaddress.ip_address(address).version == 4 else "ipv6") for address in unique_ips]
            for target_kind, target, family in targets:
                if target_kind == "node_name":
                    argv = ("/usr/bin/ssh-keyscan", "-T", "10", "-t", "ecdsa,ed25519", target)
                else:
                    argv = ("/usr/bin/ssh-keyscan", "-4" if family == "ipv4" else "-6", "-T", "10", "-t", "ecdsa,ed25519", target)
                record = _run(index, "keyscan", round_index, target_kind, target, family, argv)
                operations.append(record)
                index += 1
                if record["failure_kind"] is not None:
                    failure = record
                    break
                if record["returncode"] != 0:
                    record["failure_kind"] = "operation_nonzero"
                    failure = record
                    break
            if failure is not None:
                break
    files_after = _snapshot(FILE_LIMIT)
    tools_after = _tool_snapshot()
    status = "operation_failure" if failure is not None else ("observation_completed" if mapping_admissible else "mapping_not_admissible")
    _emit({
        "direct_known_hosts_or_project_file_write_performed": False,
        "dns_or_nss_network_connections_may_have_occurred": any(item["phase"] == "mapping" and item["child_started"] for item in operations),
        "effective_uid": os.geteuid(), "failure": failure, "files_after": files_after, "files_before": files_before,
        "helper_sha256": __helper_sha256__, "infrastructure_logging_side_effects_excluded": False,
        "internal_authenticated_ssh_or_remote_command_attempted": False,
        "internal_keyscan_invocation_count": sum(1 for item in operations if item["phase"] == "keyscan" and item["child_started"]),
        "internal_keyscan_network_connection_count_observed": False,
        "internal_keyscan_network_connections_may_have_occurred": any(item["phase"] == "keyscan" and item["child_started"] for item in operations),
        "mapping_admissible": mapping_admissible,
        "mapping_network_connection_count_observed": False,
        "max_unique_ips": MAX_UNIQUE_IPS, "operations": operations,
        "preexisting_process_control_performed": False, "privilege_elevation_attempted": False,
        "resolved_unique_ips": unique_ips, "schema": SCHEMA, "scientific_process_started": False,
        "scientific_use": False, "status": status, "tools_after": tools_after, "tools_before": tools_before,
        "trust_approval_performed": False,
    })


try:
    main()
except BaseException:
    try:
        _emit({"direct_known_hosts_or_project_file_write_performed": False, "effective_uid": os.geteuid(),
               "helper_sha256": __helper_sha256__, "internal_authenticated_ssh_or_remote_command_attempted": False,
               "privilege_elevation_attempted": False, "schema": SCHEMA + "_blocked", "scientific_process_started": False,
               "scientific_use": False, "trust_approval_performed": False})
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
    "\nexec(compile(s,'<hpc-node-mapping-observer-v1>','exec',dont_inherit=True),"
    "{'__name__':'__main__','__helper_sha256__':sys.argv[2]})"
)
VERIFIER_SOURCE_SHA256 = hashlib.sha256(VERIFIER_SOURCE.encode("utf-8")).hexdigest()
ROOT_HELPER_SOURCE_B64 = base64.b64encode(ROOT_HELPER_SOURCE_BYTES).decode("ascii")
EXPECTED_COMMAND_ARGV = (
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
            value, allow_nan=False, ensure_ascii=False, separators=(",", ":"), sort_keys=True
        ).encode("utf-8")
    except (TypeError, ValueError):
        raise MappingObservationError("value is not canonical JSON") from None


def _reject_constant(_value: str) -> NoReturn:
    raise MappingObservationError("JSON constant is not finite")


def _object_without_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MappingObservationError("JSON object has duplicate keys")
        result[key] = value
    return result


def _strict_json_line(raw: bytes) -> dict[str, Any]:
    if type(raw) is not bytes or not raw.endswith(b"\n") or raw.count(b"\n") != 1:
        raise MappingObservationError("helper stdout is not one JSON line")
    payload = raw[:-1]
    try:
        value = json.loads(
            payload.decode("utf-8", errors="strict"),
            object_pairs_hook=_object_without_duplicates,
            parse_constant=_reject_constant,
        )
    except MappingObservationError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise MappingObservationError("helper stdout is not strict JSON") from None
    if type(value) is not dict or _canonical_bytes(value) != payload:
        raise MappingObservationError("helper stdout is not canonical JSON")
    return value


def _exact_dict(value: object, keys: set[str], label: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        raise MappingObservationError(f"{label} fields differ")
    return value


def _sha(value: object, label: str) -> str:
    if type(value) is not str or HASH_RE.fullmatch(value) is None:
        raise MappingObservationError(f"{label} is not SHA-256")
    return value


def _stream(value: object, label: str) -> bytes:
    record = _exact_dict(value, {"bytes", "content_b64", "sha256"}, label)
    if (
        type(record["bytes"]) is not int
        or not 0 <= record["bytes"] <= 4096
        or type(record["content_b64"]) is not str
    ):
        raise MappingObservationError(f"{label} differs")
    _sha(record["sha256"], label + " hash")
    try:
        raw = base64.b64decode(record["content_b64"].encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error):
        raise MappingObservationError(f"{label} differs") from None
    if len(raw) != record["bytes"] or hashlib.sha256(raw).hexdigest() != record["sha256"]:
        raise MappingObservationError(f"{label} identity differs")
    return raw


def _stat_record(value: object, label: str) -> dict[str, Any]:
    record = _exact_dict(
        value, {"device", "gid", "inode", "mode", "mtime_ns", "size", "uid"}, label
    )
    for field in record:
        if type(record[field]) is not int or record[field] < 0:
            raise MappingObservationError(f"{label} {field} differs")
    return dict(record)


def _file_record(value: object, label: str) -> dict[str, Any]:
    record = _exact_dict(
        value, {"content_sha256", "opened", "path", "symlink_target_sha256"}, label
    )
    _sha(record["content_sha256"], label + " content")
    opened = _stat_record(record["opened"], label + " opened")
    path = _stat_record(record["path"], label + " path")
    if not stat.S_ISREG(opened["mode"]) or not (
        stat.S_ISREG(path["mode"]) or stat.S_ISLNK(path["mode"])
    ):
        raise MappingObservationError(f"{label} type differs")
    link_hash = record["symlink_target_sha256"]
    if stat.S_ISLNK(path["mode"]):
        _sha(link_hash, label + " symlink")
    elif link_hash is not None or path != opened:
        raise MappingObservationError(f"{label} path identity differs")
    return {
        "content_sha256": record["content_sha256"],
        "opened": opened,
        "path": path,
        "symlink_target_sha256": link_hash,
    }


def _snapshot(value: object, label: str) -> dict[str, Any]:
    record = _exact_dict(value, {"etc_hosts_nodes", "files", "nsswitch_hosts_order"}, label)
    files = _exact_dict(
        record["files"], {"/etc/hosts", "/etc/nsswitch.conf", "/etc/resolv.conf"}, label + " files"
    )
    parsed_files = {path: _file_record(files[path], label + " " + path) for path in sorted(files)}
    hosts = _exact_dict(record["etc_hosts_nodes"], set(NODES), label + " hosts nodes")
    parsed_hosts: dict[str, list[str]] = {}
    for node in NODES:
        values = hosts[node]
        if type(values) is not list or len(values) > MAX_UNIQUE_IPS:
            raise MappingObservationError(f"{label} host mapping differs")
        parsed_hosts[node] = _canonical_ips(values, label + " host mapping")
        if parsed_hosts[node] != values:
            raise MappingObservationError(f"{label} host mapping ordering differs")
    order = record["nsswitch_hosts_order"]
    if (
        type(order) is not list
        or not order
        or len(order) > 32
        or any(type(item) is not str or not item or len(item) > 128 for item in order)
    ):
        raise MappingObservationError(f"{label} nsswitch order differs")
    return {
        "etc_hosts_nodes": parsed_hosts,
        "files": parsed_files,
        "nsswitch_hosts_order": list(order),
    }


def _canonical_ips(values: object, label: str) -> list[str]:
    if type(values) is not list or any(type(item) is not str for item in values):
        raise MappingObservationError(f"{label} differs")
    try:
        parsed = [ipaddress.ip_address(item) for item in values]
    except ValueError:
        raise MappingObservationError(f"{label} contains nonnumeric address") from None
    if any(str(item) != raw for item, raw in zip(parsed, values, strict=True)) or len(
        set(values)
    ) != len(values):
        raise MappingObservationError(f"{label} is not canonical")
    ordered = sorted(
        values,
        key=lambda item: (ipaddress.ip_address(item).version, int(ipaddress.ip_address(item))),
    )
    return ordered


def _parse_getent(raw: bytes, label: str) -> list[str]:
    try:
        text = raw.decode("utf-8", errors="strict")
        values = []
        for line in text.splitlines():
            fields = line.split()
            if len(fields) < 2 or fields[1] not in {"STREAM", "DGRAM", "RAW"}:
                raise ValueError()
            address = ipaddress.ip_address(fields[0])
            values.append(str(address))
    except (UnicodeDecodeError, ValueError):
        raise MappingObservationError(f"{label} differs") from None
    result = sorted(
        set(values),
        key=lambda item: (ipaddress.ip_address(item).version, int(ipaddress.ip_address(item))),
    )
    if not result:
        raise MappingObservationError(f"{label} is empty")
    return result


def _ssh_wire(blob: bytes, key_type: str, label: str) -> None:
    fields = []
    offset = 0
    while offset < len(blob):
        if offset + 4 > len(blob):
            raise MappingObservationError(f"{label} wire format differs")
        length = int.from_bytes(blob[offset : offset + 4], "big")
        offset += 4
        if length > len(blob) - offset:
            raise MappingObservationError(f"{label} wire format differs")
        fields.append(blob[offset : offset + length])
        offset += length
    if not fields or fields[0] != key_type.encode("ascii"):
        raise MappingObservationError(f"{label} embedded type differs")
    body = fields[1:]
    valid = (key_type == "ssh-ed25519" and len(body) == 1 and len(body[0]) == 32) or (
        key_type.startswith("ecdsa-sha2-")
        and len(body) == 2
        and body[0] == key_type.removeprefix("ecdsa-sha2-").encode("ascii")
        and len(body[1]) >= 33
    )
    if not valid:
        raise MappingObservationError(f"{label} wire structure differs")


def _keyscan(raw: bytes, label: str, expected_host: str) -> dict[str, list[str]]:
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise MappingObservationError(f"{label} is not UTF-8") from None
    result = {"ecdsa": set(), "ed25519": set()}
    for line in text.splitlines():
        body = line.strip()
        if not body or body.startswith("#"):
            continue
        fields = body.split()
        expected_hosts = {expected_host, f"[{expected_host}]:22"}
        if (
            len(fields) != 3
            or fields[0] not in expected_hosts
            or fields[1]
            not in {
                "ecdsa-sha2-nistp256",
                "ecdsa-sha2-nistp384",
                "ecdsa-sha2-nistp521",
                "ssh-ed25519",
            }
        ):
            raise MappingObservationError(f"{label} key line differs")
        try:
            blob = base64.b64decode(fields[2].encode("ascii"), validate=True)
        except (UnicodeEncodeError, binascii.Error):
            raise MappingObservationError(f"{label} key material differs") from None
        _ssh_wire(blob, fields[1], label)
        fingerprint = "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode(
            "ascii"
        ).rstrip("=")
        result["ed25519" if fields[1] == "ssh-ed25519" else "ecdsa"].add(fingerprint)
    return {key: sorted(values) for key, values in result.items()}


def _argv_sha256(argv: Sequence[str]) -> str:
    return hashlib.sha256(b"\0".join(item.encode("utf-8") for item in argv)).hexdigest()


def _expected_operations(
    unique_ips: list[str], observed_count: int | None = None
) -> list[tuple[int, str, int, str, str, str | None, tuple[str, ...]]]:
    result = []
    index = 1
    for round_index in ROUNDS:
        for node in NODES:
            result.append(
                (
                    index,
                    "mapping",
                    round_index,
                    "node_name",
                    node,
                    None,
                    ("/usr/bin/getent", "ahosts", node),
                )
            )
            index += 1
    if observed_count is not None and observed_count < 14:
        return result[:observed_count]
    for round_index in ROUNDS:
        for node in NODES:
            result.append(
                (
                    index,
                    "keyscan",
                    round_index,
                    "node_name",
                    node,
                    None,
                    ("/usr/bin/ssh-keyscan", "-T", "10", "-t", "ecdsa,ed25519", node),
                )
            )
            index += 1
        for address in unique_ips:
            family = "ipv4" if ipaddress.ip_address(address).version == 4 else "ipv6"
            result.append(
                (
                    index,
                    "keyscan",
                    round_index,
                    "numeric_ip",
                    address,
                    family,
                    (
                        "/usr/bin/ssh-keyscan",
                        "-4" if family == "ipv4" else "-6",
                        "-T",
                        "10",
                        "-t",
                        "ecdsa,ed25519",
                        address,
                    ),
                )
            )
            index += 1
    return result


def _parse_helper(raw: bytes) -> dict[str, Any]:
    value = _strict_json_line(raw)
    keys = {
        "direct_known_hosts_or_project_file_write_performed",
        "dns_or_nss_network_connections_may_have_occurred",
        "effective_uid",
        "failure",
        "files_after",
        "files_before",
        "helper_sha256",
        "infrastructure_logging_side_effects_excluded",
        "internal_authenticated_ssh_or_remote_command_attempted",
        "internal_keyscan_invocation_count",
        "internal_keyscan_network_connection_count_observed",
        "internal_keyscan_network_connections_may_have_occurred",
        "mapping_admissible",
        "mapping_network_connection_count_observed",
        "max_unique_ips",
        "operations",
        "preexisting_process_control_performed",
        "privilege_elevation_attempted",
        "resolved_unique_ips",
        "schema",
        "scientific_process_started",
        "scientific_use",
        "status",
        "tools_after",
        "tools_before",
        "trust_approval_performed",
    }
    record = _exact_dict(value, keys, "helper")
    if (
        record["schema"] != HELPER_SCHEMA
        or record["helper_sha256"] != ROOT_HELPER_SOURCE_SHA256
        or type(record["effective_uid"]) is not int
        or record["effective_uid"] <= 0
        or type(record["max_unique_ips"]) is not int
        or record["max_unique_ips"] != MAX_UNIQUE_IPS
        or type(record["status"]) is not str
        or record["status"]
        not in {"observation_completed", "mapping_not_admissible", "operation_failure"}
        or record["direct_known_hosts_or_project_file_write_performed"] is not False
        or record["infrastructure_logging_side_effects_excluded"] is not False
        or record["internal_authenticated_ssh_or_remote_command_attempted"] is not False
        or record["mapping_network_connection_count_observed"] is not False
        or record["internal_keyscan_network_connection_count_observed"] is not False
        or record["preexisting_process_control_performed"] is not False
        or record["privilege_elevation_attempted"] is not False
        or record["scientific_process_started"] is not False
        or record["scientific_use"] is not False
        or record["trust_approval_performed"] is not False
        or type(record["operations"]) is not list
        or type(record["mapping_admissible"]) is not bool
        or type(record["internal_keyscan_invocation_count"]) is not int
        or record["internal_keyscan_invocation_count"] < 0
    ):
        raise MappingObservationError("helper contract differs")
    before = _snapshot(record["files_before"], "files before")
    after = _snapshot(record["files_after"], "files after")
    tool_paths = {"/usr/bin/getent", "/usr/bin/ssh-keyscan"}
    tools_before = _exact_dict(record["tools_before"], tool_paths, "tools before")
    tools_after = _exact_dict(record["tools_after"], tool_paths, "tools after")
    tools = {path: _file_record(tools_before[path], path) for path in sorted(tool_paths)}
    if any(tools[path] != _file_record(tools_after[path], path + " after") for path in tools):
        raise MappingObservationError("observation tool changed")
    unique_ips = _canonical_ips(record["resolved_unique_ips"], "resolved IPs")
    if unique_ips != record["resolved_unique_ips"]:
        raise MappingObservationError("resolved IP ordering differs")
    operations = record["operations"]
    expected = _expected_operations(unique_ips)
    if len(operations) > len(expected):
        raise MappingObservationError("operation count differs")
    parsed = {}
    unconfirmed = False
    for value_operation, descriptor in zip(operations, expected[: len(operations)], strict=True):
        operation = _exact_dict(
            value_operation,
            {
                "address_family",
                "argv_sha256",
                "child_exit_confirmed",
                "child_started",
                "cleanup_attempted",
                "failure_kind",
                "index",
                "phase",
                "returncode",
                "round",
                "stderr",
                "stdout",
                "target",
                "target_kind",
            },
            "operation",
        )
        index, phase, round_index, target_kind, target, family, argv = descriptor
        if (
            type(operation["index"]) is not int
            or type(operation["phase"]) is not str
            or type(operation["round"]) is not int
            or type(operation["target_kind"]) is not str
            or type(operation["target"]) is not str
            or (
                operation["address_family"] is not None
                and type(operation["address_family"]) is not str
            )
            or type(operation["argv_sha256"]) is not str
            or (
                operation["index"],
                operation["phase"],
                operation["round"],
                operation["target_kind"],
                operation["target"],
                operation["address_family"],
                operation["argv_sha256"],
            )
            != (index, phase, round_index, target_kind, target, family, _argv_sha256(argv))
        ):
            raise MappingObservationError("operation identity differs")
        if (
            type(operation["child_started"]) is not bool
            or type(operation["child_exit_confirmed"]) is not bool
            or type(operation["cleanup_attempted"]) is not bool
            or operation["failure_kind"]
            not in {
                None,
                "mapping_parse_failure",
                "operation_nonzero",
                "runner_exception",
                "stream_close_failure",
                "stream_too_large",
                "timeout",
                "unexpected_stderr",
            }
            or (operation["returncode"] is not None and type(operation["returncode"]) is not int)
            or (operation["child_exit_confirmed"] is not (type(operation["returncode"]) is int))
            or (
                operation["failure_kind"] is None
                and (not operation["child_started"] or not operation["child_exit_confirmed"])
            )
        ):
            raise MappingObservationError("operation state differs")
        stdout = _stream(operation["stdout"], "operation stdout")
        stderr = _stream(operation["stderr"], "operation stderr")
        parsed[(round_index, target_kind, target, phase)] = {
            "failure_kind": operation["failure_kind"],
            "returncode": operation["returncode"],
            "stderr": stderr,
            "stdout": stdout,
        }
        unconfirmed = unconfirmed or (
            operation["child_started"] and not operation["child_exit_confirmed"]
        )
    failure = record["failure"]
    if record["status"] == "operation_failure":
        if (
            not operations
            or type(failure) is not dict
            or _canonical_bytes(failure) != _canonical_bytes(operations[-1])
            or operations[-1]["failure_kind"] is None
        ):
            raise MappingObservationError("failure record differs")
    elif failure is not None or any(item["failure_kind"] is not None for item in operations):
        raise MappingObservationError("unexpected helper failure differs")
    mapping_rounds: dict[str, list[list[str]]] = {node: [] for node in NODES}
    mapping_commands_complete = True
    for round_index in ROUNDS:
        for node in NODES:
            item = parsed.get((round_index, "node_name", node, "mapping"))
            if (
                item is None
                or item["failure_kind"] is not None
                or item["returncode"] != 0
                or item["stderr"] != b""
            ):
                mapping_commands_complete = False
                continue
            try:
                mapping_rounds[node].append(_parse_getent(item["stdout"], node))
            except MappingObservationError:
                mapping_commands_complete = False
    mapping_stable = mapping_commands_complete and all(
        len(values) == 2 and values[0] == values[1] for values in mapping_rounds.values()
    )
    derived_ips = sorted(
        {address for values in mapping_rounds.values() for item in values for address in item},
        key=lambda item: (ipaddress.ip_address(item).version, int(ipaddress.ip_address(item))),
    )
    derived_admissible = mapping_stable and 0 < len(derived_ips) <= MAX_UNIQUE_IPS
    if (
        derived_ips != unique_ips
        or record["mapping_admissible"] is not derived_admissible
        or record["status"] == "observation_completed"
        and not derived_admissible
    ):
        raise MappingObservationError("mapping derivation differs")
    expected_full = _expected_operations(unique_ips)
    if record["status"] == "observation_completed" and len(operations) != len(expected_full):
        raise MappingObservationError("completed coverage differs")
    if record["status"] == "mapping_not_admissible" and len(operations) != 14:
        raise MappingObservationError("inadmissible mapping coverage differs")
    keyscan_attempts = sum(
        1 for item in operations if item["phase"] == "keyscan" and item["child_started"]
    )
    if (
        record["internal_keyscan_invocation_count"] != keyscan_attempts
        or record["internal_keyscan_network_connections_may_have_occurred"]
        is not (keyscan_attempts > 0)
        or record["dns_or_nss_network_connections_may_have_occurred"]
        is not any(item["phase"] == "mapping" and item["child_started"] for item in operations)
    ):
        raise MappingObservationError("network accounting differs")
    targets = [("node_name", node) for node in NODES] + [
        ("numeric_ip", address) for address in unique_ips
    ]
    scans = {}
    scan_complete = record["status"] == "observation_completed"
    for target_kind, target in targets:
        rounds = []
        for round_index in ROUNDS:
            item = parsed.get((round_index, target_kind, target, "keyscan"))
            if item is None or item["failure_kind"] is not None or item["returncode"] != 0:
                scan_complete = False
                continue
            observed = _keyscan(item["stdout"], target, target)
            rounds.append(observed)
            if item["stderr"] and not all(
                line.startswith(b"#") for line in item["stderr"].splitlines() if line
            ):
                scan_complete = False
        stable = len(rounds) == 2 and rounds[0] == rounds[1]
        scan_complete = scan_complete and stable and bool(rounds) and bool(rounds[-1]["ed25519"])
        scans[target] = {
            "fingerprints": rounds[-1] if rounds else None,
            "stable": stable,
            "target_kind": target_kind,
        }
    files_stable = before == after
    diagnostic_complete = derived_admissible and mapping_stable and scan_complete and files_stable
    nodes = {}
    for node in NODES:
        addresses = mapping_rounds[node][-1] if mapping_rounds[node] else []
        name_fp = scans.get(node, {}).get("fingerprints")
        ip_fps = {address: scans.get(address, {}).get("fingerprints") for address in addresses}
        nodes[node] = {
            "addresses": addresses,
            "ip_fingerprints": ip_fps,
            "name_fingerprints": name_fp,
        }
    return {
        "child_exit_unconfirmed": unconfirmed,
        "diagnostic_complete": diagnostic_complete,
        "effective_uid": record["effective_uid"],
        "files": before,
        "files_stable": files_stable,
        "mapping_stable": mapping_stable,
        "nodes": nodes,
        "resolved_unique_ips": unique_ips,
        "scan_complete": scan_complete,
        "scans": scans,
        "status": record["status"],
        "tools": tools,
        "internal_keyscan_invocation_count": keyscan_attempts,
        "internal_keyscan_network_connections_may_have_occurred": keyscan_attempts > 0,
        "dns_or_nss_network_connections_may_have_occurred": record[
            "dns_or_nss_network_connections_may_have_occurred"
        ],
    }


def _outer_stream(raw: bytes) -> dict[str, Any]:
    included = len(raw) <= MAX_INLINE_STREAM_BYTES
    return {
        "bytes": len(raw),
        "content_b64": base64.b64encode(raw).decode("ascii") if included else None,
        "content_included": included,
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def interpret_helper_result(stdout: bytes, stderr: bytes, returncode: int) -> dict[str, Any]:
    result = {
        "outer_helper_returncode": returncode,
        "outer_stderr": _outer_stream(stderr),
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
        observation = _parse_helper(stdout)
    except MappingObservationError:
        result.update(
            {
                "classification": "helper_stdout_not_valid_mapping_observation",
                "observation": None,
                "result_kind": "unknown_active",
            }
        )
        return result
    if observation["child_exit_unconfirmed"]:
        classification, result_kind = "helper_child_exit_unconfirmed", "unknown_active"
    elif observation["status"] == "operation_failure":
        classification, result_kind = "helper_operation_failure", "unknown_active"
    elif observation["diagnostic_complete"]:
        address_owners: dict[str, set[str]] = {}
        for node, value in observation["nodes"].items():
            for address in value["addresses"]:
                address_owners.setdefault(address, set()).add(node)
        shared_ip = any(len(owners) > 1 for owners in address_owners.values())
        all_name_sets = {
            json.dumps(value["name_fingerprints"], sort_keys=True)
            for value in observation["nodes"].values()
        }
        classification = (
            "stable_mapping_shared_numeric_endpoint"
            if shared_ip
            else (
                "stable_distinct_mapping_with_shared_presented_keys"
                if len(all_name_sets) == 1
                else "stable_distinct_mapping_and_key_presentations"
            )
        )
        result_kind = "diagnostic_result"
    else:
        classification, result_kind = "partial_or_unstable_mapping_observation", "diagnostic_result"
    result.update(
        {
            "classification": classification,
            "direct_known_hosts_or_project_file_write_performed": False,
            "dns_nss_and_keyscan_are_independent_trust_root": False,
            "fingerprint_approval_performed": False,
            "formal_hostkey_evidence": False,
            "independent_trust_root": False,
            "infrastructure_logging_side_effects_excluded": False,
            "internal_authenticated_ssh_or_remote_command_attempted": False,
            "mapping_observation_collected": result_kind == "diagnostic_result",
            "observation": observation,
            "privilege_elevation_attempted": False,
            "remote_secret_forwarded": False,
            "result_kind": result_kind,
            "scientific_use": False,
            "trust_approval_performed": False,
        }
    )
    return result


def _stable_file(path: Path, expected_sha256: str) -> bytes:
    try:
        resolved = path.resolve(strict=True)
        before = resolved.stat()
        payload = resolved.read_bytes()
        after = resolved.stat()
    except (OSError, RuntimeError):
        raise MappingObservationError("reviewed dependency unavailable") from None
    if (
        not stat.S_ISREG(before.st_mode)
        or (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
        or hashlib.sha256(payload).hexdigest() != expected_sha256
    ):
        raise MappingObservationError("reviewed dependency identity differs")
    return payload


def _load_base() -> types.ModuleType:
    source = _stable_file(BASE_DIAGNOSTIC_PATH, BASE_DIAGNOSTIC_SHA256)
    module = types.ModuleType("_reviewed_hostkey_one_round_base_for_mapping")
    module.__file__ = str(BASE_DIAGNOSTIC_PATH)
    module.__package__ = ""
    exec(compile(source, str(BASE_DIAGNOSTIC_PATH), "exec", dont_inherit=True), module.__dict__)
    return module


class _DiscardingStdin:
    def __init__(self, wrapped: Any, lifecycle: dict[str, Any] | None) -> None:
        self._wrapped = wrapped
        self.channel = wrapped.channel
        self._lifecycle = lifecycle

    @property
    def closed(self) -> bool:
        return self._wrapped.closed is True

    def write(self, value: object) -> None:
        if type(value) is not bytearray or not value or value[-1] != 0x0A:
            raise RuntimeError("suppressed stdin payload differs")
        if self._lifecycle is not None:
            self._lifecycle["remote_secret_forwarded"] = False
            self._lifecycle["stdin_payload_suppressed_locally"] = True
        return None

    def flush(self) -> None:
        return None

    def close(self) -> None:
        self._wrapped.close()


class _NoSecretHpcProxy:
    def __init__(self, wrapped: Any, lifecycle: dict[str, Any] | None) -> None:
        self._wrapped = wrapped
        self._lifecycle = lifecycle

    def exec_command(self, command: str, *, timeout: int) -> tuple[Any, Any, Any]:
        stdin, stdout, stderr = self._wrapped.exec_command(command, timeout=timeout)
        return _DiscardingStdin(stdin, self._lifecycle), stdout, stderr


def _verify_contract() -> None:
    argv_raw = _canonical_bytes(list(EXPECTED_COMMAND_ARGV))
    if (
        hashlib.sha256(ROOT_HELPER_SOURCE_BYTES).hexdigest() != ROOT_HELPER_SOURCE_SHA256
        or hashlib.sha256(VERIFIER_SOURCE.encode("utf-8")).hexdigest() != VERIFIER_SOURCE_SHA256
        or hashlib.sha256(EXPECTED_COMMAND.encode("utf-8")).hexdigest() != EXPECTED_COMMAND_SHA256
        or hashlib.sha256(argv_raw).hexdigest() != EXPECTED_COMMAND_ARGV_SHA256
        or tuple(shlex.split(EXPECTED_COMMAND)) != EXPECTED_COMMAND_ARGV
        or len(ROOT_HELPER_SOURCE_BYTES) > 32768
        or EXPECTED_COMMAND_ARGV[0] != "/usr/bin/env"
        or "/usr/bin/sudo" in EXPECTED_COMMAND_ARGV
        or any("\x00" in item or "\r" in item for item in EXPECTED_COMMAND_ARGV)
    ):
        raise MappingObservationError("embedded mapping helper identity differs")


def _prepare_runtime() -> types.ModuleType:
    module = _load_base()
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

    def verify_contract() -> None:
        try:
            _verify_contract()
        except MappingObservationError:
            raise module.DiagnosticError("embedded mapping helper identity differs") from None

    module._verify_embedded_contract = verify_contract
    original_execute = module.execute_single_helper

    def execute_no_remote_secret(
        hpc: Any,
        secrets: dict[str, bytearray],
        *,
        attempts: dict[str, int] | None = None,
        lifecycle: dict[str, Any] | None = None,
    ) -> tuple[bytes, bytes, int, bool]:
        return original_execute(
            _NoSecretHpcProxy(hpc, lifecycle), secrets, attempts=attempts, lifecycle=lifecycle
        )

    module.execute_single_helper = execute_no_remote_secret
    original_payload = module._base_payload

    def base_payload(self_sha256: str | None) -> dict[str, Any]:
        payload = original_payload(self_sha256)
        payload.update(
            {
                "direct_known_hosts_or_project_file_write_performed": False,
                "dns_nss_and_keyscan_are_independent_trust_root": False,
                "fingerprint_approval_performed": False,
                "formal_hostkey_evidence": False,
                "independent_trust_root": False,
                "infrastructure_logging_side_effects_excluded": False,
                "internal_authenticated_ssh_or_remote_command_attempted": False,
                "mapping_observation_collected": False,
                "privilege_elevation_attempted": False,
                "remote_secret_forwarded": False,
                "scientific_use": False,
                "trust_approval_performed": False,
            }
        )
        return payload

    module._base_payload = base_payload
    return module


def run(argv: Sequence[str] | None = None) -> int:
    try:
        runtime = _prepare_runtime()
    except MappingObservationError:
        payload = {
            "connection_attempted": False,
            "event": EVENT + "_blocked",
            "formal_hostkey_evidence": False,
            "independent_trust_root": False,
            "mapping_observation_collected": False,
            "privilege_elevation_attempted": False,
            "reason": "reviewed local dependency identity differs",
            "remote_project_file_write_performed": False,
            "remote_secret_forwarded": False,
            "schema": SCHEMA,
            "scientific_use": False,
            "status": "blocked",
            "trust_approval_performed": False,
        }
        print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
        return 2
    return runtime.run(argv)


if __name__ == "__main__":
    raise SystemExit(run())
