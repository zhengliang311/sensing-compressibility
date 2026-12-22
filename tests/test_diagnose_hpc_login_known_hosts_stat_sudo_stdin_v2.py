from __future__ import annotations

import base64
import hashlib
import json
import os
import shlex
import sys
import types
from pathlib import Path
from typing import Any

import pytest

REVISION = Path(__file__).resolve().parents[1] / "scripts/revision"
if str(REVISION) not in sys.path:
    sys.path.insert(0, str(REVISION))

import diagnose_hpc_login_known_hosts_stat_sudo_stdin_v2 as diagnostic  # noqa: E402


class FakeChannel:
    def __init__(self, returncode: object = 0, error: BaseException | None = None) -> None:
        self.returncode = returncode
        self.error = error
        self.calls = 0

    def recv_exit_status(self) -> object:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.returncode


class FakeStream:
    def __init__(
        self,
        value: object,
        *,
        channel: FakeChannel | None = None,
        read_error: BaseException | None = None,
        close_error: BaseException | None = None,
        order: list[str] | None = None,
        label: str = "stream",
    ) -> None:
        self.value = value
        self.channel = FakeChannel() if channel is None else channel
        self.read_error = read_error
        self.close_error = close_error
        self.order = [] if order is None else order
        self.label = label
        self.read_calls = 0
        self.read_sizes: list[int] = []
        self.close_calls = 0

    def read(self, size: int) -> object:
        self.order.append(self.label + ".read")
        self.read_calls += 1
        self.read_sizes.append(size)
        if self.read_error is not None:
            raise self.read_error
        return self.value

    def close(self) -> None:
        self.order.append(self.label + ".close")
        self.close_calls += 1
        if self.close_error is not None:
            raise self.close_error


class FakeStdin:
    def __init__(
        self,
        *,
        write_error: BaseException | None = None,
        flush_error: BaseException | None = None,
        close_error: BaseException | None = None,
        write_result: object = None,
        order: list[str] | None = None,
    ) -> None:
        self.write_error = write_error
        self.flush_error = flush_error
        self.close_error = close_error
        self.write_result = write_result
        self.order = [] if order is None else order
        self.writes: list[bytes] = []
        self.flush_calls = 0
        self.close_calls = 0

    def write(self, value: object) -> object:
        self.order.append("stdin.write")
        self.writes.append(bytes(value))
        if self.write_error is not None:
            raise self.write_error
        return self.write_result

    def flush(self) -> None:
        self.order.append("stdin.flush")
        self.flush_calls += 1
        if self.flush_error is not None:
            raise self.flush_error

    def close(self) -> None:
        self.order.append("stdin.close")
        self.close_calls += 1
        if self.close_error is not None:
            raise self.close_error


class FakeHPC:
    def __init__(
        self,
        returned: object,
        *,
        exec_error: BaseException | None = None,
        close_error: BaseException | None = None,
        assert_env_removed: bool = False,
    ) -> None:
        self.returned = returned
        self.exec_error = exec_error
        self.close_error = close_error
        self.assert_env_removed = assert_env_removed
        self.exec_calls: list[tuple[str, int]] = []
        self.close_calls = 0

    def exec_command(self, command: str, *, timeout: int) -> object:
        if self.assert_env_removed:
            assert diagnostic.SECRET_ENV not in os.environ
            assert "GPU2_PASSWORD" not in os.environ
        self.exec_calls.append((command, timeout))
        if self.exec_error is not None:
            raise self.exec_error
        return self.returned

    def close(self) -> None:
        self.close_calls += 1
        if self.close_error is not None:
            raise self.close_error


class FakeGateway:
    def __init__(self, close_error: BaseException | None = None) -> None:
        self.close_error = close_error
        self.close_calls = 0

    def close(self) -> None:
        self.close_calls += 1
        if self.close_error is not None:
            raise self.close_error


class FakeCollector(types.ModuleType):
    def __init__(
        self,
        *,
        outer: dict[str, str] | None = None,
        observer_error: BaseException | None = None,
        observer_hook: Any | None = None,
    ) -> None:
        super().__init__("fake_sudo_stdin_collector")
        self.outer = dict(diagnostic.OUTER_HOST_KEY_SHA256) if outer is None else outer
        self.observer_error = observer_error
        self.observer_hook = observer_hook
        self.calls = 0

    def _observe_outer_host_keys(self, session: object) -> dict[str, str]:
        self.calls += 1
        if self.observer_hook is not None:
            self.observer_hook(session)
        if self.observer_error is not None:
            raise self.observer_error
        return dict(self.outer)


class FakeSession:
    def __init__(
        self,
        hpc: FakeHPC,
        *,
        gateway: FakeGateway | None = None,
        enter_result: object | None = None,
        enter_error: BaseException | None = None,
    ) -> None:
        self.hpc = hpc
        self.gateway = FakeGateway() if gateway is None else gateway
        self.enter_result = enter_result
        self.enter_error = enter_error
        self.enter_calls = 0

    def __enter__(self) -> object:
        self.enter_calls += 1
        if self.enter_error is not None:
            raise self.enter_error
        return self if self.enter_result is None else self.enter_result

    def node(self, *_args: object, **_kwargs: object) -> object:
        raise AssertionError("diagnostic must never call Session.node")

    def start_node(self, *_args: object, **_kwargs: object) -> object:
        raise AssertionError("diagnostic must never call Session.start_node")

    def wrap_node(self, *_args: object, **_kwargs: object) -> object:
        raise AssertionError("diagnostic must never call Session.wrap_node")


def channel_triplet(
    *,
    stdout: object = b"ok\n",
    stderr: object = b"",
    returncode: object = 0,
    stdin: FakeStdin | None = None,
    stdout_stream: FakeStream | None = None,
    stderr_stream: FakeStream | None = None,
) -> tuple[FakeStdin, FakeStream, FakeStream]:
    stdin = FakeStdin() if stdin is None else stdin
    channel = FakeChannel(returncode)
    stdout_stream = (
        FakeStream(stdout, channel=channel, label="stdout")
        if stdout_stream is None
        else stdout_stream
    )
    stderr_stream = FakeStream(stderr, label="stderr") if stderr_stream is None else stderr_stream
    return stdin, stdout_stream, stderr_stream


def install_fake_runtime(
    monkeypatch: pytest.MonkeyPatch,
    session_factory: Any,
    *,
    collector: FakeCollector | None = None,
    release_error: BaseException | None = None,
) -> tuple[types.ModuleType, list[str]]:
    events: list[str] = []

    def close_best_effort(session: object, _failure: object) -> None:
        first_error: BaseException | None = None
        seen: list[object] = []
        for name in ("hpc", "gateway"):
            client = getattr(session, name, None)
            if client is None or any(client is prior for prior in seen):
                continue
            seen.append(client)
            try:
                client.close()
                events.append(name + ".closed")
            except BaseException as exc:
                events.append(name + ".close_failed")
                if first_error is None:
                    first_error = exc
        if first_error is not None:
            raise first_error

    def release() -> None:
        events.append("seal.release")
        if release_error is not None:
            raise release_error

    transport = types.ModuleType("fake_sudo_stdin_transport")
    transport._close_session_best_effort = close_best_effort
    transport._release_active_transport_seal = release
    monkeypatch.setattr(diagnostic, "_stable_file", lambda *_args, **_kwargs: b"")
    monkeypatch.setattr(
        diagnostic,
        "_load_reviewed_runtime",
        lambda: (
            FakeCollector() if collector is None else collector,
            transport,
            session_factory,
        ),
    )
    return transport, events


def invoke(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    session_factory: Any,
    *,
    secret: str = "uN1que-Sudo-Secr3t!",
    gateway_secret: str = "gateway-only-secret",
    collector: FakeCollector | None = None,
    release_error: BaseException | None = None,
) -> tuple[int, dict[str, Any], list[str]]:
    monkeypatch.setenv("HPC_PASSWORD", secret)
    monkeypatch.setenv("GPU2_PASSWORD", gateway_secret)
    _, events = install_fake_runtime(
        monkeypatch,
        session_factory,
        collector=collector,
        release_error=release_error,
    )
    exit_code = diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", "a" * 64])
    captured = capsys.readouterr()
    assert captured.err == ""
    return exit_code, json.loads(captured.out), events


def test_default_is_local_only_and_does_not_read_secret_or_load_runtime(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        diagnostic,
        "_read_hpc_secret",
        lambda: (_ for _ in ()).throw(AssertionError("secret read")),
    )
    monkeypatch.setattr(
        diagnostic,
        "_load_reviewed_runtime",
        lambda: (_ for _ in ()).throw(AssertionError("runtime loaded")),
    )
    assert diagnostic.run([]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["event"].endswith("_local_plan")
    assert payload["connection_attempted"] is False
    assert payload["exec_command_attempt_count"] == 0
    assert payload["stdin_write_attempt_count"] == 0
    assert payload["candidate_collected"] is False
    assert payload["reviewed_inventory_written"] is False


def test_abbreviated_diagnose_flag_is_rejected_before_runtime_load(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    loaded: list[bool] = []
    monkeypatch.setattr(
        diagnostic,
        "_load_reviewed_runtime",
        lambda: loaded.append(True),
    )
    with pytest.raises(SystemExit) as stopped:
        diagnostic.run(["--diag"])
    assert stopped.value.code == 2
    assert loaded == []


def test_reviewed_command_is_exact_fixed_and_shell_closed() -> None:
    command = diagnostic._reviewed_command()
    assert command == diagnostic.EXPECTED_COMMAND
    assert tuple(shlex.split(command)) == diagnostic.EXPECTED_COMMAND_ARGV
    assert len(diagnostic.EXPECTED_COMMAND_ARGV) == 13
    assert hashlib.sha256(command.encode()).hexdigest() == diagnostic.EXPECTED_COMMAND_SHA256
    assert all(fragment not in command for fragment in diagnostic.FORBIDDEN_COMMAND_FRAGMENTS)
    assert diagnostic.EXPECTED_COMMAND_ARGV[:4] == ("/usr/bin/sudo", "-S", "-p", "")
    assert diagnostic.EXPECTED_COMMAND_ARGV[4:6] == ("/usr/bin/env", "-i")
    assert diagnostic.EXPECTED_COMMAND_ARGV[9] == "/usr/bin/stat"
    assert diagnostic.SECRET_ENV not in command
    assert "GPU2_PASSWORD" not in command


@pytest.mark.parametrize("value", [None, "", "bad\nsecret", "bad\rsecret"])
def test_missing_empty_or_unsafe_secret_is_rejected(
    value: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    if value is None:
        monkeypatch.delenv("HPC_PASSWORD", raising=False)
    else:
        monkeypatch.setenv("HPC_PASSWORD", value)
    with pytest.raises(diagnostic.DiagnosticError, match="absent or unsafe"):
        diagnostic._read_hpc_secret()


def test_nul_secret_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(diagnostic.os, "environ", {"HPC_PASSWORD": "bad\x00secret"})
    with pytest.raises(diagnostic.DiagnosticError, match="absent or unsafe"):
        diagnostic._read_hpc_secret()


def test_overlong_secret_is_rejected_and_temporary_buffer_is_wiped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed: list[bytearray] = []
    original_wipe = diagnostic._wipe_secret

    def observe_wipe(secret: bytearray | None) -> None:
        if secret is not None:
            observed.append(secret)
        original_wipe(secret)

    monkeypatch.setattr(diagnostic, "_wipe_secret", observe_wipe)
    monkeypatch.setenv("HPC_PASSWORD", "x" * (diagnostic.MAX_SECRET_BYTES + 1))
    with pytest.raises(diagnostic.DiagnosticError, match="absent or unsafe"):
        diagnostic._read_hpc_secret()
    assert len(observed) == 1
    assert observed[0] == bytearray()


@pytest.mark.parametrize(
    "unsafe",
    [
        bytearray(),
        bytearray(b"bad\nsecret"),
        bytearray(b"bad\rsecret"),
        bytearray(b"bad\x00secret"),
    ],
    ids=["empty", "newline", "carriage-return", "nul"],
)
def test_direct_secret_buffer_contract_rejects_unsafe_bytes_before_exec(
    unsafe: bytearray,
) -> None:
    stdin, stdout, stderr = channel_triplet()
    hpc = FakeHPC((stdin, stdout, stderr))
    with pytest.raises(diagnostic.DiagnosticError, match="buffer is absent or unsafe"):
        diagnostic.execute_single_sudo_stat(hpc, unsafe)
    assert hpc.exec_calls == []
    assert unsafe == bytearray()


def test_command_identity_failure_wipes_secret_before_exec(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stdin, stdout, stderr = channel_triplet()
    hpc = FakeHPC((stdin, stdout, stderr))
    secret = bytearray(b"command-identity-secret")
    monkeypatch.setattr(
        diagnostic,
        "_reviewed_command",
        lambda: (_ for _ in ()).throw(
            diagnostic.DiagnosticError("reviewed diagnostic command identity differs")
        ),
    )
    with pytest.raises(diagnostic.DiagnosticError, match="command identity differs"):
        diagnostic.execute_single_sudo_stat(hpc, secret)
    assert hpc.exec_calls == []
    assert secret == bytearray()


def test_success_writes_password_plus_newline_once_then_flushes_and_closes() -> None:
    order: list[str] = []
    stdin = FakeStdin(order=order)
    stdout = FakeStream(
        b"1048576|991|42|1789000000|81a4|0|0\n",
        channel=FakeChannel(0),
        order=order,
        label="stdout",
    )
    stderr = FakeStream(b"", order=order, label="stderr")
    hpc = FakeHPC((stdin, stdout, stderr))
    secret_text = "one-use-secret"
    secret = bytearray(secret_text, "utf-8")
    outcome = diagnostic.execute_single_sudo_stat(hpc, secret)
    assert hpc.exec_calls == [(diagnostic.EXPECTED_COMMAND, diagnostic.COMMAND_TIMEOUT_SECONDS)]
    assert stdin.writes == [(secret_text + "\n").encode()]
    assert stdin.flush_calls == 1
    assert stdin.close_calls == 1
    assert stdout.close_calls == 1
    assert stderr.close_calls == 1
    assert stdout.read_sizes == [diagnostic.MAX_STREAM_BYTES + 1]
    assert stderr.read_sizes == [diagnostic.MAX_STREAM_BYTES + 1]
    assert order == [
        "stdin.write",
        "stdin.flush",
        "stdin.close",
        "stdout.read",
        "stderr.read",
        "stdout.close",
        "stderr.close",
    ]
    assert secret == bytearray()
    assert outcome["result_kind"] == "remote_result"
    assert outcome["classification"] == "stat_succeeded"
    assert outcome["exec_command_attempt_count"] == 1
    assert outcome["stdin_write_attempt_count"] == 1


@pytest.mark.parametrize(
    ("stderr", "classification"),
    [
        (b"Sorry, try again.\n", "sudo_authentication_failed"),
        (b"sudo: a password is required\n", "sudo_noninteractive_auth_required"),
        (b"user is not in the sudoers file\n", "sudo_policy_denied"),
        (
            b"stat: cannot stat '/root/.ssh/known_hosts': No such file\n",
            "known_hosts_missing",
        ),
        (b"Permission denied\n", "permission_denied"),
        (b"unclassified\n", "remote_nonzero_unclassified"),
    ],
)
def test_remote_nonzero_is_classified_without_retry(stderr: bytes, classification: str) -> None:
    stdin, stdout_stream, stderr_stream = channel_triplet(stdout=b"", stderr=stderr, returncode=1)
    hpc = FakeHPC((stdin, stdout_stream, stderr_stream))
    outcome = diagnostic.execute_single_sudo_stat(hpc, bytearray(b"secret"))
    assert len(hpc.exec_calls) == 1
    assert len(stdin.writes) == 1
    assert outcome["result_kind"] == "remote_result"
    assert outcome["classification"] == classification
    assert outcome["returncode"] == 1
    assert base64.b64decode(outcome["stderr"]["content_b64"]) == stderr


@pytest.mark.parametrize("reflected_stream", ["stdout", "stderr"])
def test_secret_reflection_emits_no_content_length_or_digest(
    reflected_stream: str,
) -> None:
    secret_text = "No-Offline-Oracle-Secret-938!"
    reflected = ("prefix:" + secret_text + ":suffix").encode()
    stdout_value = reflected if reflected_stream == "stdout" else b"benign\n"
    stderr_value = reflected if reflected_stream == "stderr" else b""
    stdin, stdout_stream, stderr_stream = channel_triplet(stdout=stdout_value, stderr=stderr_value)
    outcome = diagnostic.execute_single_sudo_stat(
        FakeHPC((stdin, stdout_stream, stderr_stream)), bytearray(secret_text, "utf-8")
    )
    rendered = json.dumps(outcome, sort_keys=True)
    assert outcome["classification"] == "secret_reflection_detected"
    for record in (outcome["stdout"], outcome["stderr"]):
        assert record == {"valid": False, "rejection": "secret_reflection"}
    assert secret_text not in rendered
    assert base64.b64encode(secret_text.encode()).decode() not in rendered
    assert hashlib.sha256(secret_text.encode()).hexdigest() not in rendered


@pytest.mark.parametrize("reflected_stream", ["stdout", "stderr"])
def test_secret_reflection_precedes_mixed_stream_type_validation(
    reflected_stream: str,
) -> None:
    secret_text = "Mixed-Type-Secret-Reflection-147!"
    stdout_value: object = secret_text.encode() if reflected_stream == "stdout" else None
    stderr_value: object = secret_text.encode() if reflected_stream == "stderr" else None
    stdin, stdout_stream, stderr_stream = channel_triplet(stdout=stdout_value, stderr=stderr_value)
    outcome = diagnostic.execute_single_sudo_stat(
        FakeHPC((stdin, stdout_stream, stderr_stream)),
        bytearray(secret_text, "utf-8"),
    )
    rendered = json.dumps(outcome, sort_keys=True)
    assert outcome["classification"] == "secret_reflection_detected"
    assert outcome["stdout"] == {
        "valid": False,
        "rejection": "secret_reflection",
    }
    assert outcome["stderr"] == {
        "valid": False,
        "rejection": "secret_reflection",
    }
    assert secret_text not in rendered
    assert base64.b64encode(secret_text.encode()).decode() not in rendered
    assert hashlib.sha256(secret_text.encode()).hexdigest() not in rendered


def test_secret_reflection_stays_redacted_inside_close_failure_prior_result() -> None:
    secret_text = "Close-Prior-Secret-Reflection-258!"
    stdin = FakeStdin()
    stdout = FakeStream(
        secret_text.encode(),
        channel=FakeChannel(0),
        close_error=RuntimeError("channel close " + secret_text),
        label="stdout",
    )
    stderr = FakeStream(None, label="stderr")
    outcome = diagnostic.execute_single_sudo_stat(
        FakeHPC((stdin, stdout, stderr)), bytearray(secret_text, "utf-8")
    )
    rendered = json.dumps(outcome, sort_keys=True)
    assert outcome["result_kind"] == "channel_close_failure"
    assert outcome["prior_result"]["classification"] == "secret_reflection_detected"
    assert outcome["prior_result"]["stdout"] == {
        "valid": False,
        "rejection": "secret_reflection",
    }
    assert outcome["prior_result"]["stderr"] == {
        "valid": False,
        "rejection": "secret_reflection",
    }
    assert secret_text not in rendered
    assert base64.b64encode(secret_text.encode()).decode() not in rendered
    assert hashlib.sha256(secret_text.encode()).hexdigest() not in rendered


@pytest.mark.parametrize(
    ("failure_site", "classification", "writes", "flushes"),
    [
        ("exec", "hpc_exec_command_exception", 0, 0),
        ("write", "stdin_write_failure", 1, 0),
        ("flush", "stdin_flush_failure", 1, 1),
        ("stdin_close", "stdin_close_failure", 1, 1),
        ("read", "channel_read_or_exit_status_exception", 1, 1),
        ("status", "channel_read_or_exit_status_exception", 1, 1),
    ],
)
def test_secret_bearing_exceptions_are_bounded_wiped_and_never_retried(
    failure_site: str, classification: str, writes: int, flushes: int
) -> None:
    secret_text = "Never-Render-This-Secret-448!"
    error = RuntimeError("exception leaks " + secret_text)
    stdin = FakeStdin(
        write_error=error if failure_site == "write" else None,
        flush_error=error if failure_site == "flush" else None,
        close_error=error if failure_site == "stdin_close" else None,
    )
    channel = FakeChannel(0, error if failure_site == "status" else None)
    stdout = FakeStream(
        b"ok\n",
        channel=channel,
        read_error=error if failure_site == "read" else None,
        label="stdout",
    )
    stderr = FakeStream(b"", label="stderr")
    hpc = FakeHPC((stdin, stdout, stderr), exec_error=error if failure_site == "exec" else None)
    secret = bytearray(secret_text, "utf-8")
    outcome = diagnostic.execute_single_sudo_stat(hpc, secret)
    rendered = json.dumps(outcome, sort_keys=True)
    assert len(hpc.exec_calls) == 1
    assert len(stdin.writes) == writes
    assert stdin.flush_calls == flushes
    assert secret == bytearray()
    assert outcome["classification"] == classification
    assert secret_text not in rendered
    assert "exception leaks" not in rendered


def test_non_none_stdin_write_result_is_rejected_without_flush_or_retry() -> None:
    stdin = FakeStdin(write_result=7)
    stdout = FakeStream(b"", channel=FakeChannel(0), label="stdout")
    stderr = FakeStream(b"", label="stderr")
    hpc = FakeHPC((stdin, stdout, stderr))
    outcome = diagnostic.execute_single_sudo_stat(hpc, bytearray(b"secret"))
    assert len(hpc.exec_calls) == 1
    assert len(stdin.writes) == 1
    assert stdin.flush_calls == 0
    assert stdin.close_calls == 1
    assert outcome["classification"] == "stdin_write_contract_error"


def test_invalid_exec_tuple_fails_closed_before_password_write() -> None:
    hpc = FakeHPC((object(), object()))
    secret = bytearray(b"secret")
    outcome = diagnostic.execute_single_sudo_stat(hpc, secret)
    assert len(hpc.exec_calls) == 1
    assert outcome["classification"] == "exec_channel_contract_invalid"
    assert outcome["stdin_write_attempt_count"] == 0
    assert secret == bytearray()


@pytest.mark.parametrize(
    ("value", "expected_rejection"),
    [
        ("text-not-bytes", "non_bytes"),
        (b"contains\x00nul", "nul"),
        (b"x" * (diagnostic.MAX_STREAM_BYTES + 1), "too_large"),
    ],
    ids=["non-bytes", "nul", "too-large"],
)
def test_invalid_streams_fail_closed_without_content(
    value: object, expected_rejection: str
) -> None:
    stdin, stdout, stderr = channel_triplet(stdout=value)
    outcome = diagnostic.execute_single_sudo_stat(
        FakeHPC((stdin, stdout, stderr)), bytearray(b"secret")
    )
    assert outcome["result_kind"] == "output_contract_error"
    assert outcome["stdout"]["valid"] is False
    assert outcome["stdout"]["rejection"] == expected_rejection
    assert "content_b64" not in outcome["stdout"]


@pytest.mark.parametrize("returncode", [True, None, 2**31, -(2**31) - 1])
def test_invalid_returncode_fails_closed(returncode: object) -> None:
    stdin, stdout, stderr = channel_triplet(returncode=returncode)
    outcome = diagnostic.execute_single_sudo_stat(
        FakeHPC((stdin, stdout, stderr)), bytearray(b"secret")
    )
    assert outcome["classification"] == "returncode_invalid"
    assert outcome["returncode"] is None


@pytest.mark.parametrize("failing_stream", ["stdout", "stderr"])
def test_output_channel_close_failure_overrides_prior_result_without_retry(
    failing_stream: str,
) -> None:
    error = RuntimeError("close error with private detail")
    stdout = FakeStream(
        b"ok\n",
        channel=FakeChannel(0),
        close_error=error if failing_stream == "stdout" else None,
        label="stdout",
    )
    stderr = FakeStream(
        b"", close_error=error if failing_stream == "stderr" else None, label="stderr"
    )
    stdin = FakeStdin()
    hpc = FakeHPC((stdin, stdout, stderr))
    outcome = diagnostic.execute_single_sudo_stat(hpc, bytearray(b"secret"))
    assert len(hpc.exec_calls) == 1
    assert outcome["result_kind"] == "channel_close_failure"
    assert outcome["prior_result"]["classification"] == "stat_succeeded"
    assert "private detail" not in json.dumps(outcome)


def test_outer_pin_mismatch_or_observer_exception_blocks_before_exec_and_wipes() -> None:
    for collector in (
        FakeCollector(outer={"gateway": "0" * 64, "hpc": "1" * 64}),
        FakeCollector(observer_error=RuntimeError("secret-like observer detail")),
    ):
        stdin, stdout, stderr = channel_triplet()
        hpc = FakeHPC((stdin, stdout, stderr))
        session = FakeSession(hpc)
        secret = bytearray(b"secret")
        with pytest.raises(diagnostic.DiagnosticError) as observed:
            diagnostic.diagnose_session(session, collector, secret)
        assert hpc.exec_calls == []
        assert secret == bytearray()
        assert "secret-like" not in str(observed.value)


def test_hpc_object_swap_during_outer_observation_blocks_before_exec() -> None:
    first_stdin, first_stdout, first_stderr = channel_triplet()
    first_hpc = FakeHPC((first_stdin, first_stdout, first_stderr))
    second_stdin, second_stdout, second_stderr = channel_triplet()
    second_hpc = FakeHPC((second_stdin, second_stdout, second_stderr))
    session = FakeSession(first_hpc)

    def swap(target: FakeSession) -> None:
        target.hpc = second_hpc

    secret = bytearray(b"secret")
    with pytest.raises(diagnostic.DiagnosticError, match="channel is unavailable"):
        diagnostic.diagnose_session(session, FakeCollector(observer_hook=swap), secret)
    assert first_hpc.exec_calls == []
    assert second_hpc.exec_calls == []
    assert secret == bytearray()


def test_gateway_object_swap_during_outer_observation_blocks_before_exec() -> None:
    stdin, stdout, stderr = channel_triplet()
    hpc = FakeHPC((stdin, stdout, stderr))
    session = FakeSession(hpc)

    def swap(target: FakeSession) -> None:
        target.gateway = FakeGateway()

    secret = bytearray(b"secret")
    with pytest.raises(diagnostic.DiagnosticError, match="transport is unavailable"):
        diagnostic.diagnose_session(session, FakeCollector(observer_hook=swap), secret)
    assert hpc.exec_calls == []
    assert secret == bytearray()


def test_run_purges_both_environments_before_observation_and_single_exec(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    secret = "run-only-secret-510"
    stdin, stdout, stderr = channel_triplet()
    hpc = FakeHPC((stdin, stdout, stderr), assert_env_removed=True)
    gateway = FakeGateway()
    session = FakeSession(hpc, gateway=gateway)

    def observe_without_environment(_session: object) -> None:
        assert "HPC_PASSWORD" not in os.environ
        assert "GPU2_PASSWORD" not in os.environ

    collector = FakeCollector(observer_hook=observe_without_environment)

    class Factory:
        def __new__(cls) -> FakeSession:
            assert os.environ["HPC_PASSWORD"] == secret
            assert "GPU2_PASSWORD" in os.environ
            return session

    code, payload, events = invoke(monkeypatch, capsys, Factory, secret=secret, collector=collector)
    rendered = json.dumps(payload, sort_keys=True)
    assert code == 0
    assert len(hpc.exec_calls) == 1
    assert stdin.writes == [(secret + "\n").encode()]
    assert payload["connection_opened"] is True
    assert payload["outer_transport_verified"] is True
    assert payload["secret_environment_removed"] is True
    assert payload["secret_buffer_wipe_attempted"] is True
    assert payload["transport_closed"] is True
    assert payload["exec_command_attempt_count"] == 1
    assert payload["stdin_write_attempt_count"] == 1
    assert payload["retry_performed"] is False
    assert payload["candidate_collected"] is False
    assert payload["reviewed_inventory_written"] is False
    assert payload["internal_node_connection_attempted"] is False
    assert payload["remote_write_command_issued"] is False
    assert events == ["hpc.closed", "gateway.closed", "seal.release"]
    assert "HPC_PASSWORD" not in os.environ
    assert "GPU2_PASSWORD" not in os.environ
    assert secret not in rendered


@pytest.mark.parametrize("gateway_fails", [False, True])
def test_hpc_close_failure_still_closes_gateway_and_releases_seal(
    gateway_fails: bool,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    secret = "close-secret-623"
    stdin, stdout, stderr = channel_triplet()
    hpc = FakeHPC((stdin, stdout, stderr), close_error=RuntimeError("hpc close " + secret))
    gateway = FakeGateway(RuntimeError("gateway close " + secret) if gateway_fails else None)
    session = FakeSession(hpc, gateway=gateway)
    code, payload, events = invoke(monkeypatch, capsys, lambda: session, secret=secret)
    assert code == 2
    assert hpc.close_calls == 1
    assert gateway.close_calls == 1
    assert events[-1] == "seal.release"
    assert payload["result_kind"] == "close_failure"
    assert payload["transport_closed"] is False
    assert payload["prior_result"]["classification"] == "stat_succeeded"
    assert secret not in json.dumps(payload)


def test_seal_release_failure_is_independent_and_reported(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    secret = "release-secret-729"
    stdin, stdout, stderr = channel_triplet()
    hpc = FakeHPC((stdin, stdout, stderr))
    gateway = FakeGateway()
    session = FakeSession(hpc, gateway=gateway)
    code, payload, events = invoke(
        monkeypatch,
        capsys,
        lambda: session,
        secret=secret,
        release_error=RuntimeError("release " + secret),
    )
    assert code == 2
    assert hpc.close_calls == 1
    assert gateway.close_calls == 1
    assert events == ["hpc.closed", "gateway.closed", "seal.release"]
    assert payload["classification"] == "transport_close_failure"
    assert secret not in json.dumps(payload)


def test_constructor_failure_purges_environment_wipes_buffer_and_hides_message(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    secret_text = "constructor-secret-810"
    tracked = bytearray(secret_text, "utf-8")

    def read_secret() -> bytearray:
        return tracked

    class ConstructorFailure:
        def __init__(self) -> None:
            raise RuntimeError("constructor leaked " + secret_text)

    monkeypatch.setattr(diagnostic, "_read_hpc_secret", read_secret)
    code, payload, events = invoke(monkeypatch, capsys, ConstructorFailure, secret=secret_text)
    assert code == 2
    assert tracked == bytearray()
    assert "HPC_PASSWORD" not in os.environ
    assert "GPU2_PASSWORD" not in os.environ
    assert payload["exec_command_attempt_count"] == 0
    assert payload["connection_opened"] is False
    assert events == ["seal.release"]
    assert secret_text not in json.dumps(payload)
    assert "constructor leaked" not in json.dumps(payload)


def test_injected_diagnostic_error_message_is_replaced_with_fixed_reason(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    secret = "diagnostic-error-secret-864"
    stdin, stdout, stderr = channel_triplet()
    hpc = FakeHPC((stdin, stdout, stderr))
    session = FakeSession(hpc, enter_error=diagnostic.DiagnosticError("injected " + secret))
    code, payload, events = invoke(monkeypatch, capsys, lambda: session, secret=secret)
    rendered = json.dumps(payload, sort_keys=True)
    assert code == 2
    assert hpc.exec_calls == []
    assert payload["reason"] == "diagnostic session safety check failed"
    assert events[-1] == "seal.release"
    assert secret not in rendered
    assert "injected" not in rendered


def test_wrong_context_object_is_closed_and_never_executes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    stdin, stdout, stderr = channel_triplet()
    hpc = FakeHPC((stdin, stdout, stderr))
    session = FakeSession(hpc, enter_result=object())
    code, payload, events = invoke(monkeypatch, capsys, lambda: session)
    assert code == 2
    assert hpc.exec_calls == []
    assert hpc.close_calls == 1
    assert session.gateway.close_calls == 1
    assert events[-1] == "seal.release"
    assert payload["connection_opened"] is False
    assert payload["exec_command_attempt_count"] == 0
    assert "HPC_PASSWORD" not in os.environ
    assert "GPU2_PASSWORD" not in os.environ


def test_missing_self_hash_fails_before_runtime_and_secret_read(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    loaded: list[bool] = []
    read: list[bool] = []
    monkeypatch.setattr(
        diagnostic,
        "_load_reviewed_runtime",
        lambda: loaded.append(True),
    )
    monkeypatch.setattr(
        diagnostic,
        "_read_hpc_secret",
        lambda: read.append(True),
    )
    assert diagnostic.run(["--diagnose"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert loaded == []
    assert read == []
    assert payload["connection_attempted"] is False
    assert payload["exec_command_attempt_count"] == 0


def test_self_identity_failure_stops_before_runtime_and_secret_read(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    loaded: list[bool] = []
    read: list[bool] = []

    def fail_identity(*_args: object, **_kwargs: object) -> bytes:
        raise diagnostic.DiagnosticError("reviewed local file identity differs")

    monkeypatch.setattr(diagnostic, "_stable_file", fail_identity)
    monkeypatch.setattr(
        diagnostic,
        "_load_reviewed_runtime",
        lambda: loaded.append(True),
    )
    monkeypatch.setattr(
        diagnostic,
        "_read_hpc_secret",
        lambda: read.append(True),
    )
    assert diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", "b" * 64]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert loaded == []
    assert read == []
    assert payload["reason"] == "reviewed local file identity differs"


def test_run_secret_reflection_and_exception_messages_never_leak(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    secret = "json-leak-trap-secret-902"
    stdin, stdout, stderr = channel_triplet(stdout=("prefix" + secret).encode())
    hpc = FakeHPC((stdin, stdout, stderr))
    session = FakeSession(hpc)
    code, payload, _ = invoke(monkeypatch, capsys, lambda: session, secret=secret)
    rendered = json.dumps(payload, sort_keys=True)
    assert code == 2
    assert payload["classification"] == "secret_reflection_detected"
    assert secret not in rendered
    assert base64.b64encode(secret.encode()).decode() not in rendered
    assert hashlib.sha256(secret.encode()).hexdigest() not in rendered
