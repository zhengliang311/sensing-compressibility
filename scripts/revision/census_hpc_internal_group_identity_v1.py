# ruff: noqa: E501
"""One-shot, two-round, group-scoped HPC node self-identity census.

The no-argument entry point is local and performs no connection, privilege
elevation, write, or scientific computation.  Explicit ``--census`` is the
only live mode.  It reuses the hash-pinned GPU2-to-HPC transport and runs one
fixed in-memory root helper on the login node.  The helper reads the existing
root known_hosts file without changing it and opens exactly one authenticated
SSH session per node per round.

Internal SSH accepts only the historical ECDSA continuity credential.  The
seven literal numeric targets, HostKeyAlias values, strict host checking, and
read-only remote payload are fixed by this source.  The result is deliberately
group-scoped corroboration: the shared ECDSA key cannot prove physical or
per-node cryptographic identity, cannot approve a formal inventory, and cannot
authorize a scientific launch.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import builtins
import collections
import collections.abc
import hashlib
import json
import math
import os
import pathlib
import re
import secrets
import shlex
import stat
import sys
import threading
import time
import types
import typing
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, NoReturn

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REVISION = LOCAL_ROOT / "scripts/revision"
CENSUS_PATH = REVISION / "census_hpc_internal_group_identity_v1.py"
BASE_DIAGNOSTIC_PATH = REVISION / "diagnose_hpc_internal_hostkey_one_round_v1.py"
BASE_DIAGNOSTIC_SHA256 = "440b0f837cc666bdf00db2e6aadb29474c3b7f5eabbe898c8060fd3421ea6493"
SCOPE_OBSERVER_PATH = REVISION / "observe_hpc_internal_hostkey_scope_v1.py"
SCOPE_OBSERVER_SHA256 = "937fd7dd68d9be20fa81d3ee0e2cc57289f13f0ac95daae5bba38915594b4347"
SCOPE_OBSERVER_TEST_PATH = LOCAL_ROOT / "tests/test_observe_hpc_internal_hostkey_scope_v1.py"
SCOPE_OBSERVER_TEST_SHA256 = "df511b8a1ed39cd2a85433b31d9648609d072da81f14b45a8f2699730334277c"
MAPPING_OBSERVER_PATH = REVISION / "observe_hpc_internal_node_mapping_v1.py"
MAPPING_OBSERVER_SHA256 = "dc2aaed840b4911965ad1f5e56d05c9dd8c5fca4ed5cd1bfa536035ebf8a640c"
MAPPING_OBSERVER_TEST_PATH = LOCAL_ROOT / "tests/test_observe_hpc_internal_node_mapping_v1.py"
MAPPING_OBSERVER_TEST_SHA256 = "44c3e8dae10cc4caaf0e41f59e9518d24419e5808344a395f6fcd4da1f65cc4a"

SCHEMA = "hpc_internal_group_self_identity_census_v1"
HELPER_SCHEMA = "hpc_internal_group_self_identity_root_helper_v1"
REMOTE_SCHEMA = "hpc_internal_group_self_identity_node_response_v1"
EVENT = "hpc_internal_group_self_identity_census"
NODES = tuple(f"node{number:03d}" for number in range(1, 8))
NODE_IPS = {node: f"10.141.0.{index}" for index, node in enumerate(NODES, start=1)}
ROUNDS = (1, 2)
EXPECTED_OPERATION_COUNT = len(NODES) * len(ROUNDS)
EXPECTED_ECDSA_FINGERPRINT = "SHA256:h70jARBrAh9OmOO5ZuMqGReLWRb+BVCLNOHvtbOg7Fg"
EXPECTED_KNOWN_HOSTS_SHA256 = "76c9705d7ea6d49d6e6c2d60f0bf13103559189990c9bd9bfff2d1d8e163cbf0"
EXPECTED_KNOWN_HOSTS_BYTES = 4011
GROUP_CREDENTIAL_SCOPE = "shared_cluster_group_ecdsa_continuity"
KNOWN_HOSTS = "/root/.ssh/known_hosts"
INTERNAL_USER = "zhengliang01"
MAX_HELPER_STDOUT_BYTES = 512 * 1024
MAX_HELPER_STDERR_BYTES = 32 * 1024
MAX_REMOTE_STDOUT_BYTES = 16 * 1024
MAX_REMOTE_STDERR_BYTES = 4096
MAX_INLINE_STREAM_BYTES = 16 * 1024
HASH_RE = re.compile(r"[0-9a-f]{64}")
CHALLENGE_RE = re.compile(r"[0-9a-f]{64}")
NODE_RE = re.compile(r"node00[1-7]")
TRUSTED_IMPORT = builtins.__import__
TRUSTED_COLLECTIONS_ABC = collections.abc


class CensusError(RuntimeError):
    """The fixed census or its local interpretation failed closed."""


REMOTE_SOURCE = r"""import base64
import hashlib
import ipaddress
import json
import os
import re
import stat

SCHEMA = "hpc_internal_group_self_identity_node_response_v1"
KEY_PATH = "/etc/ssh/ssh_host_ecdsa_key.pub"
DMI_PATH = "/sys/class/dmi/id/product_uuid"
MACHINE_PATH = "/etc/machine-id"
BOOT_PATH = "/proc/sys/kernel/random/boot_id"
HASH_RE = re.compile(r"[0-9a-f]{64}")
NODE_RE = re.compile(r"node00[1-7]")
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
MACHINE_RE = re.compile(r"[0-9a-f]{32}")


def _canonical(value):
    return json.dumps(value, allow_nan=False, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def _read_regular(path, limit):
    before = os.lstat(path)
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
        raise ValueError("path type")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags)
    try:
        opened_before = os.fstat(fd)
        if not stat.S_ISREG(opened_before.st_mode) or (before.st_dev, before.st_ino) != (opened_before.st_dev, opened_before.st_ino):
            raise ValueError("path race")
        chunks = []
        total = 0
        while True:
            chunk = os.read(fd, 4096)
            if not chunk:
                break
            total += len(chunk)
            if total > limit:
                raise ValueError("file limit")
            chunks.append(chunk)
        opened_after = os.fstat(fd)
    finally:
        os.close(fd)
    after = os.lstat(path)
    identity = lambda value: (value.st_dev, value.st_ino, value.st_mode, value.st_size, value.st_mtime_ns)
    if identity(before) != identity(opened_before) or identity(opened_before) != identity(opened_after) or identity(opened_after) != identity(after):
        raise ValueError("file changed")
    return b"".join(chunks)


def _text(path, limit):
    raw = _read_regular(path, limit)
    if b"\x00" in raw:
        raise ValueError("nul")
    return raw.decode("ascii", errors="strict").strip().lower()


def _domain_hash(domain, value):
    return hashlib.sha256(domain.encode("ascii") + b"\0" + value.encode("ascii")).hexdigest()


def main():
    node = __expected_node__
    expected_ip = __expected_ip__
    operation_challenge = __operation_challenge__
    operation_index = __operation_index__
    round_index = __round_index__
    connection = __ssh_connection__
    node_number = int(node[-3:]) if NODE_RE.fullmatch(node) is not None else 0
    if (
        NODE_RE.fullmatch(node) is None
        or HASH_RE.fullmatch(operation_challenge) is None
        or type(operation_index) is not int
        or type(round_index) is not int
        or round_index not in (1, 2)
        or operation_index != (round_index - 1) * 7 + node_number
    ):
        raise ValueError("fixed argument")
    if str(ipaddress.ip_address(expected_ip)) != expected_ip:
        raise ValueError("expected ip")
    connection_fields = connection.split()
    if len(connection_fields) != 4 or str(ipaddress.ip_address(connection_fields[2])) != expected_ip:
        raise ValueError("ssh connection")
    hostname = os.uname().nodename.split(".", 1)[0]
    if NODE_RE.fullmatch(hostname) is None:
        raise ValueError("hostname")

    key_fields = _read_regular(KEY_PATH, 16384).decode("ascii", errors="strict").strip().split()
    if len(key_fields) not in (2, 3) or key_fields[0] != "ecdsa-sha2-nistp256":
        raise ValueError("host key")
    blob = base64.b64decode(key_fields[1].encode("ascii"), validate=True)
    if base64.b64encode(blob).decode("ascii") != key_fields[1] or len(blob) > 1024:
        raise ValueError("host key encoding")

    dmi = _text(DMI_PATH, 4096)
    machine = _text(MACHINE_PATH, 4096)
    boot = _text(BOOT_PATH, 4096)
    if UUID_RE.fullmatch(dmi) is None or MACHINE_RE.fullmatch(machine) is None or UUID_RE.fullmatch(boot) is None:
        raise ValueError("identity format")
    record = {
        "boot_id_sha256": _domain_hash("hpc-boot-id-v1", boot),
        "credential_scope": "shared_cluster_group_ecdsa_continuity",
        "dmi_uuid_sha256": _domain_hash("hpc-dmi-uuid-v1", dmi),
        "ecdsa_key_type": key_fields[0],
        "ecdsa_public_blob_b64": key_fields[1],
        "effective_uid": os.geteuid(),
        "expected_hostname": node,
        "expected_server_ip": expected_ip,
        "hostname_short": hostname,
        "machine_id_sha256": _domain_hash("hpc-machine-id-v1", machine),
        "operation_challenge": operation_challenge,
        "operation_index": operation_index,
        "physical_identity_verified": False,
        "raw_dmi_machine_boot_values_emitted": False,
        "remote_payload_sha256": __payload_sha256__,
        "round": round_index,
        "schema": SCHEMA,
        "scientific_process_started": False,
        "ssh_connection_server_ip": connection_fields[2],
        "writes_performed": False,
    }
    os.write(1, _canonical(record) + b"\n")


main()
"""
REMOTE_SOURCE_BYTES = REMOTE_SOURCE.encode("utf-8")
REMOTE_SOURCE_SHA256 = hashlib.sha256(REMOTE_SOURCE_BYTES).hexdigest()
REMOTE_SOURCE_B64 = base64.b64encode(REMOTE_SOURCE_BYTES).decode("ascii")

REMOTE_VERIFIER = (
    "import base64,hashlib,ipaddress,re,sys;"
    "\ntry:"
    "\n if len(sys.argv)!=9: raise ValueError()"
    "\n s=base64.b64decode(sys.argv[1].encode('ascii'),validate=True)"
    "\n if len(s)>32768 or hashlib.sha256(s).hexdigest()!=sys.argv[2]: raise ValueError()"
    "\n if re.fullmatch(r'node00[1-7]',sys.argv[3]) is None: raise ValueError()"
    "\n if str(ipaddress.ip_address(sys.argv[4]))!=sys.argv[4]: raise ValueError()"
    "\n if re.fullmatch(r'[0-9a-f]{64}',sys.argv[5]) is None: raise ValueError()"
    "\n if re.fullmatch(r'(?:[1-9]|1[0-4])',sys.argv[6]) is None: raise ValueError()"
    "\n if re.fullmatch(r'[12]',sys.argv[7]) is None: raise ValueError()"
    "\n oi=int(sys.argv[6]);ri=int(sys.argv[7]);nn=int(sys.argv[3][-3:])"
    "\n if oi!=(ri-1)*7+nn: raise ValueError()"
    "\n c=sys.argv[8].split()"
    "\n if len(c)!=4 or str(ipaddress.ip_address(c[2]))!=sys.argv[4]: raise ValueError()"
    "\nexcept BaseException: raise SystemExit(94)"
    "\nexec(compile(s,'<hpc-group-self-identity-node-v1>','exec',dont_inherit=True),"
    "{'__name__':'__main__','__payload_sha256__':sys.argv[2],'__expected_node__':sys.argv[3],"
    "'__expected_ip__':sys.argv[4],'__operation_challenge__':sys.argv[5],'__operation_index__':oi,"
    "'__round_index__':ri,'__ssh_connection__':sys.argv[8]})"
)
REMOTE_VERIFIER_SHA256 = hashlib.sha256(REMOTE_VERIFIER.encode("utf-8")).hexdigest()

ROOT_HELPER_SOURCE = r"""import base64
import hashlib
import hmac
import json
import os
import re
import selectors
import shlex
import signal
import stat
import subprocess
import time

SCHEMA = "hpc_internal_group_self_identity_root_helper_v1"
NODES = ("node001", "node002", "node003", "node004", "node005", "node006", "node007")
IPS = {node: "10.141.0.%d" % index for index, node in enumerate(NODES, 1)}
ROUNDS = (1, 2)
KNOWN_HOSTS = "/root/.ssh/known_hosts"
EXPECTED_FINGERPRINT = "SHA256:h70jARBrAh9OmOO5ZuMqGReLWRb+BVCLNOHvtbOg7Fg"
EXPECTED_KNOWN_HOSTS_SHA256 = "76c9705d7ea6d49d6e6c2d60f0bf13103559189990c9bd9bfff2d1d8e163cbf0"
EXPECTED_KNOWN_HOSTS_BYTES = 4011
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "LANG": "C"}
STDOUT_LIMIT = 16 * 1024
STDERR_LIMIT = 4096
TIMEOUT = 30.0
SSH_BASE = (
    "/usr/bin/ssh", "-n", "-T", "-F", "/dev/null",
    "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "ConnectionAttempts=1",
    "-o", "StrictHostKeyChecking=yes", "-o", "HostKeyAlgorithms=ecdsa-sha2-nistp256",
    "-o", "UserKnownHostsFile=/root/.ssh/known_hosts", "-o", "GlobalKnownHostsFile=/dev/null",
    "-o", "KnownHostsCommand=none",
    "-o", "UpdateHostKeys=no", "-o", "CheckHostIP=no", "-o", "VerifyHostKeyDNS=no",
    "-o", "CanonicalizeHostname=no", "-o", "ControlMaster=no", "-o", "ControlPath=none",
    "-o", "ControlPersist=no", "-o", "PasswordAuthentication=no",
    "-o", "KbdInteractiveAuthentication=no", "-o", "NumberOfPasswordPrompts=0",
    "-o", "HostbasedAuthentication=no", "-o", "GSSAPIAuthentication=no",
    "-o", "IdentitiesOnly=yes", "-o", "ClearAllForwardings=yes",
    "-o", "PermitLocalCommand=no", "-o", "ForwardAgent=no", "-o", "ForwardX11=no",
    "-o", "EscapeChar=none", "-o", "LogLevel=ERROR",
)
SHELL_PAYLOAD = 'exec /usr/bin/env -i PATH=/usr/bin:/bin LC_ALL=C LANG=C /usr/bin/python3 -I -B -S -c "$1" "$2" "$3" "$4" "$5" "$6" "$7" "$8" "$SSH_CONNECTION"'


def _canonical(value):
    return json.dumps(value, allow_nan=False, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def _argv_sha256(argv):
    return hashlib.sha256(_canonical(list(argv))).hexdigest()


def _operation_challenge(master, index, round_index, node, ip):
    raw = ("hpc-group-self-identity-operation-v1\0%s\0%d\0%d\0%s\0%s" % (master, index, round_index, node, ip)).encode("ascii")
    return hashlib.sha256(raw).hexdigest()


def _decode_b64(value, limit):
    encoded = value.encode("ascii")
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) > limit or base64.b64encode(raw).decode("ascii") != value:
        raise ValueError("known hosts base64")
    return raw


def _host_field_matches(field, node):
    if field.startswith("|1|"):
        parts = field.split("|")
        if len(parts) != 4 or parts[0] != "" or parts[1] != "1":
            raise ValueError("known hosts hash")
        salt = _decode_b64(parts[2], 1024)
        expected = _decode_b64(parts[3], 64)
        if not salt or len(expected) != 20:
            raise ValueError("known hosts hash")
        observed = hmac.new(salt, node.encode("ascii"), hashlib.sha1).digest()
        return hmac.compare_digest(observed, expected)
    if field.startswith("|") or "\\" in field:
        raise ValueError("known hosts host pattern")
    positive = False
    for item in field.split(","):
        negative = item.startswith("!")
        pattern = item[1:] if negative else item
        if not pattern:
            raise ValueError("known hosts host pattern")
        expression = "^" + re.escape(pattern.lower()).replace(r"\*", ".*").replace(r"\?", ".") + "$"
        matched = re.fullmatch(expression, node.lower()) is not None
        if negative and matched:
            return False
        positive = positive or matched
    return positive


def _known_hosts_bindings(raw):
    if len(raw) != EXPECTED_KNOWN_HOSTS_BYTES or hashlib.sha256(raw).hexdigest() != EXPECTED_KNOWN_HOSTS_SHA256:
        raise ValueError("known hosts content identity")
    text = raw.decode("ascii", errors="strict")
    if "\x00" in text:
        raise ValueError("known hosts nul")
    found = {node: [] for node in NODES}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        marker = fields[0] if fields and fields[0].startswith("@") else None
        offset = 1 if marker is not None else 0
        if len(fields) < offset + 3:
            raise ValueError("known hosts line")
        host_field, key_type, encoded = fields[offset : offset + 3]
        if key_type != "ecdsa-sha2-nistp256":
            continue
        matches = [node for node in NODES if _host_field_matches(host_field, node)]
        if not matches:
            continue
        if marker is not None:
            raise ValueError("known hosts marked ECDSA")
        blob = _decode_b64(encoded, 4096)
        fingerprint = "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode("ascii").rstrip("=")
        if fingerprint != EXPECTED_FINGERPRINT:
            raise ValueError("known hosts ECDSA fingerprint")
        for node in matches:
            found[node].append(fingerprint)
    if any(values != [EXPECTED_FINGERPRINT] for values in found.values()):
        raise ValueError("known hosts ECDSA alias cardinality")
    return {node: {"entry_count": 1, "fingerprint": values[0]} for node, values in found.items()}


def _snapshot_known_hosts():
    before = os.lstat(KNOWN_HOSTS)
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode) or before.st_uid != 0 or before.st_gid != 0 or (before.st_mode & 0o022) != 0:
        raise ValueError("known hosts type")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(KNOWN_HOSTS, flags)
    digest = hashlib.sha256()
    content = []
    total = 0
    try:
        opened_before = os.fstat(fd)
        if (before.st_dev, before.st_ino) != (opened_before.st_dev, opened_before.st_ino):
            raise ValueError("known hosts race")
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            total += len(chunk)
            if total > 4 * 1024 * 1024:
                raise ValueError("known hosts limit")
            digest.update(chunk)
            content.append(chunk)
        opened_after = os.fstat(fd)
    finally:
        os.close(fd)
    after = os.lstat(KNOWN_HOSTS)
    identity = lambda value: (value.st_dev, value.st_ino, value.st_mode, value.st_size, value.st_mtime_ns, value.st_uid, value.st_gid)
    if identity(before) != identity(opened_before) or identity(opened_before) != identity(opened_after) or identity(opened_after) != identity(after) or total != before.st_size:
        raise ValueError("known hosts changed")
    raw = b"".join(content)
    if total != EXPECTED_KNOWN_HOSTS_BYTES or digest.hexdigest() != EXPECTED_KNOWN_HOSTS_SHA256:
        raise ValueError("known hosts reviewed identity")
    return {
        "device": before.st_dev, "gid": before.st_gid, "inode": before.st_ino,
        "mode": before.st_mode, "mtime_ns": before.st_mtime_ns, "sha256": digest.hexdigest(),
        "size": before.st_size, "uid": before.st_uid,
        "ecdsa_alias_bindings": _known_hosts_bindings(raw),
    }


def _remote_command(index, round_index, node, ip, operation_challenge):
    argv = (
        "/bin/sh", "-c", SHELL_PAYLOAD, "hpc-group-census",
        __remote_verifier__, __remote_source_b64__, __remote_source_sha256__, node, ip, operation_challenge,
        str(index), str(round_index),
    )
    return shlex.join(argv)


def _ssh_argv(index, round_index, node, ip, master):
    operation_challenge = _operation_challenge(master, index, round_index, node, ip)
    return SSH_BASE + ("-o", "HostKeyAlias=" + node, "--", "zhengliang01@" + ip, _remote_command(index, round_index, node, ip, operation_challenge))


def _stream(raw):
    return {"bytes": len(raw), "content_b64": base64.b64encode(raw).decode("ascii"), "sha256": hashlib.sha256(raw).hexdigest()}


def _terminate(process):
    if process.poll() is None:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except BaseException:
            pass
        try:
            process.wait(timeout=1.0)
        except BaseException:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except BaseException:
                pass
            try:
                process.wait(timeout=1.0)
            except BaseException:
                pass
    return process.poll() is not None


def _run(index, round_index, node, ip, challenge):
    argv = _ssh_argv(index, round_index, node, ip, challenge)
    operation_challenge = _operation_challenge(challenge, index, round_index, node, ip)
    record = {
        "argv_sha256": _argv_sha256(argv), "child_exit_confirmed": False,
        "child_started": False, "cleanup_attempted": False, "expected_ip": ip,
        "failure_kind": None, "index": index, "node": node,
        "operation_challenge": operation_challenge, "returncode": None,
        "round": round_index, "stderr": _stream(b""), "stdout": _stream(b""),
    }
    process = None
    stdout = bytearray()
    stderr = bytearray()
    selector = selectors.DefaultSelector()
    deadline = time.monotonic() + TIMEOUT
    close_failed = False
    try:
        process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=ENV, close_fds=True, start_new_session=True)
        record["child_started"] = True
        for stream, label in ((process.stdout, "stdout"), (process.stderr, "stderr")):
            if stream is None:
                raise RuntimeError("pipe")
            os.set_blocking(stream.fileno(), False)
            selector.register(stream, selectors.EVENT_READ, label)
        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                record["failure_kind"] = "timeout"
                break
            for key, _ in selector.select(min(remaining, 0.25)):
                chunk = os.read(key.fileobj.fileno(), 4096)
                if not chunk:
                    selector.unregister(key.fileobj)
                    continue
                target = stdout if key.data == "stdout" else stderr
                target.extend(chunk)
                limit = STDOUT_LIMIT if key.data == "stdout" else STDERR_LIMIT
                if len(target) > limit:
                    record["failure_kind"] = "stream_too_large"
                    break
            if record["failure_kind"] is not None:
                break
        if record["failure_kind"] is None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                record["failure_kind"] = "timeout"
            else:
                try:
                    process.wait(timeout=remaining)
                except subprocess.TimeoutExpired:
                    record["failure_kind"] = "timeout"
        if record["failure_kind"] is not None:
            record["cleanup_attempted"] = True
            _terminate(process)
        record["child_exit_confirmed"] = process.poll() is not None
        if record["child_exit_confirmed"]:
            record["returncode"] = process.returncode
        if record["failure_kind"] is None and process.returncode != 0:
            record["failure_kind"] = "operation_nonzero"
        if record["failure_kind"] is None and stderr:
            record["failure_kind"] = "unexpected_stderr"
    except BaseException:
        record["failure_kind"] = record["failure_kind"] or "runner_exception"
        if process is not None:
            record["cleanup_attempted"] = True
            _terminate(process)
            record["child_exit_confirmed"] = process.poll() is not None
            record["returncode"] = process.returncode if record["child_exit_confirmed"] else None
    finally:
        try:
            selector.close()
        except BaseException:
            close_failed = True
        if process is not None:
            for stream in (process.stdout, process.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except BaseException:
                        close_failed = True
    if close_failed:
        record["failure_kind"] = record["failure_kind"] or "stream_close_failure"
        if process is not None:
            record["cleanup_attempted"] = True
            _terminate(process)
            record["child_exit_confirmed"] = process.poll() is not None
            record["returncode"] = process.returncode if record["child_exit_confirmed"] else None
    record["stdout"] = _stream(bytes(stdout))
    record["stderr"] = _stream(bytes(stderr))
    return record


def _emit(value):
    raw = _canonical(value)
    if len(raw) > 512 * 1024:
        raise ValueError("helper output limit")
    os.write(1, raw + b"\n")


def main():
    operations = []
    before = None
    after = None
    failure = None
    try:
        if os.geteuid() != 0 or len(__challenge__) != 64:
            raise ValueError("execution identity")
        before = _snapshot_known_hosts()
        index = 1
        for round_index in ROUNDS:
            for node in NODES:
                operation = _run(index, round_index, node, IPS[node], __challenge__)
                operations.append(operation)
                index += 1
                if operation["failure_kind"] is not None or operation["child_exit_confirmed"] is not True:
                    failure = operation["failure_kind"] or "child_exit_unconfirmed"
                    break
            if failure is not None:
                break
        after = _snapshot_known_hosts()
        status = "operation_failure" if failure is not None else ("completed" if before == after else "known_hosts_changed")
    except BaseException:
        status = "helper_internal_error"
        failure = failure or "helper_internal_error"
    _emit({
        "automatic_retry_allowed": False,
        "automatic_retry_performed": False,
        "challenge": __challenge__,
        "completed_operation_count": len(operations),
        "credential_scope": "shared_cluster_group_ecdsa_continuity",
        "ecdsa_expected_fingerprint": EXPECTED_FINGERPRINT,
        "ed25519_accepted": False,
        "effective_uid": os.geteuid(),
        "expected_operation_count": 14,
        "failure_kind": failure,
        "helper_sha256": __helper_sha256__,
        "infrastructure_logging_side_effects_excluded": False,
        "internal_authenticated_ssh_invocation_count": len(operations),
        "known_hosts_after": after,
        "known_hosts_before": before,
        "known_hosts_update_allowed": False,
        "operations": operations,
        "physical_identity_verified": False,
        "raw_dmi_machine_boot_values_emitted": False,
        "remote_project_file_write_performed": False,
        "reviewed_inventory_written": False,
        "root_known_hosts_read_only": True,
        "schema": SCHEMA,
        "scientific_process_started": False,
        "scientific_use": False,
        "status": status,
    })


main()
"""
ROOT_HELPER_SOURCE_BYTES = ROOT_HELPER_SOURCE.encode("utf-8")
ROOT_HELPER_SOURCE_SHA256 = hashlib.sha256(ROOT_HELPER_SOURCE_BYTES).hexdigest()
ROOT_HELPER_SOURCE_B64 = base64.b64encode(ROOT_HELPER_SOURCE_BYTES).decode("ascii")

VERIFIER_SOURCE = (
    "import base64,hashlib,os,re,sys;"
    "\ntry: os.close(0)"
    "\nexcept OSError: pass"
    "\ntry:"
    "\n if len(sys.argv)!=8: raise ValueError()"
    "\n h=base64.b64decode(sys.argv[1].encode('ascii'),validate=True)"
    "\n r=base64.b64decode(sys.argv[3].encode('ascii'),validate=True)"
    "\n if len(h)>32768 or hashlib.sha256(h).hexdigest()!=sys.argv[2]: raise ValueError()"
    "\n if len(r)>32768 or hashlib.sha256(r).hexdigest()!=sys.argv[4]: raise ValueError()"
    "\n if hashlib.sha256(sys.argv[5].encode('utf-8')).hexdigest()!=sys.argv[6]: raise ValueError()"
    "\n if re.fullmatch(r'[0-9a-f]{64}',sys.argv[7]) is None: raise ValueError()"
    "\nexcept BaseException: raise SystemExit(93)"
    "\nexec(compile(h,'<hpc-group-self-identity-root-v1>','exec',dont_inherit=True),"
    "{'__name__':'__main__','__helper_sha256__':sys.argv[2],'__remote_source_b64__':sys.argv[3],"
    "'__remote_source_sha256__':sys.argv[4],'__remote_verifier__':sys.argv[5],'__challenge__':sys.argv[7]})"
)
VERIFIER_SOURCE_SHA256 = hashlib.sha256(VERIFIER_SOURCE.encode("utf-8")).hexdigest()


SSH_BASE = (
    "/usr/bin/ssh",
    "-n",
    "-T",
    "-F",
    "/dev/null",
    "-o",
    "BatchMode=yes",
    "-o",
    "ConnectTimeout=10",
    "-o",
    "ConnectionAttempts=1",
    "-o",
    "StrictHostKeyChecking=yes",
    "-o",
    "HostKeyAlgorithms=ecdsa-sha2-nistp256",
    "-o",
    "UserKnownHostsFile=/root/.ssh/known_hosts",
    "-o",
    "GlobalKnownHostsFile=/dev/null",
    "-o",
    "KnownHostsCommand=none",
    "-o",
    "UpdateHostKeys=no",
    "-o",
    "CheckHostIP=no",
    "-o",
    "VerifyHostKeyDNS=no",
    "-o",
    "CanonicalizeHostname=no",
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
    "NumberOfPasswordPrompts=0",
    "-o",
    "HostbasedAuthentication=no",
    "-o",
    "GSSAPIAuthentication=no",
    "-o",
    "IdentitiesOnly=yes",
    "-o",
    "ClearAllForwardings=yes",
    "-o",
    "PermitLocalCommand=no",
    "-o",
    "ForwardAgent=no",
    "-o",
    "ForwardX11=no",
    "-o",
    "EscapeChar=none",
    "-o",
    "LogLevel=ERROR",
)
REMOTE_SHELL_PAYLOAD = 'exec /usr/bin/env -i PATH=/usr/bin:/bin LC_ALL=C LANG=C /usr/bin/python3 -I -B -S -c "$1" "$2" "$3" "$4" "$5" "$6" "$7" "$8" "$SSH_CONNECTION"'


def _canonical_bytes(value: object) -> bytes:
    _plain_json(value)
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def _plain_json(value: object, *, path: str = "$") -> None:
    if value is None or type(value) in {str, bool, int}:
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise CensusError(f"non-finite number at {path}")
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _plain_json(item, path=f"{path}[{index}]")
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise CensusError(f"non-string key at {path}")
            _plain_json(item, path=f"{path}.{key}")
        return
    raise CensusError(f"non-JSON value at {path}")


def _reject_constant(_value: str) -> NoReturn:
    raise CensusError("non-finite JSON constant")


def _reject_duplicate(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CensusError("duplicate JSON key")
        result[key] = value
    return result


def _strict_json_line(raw: bytes, *, limit: int, label: str) -> dict[str, Any]:
    if (
        type(raw) is not bytes
        or not 0 < len(raw) <= limit
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        raise CensusError(f"{label} is not one bounded line")
    try:
        value = json.loads(
            raw[:-1].decode("utf-8", errors="strict"),
            object_pairs_hook=_reject_duplicate,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise CensusError(f"{label} is not strict JSON") from None
    if type(value) is not dict or _canonical_bytes(value) + b"\n" != raw:
        raise CensusError(f"{label} is not a canonical object")
    return value


def _exact_dict(value: object, keys: set[str], *, label: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        raise CensusError(f"{label} differs from its exact schema")
    return value


def _sha(value: object, *, label: str) -> str:
    if type(value) is not str or HASH_RE.fullmatch(value) is None:
        raise CensusError(f"{label} is not a lowercase SHA-256")
    return value


def _challenge(value: object) -> str:
    if type(value) is not str or CHALLENGE_RE.fullmatch(value) is None:
        raise CensusError("challenge is invalid")
    return value


def _exact_int(value: object, *, label: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise CensusError(f"{label} is not an exact bounded integer")
    return value


def _stream(value: object, *, label: str, limit: int) -> bytes:
    record = _exact_dict(value, {"bytes", "content_b64", "sha256"}, label=label)
    count = _exact_int(record["bytes"], label=f"{label} bytes")
    if count > limit or type(record["content_b64"]) is not str:
        raise CensusError(f"{label} exceeds its bound")
    try:
        raw = base64.b64decode(record["content_b64"].encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error):
        raise CensusError(f"{label} base64 is invalid") from None
    if (
        len(raw) != count
        or base64.b64encode(raw).decode("ascii") != record["content_b64"]
        or hashlib.sha256(raw).hexdigest() != _sha(record["sha256"], label=f"{label} SHA")
    ):
        raise CensusError(f"{label} identity differs")
    return raw


def _ssh_string(blob: bytes, offset: int, *, label: str) -> tuple[bytes, int]:
    if offset + 4 > len(blob):
        raise CensusError(f"{label} SSH wire is truncated")
    size = int.from_bytes(blob[offset : offset + 4], "big")
    offset += 4
    if size > 4096 or offset + size > len(blob):
        raise CensusError(f"{label} SSH wire length is invalid")
    return blob[offset : offset + size], offset + size


def ecdsa_fingerprint(public_blob_b64: object) -> str:
    if type(public_blob_b64) is not str or len(public_blob_b64) > 4096:
        raise CensusError("ECDSA public blob is invalid")
    try:
        blob = base64.b64decode(public_blob_b64.encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error):
        raise CensusError("ECDSA public blob is invalid") from None
    if base64.b64encode(blob).decode("ascii") != public_blob_b64:
        raise CensusError("ECDSA public blob is noncanonical")
    key_type, offset = _ssh_string(blob, 0, label="ECDSA")
    curve, offset = _ssh_string(blob, offset, label="ECDSA")
    point, offset = _ssh_string(blob, offset, label="ECDSA")
    if (
        key_type != b"ecdsa-sha2-nistp256"
        or curve != b"nistp256"
        or len(point) != 65
        or point[0] != 4
        or offset != len(blob)
    ):
        raise CensusError("ECDSA public blob wire structure differs")
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode("ascii").rstrip("=")


def _remote_command(
    node: str,
    ip: str,
    operation_challenge: str,
    *,
    operation_index: int,
    round_index: int,
) -> str:
    argv = (
        "/bin/sh",
        "-c",
        REMOTE_SHELL_PAYLOAD,
        "hpc-group-census",
        REMOTE_VERIFIER,
        REMOTE_SOURCE_B64,
        REMOTE_SOURCE_SHA256,
        node,
        ip,
        operation_challenge,
        str(operation_index),
        str(round_index),
    )
    return shlex.join(argv)


def expected_ssh_argv(
    node: str, ip: str, master_challenge: str, *, operation_index: int, round_index: int
) -> tuple[str, ...]:
    if (
        type(node) is not str
        or type(ip) is not str
        or type(master_challenge) is not str
        or type(operation_index) is not int
        or type(round_index) is not int
        or node not in NODE_IPS
        or NODE_IPS[node] != ip
        or CHALLENGE_RE.fullmatch(master_challenge) is None
        or round_index not in ROUNDS
        or operation_index != (round_index - 1) * len(NODES) + int(node[-3:])
    ):
        raise CensusError("SSH command target differs from fixed plan")
    operation_challenge = _operation_challenge(
        master_challenge,
        operation_index=operation_index,
        round_index=round_index,
        node=node,
        ip=ip,
    )
    return SSH_BASE + (
        "-o",
        f"HostKeyAlias={node}",
        "--",
        f"{INTERNAL_USER}@{ip}",
        _remote_command(
            node,
            ip,
            operation_challenge,
            operation_index=operation_index,
            round_index=round_index,
        ),
    )


def _argv_sha256(argv: Sequence[str]) -> str:
    return hashlib.sha256(_canonical_bytes(list(argv))).hexdigest()


def _operation_challenge(
    master_challenge: str,
    *,
    operation_index: int,
    round_index: int,
    node: str,
    ip: str,
) -> str:
    master = _challenge(master_challenge)
    if (
        type(operation_index) is not int
        or type(round_index) is not int
        or type(node) is not str
        or type(ip) is not str
    ):
        raise CensusError("operation challenge binding differs")
    raw = (
        f"hpc-group-self-identity-operation-v1\0{master}\0{operation_index}\0"
        f"{round_index}\0{node}\0{ip}"
    ).encode("ascii")
    return hashlib.sha256(raw).hexdigest()


def _expected_operations(
    challenge: str,
) -> tuple[tuple[int, int, str, str, str, str], ...]:
    _challenge(challenge)
    result: list[tuple[int, int, str, str, str, str]] = []
    index = 1
    for round_index in ROUNDS:
        for node in NODES:
            ip = NODE_IPS[node]
            operation_challenge = _operation_challenge(
                challenge,
                operation_index=index,
                round_index=round_index,
                node=node,
                ip=ip,
            )
            result.append(
                (
                    index,
                    round_index,
                    node,
                    ip,
                    operation_challenge,
                    _argv_sha256(
                        expected_ssh_argv(
                            node,
                            ip,
                            challenge,
                            operation_index=index,
                            round_index=round_index,
                        )
                    ),
                )
            )
            index += 1
    return tuple(result)


def _known_hosts_snapshot(value: object, *, label: str) -> dict[str, Any]:
    record = _exact_dict(
        value,
        {
            "device",
            "ecdsa_alias_bindings",
            "gid",
            "inode",
            "mode",
            "mtime_ns",
            "sha256",
            "size",
            "uid",
        },
        label=label,
    )
    for field in ("device", "gid", "inode", "mode", "mtime_ns", "size", "uid"):
        _exact_int(record[field], label=f"{label} {field}")
    if (
        record["uid"] != 0
        or record["gid"] != 0
        or not stat.S_ISREG(record["mode"])
        or (record["mode"] & 0o022) != 0
        or record["size"] != EXPECTED_KNOWN_HOSTS_BYTES
        or record["sha256"] != EXPECTED_KNOWN_HOSTS_SHA256
    ):
        raise CensusError(f"{label} is not the reviewed root-only known_hosts file")
    bindings = _exact_dict(
        record["ecdsa_alias_bindings"], set(NODES), label=f"{label} ECDSA aliases"
    )
    for node in NODES:
        binding = _exact_dict(
            bindings[node], {"entry_count", "fingerprint"}, label=f"{label} {node} ECDSA"
        )
        if (
            type(binding["entry_count"]) is not int
            or binding["entry_count"] != 1
            or binding["fingerprint"] != EXPECTED_ECDSA_FINGERPRINT
        ):
            raise CensusError(f"{label} ECDSA alias binding differs")
    return record


def _parse_remote(
    raw: bytes,
    *,
    node: str,
    ip: str,
    operation_challenge: str,
    operation_index: int,
    round_index: int,
) -> dict[str, Any]:
    record = _exact_dict(
        _strict_json_line(raw, limit=MAX_REMOTE_STDOUT_BYTES, label="remote response"),
        {
            "boot_id_sha256",
            "credential_scope",
            "dmi_uuid_sha256",
            "ecdsa_key_type",
            "ecdsa_public_blob_b64",
            "effective_uid",
            "expected_hostname",
            "expected_server_ip",
            "hostname_short",
            "machine_id_sha256",
            "operation_challenge",
            "operation_index",
            "physical_identity_verified",
            "raw_dmi_machine_boot_values_emitted",
            "remote_payload_sha256",
            "round",
            "schema",
            "scientific_process_started",
            "ssh_connection_server_ip",
            "writes_performed",
        },
        label="remote response",
    )
    if (
        record["schema"] != REMOTE_SCHEMA
        or record["operation_challenge"] != operation_challenge
        or type(record["operation_index"]) is not int
        or record["operation_index"] != operation_index
        or type(record["round"]) is not int
        or record["round"] != round_index
        or record["credential_scope"] != GROUP_CREDENTIAL_SCOPE
        or record["expected_hostname"] != node
        or record["hostname_short"] != node
        or record["expected_server_ip"] != ip
        or record["ssh_connection_server_ip"] != ip
        or record["ecdsa_key_type"] != "ecdsa-sha2-nistp256"
        or type(record["effective_uid"]) is not int
        or record["effective_uid"] <= 0
        or record["physical_identity_verified"] is not False
        or record["raw_dmi_machine_boot_values_emitted"] is not False
        or record["scientific_process_started"] is not False
        or record["writes_performed"] is not False
        or record["remote_payload_sha256"] != REMOTE_SOURCE_SHA256
    ):
        raise CensusError("remote response identity or safety contract differs")
    for field in ("dmi_uuid_sha256", "machine_id_sha256", "boot_id_sha256"):
        _sha(record[field], label=field)
    fingerprint = ecdsa_fingerprint(record["ecdsa_public_blob_b64"])
    if fingerprint != EXPECTED_ECDSA_FINGERPRINT:
        raise CensusError("remote ECDSA fingerprint differs from historical continuity")
    record = dict(record)
    record["ecdsa_fingerprint"] = fingerprint
    return record


def _parse_helper(raw: bytes, *, expected_challenge: str) -> dict[str, Any]:
    challenge = _challenge(expected_challenge)
    record = _exact_dict(
        _strict_json_line(raw, limit=MAX_HELPER_STDOUT_BYTES, label="helper output"),
        {
            "automatic_retry_allowed",
            "automatic_retry_performed",
            "challenge",
            "completed_operation_count",
            "credential_scope",
            "ecdsa_expected_fingerprint",
            "ed25519_accepted",
            "effective_uid",
            "expected_operation_count",
            "failure_kind",
            "helper_sha256",
            "infrastructure_logging_side_effects_excluded",
            "internal_authenticated_ssh_invocation_count",
            "known_hosts_after",
            "known_hosts_before",
            "known_hosts_update_allowed",
            "operations",
            "physical_identity_verified",
            "raw_dmi_machine_boot_values_emitted",
            "remote_project_file_write_performed",
            "reviewed_inventory_written",
            "root_known_hosts_read_only",
            "schema",
            "scientific_process_started",
            "scientific_use",
            "status",
        },
        label="helper output",
    )
    if (
        record["schema"] != HELPER_SCHEMA
        or record["helper_sha256"] != ROOT_HELPER_SOURCE_SHA256
        or record["challenge"] != challenge
        or record["credential_scope"] != GROUP_CREDENTIAL_SCOPE
        or record["ecdsa_expected_fingerprint"] != EXPECTED_ECDSA_FINGERPRINT
        or type(record["effective_uid"]) is not int
        or record["effective_uid"] != 0
        or record["automatic_retry_allowed"] is not False
        or record["automatic_retry_performed"] is not False
        or record["ed25519_accepted"] is not False
        or record["known_hosts_update_allowed"] is not False
        or record["physical_identity_verified"] is not False
        or record["raw_dmi_machine_boot_values_emitted"] is not False
        or record["remote_project_file_write_performed"] is not False
        or record["reviewed_inventory_written"] is not False
        or record["root_known_hosts_read_only"] is not True
        or record["scientific_process_started"] is not False
        or record["scientific_use"] is not False
        or record["infrastructure_logging_side_effects_excluded"] is not False
    ):
        raise CensusError("helper identity or safety contract differs")
    expected_count = _exact_int(
        record["expected_operation_count"], label="expected operation count"
    )
    completed_count = _exact_int(
        record["completed_operation_count"], label="completed operation count"
    )
    invocation_count = _exact_int(
        record["internal_authenticated_ssh_invocation_count"], label="SSH invocation count"
    )
    if expected_count != EXPECTED_OPERATION_COUNT or invocation_count != completed_count:
        raise CensusError("helper operation accounting differs")
    if (
        type(record["operations"]) is not list
        or len(record["operations"]) != completed_count
        or completed_count > expected_count
    ):
        raise CensusError("helper operation collection differs")
    status = record["status"]
    if type(status) is not str or status not in {
        "completed",
        "known_hosts_changed",
        "operation_failure",
        "helper_internal_error",
    }:
        raise CensusError("helper status differs")
    if status == "helper_internal_error":
        return {**record, "parsed_operations": [], "known_hosts_stable": False}
    before = _known_hosts_snapshot(record["known_hosts_before"], label="known_hosts before")
    after = _known_hosts_snapshot(record["known_hosts_after"], label="known_hosts after")
    expected_operations = _expected_operations(challenge)
    parsed: list[dict[str, Any]] = []
    for raw_operation, expected in zip(record["operations"], expected_operations, strict=False):
        operation = _exact_dict(
            raw_operation,
            {
                "argv_sha256",
                "child_exit_confirmed",
                "child_started",
                "cleanup_attempted",
                "expected_ip",
                "failure_kind",
                "index",
                "node",
                "operation_challenge",
                "returncode",
                "round",
                "stderr",
                "stdout",
            },
            label="operation",
        )
        index, round_index, node, ip, operation_challenge, argv_sha = expected
        if (
            type(operation["index"]) is not int
            or operation["index"] != index
            or type(operation["round"]) is not int
            or operation["round"] != round_index
            or operation["node"] != node
            or operation["expected_ip"] != ip
            or operation["operation_challenge"] != operation_challenge
            or operation["argv_sha256"] != argv_sha
            or operation["child_started"] is not True
            or type(operation["cleanup_attempted"]) is not bool
            or type(operation["child_exit_confirmed"]) is not bool
        ):
            raise CensusError("operation identity differs from the fixed plan")
        stdout = _stream(
            operation["stdout"], label="operation stdout", limit=MAX_REMOTE_STDOUT_BYTES
        )
        stderr = _stream(
            operation["stderr"], label="operation stderr", limit=MAX_REMOTE_STDERR_BYTES
        )
        failure_kind = operation["failure_kind"]
        if failure_kind is not None and (
            type(failure_kind) is not str
            or failure_kind
            not in {
                "timeout",
                "stream_too_large",
                "operation_nonzero",
                "unexpected_stderr",
                "runner_exception",
                "stream_close_failure",
                "child_exit_unconfirmed",
            }
        ):
            raise CensusError("operation failure kind differs")
        if failure_kind is None:
            if (
                operation["child_exit_confirmed"] is not True
                or type(operation["returncode"]) is not int
                or operation["returncode"] != 0
                or stderr != b""
                or operation["cleanup_attempted"] is not False
            ):
                raise CensusError("successful operation state differs")
            response = _parse_remote(
                stdout,
                node=node,
                ip=ip,
                operation_challenge=operation_challenge,
                operation_index=index,
                round_index=round_index,
            )
        else:
            if operation["returncode"] is not None and type(operation["returncode"]) is not int:
                raise CensusError("failed operation returncode differs")
            response = None
        parsed.append({**operation, "response": response})
    failure = record["failure_kind"]
    if status == "completed":
        if completed_count != expected_count or failure is not None or before != after:
            raise CensusError("completed helper state differs")
    elif status == "known_hosts_changed":
        if completed_count != expected_count or failure is not None or before == after:
            raise CensusError("known_hosts change state differs")
    else:
        if (
            type(failure) is not str
            or completed_count == 0
            or parsed[-1]["failure_kind"] != failure
        ):
            raise CensusError("helper failure state differs")
    return {**record, "known_hosts_stable": before == after, "parsed_operations": parsed}


def _node_summary(
    parsed_operations: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], bool, bool]:
    by_node: dict[str, list[dict[str, Any]]] = {node: [] for node in NODES}
    for operation in parsed_operations:
        response = operation["response"]
        if type(response) is not dict:
            raise CensusError("successful census response is absent")
        by_node[operation["node"]].append(response)
    summaries: dict[str, Any] = {}
    rounds_stable = True
    for node in NODES:
        values = by_node[node]
        if len(values) != len(ROUNDS):
            raise CensusError("node does not have exactly two census rounds")
        fields = (
            "hostname_short",
            "ssh_connection_server_ip",
            "ecdsa_public_blob_b64",
            "ecdsa_fingerprint",
            "dmi_uuid_sha256",
            "machine_id_sha256",
            "boot_id_sha256",
        )
        stable = all(values[0][field] == values[1][field] for field in fields)
        rounds_stable = rounds_stable and stable
        summaries[node] = {
            "boot_id_sha256": values[0]["boot_id_sha256"],
            "dmi_uuid_sha256": values[0]["dmi_uuid_sha256"],
            "ecdsa_fingerprint": values[0]["ecdsa_fingerprint"],
            "hostname_short": values[0]["hostname_short"],
            "machine_id_sha256": values[0]["machine_id_sha256"],
            "rounds_stable": stable,
            "server_ip": values[0]["ssh_connection_server_ip"],
        }
    identity_fields = ("dmi_uuid_sha256", "machine_id_sha256", "boot_id_sha256")
    unique = all(
        len({summaries[node][field] for node in NODES}) == len(NODES) for field in identity_fields
    )
    return summaries, rounds_stable, unique


def _outer_stream(raw: bytes) -> dict[str, Any]:
    included = len(raw) <= MAX_INLINE_STREAM_BYTES
    return {
        "bytes": len(raw),
        "content_b64": base64.b64encode(raw).decode("ascii") if included else None,
        "content_included": included,
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def interpret_helper_result(
    stdout: bytes, stderr: bytes, returncode: int, *, expected_challenge: str
) -> dict[str, Any]:
    if type(stdout) is not bytes or type(stderr) is not bytes or type(returncode) is not int:
        return {
            "classification": "outer_or_helper_activity_ambiguous",
            "observation": None,
            "outer_helper_returncode": returncode if type(returncode) is int else None,
            "outer_stderr": None,
            "outer_stdout": None,
            "result_kind": "unknown_active",
        }
    result: dict[str, Any] = {
        "outer_helper_returncode": returncode,
        "outer_stderr": _outer_stream(stderr),
        "outer_stdout": {"bytes": len(stdout), "sha256": hashlib.sha256(stdout).hexdigest()},
    }
    if returncode != 0 or stderr != b"":
        return {
            **result,
            "classification": "outer_or_helper_activity_ambiguous",
            "observation": None,
            "result_kind": "unknown_active",
        }
    try:
        observation = _parse_helper(stdout, expected_challenge=expected_challenge)
    except CensusError:
        return {
            **result,
            "classification": "helper_protocol_or_identity_ambiguous",
            "observation": None,
            "result_kind": "unknown_active",
        }
    if observation["status"] != "completed" or not observation["known_hosts_stable"]:
        return {
            **result,
            "classification": "partial_failure_or_trust_state_changed",
            "observation": observation,
            "result_kind": "unknown_active",
        }
    try:
        summaries, rounds_stable, identifiers_unique = _node_summary(
            observation["parsed_operations"]
        )
    except CensusError:
        return {
            **result,
            "classification": "helper_protocol_or_identity_ambiguous",
            "observation": observation,
            "result_kind": "unknown_active",
        }
    corroborated = rounds_stable and identifiers_unique
    return {
        **result,
        "classification": "group_scoped_self_identity_corroborated"
        if corroborated
        else "group_scoped_self_identity_not_corroborated",
        "credential_scope": GROUP_CREDENTIAL_SCOPE,
        "census_completed": True,
        "formal_inventory_written": False,
        "group_scoped_corroboration": corroborated,
        "independent_trust_root": False,
        "node_summaries": summaries,
        "observation": observation,
        "physical_identity_verified": False,
        "result_kind": "diagnostic_result",
        "scientific_launch_authorized": False,
        "shared_group_credential": True,
    }


def _stable_file(path: Path, expected_sha256: str, *, approved_path: Path) -> bytes:
    try:
        resolved = path.resolve(strict=True)
        approved = approved_path.resolve(strict=True)
        before = resolved.lstat()
    except OSError:
        raise CensusError("reviewed dependency unavailable") from None
    if (
        os.path.normcase(str(resolved)) != os.path.normcase(str(approved))
        or os.path.normcase(str(resolved)) != os.path.normcase(str(Path(os.path.abspath(path))))
        or path.is_symlink()
        or not stat.S_ISREG(before.st_mode)
    ):
        raise CensusError("reviewed dependency path differs")
    flags = (
        os.O_RDONLY
        | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NOFOLLOW", 0)
    )
    descriptor = os.open(resolved, flags)
    try:
        opened_before = os.fstat(descriptor)
        chunks: list[bytes] = []
        remaining = opened_before.st_size
        if remaining <= 0 or remaining > 2 * 1024 * 1024:
            raise CensusError("reviewed dependency size differs")
        while remaining:
            chunk = os.read(descriptor, min(remaining, 131072))
            if not chunk:
                raise CensusError("reviewed dependency truncated")
            chunks.append(chunk)
            remaining -= len(chunk)
        if os.read(descriptor, 1):
            raise CensusError("reviewed dependency grew")
        opened_after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    after = resolved.lstat()

    def identity(value: os.stat_result) -> tuple[int, int, int, int, int]:
        return (
            value.st_dev,
            value.st_ino,
            value.st_mode,
            value.st_size,
            value.st_mtime_ns,
        )

    payload = b"".join(chunks)
    if (
        identity(before) != identity(opened_before)
        or identity(opened_before) != identity(opened_after)
        or identity(opened_after) != identity(after)
        or hashlib.sha256(payload).hexdigest() != expected_sha256
    ):
        raise CensusError("reviewed dependency identity differs")
    return payload


def _load_base() -> types.ModuleType:
    source = _stable_file(
        BASE_DIAGNOSTIC_PATH,
        BASE_DIAGNOSTIC_SHA256,
        approved_path=BASE_DIAGNOSTIC_PATH,
    )
    module = types.ModuleType("_reviewed_one_round_base_for_group_census")
    module.__file__ = str(BASE_DIAGNOSTIC_PATH)
    module.__package__ = ""
    trusted_imports = {
        "argparse": argparse,
        "base64": base64,
        "binascii": binascii,
        "builtins": builtins,
        "collections": collections,
        "collections.abc": TRUSTED_COLLECTIONS_ABC,
        "hashlib": hashlib,
        "json": json,
        "math": math,
        "os": os,
        "pathlib": pathlib,
        "re": re,
        "shlex": shlex,
        "stat": stat,
        "sys": sys,
        "threading": threading,
        "time": time,
        "types": types,
        "typing": typing,
    }
    previous = {name: sys.modules.get(name) for name in trusted_imports}
    previous_base = sys.modules.get(module.__name__)
    try:
        if builtins.__import__ is not TRUSTED_IMPORT:
            raise CensusError("reviewed dependency import hook differs")
        sys.modules.update(trusted_imports)
        sys.modules[module.__name__] = module
        reviewed_builtins = dict(vars(builtins))
        reviewed_builtins["__import__"] = TRUSTED_IMPORT
        module.__dict__["__builtins__"] = reviewed_builtins
        exec(
            compile(source, str(BASE_DIAGNOSTIC_PATH), "exec", dont_inherit=True),
            module.__dict__,
        )
        if any(sys.modules.get(name) is not trusted for name, trusted in trusted_imports.items()):
            raise CensusError("reviewed dependency import identity changed")
        if sys.modules.get(module.__name__) is not module:
            raise CensusError("reviewed dependency module identity changed")
        if (
            module.argparse is not argparse
            or module.base64 is not base64
            or module.binascii is not binascii
            or module.hashlib is not hashlib
            or module.json is not json
            or module.math is not math
            or module.os is not os
            or module.re is not re
            or module.shlex is not shlex
            or module.stat is not stat
            or module.sys is not sys
            or module.threading is not threading
            or module.time is not time
            or module.types is not types
            or module.Sequence is not Sequence
            or module.Path is not Path
            or module.Any is not Any
            or module.NoReturn is not NoReturn
        ):
            raise CensusError("reviewed dependency imported binding differs")
    finally:
        for name, prior in previous.items():
            if prior is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = prior
        if previous_base is None:
            sys.modules.pop(module.__name__, None)
        else:
            sys.modules[module.__name__] = previous_base
    if (
        getattr(module, "COLLECTOR_V2_SHA256", None)
        != "924818a446364bd9c77da2866e983c23df14ea5b10399e4f8e1b5a817e5edcf0"
        or getattr(module, "CONTROLLER_PYTHON_SHA256", None)
        != "f77193cf0405ab440c39324bdb2f8864596321c1df888adbbe357f3d760f4716"
        or getattr(module, "TRANSPORT_CLOSURE_SHA256", None)
        != "7fb1265012014765212183a549f7af8c0f221c31acf75746a070d758adf25b29"
    ):
        raise CensusError("reviewed transport dependency closure differs")
    return module


def _verify_evidence_dependencies() -> None:
    for path, expected_sha256 in (
        (SCOPE_OBSERVER_PATH, SCOPE_OBSERVER_SHA256),
        (SCOPE_OBSERVER_TEST_PATH, SCOPE_OBSERVER_TEST_SHA256),
        (MAPPING_OBSERVER_PATH, MAPPING_OBSERVER_SHA256),
        (MAPPING_OBSERVER_TEST_PATH, MAPPING_OBSERVER_TEST_SHA256),
    ):
        _stable_file(path, expected_sha256, approved_path=path)


def expected_outer_command_argv(challenge: str) -> tuple[str, ...]:
    _challenge(challenge)
    return (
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
        REMOTE_SOURCE_B64,
        REMOTE_SOURCE_SHA256,
        REMOTE_VERIFIER,
        REMOTE_VERIFIER_SHA256,
        challenge,
    )


def _verify_contract(challenge: str) -> None:
    argv = expected_outer_command_argv(challenge)
    if (
        hashlib.sha256(ROOT_HELPER_SOURCE_BYTES).hexdigest() != ROOT_HELPER_SOURCE_SHA256
        or hashlib.sha256(REMOTE_SOURCE_BYTES).hexdigest() != REMOTE_SOURCE_SHA256
        or hashlib.sha256(REMOTE_VERIFIER.encode("utf-8")).hexdigest() != REMOTE_VERIFIER_SHA256
        or hashlib.sha256(VERIFIER_SOURCE.encode("utf-8")).hexdigest() != VERIFIER_SOURCE_SHA256
        or tuple(shlex.split(shlex.join(argv))) != argv
        or len(ROOT_HELPER_SOURCE_BYTES) > 32768
        or len(REMOTE_SOURCE_BYTES) > 32768
        or argv[0:4] != ("/usr/bin/sudo", "-S", "-p", "")
        or any("ed25519" in item.lower() for item in SSH_BASE)
    ):
        raise CensusError("embedded census contract differs")
    operations = _expected_operations(challenge)
    if len({item[4] for item in operations}) != EXPECTED_OPERATION_COUNT:
        raise CensusError("embedded operation challenges are not unique")
    for index, round_index, node, ip, operation_challenge, argv_sha in operations:
        if (
            _operation_challenge(
                challenge,
                operation_index=index,
                round_index=round_index,
                node=node,
                ip=ip,
            )
            != operation_challenge
            or _argv_sha256(
                expected_ssh_argv(
                    node,
                    ip,
                    challenge,
                    operation_index=index,
                    round_index=round_index,
                )
            )
            != argv_sha
        ):
            raise CensusError("embedded SSH plan differs")


def _prepare_runtime(challenge: str) -> types.ModuleType:
    _verify_contract(challenge)
    _verify_evidence_dependencies()
    module = _load_base()
    argv = expected_outer_command_argv(challenge)
    command = shlex.join(argv)
    module.DIAGNOSTIC_PATH = CENSUS_PATH
    module.__file__ = str(CENSUS_PATH)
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
    module.EXPECTED_COMMAND_ARGV = argv
    module.EXPECTED_COMMAND = command
    module.EXPECTED_COMMAND_SHA256 = hashlib.sha256(command.encode("utf-8")).hexdigest()
    module.EXPECTED_COMMAND_ARGV_SHA256 = hashlib.sha256(_canonical_bytes(list(argv))).hexdigest()
    module.MAX_HELPER_STDOUT_BYTES = MAX_HELPER_STDOUT_BYTES
    module.MAX_HELPER_STDERR_BYTES = MAX_HELPER_STDERR_BYTES

    def verify_contract() -> None:
        try:
            _verify_contract(challenge)
        except CensusError:
            raise module.DiagnosticError("embedded census helper identity differs") from None

    module._verify_embedded_contract = verify_contract
    module.interpret_helper_result = lambda stdout, stderr, returncode: interpret_helper_result(
        stdout,
        stderr,
        returncode,
        expected_challenge=challenge,
    )
    original_payload = module._base_payload

    def base_payload(self_sha256: str | None) -> dict[str, Any]:
        payload = original_payload(self_sha256)
        payload.update(
            {
                "census_completed": False,
                "credential_scope": GROUP_CREDENTIAL_SCOPE,
                "formal_inventory_written": False,
                "group_scoped_corroboration": False,
                "independent_trust_root": False,
                "mapping_observer_sha256": MAPPING_OBSERVER_SHA256,
                "mapping_observer_test_sha256": MAPPING_OBSERVER_TEST_SHA256,
                "physical_identity_verified": False,
                "reviewed_inventory_written": False,
                "scientific_launch_authorized": False,
                "scientific_use": False,
                "shared_group_credential": True,
                "scope_observer_sha256": SCOPE_OBSERVER_SHA256,
                "scope_observer_test_sha256": SCOPE_OBSERVER_TEST_SHA256,
            }
        )
        return payload

    module._base_payload = base_payload
    return module


class _QuietParser(argparse.ArgumentParser):
    def error(self, _message: str) -> NoReturn:
        raise CensusError("command-line arguments differ")


def default_local_plan() -> dict[str, Any]:
    return {
        "census_completed": False,
        "connection_attempted": False,
        "credential_scope": GROUP_CREDENTIAL_SCOPE,
        "event": EVENT + "_local_plan",
        "formal_inventory_written": False,
        "group_scoped_corroboration": False,
        "mapping_observer_sha256": MAPPING_OBSERVER_SHA256,
        "mapping_observer_test_sha256": MAPPING_OBSERVER_TEST_SHA256,
        "physical_identity_verified": False,
        "privilege_elevation_attempted": False,
        "reviewed_inventory_written": False,
        "schema": SCHEMA,
        "scientific_computation_started": False,
        "scientific_launch_authorized": False,
        "shared_group_credential": True,
        "scope_observer_sha256": SCOPE_OBSERVER_SHA256,
        "scope_observer_test_sha256": SCOPE_OBSERVER_TEST_SHA256,
        "writes_performed": False,
    }


def run(argv: Sequence[str] | None = None) -> int:
    parser = _QuietParser(description=__doc__, allow_abbrev=False, add_help=False)
    parser.add_argument("--census", action="store_true")
    parser.add_argument("--expected-census-sha256")
    try:
        args = parser.parse_args(argv)
    except CensusError:
        payload = default_local_plan()
        payload.update(
            {
                "event": EVENT + "_blocked",
                "reason": "command-line arguments differ",
                "status": "blocked",
            }
        )
        print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
        return 2
    if not args.census:
        if args.expected_census_sha256 is not None:
            payload = default_local_plan()
            payload.update(
                {
                    "event": EVENT + "_blocked",
                    "reason": "command-line arguments differ",
                    "status": "blocked",
                }
            )
            print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
            return 2
        print(json.dumps(default_local_plan(), sort_keys=True, separators=(",", ":")), flush=True)
        return 0
    if (
        type(args.expected_census_sha256) is not str
        or HASH_RE.fullmatch(args.expected_census_sha256) is None
    ):
        payload = default_local_plan()
        payload.update(
            {
                "event": EVENT + "_blocked",
                "reason": "expected census identity is absent or invalid",
                "status": "blocked",
            }
        )
        print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
        return 2
    challenge = secrets.token_hex(32)
    try:
        runtime = _prepare_runtime(challenge)
    except CensusError:
        payload = default_local_plan()
        payload.update(
            {
                "event": EVENT + "_blocked",
                "reason": "reviewed local dependency or census contract differs",
                "status": "blocked",
            }
        )
        print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
        return 2
    return runtime.run(["--diagnose", "--expected-diagnostic-sha256", args.expected_census_sha256])


if __name__ == "__main__":
    raise SystemExit(run())
