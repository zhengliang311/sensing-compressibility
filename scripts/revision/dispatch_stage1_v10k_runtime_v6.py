"""Fail-closed Stage-1 V6 runtime provisioning and pre-claim smoke controller.

This is a local safety candidate, not a live transport implementation.  The
reviewed transport boundary accepts an invocation description that contains no
credential bytes; a separately reviewed adapter must supply sudo/SSH secrets
on stdin.  No such adapter is installed here.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any, Protocol

LOCAL_ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = Path(__file__).with_name("stage1_v10k_runtime_v6_contract.py")
ROOT_HELPER_PATH = Path(__file__).with_name("stage1_v10k_runtime_v6_root_helper.py")
SUPERVISOR_PATH = Path(__file__).with_name("stage1_v10k_runtime_v6_supervisor.py")
DRIVER_PATH = Path(__file__).with_name("stage1_v10k_runtime_v6_driver.py")

# These local code pins are filled only after the candidate source is stable.
CONTRACT_SHA256 = "65c965e49ba89db0cfab79ca6b733080539f96f5ae5333b814940864c0fb202e"
ROOT_HELPER_SHA256 = "3c8237988343dbf12a929dfc2ffab024dfed2815f13ff53f7d702decf35d92a9"
SUPERVISOR_SHA256 = "2f830cca215bb9b77775db5737c26c50dbd021eb27f760c9ec7d70d63bb46749"
DRIVER_SHA256 = "30d85214400e9ce7ef4677501983e34a739595eb97947a2f42ab1d2b88811644"

# Formal evidence pins intentionally remain empty.  Empty means no connection.
HOSTKEY_INVENTORY_PATH = LOCAL_ROOT / "configs/stage1_v6_node_hostkey_inventory.json"
HOSTKEY_INVENTORY_SHA256 = ""
RUNTIME_INDEX_PATH = LOCAL_ROOT / "configs/stage1_v6_runtime_file_index.json"
RUNTIME_INDEX_SHA256 = ""
RUNTIME_COLLECTION_PATH = LOCAL_ROOT / "configs/stage1_v6_runtime_collection.json"
RUNTIME_COLLECTION_SHA256 = ""
EXTERNAL_REVIEW_PATH = LOCAL_ROOT / "configs/stage1_v6_runtime_external_review.json"
EXTERNAL_REVIEW_SHA256 = ""
REVIEWED_MANIFEST_PATH = LOCAL_ROOT / "configs/stage1_v6_runtime_reviewed_manifest.json"
REVIEWED_MANIFEST_SHA256 = ""

REMOTE_ROOT_HELPER = (
    "/usr/local/libexec/sensing-compressibility/stage1_v10k_runtime_v6_root_helper.py"
)
REMOTE_ROOT_PYTHON = "/usr/bin/python3"
RUNTIME_PARENT = "/var/lib/sensing-compressibility/runtime-v6"
NICE_PATH = "/usr/bin/nice"
TASKSET_PATH = "/usr/bin/taskset"
TIME_PATH = "/usr/bin/time"
ENV_PATH = "/usr/bin/env"
BASH_PATH = "/bin/bash"
OUTER_SHELL = (
    'set -Eeuo pipefail; ulimit -Sn "$1"; ulimit -Hn "$1"; shift; exec /usr/bin/env -i "$@"'
)


class DispatchError(RuntimeError):
    """A V6 trust, evidence or ordering boundary is not satisfied."""


class UnknownSmokeActiveError(DispatchError):
    """A pre-claim smoke invocation may still be active and must not be retried."""


@dataclass(frozen=True)
class InvocationRequest:
    """Credential-free request passed to a separately reviewed adapter."""

    node: str
    argv: tuple[str, ...]
    hostkey_algorithm: str
    hostkey_public_key: str
    hostkey_fingerprint_sha256: str
    pre_exec_file_pins: tuple[tuple[str, str], ...]
    pre_exec_verification: str
    credential_channel: str
    expected_stdout_schema: str
    read_only: bool
    persistent_effect_allowed: bool


@dataclass(frozen=True)
class InvocationResult:
    returncode: int
    stdout: bytes
    stderr: bytes
    observed_hostkey_fingerprint_sha256: str
    verified_pre_exec_file_pins: tuple[tuple[str, str], ...]


class SecretStdinTransport(Protocol):
    """Reviewed adapter interface; secrets never enter this controller."""

    def invoke(self, request: InvocationRequest) -> InvocationResult: ...


@dataclass(frozen=True)
class RuntimeDocuments:
    index: dict[str, Any]
    index_payload: bytes
    collection: dict[str, Any]
    collection_payload: bytes
    review: dict[str, Any]
    review_payload: bytes
    manifest: dict[str, Any]
    manifest_payload: bytes


@dataclass(frozen=True)
class AllNodeSmokeBundle:
    aggregate: dict[str, Any]
    aggregate_payload: bytes
    node_payloads: Mapping[str, bytes]


def _stable_bytes(path: Path, expected_sha256: str, label: str) -> bytes:
    if (
        not path.is_absolute()
        or path.is_symlink()
        or not isinstance(expected_sha256, str)
        or len(expected_sha256) != 64
    ):
        raise DispatchError(f"{label} path or fingerprint is not sealed")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise DispatchError(f"{label} is not regular")
        digest = hashlib.sha256()
        chunks: list[bytes] = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
            digest.update(chunk)
        after = os.fstat(descriptor)
        if (before.st_dev, before.st_ino, before.st_size) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
        ):
            raise DispatchError(f"{label} changed during stable read")
        payload = b"".join(chunks)
        if len(payload) != before.st_size or digest.hexdigest() != expected_sha256:
            raise DispatchError(f"{label} fingerprint differs")
        return payload
    finally:
        os.close(descriptor)


def _exec_contract() -> ModuleType:
    payload = _stable_bytes(CONTRACT_PATH.absolute(), CONTRACT_SHA256, "V6 contract")
    module = ModuleType("stage1_v10k_runtime_v6_contract_for_dispatcher")
    module.__file__ = str(CONTRACT_PATH)
    module.__package__ = ""
    exec(compile(payload, str(CONTRACT_PATH), "exec", dont_inherit=True), module.__dict__)
    return module


def _literal_assignment(payload: bytes, name: str, label: str) -> str:
    try:
        tree = ast.parse(payload.decode("utf-8"), filename=label)
    except (UnicodeDecodeError, SyntaxError) as exc:
        raise DispatchError(f"{label} is not parseable Python") from exc
    values = [
        node.value.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    ]
    if len(values) != 1:
        raise DispatchError(f"{label} {name} assignment is not unique and literal")
    return values[0]


def verify_local_component_closure() -> ModuleType:
    contract = _exec_contract()
    helper = _stable_bytes(ROOT_HELPER_PATH.absolute(), ROOT_HELPER_SHA256, "V6 root helper")
    supervisor = _stable_bytes(SUPERVISOR_PATH.absolute(), SUPERVISOR_SHA256, "V6 supervisor")
    driver = _stable_bytes(DRIVER_PATH.absolute(), DRIVER_SHA256, "V6 runtime driver")
    if _literal_assignment(helper, "CONTRACT_SHA256", "V6 root helper") != CONTRACT_SHA256:
        raise DispatchError("V6 root helper does not cross-pin the contract")
    if _literal_assignment(supervisor, "CONTRACT_SHA256", "V6 supervisor") != CONTRACT_SHA256:
        raise DispatchError("V6 supervisor does not cross-pin the contract")
    if _literal_assignment(driver, "SUPERVISOR_SHA256", "V6 runtime driver") != SUPERVISOR_SHA256:
        raise DispatchError("V6 runtime driver does not cross-pin the supervisor")
    return contract


def _load_json(payload: bytes, label: str) -> Any:
    try:
        return json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DispatchError(f"{label} is not JSON") from exc


def load_reviewed_documents() -> tuple[ModuleType, RuntimeDocuments]:
    contract = verify_local_component_closure()
    index_payload = _stable_bytes(RUNTIME_INDEX_PATH, RUNTIME_INDEX_SHA256, "runtime file index")
    collection_payload = _stable_bytes(
        RUNTIME_COLLECTION_PATH, RUNTIME_COLLECTION_SHA256, "runtime collection"
    )
    review_payload = _stable_bytes(EXTERNAL_REVIEW_PATH, EXTERNAL_REVIEW_SHA256, "external review")
    manifest_payload = _stable_bytes(
        REVIEWED_MANIFEST_PATH, REVIEWED_MANIFEST_SHA256, "reviewed manifest"
    )
    try:
        index = contract.validate_runtime_index_payload(
            _load_json(index_payload, "runtime file index"), index_payload
        )
        collection = contract.validate_collection_payload(
            _load_json(collection_payload, "runtime collection"),
            collection_payload,
            index=index,
            index_payload=index_payload,
        )
        review = contract.validate_review_record(
            _load_json(review_payload, "external review"),
            review_payload,
            collection_payload=collection_payload,
            index_payload=index_payload,
        )
        derived = contract.derive_reviewed_manifest(
            index=index,
            index_payload=index_payload,
            collection=collection,
            collection_payload=collection_payload,
            review=review,
            review_payload=review_payload,
        )
        manifest = contract.validate_reviewed_manifest(
            _load_json(manifest_payload, "reviewed manifest"),
            manifest_payload,
            derived=derived,
        )
    except contract.ContractError as exc:
        raise DispatchError(f"reviewed V6 documents differ: {exc}") from exc
    return contract, RuntimeDocuments(
        index=index,
        index_payload=index_payload,
        collection=collection,
        collection_payload=collection_payload,
        review=review,
        review_payload=review_payload,
        manifest=manifest,
        manifest_payload=manifest_payload,
    )


def require_collection_trust_root() -> dict[str, dict[str, str]]:
    """Host-key inventory is the sole external identity needed pre-collection."""

    verify_local_component_closure()
    if len(HOSTKEY_INVENTORY_SHA256) != 64:
        raise DispatchError("node host-key inventory is not pinned; connection is forbidden")
    payload = _stable_bytes(
        HOSTKEY_INVENTORY_PATH,
        HOSTKEY_INVENTORY_SHA256,
        "node host-key inventory",
    )
    value = _load_json(payload, "node host-key inventory")
    if not isinstance(value, dict) or set(value) != {"schema", "nodes"}:
        raise DispatchError("node host-key inventory schema differs")
    if value["schema"] != "stage1_node_hostkey_inventory_v6":
        raise DispatchError("node host-key inventory schema differs")
    nodes = value["nodes"]
    if not isinstance(nodes, list) or len(nodes) != 7:
        raise DispatchError("node host-key inventory coverage differs")
    observed: list[str] = []
    by_node: dict[str, dict[str, str]] = {}
    for row in nodes:
        if not isinstance(row, dict) or set(row) != {
            "node",
            "algorithm",
            "public_key",
            "fingerprint_sha256",
        }:
            raise DispatchError("node host-key record schema differs")
        if row["node"] not in tuple(f"node{index:03d}" for index in range(1, 8)):
            raise DispatchError("node host-key name differs")
        if not all(isinstance(row[key], str) and row[key] for key in row):
            raise DispatchError("node host-key record contains an empty value")
        if row["algorithm"] not in {"ssh-ed25519", "ecdsa-sha2-nistp256"}:
            raise DispatchError("node host-key algorithm differs")
        if re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", row["public_key"]) is None:
            raise DispatchError("node host-key material is not canonical base64")
        if re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}={0,1}", row["fingerprint_sha256"]) is None:
            raise DispatchError("node host-key fingerprint differs")
        observed.append(row["node"])
        by_node[row["node"]] = row
    if observed != [f"node{index:03d}" for index in range(1, 8)]:
        raise DispatchError("node host-key inventory is not exact and sorted")
    return by_node


def _host_record(manifest: dict[str, Any], node: str) -> dict[str, Any]:
    record = next((row for row in manifest["observed_hosts"] if row["host"] == node), None)
    if record is None:
        raise DispatchError("reviewed host record is absent")
    return record


def build_supervisor_argv(
    contract: ModuleType,
    documents: RuntimeDocuments,
    *,
    node: str,
    cpu_set: tuple[int, ...],
) -> tuple[str, ...]:
    manifest = documents.manifest
    for label, value in (
        ("reviewed manifest", REVIEWED_MANIFEST_SHA256),
        ("runtime index", RUNTIME_INDEX_SHA256),
    ):
        try:
            contract.require_digest(value, f"{label} SHA256")
        except contract.ContractError as exc:
            raise DispatchError(str(exc)) from exc
    if (
        hashlib.sha256(documents.manifest_payload).hexdigest() != REVIEWED_MANIFEST_SHA256
        or hashlib.sha256(documents.index_payload).hexdigest() != RUNTIME_INDEX_SHA256
    ):
        raise DispatchError("supervisor documents differ from the formal pins")
    if len(cpu_set) != 12 or cpu_set != tuple(sorted(set(cpu_set))) or cpu_set[0] < 0:
        raise DispatchError("supervisor CPU set must contain 12 sorted unique CPUs")
    host = _host_record(manifest, node)
    runtime_root = f"{RUNTIME_PARENT}/{REVIEWED_MANIFEST_SHA256}"
    python = f"{runtime_root}/{manifest['python']['runtime_relpath']}"
    supervisor = f"{runtime_root}/{manifest['supervisor']['runtime_relpath']}"
    try:
        environment = contract.materialize_science_environment(
            manifest["science_environment"], runtime_root
        )
    except contract.ContractError as exc:
        raise DispatchError(f"science environment materialization differs: {exc}") from exc
    cpus = ",".join(map(str, cpu_set))
    command = (
        NICE_PATH,
        "-n",
        "5",
        TASKSET_PATH,
        "-c",
        cpus,
        TIME_PATH,
        "-v",
        "-o",
        "/dev/null",
        ENV_PATH,
        "-i",
        "PATH=/usr/bin:/bin",
        BASH_PATH,
        "--noprofile",
        "--norc",
        "-c",
        OUTER_SHELL,
        "stage1-v6-preclaim-smoke",
        str(manifest["rlimit_nofile"]),
        *(f"{key}={value}" for key, value in sorted(environment.items())),
        python,
        "-I",
        "-B",
        "-S",
        "-u",
        supervisor,
        "--mode",
        "preclaim-smoke",
        "--runtime-root",
        runtime_root,
        "--expected-manifest-sha256",
        REVIEWED_MANIFEST_SHA256,
        "--node",
        node,
        "--cpu-set",
        cpus,
    )
    if "--force" in command:
        raise DispatchError("V6 pre-claim smoke contains --force")
    try:
        contract.validate_linux_exec_budget(
            command,
            {},
            arg_max=host["arg_max"],
            page_size=host["page_size"],
        )
    except contract.ContractError as exc:
        raise DispatchError(f"supervisor exec budget differs: {exc}") from exc
    return command


def build_root_helper_argv(
    *,
    action: str,
    document_paths: Mapping[str, str],
) -> tuple[str, ...]:
    if action not in {"prepare", "audit", "probe-namespace"}:
        raise DispatchError("root helper action differs")
    for label, digest in (
        ("root helper", ROOT_HELPER_SHA256),
        ("runtime contract", CONTRACT_SHA256),
    ):
        if re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            raise DispatchError(f"{label} code fingerprint is not formally pinned")
    for label, digest in (
        ("runtime index", RUNTIME_INDEX_SHA256),
        ("runtime collection", RUNTIME_COLLECTION_SHA256),
        ("external review", EXTERNAL_REVIEW_SHA256),
        ("reviewed manifest", REVIEWED_MANIFEST_SHA256),
    ):
        if not isinstance(digest, str) or len(digest) != 64:
            raise DispatchError(f"{label} is not formally pinned")
    if set(document_paths) != {"index", "collection", "review", "manifest"}:
        raise DispatchError("root helper document path set differs")
    for path in document_paths.values():
        if (
            not isinstance(path, str)
            or not path.startswith("/")
            or "\x00" in path
            or "/../" in f"/{path.strip('/')}/"
            or "/./" in f"/{path.strip('/')}/"
        ):
            raise DispatchError("root helper document path is not canonical absolute")
    command = (
        "/usr/bin/sudo",
        "-S",
        "-p",
        "",
        REMOTE_ROOT_PYTHON,
        "-I",
        "-B",
        "-S",
        "-u",
        REMOTE_ROOT_HELPER,
        "--action",
        action,
        "--expected-root-helper-sha256",
        ROOT_HELPER_SHA256,
        "--expected-contract-sha256",
        CONTRACT_SHA256,
        "--runtime-index",
        document_paths["index"],
        "--expected-runtime-index-sha256",
        RUNTIME_INDEX_SHA256,
        "--collection",
        document_paths["collection"],
        "--expected-collection-sha256",
        RUNTIME_COLLECTION_SHA256,
        "--review",
        document_paths["review"],
        "--expected-review-sha256",
        EXTERNAL_REVIEW_SHA256,
        "--manifest",
        document_paths["manifest"],
        "--expected-manifest-sha256",
        REVIEWED_MANIFEST_SHA256,
    )
    if any(len(os.fsencode(argument)) + 1 > 16_384 for argument in command):
        raise DispatchError("root helper argv contains a non-short argument")
    return command


def run_all_node_preclaim_smoke(
    transport: SecretStdinTransport,
    *,
    cpu_sets: Mapping[str, tuple[int, ...]],
) -> AllNodeSmokeBundle:
    """Run exactly seven ephemeral smokes; never create a claim or intent."""

    hostkeys = require_collection_trust_root()
    contract, documents = load_reviewed_documents()
    expected_nodes = tuple(f"node{index:03d}" for index in range(1, 8))
    if set(cpu_sets) != set(expected_nodes):
        raise DispatchError("pre-claim smoke CPU allocation does not cover all seven nodes")
    node_payloads: dict[str, bytes] = {}
    for node in expected_nodes:
        runtime_root = f"{RUNTIME_PARENT}/{REVIEWED_MANIFEST_SHA256}"
        pre_exec_pins = (
            (
                f"{runtime_root}/{documents.manifest['supervisor']['runtime_relpath']}",
                documents.manifest["supervisor"]["sha256"],
            ),
            (
                f"{runtime_root}/{documents.manifest['runtime_contract']['runtime_relpath']}",
                documents.manifest["runtime_contract"]["sha256"],
            ),
            (
                f"{runtime_root}/{documents.manifest['python']['runtime_relpath']}",
                documents.manifest["python"]["sha256"],
            ),
        )
        command = build_supervisor_argv(
            contract,
            documents,
            node=node,
            cpu_set=cpu_sets[node],
        )
        request = InvocationRequest(
            node=node,
            argv=command,
            hostkey_algorithm=hostkeys[node]["algorithm"],
            hostkey_public_key=hostkeys[node]["public_key"],
            hostkey_fingerprint_sha256=hostkeys[node]["fingerprint_sha256"],
            pre_exec_file_pins=pre_exec_pins,
            pre_exec_verification="controller_stream_hash_immediately_before_exec",
            credential_channel="external_reviewed_secret_stdin",
            expected_stdout_schema=contract.SMOKE_SCHEMA,
            read_only=True,
            persistent_effect_allowed=False,
        )
        try:
            result = transport.invoke(request)
        except BaseException as exc:
            raise UnknownSmokeActiveError(
                f"pre-claim smoke transport became ambiguous on {node}; "
                "state is UNKNOWN_SMOKE_ACTIVE and retry is forbidden"
            ) from exc
        if type(result.returncode) is not int:
            raise DispatchError(f"node pre-claim smoke return code differs: {node}")
        if result.returncode == 3:
            try:
                unknown = _load_json(result.stdout, f"{node} unknown smoke receipt")
            except DispatchError as exc:
                raise UnknownSmokeActiveError(
                    f"node {node} reported an unparseable UNKNOWN_SMOKE_ACTIVE state"
                ) from exc
            expected_unknown_keys = {
                "schema",
                "error",
                "smoke_state",
                "retry_allowed",
                "claim_created",
                "intent_created",
                "science_started",
            }
            if (
                not isinstance(unknown, dict)
                or set(unknown) != expected_unknown_keys
                or unknown["schema"] != "stage1_runtime_preclaim_smoke_unknown_v6"
                or not isinstance(unknown["error"], str)
                or not unknown["error"]
                or unknown["smoke_state"] != "UNKNOWN_SMOKE_ACTIVE"
                or type(unknown["retry_allowed"]) is not bool
                or unknown["retry_allowed"] is not False
                or any(
                    type(unknown[key]) is not bool or unknown[key] is not False
                    for key in ("claim_created", "intent_created", "science_started")
                )
            ):
                raise UnknownSmokeActiveError(
                    f"node {node} reported a malformed UNKNOWN_SMOKE_ACTIVE state"
                )
            raise UnknownSmokeActiveError(
                f"node {node} smoke is UNKNOWN_SMOKE_ACTIVE; retry is forbidden"
            )
        if result.observed_hostkey_fingerprint_sha256 != hostkeys[node]["fingerprint_sha256"]:
            raise DispatchError(f"transport peer host-key identity differs: {node}")
        if result.verified_pre_exec_file_pins != pre_exec_pins:
            raise DispatchError(f"transport pre-exec stream hashes differ: {node}")
        if result.returncode != 0:
            raise DispatchError(f"node pre-claim smoke failed before any claim: {node}")
        try:
            parsed = _load_json(result.stdout, f"{node} pre-claim smoke")
            contract.validate_node_smoke_receipt(
                parsed,
                result.stdout,
                node=node,
                manifest_sha256=REVIEWED_MANIFEST_SHA256,
                runtime_index_sha256=RUNTIME_INDEX_SHA256,
            )
        except contract.ContractError as exc:
            raise DispatchError(f"node pre-claim smoke receipt differs: {node}: {exc}") from exc
        node_payloads[node] = result.stdout
    try:
        aggregate = contract.derive_all_node_smoke_receipt(
            manifest_sha256=REVIEWED_MANIFEST_SHA256,
            runtime_index_sha256=RUNTIME_INDEX_SHA256,
            node_payloads=node_payloads,
        )
        aggregate_payload = contract.canonical_document(aggregate)
        contract.validate_all_node_smoke_receipt(
            aggregate,
            aggregate_payload,
            derived=aggregate,
        )
    except contract.ContractError as exc:
        raise DispatchError(f"all-node smoke derivation differs: {exc}") from exc
    return AllNodeSmokeBundle(aggregate, aggregate_payload, node_payloads)


class UnconfiguredTransport:
    def invoke(self, request: InvocationRequest) -> InvocationResult:
        del request
        raise DispatchError(
            "reviewed secret-stdin transport is not installed; sudo-S capability probe is pending"
        )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(add_help=False, description=__doc__)
    parser.add_argument("--sealed-help", action="store_true")
    parser.add_argument("--preclaim-smoke-all-nodes", action="store_true")
    parser.add_argument("--force", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        if args.force:
            raise DispatchError("--force is forbidden")
        verify_local_component_closure()
        if args.sealed_help:
            print(
                json.dumps(
                    {
                        "schema": "stage1_runtime_dispatcher_help_v6",
                        "science_launch_available": False,
                        "preclaim_smoke_available_after_live_review": False,
                        "formal_runtime_pins_populated": False,
                        "transport": "external_reviewed_secret_stdin_pending",
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
            )
            return 0
        if not args.preclaim_smoke_all_nodes:
            raise DispatchError("no V6 action was selected; science launch is disabled")
        cpu_sets = {node: tuple(range(12)) for node in (f"node{i:03d}" for i in range(1, 8))}
        run_all_node_preclaim_smoke(UnconfiguredTransport(), cpu_sets=cpu_sets)
        raise DispatchError("unreachable V6 candidate state")
    except UnknownSmokeActiveError as exc:
        print(
            json.dumps(
                {
                    "schema": "stage1_runtime_dispatcher_unknown_v6",
                    "error": str(exc),
                    "smoke_state": "UNKNOWN_SMOKE_ACTIVE",
                    "retry_allowed": False,
                    "connection_attempted": True,
                    "claim_created": False,
                    "intent_created": False,
                    "science_started": False,
                },
                sort_keys=True,
                separators=(",", ":"),
            )
        )
        return 3
    except (DispatchError, OSError, ValueError) as exc:
        print(
            json.dumps(
                {
                    "schema": "stage1_runtime_dispatcher_blocked_v6",
                    "error": str(exc),
                    "connection_attempted": False,
                    "claim_created": False,
                    "intent_created": False,
                    "science_started": False,
                },
                sort_keys=True,
                separators=(",", ":"),
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
