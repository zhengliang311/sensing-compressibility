"""One-command diagnostic for the HPC login-node root known_hosts stat.

The default mode is local-only and opens no connection.  ``--diagnose`` uses
the pinned host-key collector solely as the reviewed controller and transport
root, verifies both outer SSH host keys, executes the exact failed
``known_hosts_stat`` command once, closes the transport, and emits bounded
diagnostic evidence on stdout.  It never continues into candidate collection,
contacts a compute node, writes an inventory, or retries.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shlex
import stat
import sys
import types
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REVISION = LOCAL_ROOT / "scripts/revision"
DIAGNOSTIC_PATH = REVISION / "diagnose_hpc_login_known_hosts_stat.py"
COLLECTOR_PATH = REVISION / "collect_hpc_internal_hostkey_candidates.py"
COLLECTOR_SHA256 = "bc23a03c7c49707573373de2e8cd239eff7870d11f07f07440cb3090bdba7e51"
CONTROLLER_PYTHON = Path(r"D:\miniconda3\python.exe")
CONTROLLER_PYTHON_BYTES = 105_288
CONTROLLER_PYTHON_SHA256 = "f77193cf0405ab440c39324bdb2f8864596321c1df888adbbe357f3d760f4716"
TRANSPORT_CLOSURE_SHA256 = "7fb1265012014765212183a549f7af8c0f221c31acf75746a070d758adf25b29"
OUTER_HOST_KEY_TYPE = "ssh-ed25519"
OUTER_HOST_KEY_SHA256 = {
    "gateway": "257b961fc4fe419da51800831827dd024f529c5ecb2e91f6537bfaee5bbaa2e5",
    "hpc": "9c461d38cbaa1213f500ae78f504e236942eec6fa6af7663d4538526370d4a01",
}
SCHEMA = "hpc_login_known_hosts_stat_diagnostic_v1"
EVENT = "hpc_login_known_hosts_stat_diagnostic"
COMMAND_LABEL = "known_hosts_stat"
COMMAND_TIMEOUT_SECONDS = 45
MAX_STREAM_BYTES = 64 * 1024
HASH_RE = re.compile(r"[0-9a-f]{64}")
SAFE_EXCEPTION_CLASS_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")
EXPECTED_COMMAND_ARGV = (
    "/usr/bin/sudo",
    "-n",
    "/usr/bin/env",
    "-i",
    "PATH=/usr/bin:/bin",
    "LC_ALL=C",
    "LANG=C",
    "/usr/bin/stat",
    "--format=%d|%i|%s|%Y|%f|%u|%g",
    "--",
    "/root/.ssh/known_hosts",
)
EXPECTED_COMMAND = shlex.join(EXPECTED_COMMAND_ARGV)
EXPECTED_COMMAND_SHA256 = "d03975ffd57065b6bad1908ab0ebbb5571fbe29b8d72b9c400f46c92e18c9820"
FORBIDDEN_COMMAND_FRAGMENTS = ("\n", "\r", ";", "&&", "||", ">", "<", "$(", "`")


class DiagnosticError(RuntimeError):
    """A local identity, transport, or diagnostic contract failed closed."""


def _require_sha256(value: object, label: str) -> str:
    if not isinstance(value, str) or HASH_RE.fullmatch(value) is None:
        raise DiagnosticError(f"{label} is not a lower-case SHA-256")
    return value


def _stable_file(path: Path, expected_sha256: str, *, expected_bytes: int | None = None) -> bytes:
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
        or (expected_bytes is not None and len(payload) != expected_bytes)
        or hashlib.sha256(payload).hexdigest() != expected_sha256
    ):
        raise DiagnosticError("reviewed local file identity differs")
    return payload


def _load_reviewed_runtime() -> tuple[types.ModuleType, types.ModuleType, type[Any]]:
    source = _stable_file(COLLECTOR_PATH, COLLECTOR_SHA256)
    module = types.ModuleType("_known_hosts_stat_diagnostic_reviewed_collector")
    module.__file__ = str(COLLECTOR_PATH)
    module.__package__ = ""
    previous = sys.modules.get(module.__name__)
    sys.modules[module.__name__] = module
    transport: types.ModuleType | None = None
    try:
        exec(compile(source, str(COLLECTOR_PATH), "exec", dont_inherit=True), module.__dict__)
        if (
            getattr(module, "CONTROLLER_PYTHON", None) != CONTROLLER_PYTHON
            or getattr(module, "CONTROLLER_PYTHON_BYTES", None) != CONTROLLER_PYTHON_BYTES
            or getattr(module, "CONTROLLER_PYTHON_SHA256", None) != CONTROLLER_PYTHON_SHA256
            or getattr(module, "TRANSPORT_CLOSURE_SHA256", None) != TRANSPORT_CLOSURE_SHA256
            or getattr(module, "OUTER_HOST_KEY_TYPE", None) != OUTER_HOST_KEY_TYPE
            or getattr(module, "OUTER_HOST_KEY_SHA256", None) != OUTER_HOST_KEY_SHA256
        ):
            raise DiagnosticError("reviewed collector runtime pins differ")
        module._verify_controller()
        transport, session_type = module._load_transport_root()
        if (
            not isinstance(transport, types.ModuleType)
            or not isinstance(session_type, type)
            or not callable(getattr(transport, "_close_session_best_effort", None))
        ):
            raise DiagnosticError("reviewed transport contract differs")
        return module, transport, session_type
    except BaseException as exc:
        if transport is not None:
            try:
                transport._release_active_transport_seal()
            except BaseException:
                pass
        if isinstance(exc, DiagnosticError):
            raise
        raise DiagnosticError("reviewed diagnostic runtime could not be loaded") from None
    finally:
        if previous is None:
            sys.modules.pop(module.__name__, None)
        else:
            sys.modules[module.__name__] = previous


def _reviewed_command(collector: types.ModuleType) -> str:
    try:
        collector.validate_reviewed_commands()
        commands = collector._REVIEWED_COMMANDS
        command = commands[COMMAND_LABEL]
    except BaseException:
        raise DiagnosticError("reviewed diagnostic command is unavailable") from None
    if (
        not isinstance(commands, Mapping)
        or not isinstance(command, str)
        or command != EXPECTED_COMMAND
        or tuple(shlex.split(command)) != EXPECTED_COMMAND_ARGV
        or hashlib.sha256(command.encode("utf-8")).hexdigest() != EXPECTED_COMMAND_SHA256
        or any(fragment in command for fragment in FORBIDDEN_COMMAND_FRAGMENTS)
        or any(
            not word.startswith("/")
            for word in (
                EXPECTED_COMMAND_ARGV[0],
                EXPECTED_COMMAND_ARGV[2],
                EXPECTED_COMMAND_ARGV[7],
            )
        )
    ):
        raise DiagnosticError("reviewed diagnostic command identity differs")
    return command


def _stream_record(value: object) -> dict[str, Any]:
    if not isinstance(value, str):
        return {"valid": False, "rejection": "non_text"}
    try:
        raw = value.encode("utf-8")
    except UnicodeEncodeError:
        return {"valid": False, "rejection": "non_utf8_text"}
    record: dict[str, Any] = {
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "encoding": "base64_of_utf8_session_text",
    }
    if "\x00" in value:
        record.update({"valid": False, "rejection": "nul"})
    elif len(raw) > MAX_STREAM_BYTES:
        record.update({"valid": False, "rejection": "too_large"})
    else:
        record.update({"valid": True, "content_b64": base64.b64encode(raw).decode("ascii")})
    return record


def _classify_returncode(returncode: int, stderr: str) -> str:
    if returncode == 0:
        return "stat_succeeded"
    lowered = stderr.lower()
    if "a password is required" in lowered or "no askpass" in lowered:
        return "sudo_noninteractive_auth_required"
    if (
        "not allowed to execute" in lowered
        or "not in the sudoers" in lowered
        or "may not run sudo" in lowered
    ):
        return "sudo_policy_denied"
    if "/root/.ssh/known_hosts" in lowered and (
        "no such file" in lowered or "cannot stat" in lowered
    ):
        return "known_hosts_missing"
    if "permission denied" in lowered:
        return "permission_denied"
    if "command not found" in lowered:
        return "executable_missing"
    return "remote_nonzero_unclassified"


def diagnose_session(session: Any, collector: types.ModuleType) -> dict[str, Any]:
    """Run the reviewed login-node command exactly once and never continue."""

    try:
        outer = collector._observe_outer_host_keys(session)
    except BaseException:
        raise DiagnosticError("outer transport identity observation failed") from None
    if outer != OUTER_HOST_KEY_SHA256:
        raise DiagnosticError("outer transport identity differs")
    command = _reviewed_command(collector)
    try:
        result = session.login(command, timeout=COMMAND_TIMEOUT_SECONDS)
    except BaseException as exc:
        exception_class = type(exc).__name__
        if SAFE_EXCEPTION_CLASS_RE.fullmatch(exception_class) is None:
            exception_class = "Exception"
        return {
            "result_kind": "transport_exception",
            "classification": "login_exec_or_transport_exception",
            "exception_class": exception_class,
            "returncode": None,
            "stdout": None,
            "stderr": None,
            "outer_observed_raw_key_sha256": dict(outer),
        }
    returncode = getattr(result, "returncode", None)
    stdout_value = getattr(result, "stdout", None)
    stderr_value = getattr(result, "stderr", None)
    stdout = _stream_record(stdout_value)
    stderr = _stream_record(stderr_value)
    if type(returncode) is not int or not -(2**31) <= returncode < 2**31:
        result_kind = "output_contract_error"
        classification = "returncode_invalid"
        returncode = None
    elif not stdout["valid"] or not stderr["valid"]:
        result_kind = "output_contract_error"
        classification = "stream_invalid"
    else:
        result_kind = "remote_result"
        classification = _classify_returncode(returncode, stderr_value)
    return {
        "result_kind": result_kind,
        "classification": classification,
        "exception_class": None,
        "returncode": returncode,
        "stdout": stdout,
        "stderr": stderr,
        "outer_observed_raw_key_sha256": dict(outer),
    }


def _base_payload(*, diagnostic_sha256: str | None) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "event": EVENT,
        "diagnostic_only": True,
        "diagnostic_sha256": diagnostic_sha256,
        "collector_sha256": COLLECTOR_SHA256,
        "command_label": COMMAND_LABEL,
        "command_sha256": EXPECTED_COMMAND_SHA256,
        "command_timeout_seconds": COMMAND_TIMEOUT_SECONDS,
        "command_attempt_count": 0,
        "connection_attempted": False,
        "connection_opened": False,
        "outer_transport_verified": False,
        "transport_closed": False,
        "retry_performed": False,
        "candidate_collected": False,
        "reviewed_inventory_written": False,
        "human_review_approved": False,
        "follow_up_collection_authorized": False,
        "remote_write_command_issued": False,
        "internal_node_connection_attempted": False,
        "scientific_use": False,
        "stream_identity_scope": "utf8_reencoding_of_reviewed_session_text",
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diagnose", action="store_true")
    parser.add_argument("--expected-diagnostic-sha256")
    return parser


def run(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not args.diagnose:
        payload = _base_payload(diagnostic_sha256=None)
        payload["event"] = EVENT + "_local_plan"
        print(json.dumps(payload, sort_keys=True), flush=True)
        return 0

    expected_self: str | None = None
    payload = _base_payload(diagnostic_sha256=None)
    transport: types.ModuleType | None = None
    session: Any | None = None
    outcome: dict[str, Any] | None = None
    blocked_reason: str | None = None
    close_failed = False
    try:
        expected_self = _require_sha256(
            args.expected_diagnostic_sha256, "expected diagnostic identity"
        )
        payload["diagnostic_sha256"] = expected_self
        self_path = Path(__file__).resolve(strict=True)
        if os.path.normcase(str(self_path)) != os.path.normcase(
            str(DIAGNOSTIC_PATH.resolve(strict=True))
        ):
            raise DiagnosticError("diagnostic path is not canonical")
        _stable_file(self_path, expected_self)
        collector, transport, session_type = _load_reviewed_runtime()
        payload["connection_attempted"] = True
        try:
            session = session_type()
            entered = session.__enter__()
            if entered is not session:
                raise DiagnosticError("reviewed transport context differs")
            payload["connection_opened"] = True
            outcome = diagnose_session(session, collector)
            payload["outer_transport_verified"] = True
            payload["command_attempt_count"] = 1
        except DiagnosticError as exc:
            blocked_reason = str(exc)
        except BaseException:
            blocked_reason = "pinned outer transport connection failed"
    except DiagnosticError as exc:
        blocked_reason = str(exc)
    finally:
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
        payload.update(
            {
                "event": EVENT + "_blocked",
                "result_kind": "close_failure",
                "classification": "transport_close_failure",
                "prior_result": outcome,
                "reason": "read-only transport could not be closed",
            }
        )
        print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
        return 2
    if blocked_reason is not None:
        payload.update(
            {
                "event": EVENT + "_blocked",
                "result_kind": "blocked_before_remote_result",
                "classification": "pre_result_failure",
                "reason": blocked_reason,
            }
        )
        print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
        return 2
    if outcome is None:  # pragma: no cover - structural invariant
        raise RuntimeError("diagnostic outcome is unavailable")
    payload.update(outcome)
    payload["event"] = EVENT + "_completed"
    print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)
    return 0 if outcome["result_kind"] == "remote_result" else 2


if __name__ == "__main__":
    raise SystemExit(run())
