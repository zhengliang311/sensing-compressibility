"""Read-only GPU2 -> HPC -> compute-node host-key candidate collector.

This program exists only to break the identity-bootstrap cycle shared by the
Stage 1 and Stage 2 control planes.  It never writes a reviewed inventory and
never performs a scientific action.  ``--collect`` emits exactly one candidate
JSON object on stdout.  The candidate remains unapproved until a separate
O_EXCL publication step is explicitly reviewed and performed.

The live path must be invoked with the fixed controller as::

    D:\\miniconda3\\python.exe -I -B -S <this-file> --collect \
        --expected-collector-sha256 <reviewed-sha256>

Only the already pinned GPU2 and HPC ED25519 identities are trusted before the
candidate is collected.  Internal-node observations deliberately triangulate
the exact root ``known_hosts`` bytes, ``ssh-keyscan``, and a strict-SSH read of
the node's system ED25519 public key.  ``ssh-keyscan`` is an observation, never
a trust root.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import shlex
import stat
import sys
import types
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REVISION = LOCAL_ROOT / "scripts/revision"
COLLECTOR_PATH = REVISION / "collect_hpc_internal_hostkey_candidates.py"
CONTROLLER_PYTHON = Path(r"D:\miniconda3\python.exe")
CONTROLLER_PYTHON_BYTES = 105_288
CONTROLLER_PYTHON_SHA256 = "f77193cf0405ab440c39324bdb2f8864596321c1df888adbbe357f3d760f4716"
UPLOADER = REVISION / "upload_stage2_pems_raw_boundary_to_hpc.py"
UPLOADER_SHA256 = "82e36cf0428117b222735e41e1423f64c1ebe9945fd09038b8aed3c15ae8be54"
TRANSPORT_CLOSURE_SHA256 = "7fb1265012014765212183a549f7af8c0f221c31acf75746a070d758adf25b29"

OUTER_HOST_KEY_TYPE = "ssh-ed25519"
OUTER_HOST_KEY_SHA256 = {
    "gateway": "257b961fc4fe419da51800831827dd024f529c5ecb2e91f6537bfaee5bbaa2e5",
    "hpc": "9c461d38cbaa1213f500ae78f504e236942eec6fa6af7663d4538526370d4a01",
}
NODES = tuple(f"node{number:03d}" for number in range(1, 8))
ALGORITHM = "ssh-ed25519"
KEYSCAN_TYPE = "ed25519"
KNOWN_HOSTS = "/root/.ssh/known_hosts"
SYSTEM_PUBLIC_KEY = "/etc/ssh/ssh_host_ed25519_key.pub"
SCHEMA = "hpc_internal_hostkey_candidate_v1"
REVIEW_SCHEMA = "hpc_internal_hostkey_candidate_review_v1"
MAX_KNOWN_HOSTS_BYTES = 4 * 1024 * 1024
MAX_COMMAND_OUTPUT_BYTES = 256 * 1024
HASH_RE = re.compile(r"[0-9a-f]{64}")
FINGERPRINT_RE = re.compile(r"SHA256:[A-Za-z0-9+/]{43}")
UTC_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")


class CandidateError(RuntimeError):
    """A fail-closed collection or local-review error."""


@dataclass(frozen=True, slots=True)
class KnownHostsIdentity:
    device: int
    inode: int
    byte_count: int
    mtime_epoch: int
    mode: int
    uid: int
    gid: int
    sha256: str


@dataclass(frozen=True, slots=True)
class PublicKey:
    algorithm: str
    key_b64: str
    blob: bytes

    @property
    def canonical(self) -> str:
        return f"{self.algorithm} {self.key_b64}"

    @property
    def fingerprint_sha256(self) -> str:
        encoded = base64.b64encode(hashlib.sha256(self.blob).digest()).decode("ascii")
        return "SHA256:" + encoded.rstrip("=")


def _canonical_bytes(value: Mapping[str, Any]) -> bytes:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    except (TypeError, ValueError):
        raise CandidateError("candidate is not canonical JSON data") from None


def _require_sha256(value: object, label: str) -> str:
    if not isinstance(value, str) or HASH_RE.fullmatch(value) is None:
        raise CandidateError(f"{label} is not a lower-case SHA-256")
    return value


def _exact_mapping(value: object, keys: set[str], label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != keys:
        raise CandidateError(f"{label} schema differs")
    return value


def _b64encode_text(value: str) -> str:
    return base64.b64encode(value.encode("utf-8")).decode("ascii")


def _b64decode_text(value: object, label: str, *, limit: int) -> tuple[str, bytes]:
    if not isinstance(value, str) or len(value) > ((limit + 2) // 3) * 4 + 4:
        raise CandidateError(f"{label} is invalid")
    try:
        raw = base64.b64decode(value, validate=True)
        text = raw.decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        raise CandidateError(f"{label} is invalid") from None
    if len(raw) > limit or "\x00" in text:
        raise CandidateError(f"{label} is invalid")
    return text, raw


def _parse_public_key_line(line: str, label: str, *, known_hosts: bool) -> PublicKey:
    fields = line.strip().split()
    offset = 1 if known_hosts else 0
    if known_hosts and fields[:1] and fields[0].startswith("@"):
        raise CandidateError(f"{label} uses an unsupported known-hosts marker")
    if len(fields) < offset + 2:
        raise CandidateError(f"{label} is not a public-key line")
    algorithm = fields[offset]
    key_b64 = fields[offset + 1]
    if algorithm != ALGORITHM:
        raise CandidateError(f"{label} algorithm differs")
    try:
        blob = base64.b64decode(key_b64, validate=True)
    except binascii.Error:
        raise CandidateError(f"{label} key encoding is invalid") from None
    algorithm_bytes = ALGORITHM.encode("ascii")
    expected_prefix = len(algorithm_bytes).to_bytes(4, "big") + algorithm_bytes
    if not blob.startswith(expected_prefix) or len(blob) != len(expected_prefix) + 4 + 32:
        raise CandidateError(f"{label} is not an ED25519 public-key blob")
    key_size_offset = len(expected_prefix)
    if int.from_bytes(blob[key_size_offset : key_size_offset + 4], "big") != 32:
        raise CandidateError(f"{label} ED25519 key length differs")
    key = PublicKey(algorithm, key_b64, blob)
    if FINGERPRINT_RE.fullmatch(key.fingerprint_sha256) is None:  # pragma: no cover
        raise CandidateError(f"{label} fingerprint is invalid")
    return key


def _hashed_host_matches(token: str, node: str) -> bool:
    fields = token.split("|")
    if len(fields) != 4 or fields[0] != "" or fields[1] != "1":
        raise CandidateError("known-hosts hashed hostname format differs")
    try:
        salt = base64.b64decode(fields[2], validate=True)
        expected = base64.b64decode(fields[3], validate=True)
    except binascii.Error:
        raise CandidateError("known-hosts hashed hostname is invalid") from None
    if not salt or len(expected) != hashlib.sha1().digest_size:
        raise CandidateError("known-hosts hashed hostname is invalid")
    observed = hmac.new(salt, node.encode("ascii"), hashlib.sha1).digest()
    return hmac.compare_digest(observed, expected)


def _host_field_matches(field: str, node: str) -> bool:
    if field.startswith("|"):
        return _hashed_host_matches(field, node)
    matched = False
    for token in field.split(","):
        if not token or token.startswith("!") or any(char in token for char in "*?"):
            raise CandidateError("known-hosts host patterns are not allowed")
        matched = matched or token in {node, f"[{node}]:22"}
    return matched


def _key_lines(text: str, label: str) -> list[str]:
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "\r" in line or "\n" in line:
            raise CandidateError(f"{label} contains an invalid line")
        lines.append(line)
    return lines


def _known_hosts_matches(content: str, node: str) -> list[tuple[str, PublicKey]]:
    matches: list[tuple[str, PublicKey]] = []
    for line in _key_lines(content, "known_hosts"):
        fields = line.split()
        host_offset = 1 if fields[:1] and fields[0].startswith("@") else 0
        if len(fields) < host_offset + 3:
            raise CandidateError("known_hosts contains an invalid entry")
        if not _host_field_matches(fields[host_offset], node):
            continue
        matches.append(
            (line, _parse_public_key_line(line, f"known_hosts {node}", known_hosts=True))
        )
    return matches


def _single_observed_key(
    text: str, node: str, label: str, *, known_hosts: bool
) -> tuple[str, PublicKey]:
    lines = _key_lines(text, label)
    if len(lines) != 1:
        raise CandidateError(f"{label} must contain exactly one key entry for {node}")
    line = lines[0]
    if known_hosts:
        fields = line.split()
        offset = 1 if fields[:1] and fields[0].startswith("@") else 0
        if len(fields) < offset + 3 or not _host_field_matches(fields[offset], node):
            raise CandidateError(f"{label} hostname differs for {node}")
    return line, _parse_public_key_line(line, label, known_hosts=known_hosts)


def _parse_stat(text: str) -> KnownHostsIdentity:
    lines = text.splitlines()
    if len(lines) != 1:
        raise CandidateError("known_hosts stat output differs")
    fields = lines[0].split("|")
    if len(fields) != 7:
        raise CandidateError("known_hosts stat output differs")
    try:
        device, inode, size, mtime, mode, uid, gid = (
            int(fields[0]),
            int(fields[1]),
            int(fields[2]),
            int(fields[3]),
            int(fields[4], 16),
            int(fields[5]),
            int(fields[6]),
        )
    except ValueError:
        raise CandidateError("known_hosts stat output differs") from None
    if (
        device < 0
        or inode <= 0
        or not 0 < size <= MAX_KNOWN_HOSTS_BYTES
        or mtime <= 0
        or not stat.S_ISREG(mode)
        or mode & (stat.S_IWGRP | stat.S_IWOTH)
        or uid != 0
        or gid != 0
    ):
        raise CandidateError("known_hosts identity is unsafe")
    return KnownHostsIdentity(device, inode, size, mtime, mode, uid, gid, "")


def _parse_sha256sum(text: str) -> str:
    lines = text.splitlines()
    if len(lines) != 1:
        raise CandidateError("known_hosts SHA-256 output differs")
    match = re.fullmatch(r"([0-9a-f]{64})  /root/\.ssh/known_hosts", lines[0])
    if match is None:
        raise CandidateError("known_hosts SHA-256 output differs")
    return match.group(1)


def _decode_round(
    round_value: object, index: int
) -> tuple[KnownHostsIdentity, bytes, dict[str, PublicKey]]:
    round_record = _exact_mapping(
        round_value,
        {"index", "known_hosts", "nodes"},
        f"round {index}",
    )
    if round_record["index"] != index:
        raise CandidateError("round index differs")
    known = _exact_mapping(
        round_record["known_hosts"],
        {
            "path",
            "stat_before_stdout_b64",
            "stat_after_stdout_b64",
            "sha256_stdout_b64",
            "content_b64",
        },
        f"round {index} known_hosts",
    )
    if known["path"] != KNOWN_HOSTS:
        raise CandidateError("known_hosts path differs")
    stat_before_text, _ = _b64decode_text(
        known["stat_before_stdout_b64"],
        "known_hosts stat before",
        limit=MAX_COMMAND_OUTPUT_BYTES,
    )
    stat_after_text, _ = _b64decode_text(
        known["stat_after_stdout_b64"],
        "known_hosts stat after",
        limit=MAX_COMMAND_OUTPUT_BYTES,
    )
    sha_text, _ = _b64decode_text(
        known["sha256_stdout_b64"], "known_hosts SHA-256", limit=MAX_COMMAND_OUTPUT_BYTES
    )
    content_text, content = _b64decode_text(
        known["content_b64"], "known_hosts bytes", limit=MAX_KNOWN_HOSTS_BYTES
    )
    identity = _parse_stat(stat_before_text)
    if _parse_stat(stat_after_text) != identity:
        raise CandidateError("known_hosts identity changed within a round")
    digest = _parse_sha256sum(sha_text)
    if len(content) != identity.byte_count or hashlib.sha256(content).hexdigest() != digest:
        raise CandidateError("known_hosts bytes do not match the remote identity")
    identity = KnownHostsIdentity(
        identity.device,
        identity.inode,
        identity.byte_count,
        identity.mtime_epoch,
        identity.mode,
        identity.uid,
        identity.gid,
        digest,
    )
    nodes = _exact_mapping(round_record["nodes"], set(NODES), f"round {index} nodes")
    reviewed: dict[str, PublicKey] = {}
    exact_lines = set(content_text.splitlines())
    for node in NODES:
        record = _exact_mapping(
            nodes[node],
            {
                "ssh_keygen_stdout_b64",
                "keyscan_stdout_b64",
                "hostname_stdout_b64",
                "system_public_key_stdout_b64",
            },
            f"round {index} {node}",
        )
        keygen_text, _ = _b64decode_text(
            record["ssh_keygen_stdout_b64"], f"{node} ssh-keygen", limit=MAX_COMMAND_OUTPUT_BYTES
        )
        keyscan_text, _ = _b64decode_text(
            record["keyscan_stdout_b64"], f"{node} ssh-keyscan", limit=MAX_COMMAND_OUTPUT_BYTES
        )
        hostname_text, _ = _b64decode_text(
            record["hostname_stdout_b64"], f"{node} hostname", limit=MAX_COMMAND_OUTPUT_BYTES
        )
        system_text, _ = _b64decode_text(
            record["system_public_key_stdout_b64"],
            f"{node} system public key",
            limit=MAX_COMMAND_OUTPUT_BYTES,
        )
        if hostname_text.splitlines() != [node]:
            raise CandidateError(f"strict-SSH hostname differs for {node}")
        matches = _known_hosts_matches(content_text, node)
        if len(matches) != 1:
            raise CandidateError(
                f"exact known_hosts bytes do not contain one unique key for {node}"
            )
        exact_line, known_key = matches[0]
        keygen_line, keygen_key = _single_observed_key(
            keygen_text, node, f"{node} ssh-keygen", known_hosts=True
        )
        _keyscan_line, keyscan_key = _single_observed_key(
            keyscan_text, node, f"{node} ssh-keyscan", known_hosts=True
        )
        _system_line, system_key = _single_observed_key(
            system_text, node, f"{node} system public key", known_hosts=False
        )
        if keygen_line not in exact_lines or keygen_line != exact_line:
            raise CandidateError(f"ssh-keygen output is not an exact known_hosts line for {node}")
        canonical = {
            known_key.canonical,
            keygen_key.canonical,
            keyscan_key.canonical,
            system_key.canonical,
        }
        if len(canonical) != 1:
            raise CandidateError(f"host-key sources disagree for {node}")
        reviewed[node] = known_key
    return identity, content, reviewed


def review_candidate(value: object) -> dict[str, Any]:
    """Independently reparse a candidate and return an unapproved projection.

    The function derives every OpenSSH fingerprint from the decoded public-key
    blob and proves membership in the exact captured ``known_hosts`` bytes.  It
    performs no I/O and can never mark a candidate human-approved.
    """

    candidate = _exact_mapping(
        value,
        {
            "schema",
            "collected_at_utc",
            "collector_sha256",
            "controller",
            "transport",
            "rounds",
            "candidate_payload_sha256",
            "read_only",
            "remote_mutation_performed",
            "scientific_use",
            "human_review_approved",
        },
        "candidate",
    )
    if (
        candidate["schema"] != SCHEMA
        or candidate["read_only"] is not True
        or candidate["remote_mutation_performed"] is not False
        or candidate["scientific_use"] is not False
        or candidate["human_review_approved"] is not False
        or not isinstance(candidate["collected_at_utc"], str)
        or UTC_RE.fullmatch(candidate["collected_at_utc"]) is None
    ):
        raise CandidateError("candidate header differs")
    try:
        observed_time = datetime.strptime(
            candidate["collected_at_utc"], "%Y-%m-%dT%H:%M:%SZ"
        ).replace(tzinfo=UTC)
    except ValueError:
        raise CandidateError("candidate timestamp differs") from None
    if observed_time.year < 2026:
        raise CandidateError("candidate timestamp differs")
    collector_sha = _require_sha256(candidate["collector_sha256"], "collector identity")
    controller = _exact_mapping(
        candidate["controller"],
        {"python", "python_bytes", "python_sha256", "flags", "transport_closure_sha256"},
        "candidate controller",
    )
    if controller != {
        "python": CONTROLLER_PYTHON.as_posix(),
        "python_bytes": CONTROLLER_PYTHON_BYTES,
        "python_sha256": CONTROLLER_PYTHON_SHA256,
        "flags": ["-I", "-B", "-S"],
        "transport_closure_sha256": TRANSPORT_CLOSURE_SHA256,
    }:
        raise CandidateError("candidate controller identity differs")
    transport = _exact_mapping(
        candidate["transport"],
        {
            "route",
            "algorithm",
            "raw_key_sha256",
            "observed_raw_key_sha256",
            "infrastructure_trust_root",
        },
        "candidate transport",
    )
    if (
        transport["route"] != "GPU2->HPC"
        or transport["algorithm"] != OUTER_HOST_KEY_TYPE
        or transport["raw_key_sha256"] != OUTER_HOST_KEY_SHA256
        or transport["observed_raw_key_sha256"] != OUTER_HOST_KEY_SHA256
        or transport["infrastructure_trust_root"]
        != "authenticated_gpu2_hpc_os_sshd_login_shell_standard_system_tools_v1"
    ):
        raise CandidateError("candidate outer transport differs")
    rounds = candidate["rounds"]
    if not isinstance(rounds, list) or len(rounds) != 2:
        raise CandidateError("candidate must contain exactly two rounds")
    first_identity, first_content, first_nodes = _decode_round(rounds[0], 1)
    second_identity, second_content, second_nodes = _decode_round(rounds[1], 2)
    if first_identity != second_identity or first_content != second_content:
        raise CandidateError("known_hosts identity changed between rounds")
    if {node: key.canonical for node, key in first_nodes.items()} != {
        node: key.canonical for node, key in second_nodes.items()
    }:
        raise CandidateError("node host keys changed between rounds")
    if len({key.canonical for key in first_nodes.values()}) != len(NODES):
        raise CandidateError("distinct compute nodes share a duplicate host key")
    body = dict(candidate)
    declared = _require_sha256(body.pop("candidate_payload_sha256"), "candidate payload identity")
    if hashlib.sha256(_canonical_bytes(body)).hexdigest() != declared:
        raise CandidateError("candidate payload SHA-256 differs")
    return {
        "schema": REVIEW_SCHEMA,
        "candidate_payload_sha256": declared,
        "collector_sha256": collector_sha,
        "known_hosts": {
            "path": KNOWN_HOSTS,
            "bytes": first_identity.byte_count,
            "sha256": first_identity.sha256,
            "device": first_identity.device,
            "inode": first_identity.inode,
            "mtime_epoch": first_identity.mtime_epoch,
            "mode": first_identity.mode,
            "uid": first_identity.uid,
            "gid": first_identity.gid,
        },
        "nodes": [
            {
                "node": node,
                "algorithm": ALGORITHM,
                "public_key": first_nodes[node].canonical,
                "fingerprint_sha256": first_nodes[node].fingerprint_sha256,
                "sources": {
                    "known_hosts_membership_verified": True,
                    "ssh_keygen_observation_verified": True,
                    "keyscan_observation_verified": True,
                    "strict_ssh_system_public_key_verified": True,
                },
            }
            for node in NODES
        ],
        "read_only": True,
        "remote_mutation_performed": False,
        "scientific_use": False,
        "human_review_approved": False,
        "reviewed_inventory_written": False,
    }


def _sudo_clean(executable: str, *arguments: str) -> str:
    return shlex.join(
        (
            "/usr/bin/sudo",
            "-n",
            "/usr/bin/env",
            "-i",
            "PATH=/usr/bin:/bin",
            "LC_ALL=C",
            "LANG=C",
            executable,
            *arguments,
        )
    )


def _strict_ssh(node: str, executable: str, *arguments: str) -> str:
    if node not in NODES:
        raise CandidateError("unknown internal node")
    remote = shlex.join(
        (
            "/usr/bin/env",
            "-i",
            "PATH=/usr/bin:/bin",
            "LC_ALL=C",
            "LANG=C",
            executable,
            *arguments,
        )
    )
    return _sudo_clean(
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
        f"HostKeyAlgorithms={ALGORITHM}",
        "-o",
        f"UserKnownHostsFile={KNOWN_HOSTS}",
        "-o",
        "GlobalKnownHostsFile=/dev/null",
        "-o",
        "UpdateHostKeys=no",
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
        "IdentitiesOnly=yes",
        "-o",
        "VerifyHostKeyDNS=no",
        "-o",
        "CanonicalizeHostname=no",
        "-o",
        "ClearAllForwardings=yes",
        "-o",
        "PermitLocalCommand=no",
        "-o",
        "ForwardAgent=no",
        "--",
        node,
        remote,
    )


def reviewed_commands() -> dict[str, str]:
    commands = {
        "known_hosts_stat": _sudo_clean(
            "/usr/bin/stat", "--format=%d|%i|%s|%Y|%f|%u|%g", "--", KNOWN_HOSTS
        ),
        "known_hosts_sha256": _sudo_clean("/usr/bin/sha256sum", "--", KNOWN_HOSTS),
        "known_hosts_cat": _sudo_clean("/usr/bin/cat", "--", KNOWN_HOSTS),
    }
    for node in NODES:
        commands[f"{node}:ssh_keygen"] = _sudo_clean(
            "/usr/bin/ssh-keygen", "-F", node, "-f", KNOWN_HOSTS
        )
        commands[f"{node}:keyscan"] = _sudo_clean(
            "/usr/bin/ssh-keyscan", "-T", "10", "-t", KEYSCAN_TYPE, node
        )
        commands[f"{node}:hostname"] = _strict_ssh(node, "/usr/bin/hostname", "--short")
        commands[f"{node}:system_public_key"] = _strict_ssh(
            node, "/usr/bin/cat", "--", SYSTEM_PUBLIC_KEY
        )
    return commands


_REVIEWED_COMMANDS = reviewed_commands()
_REVIEWED_COMMAND_SET = frozenset(_REVIEWED_COMMANDS.values())
_FORBIDDEN_COMMAND_FRAGMENTS = (
    "/mkdir",
    "/touch",
    "/mktemp",
    "/rm",
    "/mv",
    "/cp",
    "/tee",
    "/nohup",
    "/kill",
    "/pkill",
    "/sbatch",
    "/srun",
    ">",
    "<",
)


def validate_reviewed_commands() -> None:
    if len(_REVIEWED_COMMANDS) != 3 + len(NODES) * 4:
        raise CandidateError("reviewed command inventory differs")
    for command in _REVIEWED_COMMANDS.values():
        if not command.startswith("/usr/bin/sudo -n /usr/bin/env -i "):
            raise CandidateError("reviewed command lacks the clean privileged envelope")
        if any(fragment in command for fragment in _FORBIDDEN_COMMAND_FRAGMENTS):
            raise CandidateError("reviewed command contains a mutating or shell-control token")
        if "PATH=/usr/bin:/bin LC_ALL=C LANG=C" not in command:
            raise CandidateError("reviewed command lacks a clean environment")


def _run_allowed(session: Any, command: str, label: str) -> str:
    if command not in _REVIEWED_COMMAND_SET:
        raise CandidateError("unreviewed remote command rejected")
    try:
        result = session.login(command, timeout=45)
    except BaseException:
        raise CandidateError(f"read-only remote command failed: {label}") from None
    if getattr(result, "returncode", None) != 0:
        raise CandidateError(f"read-only remote command failed: {label}")
    stdout = getattr(result, "stdout", None)
    if not isinstance(stdout, str) or "\x00" in stdout:
        raise CandidateError(f"read-only remote output differs: {label}")
    if len(stdout.encode("utf-8")) > (
        MAX_KNOWN_HOSTS_BYTES if label == "known_hosts_cat" else MAX_COMMAND_OUTPUT_BYTES
    ):
        raise CandidateError(f"read-only remote output is too large: {label}")
    return stdout


def _collect_round(session: Any, index: int) -> dict[str, Any]:
    stat_before_stdout = _run_allowed(
        session, _REVIEWED_COMMANDS["known_hosts_stat"], "known_hosts_stat"
    )
    before_identity = _parse_stat(stat_before_stdout)
    sha_stdout = _run_allowed(
        session, _REVIEWED_COMMANDS["known_hosts_sha256"], "known_hosts_sha256"
    )
    known_hosts_sha256 = _parse_sha256sum(sha_stdout)
    content = _run_allowed(session, _REVIEWED_COMMANDS["known_hosts_cat"], "known_hosts_cat")
    content_bytes = content.encode("utf-8")
    if (
        len(content_bytes) != before_identity.byte_count
        or hashlib.sha256(content_bytes).hexdigest() != known_hosts_sha256
    ):
        raise CandidateError("known_hosts bytes do not match the pre-SSH identity")
    known_keys: dict[str, tuple[str, PublicKey]] = {}
    for node in NODES:
        matches = _known_hosts_matches(content, node)
        if len(matches) != 1:
            raise CandidateError(
                f"exact known_hosts bytes do not contain one unique key for {node}"
            )
        known_keys[node] = matches[0]
    if len({key.canonical for _line, key in known_keys.values()}) != len(NODES):
        raise CandidateError("distinct compute nodes share a duplicate host key")
    exact_lines = set(content.splitlines())
    nodes: dict[str, Any] = {}
    for node in NODES:
        keygen_stdout = _run_allowed(
            session, _REVIEWED_COMMANDS[f"{node}:ssh_keygen"], f"{node}:ssh_keygen"
        )
        keyscan_stdout = _run_allowed(
            session, _REVIEWED_COMMANDS[f"{node}:keyscan"], f"{node}:keyscan"
        )
        exact_line, known_key = known_keys[node]
        keygen_line, keygen_key = _single_observed_key(
            keygen_stdout, node, f"{node} ssh-keygen", known_hosts=True
        )
        _keyscan_line, keyscan_key = _single_observed_key(
            keyscan_stdout, node, f"{node} ssh-keyscan", known_hosts=True
        )
        if keygen_line not in exact_lines or keygen_line != exact_line:
            raise CandidateError(f"ssh-keygen output is not an exact known_hosts line for {node}")
        if len({known_key.canonical, keygen_key.canonical, keyscan_key.canonical}) != 1:
            raise CandidateError(f"pre-SSH host-key sources disagree for {node}")
        hostname_stdout = _run_allowed(
            session, _REVIEWED_COMMANDS[f"{node}:hostname"], f"{node}:hostname"
        )
        system_stdout = _run_allowed(
            session,
            _REVIEWED_COMMANDS[f"{node}:system_public_key"],
            f"{node}:system_public_key",
        )
        if hostname_stdout.splitlines() != [node]:
            raise CandidateError(f"strict-SSH hostname differs for {node}")
        _system_line, system_key = _single_observed_key(
            system_stdout, node, f"{node} system public key", known_hosts=False
        )
        if system_key.canonical != known_key.canonical:
            raise CandidateError(f"post-SSH host-key sources disagree for {node}")
        nodes[node] = {
            "ssh_keygen_stdout_b64": _b64encode_text(keygen_stdout),
            "keyscan_stdout_b64": _b64encode_text(keyscan_stdout),
            "hostname_stdout_b64": _b64encode_text(hostname_stdout),
            "system_public_key_stdout_b64": _b64encode_text(system_stdout),
        }
    stat_after_stdout = _run_allowed(
        session, _REVIEWED_COMMANDS["known_hosts_stat"], "known_hosts_stat"
    )
    if _parse_stat(stat_after_stdout) != before_identity:
        raise CandidateError("known_hosts identity changed within a round")
    return {
        "index": index,
        "known_hosts": {
            "path": KNOWN_HOSTS,
            "stat_before_stdout_b64": _b64encode_text(stat_before_stdout),
            "stat_after_stdout_b64": _b64encode_text(stat_after_stdout),
            "sha256_stdout_b64": _b64encode_text(sha_stdout),
            "content_b64": _b64encode_text(content),
        },
        "nodes": nodes,
    }


def _observe_outer_host_keys(session: Any) -> dict[str, str]:
    observed: dict[str, str] = {}
    for label in ("gateway", "hpc"):
        client = getattr(session, label, None)
        try:
            transport = client.get_transport()
            key = transport.get_remote_server_key()
            algorithm = key.get_name()
            digest = hashlib.sha256(key.asbytes()).hexdigest()
        except BaseException:
            raise CandidateError(f"outer {label} transport identity is unavailable") from None
        if (
            transport is None
            or not transport.is_active()
            or algorithm != OUTER_HOST_KEY_TYPE
            or digest != OUTER_HOST_KEY_SHA256[label]
        ):
            raise CandidateError(f"outer {label} transport identity differs")
        observed[label] = digest
    return observed


def collect_candidate(
    session: Any,
    *,
    collector_sha256: str,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    outer_observer: Callable[[Any], dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Collect and self-review exactly two immutable, read-only rounds."""

    validate_reviewed_commands()
    collector_sha256 = _require_sha256(collector_sha256, "collector identity")
    timestamp = now()
    if timestamp.tzinfo is None:
        raise CandidateError("collection timestamp is naive")
    observe = _observe_outer_host_keys if outer_observer is None else outer_observer
    observed_outer_keys = observe(session)
    if observed_outer_keys != OUTER_HOST_KEY_SHA256:
        raise CandidateError("outer transport identity observation differs")
    body: dict[str, Any] = {
        "schema": SCHEMA,
        "collected_at_utc": timestamp.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "collector_sha256": collector_sha256,
        "controller": {
            "python": CONTROLLER_PYTHON.as_posix(),
            "python_bytes": CONTROLLER_PYTHON_BYTES,
            "python_sha256": CONTROLLER_PYTHON_SHA256,
            "flags": ["-I", "-B", "-S"],
            "transport_closure_sha256": TRANSPORT_CLOSURE_SHA256,
        },
        "transport": {
            "route": "GPU2->HPC",
            "algorithm": OUTER_HOST_KEY_TYPE,
            "raw_key_sha256": dict(OUTER_HOST_KEY_SHA256),
            "observed_raw_key_sha256": dict(observed_outer_keys),
            "infrastructure_trust_root": (
                "authenticated_gpu2_hpc_os_sshd_login_shell_standard_system_tools_v1"
            ),
        },
        "rounds": [_collect_round(session, 1), _collect_round(session, 2)],
        "read_only": True,
        "remote_mutation_performed": False,
        "scientific_use": False,
        "human_review_approved": False,
    }
    body["candidate_payload_sha256"] = hashlib.sha256(_canonical_bytes(body)).hexdigest()
    review_candidate(body)
    return body


def _stable_file(path: Path, expected_sha256: str, *, expected_bytes: int | None = None) -> bytes:
    expected_sha256 = _require_sha256(expected_sha256, "expected file identity")
    if path.is_symlink():
        raise CandidateError("reviewed local file is a symlink")
    resolved = path.resolve(strict=True)
    lexical = Path(os.path.abspath(path))
    if os.path.normcase(str(resolved)) != os.path.normcase(str(lexical)):
        raise CandidateError("reviewed local file traverses a reparse point")
    descriptor = os.open(
        resolved,
        os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0),
    )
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
        raise CandidateError("reviewed local file identity differs")
    return payload


def _verify_controller() -> None:
    executable = Path(sys.executable).resolve(strict=True)
    expected = CONTROLLER_PYTHON.resolve(strict=True)
    if os.path.normcase(str(executable)) != os.path.normcase(str(expected)):
        raise CandidateError("collector controller path differs")
    _stable_file(expected, CONTROLLER_PYTHON_SHA256, expected_bytes=CONTROLLER_PYTHON_BYTES)
    if not (
        sys.flags.isolated == 1 and sys.flags.no_site == 1 and sys.flags.dont_write_bytecode == 1
    ):
        raise CandidateError("collector controller requires -I -B -S")
    if "sitecustomize" in sys.modules or "usercustomize" in sys.modules:
        raise CandidateError("collector controller customization is loaded")
    if Path.cwd().resolve(strict=True) != LOCAL_ROOT.resolve(strict=True):
        raise CandidateError("collector cwd is not the canonical repository")


def _load_transport_root() -> tuple[types.ModuleType, type[Any]]:
    uploader_source = _stable_file(UPLOADER, UPLOADER_SHA256)
    module = types.ModuleType("_hostkey_candidate_reviewed_transport_root")
    module.__file__ = str(UPLOADER)
    module.__package__ = ""
    sys.modules[module.__name__] = module
    try:
        exec(compile(uploader_source, str(UPLOADER), "exec", dont_inherit=True), module.__dict__)
        module.verify_controller_environment()
        session_type = module.load_reviewed_session()
        session_init = getattr(session_type, "__init__", None)
        dispatcher_globals = getattr(session_init, "__globals__", None)
        if (
            getattr(session_type, "__module__", None) != "_reviewed_stage1_dispatcher"
            or not isinstance(dispatcher_globals, dict)
            or dispatcher_globals.get("EXPECTED_TRANSPORT_HOST_KEY_TYPE") != OUTER_HOST_KEY_TYPE
            or dispatcher_globals.get("EXPECTED_TRANSPORT_HOST_KEY_SHA256") != OUTER_HOST_KEY_SHA256
        ):
            raise CandidateError("outer transport host-key pins differ")
        return module, session_type
    except BaseException:
        release = getattr(module, "_release_active_transport_seal", None)
        if callable(release):
            try:
                release()
            except BaseException:
                pass
        raise CandidateError("reviewed transport root could not be loaded") from None


def _load_candidate_file(path: Path) -> object:
    if path.is_symlink() or not path.is_file():
        raise CandidateError("candidate input must be a regular non-symlink file")
    if path.stat().st_size > 16 * 1024 * 1024:
        raise CandidateError("candidate input is too large")
    try:
        return json.loads(path.read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise CandidateError("candidate input is invalid JSON") from None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--collect", action="store_true")
    action.add_argument("--review-candidate", type=Path)
    parser.add_argument("--expected-collector-sha256")
    return parser


def run(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    connection_attempted = False
    connection_opened = False
    try:
        if not args.collect and args.review_candidate is None:
            print(
                json.dumps(
                    {
                        "event": "hpc_internal_hostkey_candidate_local_plan",
                        "connection_opened": False,
                        "remote_mutation_performed": False,
                        "scientific_use": False,
                        "reviewed_inventory_written": False,
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
            return 0
        expected_self = _require_sha256(
            args.expected_collector_sha256, "expected collector identity"
        )
        self_path = Path(__file__).resolve(strict=True)
        if os.path.normcase(str(self_path)) != os.path.normcase(
            str(COLLECTOR_PATH.resolve(strict=True))
        ):
            raise CandidateError("collector path is not canonical")
        _stable_file(self_path, expected_self)
        if args.review_candidate is not None:
            reviewed = review_candidate(_load_candidate_file(args.review_candidate))
            if reviewed["collector_sha256"] != expected_self:
                raise CandidateError("candidate collector differs from the reviewed collector")
            print(json.dumps(reviewed, sort_keys=True, separators=(",", ":")), flush=True)
            return 0
        _verify_controller()
        transport, session_type = _load_transport_root()
        session: Any | None = None
        try:
            try:
                connection_attempted = True
                session = session_type()
                entered = session.__enter__()
                if entered is not session:
                    raise CandidateError("reviewed transport context differs")
                connection_opened = True
                candidate = collect_candidate(session, collector_sha256=expected_self)
            finally:
                failure = sys.exc_info()
                close_error: BaseException | None = None
                try:
                    if session is not None:
                        session.__exit__(*failure)
                except BaseException as exc:
                    close_error = exc
                try:
                    transport._release_active_transport_seal()
                except BaseException as exc:
                    if close_error is None:
                        close_error = exc
                if close_error is not None:
                    raise CandidateError("read-only transport could not be closed") from None
        except CandidateError:
            raise
        except BaseException:
            raise CandidateError("pinned outer transport connection failed") from None
        print(json.dumps(candidate, sort_keys=True, separators=(",", ":")), flush=True)
        return 0
    except CandidateError as exc:
        print(
            json.dumps(
                {
                    "event": "hpc_internal_hostkey_candidate_blocked",
                    "connection_attempted": connection_attempted,
                    "connection_opened": connection_opened,
                    "reason": str(exc),
                    "remote_mutation_performed": False,
                    "scientific_use": False,
                    "reviewed_inventory_written": False,
                },
                sort_keys=True,
            ),
            file=sys.stderr,
            flush=True,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(run())
