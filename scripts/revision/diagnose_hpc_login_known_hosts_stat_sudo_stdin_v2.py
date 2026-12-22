"""One-command sudo-stdin diagnostic for the HPC login-node known_hosts stat.

The default mode is local-only.  Explicit ``--diagnose`` verifies this file,
the fixed controller, the pinned collector/Paramiko closure, and both outer SSH
host keys before issuing exactly one fixed ``sudo -S`` stat command on the HPC
login connection.  The sudo password comes only from ``HPC_PASSWORD`` and is
written once to channel stdin; it is never placed in argv, a remote environment,
diagnostic output, an exception message, or a file.  The program never retries,
contacts a compute node, collects a host-key candidate, or writes an inventory.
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
from collections.abc import Sequence
from pathlib import Path
from typing import Any

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REVISION = LOCAL_ROOT / "scripts/revision"
DIAGNOSTIC_PATH = REVISION / "diagnose_hpc_login_known_hosts_stat_sudo_stdin_v2.py"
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
SCHEMA = "hpc_login_known_hosts_stat_sudo_stdin_diagnostic_v2"
EVENT = "hpc_login_known_hosts_stat_sudo_stdin_diagnostic"
COMMAND_LABEL = "known_hosts_stat_sudo_stdin"
COMMAND_TIMEOUT_SECONDS = 45
MAX_STREAM_BYTES = 64 * 1024
MAX_SECRET_BYTES = 4096
SECRET_ENV = "HPC_PASSWORD"
SECRET_ENV_NAMES = ("GPU2_PASSWORD", "HPC_PASSWORD")
HASH_RE = re.compile(r"[0-9a-f]{64}")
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
    "/usr/bin/stat",
    "--format=%d|%i|%s|%Y|%f|%u|%g",
    "--",
    "/root/.ssh/known_hosts",
)
EXPECTED_COMMAND = shlex.join(EXPECTED_COMMAND_ARGV)
EXPECTED_COMMAND_SHA256 = "46f2372faf60010521bd04fee0b225c937f89a6609af6a58d12b70f346ffa979"
FORBIDDEN_COMMAND_FRAGMENTS = ("\n", "\r", ";", "&&", "||", ">", "<", "$(", "`")
SAFE_DIAGNOSTIC_REASONS = frozenset(
    {
        "expected diagnostic identity is not a lower-case SHA-256",
        "expected file identity is not a lower-case SHA-256",
        "reviewed local file is a symlink",
        "reviewed local file is unavailable",
        "reviewed local file traverses a reparse point",
        "reviewed local file could not be opened",
        "reviewed local file identity differs",
        "reviewed collector runtime pins differ",
        "reviewed transport contract differs",
        "reviewed diagnostic runtime could not be loaded",
        "reviewed diagnostic command identity differs",
        "sudo secret environment is absent or unsafe",
        "secret environment could not be removed",
        "sudo secret buffer is absent or unsafe",
        "reviewed outer transport is unavailable",
        "reviewed HPC channel is unavailable",
        "outer transport identity observation failed",
        "outer transport identity differs",
        "reviewed transport context differs",
    }
)


class DiagnosticError(RuntimeError):
    """A local identity, secret, transport, or diagnostic contract failed closed."""


def _safe_diagnostic_reason(error: BaseException, fallback: str) -> str:
    if (
        type(error) is DiagnosticError
        and len(error.args) == 1
        and type(error.args[0]) is str
        and error.args[0] in SAFE_DIAGNOSTIC_REASONS
    ):
        return error.args[0]
    return fallback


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
    module = types.ModuleType("_sudo_stdin_diagnostic_reviewed_collector")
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


def _reviewed_command() -> str:
    command = EXPECTED_COMMAND
    if (
        tuple(shlex.split(command)) != EXPECTED_COMMAND_ARGV
        or hashlib.sha256(command.encode("utf-8")).hexdigest() != EXPECTED_COMMAND_SHA256
        or any(fragment in command for fragment in FORBIDDEN_COMMAND_FRAGMENTS)
        or any(
            not word.startswith("/")
            for word in (
                EXPECTED_COMMAND_ARGV[0],
                EXPECTED_COMMAND_ARGV[4],
                EXPECTED_COMMAND_ARGV[9],
            )
        )
    ):
        raise DiagnosticError("reviewed diagnostic command identity differs")
    return command


def _read_hpc_secret() -> bytearray:
    value = os.environ.get(SECRET_ENV)
    if (
        not isinstance(value, str)
        or not value
        or any(character in value for character in "\x00\r\n")
    ):
        raise DiagnosticError("sudo secret environment is absent or unsafe")
    try:
        secret = bytearray(value, "utf-8")
    except UnicodeEncodeError:
        raise DiagnosticError("sudo secret environment is absent or unsafe") from None
    if not secret or len(secret) > MAX_SECRET_BYTES:
        _wipe_secret(secret)
        raise DiagnosticError("sudo secret environment is absent or unsafe")
    return secret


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


def _contains_secret(data: bytes, secret: bytearray, secret_length: int) -> bool:
    view = memoryview(secret)[:secret_length]
    try:
        return data.find(view) >= 0
    finally:
        view.release()


def _stream_record(value: object, *, redact: bool) -> dict[str, Any]:
    if not isinstance(value, bytes):
        return {"valid": False, "rejection": "non_bytes"}
    if redact:
        return {"valid": False, "rejection": "secret_reflection"}
    record: dict[str, Any] = {
        "bytes": len(value),
        "sha256": hashlib.sha256(value).hexdigest(),
        "encoding": "base64_of_exact_channel_bytes",
    }
    if b"\x00" in value:
        record.update({"valid": False, "rejection": "nul"})
    elif len(value) > MAX_STREAM_BYTES:
        record.update({"valid": False, "rejection": "too_large"})
    else:
        record.update({"valid": True, "content_b64": base64.b64encode(value).decode("ascii")})
    return record


def _classify_returncode(returncode: int, stderr: bytes) -> str:
    if returncode == 0:
        return "stat_succeeded"
    lowered = stderr.lower()
    if b"incorrect password" in lowered or b"sorry, try again" in lowered:
        return "sudo_authentication_failed"
    if b"a password is required" in lowered or b"no askpass" in lowered:
        return "sudo_noninteractive_auth_required"
    if (
        b"not allowed to execute" in lowered
        or b"not in the sudoers" in lowered
        or b"may not run sudo" in lowered
    ):
        return "sudo_policy_denied"
    if b"/root/.ssh/known_hosts" in lowered and (
        b"no such file" in lowered or b"cannot stat" in lowered
    ):
        return "known_hosts_missing"
    if b"permission denied" in lowered:
        return "permission_denied"
    return "remote_nonzero_unclassified"


def _close_channel_files(*files: object) -> bool:
    failed = False
    seen: list[object] = []
    for file_object in files:
        if file_object is None or any(file_object is existing for existing in seen):
            continue
        seen.append(file_object)
        try:
            file_object.close()
        except BaseException:
            failed = True
    return failed


def execute_single_sudo_stat(hpc: Any, secret: bytearray) -> dict[str, Any]:
    """Issue one exec request and one secret-bearing stdin write, then stop."""

    stdin: Any | None = None
    stdout: Any | None = None
    stderr: Any | None = None
    outcome: dict[str, Any] = {}
    exec_attempt_count = 0
    stdin_write_attempt_count = 0
    try:
        if (
            type(secret) is not bytearray
            or not 0 < len(secret) <= MAX_SECRET_BYTES
            or any(byte in secret for byte in (0x00, 0x0A, 0x0D))
        ):
            raise DiagnosticError("sudo secret buffer is absent or unsafe")
        secret_length = len(secret)
        command = _reviewed_command()
        try:
            exec_attempt_count = 1
            returned = hpc.exec_command(command, timeout=COMMAND_TIMEOUT_SECONDS)
            if not isinstance(returned, tuple) or len(returned) != 3:
                outcome = {
                    "result_kind": "output_contract_error",
                    "classification": "exec_channel_contract_invalid",
                    "returncode": None,
                    "stdout": None,
                    "stderr": None,
                }
                return outcome
            stdin, stdout, stderr = returned
        except BaseException:
            outcome = {
                "result_kind": "exec_command_exception",
                "classification": "hpc_exec_command_exception",
                "returncode": None,
                "stdout": None,
                "stderr": None,
            }
            return outcome

        input_failure: str | None = None
        try:
            secret.append(0x0A)
            stdin_write_attempt_count = 1
            write_result = stdin.write(secret)
            if write_result is not None:
                input_failure = "stdin_write_contract_error"
        except BaseException:
            input_failure = "stdin_write_failure"
        if input_failure is None:
            try:
                stdin.flush()
            except BaseException:
                input_failure = "stdin_flush_failure"
        try:
            stdin.close()
        except BaseException:
            if input_failure is None:
                input_failure = "stdin_close_failure"
        stdin = None
        if input_failure is not None:
            outcome = {
                "result_kind": "channel_input_failure",
                "classification": input_failure,
                "returncode": None,
                "stdout": None,
                "stderr": None,
            }
            return outcome

        try:
            stdout_value = stdout.read(MAX_STREAM_BYTES + 1)
            stderr_value = stderr.read(MAX_STREAM_BYTES + 1)
            returncode = stdout.channel.recv_exit_status()
        except BaseException:
            outcome = {
                "result_kind": "channel_read_exception",
                "classification": "channel_read_or_exit_status_exception",
                "returncode": None,
                "stdout": None,
                "stderr": None,
            }
            return outcome
        reflected = (
            isinstance(stdout_value, bytes)
            and _contains_secret(stdout_value, secret, secret_length)
        ) or (
            isinstance(stderr_value, bytes)
            and _contains_secret(stderr_value, secret, secret_length)
        )
        if reflected:
            outcome = {
                "result_kind": "output_contract_error",
                "classification": "secret_reflection_detected",
                "returncode": returncode if type(returncode) is int else None,
                "stdout": _stream_record(b"", redact=True),
                "stderr": _stream_record(b"", redact=True),
            }
            return outcome
        if not isinstance(stdout_value, bytes) or not isinstance(stderr_value, bytes):
            outcome = {
                "result_kind": "output_contract_error",
                "classification": "stream_non_bytes",
                "returncode": returncode if type(returncode) is int else None,
                "stdout": _stream_record(stdout_value, redact=False),
                "stderr": _stream_record(stderr_value, redact=False),
            }
            return outcome
        stdout_record = _stream_record(stdout_value, redact=False)
        stderr_record = _stream_record(stderr_value, redact=False)
        if type(returncode) is not int or not -(2**31) <= returncode < 2**31:
            result_kind = "output_contract_error"
            classification = "returncode_invalid"
            returncode = None
        elif not stdout_record["valid"] or not stderr_record["valid"]:
            result_kind = "output_contract_error"
            classification = "stream_invalid"
        else:
            result_kind = "remote_result"
            classification = _classify_returncode(returncode, stderr_value)
        outcome = {
            "result_kind": result_kind,
            "classification": classification,
            "returncode": returncode,
            "stdout": stdout_record,
            "stderr": stderr_record,
        }
        return outcome
    finally:
        channel_close_failed = _close_channel_files(stdin, stdout, stderr)
        _wipe_secret(secret)
        outcome.setdefault("exec_command_attempt_count", exec_attempt_count)
        outcome.setdefault("stdin_write_attempt_count", stdin_write_attempt_count)
        if channel_close_failed:
            prior = dict(outcome) if outcome else None
            outcome.clear()
            outcome.update(
                {
                    "result_kind": "channel_close_failure",
                    "classification": "channel_file_close_failure",
                    "returncode": None,
                    "stdout": None,
                    "stderr": None,
                    "prior_result": prior,
                    "exec_command_attempt_count": exec_attempt_count,
                    "stdin_write_attempt_count": stdin_write_attempt_count,
                }
            )


def diagnose_session(
    session: Any, collector: types.ModuleType, secret: bytearray
) -> dict[str, Any]:
    gateway = getattr(session, "gateway", None)
    hpc = getattr(session, "hpc", None)
    if gateway is None:
        _wipe_secret(secret)
        raise DiagnosticError("reviewed outer transport is unavailable")
    if hpc is None or not callable(getattr(hpc, "exec_command", None)):
        _wipe_secret(secret)
        raise DiagnosticError("reviewed HPC channel is unavailable")
    try:
        outer = collector._observe_outer_host_keys(session)
    except BaseException:
        _wipe_secret(secret)
        raise DiagnosticError("outer transport identity observation failed") from None
    if outer != OUTER_HOST_KEY_SHA256:
        _wipe_secret(secret)
        raise DiagnosticError("outer transport identity differs")
    if getattr(session, "gateway", None) is not gateway:
        _wipe_secret(secret)
        raise DiagnosticError("reviewed outer transport is unavailable")
    if getattr(session, "hpc", None) is not hpc:
        _wipe_secret(secret)
        raise DiagnosticError("reviewed HPC channel is unavailable")
    outcome = execute_single_sudo_stat(hpc, secret)
    outcome["outer_observed_raw_key_sha256"] = dict(outer)
    return outcome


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
        "exec_command_attempt_count": 0,
        "stdin_write_attempt_count": 0,
        "connection_attempted": False,
        "connection_opened": False,
        "outer_transport_verified": False,
        "secret_environment_removed": False,
        "secret_buffer_wipe_attempted": False,
        "transport_closed": False,
        "retry_performed": False,
        "candidate_collected": False,
        "reviewed_inventory_written": False,
        "human_review_approved": False,
        "follow_up_collection_authorized": False,
        "remote_write_command_issued": False,
        "internal_node_connection_attempted": False,
        "scientific_use": False,
        "stream_identity_scope": "exact_paramiko_channel_bytes",
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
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

    payload = _base_payload(diagnostic_sha256=None)
    transport: types.ModuleType | None = None
    session: Any | None = None
    secret: bytearray | None = None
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
        secret = _read_hpc_secret()
        payload["connection_attempted"] = True
        try:
            session = session_type()
            entered = session.__enter__()
            if entered is not session:
                raise DiagnosticError("reviewed transport context differs")
            payload["connection_opened"] = True
            _purge_secret_environment()
            payload["secret_environment_removed"] = True
            outcome = diagnose_session(session, collector, secret)
            secret = None
            payload["secret_buffer_wipe_attempted"] = True
            payload["outer_transport_verified"] = True
            payload["exec_command_attempt_count"] = outcome["exec_command_attempt_count"]
            payload["stdin_write_attempt_count"] = outcome["stdin_write_attempt_count"]
        except DiagnosticError as exc:
            blocked_reason = _safe_diagnostic_reason(exc, "diagnostic session safety check failed")
        except BaseException:
            blocked_reason = "pinned outer transport or diagnostic execution failed"
    except DiagnosticError as exc:
        blocked_reason = _safe_diagnostic_reason(exc, "local diagnostic safety check failed")
    finally:
        _wipe_secret(secret)
        if secret is not None:
            payload["secret_buffer_wipe_attempted"] = True
        try:
            _purge_secret_environment()
            payload["secret_environment_removed"] = True
        except DiagnosticError:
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
