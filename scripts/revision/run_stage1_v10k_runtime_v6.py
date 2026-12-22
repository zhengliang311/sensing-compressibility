"""Stage-1 V6 pre-claim ordering coordinator candidate.

The coordinator deliberately implements no durable claim writer and no live
science launcher.  Its auditable sequencing primitive proves that fresh
supervisor-equivalent evidence from all seven nodes is validated before any
claim, transition, intent or potentially ambiguous launch invocation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

REVISION = Path(__file__).resolve().parent
DISPATCHER_PATH = REVISION / "dispatch_stage1_v10k_runtime_v6.py"
CONTRACT_PATH = REVISION / "stage1_v10k_runtime_v6_contract.py"
DISPATCHER_SHA256 = "df0581eeb7441ef52a24d348fb26bbdedb0cfc569895727d655c522d226319c6"
CONTRACT_SHA256 = "65c965e49ba89db0cfab79ca6b733080539f96f5ae5333b814940864c0fb202e"
SMOKE_MAX_AGE = timedelta(minutes=10)


class CoordinationError(RuntimeError):
    """The V6 evidence or sequencing contract is not satisfied."""


class UnknownActiveError(CoordinationError):
    """A launch invocation began and its state must never be guessed/retried."""


class UnknownSmokeActiveError(UnknownActiveError):
    """A pre-claim smoke may remain active and the sequence must not be retried."""


@dataclass(frozen=True)
class SequencedOutcome:
    smoke_sha256: str
    claim: Mapping[str, Any]
    transition: Mapping[str, Any]
    invocation_result: Any


def _stable_source(path: Path, expected_sha256: str, label: str) -> bytes:
    if path.is_symlink() or len(expected_sha256) != 64:
        raise CoordinationError(f"{label} is not sealed")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise CoordinationError(f"{label} is not regular")
        digest = hashlib.sha256()
        chunks: list[bytes] = []
        while True:
            block = os.read(descriptor, 1024 * 1024)
            if not block:
                break
            digest.update(block)
            chunks.append(block)
        after = os.fstat(descriptor)
        if (before.st_dev, before.st_ino, before.st_size) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
        ):
            raise CoordinationError(f"{label} changed during stable read")
        payload = b"".join(chunks)
        if len(payload) != before.st_size or digest.hexdigest() != expected_sha256:
            raise CoordinationError(f"{label} fingerprint differs")
        return payload
    finally:
        os.close(descriptor)


def _load_verified_module(name: str, path: Path, digest: str) -> ModuleType:
    payload = _stable_source(path, digest, name)
    module = ModuleType(name)
    module.__file__ = str(path)
    module.__package__ = ""
    previous = sys.modules.get(name)
    sys.modules[name] = module
    try:
        exec(compile(payload, str(path), "exec", dont_inherit=True), module.__dict__)
    except BaseException:
        if previous is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous
        raise
    return module


def load_local_closure() -> tuple[ModuleType, ModuleType]:
    contract = _load_verified_module(
        "stage1_v10k_runtime_v6_contract_for_coordinator",
        CONTRACT_PATH,
        CONTRACT_SHA256,
    )
    dispatcher = _load_verified_module(
        "dispatch_stage1_v10k_runtime_v6_for_coordinator",
        DISPATCHER_PATH,
        DISPATCHER_SHA256,
    )
    if dispatcher.CONTRACT_SHA256 != CONTRACT_SHA256:
        raise CoordinationError("V6 coordinator/dispatcher contract pins differ")
    return contract, dispatcher


def _utc(value: object, label: str) -> datetime:
    if not isinstance(value, str):
        raise CoordinationError(f"{label} is not a UTC timestamp")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except ValueError as exc:
        raise CoordinationError(f"{label} is not canonical UTC") from exc
    return parsed


def validate_fresh_smoke_bundle(
    contract: ModuleType,
    bundle: Any,
    *,
    now: datetime,
) -> str:
    if now.tzinfo is None or now.utcoffset() != timedelta(0):
        raise CoordinationError("coordinator clock is not timezone-aware UTC")
    if not isinstance(bundle, object) or not all(
        hasattr(bundle, name) for name in ("aggregate", "aggregate_payload", "node_payloads")
    ):
        raise CoordinationError("all-node smoke bundle type differs")
    try:
        derived = contract.derive_all_node_smoke_receipt(
            manifest_sha256=bundle.aggregate["manifest_sha256"],
            runtime_index_sha256=bundle.aggregate["runtime_index_sha256"],
            node_payloads=bundle.node_payloads,
        )
        contract.validate_all_node_smoke_receipt(
            bundle.aggregate,
            bundle.aggregate_payload,
            derived=derived,
        )
    except (KeyError, TypeError, contract.ContractError) as exc:
        raise CoordinationError(f"all-node smoke bundle differs: {exc}") from exc
    first = _utc(bundle.aggregate["first_observed_at_utc"], "first smoke timestamp")
    last = _utc(bundle.aggregate["last_observed_at_utc"], "last smoke timestamp")
    if last < first or last > now + timedelta(seconds=5) or now - first > SMOKE_MAX_AGE:
        raise CoordinationError("all-node smoke bundle is future-dated, stale or inverted")
    return hashlib.sha256(bundle.aggregate_payload).hexdigest()


def _validate_claim(value: object, smoke_sha256: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != {
        "schema",
        "smoke_sha256",
        "maximum_concurrent_v10k",
        "resource_lock_count",
        "force_allowed",
        "claim_created",
    }:
        raise CoordinationError("post-smoke claim schema differs")
    if (
        value["schema"] != "stage1_v10k_runtime_claim_v6"
        or value["smoke_sha256"] != smoke_sha256
        or type(value["maximum_concurrent_v10k"]) is not int
        or value["maximum_concurrent_v10k"] != 1
        or type(value["resource_lock_count"]) is not int
        or value["resource_lock_count"] != 13
        or type(value["force_allowed"]) is not bool
        or value["force_allowed"] is not False
        or type(value["claim_created"]) is not bool
        or value["claim_created"] is not True
    ):
        raise CoordinationError("post-smoke claim identity differs")
    return value


def _validate_transition(value: object, smoke_sha256: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != {
        "schema",
        "smoke_sha256",
        "maximum_concurrent_v10k",
        "resource_lock_count",
        "force_allowed",
        "transition_created",
        "intent_created",
    }:
        raise CoordinationError("post-smoke transition schema differs")
    if (
        value["schema"] != "stage1_v10k_runtime_transition_v6"
        or value["smoke_sha256"] != smoke_sha256
        or type(value["maximum_concurrent_v10k"]) is not int
        or value["maximum_concurrent_v10k"] != 1
        or type(value["resource_lock_count"]) is not int
        or value["resource_lock_count"] != 13
        or type(value["force_allowed"]) is not bool
        or value["force_allowed"] is not False
        or type(value["transition_created"]) is not bool
        or value["transition_created"] is not True
        or type(value["intent_created"]) is not bool
        or value["intent_created"] is not True
    ):
        raise CoordinationError("post-smoke transition identity differs")
    return value


def sequence_preclaim_before_persistence(
    contract: ModuleType,
    *,
    preclaim_action: Callable[[], Any],
    claim_action: Callable[[str], object],
    transition_action: Callable[[Mapping[str, Any], str], object],
    invocation_action: Callable[[Mapping[str, Any]], Any],
    now: datetime | None = None,
) -> SequencedOutcome:
    """The sole V6 ordering primitive; no callback is retried automatically."""

    bundle = preclaim_action()
    validation_time = datetime.now(UTC) if now is None else now
    smoke_sha256 = validate_fresh_smoke_bundle(contract, bundle, now=validation_time)
    try:
        claim = _validate_claim(claim_action(smoke_sha256), smoke_sha256)
    except BaseException as exc:
        raise UnknownActiveError(
            "durable claim invocation began; state is UNKNOWN_ACTIVE and must not be retried"
        ) from exc
    try:
        transition = _validate_transition(transition_action(claim, smoke_sha256), smoke_sha256)
    except BaseException as exc:
        raise UnknownActiveError(
            "transition/intent invocation began; state is UNKNOWN_ACTIVE and must not be retried"
        ) from exc
    try:
        result = invocation_action(transition)
    except BaseException as exc:
        raise UnknownActiveError(
            "science invocation began; state is UNKNOWN_ACTIVE and must not be retried"
        ) from exc
    return SequencedOutcome(smoke_sha256, claim, transition, result)


def _persistence_disabled(*_args: object, **_kwargs: object) -> object:
    raise CoordinationError("V6 durable claims and science launch remain disabled")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(add_help=False, description=__doc__)
    parser.add_argument("--sealed-help", action="store_true")
    parser.add_argument("--launch-next", action="store_true")
    parser.add_argument("--force", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        if args.force:
            raise CoordinationError("--force is forbidden")
        contract, dispatcher = load_local_closure()
        if args.sealed_help:
            print(
                json.dumps(
                    {
                        "schema": "stage1_runtime_coordinator_help_v6",
                        "science_launch_available": False,
                        "ordering": "all_node_smoke_before_claim_transition_intent",
                        "unknown_active_retry_allowed": False,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
            )
            return 0
        if not args.launch_next:
            raise CoordinationError("no V6 action selected; science launch is disabled")
        cpu_sets = {
            node: tuple(range(12)) for node in (f"node{index:03d}" for index in range(1, 8))
        }
        try:
            sequence_preclaim_before_persistence(
                contract,
                preclaim_action=lambda: dispatcher.run_all_node_preclaim_smoke(
                    dispatcher.UnconfiguredTransport(), cpu_sets=cpu_sets
                ),
                claim_action=_persistence_disabled,
                transition_action=_persistence_disabled,
                invocation_action=_persistence_disabled,
            )
        except dispatcher.UnknownSmokeActiveError as exc:
            raise UnknownSmokeActiveError(
                "V6 pre-claim smoke is UNKNOWN_SMOKE_ACTIVE and must not be retried"
            ) from exc
        except dispatcher.DispatchError as exc:
            raise CoordinationError(f"V6 pre-claim action is blocked: {exc}") from exc
        raise CoordinationError("unreachable V6 candidate state")
    except UnknownSmokeActiveError as exc:
        print(
            json.dumps(
                {
                    "schema": "stage1_runtime_coordinator_unknown_smoke_v6",
                    "error": str(exc),
                    "smoke_state": "UNKNOWN_SMOKE_ACTIVE",
                    "retry_allowed": False,
                    "connection_attempted": True,
                    "claim_created": False,
                    "transition_created": False,
                    "intent_created": False,
                    "science_started": False,
                },
                sort_keys=True,
                separators=(",", ":"),
            )
        )
        return 3
    except UnknownActiveError as exc:
        print(
            json.dumps(
                {
                    "schema": "stage1_runtime_coordinator_unknown_v6",
                    "error": str(exc),
                    "state": "UNKNOWN_ACTIVE",
                    "retry_allowed": False,
                    "connection_attempted": True,
                    "claim_created": False,
                    "transition_created": False,
                    "intent_created": False,
                    "science_started": False,
                },
                sort_keys=True,
                separators=(",", ":"),
            )
        )
        return 3
    except (CoordinationError, OSError, ValueError) as exc:
        print(
            json.dumps(
                {
                    "schema": "stage1_runtime_coordinator_blocked_v6",
                    "error": str(exc),
                    "connection_attempted": False,
                    "claim_created": False,
                    "transition_created": False,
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
