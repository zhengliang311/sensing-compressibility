from __future__ import annotations

import ast
import base64
import copy
import hashlib
import json
import os
import shlex
import sys
import threading
import time
import types
from pathlib import Path
from typing import Any

import pytest

REVISION = Path(__file__).resolve().parents[1] / "scripts/revision"
if str(REVISION) not in sys.path:
    sys.path.insert(0, str(REVISION))

import collect_hpc_internal_hostkey_candidates_v2 as collector_v2  # noqa: E402
import diagnose_hpc_internal_hostkey_one_round_v1 as diagnostic  # noqa: E402


def helper_namespace() -> dict[str, Any]:
    tree = ast.parse(diagnostic.ROOT_HELPER_SOURCE)
    assert isinstance(tree.body[-1], ast.Try)
    tree.body.pop()
    namespace: dict[str, Any] = {"__helper_sha256__": diagnostic.ROOT_HELPER_SOURCE_SHA256}
    exec(compile(tree, "<one-round-helper-test>", "exec"), namespace)
    return namespace


def stream_record(raw: bytes) -> dict[str, Any]:
    included = len(raw) <= diagnostic.MAX_INLINE_STREAM_BYTES
    return {
        "bytes": len(raw),
        "content_b64": base64.b64encode(raw).decode() if included else None,
        "content_included": included,
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def helper_failure(
    *,
    index: int = 4,
    failure_kind: str = "operation_nonzero",
    failure_phase: str = "wait",
    returncode: int | None = 255,
    stdout: bytes = b"",
    stderr: bytes = b"ssh failed\n",
    child_started: bool = True,
    child_exit_confirmed: bool = True,
    cleanup_attempted: bool = False,
    cleanup_confirmed: bool = False,
    secondary_status: list[str] | None = None,
) -> dict[str, Any]:
    stage, node, operation = diagnostic.OPERATION_DESCRIPTORS[index]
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
        "schema": diagnostic.HELPER_SCHEMA,
        "scientific_use": False,
        "secondary_status": [] if secondary_status is None else secondary_status,
        "semantic_validation_performed": False,
        "stage": stage,
        "status": "operation_failed",
        "stderr": stream_record(stderr),
        "stdout": stream_record(stdout),
    }


def helper_success() -> dict[str, Any]:
    return {
        "candidate_collected": False,
        "child_exit_confirmed": True,
        "child_started": True,
        "command_sequence_completed": True,
        "completed_operation_count": diagnostic.EXPECTED_OPERATION_COUNT,
        "formal_hostkey_evidence": False,
        "read_only": True,
        "schema": diagnostic.HELPER_SCHEMA,
        "scientific_use": False,
        "semantic_validation_performed": False,
        "status": "command_sequence_completed",
    }


def canonical_line(value: object) -> bytes:
    return diagnostic._canonical_bytes(value) + b"\n"


def secret_buffers(
    hpc: bytes = b"one-use-hpc-secret",
    gpu2: bytes = b"one-use-gpu-secret",
) -> dict[str, bytearray]:
    return {
        "HPC_PASSWORD": bytearray(hpc),
        "GPU2_PASSWORD": bytearray(gpu2),
    }


class FakeChannel:
    def __init__(
        self,
        returncode: object = 0,
        error: BaseException | None = None,
        *,
        close_error: BaseException | None = None,
        event_sink: list[str] | None = None,
    ) -> None:
        self.returncode = returncode
        self.error = error
        self.calls = 0
        self.close_calls = 0
        self.closed = False
        self.close_error = close_error
        self.event_sink = event_sink

    def recv_exit_status(self) -> object:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.returncode

    def close(self) -> None:
        self.close_calls += 1
        if self.close_error is not None:
            if self.event_sink is not None:
                self.event_sink.append("channel.close_failed")
            raise self.close_error
        self.closed = True
        if self.event_sink is not None:
            self.event_sink.append("channel.closed")


class FakeStream:
    def __init__(
        self,
        raw: object,
        channel: FakeChannel,
        *,
        read_error: BaseException | None = None,
        close_error: BaseException | None = None,
    ) -> None:
        self.raw = raw
        self.channel = channel
        self.read_error = read_error
        self.close_error = close_error
        self.read_sizes: list[int] = []
        self.close_calls = 0
        self.closed = False

    def read(self, size: int) -> object:
        self.read_sizes.append(size)
        if self.read_error is not None:
            raise self.read_error
        return self.raw

    def close(self) -> None:
        self.close_calls += 1
        if self.close_error is not None:
            raise self.close_error
        self.closed = True


class FakeStdin:
    def __init__(
        self,
        channel: FakeChannel,
        *,
        write_error: BaseException | None = None,
        flush_error: BaseException | None = None,
        close_error: BaseException | None = None,
        write_result: object = None,
    ) -> None:
        self.channel = channel
        self.write_error = write_error
        self.flush_error = flush_error
        self.close_error = close_error
        self.write_result = write_result
        self.writes: list[bytes] = []
        self.flush_calls = 0
        self.close_calls = 0
        self.closed = False

    def write(self, value: object) -> object:
        self.writes.append(bytes(value))
        if self.write_error is not None:
            raise self.write_error
        return self.write_result

    def flush(self) -> None:
        self.flush_calls += 1
        if self.flush_error is not None:
            raise self.flush_error

    def close(self) -> None:
        self.close_calls += 1
        if self.close_error is not None:
            raise self.close_error
        self.closed = True


class FakeHPC:
    def __init__(
        self,
        returned: object,
        *,
        exec_error: BaseException | None = None,
        close_error: BaseException | None = None,
        event_sink: list[str] | None = None,
        label: str = "hpc",
    ) -> None:
        self.returned = returned
        self.exec_error = exec_error
        self.close_error = close_error
        self.exec_calls: list[tuple[str, int]] = []
        self.close_calls = 0
        self.closed = False
        self.event_sink = event_sink
        self.label = label

    def exec_command(self, command: str, timeout: int) -> object:
        self.exec_calls.append((command, timeout))
        if self.exec_error is not None:
            raise self.exec_error
        return self.returned

    def close(self) -> None:
        self.close_calls += 1
        if self.close_error is not None:
            if self.event_sink is not None:
                self.event_sink.append(self.label + ".close_failed")
            raise self.close_error
        self.closed = True
        if self.event_sink is not None:
            self.event_sink.append(self.label + ".closed")

    def get_transport(self) -> object | None:
        return None if self.closed else FakeActiveTransport()


class FakeGateway:
    def __init__(
        self,
        close_error: BaseException | None = None,
        event_sink: list[str] | None = None,
        label: str = "gateway",
    ) -> None:
        self.close_error = close_error
        self.close_calls = 0
        self.closed = False
        self.event_sink = event_sink
        self.label = label

    def close(self) -> None:
        self.close_calls += 1
        if self.close_error is not None:
            if self.event_sink is not None:
                self.event_sink.append(self.label + ".close_failed")
            raise self.close_error
        self.closed = True
        if self.event_sink is not None:
            self.event_sink.append(self.label + ".closed")

    def get_transport(self) -> object | None:
        return None if self.closed else FakeActiveTransport()


class FakeActiveTransport:
    @staticmethod
    def is_active() -> bool:
        return True


def execution_fixture(
    stdout_raw: object,
    stderr_raw: object = b"",
    *,
    returncode: object = 0,
    stdin: FakeStdin | None = None,
    stdout_close_error: BaseException | None = None,
) -> tuple[FakeHPC, FakeStdin, FakeStream, FakeStream]:
    channel = FakeChannel(returncode)
    stdin = FakeStdin(channel) if stdin is None else stdin
    stdin.channel = channel
    stdout = FakeStream(
        stdout_raw,
        channel,
        close_error=stdout_close_error,
    )
    stderr = FakeStream(stderr_raw, channel)
    return FakeHPC((stdin, stdout, stderr)), stdin, stdout, stderr


def test_default_is_local_only_without_runtime_or_secret_read(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        diagnostic,
        "_load_reviewed_runtime",
        lambda: (_ for _ in ()).throw(AssertionError("runtime loaded")),
    )
    monkeypatch.setattr(
        diagnostic,
        "_read_secret_buffers",
        lambda: (_ for _ in ()).throw(AssertionError("secret read")),
    )
    assert diagnostic.run([]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["event"].endswith("_local_plan")
    assert payload["connection_attempted"] is False
    assert payload["exec_command_attempt_count"] == 0
    assert payload["candidate_collected"] is False
    assert payload["formal_hostkey_evidence"] is False


def test_abbreviated_flag_is_rejected_without_loading_runtime(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    loaded: list[bool] = []
    monkeypatch.setattr(diagnostic, "_load_reviewed_runtime", lambda: loaded.append(True))
    assert diagnostic.run(["--diag"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert loaded == []
    assert payload["reason"] == "command-line arguments differ"


def test_embedded_hashes_argv_and_command_are_fixed() -> None:
    diagnostic._verify_embedded_contract()
    assert hashlib.sha256(diagnostic.ROOT_HELPER_SOURCE_BYTES).hexdigest() == (
        diagnostic.ROOT_HELPER_SOURCE_SHA256
    )
    assert hashlib.sha256(diagnostic.VERIFIER_SOURCE.encode()).hexdigest() == (
        diagnostic.VERIFIER_SOURCE_SHA256
    )
    assert hashlib.sha256(diagnostic.EXPECTED_COMMAND.encode()).hexdigest() == (
        diagnostic.EXPECTED_COMMAND_SHA256
    )
    assert tuple(shlex.split(diagnostic.EXPECTED_COMMAND)) == diagnostic.EXPECTED_COMMAND_ARGV
    assert len(diagnostic.EXPECTED_COMMAND_ARGV) == 17
    assert diagnostic.EXPECTED_COMMAND_ARGV[:4] == ("/usr/bin/sudo", "-S", "-p", "")
    assert diagnostic.SECRET_ENV not in diagnostic.EXPECTED_COMMAND
    assert "GPU2_PASSWORD" not in diagnostic.EXPECTED_COMMAND


def test_reviewed_runtime_delegates_controller_verification_to_collector_v2(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = f"""
import types
from pathlib import Path
V1_COLLECTOR_SHA256 = {diagnostic.V1_COLLECTOR_SHA256!r}
CONTROLLER_PYTHON = Path({str(diagnostic.CONTROLLER_PYTHON)!r})
CONTROLLER_PYTHON_BYTES = {diagnostic.CONTROLLER_PYTHON_BYTES!r}
CONTROLLER_PYTHON_SHA256 = {diagnostic.CONTROLLER_PYTHON_SHA256!r}
TRANSPORT_CLOSURE_SHA256 = {diagnostic.TRANSPORT_CLOSURE_SHA256!r}
OUTER_HOST_KEY_TYPE = {diagnostic.OUTER_HOST_KEY_TYPE!r}
OUTER_HOST_KEY_SHA256 = {diagnostic.OUTER_HOST_KEY_SHA256!r}
class Session: pass
transport = types.ModuleType('delegated_transport')
transport._close_session_best_effort = lambda session, failure: None
def _load_collection_runtime():
    return types.ModuleType('delegated_v1'), transport, Session
""".encode()
    monkeypatch.setattr(diagnostic, "_stable_file", lambda *_args: source)
    module, v1, transport, session_type = diagnostic._load_reviewed_runtime()
    assert module.__name__ == "_one_round_diagnostic_reviewed_collector_v2"
    assert v1.__name__ == "delegated_v1"
    assert transport.__name__ == "delegated_transport"
    assert session_type.__name__ == "Session"


def test_helper_plan_is_one_original_round_in_exact_execution_order() -> None:
    namespace = helper_namespace()
    plan = namespace["PLAN"]
    expected: list[tuple[str, str | None, str, tuple[str, ...]]] = [
        ("known_hosts", None, "stat_before", namespace["STAT"]),
        ("known_hosts", None, "sha256", namespace["SHA"]),
        ("known_hosts", None, "cat", namespace["CAT"]),
    ]
    for node in diagnostic.NODES:
        hostname, keygen, keyscan, system_key = namespace["_node_commands"](node)
        expected.extend(
            [
                ("node", node, "hostname", hostname),
                ("node", node, "ssh_keygen", keygen),
                ("node", node, "ssh_keyscan", keyscan),
                ("node", node, "system_public_key", system_key),
            ]
        )
    expected.append(("known_hosts", None, "stat_after", namespace["STAT"]))
    observed = [(item[1], item[2], item[3], item[4]) for item in plan]
    assert observed == expected
    assert [item[0] for item in plan] == list(range(1, 33))
    assert len(plan) == diagnostic.EXPECTED_OPERATION_COUNT
    assert len(namespace["ALLOWED"]) == 31


def test_helper_commands_match_collector_v2_first_round_commands() -> None:
    namespace = helper_namespace()
    original_source = ast.parse(collector_v2.ROOT_HELPER_SOURCE)
    assert isinstance(original_source.body[-1], ast.Try)
    original_source.body.pop()
    original: dict[str, Any] = {"__helper_sha256__": collector_v2.ROOT_HELPER_SOURCE_SHA256}
    exec(compile(original_source, "<collector-v2-helper-test>", "exec"), original)
    expected = [original["STAT"], original["SHA"], original["CAT"]]
    for node in diagnostic.NODES:
        keygen, keyscan, hostname, system_key = original["_node_commands"](node)
        expected.extend([hostname, keygen, keyscan, system_key])
    expected.append(original["STAT"])
    assert [item[4] for item in namespace["PLAN"]] == expected


def test_helper_source_has_fixed_shell_false_allowlist_and_only_own_child_kill() -> None:
    source = diagnostic.ROOT_HELPER_SOURCE
    tree = ast.parse(source)
    assert "shell=False" in source
    assert "subprocess.Popen" in source
    assert "process.kill()" in source
    assert "os.kill" not in source
    assert "killpg" not in source
    assert "/usr/bin/rm" not in source
    assert "/usr/bin/mv" not in source
    assert "/usr/bin/cp" not in source
    assert "/usr/bin/tee" not in source
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    assert not any(isinstance(call.func, ast.Name) and call.func.id == "open" for call in calls)


def test_helper_cleanup_only_targets_its_direct_popen_child() -> None:
    namespace = helper_namespace()

    class Child:
        def __init__(self, *, already_done: bool = False, kill_fails: bool = False) -> None:
            self.done = already_done
            self.kill_fails = kill_fails
            self.kill_calls = 0
            self.wait_calls = 0

        def poll(self) -> int | None:
            return 0 if self.done else None

        def kill(self) -> None:
            self.kill_calls += 1
            if self.kill_fails:
                raise OSError("injected")
            self.done = True

        def wait(self, timeout: int) -> int:
            assert timeout == 1
            self.wait_calls += 1
            self.done = True
            return 0

    active = Child()
    assert namespace["_cleanup"](active) == (True, True, True)
    assert active.kill_calls == 1
    assert active.wait_calls == 1
    completed = Child(already_done=True)
    assert namespace["_cleanup"](completed) == (False, False, True)
    assert completed.kill_calls == 0
    failed = Child(kill_fails=True)
    assert namespace["_cleanup"](failed) == (True, False, False)
    assert failed.kill_calls == 1


def test_helper_main_stops_at_first_failure_and_emits_only_failure() -> None:
    namespace = helper_namespace()
    seen: list[int] = []
    emitted: list[dict[str, Any]] = []

    def run(item: tuple[Any, ...]) -> dict[str, Any] | None:
        seen.append(item[0])
        if item[0] == 5:
            return namespace["_failure"](
                item,
                "operation_nonzero",
                "wait",
                255,
                b"",
                b"denied\n",
                False,
                False,
                True,
                True,
                [],
            )
        return None

    namespace["_run"] = run
    namespace["_emit"] = emitted.append
    namespace["main"]()
    assert seen == [1, 2, 3, 4, 5]
    assert len(emitted) == 1
    result = emitted[0]
    assert result["status"] == "operation_failed"
    assert result["operation_index"] == 5
    assert result["completed_operation_count"] == 4
    assert result["candidate_collected"] is False
    assert result["formal_hostkey_evidence"] is False
    assert "command" not in result
    assert "argv" not in result


def test_helper_success_has_no_round_or_candidate_evidence() -> None:
    namespace = helper_namespace()
    seen: list[int] = []
    emitted: list[dict[str, Any]] = []
    namespace["_run"] = lambda item: seen.append(item[0])
    namespace["_emit"] = emitted.append
    namespace["main"]()
    assert seen == list(range(1, 33))
    assert emitted == [helper_success()]
    assert "rounds" not in emitted[0]
    assert "known_hosts" not in emitted[0]
    assert "candidate_payload_sha256" not in emitted[0]


def test_interpret_preserves_outer_rc_stderr_and_exact_canonical_failure() -> None:
    helper = helper_failure(index=4)
    outer_stderr = b"sudo: warning\n"
    result = diagnostic.interpret_helper_result(canonical_line(helper), outer_stderr, 93)
    assert result["result_kind"] == "unknown_active"
    assert result["classification"] == "outer_returncode_conflicts_with_helper_diagnostic"
    assert result["outer_helper_returncode"] == 93
    assert result["helper_diagnostic"] == helper
    assert result["outer_stderr"] == stream_record(outer_stderr)
    assert result["outer_stdout"]["bytes"] == len(canonical_line(helper))


def test_command_sequence_classifications_distinguish_outer_stderr_and_rc() -> None:
    raw = canonical_line(helper_success())
    clean = diagnostic.interpret_helper_result(raw, b"", 0)
    warning = diagnostic.interpret_helper_result(raw, b"warning\n", 0)
    conflict = diagnostic.interpret_helper_result(raw, b"", 93)
    assert clean["classification"] == "command_sequence_completed_without_semantic_validation"
    assert clean["result_kind"] == "diagnostic_result"
    assert warning["classification"] == "command_sequence_completed_with_outer_stderr"
    assert warning["result_kind"] == "diagnostic_result"
    assert conflict["classification"] == "outer_returncode_conflicts_with_helper_diagnostic"
    assert conflict["result_kind"] == "unknown_active"


def test_invalid_helper_stdout_still_preserves_outer_rc_and_bounded_stderr() -> None:
    stderr = b"x" * (diagnostic.MAX_INLINE_STREAM_BYTES + 1)
    result = diagnostic.interpret_helper_result(b"not-json\n", stderr, 127)
    assert result["result_kind"] == "unknown_active"
    assert result["classification"] == "helper_stdout_not_canonical_diagnostic"
    assert result["outer_helper_returncode"] == 127
    assert result["outer_stderr"]["bytes"] == len(stderr)
    assert result["outer_stderr"]["content_included"] is False
    assert result["outer_stderr"]["content_b64"] is None


@pytest.mark.parametrize(
    "mutation",
    [
        "extra_command",
        "bool_index",
        "wrong_descriptor",
        "bad_stream_hash",
        "wrong_completed",
        "impossible_cleanup",
    ],
)
def test_canonical_failure_schema_rejects_forgery(mutation: str) -> None:
    helper = helper_failure(index=4)
    if mutation == "extra_command":
        helper["command"] = "/usr/bin/id"
    elif mutation == "bool_index":
        helper["operation_index"] = True
    elif mutation == "wrong_descriptor":
        helper["node"] = "node007"
    elif mutation == "bad_stream_hash":
        helper["stderr"]["sha256"] = "0" * 64
    elif mutation == "wrong_completed":
        helper["completed_operation_count"] = 1
    else:
        helper["own_child_cleanup_confirmed"] = True
        helper["own_child_cleanup_attempted"] = False
    with pytest.raises(diagnostic.DiagnosticError):
        diagnostic._parse_helper_diagnostic(canonical_line(helper))


def test_single_exec_single_write_bounded_reads_preserves_rc_and_wipes() -> None:
    raw = canonical_line(helper_failure())
    hpc, stdin, stdout, stderr = execution_fixture(raw, b"sudo warning\n", returncode=0)
    secrets = secret_buffers(hpc=b"one-use-secret")
    secret_references = list(secrets.values())
    attempts = {"exec_command_attempt_count": 0, "stdin_write_attempt_count": 0}
    observed = diagnostic.execute_single_helper(hpc, secrets, attempts=attempts)
    assert observed == (raw, b"sudo warning\n", 0, True)
    assert hpc.exec_calls == [(diagnostic.EXPECTED_COMMAND, diagnostic.COMMAND_TIMEOUT_SECONDS)]
    assert stdin.writes == [b"one-use-secret\n"]
    assert stdin.flush_calls == 1
    assert stdin.close_calls >= 1
    assert stdout.read_sizes == [diagnostic.MAX_HELPER_STDOUT_BYTES + 1]
    assert stderr.read_sizes == [diagnostic.MAX_HELPER_STDERR_BYTES + 1]
    assert stdout.close_calls == 1
    assert stderr.close_calls == 1
    assert attempts == {"exec_command_attempt_count": 1, "stdin_write_attempt_count": 1}
    assert secrets == {}
    assert all(secret == bytearray() for secret in secret_references)


@pytest.mark.parametrize("stream_name", ["stdout", "stderr"])
@pytest.mark.parametrize("encoding", ["raw", "base64", "sha256"])
def test_secret_reflection_is_rejected_before_diagnostic_output(
    encoding: str,
    stream_name: str,
) -> None:
    secret_bytes = b"never-output-this-secret"
    reflected = {
        "raw": secret_bytes,
        "base64": base64.b64encode(secret_bytes),
        "sha256": hashlib.sha256(secret_bytes).hexdigest().encode(),
    }[encoding]
    reflected_stream = reflected + b"\n"
    hpc, stdin, stdout, stderr = execution_fixture(
        reflected_stream if stream_name == "stdout" else canonical_line(helper_success()),
        reflected_stream if stream_name == "stderr" else b"",
    )
    secrets = secret_buffers(hpc=secret_bytes)
    secret_references = list(secrets.values())
    with pytest.raises(diagnostic.ExecutionFailureError) as observed:
        diagnostic.execute_single_helper(hpc, secrets)
    assert observed.value.primary in {
        "credential_material_detected",
        "credential_scan_incomplete",
    }
    assert len(hpc.exec_calls) == 1
    assert len(stdin.writes) == 1
    assert stdout.close_calls == 1
    assert stderr.close_calls == 1
    assert secrets == {}
    assert all(secret == bytearray() for secret in secret_references)


@pytest.mark.parametrize(
    ("operation", "completed"),
    [("initialization", 0), ("finalize", diagnostic.EXPECTED_OPERATION_COUNT)],
)
def test_helper_internal_error_is_exactly_scoped(
    operation: str,
    completed: int,
) -> None:
    value = {
        "candidate_collected": False,
        "child_exit_confirmed": False,
        "child_started": False,
        "command_sequence_completed": False,
        "completed_operation_count": completed,
        "failure_kind": "helper_internal_error",
        "failure_phase": "helper",
        "formal_hostkey_evidence": False,
        "node": None,
        "operation": operation,
        "operation_index": 0,
        "own_child_cleanup_attempted": False,
        "own_child_cleanup_confirmed": False,
        "read_only": True,
        "returncode": None,
        "schema": diagnostic.HELPER_SCHEMA,
        "scientific_use": False,
        "secondary_status": [],
        "semantic_validation_performed": False,
        "stage": "helper",
        "status": "operation_failed",
        "stderr": stream_record(b""),
        "stdout": stream_record(b""),
    }
    assert diagnostic._parse_helper_diagnostic(canonical_line(value)) == value
    value["completed_operation_count"] = 1 if completed == 0 else completed - 1
    with pytest.raises(diagnostic.DiagnosticError, match="completed operation count"):
        diagnostic._parse_helper_diagnostic(canonical_line(value))


@pytest.mark.parametrize("site", ["exec", "write", "flush", "stdin_close", "stdout_close"])
def test_exec_input_and_close_failures_never_retry_and_hide_exception(site: str) -> None:
    secret_text = "exception-message-secret"
    error = RuntimeError("leaks " + secret_text)
    channel = FakeChannel(0)
    stdin = FakeStdin(
        channel,
        write_error=error if site == "write" else None,
        flush_error=error if site == "flush" else None,
        close_error=error if site == "stdin_close" else None,
    )
    hpc, _stdin, stdout, stderr = execution_fixture(
        canonical_line(helper_success()),
        stdin=stdin,
        stdout_close_error=error if site == "stdout_close" else None,
    )
    if site == "exec":
        hpc.exec_error = error
    secrets = secret_buffers(hpc=secret_text.encode())
    secret_references = list(secrets.values())
    with pytest.raises(diagnostic.ExecutionFailureError) as observed:
        diagnostic.execute_single_helper(hpc, secrets)
    assert len(hpc.exec_calls) == 1
    assert len(stdin.writes) == (0 if site == "exec" else 1)
    assert secrets == {}
    assert all(secret == bytearray() for secret in secret_references)
    assert secret_text not in str(observed.value)
    assert "leaks" not in str(observed.value)
    assert stdout.close_calls <= 1
    assert stderr.close_calls <= 1


@pytest.mark.parametrize(
    "unsafe_bytes",
    [
        bytearray(),
        bytearray(b"bad\nsecret"),
        bytearray(b"bad\rsecret"),
        bytearray(b"bad\x00secret"),
    ],
    ids=["empty", "newline", "carriage-return", "nul"],
)
def test_unsafe_secret_buffer_is_rejected_before_exec_and_wiped(
    unsafe_bytes: bytearray,
) -> None:
    hpc, _stdin, _stdout, _stderr = execution_fixture(canonical_line(helper_success()))
    secrets = secret_buffers()
    secrets["HPC_PASSWORD"] = unsafe_bytes
    references = list(secrets.values())
    with pytest.raises(diagnostic.DiagnosticError, match="buffer is absent or unsafe"):
        diagnostic.execute_single_helper(hpc, secrets)
    assert hpc.exec_calls == []
    assert secrets == {}
    assert all(secret == bytearray() for secret in references)


class FakeSession:
    instance: FakeSession | None = None
    events: list[str] | None = None
    stdout_raw: bytes | None = None
    stderr_raw: bytes = b""
    returncode: object = 0
    channel_close_error: BaseException | None = None

    def __init__(self) -> None:
        channel = FakeChannel(
            self.returncode,
            close_error=self.channel_close_error,
            event_sink=self.events,
        )
        self.stdin = FakeStdin(channel)
        self.stdout = FakeStream(
            self.stdout_raw if self.stdout_raw is not None else canonical_line(helper_failure()),
            channel,
        )
        self.stderr = FakeStream(self.stderr_raw, channel)
        self.hpc = FakeHPC(
            (self.stdin, self.stdout, self.stderr),
            event_sink=self.events,
        )
        self.gateway = FakeGateway(event_sink=self.events)
        self.initial_hpc = self.hpc
        self.initial_gateway = self.gateway
        FakeSession.instance = self

    def __enter__(self) -> FakeSession:
        return self

    def node(self, *_args: object, **_kwargs: object) -> object:
        raise AssertionError("one-round diagnostic cannot call node")


def install_fake_runtime(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    events: list[str] = []
    FakeSession.events = events
    FakeSession.stdout_raw = None
    FakeSession.stderr_raw = b""
    FakeSession.returncode = 0
    FakeSession.channel_close_error = None
    collector = types.ModuleType("fake_collector_v2")
    v1 = types.ModuleType("fake_collector_v1")

    def observe(_v1: object, session: FakeSession) -> dict[str, str]:
        assert "HPC_PASSWORD" not in os.environ or session.hpc.exec_calls == []
        return dict(diagnostic.OUTER_HOST_KEY_SHA256)

    collector._observe_outer = observe
    transport = types.ModuleType("fake_transport")

    def close_best_effort(session: FakeSession, _failure: object) -> None:
        first: BaseException | None = None
        for name in ("hpc", "gateway"):
            try:
                getattr(session, name).close()
                events.append(name + ".closed")
            except BaseException as exc:
                events.append(name + ".close_failed")
                if first is None:
                    first = exc
        if first is not None:
            raise first

    def release() -> None:
        events.append("seal.release")

    transport._close_session_best_effort = close_best_effort
    transport._release_active_transport_seal = release
    monkeypatch.setattr(diagnostic, "_stable_file", lambda *_args: b"")
    monkeypatch.setattr(diagnostic, "_verify_embedded_contract", lambda: None)
    monkeypatch.setattr(
        diagnostic,
        "_load_reviewed_runtime",
        lambda: (collector, v1, transport, FakeSession),
    )
    return events


def test_run_lifecycle_removes_secrets_closes_and_emits_no_formal_evidence(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    secret = "run-lifecycle-secret"
    monkeypatch.setenv("HPC_PASSWORD", secret)
    monkeypatch.setenv("GPU2_PASSWORD", "gateway-secret")
    events = install_fake_runtime(monkeypatch)
    assert diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", "a" * 64]) == 0
    payload = json.loads(capsys.readouterr().out)
    session = FakeSession.instance
    assert session is not None
    assert len(session.hpc.exec_calls) == 1
    assert session.stdin.writes == [(secret + "\n").encode()]
    assert payload["outer_transport_verified"] is True
    assert payload["secret_environment_removed"] is True
    assert payload["secret_buffer_wipe_attempted"] is True
    assert payload["exec_command_attempt_count"] == 1
    assert payload["stdin_write_attempt_count"] == 1
    assert payload["transport_closed"] is True
    assert payload["candidate_collected"] is False
    assert payload["formal_hostkey_evidence"] is False
    assert payload["reviewed_inventory_written"] is False
    assert payload["retry_performed"] is False
    assert secret not in json.dumps(payload)
    assert "HPC_PASSWORD" not in os.environ
    assert "GPU2_PASSWORD" not in os.environ
    assert events == ["channel.closed", "hpc.closed", "gateway.closed", "seal.release"]


@pytest.mark.parametrize("case", ["pin_mismatch", "hpc_swap", "gateway_swap"])
def test_outer_pin_or_transport_object_change_blocks_before_exec(
    case: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("HPC_PASSWORD", "outer-binding-secret")
    monkeypatch.setenv("GPU2_PASSWORD", "gateway-secret")
    install_fake_runtime(monkeypatch)
    collector, v1, transport, session_type = diagnostic._load_reviewed_runtime()

    def observe(_v1: object, session: FakeSession) -> dict[str, str]:
        if case == "hpc_swap":
            channel = FakeChannel(0)
            session.hpc = FakeHPC(
                (
                    FakeStdin(channel),
                    FakeStream(canonical_line(helper_success()), channel),
                    FakeStream(b"", channel),
                )
            )
        elif case == "gateway_swap":
            session.gateway = FakeGateway()
        if case == "pin_mismatch":
            return {"gateway": "0" * 64, "hpc": "1" * 64}
        return dict(diagnostic.OUTER_HOST_KEY_SHA256)

    collector._observe_outer = observe
    monkeypatch.setattr(
        diagnostic,
        "_load_reviewed_runtime",
        lambda: (collector, v1, transport, session_type),
    )
    expected_exit = 2 if case == "pin_mismatch" else 3
    assert diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", "c" * 64]) == expected_exit
    payload = json.loads(capsys.readouterr().out)
    session = FakeSession.instance
    assert session is not None
    assert payload["exec_command_attempt_count"] == 0
    assert payload["candidate_collected"] is False
    assert payload["outer_client_identity_complete"] is (case == "pin_mismatch")
    assert payload["transport_seal_released"] is (case == "pin_mismatch")
    assert payload["transport_closed"] is (case == "pin_mismatch")
    assert "HPC_PASSWORD" not in os.environ
    assert "GPU2_PASSWORD" not in os.environ
    if case == "hpc_swap":
        assert session.initial_hpc.close_calls == 1
        assert session.hpc.close_calls == 1
    elif case == "gateway_swap":
        assert session.initial_gateway.close_calls == 1
        assert session.gateway.close_calls == 1


def test_missing_self_hash_stops_before_runtime_and_secret_read(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    loaded: list[bool] = []
    read: list[bool] = []
    monkeypatch.setattr(diagnostic, "_load_reviewed_runtime", lambda: loaded.append(True))
    monkeypatch.setattr(diagnostic, "_read_secret_buffers", lambda: read.append(True))
    assert diagnostic.run(["--diagnose"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert loaded == []
    assert read == []
    assert payload["connection_attempted"] is False
    assert payload["exec_command_attempt_count"] == 0


def test_hpc_close_failure_still_closes_gateway_but_retains_seal(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("HPC_PASSWORD", "close-secret")
    monkeypatch.setenv("GPU2_PASSWORD", "gateway-secret")
    events = install_fake_runtime(monkeypatch)
    original_init = FakeSession.__init__

    def init_with_failure(self: FakeSession) -> None:
        original_init(self)
        self.hpc.close_error = RuntimeError("private close detail")

    monkeypatch.setattr(FakeSession, "__init__", init_with_failure)
    assert diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", "b" * 64]) == 3
    payload = json.loads(capsys.readouterr().out)
    session = FakeSession.instance
    assert session is not None
    assert session.hpc.close_calls == 1
    assert session.gateway.close_calls == 1
    assert events == ["channel.closed", "hpc.close_failed", "gateway.closed"]
    assert payload["status"] == "UNKNOWN_ACTIVE"
    assert payload["retry_allowed"] is False
    assert payload["transport_seal_released"] is False
    assert payload["transport_closed"] is False
    assert "private close detail" not in json.dumps(payload)


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {
            "failure_kind": "timeout",
            "failure_phase": "capture",
            "returncode": None,
        },
        {
            "failure_kind": "timeout",
            "failure_phase": "wait",
            "returncode": None,
            "cleanup_attempted": True,
            "cleanup_confirmed": True,
        },
        {
            "failure_kind": "stream_too_large",
            "failure_phase": "capture",
            "returncode": None,
            "child_exit_confirmed": False,
            "cleanup_attempted": True,
            "secondary_status": ["child_exit_unconfirmed"],
        },
        {
            "failure_kind": "returncode_invalid",
            "failure_phase": "wait",
            "returncode": None,
        },
        {
            "failure_kind": "runner_exception",
            "failure_phase": "spawn",
            "returncode": None,
            "child_started": False,
            "child_exit_confirmed": False,
        },
        {
            "failure_kind": "runner_exception",
            "failure_phase": "capture",
            "returncode": None,
            "child_exit_confirmed": False,
            "cleanup_attempted": True,
            "secondary_status": ["child_exit_unconfirmed"],
        },
        {
            "failure_kind": "stream_close_failure",
            "failure_phase": "close",
            "returncode": 0,
        },
        {
            "failure_kind": "helper_internal_error",
            "failure_phase": "helper",
            "returncode": None,
            "child_exit_confirmed": False,
            "secondary_status": ["child_exit_unconfirmed"],
            "stdout": b"",
            "stderr": b"",
        },
    ],
)
def test_helper_failure_reachability_accepts_only_constructible_states(
    kwargs: dict[str, Any],
) -> None:
    value = helper_failure(**kwargs)
    assert diagnostic._parse_helper_diagnostic(canonical_line(value)) == value


@pytest.mark.parametrize(
    ("mutation", "value"),
    [
        ("returncode", True),
        ("returncode", 1.0),
        ("failure_phase", "spawn"),
        ("own_child_cleanup_attempted", True),
        ("child_exit_confirmed", False),
        ("secondary_status", ["stream_close_failure", "child_exit_unconfirmed"]),
        ("secondary_status", ["child_exit_unconfirmed", "child_exit_unconfirmed"]),
        ("secondary_status", ["unknown"]),
        ("semantic_validation_performed", True),
        ("command_sequence_completed", True),
    ],
)
def test_helper_failure_reachability_rejects_cross_product(
    mutation: str,
    value: object,
) -> None:
    record = helper_failure()
    record[mutation] = value
    with pytest.raises(diagnostic.DiagnosticError):
        diagnostic._parse_helper_diagnostic(canonical_line(record))


@pytest.mark.parametrize(
    ("attempted", "confirmed", "exited", "secondary", "accepted"),
    [
        (False, False, False, ["child_exit_unconfirmed"], False),
        (False, False, True, [], True),
        (False, True, False, ["child_exit_unconfirmed"], False),
        (False, True, True, [], False),
        (True, False, False, ["child_exit_unconfirmed"], True),
        (True, False, True, [], False),
        (True, True, False, ["child_exit_unconfirmed"], False),
        (True, True, True, [], True),
    ],
)
def test_active_failure_settle_tuple_table_is_closed(
    attempted: bool,
    confirmed: bool,
    exited: bool,
    secondary: list[str],
    accepted: bool,
) -> None:
    record = helper_failure(
        failure_kind="timeout",
        failure_phase="capture",
        returncode=None,
        cleanup_attempted=attempted,
        cleanup_confirmed=confirmed,
        child_exit_confirmed=exited,
        secondary_status=secondary,
    )
    if accepted:
        assert diagnostic._parse_helper_diagnostic(canonical_line(record)) == record
    else:
        with pytest.raises(diagnostic.DiagnosticError):
            diagnostic._parse_helper_diagnostic(canonical_line(record))


@pytest.mark.parametrize("outer_rc", [1, 93, 127, True, False])
@pytest.mark.parametrize("helper", [helper_failure(), helper_success()])
def test_nonzero_or_nonexact_outer_rc_is_always_unknown_active(
    outer_rc: object,
    helper: dict[str, Any],
) -> None:
    result = diagnostic.interpret_helper_result(canonical_line(helper), b"", outer_rc)  # type: ignore[arg-type]
    assert result["result_kind"] == "unknown_active"
    assert result["classification"] == "outer_returncode_conflicts_with_helper_diagnostic"


def test_command_sequence_completion_is_explicitly_nonsemantic() -> None:
    helper = helper_success()
    assert helper["command_sequence_completed"] is True
    assert helper["semantic_validation_performed"] is False
    result = diagnostic.interpret_helper_result(canonical_line(helper), b"", 0)
    assert result["result_kind"] == "diagnostic_result"
    assert result["classification"] == ("command_sequence_completed_without_semantic_validation")
    assert "success" not in result["classification"]


@pytest.mark.parametrize(
    ("site", "expected_primary"),
    [
        ("exec", "exec_command_ambiguous"),
        ("contract", "command_channel_contract_ambiguous"),
        ("write", "sudo_stdin_write_ambiguous"),
        ("flush", "sudo_stdin_flush_ambiguous"),
        ("stdin_close", "sudo_stdin_close_ambiguous"),
        ("read", "helper_stream_read_ambiguous"),
        ("exit", "helper_exit_status_ambiguous"),
        ("channel_close", "command_channel_close_ambiguous"),
    ],
)
def test_post_intent_ambiguity_matrix_is_unknown_and_never_retries(
    site: str,
    expected_primary: str,
) -> None:
    error = RuntimeError("untrusted exception text")
    channel = FakeChannel(
        0,
        error=error if site == "exit" else None,
        close_error=error if site == "channel_close" else None,
    )
    stdin = FakeStdin(
        channel,
        write_error=error if site == "write" else None,
        flush_error=error if site == "flush" else None,
        close_error=error if site == "stdin_close" else None,
    )
    stdout = FakeStream(
        canonical_line(helper_success()),
        channel,
        read_error=error if site == "read" else None,
    )
    stderr = FakeStream(b"", channel)
    returned: object = (stdin, stdout, stderr)
    if site == "contract":
        returned = (stdin, stdout)
    hpc = FakeHPC(returned, exec_error=error if site == "exec" else None)
    attempts = {"exec_command_attempt_count": 0, "stdin_write_attempt_count": 0}
    secrets = secret_buffers()
    references = list(secrets.values())
    with pytest.raises(diagnostic.ExecutionFailureError) as observed:
        diagnostic.execute_single_helper(hpc, secrets, attempts=attempts)
    assert observed.value.primary == expected_primary
    assert observed.value.unknown_active is True
    assert attempts["exec_command_attempt_count"] == 1
    assert attempts["stdin_write_attempt_count"] <= 1
    assert len(hpc.exec_calls) == 1
    assert secrets == {}
    assert all(value == bytearray() for value in references)
    assert "untrusted" not in str(observed.value)


def test_first_error_is_immutable_while_close_failures_upgrade_secondary() -> None:
    error = RuntimeError("private failure")
    channel = FakeChannel(0, close_error=error)
    stdin = FakeStdin(channel, write_error=error)
    stdout = FakeStream(canonical_line(helper_success()), channel, close_error=error)
    stderr = FakeStream(b"", channel, close_error=error)
    hpc = FakeHPC((stdin, stdout, stderr))
    with pytest.raises(diagnostic.ExecutionFailureError) as observed:
        diagnostic.execute_single_helper(hpc, secret_buffers())
    assert observed.value.primary == "sudo_stdin_write_ambiguous"
    assert observed.value.unknown_active is True
    assert observed.value.secondary == (
        "command_stream_close_unconfirmed",
        "command_channel_close_unconfirmed",
    )
    assert observed.value.command_channel_closed is False


def _credential_forms(secret: bytes) -> dict[str, bytes]:
    digest = hashlib.sha256(secret).digest()
    return {
        "raw": secret,
        "standard_b64_padded": base64.b64encode(secret),
        "standard_b64_unpadded": base64.b64encode(secret).rstrip(b"="),
        "urlsafe_b64_padded": base64.urlsafe_b64encode(secret),
        "urlsafe_b64_unpadded": base64.urlsafe_b64encode(secret).rstrip(b"="),
        "hex_lower": secret.hex().encode(),
        "hex_upper": secret.hex().upper().encode(),
        "sha256_raw": digest,
        "sha256_hex_lower": digest.hex().encode(),
        "sha256_hex_upper": digest.hex().upper().encode(),
    }


@pytest.mark.parametrize("secret_name", diagnostic.SECRET_ENV_NAMES)
@pytest.mark.parametrize("form_name", tuple(_credential_forms(b"x")))
def test_real_helper_envelope_recursively_blocks_every_secret_form(
    secret_name: str,
    form_name: str,
) -> None:
    target = b"\xfb\xff\xfe-sensitive-material"
    secrets = secret_buffers(hpc=b"hpc-distinct", gpu2=b"gpu-distinct")
    secrets[secret_name] = bytearray(target)
    references = list(secrets.values())
    reflected = _credential_forms(target)[form_name]
    nested = diagnostic._canonical_bytes(
        {"content_b64": base64.b64encode(b"prefix:" + reflected + b":suffix").decode()}
    )
    envelope = canonical_line(helper_failure(stdout=nested))
    hpc, _stdin, _stdout, _stderr = execution_fixture(envelope)
    with pytest.raises(diagnostic.ExecutionFailureError) as observed:
        diagnostic.execute_single_helper(hpc, secrets)
    assert observed.value.primary == "credential_material_detected"
    assert observed.value.unknown_active is False
    assert observed.value.command_channel_closed is True
    assert secrets == {}
    assert all(value == bytearray() for value in references)


@pytest.mark.parametrize("prefix_length", [0, 1, 2])
@pytest.mark.parametrize("helper_stream", ["stdout", "stderr"])
def test_composite_base64_with_alignment_shift_is_decoded_in_helper_stream(
    prefix_length: int,
    helper_stream: str,
) -> None:
    secret = b"alignment-sensitive-secret"
    inner = b"x" * prefix_length + secret + b"tail"
    level_two = diagnostic._canonical_bytes(
        {"content_b64": base64.urlsafe_b64encode(inner).decode().rstrip("=")}
    )
    level_one = diagnostic._canonical_bytes({"content_b64": base64.b64encode(level_two).decode()})
    stream_kwargs = {helper_stream: level_one}
    hpc, _stdin, _stdout, _stderr = execution_fixture(
        canonical_line(helper_failure(**stream_kwargs))
    )
    with pytest.raises(diagnostic.ExecutionFailureError) as observed:
        diagnostic.execute_single_helper(hpc, secret_buffers(hpc=secret))
    assert observed.value.primary == "credential_material_detected"


@pytest.mark.parametrize("failure", ["malformed", "depth", "nodes", "bytes"])
def test_credential_scan_incomplete_is_fixed_fail_closed(failure: str) -> None:
    if failure == "malformed":
        stdout = b'{"content_b64":"%%%"}'
    elif failure == "depth":
        nested: object = "safe"
        for _ in range(diagnostic.SCAN_MAX_DEPTH + 2):
            nested = {"content_b64": base64.b64encode(diagnostic._canonical_bytes(nested)).decode()}
        stdout = diagnostic._canonical_bytes(nested)
    elif failure == "nodes":
        stdout = diagnostic._canonical_bytes(["safe"] * (diagnostic.SCAN_MAX_NODES + 1))
    else:
        stdout = diagnostic._canonical_bytes({"safe": "x" * (diagnostic.SCAN_MAX_TOTAL_BYTES + 1)})
    secrets = secret_buffers()
    lengths = {name: len(value) for name, value in secrets.items()}
    with pytest.raises(diagnostic.DiagnosticError, match="credential scan"):
        diagnostic._scan_helper_envelope_for_secrets(stdout, b"", secrets, lengths)


def test_identical_non_ascii_secret_buffers_are_independently_wiped() -> None:
    secret = "密钥-🚦-same".encode()
    secrets = secret_buffers(hpc=secret, gpu2=secret)
    references = list(secrets.values())
    envelope = canonical_line(helper_failure(stdout=b"prefix" + secret + b"suffix"))
    hpc, _stdin, _stdout, _stderr = execution_fixture(envelope)
    with pytest.raises(diagnostic.ExecutionFailureError) as observed:
        diagnostic.execute_single_helper(hpc, secrets)
    assert observed.value.primary == "credential_material_detected"
    assert references[0] is not references[1]
    assert all(value == bytearray() for value in references)


def test_credential_hit_run_output_has_no_stream_metadata_or_secret_forms(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    hpc_secret = "run-output-sensitive-value"
    gateway_secret = "run-output-gateway-value"
    monkeypatch.setenv("HPC_PASSWORD", hpc_secret)
    monkeypatch.setenv("GPU2_PASSWORD", gateway_secret)
    install_fake_runtime(monkeypatch)
    nested = diagnostic._canonical_bytes(
        {"content_b64": base64.b64encode(b"prefix:" + hpc_secret.encode() + b":suffix").decode()}
    )
    FakeSession.stdout_raw = canonical_line(helper_failure(stdout=nested))
    assert diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", "d" * 64]) == 2
    output = capsys.readouterr().out
    payload = json.loads(output)
    assert payload["reason"] == "credential_material_detected"
    assert payload["retry_allowed"] is False
    assert "helper_diagnostic" not in payload
    assert "outer_stdout" not in payload
    assert "outer_stderr" not in payload
    for secret in (hpc_secret.encode(), gateway_secret.encode()):
        for form in _credential_forms(secret).values():
            if all(32 <= byte < 127 for byte in form):
                assert form.decode("ascii") not in output


def test_safe_credential_primary_survives_outer_close_unknown_upgrade(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    secret = "credential-primary-remains-first"
    monkeypatch.setenv("HPC_PASSWORD", secret)
    monkeypatch.setenv("GPU2_PASSWORD", "gateway-distinct")
    install_fake_runtime(monkeypatch)
    FakeSession.stdout_raw = canonical_line(helper_failure(stdout=secret.encode()))
    original_init = FakeSession.__init__

    def init_with_close_failure(self: FakeSession) -> None:
        original_init(self)
        self.hpc.close_error = RuntimeError("close text")

    monkeypatch.setattr(FakeSession, "__init__", init_with_close_failure)
    assert diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", "e" * 64]) == 3
    payload = json.loads(capsys.readouterr().out)
    assert payload["primary_classification"] == "credential_material_detected"
    assert "hpc_close_unconfirmed" in payload["secondary_status"]
    assert "helper_diagnostic" not in payload
    assert "outer_stdout" not in payload


def test_shutdown_closes_all_clients_in_layer_order_then_releases_seal() -> None:
    events: list[str] = []
    hpc_one = FakeHPC((), event_sink=events, label="hpc1")
    hpc_two = FakeHPC((), event_sink=events, label="hpc2")
    gateway_one = FakeGateway(event_sink=events, label="gateway1")
    gateway_two = FakeGateway(event_sink=events, label="gateway2")
    transport = types.SimpleNamespace(
        _release_active_transport_seal=lambda: events.append("seal.release")
    )
    result = diagnostic._shutdown_outer_transports(
        hpc_clients=[hpc_one, hpc_two],
        gateway_clients=[gateway_one, gateway_two],
        transport=transport,
        lifecycle={"command_channel_closed": True, "identity_complete": True},
    )
    assert result == {
        "command_channel_closed": True,
        "identity_complete": True,
        "hpc_closed": True,
        "gateway_closed": True,
        "seal_released": True,
    }
    assert events == [
        "hpc1.closed",
        "hpc2.closed",
        "gateway1.closed",
        "gateway2.closed",
        "seal.release",
    ]


@pytest.mark.parametrize("failed_layer", ["command", "hpc", "gateway"])
def test_shutdown_retains_seal_when_any_earlier_layer_is_unconfirmed(
    failed_layer: str,
) -> None:
    events: list[str] = []
    hpc = FakeHPC(
        (),
        close_error=RuntimeError("hpc") if failed_layer == "hpc" else None,
        event_sink=events,
    )
    gateway = FakeGateway(
        close_error=RuntimeError("gateway") if failed_layer == "gateway" else None,
        event_sink=events,
    )
    transport = types.SimpleNamespace(
        _release_active_transport_seal=lambda: events.append("seal.release")
    )
    result = diagnostic._shutdown_outer_transports(
        hpc_clients=[hpc],
        gateway_clients=[gateway],
        transport=transport,
        lifecycle={
            "command_channel_closed": failed_layer != "command",
            "identity_complete": True,
        },
    )
    assert result["seal_released"] is False
    assert "seal.release" not in events
    assert hpc.close_calls == 1
    assert gateway.close_calls == 1


def test_shutdown_deduplicates_alias_and_closes_replacement_clients() -> None:
    events: list[str] = []
    shared = FakeHPC((), event_sink=events, label="shared")
    hpc_new = FakeHPC((), event_sink=events, label="hpc-new")
    gateway_new = FakeGateway(event_sink=events, label="gateway-new")
    transport = types.SimpleNamespace(
        _release_active_transport_seal=lambda: events.append("seal.release")
    )
    result = diagnostic._shutdown_outer_transports(
        hpc_clients=[shared, hpc_new, shared],
        gateway_clients=[shared, gateway_new],
        transport=transport,
        lifecycle={"command_channel_closed": True, "identity_complete": True},
    )
    assert result["seal_released"] is True
    assert shared.close_calls == 1
    assert hpc_new.close_calls == 1
    assert gateway_new.close_calls == 1
    assert events == [
        "shared.closed",
        "hpc-new.closed",
        "gateway-new.closed",
        "seal.release",
    ]


def test_bounded_call_never_starts_after_deadline_and_freezes_late_result() -> None:
    calls: list[str] = []
    assert diagnostic._bounded_call(lambda: calls.append("expired"), time.monotonic() - 1) is False
    assert calls == []
    release = threading.Event()

    def blocked() -> None:
        calls.append("started")
        release.wait(1)
        calls.append("returned")

    deadline = time.monotonic() + 0.02
    assert diagnostic._bounded_call(blocked, deadline) is False
    assert calls == ["started"]
    release.set()
    time.sleep(0.02)
    assert calls == ["started", "returned"]


def test_worker_rechecks_deadline_after_deterministic_scheduler_delay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = {"now": 100.0}
    called: list[str] = []

    class DelayedThread:
        def __init__(self, *, target: Any, daemon: bool) -> None:
            assert daemon is True
            self.target = target
            self.alive = False

        def start(self) -> None:
            self.alive = True

        def join(self, timeout: float) -> None:
            clock["now"] += timeout + 0.001
            self.target()
            self.alive = False

        def is_alive(self) -> bool:
            return self.alive

    monkeypatch.setattr(diagnostic.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(diagnostic.threading, "Thread", DelayedThread)
    assert (
        diagnostic._bounded_call(
            lambda: called.append("called_after_deadline"),
            101.0,
        )
        is False
    )
    assert called == []


def test_worker_clock_exception_is_not_emitted_and_callback_is_not_called(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_clock = time.monotonic
    clock_calls = 0
    called: list[str] = []

    def injected_clock() -> float:
        nonlocal clock_calls
        clock_calls += 1
        if clock_calls == 2:
            raise SystemExit("worker-clock-private")
        return real_clock()

    monkeypatch.setattr(diagnostic.time, "monotonic", injected_clock)
    assert (
        diagnostic._bounded_call(
            lambda: called.append("must-not-run"),
            real_clock() + 1,
        )
        is False
    )
    assert called == []


@pytest.mark.parametrize("worker_kind", ["parallel_read", "exit_status"])
def test_remote_read_workers_recheck_deadline_after_delayed_scheduling(
    worker_kind: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = {"now": 400.0}
    calls: list[str] = []

    class DelayedThread:
        def __init__(
            self,
            *,
            target: Any,
            args: tuple[Any, ...] = (),
            daemon: bool,
        ) -> None:
            assert daemon is True
            self.target = target
            self.args = args
            self.alive = False

        def start(self) -> None:
            self.alive = True

        def join(self, timeout: float) -> None:
            clock["now"] += timeout + 0.001
            self.target(*self.args)
            self.alive = False

        def is_alive(self) -> bool:
            return self.alive

    class ReadStream:
        def __init__(self, label: str) -> None:
            self.label = label

        def read(self, _size: int) -> bytes:
            calls.append(self.label)
            return b""

    class ExitChannel:
        def recv_exit_status(self) -> int:
            calls.append("recv_exit_status")
            return 0

    monkeypatch.setattr(diagnostic.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(diagnostic.threading, "Thread", DelayedThread)
    with pytest.raises(diagnostic.DiagnosticError, match="deadline|failed"):
        if worker_kind == "parallel_read":
            diagnostic._parallel_reads(
                ReadStream("stdout"),
                ReadStream("stderr"),
                401.0,
            )
        else:
            diagnostic._exit_status(ExitChannel(), 401.0)
    assert calls == []


def test_delayed_scheduler_race_is_closed_for_command_resource_layer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = {"now": 200.0}
    events: list[str] = []

    class DelayedThread:
        def __init__(self, *, target: Any, daemon: bool) -> None:
            assert daemon is True
            self.target = target
            self.alive = False

        def start(self) -> None:
            self.alive = True

        def join(self, timeout: float) -> None:
            clock["now"] += timeout + 0.001
            self.target()
            self.alive = False

        def is_alive(self) -> bool:
            return self.alive

    class Resource:
        closed = False

        def __init__(self, label: str) -> None:
            self.label = label

        def close(self) -> None:
            events.append(self.label)
            self.closed = True

    monkeypatch.setattr(diagnostic.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(diagnostic.threading, "Thread", DelayedThread)
    stdin = Resource("stdin")
    stdout = Resource("stdout")
    stderr = Resource("stderr")
    channel = Resource("channel")
    confirmed, secondary = diagnostic._close_command_resources(
        stdin,
        stdout,
        stderr,
        channel,
        stdin_close_attempted=False,
        stdin_close_confirmed=False,
        absolute_deadline=201.0,
    )
    assert confirmed is False
    assert secondary == (
        "command_stream_close_unconfirmed",
        "command_channel_close_unconfirmed",
    )
    assert events == []


def test_delayed_scheduler_race_is_closed_for_all_outer_layers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = {"now": 300.0}
    events: list[str] = []

    class DelayedThread:
        def __init__(self, *, target: Any, daemon: bool) -> None:
            assert daemon is True
            self.target = target
            self.alive = False

        def start(self) -> None:
            self.alive = True

        def join(self, timeout: float) -> None:
            clock["now"] += timeout + 0.001
            self.target()
            self.alive = False

        def is_alive(self) -> bool:
            return self.alive

    monkeypatch.setattr(diagnostic.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(diagnostic.threading, "Thread", DelayedThread)
    hpc = FakeHPC((), event_sink=events)
    gateway = FakeGateway(event_sink=events)
    transport = types.SimpleNamespace(
        _release_active_transport_seal=lambda: events.append("seal.release")
    )
    result = diagnostic._shutdown_outer_transports(
        hpc_clients=[hpc],
        gateway_clients=[gateway],
        transport=transport,
        lifecycle={
            "command_channel_closed": True,
            "identity_complete": True,
            "shutdown_started": 300.0,
        },
    )
    assert result == {
        "command_channel_closed": True,
        "identity_complete": True,
        "hpc_closed": False,
        "gateway_closed": False,
        "seal_released": False,
    }
    assert events == []


@pytest.mark.parametrize("fault_site", ["constructor", "start", "join", "is_alive"])
def test_command_close_thread_orchestration_fault_is_unknown_and_wipes_secrets(
    fault_site: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_thread = threading.Thread
    construction_count = 0
    private = "thread-private-exception"

    class FaultThread:
        def __init__(self, *, target: Any, daemon: bool) -> None:
            assert daemon is True
            self.target = target

        def start(self) -> None:
            if fault_site == "start":
                raise SystemExit(private)
            if fault_site == "is_alive":
                self.target()

        def join(self, _timeout: float) -> None:
            if fault_site == "join":
                raise SystemExit(private)

        def is_alive(self) -> bool:
            if fault_site == "is_alive":
                raise SystemExit(private)
            return True

    def thread_factory(*args: Any, **kwargs: Any) -> Any:
        nonlocal construction_count
        construction_count += 1
        if construction_count == 2:
            if fault_site == "constructor":
                raise SystemExit(private)
            return FaultThread(*args, **kwargs)
        return real_thread(*args, **kwargs)

    monkeypatch.setattr(diagnostic.threading, "Thread", thread_factory)
    monkeypatch.setattr(
        diagnostic,
        "_parallel_reads",
        lambda _stdout, _stderr, _deadline: (canonical_line(helper_success()), b""),
    )
    monkeypatch.setattr(diagnostic, "_exit_status", lambda _channel, _deadline: 0)
    hpc, _stdin, _stdout, _stderr = execution_fixture(canonical_line(helper_success()))
    secrets = secret_buffers()
    references = list(secrets.values())
    with pytest.raises(diagnostic.ExecutionFailureError) as observed:
        diagnostic.execute_single_helper(hpc, secrets)
    assert observed.value.primary == "command_channel_close_ambiguous"
    assert observed.value.unknown_active is True
    assert secrets == {}
    assert all(value == bytearray() for value in references)
    assert private not in str(observed.value)
    assert len(hpc.exec_calls) == 1


def test_command_close_clock_failure_preserves_primary_and_wipes_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    private = "clock-private-exception"

    def broken_clock() -> float:
        raise SystemExit(private)

    hpc, _stdin, _stdout, _stderr = execution_fixture(canonical_line(helper_success()))
    secrets = secret_buffers()
    references = list(secrets.values())
    monkeypatch.setattr(diagnostic.time, "monotonic", broken_clock)
    with pytest.raises(diagnostic.ExecutionFailureError) as observed:
        diagnostic.execute_single_helper(hpc, secrets)
    assert observed.value.primary == "execution_internal_ambiguous"
    assert observed.value.unknown_active is True
    assert "command_close_orchestration_ambiguous" in observed.value.secondary
    assert all(value == bytearray() for value in references)
    assert private not in str(observed.value)


@pytest.mark.parametrize("fault_site", ["constructor", "start", "join", "is_alive"])
def test_outer_close_thread_fault_is_conservative_and_never_releases_seal(
    fault_site: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_thread = threading.Thread
    construction_count = 0
    events: list[str] = []

    class FaultThread:
        def __init__(self, *, target: Any, daemon: bool) -> None:
            assert daemon is True
            self.target = target

        def start(self) -> None:
            if fault_site == "start":
                raise KeyboardInterrupt()
            if fault_site == "is_alive":
                self.target()

        def join(self, _timeout: float) -> None:
            if fault_site == "join":
                raise KeyboardInterrupt()

        def is_alive(self) -> bool:
            if fault_site == "is_alive":
                raise KeyboardInterrupt()
            return True

    def thread_factory(*args: Any, **kwargs: Any) -> Any:
        nonlocal construction_count
        construction_count += 1
        if construction_count == 1:
            if fault_site == "constructor":
                raise KeyboardInterrupt()
            return FaultThread(*args, **kwargs)
        return real_thread(*args, **kwargs)

    monkeypatch.setattr(diagnostic.threading, "Thread", thread_factory)
    hpc = FakeHPC((), event_sink=events)
    gateway = FakeGateway(event_sink=events)
    result = diagnostic._shutdown_outer_transports(
        hpc_clients=[hpc],
        gateway_clients=[gateway],
        transport=types.SimpleNamespace(
            _release_active_transport_seal=lambda: events.append("seal.release")
        ),
        lifecycle={"command_channel_closed": True, "identity_complete": True},
    )
    assert result["hpc_closed"] is False
    assert result["seal_released"] is False
    assert "seal.release" not in events


def test_outer_close_clock_failure_is_fixed_and_performs_no_actions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []

    def broken_clock() -> float:
        raise KeyboardInterrupt()

    monkeypatch.setattr(diagnostic.time, "monotonic", broken_clock)
    result = diagnostic._shutdown_outer_transports(
        hpc_clients=[FakeHPC((), event_sink=events)],
        gateway_clients=[FakeGateway(event_sink=events)],
        transport=types.SimpleNamespace(
            _release_active_transport_seal=lambda: events.append("seal.release")
        ),
        lifecycle={"command_channel_closed": True, "identity_complete": True},
    )
    assert result == {
        "command_channel_closed": True,
        "identity_complete": True,
        "hpc_closed": False,
        "gateway_closed": False,
        "seal_released": False,
    }
    assert events == []


def test_stream_close_return_without_closed_state_is_not_confirmation() -> None:
    class NoOpClose:
        closed = False

        @staticmethod
        def close() -> None:
            return None

    assert diagnostic._close_stream(NoOpClose(), time.monotonic() + 1) is False


def test_client_close_requires_exact_inactive_transport_state() -> None:
    class AmbiguousTransport:
        @staticmethod
        def is_active() -> None:
            return None

    class AmbiguousClient:
        @staticmethod
        def close() -> None:
            return None

        @staticmethod
        def get_transport() -> AmbiguousTransport:
            return AmbiguousTransport()

    assert diagnostic._close_client(AmbiguousClient(), time.monotonic() + 1) is False


def test_expired_shutdown_deadline_invokes_no_close_or_seal() -> None:
    events: list[str] = []
    hpc = FakeHPC((), event_sink=events)
    gateway = FakeGateway(event_sink=events)
    transport = types.SimpleNamespace(
        _release_active_transport_seal=lambda: events.append("seal.release")
    )
    result = diagnostic._shutdown_outer_transports(
        hpc_clients=[hpc],
        gateway_clients=[gateway],
        transport=transport,
        lifecycle={
            "command_channel_closed": True,
            "identity_complete": True,
            "shutdown_started": time.monotonic() - diagnostic.SHUTDOWN_SEAL_SECONDS - 1,
        },
    )
    assert result == {
        "command_channel_closed": True,
        "identity_complete": True,
        "hpc_closed": False,
        "gateway_closed": False,
        "seal_released": False,
    }
    assert events == []


def test_pre_intent_pin_block_confirms_absent_channel_and_closes_outer_layers(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("HPC_PASSWORD", "unused-hpc-secret")
    monkeypatch.setenv("GPU2_PASSWORD", "unused-gateway-secret")
    install_fake_runtime(monkeypatch)
    collector, v1, transport, session_type = diagnostic._load_reviewed_runtime()
    collector._observe_outer = lambda _v1, _session: {
        "gateway": "0" * 64,
        "hpc": "1" * 64,
    }
    monkeypatch.setattr(
        diagnostic,
        "_load_reviewed_runtime",
        lambda: (collector, v1, transport, session_type),
    )
    assert diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", "f" * 64]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["exec_command_attempt_count"] == 0
    assert payload["command_channel_closed"] is True
    assert payload["hpc_closed"] is True
    assert payload["gateway_closed"] is True
    assert payload["transport_seal_released"] is True
    assert payload["transport_closed"] is True
    assert payload["retry_allowed"] is False


def test_strict_helper_parser_rejects_duplicate_noncanonical_and_old_success() -> None:
    with pytest.raises(diagnostic.DiagnosticError, match="duplicate"):
        diagnostic._parse_helper_diagnostic(b'{"a":1,"a":1}\n')
    success = helper_success()
    noncanonical = json.dumps(success, sort_keys=False).encode() + b"\n"
    with pytest.raises(diagnostic.DiagnosticError, match="canonical"):
        diagnostic._parse_helper_diagnostic(noncanonical)
    old = copy.deepcopy(success)
    old["status"] = "diagnostic_success"
    with pytest.raises(diagnostic.DiagnosticError):
        diagnostic._parse_helper_diagnostic(canonical_line(old))


def test_command_close_orchestration_exception_preserves_first_primary_and_wipes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    private = "orchestration-private-secret"
    channel = FakeChannel(0)
    stdin = FakeStdin(channel, write_error=RuntimeError(private))
    stdout = FakeStream(canonical_line(helper_success()), channel)
    stderr = FakeStream(b"", channel)
    hpc = FakeHPC((stdin, stdout, stderr))
    secrets = secret_buffers()
    references = list(secrets.values())

    def fail_close(*_args: Any, **_kwargs: Any) -> tuple[bool, tuple[str, ...]]:
        raise SystemExit(private)

    monkeypatch.setattr(diagnostic, "_close_command_resources", fail_close)
    with pytest.raises(diagnostic.ExecutionFailureError) as observed:
        diagnostic.execute_single_helper(hpc, secrets)
    assert observed.value.primary == "sudo_stdin_write_ambiguous"
    assert observed.value.unknown_active is True
    assert observed.value.secondary == ("command_close_orchestration_ambiguous",)
    assert observed.value.command_channel_closed is False
    assert all(value == bytearray() for value in references)
    assert private not in str(observed.value)


def test_run_outer_shutdown_baseexception_still_emits_fixed_unknown_json(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    hpc_secret = "run-shutdown-hpc-secret"
    gateway_secret = "run-shutdown-gateway-secret"
    private = "outer-shutdown-private-secret"
    monkeypatch.setenv("HPC_PASSWORD", hpc_secret)
    monkeypatch.setenv("GPU2_PASSWORD", gateway_secret)
    events = install_fake_runtime(monkeypatch)

    def fail_shutdown(**_kwargs: Any) -> dict[str, bool]:
        raise SystemExit(private)

    monkeypatch.setattr(diagnostic, "_shutdown_outer_transports", fail_shutdown)
    assert diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", "1" * 64]) == 3
    output = capsys.readouterr().out
    payload = json.loads(output)
    assert payload["status"] == "UNKNOWN_ACTIVE"
    assert payload["retry_allowed"] is False
    assert payload["transport_closed"] is False
    assert payload["transport_seal_released"] is False
    assert "outer_shutdown_orchestration_ambiguous" in payload["secondary_status"]
    assert private not in output
    assert hpc_secret not in output
    assert gateway_secret not in output
    assert "HPC_PASSWORD" not in os.environ
    assert "GPU2_PASSWORD" not in os.environ
    assert events == ["channel.closed"]


@pytest.mark.parametrize("failure_mode", ["unicode_encode", "arbitrary_baseexception"])
def test_partial_secret_construction_failure_wipes_every_created_buffer(
    failure_mode: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    private = "secret-read-private-exception"

    class SecretEnvironment:
        def get(self, name: str) -> str:
            if name == "GPU2_PASSWORD":
                return "gpu-buffer-created-first"
            if failure_mode == "unicode_encode":
                return "\ud800"
            raise KeyboardInterrupt(private)

    wiped: list[bytearray] = []
    original_wipe = diagnostic._wipe_secret

    def track_wipe(secret: bytearray | None) -> None:
        if secret is not None:
            wiped.append(secret)
        original_wipe(secret)

    monkeypatch.setattr(
        diagnostic,
        "os",
        types.SimpleNamespace(environ=SecretEnvironment()),
    )
    monkeypatch.setattr(diagnostic, "_wipe_secret", track_wipe)
    with pytest.raises(diagnostic.DiagnosticError) as observed:
        diagnostic._read_secret_buffers()
    assert wiped
    assert all(secret == bytearray() for secret in wiped)
    assert private not in str(observed.value)


def test_session_client_read_ambiguity_closes_known_clients_but_retains_seal(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    private = "identity-read-private-exception"
    monkeypatch.setenv("HPC_PASSWORD", "identity-hpc-secret")
    monkeypatch.setenv("GPU2_PASSWORD", "identity-gateway-secret")
    events = install_fake_runtime(monkeypatch)
    collector, v1, transport, _session_type = diagnostic._load_reviewed_runtime()

    class IdentityReadAmbiguousSession(FakeSession):
        def __init__(self) -> None:
            object.__setattr__(self, "_inject_identity_failure", False)
            object.__setattr__(self, "_hpc_read_count", 0)
            super().__init__()
            object.__setattr__(self, "_inject_identity_failure", True)

        def __getattribute__(self, name: str) -> Any:
            if name == "hpc" and object.__getattribute__(self, "_inject_identity_failure"):
                count = object.__getattribute__(self, "_hpc_read_count") + 1
                object.__setattr__(self, "_hpc_read_count", count)
                if count >= 2:
                    raise SystemExit(private)
            return super().__getattribute__(name)

    monkeypatch.setattr(
        diagnostic,
        "_load_reviewed_runtime",
        lambda: (collector, v1, transport, IdentityReadAmbiguousSession),
    )
    assert diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", "2" * 64]) == 3
    output = capsys.readouterr().out
    payload = json.loads(output)
    session = FakeSession.instance
    assert session is not None
    assert payload["status"] == "UNKNOWN_ACTIVE"
    assert payload["outer_client_identity_complete"] is False
    assert payload["transport_seal_released"] is False
    assert payload["transport_closed"] is False
    assert payload["retry_allowed"] is False
    assert session.initial_hpc.close_calls == 1
    assert session.initial_gateway.close_calls == 1
    assert events == ["hpc.closed", "gateway.closed"]
    assert private not in output
