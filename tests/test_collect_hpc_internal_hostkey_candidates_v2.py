from __future__ import annotations

import ast
import base64
import copy
import hashlib
import hmac
import json
import stat
import subprocess
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

REVISION = Path(__file__).resolve().parents[1] / "scripts/revision"
if str(REVISION) not in sys.path:
    sys.path.insert(0, str(REVISION))

import collect_hpc_internal_hostkey_candidates_v2 as collector  # noqa: E402


def public_key(seed: int) -> str:
    algorithm = b"ssh-ed25519"
    blob = (
        len(algorithm).to_bytes(4, "big") + algorithm + (32).to_bytes(4, "big") + bytes([seed]) * 32
    )
    return "ssh-ed25519 " + base64.b64encode(blob).decode("ascii")


def hashed_host(node: str, seed: int) -> str:
    salt = bytes([seed]) * 20
    digest = hmac.new(salt, node.encode("ascii"), hashlib.sha1).digest()
    return (
        "|1|"
        + base64.b64encode(salt).decode("ascii")
        + "|"
        + base64.b64encode(digest).decode("ascii")
    )


def command_record(stdout: bytes, stderr: bytes = b"") -> dict[str, object]:
    return {
        "returncode": 0,
        "stderr_b64": base64.b64encode(stderr).decode("ascii"),
        "stdout_b64": base64.b64encode(stdout).decode("ascii"),
    }


def helper_value(
    *,
    hashed_nodes: set[str] | None = None,
    duplicate_entry_node: str | None = None,
    duplicate_key_node: str | None = None,
    second_suffix: bytes = b"",
) -> tuple[dict[str, object], dict[str, str]]:
    hashed_nodes = hashed_nodes or set()
    keys = {node: public_key(index) for index, node in enumerate(collector.NODES, 1)}
    if duplicate_key_node is not None:
        keys[duplicate_key_node] = keys[collector.NODES[0]]
    lines: list[str] = []
    exact: dict[str, str] = {}
    for index, node in enumerate(collector.NODES, 1):
        host = hashed_host(node, index) if node in hashed_nodes else node
        line = f"{host} {keys[node]} audited-{node}"
        lines.append(line)
        exact[node] = line
        if duplicate_entry_node == node:
            lines.append(line)
    first_content = ("\n".join(lines) + "\n").encode("utf-8")

    def one_round(index: int, content: bytes) -> dict[str, object]:
        mode = stat.S_IFREG | 0o600
        stat_stdout = (f"2052|807829040|{len(content)}|1751798334|{mode:x}|0|0\n").encode("ascii")
        digest = hashlib.sha256(content).hexdigest()
        sha_stdout = f"{digest}  {collector.KNOWN_HOSTS}\n".encode("ascii")
        nodes: dict[str, object] = {}
        for node in collector.NODES:
            nodes[node] = {
                "hostname": command_record(f"{node}\n".encode("ascii")),
                "ssh_keygen": command_record(
                    f"# Host {node} found: line 1\n{exact[node]}\n".encode()
                ),
                "ssh_keyscan": command_record(
                    f"{node} {keys[node]}\n".encode("ascii"),
                    f"# {node}:22 SSH-2.0-test\n".encode("ascii"),
                ),
                "system_public_key": command_record(f"{keys[node]} root@{node}\n".encode("ascii")),
            }
        return {
            "index": index,
            "known_hosts": {
                "content": command_record(content),
                "sha256": command_record(sha_stdout),
                "stat_after": command_record(stat_stdout),
                "stat_before": command_record(stat_stdout),
            },
            "nodes": nodes,
        }

    second_content = first_content + second_suffix
    return (
        {
            "command_count": collector.EXPECTED_HELPER_COMMAND_COUNT,
            "direct_child_cleanup_performed": False,
            "direct_child_failure_cleanup_scope": "own_allowlisted_popen_child_only",
            "helper_sha256": collector.ROOT_HELPER_SOURCE_SHA256,
            "preexisting_process_control_performed": False,
            "read_only": True,
            "remote_mutation_performed": False,
            "rounds": [one_round(1, first_content), one_round(2, second_content)],
            "schema": collector.HELPER_SCHEMA,
            "scientific_use": False,
        },
        keys,
    )


def helper_stdout(value: dict[str, object]) -> bytes:
    return collector._canonical_bytes(value) + b"\n"


def valid_candidate(
    **kwargs: object,
) -> tuple[dict[str, object], dict[str, object], dict[str, str]]:
    helper, keys = helper_value(**kwargs)
    candidate = collector.build_candidate(
        collector_sha256="c" * 64,
        collected_at_utc="2026-09-11T00:00:00Z",
        observed_outer=collector.OUTER_HOST_KEY_SHA256,
        helper_stdout=helper_stdout(helper),
        helper_stderr=b"",
        returncode=0,
    )
    return candidate, helper, keys


def rehash(candidate: dict[str, object]) -> None:
    body = dict(candidate)
    body.pop("candidate_payload_sha256", None)
    candidate["candidate_payload_sha256"] = hashlib.sha256(
        collector._canonical_bytes(body)
    ).hexdigest()


def replace_helper(candidate: dict[str, object], helper: dict[str, object]) -> None:
    root = candidate["root_helper"]
    assert isinstance(root, dict)
    root["stdout"] = collector._stream_record(helper_stdout(helper))
    rehash(candidate)


def test_default_mode_is_local_only_and_stdout_only(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        collector,
        "_load_collection_runtime",
        lambda: pytest.fail("default mode attempted to load transport"),
    )
    monkeypatch.setattr(
        collector,
        "_read_hpc_secret",
        lambda: pytest.fail("default mode attempted to read a secret"),
    )
    assert collector.run([]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    payload = json.loads(captured.out)
    assert payload["event"] == collector.EVENT + "_local_plan"
    assert payload["connection_attempted"] is False
    assert payload["exec_command_attempt_count"] == 0
    assert payload["reviewed_inventory_written"] is False


def test_embedded_helper_and_single_command_are_fixed_small_and_read_only() -> None:
    collector._verify_embedded_contract()
    assert hashlib.sha256(collector.ROOT_HELPER_SOURCE_BYTES).hexdigest() == (
        collector.ROOT_HELPER_SOURCE_SHA256
    )
    assert hashlib.sha256(collector.VERIFIER_SOURCE.encode()).hexdigest() == (
        collector.VERIFIER_SOURCE_SHA256
    )
    assert tuple(__import__("shlex").split(collector.EXPECTED_COMMAND)) == (
        collector.EXPECTED_COMMAND_ARGV
    )
    assert len(collector.EXPECTED_COMMAND.encode()) == 9119
    assert max(len(value.encode()) for value in collector.EXPECTED_COMMAND_ARGV) == 8468
    assert len(collector.EXPECTED_COMMAND.encode()) < collector.ARG_SAFETY_LIMIT
    assert collector.EXPECTED_COMMAND_ARGV[:14] == (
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
    )
    assert "os.close(0)" in collector.VERIFIER_SOURCE
    assert collector.VERIFIER_SOURCE.index("os.close(0)") < collector.VERIFIER_SOURCE.index(
        "b64decode"
    )
    source = collector.ROOT_HELPER_SOURCE
    assert "shell=False" in source
    assert "stdin=subprocess.DEVNULL" in source
    assert "selectors.DefaultSelector" in source
    assert "sys.stdout.buffer.write" in source
    for forbidden in (
        "/usr/bin/rm",
        "/usr/bin/mv",
        "/usr/bin/cp",
        "/usr/bin/touch",
        "/usr/bin/mkdir",
        "/usr/bin/mktemp",
        "/usr/bin/tee",
        "/usr/bin/kill",
        "shell=True",
        "NamedTemporaryFile",
    ):
        assert forbidden not in source


def test_helper_allowlist_contains_only_exact_read_only_observation_commands() -> None:
    tree = ast.parse(collector.ROOT_HELPER_SOURCE)
    assert isinstance(tree.body[-1], ast.Try)
    definitions_only = ast.Module(body=tree.body[:-1], type_ignores=[])
    namespace: dict[str, object] = {"__helper_sha256__": collector.ROOT_HELPER_SOURCE_SHA256}
    exec(compile(definitions_only, "<helper-contract-test>", "exec"), namespace)
    allowed = namespace["ALLOWED"]
    assert isinstance(allowed, frozenset)
    assert len(allowed) == 31
    expected_executables = {
        "/usr/bin/stat",
        "/usr/bin/sha256sum",
        "/usr/bin/cat",
        "/usr/bin/ssh-keygen",
        "/usr/bin/ssh-keyscan",
        "/usr/bin/ssh",
    }
    assert {command[0] for command in allowed} == expected_executables
    assert all(type(command) is tuple for command in allowed)
    assert all(command[0].startswith("/usr/bin/") for command in allowed)
    assert all("sudo" not in " ".join(command[1:]) for command in allowed)
    ssh_commands = [command for command in allowed if command[0] == "/usr/bin/ssh"]
    assert len(ssh_commands) == 14
    assert all("-n" in command for command in ssh_commands)
    assert all("StrictHostKeyChecking=yes" in command for command in ssh_commands)
    assert all("UserKnownHostsFile=/root/.ssh/known_hosts" in command for command in ssh_commands)
    assert all("PasswordAuthentication=no" in command for command in ssh_commands)
    assert all("ClearAllForwardings=yes" in command for command in ssh_commands)
    keyscan_commands = [command for command in allowed if command[0] == "/usr/bin/ssh-keyscan"]
    assert len(keyscan_commands) == 7
    assert all(command[1:5] == ("-T", "10", "-t", "ed25519") for command in keyscan_commands)


def test_helper_round_uses_exact_allowlist_order_and_rejects_unreviewed_command() -> None:
    tree = ast.parse(collector.ROOT_HELPER_SOURCE)
    namespace: dict[str, object] = {"__helper_sha256__": collector.ROOT_HELPER_SOURCE_SHA256}
    exec(
        compile(
            ast.Module(body=tree.body[:-1], type_ignores=[]),
            "<helper-round-test>",
            "exec",
        ),
        namespace,
    )
    original_run = namespace["_run"]
    seen: list[tuple[str, ...]] = []

    def fake_run(argv: tuple[str, ...], _limit: int) -> dict[str, object]:
        seen.append(argv)
        return command_record(b"")

    namespace["_run"] = fake_run
    namespace["_round"](1)  # type: ignore[operator]
    namespace["_round"](2)  # type: ignore[operator]
    assert len(seen) == collector.EXPECTED_HELPER_COMMAND_COUNT
    assert seen[0][0] == "/usr/bin/stat"
    assert seen[-1][0] == "/usr/bin/stat"
    assert seen.count(namespace["STAT"]) == 4
    assert seen.count(namespace["SHA"]) == 2
    assert seen.count(namespace["CAT"]) == 2
    namespace["_run"] = original_run
    with pytest.raises(RuntimeError, match="command"):
        original_run(("/usr/bin/touch", "/tmp/forbidden"), 1)  # type: ignore[operator]


def test_helper_failure_cleanup_can_target_only_its_direct_allowlisted_child() -> None:
    tree = ast.parse(collector.ROOT_HELPER_SOURCE)
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    popen_calls = [
        call
        for call in calls
        if isinstance(call.func, ast.Attribute)
        and isinstance(call.func.value, ast.Name)
        and call.func.value.id == "subprocess"
        and call.func.attr == "Popen"
    ]
    kill_calls = [
        call
        for call in calls
        if isinstance(call.func, ast.Attribute)
        and call.func.attr in {"kill", "killpg", "terminate"}
    ]
    assert len(popen_calls) == 1
    assert len(kill_calls) == 1
    assert isinstance(kill_calls[0].func.value, ast.Name)
    assert kill_calls[0].func.value.id == "process"
    assert "if process.poll() is None:\n            process.kill()" in collector.ROOT_HELPER_SOURCE
    assert "os.kill" not in collector.ROOT_HELPER_SOURCE
    assert "killpg" not in collector.ROOT_HELPER_SOURCE
    assert "/usr/bin/kill" not in collector.ROOT_HELPER_SOURCE


def test_helper_success_sends_no_signal_and_failure_cleans_only_returned_child() -> None:
    tree = ast.parse(collector.ROOT_HELPER_SOURCE)
    namespace: dict[str, object] = {"__helper_sha256__": collector.ROOT_HELPER_SOURCE_SHA256}
    exec(
        compile(
            ast.Module(body=tree.body[:-1], type_ignores=[]),
            "<helper-direct-child-test>",
            "exec",
        ),
        namespace,
    )

    class Stream:
        def __init__(self, descriptor: int) -> None:
            self.descriptor = descriptor
            self.closed = False

        def fileno(self) -> int:
            return self.descriptor

        def close(self) -> None:
            self.closed = True

    class Process:
        def __init__(self, *, running_on_error: bool) -> None:
            self.stdout = Stream(1)
            self.stderr = Stream(2)
            self.running_on_error = running_on_error
            self.kill_count = 0
            self.wait_count = 0

        def poll(self) -> int | None:
            return None if self.running_on_error else 0

        def wait(self, timeout: float) -> int:
            self.wait_count += 1
            return 0

        def kill(self) -> None:
            self.kill_count += 1
            self.running_on_error = False

    class Selector:
        def __init__(self) -> None:
            self.keys: dict[object, SimpleNamespace] = {}

        def register(self, stream: object, _event: object, limit: int) -> None:
            self.keys[stream] = SimpleNamespace(fileobj=stream, data=limit)

        def get_map(self) -> dict[object, SimpleNamespace]:
            return self.keys

        def select(self, _timeout: float) -> list[tuple[SimpleNamespace, int]]:
            return [(next(iter(self.keys.values())), 1)]

        def unregister(self, stream: object) -> None:
            del self.keys[stream]

        def close(self) -> None:
            self.keys.clear()

    chunks: dict[int, list[bytes]] = {}
    made: list[Process] = []

    def popen(_argv: tuple[str, ...], **kwargs: object) -> Process:
        assert kwargs["shell"] is False
        process = Process(running_on_error=len(made) == 1)
        made.append(process)
        chunks[1] = [b"ok", b""] if len(made) == 1 else [b"overflow", b""]
        chunks[2] = [b""]
        return process

    namespace["subprocess"] = SimpleNamespace(
        Popen=popen,
        DEVNULL=object(),
        PIPE=object(),
    )
    namespace["selectors"] = SimpleNamespace(DefaultSelector=Selector, EVENT_READ=1)
    namespace["os"] = SimpleNamespace(
        set_blocking=lambda *_args: None,
        read=lambda descriptor, _size: chunks[descriptor].pop(0),
    )
    namespace["time"] = SimpleNamespace(monotonic=lambda: 0.0)
    run_helper = namespace["_run"]
    result = run_helper(namespace["STAT"], 4)  # type: ignore[operator]
    assert base64.b64decode(result["stdout_b64"]) == b"ok"
    assert made[0].kill_count == 0
    with pytest.raises(RuntimeError, match="stream"):
        run_helper(namespace["STAT"], 4)  # type: ignore[operator]
    assert made[1].kill_count == 1


def test_verifier_closes_fd0_before_untrusted_helper_even_if_sudo_did_not_consume_input() -> None:
    probe = (
        b"import os,sys\n"
        b"try:\n os.read(0,1)\nexcept OSError:\n sys.stdout.write('fd0-closed')\n"
        b"else:\n raise SystemExit(44)\n"
    )
    completed = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-S",
            "-c",
            collector.VERIFIER_SOURCE,
            base64.b64encode(probe).decode("ascii"),
            hashlib.sha256(probe).hexdigest(),
        ],
        check=False,
        input=b"unconsumed-sudo-password\n",
        capture_output=True,
        timeout=10,
    )
    assert completed.returncode == 0
    assert completed.stdout == b"fd0-closed"
    assert completed.stderr == b""


def test_helper_source_or_command_change_fails_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(collector, "ROOT_HELPER_SOURCE_BYTES", b"malicious")
    with pytest.raises(collector.CandidateV2Error, match="command identity"):
        collector._verify_embedded_contract()


def test_valid_candidate_review_rederives_exact_hashed_membership_and_fingerprints() -> None:
    candidate, _helper, keys = valid_candidate(hashed_nodes={"node001", "node007"})
    reviewed = collector.review_candidate(candidate)
    assert reviewed["schema"] == collector.REVIEW_SCHEMA
    assert reviewed["human_review_approved"] is False
    assert reviewed["reviewed_inventory_written"] is False
    assert [record["node"] for record in reviewed["nodes"]] == list(collector.NODES)
    for record in reviewed["nodes"]:
        node = record["node"]
        assert record["public_key"] == keys[node]
        blob = base64.b64decode(keys[node].split()[1], validate=True)
        expected = base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip("=")
        assert record["fingerprint_sha256"] == "SHA256:" + expected
        assert all(record["sources"].values())


@pytest.mark.parametrize(
    "raw",
    [
        b'{"a":1,"a":1}\n',
        b'{"a":NaN}\n',
        b'{"a":1} {"b":2}\n',
        b'{ "a":1}\n',
        b'{"a":1}\n\n',
        b'{"a":1}',
    ],
)
def test_strict_json_rejects_duplicates_constants_trailing_and_noncanonical(raw: bytes) -> None:
    with pytest.raises(collector.CandidateV2Error):
        collector._strict_json_bytes(raw, label="adversarial", require_newline=True)


def test_base64_requires_canonical_pad_bits_and_exact_decoded_limit() -> None:
    assert base64.b64decode("YR==", validate=True) == b"a"
    with pytest.raises(collector.CandidateV2Error, match="base64 differs"):
        collector._decode_b64("YR==", "noncanonical", limit=1)
    assert collector._decode_b64("YQ==", "canonical", limit=1) == b"a"
    with pytest.raises(collector.CandidateV2Error, match="base64 differs"):
        collector._decode_b64("YWI=", "too large", limit=1)


def test_bool_types_and_extra_schema_fields_fail_even_after_full_rehash() -> None:
    candidate, helper, _keys = valid_candidate()
    helper["rounds"][0]["index"] = True  # type: ignore[index]
    replace_helper(candidate, helper)
    with pytest.raises(collector.CandidateV2Error, match="round index"):
        collector.review_candidate(candidate)

    candidate, helper, _keys = valid_candidate()
    helper["rounds"][0]["known_hosts"]["stat_before"]["returncode"] = False  # type: ignore[index]
    replace_helper(candidate, helper)
    with pytest.raises(collector.CandidateV2Error, match="return code"):
        collector.review_candidate(candidate)

    candidate, helper, _keys = valid_candidate()
    helper["unexpected"] = False
    replace_helper(candidate, helper)
    with pytest.raises(collector.CandidateV2Error, match="schema differs"):
        collector.review_candidate(candidate)


def test_non_keyscan_stderr_and_outer_helper_stderr_fail_closed() -> None:
    candidate, helper, _keys = valid_candidate()
    helper["rounds"][0]["nodes"]["node001"]["hostname"]["stderr_b64"] = (  # type: ignore[index]
        base64.b64encode(b"warning").decode()
    )
    replace_helper(candidate, helper)
    with pytest.raises(collector.CandidateV2Error, match="stream differs"):
        collector.review_candidate(candidate)

    helper, _keys = helper_value()
    with pytest.raises(collector.CandidateV2Error, match="did not finish cleanly"):
        collector.build_candidate(
            collector_sha256="c" * 64,
            collected_at_utc="2026-09-11T00:00:00Z",
            observed_outer=collector.OUTER_HOST_KEY_SHA256,
            helper_stdout=helper_stdout(helper),
            helper_stderr=b"sudo warning",
            returncode=0,
        )


@pytest.mark.parametrize(
    "mutation,pattern",
    [
        ("second_content", "scientific identity evidence"),
        ("duplicate_entry", "scientific identity evidence"),
        ("duplicate_key", "scientific identity evidence"),
        ("algorithm", "scientific identity evidence"),
        ("system_key", "scientific identity evidence"),
        ("hostname", "scientific identity evidence"),
        ("keygen_membership", "scientific identity evidence"),
    ],
)
def test_full_rehash_cannot_forge_two_round_or_four_source_identity(
    mutation: str,
    pattern: str,
) -> None:
    if mutation == "second_content":
        candidate, _helper, _keys = valid_candidate(second_suffix=b"# changed\n")
    elif mutation == "duplicate_entry":
        candidate, _helper, _keys = valid_candidate(duplicate_entry_node="node001")
    elif mutation == "duplicate_key":
        candidate, _helper, _keys = valid_candidate(duplicate_key_node="node007")
    else:
        candidate, helper, _keys = valid_candidate()
        node = helper["rounds"][0]["nodes"]["node001"]  # type: ignore[index]
        if mutation == "algorithm":
            node["ssh_keyscan"] = command_record(  # type: ignore[index]
                b"node001 ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQC\n"
            )
        elif mutation == "system_key":
            node["system_public_key"] = command_record(  # type: ignore[index]
                f"{public_key(99)} root@node001\n".encode()
            )
        elif mutation == "hostname":
            node["hostname"] = command_record(b"node002\n")  # type: ignore[index]
        elif mutation == "keygen_membership":
            node["ssh_keygen"] = command_record(  # type: ignore[index]
                f"node001 {public_key(99)}\n".encode()
            )
        replace_helper(candidate, helper)
    with pytest.raises(collector.CandidateV2Error, match=pattern):
        collector.review_candidate(candidate)


def test_candidate_payload_metadata_and_stream_hashes_cannot_be_self_declared() -> None:
    candidate, helper, _keys = valid_candidate()
    root = candidate["root_helper"]
    assert isinstance(root, dict)
    root["helper_source_sha256"] = "0" * 64
    rehash(candidate)
    with pytest.raises(collector.CandidateV2Error, match="metadata differs"):
        collector.review_candidate(candidate)

    candidate, helper, _keys = valid_candidate()
    root = candidate["root_helper"]
    assert isinstance(root, dict)
    stream = root["stdout"]
    assert isinstance(stream, dict)
    stream["sha256"] = "0" * 64
    rehash(candidate)
    with pytest.raises(collector.CandidateV2Error, match="identity differs"):
        collector.review_candidate(candidate)

    candidate, helper, _keys = valid_candidate()
    candidate["candidate_payload_sha256"] = "0" * 64
    with pytest.raises(collector.CandidateV2Error, match="payload SHA"):
        collector.review_candidate(candidate)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("returncode", False),
        ("exec_command_attempt_count", True),
        ("stdin_write_attempt_count", True),
    ],
)
def test_root_helper_integer_metadata_rejects_bool_even_after_rehash(
    field: str,
    value: object,
) -> None:
    candidate, _helper, _keys = valid_candidate()
    root = candidate["root_helper"]
    assert isinstance(root, dict)
    root[field] = value
    rehash(candidate)
    with pytest.raises(collector.CandidateV2Error, match="metadata type"):
        collector.review_candidate(candidate)


@pytest.mark.parametrize("value", [105_288.0, True])
def test_controller_python_bytes_requires_exact_integer_type_after_rehash(value: object) -> None:
    candidate, _helper, _keys = valid_candidate()
    controller = candidate["controller"]
    assert isinstance(controller, dict)
    controller["python_bytes"] = value
    rehash(candidate)
    with pytest.raises(collector.CandidateV2Error, match="controller metadata type"):
        collector.review_candidate(candidate)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("direct_child_cleanup_performed", 0),
        ("direct_child_cleanup_performed", 0.0),
        ("preexisting_process_control_performed", 0),
        ("preexisting_process_control_performed", 0.0),
    ],
)
def test_process_control_flags_require_exact_false_after_rehash(
    field: str,
    value: object,
) -> None:
    candidate, _helper, _keys = valid_candidate()
    root = candidate["root_helper"]
    assert isinstance(root, dict)
    root[field] = value
    rehash(candidate)
    with pytest.raises(collector.CandidateV2Error, match="process-control metadata"):
        collector.review_candidate(candidate)


def test_plain_json_tree_rejects_value_and_container_subclasses_after_rehash() -> None:
    class StringSubclass(str):
        pass

    candidate, _helper, _keys = valid_candidate()
    root = candidate["root_helper"]
    assert isinstance(root, dict)
    root["command_sha256"] = StringSubclass(root["command_sha256"])
    rehash(candidate)
    with pytest.raises(collector.CandidateV2Error, match="candidate value type"):
        collector.review_candidate(candidate)

    candidate, _helper, _keys = valid_candidate()
    controller = candidate["controller"]
    assert isinstance(controller, dict)
    controller["flags"] = list(controller["flags"])

    class ListSubclass(list):
        pass

    controller["flags"] = ListSubclass(controller["flags"])
    rehash(candidate)
    with pytest.raises(collector.CandidateV2Error, match="candidate value type"):
        collector.review_candidate(candidate)


class FakeChannel:
    def __init__(
        self,
        returncode: object = 0,
        *,
        block: threading.Event | None = None,
        close_error: bool = False,
    ) -> None:
        self.returncode = returncode
        self.block = block
        self.close_error = close_error
        self.closed = False

    def recv_exit_status(self) -> object:
        if self.block is not None:
            self.block.wait(5)
        return self.returncode

    def close(self) -> None:
        self.closed = True
        if self.block is not None:
            self.block.set()
        if self.close_error:
            raise OSError("attacker-controlled-command-channel-close-detail")


class FakeStream:
    def __init__(
        self,
        raw: bytes,
        *,
        channel: FakeChannel | None = None,
        read_error: bool = False,
        close_error: bool = False,
        block: threading.Event | None = None,
    ) -> None:
        self.raw = raw
        self.channel = channel
        self.read_error = read_error
        self.close_error = close_error
        self.block = block
        self.closed = False
        self.read_sizes: list[int] = []

    def read(self, size: int) -> bytes:
        self.read_sizes.append(size)
        if self.block is not None:
            self.block.wait(5)
        if self.read_error:
            raise OSError("attacker-controlled-read-detail")
        return self.raw[:size]

    def close(self) -> None:
        self.closed = True
        if self.block is not None:
            self.block.set()
        if self.close_error:
            raise OSError("attacker-controlled-close-detail")


class FakeStdin(FakeStream):
    def __init__(
        self,
        *,
        write_error: bool = False,
        flush_error: bool = False,
        close_error: bool = False,
        write_result: object = None,
    ) -> None:
        super().__init__(b"", close_error=close_error)
        self.write_error = write_error
        self.flush_error = flush_error
        self.write_result = write_result
        self.writes: list[bytes] = []
        self.flushes = 0

    def write(self, value: object) -> object:
        self.writes.append(bytes(value))
        if self.write_error:
            raise OSError("attacker-controlled-write-detail")
        return self.write_result

    def flush(self) -> None:
        self.flushes += 1
        if self.flush_error:
            raise OSError("attacker-controlled-flush-detail")


class FakeHPC:
    def __init__(self, returned: object, *, exec_error: bool = False) -> None:
        self.returned = returned
        self.exec_error = exec_error
        self.calls: list[tuple[str, int]] = []

    def exec_command(self, command: str, timeout: int) -> object:
        self.calls.append((command, timeout))
        if self.exec_error:
            raise RuntimeError("attacker-controlled-exec-detail")
        return self.returned


def execution_fixture(
    stdout_raw: bytes,
    stderr_raw: bytes = b"",
    *,
    returncode: object = 0,
    stdin: FakeStdin | None = None,
) -> tuple[FakeHPC, FakeStdin, FakeStream, FakeStream]:
    channel = FakeChannel(returncode)
    stdin = FakeStdin() if stdin is None else stdin
    stdin.channel = channel
    stdout = FakeStream(stdout_raw, channel=channel)
    stderr = FakeStream(stderr_raw, channel=channel)
    return FakeHPC((stdin, stdout, stderr)), stdin, stdout, stderr


def test_single_exec_single_write_bounded_reads_and_secret_wipe() -> None:
    helper, _keys = helper_value()
    hpc, stdin, stdout, stderr = execution_fixture(helper_stdout(helper))
    secret = bytearray(b"one-use-secret")
    attempts = {"exec_command_attempt_count": 0, "stdin_write_attempt_count": 0}
    observed = collector.execute_single_root_helper(hpc, secret, attempts=attempts)
    assert observed == (helper_stdout(helper), b"", 0)
    assert hpc.calls == [(collector.EXPECTED_COMMAND, collector.COMMAND_TIMEOUT_SECONDS)]
    assert stdin.writes == [b"one-use-secret\n"]
    assert stdin.flushes == 1
    assert secret == bytearray()
    assert attempts == {"exec_command_attempt_count": 1, "stdin_write_attempt_count": 1}
    assert stdout.read_sizes == [collector.MAX_HELPER_STDOUT_BYTES + 1]
    assert stderr.read_sizes == [collector.MAX_HELPER_STDERR_BYTES + 1]
    assert stdin.closed and stdout.closed and stderr.closed


@pytest.mark.parametrize("encoding", ["raw", "base64", "sha256"])
def test_secret_reflection_in_any_supported_encoding_is_fully_rejected(encoding: str) -> None:
    secret_text = b"not-for-output"
    reflected = {
        "raw": secret_text,
        "base64": base64.b64encode(secret_text),
        "sha256": hashlib.sha256(secret_text).hexdigest().encode("ascii"),
    }[encoding]
    hpc, stdin, stdout, stderr = execution_fixture(b'{"x":"' + reflected + b'"}\n')
    secret = bytearray(secret_text)
    with pytest.raises(collector.CandidateV2Error, match="secret reflection detected"):
        collector.execute_single_root_helper(hpc, secret)
    assert secret == bytearray()
    assert stdin.closed and stdout.closed and stderr.closed


@pytest.mark.parametrize(
    "returned,exec_error,expected_exec,expected_write",
    [
        (None, True, 1, 0),
        (None, False, 1, 0),
        ((FakeStdin(), FakeStream(b"")), False, 1, 0),
    ],
)
def test_exec_exception_or_bad_tuple_never_writes_secret(
    returned: object,
    exec_error: bool,
    expected_exec: int,
    expected_write: int,
) -> None:
    hpc = FakeHPC(returned, exec_error=exec_error)
    secret = bytearray(b"secret")
    attempts = {"exec_command_attempt_count": 0, "stdin_write_attempt_count": 0}
    with pytest.raises(collector.CandidateV2Error):
        collector.execute_single_root_helper(hpc, secret, attempts=attempts)
    assert secret == bytearray()
    assert attempts["exec_command_attempt_count"] == expected_exec
    assert attempts["stdin_write_attempt_count"] == expected_write


@pytest.mark.parametrize(
    "stdin",
    [
        FakeStdin(write_error=True),
        FakeStdin(flush_error=True),
        FakeStdin(write_result=1),
        FakeStdin(close_error=True),
        FakeStdin(write_error=True, close_error=True),
        FakeStdin(flush_error=True, close_error=True),
    ],
)
def test_input_and_combined_close_failures_fail_closed_and_never_retry(stdin: FakeStdin) -> None:
    hpc, _stdin, stdout, stderr = execution_fixture(b"{}\n", stdin=stdin)
    secret = bytearray(b"secret")
    attempts = {"exec_command_attempt_count": 0, "stdin_write_attempt_count": 0}
    with pytest.raises(collector.CandidateV2Error):
        collector.execute_single_root_helper(hpc, secret, attempts=attempts)
    assert len(hpc.calls) == 1
    assert len(stdin.writes) == 1
    assert secret == bytearray()
    assert attempts == {"exec_command_attempt_count": 1, "stdin_write_attempt_count": 1}
    assert stdout.closed and stderr.closed


def test_combined_write_and_close_failure_reports_close_failure_not_prior_error() -> None:
    stdin = FakeStdin(write_error=True, close_error=True)
    hpc, _stdin, stdout, stderr = execution_fixture(b"{}\n", stdin=stdin)
    with pytest.raises(collector.CandidateV2Error, match="could not be closed"):
        collector.execute_single_root_helper(hpc, bytearray(b"secret"))
    assert len(hpc.calls) == 1
    assert len(stdin.writes) == 1
    assert stdout.closed and stderr.closed


def test_stream_alias_bool_status_and_success_close_failure_are_rejected() -> None:
    same = FakeStream(b"{}\n", channel=FakeChannel())
    hpc = FakeHPC((FakeStdin(), same, same))
    with pytest.raises(collector.CandidateV2Error, match="streams alias"):
        collector.execute_single_root_helper(hpc, bytearray(b"secret"))

    stdin = FakeStdin()
    stdin.channel = FakeChannel(0)
    output_channel = FakeChannel(0)
    stdout = FakeStream(b"{}\n", channel=output_channel)
    stderr = FakeStream(b"", channel=output_channel)
    hpc = FakeHPC((stdin, stdout, stderr))
    attempts = {"exec_command_attempt_count": 0, "stdin_write_attempt_count": 0}
    with pytest.raises(collector.CandidateV2Error, match="channel identity"):
        collector.execute_single_root_helper(hpc, bytearray(b"secret"), attempts=attempts)
    assert attempts["stdin_write_attempt_count"] == 0

    hpc, _stdin, _stdout, _stderr = execution_fixture(b"{}\n", returncode=True)
    with pytest.raises(collector.CandidateV2Error, match="exit status"):
        collector.execute_single_root_helper(hpc, bytearray(b"secret"))

    channel = FakeChannel(0)
    stdin = FakeStdin()
    stdin.channel = channel
    stdout = FakeStream(b"{}\n", channel=channel, close_error=True)
    stderr = FakeStream(b"", channel=channel)
    hpc = FakeHPC((stdin, stdout, stderr))
    with pytest.raises(collector.CandidateV2Error, match="could not be closed"):
        collector.execute_single_root_helper(hpc, bytearray(b"secret"))


def test_concurrent_read_deadline_closes_both_streams_without_retry() -> None:
    blocker = threading.Event()
    channel = FakeChannel(0)
    stdin = FakeStdin()
    stdin.channel = channel
    stdout = FakeStream(b"", channel=channel, block=blocker)
    stderr = FakeStream(b"", channel=channel, block=blocker)
    hpc = FakeHPC((stdin, stdout, stderr))
    with pytest.raises(collector.CandidateV2Error, match="deadline"):
        collector.execute_single_root_helper(
            hpc,
            bytearray(b"secret"),
            deadline_seconds=0.01,
        )
    assert len(hpc.calls) == 1
    assert stdout.closed and stderr.closed


def test_deadline_close_failures_are_not_swallowed_by_later_cleanup() -> None:
    blocker = threading.Event()
    channel = FakeChannel(0)
    stdin = FakeStdin()
    stdin.channel = channel
    stdout = FakeStream(b"", channel=channel, block=blocker, close_error=True)
    stderr = FakeStream(b"", channel=channel, block=blocker)
    hpc = FakeHPC((stdin, stdout, stderr))
    with pytest.raises(collector.CandidateV2Error, match="files could not be closed"):
        collector.execute_single_root_helper(
            hpc,
            bytearray(b"secret"),
            deadline_seconds=0.01,
        )

    status_blocker = threading.Event()
    channel = FakeChannel(0, block=status_blocker, close_error=True)
    stdin = FakeStdin()
    stdin.channel = channel
    stdout = FakeStream(b"{}\n", channel=channel)
    stderr = FakeStream(b"", channel=channel)
    hpc = FakeHPC((stdin, stdout, stderr))
    with pytest.raises(collector.CandidateV2Error, match="command channel could not be closed"):
        collector.execute_single_root_helper(
            hpc,
            bytearray(b"secret"),
            deadline_seconds=0.01,
        )


def test_secret_reader_rejects_unsafe_values_and_purge_removes_both(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(collector.os, "environ", {})
    for value in (None, "", "x\n", "x\r", "x\x00", "x" * 4097):
        monkeypatch.delenv(collector.SECRET_ENV, raising=False)
        if value is not None:
            monkeypatch.setenv(collector.SECRET_ENV, value)
        with pytest.raises(collector.CandidateV2Error, match="absent or unsafe"):
            collector._read_hpc_secret()
    monkeypatch.setenv("GPU2_PASSWORD", "gateway")
    monkeypatch.setenv("HPC_PASSWORD", "hpc")
    secret = collector._read_hpc_secret()
    assert type(secret) is bytearray and secret == bytearray(b"hpc")
    collector._purge_secret_environment()
    assert "GPU2_PASSWORD" not in __import__("os").environ
    assert "HPC_PASSWORD" not in __import__("os").environ
    collector._wipe_secret(secret)
    assert secret == bytearray()


def test_outer_identity_and_object_swap_stop_before_exec() -> None:
    class V1:
        @staticmethod
        def _observe_outer_host_keys(_session: object) -> dict[str, str]:
            return dict(collector.OUTER_HOST_KEY_SHA256)

    hpc = SimpleNamespace(exec_command=lambda *_args, **_kwargs: None)
    session = SimpleNamespace(gateway=object(), hpc=hpc)
    assert collector._observe_outer(V1, session) == collector.OUTER_HOST_KEY_SHA256

    class SwappingV1:
        @staticmethod
        def _observe_outer_host_keys(value: object) -> dict[str, str]:
            value.hpc = SimpleNamespace(exec_command=lambda *_args, **_kwargs: None)
            return dict(collector.OUTER_HOST_KEY_SHA256)

    with pytest.raises(collector.CandidateV2Error, match="object changed"):
        collector._observe_outer(SwappingV1, session)


def test_run_rechecks_exact_hpc_object_after_secret_purge_before_exec(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    class Session:
        def __init__(self) -> None:
            self.gateway = object()
            self.hpc = SimpleNamespace(exec_command=lambda *_args, **_kwargs: None)

        def __enter__(self) -> Session:
            return self

    session_holder: list[Session] = []

    def session_type() -> Session:
        value = Session()
        session_holder.append(value)
        return value

    class V1:
        @staticmethod
        def _observe_outer_host_keys(_session: object) -> dict[str, str]:
            return dict(collector.OUTER_HOST_KEY_SHA256)

    transport = SimpleNamespace(
        _close_session_best_effort=lambda *_args: None,
        _release_active_transport_seal=lambda: None,
    )
    monkeypatch.setattr(collector, "_stable_file", lambda *_args, **_kwargs: b"")
    monkeypatch.setattr(collector, "_verify_embedded_contract", lambda: None)
    monkeypatch.setattr(
        collector,
        "_load_collection_runtime",
        lambda: (V1, transport, session_type),
    )
    monkeypatch.setattr(collector, "_read_hpc_secret", lambda: bytearray(b"secret"))

    def swap_during_purge() -> None:
        if session_holder:
            session_holder[0].hpc = SimpleNamespace(exec_command=lambda *_args, **_kwargs: None)

    monkeypatch.setattr(collector, "_purge_secret_environment", swap_during_purge)
    monkeypatch.setattr(
        collector,
        "execute_single_root_helper",
        lambda *_args, **_kwargs: pytest.fail("swapped HPC object reached exec"),
    )
    assert collector.run(["--collect", "--expected-collector-sha256", "c" * 64]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["reason"] == "reviewed outer transport object changed"
    assert payload["exec_command_attempt_count"] == 0


def test_run_orders_session_and_outer_pin_before_secret_read_and_purges_before_exec(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    candidate, helper, _keys = valid_candidate()
    events: list[str] = []

    class Session:
        def __init__(self) -> None:
            events.append("construct")
            self.gateway = object()
            self.hpc = SimpleNamespace(exec_command=lambda *_args, **_kwargs: None)

        def __enter__(self) -> Session:
            events.append("enter")
            return self

    class V1:
        @staticmethod
        def _observe_outer_host_keys(_session: object) -> dict[str, str]:
            events.append("outer")
            return dict(collector.OUTER_HOST_KEY_SHA256)

    transport = SimpleNamespace(
        _close_session_best_effort=lambda _session, _failure: events.append("close"),
        _release_active_transport_seal=lambda: events.append("release"),
    )
    monkeypatch.setattr(collector, "_stable_file", lambda *_args, **_kwargs: b"")
    monkeypatch.setattr(collector, "_verify_embedded_contract", lambda: None)
    monkeypatch.setattr(collector, "_load_collection_runtime", lambda: (V1, transport, Session))

    def read_secret() -> bytearray:
        events.append("read_secret")
        return bytearray(b"secret")

    def purge() -> None:
        events.append("purge")

    def execute(_hpc: object, secret: bytearray, **kwargs: object) -> tuple[bytes, bytes, int]:
        events.append("exec")
        assert events.index("purge") < events.index("exec")
        attempts = kwargs["attempts"]
        attempts.update(exec_command_attempt_count=1, stdin_write_attempt_count=1)  # type: ignore[union-attr]
        collector._wipe_secret(secret)
        return helper_stdout(helper), b"", 0

    monkeypatch.setattr(collector, "_read_hpc_secret", read_secret)
    monkeypatch.setattr(collector, "_purge_secret_environment", purge)
    monkeypatch.setattr(collector, "execute_single_root_helper", execute)
    monkeypatch.setattr(collector, "build_candidate", lambda **_kwargs: candidate)
    monkeypatch.setattr(collector, "review_candidate", lambda *_args, **_kwargs: {})
    assert collector.run(["--collect", "--expected-collector-sha256", "c" * 64]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out)["schema"] == collector.SCHEMA
    assert events[:6] == ["construct", "enter", "outer", "read_secret", "purge", "exec"]
    assert events[-2:] == ["close", "release"]


def test_transport_close_failure_suppresses_candidate_and_leaks_no_exception_detail(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    events: list[str] = []

    class Session:
        gateway = object()
        hpc = object()

        def __enter__(self) -> Session:
            return self

    class V1:
        @staticmethod
        def _observe_outer_host_keys(_session: object) -> dict[str, str]:
            return dict(collector.OUTER_HOST_KEY_SHA256)

    def bad_close(_session: object, _failure: object) -> None:
        raise RuntimeError("attacker-controlled-close-detail")

    transport = SimpleNamespace(
        _close_session_best_effort=bad_close,
        _release_active_transport_seal=lambda: events.append("release"),
    )
    monkeypatch.setattr(collector, "_stable_file", lambda *_args, **_kwargs: b"")
    monkeypatch.setattr(collector, "_verify_embedded_contract", lambda: None)
    monkeypatch.setattr(collector, "_load_collection_runtime", lambda: (V1, transport, Session))
    monkeypatch.setattr(collector, "_read_hpc_secret", lambda: bytearray(b"secret"))
    monkeypatch.setattr(collector, "_purge_secret_environment", lambda: None)
    monkeypatch.setattr(
        collector,
        "execute_single_root_helper",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("secret-detail")),
    )
    assert collector.run(["--collect", "--expected-collector-sha256", "c" * 64]) == 2
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "secret-detail" not in captured.out
    assert "attacker-controlled" not in captured.out
    payload = json.loads(captured.out)
    assert payload["reason"] == "read-only transport could not be closed"
    assert payload["reviewed_inventory_written"] is False
    assert events == ["release"]


def test_candidate_file_requires_one_canonical_stdout_line(tmp_path: Path) -> None:
    candidate, _helper, _keys = valid_candidate()
    path = tmp_path / "candidate.json"
    path.write_bytes(collector._canonical_bytes(candidate) + b"\n")
    assert collector._load_candidate_file(path) == candidate
    path.write_bytes(json.dumps(candidate, indent=2).encode() + b"\n")
    with pytest.raises(collector.CandidateV2Error, match="canonical"):
        collector._load_candidate_file(path)


def test_build_rejects_nonzero_bool_status_and_outer_pin_mismatch() -> None:
    helper, _keys = helper_value()
    for status in (True, 1, -1):
        with pytest.raises(collector.CandidateV2Error, match="finish cleanly"):
            collector.build_candidate(
                collector_sha256="c" * 64,
                collected_at_utc="2026-09-11T00:00:00Z",
                observed_outer=collector.OUTER_HOST_KEY_SHA256,
                helper_stdout=helper_stdout(helper),
                helper_stderr=b"",
                returncode=status,
            )
    with pytest.raises(collector.CandidateV2Error, match="outer transport"):
        collector.build_candidate(
            collector_sha256="c" * 64,
            collected_at_utc="2026-09-11T00:00:00Z",
            observed_outer={"gateway": "0" * 64, "hpc": "1" * 64},
            helper_stdout=helper_stdout(helper),
            helper_stderr=b"",
            returncode=0,
        )


def test_timestamp_requires_timezone_and_review_rejects_old_time() -> None:
    with pytest.raises(collector.CandidateV2Error, match="timestamp"):
        collector._timestamp(datetime(2026, 9, 11))
    assert collector._timestamp(datetime(2026, 9, 11, tzinfo=UTC)) == "2026-09-11T00:00:00Z"
    candidate, _helper, _keys = valid_candidate()
    candidate["collected_at_utc"] = "2025-09-11T00:00:00Z"
    rehash(candidate)
    with pytest.raises(collector.CandidateV2Error, match="timestamp"):
        collector.review_candidate(candidate)


def test_no_formal_inventory_writer_or_scientific_action_surface_exists() -> None:
    assert not hasattr(collector, "write_reviewed_inventory")
    assert not hasattr(collector, "launch")
    parser = collector._parser()
    option_strings = {option for action in parser._actions for option in action.option_strings}
    assert option_strings == {
        "-h",
        "--help",
        "--collect",
        "--review-candidate",
        "--expected-collector-sha256",
    }


def test_invalid_cli_is_also_one_stdout_only_blocked_record(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert collector.run(["--collect", "--review-candidate", "x"]) == 2
    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out)["reason"] == "command-line arguments differ"


def test_helper_command_count_matches_exact_two_round_inventory() -> None:
    assert collector.EXPECTED_HELPER_COMMAND_COUNT == 2 * (4 + 4 * len(collector.NODES))


@pytest.mark.parametrize("mask", range(16))
def test_hashed_and_plain_host_membership_property(mask: int) -> None:
    hashed = {node for index, node in enumerate(collector.NODES) if mask & (1 << index)}
    candidate, _helper, _keys = valid_candidate(hashed_nodes=hashed)
    reviewed = collector.review_candidate(candidate)
    assert [record["node"] for record in reviewed["nodes"]] == list(collector.NODES)


def test_v1_parser_dependency_is_exactly_pinned_and_unchanged() -> None:
    assert hashlib.sha256(collector.V1_COLLECTOR_PATH.read_bytes()).hexdigest() == (
        collector.V1_COLLECTOR_SHA256
    )


def test_review_does_not_mutate_candidate() -> None:
    candidate, _helper, _keys = valid_candidate()
    before = copy.deepcopy(candidate)
    collector.review_candidate(candidate)
    assert candidate == before
