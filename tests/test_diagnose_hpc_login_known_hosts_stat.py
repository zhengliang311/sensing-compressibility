from __future__ import annotations

import base64
import hashlib
import json
import shlex
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

REVISION = Path(__file__).resolve().parents[1] / "scripts/revision"
if str(REVISION) not in sys.path:
    sys.path.insert(0, str(REVISION))

import diagnose_hpc_login_known_hosts_stat as diagnostic  # noqa: E402


class FakeCollector(types.ModuleType):
    def __init__(self, *, outer: dict[str, str] | None = None) -> None:
        super().__init__("fake_reviewed_collector")
        self._REVIEWED_COMMANDS = {
            diagnostic.COMMAND_LABEL: diagnostic.EXPECTED_COMMAND,
        }
        self.outer = dict(diagnostic.OUTER_HOST_KEY_SHA256) if outer is None else dict(outer)

    @staticmethod
    def validate_reviewed_commands() -> None:
        return None

    def _observe_outer_host_keys(self, _session: object) -> dict[str, str]:
        return dict(self.outer)


class FakeSession:
    def __init__(
        self,
        result: object | None = None,
        *,
        login_error: BaseException | None = None,
        close_error: BaseException | None = None,
    ) -> None:
        self.result = result
        self.login_error = login_error
        self.close_error = close_error
        self.seen: list[tuple[str, int]] = []
        self.closed = False

    def __enter__(self) -> FakeSession:
        return self

    def __exit__(self, *_failure: object) -> None:
        self.closed = True
        if self.close_error is not None:
            raise self.close_error

    def login(self, command: str, timeout: int) -> object:
        self.seen.append((command, timeout))
        if self.login_error is not None:
            raise self.login_error
        return self.result

    def node(self, *_args: object, **_kwargs: object) -> object:
        raise AssertionError("diagnostic must never call Session.node")

    def start_node(self, *_args: object, **_kwargs: object) -> object:
        raise AssertionError("diagnostic must never call Session.start_node")

    def start_node_interactive(self, *_args: object, **_kwargs: object) -> object:
        raise AssertionError("diagnostic must never call Session.start_node_interactive")


def result(returncode: int, stdout: str = "", stderr: str = "") -> SimpleNamespace:
    return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


def install_fake_runtime(
    monkeypatch: pytest.MonkeyPatch,
    session: FakeSession,
    *,
    collector: FakeCollector | None = None,
    release_error: BaseException | None = None,
) -> list[bool]:
    released: list[bool] = []

    def release() -> None:
        released.append(True)
        if release_error is not None:
            raise release_error

    def close_session_best_effort(
        target: object,
        failure: tuple[type[BaseException], BaseException, object] | tuple[None, None, None],
    ) -> None:
        first_error: BaseException | None = None
        clients: list[object] = []
        for name in ("hpc", "gateway"):
            client = getattr(target, name, None)
            if client is not None and all(client is not existing for existing in clients):
                clients.append(client)
        if clients:
            for client in clients:
                try:
                    client.close()
                except BaseException as exc:
                    if first_error is None:
                        first_error = exc
        else:
            try:
                target.__exit__(*failure)
            except BaseException as exc:
                first_error = exc
        if first_error is not None:
            raise first_error

    transport = types.ModuleType("fake_transport")
    transport._release_active_transport_seal = release
    transport._close_session_best_effort = close_session_best_effort
    collector = FakeCollector() if collector is None else collector
    monkeypatch.setattr(diagnostic, "_stable_file", lambda *_args, **_kwargs: b"")
    monkeypatch.setattr(
        diagnostic,
        "_load_reviewed_runtime",
        lambda: (collector, transport, lambda: session),
    )
    return released


def test_default_is_local_only_and_does_not_load_runtime(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        diagnostic,
        "_load_reviewed_runtime",
        lambda: (_ for _ in ()).throw(AssertionError("transport loaded")),
    )
    assert diagnostic.run([]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    payload = json.loads(captured.out)
    assert payload["event"].endswith("_local_plan")
    assert payload["connection_attempted"] is False
    assert payload["command_attempt_count"] == 0
    assert payload["candidate_collected"] is False
    assert payload["reviewed_inventory_written"] is False
    assert payload["human_review_approved"] is False
    assert payload["follow_up_collection_authorized"] is False


def test_reviewed_command_is_exact_closed_and_shell_safe() -> None:
    command = diagnostic._reviewed_command(FakeCollector())
    assert command == diagnostic.EXPECTED_COMMAND
    assert hashlib.sha256(command.encode()).hexdigest() == diagnostic.EXPECTED_COMMAND_SHA256
    assert tuple(shlex.split(command)) == diagnostic.EXPECTED_COMMAND_ARGV
    assert len(diagnostic.EXPECTED_COMMAND_ARGV) == 11
    assert all(fragment not in command for fragment in diagnostic.FORBIDDEN_COMMAND_FRAGMENTS)
    assert diagnostic.EXPECTED_COMMAND_ARGV[0] == "/usr/bin/sudo"
    assert diagnostic.EXPECTED_COMMAND_ARGV[2] == "/usr/bin/env"
    assert diagnostic.EXPECTED_COMMAND_ARGV[7] == "/usr/bin/stat"


def test_command_identity_tampering_is_rejected_before_login() -> None:
    collector = FakeCollector()
    collector._REVIEWED_COMMANDS[diagnostic.COMMAND_LABEL] += " ; /usr/bin/id"
    session = FakeSession(result(0))
    with pytest.raises(diagnostic.DiagnosticError, match="command identity differs"):
        diagnostic.diagnose_session(session, collector)
    assert session.seen == []


def test_success_runs_exactly_once_and_never_contacts_node() -> None:
    stdout = "1048576|991|42|1789000000|81a4|0|0\n"
    session = FakeSession(result(0, stdout, ""))
    outcome = diagnostic.diagnose_session(session, FakeCollector())
    assert session.seen == [(diagnostic.EXPECTED_COMMAND, diagnostic.COMMAND_TIMEOUT_SECONDS)]
    assert outcome["result_kind"] == "remote_result"
    assert outcome["classification"] == "stat_succeeded"
    assert outcome["returncode"] == 0
    assert base64.b64decode(outcome["stdout"]["content_b64"]).decode() == stdout


@pytest.mark.parametrize(
    ("stderr", "classification"),
    [
        ("sudo: a password is required\n", "sudo_noninteractive_auth_required"),
        (
            "user is not allowed to execute '/usr/bin/env' as root\n",
            "sudo_policy_denied",
        ),
        (
            "/usr/bin/stat: cannot statx '/root/.ssh/known_hosts': No such file or directory\n",
            "known_hosts_missing",
        ),
        ("permission denied\n", "permission_denied"),
        ("unclassified failure\n", "remote_nonzero_unclassified"),
    ],
)
def test_nonzero_return_is_preserved_and_classified_without_retry(
    stderr: str, classification: str
) -> None:
    session = FakeSession(result(1, "", stderr))
    outcome = diagnostic.diagnose_session(session, FakeCollector())
    assert len(session.seen) == 1
    assert outcome["result_kind"] == "remote_result"
    assert outcome["returncode"] == 1
    assert outcome["classification"] == classification
    assert outcome["stderr"]["bytes"] == len(stderr.encode())
    assert outcome["stderr"]["sha256"] == hashlib.sha256(stderr.encode()).hexdigest()
    assert base64.b64decode(outcome["stderr"]["content_b64"]).decode() == stderr


def test_login_exception_is_bounded_and_never_retried() -> None:
    session = FakeSession(login_error=RuntimeError("secret-like transport detail"))
    outcome = diagnostic.diagnose_session(session, FakeCollector())
    assert len(session.seen) == 1
    assert outcome == {
        "result_kind": "transport_exception",
        "classification": "login_exec_or_transport_exception",
        "exception_class": "RuntimeError",
        "returncode": None,
        "stdout": None,
        "stderr": None,
        "outer_observed_raw_key_sha256": diagnostic.OUTER_HOST_KEY_SHA256,
    }
    assert "secret-like" not in json.dumps(outcome)


@pytest.mark.parametrize(
    "bad_stdout",
    [
        None,
        b"bytes",
        "contains\x00nul",
        "\ud800",
        "x" * (diagnostic.MAX_STREAM_BYTES + 1),
    ],
    ids=["none", "bytes", "nul", "non-utf8-text", "oversize"],
)
def test_invalid_or_oversize_stream_is_fail_closed(bad_stdout: object) -> None:
    session = FakeSession(result(0, bad_stdout, ""))
    outcome = diagnostic.diagnose_session(session, FakeCollector())
    assert len(session.seen) == 1
    assert outcome["result_kind"] == "output_contract_error"
    assert outcome["classification"] == "stream_invalid"
    assert outcome["stdout"]["valid"] is False
    assert "content_b64" not in outcome["stdout"]


@pytest.mark.parametrize("bad_returncode", [True, None, 2**31])
def test_invalid_returncode_is_fail_closed(bad_returncode: object) -> None:
    session = FakeSession(SimpleNamespace(returncode=bad_returncode, stdout="", stderr=""))
    outcome = diagnostic.diagnose_session(session, FakeCollector())
    assert outcome["result_kind"] == "output_contract_error"
    assert outcome["classification"] == "returncode_invalid"
    assert outcome["returncode"] is None


def test_outer_pin_mismatch_stops_before_command() -> None:
    session = FakeSession(result(0))
    collector = FakeCollector(outer={"gateway": "0" * 64, "hpc": "1" * 64})
    with pytest.raises(diagnostic.DiagnosticError, match="outer transport identity differs"):
        diagnostic.diagnose_session(session, collector)
    assert session.seen == []


def test_outer_observer_exception_stops_before_command_without_message() -> None:
    session = FakeSession(result(0))
    collector = FakeCollector()

    def fail_observer(_session: object) -> dict[str, str]:
        raise RuntimeError("secret-like outer failure")

    collector._observe_outer_host_keys = fail_observer
    with pytest.raises(diagnostic.DiagnosticError) as observed:
        diagnostic.diagnose_session(session, collector)
    assert session.seen == []
    assert "secret-like" not in str(observed.value)


@pytest.mark.parametrize(
    "bad_stderr",
    [b"bytes", "contains\x00nul", "x" * (diagnostic.MAX_STREAM_BYTES + 1)],
    ids=["bytes", "nul", "oversize"],
)
def test_invalid_or_oversize_stderr_is_fail_closed(bad_stderr: object) -> None:
    session = FakeSession(result(1, "", bad_stderr))
    outcome = diagnostic.diagnose_session(session, FakeCollector())
    assert len(session.seen) == 1
    assert outcome["result_kind"] == "output_contract_error"
    assert outcome["classification"] == "stream_invalid"
    assert outcome["stderr"]["valid"] is False
    assert "content_b64" not in outcome["stderr"]


def test_live_diagnostic_nonzero_closes_then_emits_evidence_without_candidate(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    session = FakeSession(result(1, "", "sudo: a password is required\n"))
    released = install_fake_runtime(monkeypatch, session)
    expected = "a" * 64
    assert diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", expected]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    payload = json.loads(captured.out)
    assert session.closed is True
    assert released == [True]
    assert payload["transport_closed"] is True
    assert payload["command_attempt_count"] == 1
    assert payload["returncode"] == 1
    assert payload["classification"] == "sudo_noninteractive_auth_required"
    assert payload["retry_performed"] is False
    assert payload["candidate_collected"] is False
    assert payload["reviewed_inventory_written"] is False
    assert payload["human_review_approved"] is False
    assert payload["follow_up_collection_authorized"] is False
    assert payload["remote_write_command_issued"] is False
    assert payload["internal_node_connection_attempted"] is False
    assert payload["scientific_use"] is False


def test_login_exception_closes_and_exits_two_without_detail(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    session = FakeSession(login_error=TimeoutError("secret-like timeout detail"))
    install_fake_runtime(monkeypatch, session)
    assert diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", "b" * 64]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert session.closed is True
    assert payload["result_kind"] == "transport_exception"
    assert payload["exception_class"] == "TimeoutError"
    assert payload["command_attempt_count"] == 1
    assert "secret-like" not in json.dumps(payload)


def test_close_failure_is_distinct_and_never_retries(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    session = FakeSession(result(0, "ok\n", ""), close_error=RuntimeError("close secret"))
    install_fake_runtime(monkeypatch, session)
    assert diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", "c" * 64]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert len(session.seen) == 1
    assert payload["result_kind"] == "close_failure"
    assert payload["transport_closed"] is False
    assert payload["prior_result"]["classification"] == "stat_succeeded"
    assert "close secret" not in json.dumps(payload)


@pytest.mark.parametrize("gateway_fails", [False, True])
def test_hpc_close_failure_still_closes_gateway_and_releases_seal(
    gateway_fails: bool,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    closed: list[str] = []

    class Client:
        def __init__(self, name: str, *, fails: bool = False) -> None:
            self.name = name
            self.fails = fails

        def close(self) -> None:
            closed.append(self.name)
            if self.fails:
                raise RuntimeError(self.name + " close failed")

    session = FakeSession(result(0, "ok\n", ""))
    session.hpc = Client("hpc", fails=True)
    session.gateway = Client("gateway", fails=gateway_fails)
    released = install_fake_runtime(monkeypatch, session)
    assert diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", "f" * 64]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert closed == ["hpc", "gateway"]
    assert released == [True]
    assert len(session.seen) == 1
    assert payload["result_kind"] == "close_failure"
    assert payload["transport_closed"] is False
    assert "close failed" not in json.dumps(payload)


def test_wrong_context_object_is_closed_before_blocked_output(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class WrongContextSession(FakeSession):
        def __enter__(self) -> object:
            return object()

    session = WrongContextSession(result(0))
    released = install_fake_runtime(monkeypatch, session)
    assert diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", "1" * 64]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert session.closed is True
    assert released == [True]
    assert session.seen == []
    assert payload["connection_opened"] is False
    assert payload["command_attempt_count"] == 0


def test_missing_self_hash_fails_before_runtime_load(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    loaded: list[bool] = []
    monkeypatch.setattr(
        diagnostic,
        "_load_reviewed_runtime",
        lambda: loaded.append(True),
    )
    assert diagnostic.run(["--diagnose"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert loaded == []
    assert payload["connection_attempted"] is False
    assert payload["command_attempt_count"] == 0
    assert payload["result_kind"] == "blocked_before_remote_result"


def test_self_identity_failure_stops_before_runtime_load(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    loaded: list[bool] = []

    def fail_identity(*_args: object, **_kwargs: object) -> bytes:
        raise diagnostic.DiagnosticError("reviewed local file identity differs")

    monkeypatch.setattr(diagnostic, "_stable_file", fail_identity)
    monkeypatch.setattr(
        diagnostic,
        "_load_reviewed_runtime",
        lambda: loaded.append(True),
    )
    assert diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", "d" * 64]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert loaded == []
    assert payload["connection_attempted"] is False
    assert payload["reason"] == "reviewed local file identity differs"


def test_release_failure_is_reported_even_when_session_never_opens(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class ConstructorFailure:
        def __init__(self) -> None:
            raise RuntimeError("constructor secret")

    transport = types.ModuleType("failing_release_transport")

    def release() -> None:
        raise RuntimeError("release secret")

    transport._release_active_transport_seal = release
    monkeypatch.setattr(diagnostic, "_stable_file", lambda *_args, **_kwargs: b"")
    monkeypatch.setattr(
        diagnostic,
        "_load_reviewed_runtime",
        lambda: (FakeCollector(), transport, ConstructorFailure),
    )
    assert diagnostic.run(["--diagnose", "--expected-diagnostic-sha256", "e" * 64]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["result_kind"] == "close_failure"
    assert payload["connection_attempted"] is True
    assert payload["connection_opened"] is False
    assert payload["command_attempt_count"] == 0
    assert "secret" not in json.dumps(payload)
