from __future__ import annotations

import base64
import hashlib
import hmac
import json
import stat
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

REVISION = Path(__file__).resolve().parents[1] / "scripts/revision"
if str(REVISION) not in sys.path:
    sys.path.insert(0, str(REVISION))

import collect_hpc_internal_hostkey_candidates as collector  # noqa: E402

REAL_OUTER_OBSERVER = collector._observe_outer_host_keys


@pytest.fixture(autouse=True)
def _reviewed_outer_transport(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        collector,
        "_observe_outer_host_keys",
        lambda _session: dict(collector.OUTER_HOST_KEY_SHA256),
    )


def public_key(seed: int) -> str:
    algorithm = collector.ALGORITHM.encode("ascii")
    blob = (
        len(algorithm).to_bytes(4, "big") + algorithm + (32).to_bytes(4, "big") + bytes([seed]) * 32
    )
    return collector.ALGORITHM + " " + base64.b64encode(blob).decode("ascii")


def hashed_host(node: str, seed: int) -> str:
    salt = bytes([seed]) * 20
    digest = hmac.new(salt, node.encode("ascii"), hashlib.sha1).digest()
    return "|1|" + base64.b64encode(salt).decode() + "|" + base64.b64encode(digest).decode()


class FakeSession:
    def __init__(
        self, outputs: dict[str, list[str]], *, failing_command: str | None = None
    ) -> None:
        self.outputs = {key: list(values) for key, values in outputs.items()}
        self.failing_command = failing_command
        self.seen: list[str] = []

    def login(self, command: str, timeout: int) -> SimpleNamespace:
        assert timeout == 45
        self.seen.append(command)
        if command == self.failing_command:
            return SimpleNamespace(stdout="", stderr="failure", returncode=1)
        values = self.outputs.get(command)
        if not values:
            raise AssertionError(f"unexpected or exhausted command: {command}")
        return SimpleNamespace(stdout=values.pop(0), stderr="", returncode=0)


def observation_outputs(
    *,
    hashed_nodes: set[str] | None = None,
    duplicate_node: str | None = None,
    duplicate_key_node: str | None = None,
    algorithm_conflict_node: str | None = None,
    second_content_suffix: str = "",
) -> tuple[dict[str, list[str]], str, dict[str, str]]:
    hashed_nodes = hashed_nodes or set()
    keys = {node: public_key(index) for index, node in enumerate(collector.NODES, 1)}
    if duplicate_key_node is not None:
        keys[duplicate_key_node] = keys[collector.NODES[0]]
    lines = []
    lines_by_node = {}
    for index, node in enumerate(collector.NODES, 1):
        host = hashed_host(node, index) if node in hashed_nodes else node
        line = f"{host} {keys[node]} audited-{node}"
        lines.append(line)
        lines_by_node[node] = line
        if node == duplicate_node:
            lines.append(line)
    content1 = "\n".join(lines) + "\n"
    content2 = content1 + second_content_suffix

    def identity_outputs(content: str) -> tuple[str, str]:
        mode = stat.S_IFREG | 0o600
        stat_text = f"1048576|991|{len(content.encode())}|1789000000|{mode:x}|0|0\n"
        digest = hashlib.sha256(content.encode()).hexdigest()
        sha_text = f"{digest}  {collector.KNOWN_HOSTS}\n"
        return stat_text, sha_text

    stat1, sha1 = identity_outputs(content1)
    stat2, sha2 = identity_outputs(content2)
    commands = collector._REVIEWED_COMMANDS
    outputs: dict[str, list[str]] = {
        commands["known_hosts_stat"]: [stat1, stat1, stat2, stat2],
        commands["known_hosts_sha256"]: [sha1, sha2],
        commands["known_hosts_cat"]: [content1, content2],
    }
    for node in collector.NODES:
        keyscan = f"{node} {keys[node]}\n"
        if node == algorithm_conflict_node:
            keyscan = f"{node} ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQC\n"
        outputs[commands[f"{node}:ssh_keygen"]] = [
            f"# Host {node} found: line 1\n{lines_by_node[node]}\n"
        ] * 2
        outputs[commands[f"{node}:keyscan"]] = [keyscan] * 2
        outputs[commands[f"{node}:hostname"]] = [f"{node}\n"] * 2
        outputs[commands[f"{node}:system_public_key"]] = [f"{keys[node]} root@{node}\n"] * 2
    return outputs, content1, keys


def collect_valid(**kwargs: object) -> tuple[dict[str, object], FakeSession, dict[str, str]]:
    outputs, _content, keys = observation_outputs(**kwargs)
    session = FakeSession(outputs)
    candidate = collector.collect_candidate(
        session,
        collector_sha256="c" * 64,
        now=lambda: datetime(2026, 9, 11, 0, 0, tzinfo=UTC),
    )
    return candidate, session, keys


def rehash(candidate: dict[str, object]) -> None:
    body = dict(candidate)
    body.pop("candidate_payload_sha256", None)
    candidate["candidate_payload_sha256"] = hashlib.sha256(
        collector._canonical_bytes(body)
    ).hexdigest()


def decode_field(value: str) -> str:
    return base64.b64decode(value, validate=True).decode("utf-8")


def encode_field(value: str) -> str:
    return base64.b64encode(value.encode()).decode()


def test_default_mode_is_local_only(capsys: pytest.CaptureFixture[str]) -> None:
    assert collector.run([]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    payload = json.loads(captured.out)
    assert payload == {
        "connection_opened": False,
        "event": "hpc_internal_hostkey_candidate_local_plan",
        "remote_mutation_performed": False,
        "reviewed_inventory_written": False,
        "scientific_use": False,
    }


def test_reviewed_command_surface_is_closed_and_read_only() -> None:
    collector.validate_reviewed_commands()
    commands = collector.reviewed_commands()
    assert set(commands) == set(collector._REVIEWED_COMMANDS)
    assert len(commands) == 31
    for command in commands.values():
        assert command.startswith("/usr/bin/sudo -n /usr/bin/env -i ")
        assert "PATH=/usr/bin:/bin LC_ALL=C LANG=C" in command
        assert all(fragment not in command for fragment in collector._FORBIDDEN_COMMAND_FRAGMENTS)
    internal = [
        value
        for key, value in commands.items()
        if key.endswith(":hostname") or key.endswith(":system_public_key")
    ]
    assert all("StrictHostKeyChecking=yes" in value for value in internal)
    assert all("UserKnownHostsFile=/root/.ssh/known_hosts" in value for value in internal)
    assert all("UpdateHostKeys=no" in value for value in internal)
    assert all("PasswordAuthentication=no" in value for value in internal)
    assert all("KbdInteractiveAuthentication=no" in value for value in internal)
    assert all("IdentitiesOnly=yes" in value for value in internal)
    assert all("VerifyHostKeyDNS=no" in value for value in internal)
    assert all("CanonicalizeHostname=no" in value for value in internal)
    assert all("ClearAllForwardings=yes" in value for value in internal)
    assert all("PermitLocalCommand=no" in value for value in internal)
    assert all("ForwardAgent=no" in value for value in internal)
    assert all("ConnectTimeout=10" in value for value in internal)
    assert all("ConnectionAttempts=1" in value for value in internal)
    assert all(" /usr/bin/ssh -n -T -F /dev/null " in value for value in internal)
    assert all(
        " /usr/bin/ssh-keyscan -T 10 -t ed25519 " in commands[f"{node}:keyscan"]
        for node in collector.NODES
    )


def test_unreviewed_remote_command_is_rejected_before_session_use() -> None:
    session = FakeSession({})
    with pytest.raises(collector.CandidateError, match="unreviewed remote command"):
        collector._run_allowed(session, "/usr/bin/touch /tmp/x", "bad")
    assert session.seen == []


def test_actual_outer_transport_observer_requires_active_exact_ed25519(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    blobs = {"gateway": b"gateway-key-blob", "hpc": b"hpc-key-blob"}
    expected = {label: hashlib.sha256(blob).hexdigest() for label, blob in blobs.items()}
    monkeypatch.setattr(collector, "OUTER_HOST_KEY_SHA256", expected)

    class Key:
        def __init__(self, blob: bytes) -> None:
            self.blob = blob

        def get_name(self) -> str:
            return collector.OUTER_HOST_KEY_TYPE

        def asbytes(self) -> bytes:
            return self.blob

    class Transport:
        def __init__(self, blob: bytes, active: bool = True) -> None:
            self.key = Key(blob)
            self.active = active

        def get_remote_server_key(self) -> Key:
            return self.key

        def is_active(self) -> bool:
            return self.active

    class Client:
        def __init__(self, blob: bytes, active: bool = True) -> None:
            self.transport = Transport(blob, active)

        def get_transport(self) -> Transport:
            return self.transport

    session = SimpleNamespace(
        gateway=Client(blobs["gateway"]),
        hpc=Client(blobs["hpc"]),
    )
    assert REAL_OUTER_OBSERVER(session) == expected
    session.hpc.transport.active = False
    with pytest.raises(collector.CandidateError, match="outer hpc transport identity differs"):
        REAL_OUTER_OBSERVER(session)


def test_outer_transport_mismatch_stops_before_remote_commands() -> None:
    outputs, _content, _keys = observation_outputs()
    session = FakeSession(outputs)
    with pytest.raises(collector.CandidateError, match="outer transport identity"):
        collector.collect_candidate(
            session,
            collector_sha256="c" * 64,
            now=lambda: datetime(2026, 9, 11, tzinfo=UTC),
            outer_observer=lambda _session: {"gateway": "0" * 64, "hpc": "1" * 64},
        )
    assert session.seen == []


def test_transport_root_checks_returned_session_after_dispatcher_unload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = f"""
EXPECTED_TRANSPORT_HOST_KEY_TYPE = {collector.OUTER_HOST_KEY_TYPE!r}
EXPECTED_TRANSPORT_HOST_KEY_SHA256 = {collector.OUTER_HOST_KEY_SHA256!r}

def verify_controller_environment():
    return None

def _release_active_transport_seal():
    return None

def load_reviewed_session():
    class Session:
        def __init__(self):
            return None
    Session.__module__ = '_reviewed_stage1_dispatcher'
    return Session
""".encode()
    monkeypatch.setattr(collector, "_stable_file", lambda *_args, **_kwargs: source)
    sys.modules.pop("_reviewed_stage1_dispatcher", None)
    _transport, session_type = collector._load_transport_root()
    assert session_type.__module__ == "_reviewed_stage1_dispatcher"
    assert "_reviewed_stage1_dispatcher" not in sys.modules


def test_valid_two_round_candidate_and_review() -> None:
    candidate, session, keys = collect_valid()
    assert len(session.seen) == 64
    assert set(session.seen) == collector._REVIEWED_COMMAND_SET
    assert candidate["human_review_approved"] is False
    assert candidate["remote_mutation_performed"] is False
    review = collector.review_candidate(candidate)
    assert review["human_review_approved"] is False
    assert review["reviewed_inventory_written"] is False
    assert review["known_hosts"]["bytes"] > 0
    by_node = {item["node"]: item for item in review["nodes"]}
    for node in collector.NODES:
        parsed = collector._parse_public_key_line(keys[node], node, known_hosts=False)
        assert by_node[node]["public_key"] == keys[node]
        assert by_node[node]["fingerprint_sha256"] == parsed.fingerprint_sha256


def test_hashed_known_hosts_entry_is_supported_and_proved() -> None:
    candidate, _session, _keys = collect_valid(hashed_nodes={"node003", "node006"})
    review = collector.review_candidate(candidate)
    assert [item["node"] for item in review["nodes"]] == list(collector.NODES)


def test_wrong_hashed_hostname_is_not_accepted() -> None:
    candidate, _session, _keys = collect_valid(hashed_nodes={"node003"})
    known = candidate["rounds"][0]["known_hosts"]
    content = decode_field(known["content_b64"])
    content = content.replace(hashed_host("node003", 3), hashed_host("node007", 3))
    known["content_b64"] = encode_field(content)
    digest = hashlib.sha256(content.encode()).hexdigest()
    known["sha256_stdout_b64"] = encode_field(f"{digest}  {collector.KNOWN_HOSTS}\n")
    stat_text = decode_field(known["stat_before_stdout_b64"])
    fields = stat_text.strip().split("|")
    fields[2] = str(len(content.encode()))
    known["stat_before_stdout_b64"] = encode_field("|".join(fields) + "\n")
    known["stat_after_stdout_b64"] = known["stat_before_stdout_b64"]
    rehash(candidate)
    with pytest.raises(collector.CandidateError, match="one unique key for node003"):
        collector.review_candidate(candidate)


def test_duplicate_known_hosts_entry_is_rejected() -> None:
    outputs, _content, _keys = observation_outputs(duplicate_node="node004")
    session = FakeSession(outputs)
    with pytest.raises(collector.CandidateError, match="one unique key for node004"):
        collector.collect_candidate(
            session,
            collector_sha256="c" * 64,
            now=lambda: datetime(2026, 9, 11, tzinfo=UTC),
        )
    assert session.seen == [
        collector._REVIEWED_COMMANDS["known_hosts_stat"],
        collector._REVIEWED_COMMANDS["known_hosts_sha256"],
        collector._REVIEWED_COMMANDS["known_hosts_cat"],
    ]


def test_unsafe_known_hosts_stat_stops_before_read_or_strict_ssh() -> None:
    outputs, _content, _keys = observation_outputs()
    stat_command = collector._REVIEWED_COMMANDS["known_hosts_stat"]
    unsafe_mode = stat.S_IFLNK | 0o777
    outputs[stat_command][0] = f"1048576|991|100|1789000000|{unsafe_mode:x}|0|0\n"
    session = FakeSession(outputs)
    with pytest.raises(collector.CandidateError, match="identity is unsafe"):
        collector.collect_candidate(
            session,
            collector_sha256="c" * 64,
            now=lambda: datetime(2026, 9, 11, tzinfo=UTC),
        )
    assert session.seen == [stat_command]


@pytest.mark.parametrize("permissions", [0o620, 0o602])
def test_group_or_world_writable_known_hosts_is_rejected(permissions: int) -> None:
    outputs, _content, _keys = observation_outputs()
    stat_command = collector._REVIEWED_COMMANDS["known_hosts_stat"]
    fields = outputs[stat_command][0].strip().split("|")
    fields[4] = format(stat.S_IFREG | permissions, "x")
    unsafe = "|".join(fields) + "\n"
    outputs[stat_command] = [unsafe] * 4
    session = FakeSession(outputs)
    with pytest.raises(collector.CandidateError, match="identity is unsafe"):
        collector.collect_candidate(
            session,
            collector_sha256="c" * 64,
            now=lambda: datetime(2026, 9, 11, tzinfo=UTC),
        )
    assert session.seen == [stat_command]


def test_known_hosts_hash_mismatch_stops_before_any_node_command() -> None:
    outputs, _content, _keys = observation_outputs()
    sha_command = collector._REVIEWED_COMMANDS["known_hosts_sha256"]
    outputs[sha_command][0] = f"{'0' * 64}  {collector.KNOWN_HOSTS}\n"
    session = FakeSession(outputs)
    with pytest.raises(collector.CandidateError, match="do not match the pre-SSH identity"):
        collector.collect_candidate(
            session,
            collector_sha256="c" * 64,
            now=lambda: datetime(2026, 9, 11, tzinfo=UTC),
        )
    assert session.seen == [
        collector._REVIEWED_COMMANDS["known_hosts_stat"],
        sha_command,
        collector._REVIEWED_COMMANDS["known_hosts_cat"],
    ]


def test_duplicate_host_key_across_distinct_nodes_is_rejected() -> None:
    outputs, _content, _keys = observation_outputs(duplicate_key_node="node007")
    with pytest.raises(collector.CandidateError, match="share a duplicate host key"):
        collector.collect_candidate(
            FakeSession(outputs),
            collector_sha256="c" * 64,
            now=lambda: datetime(2026, 9, 11, tzinfo=UTC),
        )


def test_duplicate_keyscan_observation_is_rejected() -> None:
    outputs, _content, keys = observation_outputs()
    command = collector._REVIEWED_COMMANDS["node002:keyscan"]
    duplicate = f"node002 {keys['node002']}\nnode002 {keys['node002']}\n"
    outputs[command] = [duplicate, duplicate]
    with pytest.raises(collector.CandidateError, match="exactly one key entry"):
        collector.collect_candidate(
            FakeSession(outputs),
            collector_sha256="c" * 64,
            now=lambda: datetime(2026, 9, 11, tzinfo=UTC),
        )


def test_algorithm_conflict_is_rejected() -> None:
    outputs, _content, _keys = observation_outputs(algorithm_conflict_node="node005")
    with pytest.raises(collector.CandidateError, match="algorithm differs"):
        collector.collect_candidate(
            FakeSession(outputs),
            collector_sha256="c" * 64,
            now=lambda: datetime(2026, 9, 11, tzinfo=UTC),
        )


def test_three_source_key_conflict_is_rejected() -> None:
    outputs, _content, _keys = observation_outputs()
    command = collector._REVIEWED_COMMANDS["node001:system_public_key"]
    outputs[command] = [f"{public_key(99)} root@node001\n"] * 2
    with pytest.raises(collector.CandidateError, match="sources disagree"):
        collector.collect_candidate(
            FakeSession(outputs),
            collector_sha256="c" * 64,
            now=lambda: datetime(2026, 9, 11, tzinfo=UTC),
        )


def test_known_hosts_change_between_rounds_is_rejected() -> None:
    outputs, _content, _keys = observation_outputs(second_content_suffix="# changed\n")
    with pytest.raises(collector.CandidateError, match="changed between rounds"):
        collector.collect_candidate(
            FakeSession(outputs),
            collector_sha256="c" * 64,
            now=lambda: datetime(2026, 9, 11, tzinfo=UTC),
        )


def test_known_hosts_identity_change_within_round_is_rejected() -> None:
    outputs, _content, _keys = observation_outputs()
    command = collector._REVIEWED_COMMANDS["known_hosts_stat"]
    changed = outputs[command][0].replace("|991|", "|992|")
    outputs[command][1] = changed
    with pytest.raises(collector.CandidateError, match="changed within a round"):
        collector.collect_candidate(
            FakeSession(outputs),
            collector_sha256="c" * 64,
            now=lambda: datetime(2026, 9, 11, tzinfo=UTC),
        )


def test_node_key_change_between_rounds_is_rejected() -> None:
    outputs, _content, keys = observation_outputs()
    replacement = public_key(90)
    node = "node007"
    outputs[collector._REVIEWED_COMMANDS[f"{node}:keyscan"]] = [
        f"{node} {keys[node]}\n",
        f"{node} {replacement}\n",
    ]
    outputs[collector._REVIEWED_COMMANDS[f"{node}:system_public_key"]] = [
        f"{keys[node]} root@{node}\n",
        f"{replacement} root@{node}\n",
    ]
    with pytest.raises(collector.CandidateError):
        collector.collect_candidate(
            FakeSession(outputs),
            collector_sha256="c" * 64,
            now=lambda: datetime(2026, 9, 11, tzinfo=UTC),
        )


def test_ssh_keygen_line_must_be_literal_member_of_exact_bytes() -> None:
    candidate, _session, _keys = collect_valid()
    record = candidate["rounds"][0]["nodes"]["node001"]
    keygen = decode_field(record["ssh_keygen_stdout_b64"])
    record["ssh_keygen_stdout_b64"] = encode_field(keygen.replace("audited-node001", "forged"))
    rehash(candidate)
    with pytest.raises(collector.CandidateError, match="exact known_hosts line"):
        collector.review_candidate(candidate)


def test_candidate_unknown_field_is_rejected() -> None:
    candidate, _session, _keys = collect_valid()
    candidate["unexpected"] = True
    rehash(candidate)
    with pytest.raises(collector.CandidateError, match="schema differs"):
        collector.review_candidate(candidate)


def test_candidate_digest_tampering_is_rejected() -> None:
    candidate, _session, _keys = collect_valid()
    candidate["collected_at_utc"] = "2026-09-11T00:00:01Z"
    with pytest.raises(collector.CandidateError, match="payload SHA-256 differs"):
        collector.review_candidate(candidate)


def test_unknown_or_missing_node_is_rejected() -> None:
    candidate, _session, _keys = collect_valid()
    nodes = candidate["rounds"][0]["nodes"]
    nodes["node999"] = nodes.pop("node007")
    rehash(candidate)
    with pytest.raises(collector.CandidateError, match="nodes schema differs"):
        collector.review_candidate(candidate)


def test_wrong_strict_ssh_hostname_is_rejected() -> None:
    candidate, _session, _keys = collect_valid()
    candidate["rounds"][0]["nodes"]["node006"]["hostname_stdout_b64"] = encode_field("node005\n")
    rehash(candidate)
    with pytest.raises(collector.CandidateError, match="hostname differs"):
        collector.review_candidate(candidate)


def test_known_hosts_marker_for_target_is_rejected() -> None:
    outputs, content, _keys = observation_outputs()
    marked = content.replace("node001 ", "@revoked node001 ", 1)
    mode = stat.S_IFREG | 0o600
    digest = hashlib.sha256(marked.encode()).hexdigest()
    commands = collector._REVIEWED_COMMANDS
    outputs[commands["known_hosts_stat"]] = [
        f"1048576|991|{len(marked.encode())}|1789000000|{mode:x}|0|0\n"
    ] * 4
    outputs[commands["known_hosts_sha256"]] = [f"{digest}  {collector.KNOWN_HOSTS}\n"] * 2
    outputs[commands["known_hosts_cat"]] = [marked] * 2
    outputs[commands["node001:ssh_keygen"]] = [
        "# Host node001 found: line 1\n" + marked.splitlines()[0] + "\n"
    ] * 2
    with pytest.raises(collector.CandidateError, match="unsupported known-hosts marker"):
        collector.collect_candidate(
            FakeSession(outputs),
            collector_sha256="c" * 64,
            now=lambda: datetime(2026, 9, 11, tzinfo=UTC),
        )


def test_malformed_public_key_blob_is_rejected() -> None:
    with pytest.raises(collector.CandidateError, match="ED25519 public-key blob"):
        collector._parse_public_key_line(
            "ssh-ed25519 " + base64.b64encode(b"not-a-key").decode(),
            "bad",
            known_hosts=False,
        )


def test_nonzero_remote_command_is_fail_closed() -> None:
    outputs, _content, _keys = observation_outputs()
    failing = collector._REVIEWED_COMMANDS["node004:keyscan"]
    with pytest.raises(collector.CandidateError, match="read-only remote command failed"):
        collector.collect_candidate(
            FakeSession(outputs, failing_command=failing),
            collector_sha256="c" * 64,
            now=lambda: datetime(2026, 9, 11, tzinfo=UTC),
        )


def test_transport_exception_is_fail_closed_without_echoing_detail() -> None:
    class FailingSession:
        def login(self, _command: str, timeout: int) -> object:
            assert timeout == 45
            raise RuntimeError("secret-like transport detail")

    with pytest.raises(collector.CandidateError) as observed:
        collector._run_allowed(
            FailingSession(), collector._REVIEWED_COMMANDS["known_hosts_stat"], "stat"
        )
    assert "secret-like" not in str(observed.value)


def test_outer_connection_failure_is_reported_without_network_detail(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    released = []

    class FailedConnection:
        def __enter__(self) -> object:
            raise RuntimeError("secret-like connection detail")

        def __exit__(self, *_failure: object) -> None:
            return None

    transport = SimpleNamespace(_release_active_transport_seal=lambda: released.append(True))
    monkeypatch.setattr(collector, "_stable_file", lambda *_args, **_kwargs: b"")
    monkeypatch.setattr(collector, "_verify_controller", lambda: None)
    monkeypatch.setattr(collector, "_load_transport_root", lambda: (transport, FailedConnection))
    assert collector.run(["--collect", "--expected-collector-sha256", "c" * 64]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    payload = json.loads(captured.err)
    assert payload["connection_attempted"] is True
    assert payload["connection_opened"] is False
    assert "secret-like" not in payload["reason"]
    assert released == [True]


def test_collection_timestamp_must_be_aware() -> None:
    outputs, _content, _keys = observation_outputs()
    with pytest.raises(collector.CandidateError, match="timestamp is naive"):
        collector.collect_candidate(
            FakeSession(outputs),
            collector_sha256="c" * 64,
            now=lambda: datetime(2026, 9, 11),
        )


def test_reviewer_never_emits_approval_or_writes_inventory() -> None:
    candidate, _session, _keys = collect_valid()
    review = collector.review_candidate(candidate)
    assert review["human_review_approved"] is False
    assert review["reviewed_inventory_written"] is False
    serialized = json.dumps(review)
    assert "stage1_internal_node_hostkeys_reviewed_v1" not in serialized


def test_every_command_executes_exactly_twice_in_valid_collection() -> None:
    candidate, session, _keys = collect_valid()
    assert candidate["schema"] == collector.SCHEMA
    counts: dict[str, int] = defaultdict(int)
    for command in session.seen:
        counts[command] += 1
    assert set(counts) == collector._REVIEWED_COMMAND_SET
    assert counts[collector._REVIEWED_COMMANDS["known_hosts_stat"]] == 4
    assert {
        count
        for command, count in counts.items()
        if command != collector._REVIEWED_COMMANDS["known_hosts_stat"]
    } == {2}
