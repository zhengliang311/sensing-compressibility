"""One-shot sudo helper for read-only HPC internal host-key candidates.

The default mode is local-only.  Explicit ``--collect`` first establishes the
already pinned GPU2 -> HPC transport, then removes the connection passwords
from the environment and sends the sudo password once through channel stdin.
Exactly one reviewed remote command starts an in-memory, fixed-source root
helper.  The helper performs two read-only observation rounds and writes only
canonical JSON to stdout; it never creates a file or changes a pre-existing
process.  A bound violation can stop only the helper's own direct child.

The result is still only an unapproved candidate.  ``--review-candidate``
independently reparses the exact helper bytes, rederives the OpenSSH SHA256
fingerprints, and proves each node key belongs to the exact captured
``known_hosts`` bytes.  This program cannot write a reviewed inventory or mark
human approval.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import os
import re
import shlex
import stat
import sys
import threading
import time
import types
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NoReturn

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REVISION = LOCAL_ROOT / "scripts/revision"
COLLECTOR_PATH = REVISION / "collect_hpc_internal_hostkey_candidates_v2.py"
V1_COLLECTOR_PATH = REVISION / "collect_hpc_internal_hostkey_candidates.py"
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
KNOWN_HOSTS = "/root/.ssh/known_hosts"

SCHEMA = "hpc_internal_hostkey_candidate_v2"
REVIEW_SCHEMA = "hpc_internal_hostkey_candidate_review_v2"
HELPER_SCHEMA = "hpc_internal_hostkey_root_helper_v2"
EVENT = "hpc_internal_hostkey_candidate_v2"
SECRET_ENV = "HPC_PASSWORD"
SECRET_ENV_NAMES = ("GPU2_PASSWORD", "HPC_PASSWORD")
MAX_SECRET_BYTES = 4096
MAX_TOOL_STREAM_BYTES = 64 * 1024
MAX_KNOWN_HOSTS_BYTES = 4 * 1024 * 1024
MAX_HELPER_STDOUT_BYTES = 32 * 1024 * 1024
MAX_HELPER_STDERR_BYTES = 256 * 1024
MAX_CANDIDATE_BYTES = 48 * 1024 * 1024
COMMAND_TIMEOUT_SECONDS = 3600
CHANNEL_DEADLINE_SECONDS = 3600.0
LINUX_MAX_ARG_STRLEN = 131_072
ARG_SAFETY_LIMIT = LINUX_MAX_ARG_STRLEN // 4
EXPECTED_HELPER_COMMAND_COUNT = 64
HASH_RE = re.compile(r"[0-9a-f]{64}")
UTC_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")


class CandidateV2Error(RuntimeError):
    """A local identity, transport, collection, or review check failed closed."""


class _StdoutOnlyParser(argparse.ArgumentParser):
    def error(self, _message: str) -> NoReturn:
        raise CandidateV2Error("command-line arguments differ")


# This source is transported as base64 and executes only after a small verifier
# has compared it with ROOT_HELPER_SOURCE_SHA256.  It intentionally depends only
# on the isolated Python standard library and has no credential input.
ROOT_HELPER_SOURCE = r"""import base64
import hashlib
import json
import os
import selectors
import subprocess
import sys
import time

SCHEMA = "hpc_internal_hostkey_root_helper_v2"
NODES = ("node001", "node002", "node003", "node004", "node005", "node006", "node007")
KNOWN_HOSTS = "/root/.ssh/known_hosts"
SYSTEM_KEY = "/etc/ssh/ssh_host_ed25519_key.pub"
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "LANG": "C"}
TOOL_LIMIT = 64 * 1024
KNOWN_LIMIT = 4 * 1024 * 1024
JSON_LIMIT = 32 * 1024 * 1024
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
        ("/usr/bin/ssh-keygen", "-F", node, "-f", KNOWN_HOSTS),
        ("/usr/bin/ssh-keyscan", "-T", "10", "-t", "ed25519", node),
        SSH_BASE + (node, REMOTE_HOSTNAME),
        SSH_BASE + (node, REMOTE_SYSTEM_KEY),
    )


ALLOWED = frozenset(
    (STAT, SHA, CAT)
    + tuple(command for node in NODES for command in _node_commands(node))
)


def _stream(raw, limit):
    if type(raw) is not bytes or len(raw) > limit:
        raise RuntimeError("stream")
    return base64.b64encode(raw).decode("ascii")


def _run(argv, stdout_limit):
    if type(argv) is not tuple or argv not in ALLOWED or not argv[0].startswith("/usr/bin/"):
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
    selector = selectors.DefaultSelector()
    streams = ((process.stdout, stdout_limit), (process.stderr, TOOL_LIMIT))
    buffers = {process.stdout: bytearray(), process.stderr: bytearray()}
    deadline = time.monotonic() + TIMEOUT
    try:
        for stream, limit in streams:
            if stream is None:
                raise RuntimeError("pipe")
            os.set_blocking(stream.fileno(), False)
            selector.register(stream, selectors.EVENT_READ, limit)
        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError("timeout")
            for key, _mask in selector.select(min(remaining, 1.0)):
                chunk = os.read(key.fileobj.fileno(), 65536)
                if not chunk:
                    selector.unregister(key.fileobj)
                    continue
                buffer = buffers[key.fileobj]
                buffer.extend(chunk)
                if len(buffer) > key.data:
                    raise RuntimeError("stream")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RuntimeError("timeout")
        returncode = process.wait(timeout=remaining)
        if type(returncode) is not int or returncode != 0:
            raise RuntimeError("returncode")
        stdout = bytes(buffers[process.stdout])
        stderr = bytes(buffers[process.stderr])
        return {
            "returncode": returncode,
            "stderr_b64": _stream(stderr, TOOL_LIMIT),
            "stdout_b64": _stream(stdout, stdout_limit),
        }
    except BaseException:
        if process.poll() is None:
            process.kill()
        try:
            process.wait(timeout=1)
        except BaseException:
            pass
        raise
    finally:
        selector.close()
        for stream, _limit in streams:
            if stream is not None:
                stream.close()


def _round(index):
    before = _run(STAT, TOOL_LIMIT)
    digest = _run(SHA, TOOL_LIMIT)
    content = _run(CAT, KNOWN_LIMIT)
    nodes = {}
    for node in NODES:
        keygen, keyscan, hostname, system_key = _node_commands(node)
        nodes[node] = {
            "hostname": _run(hostname, TOOL_LIMIT),
            "ssh_keygen": _run(keygen, TOOL_LIMIT),
            "ssh_keyscan": _run(keyscan, TOOL_LIMIT),
            "system_public_key": _run(system_key, TOOL_LIMIT),
        }
    after = _run(STAT, TOOL_LIMIT)
    return {
        "index": index,
        "known_hosts": {
            "content": content,
            "sha256": digest,
            "stat_after": after,
            "stat_before": before,
        },
        "nodes": nodes,
    }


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
    body = {
        "command_count": 64,
        "direct_child_cleanup_performed": False,
        "direct_child_failure_cleanup_scope": "own_allowlisted_popen_child_only",
        "helper_sha256": __helper_sha256__,
        "preexisting_process_control_performed": False,
        "read_only": True,
        "remote_mutation_performed": False,
        "rounds": [_round(1), _round(2)],
        "schema": SCHEMA,
        "scientific_use": False,
    }
    _emit(body)


try:
    main()
except BaseException:
    try:
        _emit({
            "read_only": True,
            "remote_mutation_performed": False,
            "schema": SCHEMA + "_blocked",
            "scientific_use": False,
        })
    except BaseException:
        pass
    raise SystemExit(70)
"""

# Literal identities are intentionally patched only after the embedded sources
# are reviewed.  Import-time validation rejects any edit that is not re-reviewed.
ROOT_HELPER_SOURCE_SHA256 = "52f9b564c585b811bd88115d281a025667cef41b52d0f928cff065a0e119d9e8"
VERIFIER_SOURCE = (
    "import base64,hashlib,os,sys;"
    "\ntry: os.close(0)"
    "\nexcept OSError: pass"
    "\ntry:"
    "\n if len(sys.argv)!=3: raise ValueError()"
    "\n s=base64.b64decode(sys.argv[1].encode('ascii'),validate=True)"
    "\n if len(s)>32768 or hashlib.sha256(s).hexdigest()!=sys.argv[2]: raise ValueError()"
    "\n exec(compile(s,'<hpc-hostkey-root-helper-v2>','exec',dont_inherit=True),"
    "{'__name__':'__main__','__helper_sha256__':sys.argv[2]})"
    "\nexcept BaseException: raise SystemExit(93)"
)
VERIFIER_SOURCE_SHA256 = "923ff35df08b9315ed19aa3eea863efd87e774753484d8f980f6c3826fea5134"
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
EXPECTED_COMMAND_SHA256 = "786f9b295aad0162d2e636e6e7819e3d3e6b4b0026ccaf4bc14fee75e115fc14"
EXPECTED_COMMAND_ARGV_SHA256 = "d1b8c5c008cc7f9b80dae33d03d97fbc7952e19ec40fcdb874ab290f25fb4ccb"


def _canonical_bytes(value: Mapping[str, Any]) -> bytes:
    try:
        return json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    except (TypeError, ValueError):
        raise CandidateV2Error("value is not canonical JSON data") from None


def _reject_constant(_value: str) -> NoReturn:
    raise CandidateV2Error("JSON numeric constant is forbidden")


def _object_without_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CandidateV2Error("JSON contains a duplicate object key")
        result[key] = value
    return result


def _strict_json_bytes(raw: bytes, *, label: str, require_newline: bool) -> dict[str, Any]:
    if type(raw) is not bytes or b"\x00" in raw:
        raise CandidateV2Error(f"{label} bytes differ")
    payload = raw[:-1] if require_newline and raw.endswith(b"\n") else raw
    if require_newline and (not raw.endswith(b"\n") or payload.endswith(b"\n")):
        raise CandidateV2Error(f"{label} framing differs")
    try:
        text = payload.decode("utf-8")
        parsed = json.loads(
            text,
            object_pairs_hook=_object_without_duplicates,
            parse_constant=_reject_constant,
        )
    except CandidateV2Error:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError):
        raise CandidateV2Error(f"{label} JSON differs") from None
    if type(parsed) is not dict or _canonical_bytes(parsed) != payload:
        raise CandidateV2Error(f"{label} is not exact canonical JSON")
    return parsed


def _exact_dict(value: object, keys: set[str], label: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        raise CandidateV2Error(f"{label} schema differs")
    return value


def _require_plain_json_tree(value: object, label: str, *, depth: int = 0) -> None:
    if depth > 64:
        raise CandidateV2Error(f"{label} nesting differs")
    if type(value) is dict:
        for key, child in value.items():
            if type(key) is not str:
                raise CandidateV2Error(f"{label} key type differs")
            _require_plain_json_tree(child, label, depth=depth + 1)
        return
    if type(value) is list:
        for child in value:
            _require_plain_json_tree(child, label, depth=depth + 1)
        return
    if value is None or type(value) in (str, int, bool):
        return
    raise CandidateV2Error(f"{label} value type differs")


def _require_sha256(value: object, label: str) -> str:
    if type(value) is not str or HASH_RE.fullmatch(value) is None:
        raise CandidateV2Error(f"{label} is not a lower-case SHA-256")
    return value


def _decode_b64(value: object, label: str, *, limit: int) -> bytes:
    if type(value) is not str or len(value) > ((limit + 2) // 3) * 4 + 4:
        raise CandidateV2Error(f"{label} base64 differs")
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raise CandidateV2Error(f"{label} base64 differs") from None
    if len(raw) > limit or base64.b64encode(raw).decode("ascii") != value:
        raise CandidateV2Error(f"{label} base64 differs")
    return raw


def _stream_record(raw: bytes) -> dict[str, Any]:
    return {
        "bytes": len(raw),
        "content_b64": base64.b64encode(raw).decode("ascii"),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def _decode_stream_record(value: object, label: str, *, limit: int) -> bytes:
    record = _exact_dict(value, {"bytes", "content_b64", "sha256"}, label)
    if type(record["bytes"]) is not int or not 0 <= record["bytes"] <= limit:
        raise CandidateV2Error(f"{label} byte count differs")
    raw = _decode_b64(record["content_b64"], label, limit=limit)
    if len(raw) != record["bytes"] or hashlib.sha256(raw).hexdigest() != _require_sha256(
        record["sha256"], f"{label} identity"
    ):
        raise CandidateV2Error(f"{label} identity differs")
    return raw


def _stable_file(path: Path, expected_sha256: str, *, expected_bytes: int | None = None) -> bytes:
    expected_sha256 = _require_sha256(expected_sha256, "expected file identity")
    if path.is_symlink():
        raise CandidateV2Error("reviewed local file is a symlink")
    try:
        resolved = path.resolve(strict=True)
    except OSError:
        raise CandidateV2Error("reviewed local file is unavailable") from None
    lexical = Path(os.path.abspath(path))
    if os.path.normcase(str(resolved)) != os.path.normcase(str(lexical)):
        raise CandidateV2Error("reviewed local file traverses a reparse point")
    try:
        descriptor = os.open(
            resolved,
            os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0),
        )
    except OSError:
        raise CandidateV2Error("reviewed local file could not be opened") from None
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
        or (expected_bytes is not None and len(payload) != expected_bytes)
        or hashlib.sha256(payload).hexdigest() != expected_sha256
    ):
        raise CandidateV2Error("reviewed local file identity differs")
    return payload


def _verify_embedded_contract() -> None:
    argv_json = json.dumps(
        list(EXPECTED_COMMAND_ARGV),
        ensure_ascii=True,
        separators=(",", ":"),
    ).encode("ascii")
    argument_lengths = [len(item.encode("utf-8")) for item in EXPECTED_COMMAND_ARGV]
    if (
        hashlib.sha256(ROOT_HELPER_SOURCE_BYTES).hexdigest() != ROOT_HELPER_SOURCE_SHA256
        or hashlib.sha256(VERIFIER_SOURCE.encode("utf-8")).hexdigest() != VERIFIER_SOURCE_SHA256
        or hashlib.sha256(EXPECTED_COMMAND.encode("utf-8")).hexdigest() != EXPECTED_COMMAND_SHA256
        or hashlib.sha256(argv_json).hexdigest() != EXPECTED_COMMAND_ARGV_SHA256
        or tuple(shlex.split(EXPECTED_COMMAND)) != EXPECTED_COMMAND_ARGV
        or max(argument_lengths) >= ARG_SAFETY_LIMIT
        or len(EXPECTED_COMMAND.encode("utf-8")) >= ARG_SAFETY_LIMIT
    ):
        raise CandidateV2Error("reviewed root-helper command identity differs")
    if EXPECTED_COMMAND_ARGV[:14] != (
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
    ):
        raise CandidateV2Error("reviewed root-helper command envelope differs")


def _load_v1_module() -> types.ModuleType:
    source = _stable_file(V1_COLLECTOR_PATH, V1_COLLECTOR_SHA256)
    module = types.ModuleType("_hostkey_candidate_v2_reviewed_v1")
    module.__file__ = str(V1_COLLECTOR_PATH)
    module.__package__ = ""
    previous = sys.modules.get(module.__name__)
    sys.modules[module.__name__] = module
    try:
        exec(compile(source, str(V1_COLLECTOR_PATH), "exec", dont_inherit=True), module.__dict__)
        if (
            getattr(module, "CONTROLLER_PYTHON", None) != CONTROLLER_PYTHON
            or getattr(module, "CONTROLLER_PYTHON_BYTES", None) != CONTROLLER_PYTHON_BYTES
            or getattr(module, "CONTROLLER_PYTHON_SHA256", None) != CONTROLLER_PYTHON_SHA256
            or getattr(module, "TRANSPORT_CLOSURE_SHA256", None) != TRANSPORT_CLOSURE_SHA256
            or getattr(module, "OUTER_HOST_KEY_TYPE", None) != OUTER_HOST_KEY_TYPE
            or getattr(module, "OUTER_HOST_KEY_SHA256", None) != OUTER_HOST_KEY_SHA256
            or tuple(getattr(module, "NODES", ())) != NODES
            or getattr(module, "KNOWN_HOSTS", None) != KNOWN_HOSTS
            or not callable(getattr(module, "review_candidate", None))
        ):
            raise CandidateV2Error("reviewed v1 parser pins differ")
        return module
    except CandidateV2Error:
        raise
    except BaseException:
        raise CandidateV2Error("reviewed v1 parser could not be loaded") from None
    finally:
        if previous is None:
            sys.modules.pop(module.__name__, None)
        else:
            sys.modules[module.__name__] = previous


def _load_collection_runtime() -> tuple[types.ModuleType, types.ModuleType, type[Any]]:
    v1 = _load_v1_module()
    transport: types.ModuleType | None = None
    try:
        v1._verify_controller()
        transport, session_type = v1._load_transport_root()
        if (
            not isinstance(transport, types.ModuleType)
            or not isinstance(session_type, type)
            or not callable(getattr(transport, "_close_session_best_effort", None))
            or not callable(getattr(transport, "_release_active_transport_seal", None))
        ):
            raise CandidateV2Error("reviewed transport contract differs")
        return v1, transport, session_type
    except CandidateV2Error:
        if transport is not None:
            try:
                transport._release_active_transport_seal()
            except BaseException:
                pass
        raise
    except BaseException:
        if transport is not None:
            try:
                transport._release_active_transport_seal()
            except BaseException:
                pass
        raise CandidateV2Error("reviewed collection runtime could not be loaded") from None


def _read_hpc_secret() -> bytearray:
    value = os.environ.get(SECRET_ENV)
    if type(value) is not str or not value or any(character in value for character in "\x00\r\n"):
        raise CandidateV2Error("sudo secret environment is absent or unsafe")
    try:
        secret = bytearray(value, "utf-8")
    except UnicodeEncodeError:
        raise CandidateV2Error("sudo secret environment is absent or unsafe") from None
    if not secret or len(secret) > MAX_SECRET_BYTES:
        _wipe_secret(secret)
        raise CandidateV2Error("sudo secret environment is absent or unsafe")
    return secret


def _purge_secret_environment() -> None:
    try:
        for name in SECRET_ENV_NAMES:
            os.environ.pop(name, None)
    except BaseException:
        raise CandidateV2Error("secret environment could not be removed") from None
    if any(name in os.environ for name in SECRET_ENV_NAMES):
        raise CandidateV2Error("secret environment could not be removed")


def _wipe_secret(secret: bytearray | None) -> None:
    if secret is None:
        return
    try:
        for index in range(len(secret)):
            secret[index] = 0
        secret.clear()
    except BaseException:
        pass


def _contains_secret_material(data: bytes, secret: bytearray, secret_length: int) -> bool:
    view = memoryview(secret)[:secret_length]
    encoded = bytearray(base64.b64encode(view))
    digest = bytearray(hashlib.sha256(view).hexdigest(), "ascii")
    try:
        return data.find(view) >= 0 or data.find(encoded) >= 0 or data.find(digest) >= 0
    finally:
        view.release()
        _wipe_secret(encoded)
        _wipe_secret(digest)


def _close_unique(*objects: object) -> bool:
    failed = False
    seen: list[object] = []
    for item in objects:
        if item is None or any(item is prior for prior in seen):
            continue
        seen.append(item)
        try:
            item.close()
        except BaseException:
            failed = True
    return failed


def _parallel_reads(
    stdout: Any,
    stderr: Any,
    *,
    deadline_seconds: float,
) -> tuple[bytes, bytes]:
    if type(deadline_seconds) not in (int, float) or deadline_seconds <= 0:
        raise CandidateV2Error("channel read deadline differs")
    results: list[object] = [None, None]

    def read_one(index: int, stream: Any, limit: int) -> None:
        try:
            results[index] = stream.read(limit + 1)
        except BaseException:
            results[index] = CandidateV2Error("channel read failed")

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
    started = time.monotonic()
    for thread in threads:
        thread.start()
    for thread in threads:
        remaining = deadline_seconds - (time.monotonic() - started)
        if remaining > 0:
            thread.join(remaining)
    if any(thread.is_alive() for thread in threads):
        if _close_unique(stdout, stderr):
            raise CandidateV2Error("root-helper channel files could not be closed")
        raise CandidateV2Error("channel read deadline exceeded")
    if any(isinstance(item, BaseException) for item in results):
        raise CandidateV2Error("channel read failed")
    stdout_raw, stderr_raw = results
    if type(stdout_raw) is not bytes or type(stderr_raw) is not bytes:
        raise CandidateV2Error("channel stream type differs")
    if len(stdout_raw) > MAX_HELPER_STDOUT_BYTES or len(stderr_raw) > MAX_HELPER_STDERR_BYTES:
        raise CandidateV2Error("channel stream is too large")
    return stdout_raw, stderr_raw


def _exit_status(channel: Any, *, deadline_seconds: float) -> int:
    result: list[object] = [None]

    def receive() -> None:
        try:
            result[0] = channel.recv_exit_status()
        except BaseException:
            result[0] = CandidateV2Error("channel exit status failed")

    thread = threading.Thread(target=receive, daemon=True)
    thread.start()
    thread.join(deadline_seconds)
    if thread.is_alive():
        try:
            channel.close()
        except BaseException:
            raise CandidateV2Error("root-helper command channel could not be closed") from None
        raise CandidateV2Error("channel exit status deadline exceeded")
    returncode = result[0]
    if type(returncode) is not int or not -(2**31) <= returncode < 2**31:
        raise CandidateV2Error("channel exit status differs")
    return returncode


def execute_single_root_helper(
    hpc: Any,
    secret: bytearray,
    *,
    deadline_seconds: float = CHANNEL_DEADLINE_SECONDS,
    attempts: dict[str, int] | None = None,
) -> tuple[bytes, bytes, int]:
    """Use exactly one exec request and one secret-bearing stdin write."""

    stdin: Any | None = None
    stdout: Any | None = None
    stderr: Any | None = None
    close_failed = False
    secret_length = 0
    try:
        if (
            type(secret) is not bytearray
            or not 0 < len(secret) <= MAX_SECRET_BYTES
            or any(byte in secret for byte in (0x00, 0x0A, 0x0D))
        ):
            raise CandidateV2Error("sudo secret buffer is absent or unsafe")
        secret_length = len(secret)
        _verify_embedded_contract()
        if attempts is not None:
            attempts["exec_command_attempt_count"] = 1
        try:
            returned = hpc.exec_command(EXPECTED_COMMAND, timeout=COMMAND_TIMEOUT_SECONDS)
        except BaseException:
            raise CandidateV2Error("reviewed root-helper exec failed") from None
        if type(returned) is not tuple or len(returned) != 3:
            raise CandidateV2Error("reviewed root-helper channel contract differs")
        stdin, stdout, stderr = returned
        if stdin is stdout or stdin is stderr or stdout is stderr:
            raise CandidateV2Error("reviewed root-helper streams alias")
        try:
            command_channel = stdin.channel
            if stdout.channel is not command_channel or stderr.channel is not command_channel:
                raise CandidateV2Error("reviewed root-helper channel identity differs")
        except CandidateV2Error:
            raise
        except BaseException:
            raise CandidateV2Error("reviewed root-helper channel interface differs") from None
        input_failed = False
        try:
            secret.append(0x0A)
            if attempts is not None:
                attempts["stdin_write_attempt_count"] = 1
            if stdin.write(secret) is not None:
                input_failed = True
        except BaseException:
            input_failed = True
        try:
            stdin.flush()
        except BaseException:
            input_failed = True
        try:
            stdin.close()
        except BaseException:
            input_failed = True
            close_failed = True
        if input_failed:
            raise CandidateV2Error("sudo secret channel input failed")
        read_started = time.monotonic()
        stdout_raw, stderr_raw = _parallel_reads(
            stdout,
            stderr,
            deadline_seconds=deadline_seconds,
        )
        remaining = deadline_seconds - (time.monotonic() - read_started)
        if remaining <= 0:
            raise CandidateV2Error("channel exit status deadline exceeded")
        returncode = _exit_status(command_channel, deadline_seconds=remaining)
        if _contains_secret_material(
            stdout_raw, secret, secret_length
        ) or _contains_secret_material(stderr_raw, secret, secret_length):
            raise CandidateV2Error("secret reflection detected")
        return stdout_raw, stderr_raw, returncode
    finally:
        close_failed = _close_unique(stdin, stdout, stderr) or close_failed
        _wipe_secret(secret)
        if close_failed:
            raise CandidateV2Error("root-helper channel files could not be closed")


def _observe_outer(v1: types.ModuleType, session: Any) -> dict[str, str]:
    gateway = getattr(session, "gateway", None)
    hpc = getattr(session, "hpc", None)
    if gateway is None or hpc is None or not callable(getattr(hpc, "exec_command", None)):
        raise CandidateV2Error("reviewed outer transport is unavailable")
    try:
        observed = v1._observe_outer_host_keys(session)
    except BaseException:
        raise CandidateV2Error("outer transport identity observation failed") from None
    if observed != OUTER_HOST_KEY_SHA256:
        raise CandidateV2Error("outer transport identity differs")
    if getattr(session, "gateway", None) is not gateway or getattr(session, "hpc", None) is not hpc:
        raise CandidateV2Error("reviewed outer transport object changed")
    return dict(observed)


def _timestamp(now: datetime) -> str:
    if not isinstance(now, datetime) or now.tzinfo is None:
        raise CandidateV2Error("collection timestamp differs")
    return now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_candidate(
    *,
    collector_sha256: str,
    collected_at_utc: str,
    observed_outer: Mapping[str, str],
    helper_stdout: bytes,
    helper_stderr: bytes,
    returncode: int,
) -> dict[str, Any]:
    _verify_embedded_contract()
    collector_sha256 = _require_sha256(collector_sha256, "collector identity")
    if type(returncode) is not int or returncode != 0 or helper_stderr != b"":
        raise CandidateV2Error("root helper did not finish cleanly")
    if dict(observed_outer) != OUTER_HOST_KEY_SHA256:
        raise CandidateV2Error("outer transport identity differs")
    body: dict[str, Any] = {
        "schema": SCHEMA,
        "collected_at_utc": collected_at_utc,
        "collector_sha256": collector_sha256,
        "controller": {
            "flags": ["-I", "-B", "-S"],
            "python": CONTROLLER_PYTHON.as_posix(),
            "python_bytes": CONTROLLER_PYTHON_BYTES,
            "python_sha256": CONTROLLER_PYTHON_SHA256,
            "transport_closure_sha256": TRANSPORT_CLOSURE_SHA256,
        },
        "transport": {
            "algorithm": OUTER_HOST_KEY_TYPE,
            "infrastructure_trust_root": (
                "authenticated_gpu2_hpc_os_sshd_login_shell_standard_system_tools_v1"
            ),
            "observed_raw_key_sha256": dict(observed_outer),
            "raw_key_sha256": dict(OUTER_HOST_KEY_SHA256),
            "route": "GPU2->HPC",
        },
        "root_helper": {
            "argv_sha256": EXPECTED_COMMAND_ARGV_SHA256,
            "command_bytes": len(EXPECTED_COMMAND.encode("utf-8")),
            "command_sha256": EXPECTED_COMMAND_SHA256,
            "direct_child_cleanup_performed": False,
            "direct_child_failure_cleanup_scope": "own_allowlisted_popen_child_only",
            "exec_command_attempt_count": 1,
            "helper_source_bytes": len(ROOT_HELPER_SOURCE_BYTES),
            "helper_source_sha256": ROOT_HELPER_SOURCE_SHA256,
            "linux_max_arg_strlen": LINUX_MAX_ARG_STRLEN,
            "max_argv_element_bytes": max(
                len(item.encode("utf-8")) for item in EXPECTED_COMMAND_ARGV
            ),
            "preexisting_process_control_performed": False,
            "returncode": returncode,
            "stderr": _stream_record(helper_stderr),
            "stdin_write_attempt_count": 1,
            "stdout": _stream_record(helper_stdout),
            "verifier_bytes": len(VERIFIER_SOURCE.encode("utf-8")),
            "verifier_sha256": VERIFIER_SOURCE_SHA256,
        },
        "read_only": True,
        "remote_mutation_performed": False,
        "scientific_use": False,
        "human_review_approved": False,
        "reviewed_inventory_written": False,
    }
    body["candidate_payload_sha256"] = hashlib.sha256(_canonical_bytes(body)).hexdigest()
    return body


def _decode_helper_command(
    value: object,
    label: str,
    *,
    stdout_limit: int,
    stderr_may_be_nonempty: bool,
) -> tuple[str, str]:
    record = _exact_dict(value, {"returncode", "stderr_b64", "stdout_b64"}, label)
    if type(record["returncode"]) is not int or record["returncode"] != 0:
        raise CandidateV2Error(f"{label} return code differs")
    stdout = _decode_b64(record["stdout_b64"], f"{label} stdout", limit=stdout_limit)
    stderr = _decode_b64(
        record["stderr_b64"],
        f"{label} stderr",
        limit=MAX_TOOL_STREAM_BYTES,
    )
    if b"\x00" in stdout or b"\x00" in stderr or (stderr and not stderr_may_be_nonempty):
        raise CandidateV2Error(f"{label} stream differs")
    try:
        return stdout.decode("utf-8"), stderr.decode("utf-8")
    except UnicodeDecodeError:
        raise CandidateV2Error(f"{label} stream is not UTF-8") from None


def _helper_rounds(value: object) -> list[dict[str, Any]]:
    helper = _exact_dict(
        value,
        {
            "command_count",
            "direct_child_cleanup_performed",
            "direct_child_failure_cleanup_scope",
            "helper_sha256",
            "preexisting_process_control_performed",
            "read_only",
            "remote_mutation_performed",
            "rounds",
            "schema",
            "scientific_use",
        },
        "root helper output",
    )
    if (
        helper["schema"] != HELPER_SCHEMA
        or helper["helper_sha256"] != ROOT_HELPER_SOURCE_SHA256
        or type(helper["command_count"]) is not int
        or helper["command_count"] != EXPECTED_HELPER_COMMAND_COUNT
        or helper["direct_child_cleanup_performed"] is not False
        or helper["direct_child_failure_cleanup_scope"] != "own_allowlisted_popen_child_only"
        or helper["preexisting_process_control_performed"] is not False
        or helper["read_only"] is not True
        or helper["remote_mutation_performed"] is not False
        or helper["scientific_use"] is not False
    ):
        raise CandidateV2Error("root helper output header differs")
    rounds = helper["rounds"]
    if type(rounds) is not list or len(rounds) != 2:
        raise CandidateV2Error("root helper must contain exactly two rounds")
    projected: list[dict[str, Any]] = []
    for expected_index, round_value in enumerate(rounds, 1):
        record = _exact_dict(
            round_value,
            {"index", "known_hosts", "nodes"},
            f"helper round {expected_index}",
        )
        if type(record["index"]) is not int or record["index"] != expected_index:
            raise CandidateV2Error("root helper round index differs")
        known = _exact_dict(
            record["known_hosts"],
            {"content", "sha256", "stat_after", "stat_before"},
            f"helper round {expected_index} known_hosts",
        )
        stat_before, _ = _decode_helper_command(
            known["stat_before"],
            "known_hosts stat before",
            stdout_limit=MAX_TOOL_STREAM_BYTES,
            stderr_may_be_nonempty=False,
        )
        sha256_stdout, _ = _decode_helper_command(
            known["sha256"],
            "known_hosts sha256",
            stdout_limit=MAX_TOOL_STREAM_BYTES,
            stderr_may_be_nonempty=False,
        )
        content, _ = _decode_helper_command(
            known["content"],
            "known_hosts content",
            stdout_limit=MAX_KNOWN_HOSTS_BYTES,
            stderr_may_be_nonempty=False,
        )
        stat_after, _ = _decode_helper_command(
            known["stat_after"],
            "known_hosts stat after",
            stdout_limit=MAX_TOOL_STREAM_BYTES,
            stderr_may_be_nonempty=False,
        )
        nodes = _exact_dict(record["nodes"], set(NODES), f"helper round {expected_index} nodes")
        projected_nodes: dict[str, Any] = {}
        for node in NODES:
            node_record = _exact_dict(
                nodes[node],
                {"hostname", "ssh_keygen", "ssh_keyscan", "system_public_key"},
                f"helper round {expected_index} {node}",
            )
            hostname, _ = _decode_helper_command(
                node_record["hostname"],
                f"{node} hostname",
                stdout_limit=MAX_TOOL_STREAM_BYTES,
                stderr_may_be_nonempty=False,
            )
            keygen, _ = _decode_helper_command(
                node_record["ssh_keygen"],
                f"{node} ssh-keygen",
                stdout_limit=MAX_TOOL_STREAM_BYTES,
                stderr_may_be_nonempty=False,
            )
            keyscan, _ = _decode_helper_command(
                node_record["ssh_keyscan"],
                f"{node} ssh-keyscan",
                stdout_limit=MAX_TOOL_STREAM_BYTES,
                stderr_may_be_nonempty=True,
            )
            system_key, _ = _decode_helper_command(
                node_record["system_public_key"],
                f"{node} system public key",
                stdout_limit=MAX_TOOL_STREAM_BYTES,
                stderr_may_be_nonempty=False,
            )
            projected_nodes[node] = {
                "hostname_stdout_b64": base64.b64encode(hostname.encode()).decode("ascii"),
                "keyscan_stdout_b64": base64.b64encode(keyscan.encode()).decode("ascii"),
                "ssh_keygen_stdout_b64": base64.b64encode(keygen.encode()).decode("ascii"),
                "system_public_key_stdout_b64": base64.b64encode(system_key.encode()).decode(
                    "ascii"
                ),
            }
        projected.append(
            {
                "index": expected_index,
                "known_hosts": {
                    "content_b64": base64.b64encode(content.encode()).decode("ascii"),
                    "path": KNOWN_HOSTS,
                    "sha256_stdout_b64": base64.b64encode(sha256_stdout.encode()).decode("ascii"),
                    "stat_after_stdout_b64": base64.b64encode(stat_after.encode()).decode("ascii"),
                    "stat_before_stdout_b64": base64.b64encode(stat_before.encode()).decode(
                        "ascii"
                    ),
                },
                "nodes": projected_nodes,
            }
        )
    _require_plain_json_tree(helper, "root helper output")
    return projected


def review_candidate(value: object, *, v1_module: types.ModuleType | None = None) -> dict[str, Any]:
    _verify_embedded_contract()
    candidate = _exact_dict(
        value,
        {
            "candidate_payload_sha256",
            "collected_at_utc",
            "collector_sha256",
            "controller",
            "human_review_approved",
            "read_only",
            "remote_mutation_performed",
            "reviewed_inventory_written",
            "root_helper",
            "schema",
            "scientific_use",
            "transport",
        },
        "candidate",
    )
    if (
        candidate["schema"] != SCHEMA
        or candidate["read_only"] is not True
        or candidate["remote_mutation_performed"] is not False
        or candidate["scientific_use"] is not False
        or candidate["human_review_approved"] is not False
        or candidate["reviewed_inventory_written"] is not False
        or type(candidate["collected_at_utc"]) is not str
        or UTC_RE.fullmatch(candidate["collected_at_utc"]) is None
    ):
        raise CandidateV2Error("candidate header differs")
    try:
        observed_time = datetime.strptime(
            candidate["collected_at_utc"], "%Y-%m-%dT%H:%M:%SZ"
        ).replace(tzinfo=UTC)
    except ValueError:
        raise CandidateV2Error("candidate timestamp differs") from None
    if observed_time.year < 2026:
        raise CandidateV2Error("candidate timestamp differs")
    collector_sha = _require_sha256(candidate["collector_sha256"], "collector identity")
    controller = _exact_dict(
        candidate["controller"],
        {"flags", "python", "python_bytes", "python_sha256", "transport_closure_sha256"},
        "candidate controller",
    )
    if type(controller["python_bytes"]) is not int:
        raise CandidateV2Error("candidate controller metadata type differs")
    if controller != {
        "flags": ["-I", "-B", "-S"],
        "python": CONTROLLER_PYTHON.as_posix(),
        "python_bytes": CONTROLLER_PYTHON_BYTES,
        "python_sha256": CONTROLLER_PYTHON_SHA256,
        "transport_closure_sha256": TRANSPORT_CLOSURE_SHA256,
    }:
        raise CandidateV2Error("candidate controller identity differs")
    transport = _exact_dict(
        candidate["transport"],
        {
            "algorithm",
            "infrastructure_trust_root",
            "observed_raw_key_sha256",
            "raw_key_sha256",
            "route",
        },
        "candidate transport",
    )
    if transport != {
        "algorithm": OUTER_HOST_KEY_TYPE,
        "infrastructure_trust_root": (
            "authenticated_gpu2_hpc_os_sshd_login_shell_standard_system_tools_v1"
        ),
        "observed_raw_key_sha256": OUTER_HOST_KEY_SHA256,
        "raw_key_sha256": OUTER_HOST_KEY_SHA256,
        "route": "GPU2->HPC",
    }:
        raise CandidateV2Error("candidate outer transport differs")
    root = _exact_dict(
        candidate["root_helper"],
        {
            "argv_sha256",
            "command_bytes",
            "command_sha256",
            "direct_child_cleanup_performed",
            "direct_child_failure_cleanup_scope",
            "exec_command_attempt_count",
            "helper_source_bytes",
            "helper_source_sha256",
            "linux_max_arg_strlen",
            "max_argv_element_bytes",
            "preexisting_process_control_performed",
            "returncode",
            "stderr",
            "stdin_write_attempt_count",
            "stdout",
            "verifier_bytes",
            "verifier_sha256",
        },
        "candidate root helper",
    )
    expected_root_metadata = {
        "argv_sha256": EXPECTED_COMMAND_ARGV_SHA256,
        "command_bytes": len(EXPECTED_COMMAND.encode("utf-8")),
        "command_sha256": EXPECTED_COMMAND_SHA256,
        "direct_child_cleanup_performed": False,
        "direct_child_failure_cleanup_scope": "own_allowlisted_popen_child_only",
        "exec_command_attempt_count": 1,
        "helper_source_bytes": len(ROOT_HELPER_SOURCE_BYTES),
        "helper_source_sha256": ROOT_HELPER_SOURCE_SHA256,
        "linux_max_arg_strlen": LINUX_MAX_ARG_STRLEN,
        "max_argv_element_bytes": max(len(item.encode("utf-8")) for item in EXPECTED_COMMAND_ARGV),
        "preexisting_process_control_performed": False,
        "returncode": 0,
        "stdin_write_attempt_count": 1,
        "verifier_bytes": len(VERIFIER_SOURCE.encode("utf-8")),
        "verifier_sha256": VERIFIER_SOURCE_SHA256,
    }
    integer_fields = {
        "command_bytes",
        "exec_command_attempt_count",
        "helper_source_bytes",
        "linux_max_arg_strlen",
        "max_argv_element_bytes",
        "returncode",
        "stdin_write_attempt_count",
        "verifier_bytes",
    }
    if any(type(root[key]) is not int for key in integer_fields):
        raise CandidateV2Error("candidate root-helper metadata type differs")
    if (
        root["direct_child_cleanup_performed"] is not False
        or root["preexisting_process_control_performed"] is not False
    ):
        raise CandidateV2Error("candidate root-helper process-control metadata differs")
    if {key: root[key] for key in expected_root_metadata} != expected_root_metadata:
        raise CandidateV2Error("candidate root-helper metadata differs")
    helper_stdout = _decode_stream_record(
        root["stdout"], "root helper stdout", limit=MAX_HELPER_STDOUT_BYTES
    )
    helper_stderr = _decode_stream_record(
        root["stderr"], "root helper stderr", limit=MAX_HELPER_STDERR_BYTES
    )
    if helper_stderr != b"":
        raise CandidateV2Error("root helper stderr is not empty")
    helper_value = _strict_json_bytes(
        helper_stdout,
        label="root helper stdout",
        require_newline=True,
    )
    projected_rounds = _helper_rounds(helper_value)
    _require_plain_json_tree(candidate, "candidate")
    body = dict(candidate)
    declared = _require_sha256(body.pop("candidate_payload_sha256"), "candidate payload identity")
    if hashlib.sha256(_canonical_bytes(body)).hexdigest() != declared:
        raise CandidateV2Error("candidate payload SHA-256 differs")
    v1 = _load_v1_module() if v1_module is None else v1_module
    v1_candidate: dict[str, Any] = {
        "schema": v1.SCHEMA,
        "collected_at_utc": candidate["collected_at_utc"],
        "collector_sha256": V1_COLLECTOR_SHA256,
        "controller": dict(controller),
        "transport": dict(transport),
        "rounds": projected_rounds,
        "read_only": True,
        "remote_mutation_performed": False,
        "scientific_use": False,
        "human_review_approved": False,
    }
    v1_candidate["candidate_payload_sha256"] = hashlib.sha256(
        v1._canonical_bytes(v1_candidate)
    ).hexdigest()
    try:
        reviewed_v1 = v1.review_candidate(v1_candidate)
    except BaseException:
        raise CandidateV2Error("root helper scientific identity evidence differs") from None
    return {
        "schema": REVIEW_SCHEMA,
        "candidate_payload_sha256": declared,
        "collector_sha256": collector_sha,
        "helper_source_sha256": ROOT_HELPER_SOURCE_SHA256,
        "helper_stdout_sha256": hashlib.sha256(helper_stdout).hexdigest(),
        "known_hosts": reviewed_v1["known_hosts"],
        "nodes": reviewed_v1["nodes"],
        "process_control": {
            "direct_child_cleanup_performed": False,
            "direct_child_failure_cleanup_scope": "own_allowlisted_popen_child_only",
            "preexisting_process_control_performed": False,
        },
        "read_only": True,
        "remote_mutation_performed": False,
        "scientific_use": False,
        "human_review_approved": False,
        "reviewed_inventory_written": False,
    }


def _load_candidate_file(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise CandidateV2Error("candidate input must be a regular non-symlink file")
    if path.stat().st_size > MAX_CANDIDATE_BYTES:
        raise CandidateV2Error("candidate input is too large")
    try:
        raw = path.read_bytes()
    except OSError:
        raise CandidateV2Error("candidate input could not be read") from None
    return _strict_json_bytes(raw, label="candidate input", require_newline=True)


def _base_payload(*, collector_sha256: str | None) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "event": EVENT,
        "collector_sha256": collector_sha256,
        "connection_attempted": False,
        "connection_opened": False,
        "outer_transport_verified": False,
        "secret_environment_removed": False,
        "secret_buffer_wipe_attempted": False,
        "exec_command_attempt_count": 0,
        "stdin_write_attempt_count": 0,
        "transport_closed": False,
        "retry_performed": False,
        "read_only": True,
        "remote_mutation_performed": False,
        "scientific_use": False,
        "human_review_approved": False,
        "reviewed_inventory_written": False,
    }


def _parser() -> argparse.ArgumentParser:
    parser = _StdoutOnlyParser(description=__doc__, allow_abbrev=False)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--collect", action="store_true")
    action.add_argument("--review-candidate", type=Path)
    parser.add_argument("--expected-collector-sha256")
    return parser


def run(argv: Sequence[str] | None = None) -> int:
    try:
        args = _parser().parse_args(argv)
    except CandidateV2Error as exc:
        payload = _base_payload(collector_sha256=None)
        payload["event"] = EVENT + "_blocked"
        payload["reason"] = str(exc)
        print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
        return 2
    if not args.collect and args.review_candidate is None:
        payload = _base_payload(collector_sha256=None)
        payload["event"] = EVENT + "_local_plan"
        print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
        return 0

    payload = _base_payload(collector_sha256=None)
    transport: types.ModuleType | None = None
    session: Any | None = None
    secret: bytearray | None = None
    candidate: dict[str, Any] | None = None
    blocked_reason: str | None = None
    close_failed = False
    attempts = {
        "exec_command_attempt_count": 0,
        "stdin_write_attempt_count": 0,
    }
    try:
        expected_self = _require_sha256(
            args.expected_collector_sha256,
            "expected collector identity",
        )
        payload["collector_sha256"] = expected_self
        self_path = Path(__file__).resolve(strict=True)
        if os.path.normcase(str(self_path)) != os.path.normcase(
            str(COLLECTOR_PATH.resolve(strict=True))
        ):
            raise CandidateV2Error("collector path is not canonical")
        _stable_file(self_path, expected_self)
        _verify_embedded_contract()
        if args.review_candidate is not None:
            reviewed = review_candidate(_load_candidate_file(args.review_candidate))
            if reviewed["collector_sha256"] != expected_self:
                raise CandidateV2Error("candidate collector differs from reviewed collector")
            print(json.dumps(reviewed, sort_keys=True, separators=(",", ":")), flush=True)
            return 0
        v1, transport, session_type = _load_collection_runtime()
        payload["connection_attempted"] = True
        try:
            session = session_type()
            entered = session.__enter__()
            if entered is not session:
                raise CandidateV2Error("reviewed transport context differs")
            payload["connection_opened"] = True
            verified_gateway = session.gateway
            verified_hpc = session.hpc
            observed = _observe_outer(v1, session)
            payload["outer_transport_verified"] = True
            secret = _read_hpc_secret()
            _purge_secret_environment()
            payload["secret_environment_removed"] = True
            if session.gateway is not verified_gateway or session.hpc is not verified_hpc:
                raise CandidateV2Error("reviewed outer transport object changed")
            helper_stdout, helper_stderr, returncode = execute_single_root_helper(
                verified_hpc,
                secret,
                attempts=attempts,
            )
            secret = None
            payload["secret_buffer_wipe_attempted"] = True
            candidate = build_candidate(
                collector_sha256=expected_self,
                collected_at_utc=_timestamp(datetime.now(UTC)),
                observed_outer=observed,
                helper_stdout=helper_stdout,
                helper_stderr=helper_stderr,
                returncode=returncode,
            )
            review_candidate(candidate, v1_module=v1)
        except CandidateV2Error as exc:
            blocked_reason = str(exc)
        except BaseException:
            blocked_reason = "pinned outer transport or root-helper collection failed"
    except CandidateV2Error as exc:
        blocked_reason = str(exc)
    finally:
        payload.update(attempts)
        _wipe_secret(secret)
        if secret is not None:
            payload["secret_buffer_wipe_attempted"] = True
        try:
            _purge_secret_environment()
            payload["secret_environment_removed"] = True
        except CandidateV2Error:
            if blocked_reason is None:
                blocked_reason = "secret environment could not be removed"
        failure = sys.exc_info()
        if session is not None and transport is not None:
            try:
                transport._close_session_best_effort(session, failure)
            except BaseException:
                close_failed = True
        elif session is not None:
            close_failed = True
        if transport is not None:
            try:
                transport._release_active_transport_seal()
            except BaseException:
                close_failed = True
        payload["transport_closed"] = bool(payload["connection_opened"] and not close_failed)

    if close_failed:
        blocked_reason = "read-only transport could not be closed"
        candidate = None
    if blocked_reason is not None or candidate is None:
        payload["event"] = EVENT + "_blocked"
        payload["reason"] = blocked_reason or "candidate collection did not complete"
        print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
        return 2
    print(json.dumps(candidate, sort_keys=True, separators=(",", ":")), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
