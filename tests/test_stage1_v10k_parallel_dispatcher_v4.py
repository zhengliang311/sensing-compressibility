from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = ROOT / "scripts" / "revision"
SCRIPT = SCRIPT_DIR / "dispatch_stage1_v10k_parallel_v4_via_gpu2.py"
sys.path.insert(0, str(SCRIPT_DIR))
SPEC = importlib.util.spec_from_file_location("stage1_parallel_dispatcher_v4", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
dispatcher = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = dispatcher
SPEC.loader.exec_module(dispatcher)


def contract(**overrides: object) -> argparse.Namespace:
    values: dict[str, object] = {
        "prefix": dispatcher.TARGET_PREFIX,
        "lower": 0.75,
        "upper": 0.775,
        "batch_id": dispatcher.APPROVED_BATCH_ID,
        "recovery_of_prefix": dispatcher.SUPERSEDES_PREFIX,
        "recovery_of_run_id": dispatcher.SUPERSEDES_RUN_ID,
        "recovery_of_transition_id": dispatcher.SUPERSEDES_TRANSITION_ID,
        "recovery_disposition": dispatcher.RECOVERY_DISPOSITION,
        "recovery_depth": dispatcher.RECOVERY_DEPTH,
        "recovery_amendment_json": dispatcher.RECOVERY_AMENDMENT,
        "recovery_amendment_sha256": dispatcher.RECOVERY_AMENDMENT_SHA256,
        "claim_only_reconciliation_ledger": dispatcher.CLAIM_ONLY_RECONCILIATION,
        "claim_only_reconciliation_ledger_sha256": (
            dispatcher.CLAIM_ONLY_RECONCILIATION_SHA256
        ),
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def configure() -> None:
    dispatcher.configure_contract(contract())
    dispatcher.TRANSITION_ID = "a" * 64
    dispatcher.TRANSITION_EVIDENCE_SHA256 = "b" * 64
    dispatcher.TRANSITION_GENERATION = 7
    dispatcher.MAX_CONCURRENT_EXECUTIONS = 3
    dispatcher._sync_v3_contract()


def test_frozen_inputs_and_exact_r3_contract() -> None:
    dispatcher.configure_contract(contract())
    assert dispatcher.PREFIX == dispatcher.TARGET_PREFIX
    assert dispatcher.LOWER == 0.75
    assert dispatcher.UPPER == 0.775
    assert dispatcher.EXECUTION_PROTOCOL == "parallel_v3"
    assert dispatcher._sha256(dispatcher.BASE_DISPATCHER) == (
        dispatcher.BASE_DISPATCHER_SHA256
    )
    assert dispatcher._sha256(dispatcher.APPROVED_BATCH) == (
        dispatcher.APPROVED_BATCH_SHA256
    )
    assert dispatcher._sha256(dispatcher.RECOVERY_AMENDMENT) == (
        dispatcher.RECOVERY_AMENDMENT_SHA256
    )
    assert dispatcher._sha256(dispatcher.CLAIM_ONLY_RECONCILIATION) == (
        dispatcher.CLAIM_ONLY_RECONCILIATION_SHA256
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("prefix", "all4_w10_07500000_07750000_recert_r2"),
        ("upper", 0.7750001),
        ("recovery_of_prefix", "all4_w10_07500000_07750000_recert_r1"),
        ("recovery_of_run_id", "pv3_wrong"),
        ("recovery_of_transition_id", "0" * 64),
        ("recovery_disposition", "retryable"),
        ("recovery_depth", 2),
    ],
)
def test_contract_rejects_every_nonexact_target_or_lineage(
    field: str,
    value: object,
) -> None:
    with pytest.raises(dispatcher.SafetyError):
        dispatcher.configure_contract(contract(**{field: value}))


def test_contract_rejects_unpinned_amendment_or_ledger_hash() -> None:
    with pytest.raises(dispatcher.SafetyError, match="amendment SHA256"):
        dispatcher.configure_contract(contract(recovery_amendment_sha256="0" * 64))
    with pytest.raises(dispatcher.SafetyError, match="reconciliation SHA256"):
        dispatcher.configure_contract(
            contract(claim_only_reconciliation_ledger_sha256="0" * 64)
        )


def test_transition_claim_carries_exact_supersedes_lineage() -> None:
    configure()
    payload = dispatcher.transition_claim_payload(
        "node003",
        tuple(range(12)),
        "pv3_07500000_07750000_20260908T010203Z_deadbeef",
        {"verified": True},
    )
    assert payload["prefix"] == dispatcher.TARGET_PREFIX
    assert payload["execution_protocol"] == "parallel_v3"
    assert payload["dispatcher_control_protocol"] == (
        dispatcher.DISPATCHER_CONTROL_PROTOCOL
    )
    assert payload["supersedes"] == {
        "prefix": dispatcher.SUPERSEDES_PREFIX,
        "run_id": dispatcher.SUPERSEDES_RUN_ID,
        "transition_id": dispatcher.SUPERSEDES_TRANSITION_ID,
        "transition_evidence_sha256": (
            dispatcher.SUPERSEDES_TRANSITION_EVIDENCE_SHA256
        ),
        "transition_claim_sha256": dispatcher.SUPERSEDES_TRANSITION_CLAIM_SHA256,
        "disposition": dispatcher.RECOVERY_DISPOSITION,
        "scientific_run_started": False,
        "scientific_result_published": False,
        "recovery_depth": 1,
        "reconciliation_ledger_sha256": (
            dispatcher.CLAIM_ONLY_RECONCILIATION_SHA256
        ),
        "recovery_amendment_sha256": dispatcher.RECOVERY_AMENDMENT_SHA256,
    }


def test_launch_intent_carries_same_exact_supersedes_lineage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure()
    bundle = _bundle()
    claim_payload = dispatcher.transition_claim_payload(
        "node003",
        tuple(range(12)),
        "pv3_07500000_07750000_20260908T010203Z_deadbeef",
        {"verified": True},
    )
    claim = {
        "path": claim_payload["transition_claim_path"],
        "prefix_index_path": claim_payload["transition_claim_prefix_index_path"],
        "payload": claim_payload,
        "payload_sha256": "f" * 64,
    }

    class IntentSession:
        def node(self, _node: str, command: object, timeout: int) -> object:
            assert timeout == 60
            driver, arguments = command
            assert driver == dispatcher._v3.LAUNCH_INTENT
            payload = json.loads(base64.b64decode(arguments[1], validate=True))
            return dispatcher.Result(
                json.dumps({"created": True, "payload": payload}),
                "",
                0,
            )

    monkeypatch.setattr(
        dispatcher._v3,
        "python_command",
        lambda driver, *arguments: (driver, arguments),
    )
    intent = dispatcher.create_launch_intent(
        IntentSession(),
        "node003",
        tuple(range(12)),
        "pv3_07500000_07750000_20260908T010203Z_deadbeef",
        bundle,
        "1" * 64,
        {"cpu": "ok"},
        [{"available": True}],
        claim,
    )["payload"]
    assert intent["supersedes"] == claim_payload["supersedes"]
    assert intent["claim_only_reconciliation_ledger_sha256"] == (
        dispatcher.CLAIM_ONLY_RECONCILIATION_SHA256
    )
    assert intent["recovery_amendment_sha256"] == (
        dispatcher.RECOVERY_AMENDMENT_SHA256
    )
    assert intent["automatic_retry_forbidden"] is True


def _encode(value: object) -> str:
    return base64.b64encode(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).decode("ascii")


def _reconciled_attempt_fixture(root: Path) -> dict[str, object]:
    prefix = dispatcher._v3.RECONCILED_PRE_SCIENCE_PREFIX
    run_id = dispatcher._v3.RECONCILED_PRE_SCIENCE_RUN_ID
    intent = {
        "state": "LAUNCH_INTENT",
        "run_id": run_id,
        "prefix": prefix,
        "interval": list(dispatcher._v3.RECONCILED_PRE_SCIENCE_INTERVAL),
        "node": dispatcher._v3.RECONCILED_PRE_SCIENCE_NODE,
        "cpu_set": list(dispatcher._v3.RECONCILED_PRE_SCIENCE_CPU_SET),
        "automatic_retry_forbidden": True,
    }
    intent_raw = (json.dumps(intent, sort_keys=True) + "\n").encode()
    intent_path = root / ".direct_launch_intents/stage1_v10k" / f"{prefix}.json"
    intent_path.parent.mkdir(parents=True)
    intent_path.write_bytes(intent_raw)
    dispatch_dir = root / ".direct_dispatches/stage1_v10k" / run_id
    dispatch_dir.mkdir(parents=True)
    stdout_path = dispatch_dir / "supervisor.stdout.log"
    stderr_path = dispatch_dir / "supervisor.stderr.log"
    stdout_path.write_bytes(b"pre-science runner rejected a busy selected CPU\n")
    stderr_path.write_bytes(b"")
    return {
        "prefix": prefix,
        "run_id": run_id,
        "node": dispatcher._v3.RECONCILED_PRE_SCIENCE_NODE,
        "interval": list(dispatcher._v3.RECONCILED_PRE_SCIENCE_INTERVAL),
        "cpu_set": list(dispatcher._v3.RECONCILED_PRE_SCIENCE_CPU_SET),
        "intent_sha256": hashlib.sha256(intent_raw).hexdigest(),
        "intent_bytes": len(intent_raw),
        "stdout_sha256": hashlib.sha256(stdout_path.read_bytes()).hexdigest(),
        "stderr_sha256": hashlib.sha256(b"").hexdigest(),
        "stdout_bytes": stdout_path.stat().st_size,
        "stderr_bytes": 0,
    }


def _claim_only_fixture(root: Path) -> dict[str, Any]:
    dispatcher.configure_contract(contract())
    claim = dispatcher.RECOVERY_CONTRACT["ledger"]["claim_evidence"]["claim"]
    raw = base64.b64decode(claim["raw_base64"], validate=True)
    claim_path = (
        root
        / ".direct_transition_claims/stage1_v10k"
        / f"{dispatcher.SUPERSEDES_TRANSITION_ID}.json"
    )
    index_path = (
        root
        / ".direct_transition_claims/stage1_v10k_by_prefix"
        / f"{dispatcher.SUPERSEDES_PREFIX}.json"
    )
    claim_path.parent.mkdir(parents=True)
    index_path.parent.mkdir(parents=True)
    claim_path.write_bytes(raw)
    index_path.write_bytes(raw)
    (
        root
        / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/"
        "v10k_slepc_slices_r2"
    ).mkdir(parents=True)
    return dispatcher._consumed_claim_spec()


def _empty_all_nodes() -> dict[str, list[object]]:
    return {node: [] for node in dispatcher.ALL_NODES}


def _run_claim_audit(
    root: Path,
    *,
    consumed: dict[str, Any],
    reconciled: dict[str, object],
    samples: dict[str, dict[str, list[object]]] | None = None,
) -> subprocess.CompletedProcess[str]:
    samples = samples or {"sample_0": _empty_all_nodes(), "sample_1": _empty_all_nodes()}
    return subprocess.run(
        [
            sys.executable,
            "-c",
            dispatcher.GLOBAL_TRANSITION_CLAIM_AUDIT,
            str(root),
            _encode({}),
            _encode({}),
            dispatcher._v3.LEGACY_RUN_ID,
            dispatcher._v3.LEGACY_PREFIX,
            _encode(reconciled),
            _encode(_empty_all_nodes()),
            _encode(consumed),
            _encode(samples),
        ],
        text=True,
        capture_output=True,
        check=False,
    )


def test_global_claim_audit_closes_only_exact_certified_preintent_claim(
    tmp_path: Path,
) -> None:
    reconciled = _reconciled_attempt_fixture(tmp_path)
    consumed = _claim_only_fixture(tmp_path)
    result = _run_claim_audit(tmp_path, consumed=consumed, reconciled=reconciled)
    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(result.stdout)
    record = next(
        item
        for item in payload["records"]
        if item.get("prefix") == dispatcher.SUPERSEDES_PREFIX
    )
    assert record["classification"] == "certified_pre_intent_claim_consumed"
    assert record["launch_intent_present"] is False
    assert record["run_directory_present"] is False
    assert record["result_matches"] == []
    assert record["original_prefix_reusable"] is False


@pytest.mark.parametrize("mutation", ["claim", "intent", "run", "result", "process"])
def test_global_claim_audit_fails_closed_on_any_old_identity_evidence(
    tmp_path: Path,
    mutation: str,
) -> None:
    reconciled = _reconciled_attempt_fixture(tmp_path)
    consumed = _claim_only_fixture(tmp_path)
    samples = {"sample_0": _empty_all_nodes(), "sample_1": _empty_all_nodes()}
    if mutation == "claim":
        path = (
            tmp_path
            / ".direct_transition_claims/stage1_v10k"
            / f"{dispatcher.SUPERSEDES_TRANSITION_ID}.json"
        )
        path.write_bytes(path.read_bytes() + b" ")
    elif mutation == "intent":
        path = (
            tmp_path
            / ".direct_launch_intents/stage1_v10k"
            / f"{dispatcher.SUPERSEDES_PREFIX}.json"
        )
        path.write_text("{}", encoding="utf-8")
    elif mutation == "run":
        (
            tmp_path
            / ".direct_runs/stage1_v10k"
            / dispatcher.SUPERSEDES_RUN_ID
        ).mkdir(parents=True)
    elif mutation == "result":
        result_dir = (
            tmp_path
            / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/"
            "v10k_slepc_slices_r2"
        )
        (result_dir / f"{dispatcher.SUPERSEDES_PREFIX}.json").write_text(
            "{}",
            encoding="utf-8",
        )
    else:
        samples["sample_1"]["node003"] = [{"pid": 123, "argv": ["old"]}]
    result = _run_claim_audit(
        tmp_path,
        consumed=consumed,
        reconciled=reconciled,
        samples=samples,
    )
    assert result.returncode == 62
    payload = json.loads(result.stdout)
    assert any(
        item["error"] == "certified_pre_intent_claim_reconciliation_failed"
        for item in payload["unresolved"]
    )


class ScriptAuditSession:
    def node(self, _node: str, command: object, timeout: int) -> object:
        assert timeout == 60
        driver, arguments = command
        assert driver == dispatcher._v3.LAUNCH_SCRIPT_AUDIT
        return dispatcher.Result(
            json.dumps({"sha256": arguments[1], "syntax_returncode": 0}),
            "",
            0,
        )


def _bundle() -> object:
    return dispatcher.Bundle((), "c" * 64, "d" * 64, "e" * 64)


@pytest.mark.parametrize("failure_stage", ["script", "cpu", "resource"])
def test_every_late_failure_occurs_before_claim_creation(
    monkeypatch: pytest.MonkeyPatch,
    failure_stage: str,
) -> None:
    configure()
    session = ScriptAuditSession()
    bundle = _bundle()
    dispatcher._CAPTURED_BUNDLES[id(session)] = (bundle, "/bundle")
    calls: list[str] = []

    def python_command(driver: str, *arguments: str) -> object:
        if failure_stage == "script":
            return (driver, (arguments[0], "f" * 64))
        return (driver, arguments)

    def cpu(*_args: object, **_kwargs: object) -> dict[str, object]:
        calls.append("cpu")
        if failure_stage == "cpu":
            raise dispatcher.SafetyError("cpu failed before claim")
        return {"cpu": "ok"}

    def resource(*_args: object, **_kwargs: object) -> list[dict[str, object]]:
        calls.append("resource")
        if failure_stage == "resource":
            raise dispatcher.SafetyError("resource failed before claim")
        return [{"available": True}]

    def claim(*_args: object, **_kwargs: object) -> dict[str, object]:
        calls.append("claim")
        raise AssertionError("claim must not be reached")

    monkeypatch.setattr(dispatcher._v3, "python_command", python_command)
    monkeypatch.setattr(dispatcher._v3, "selected_cpu_recheck", cpu)
    monkeypatch.setattr(dispatcher._v3, "resource_lock_audit", resource)
    monkeypatch.setattr(dispatcher, "_create_precomputed_transition_claim", claim)
    with pytest.raises(dispatcher.SafetyError):
        dispatcher._create_transition_claim_after_preparation(
            session,
            "node003",
            tuple(range(12)),
            "pv3_07500000_07750000_20260908T010203Z_deadbeef",
            {"verified": True},
        )
    assert "claim" not in calls


def test_preclaim_order_is_script_then_cpu_then_resource_then_claim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure()
    order: list[str] = []

    class OrderedSession(ScriptAuditSession):
        def node(self, node: str, command: object, timeout: int) -> object:
            order.append("script")
            return super().node(node, command, timeout)

    session = OrderedSession()
    bundle = _bundle()
    dispatcher._CAPTURED_BUNDLES[id(session)] = (bundle, "/bundle")
    monkeypatch.setattr(
        dispatcher._v3,
        "python_command",
        lambda driver, *arguments: (driver, arguments),
    )
    monkeypatch.setattr(
        dispatcher._v3,
        "selected_cpu_recheck",
        lambda *_args, **_kwargs: order.append("cpu") or {"cpu": "ok"},
    )
    monkeypatch.setattr(
        dispatcher._v3,
        "resource_lock_audit",
        lambda *_args, **_kwargs: order.append("resource")
        or [{"available": True}],
    )

    def claim(
        _session: object,
        _node: str,
        payload: dict[str, Any],
        _payload_bytes: bytes,
        payload_sha256: str,
    ) -> dict[str, Any]:
        order.append("claim")
        return {
            "path": payload["transition_claim_path"],
            "prefix_index_path": payload["transition_claim_prefix_index_path"],
            "payload": payload,
            "payload_sha256": payload_sha256,
        }

    monkeypatch.setattr(dispatcher, "_create_precomputed_transition_claim", claim)
    created = dispatcher._create_transition_claim_after_preparation(
        session,
        "node003",
        tuple(range(12)),
        "pv3_07500000_07750000_20260908T010203Z_deadbeef",
        {"verified": True},
    )
    assert order == ["script", "cpu", "resource", "claim"]
    prepared = dispatcher._PREPARED_LAUNCHES[
        "pv3_07500000_07750000_20260908T010203Z_deadbeef"
    ]
    assert prepared.transition_claim_payload_sha256 == created["payload_sha256"]
    claim_hash_index = prepared.arguments.index(
        "--transition-claim-payload-sha256"
    ) + 1
    assert prepared.arguments[claim_hash_index] == created["payload_sha256"]
    assert hashlib.sha256(prepared.script.encode()).hexdigest() == (
        prepared.script_sha256
    )


def test_no_force_and_no_retry_tokens_in_v4_control_path() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    with pytest.raises(SystemExit):
        dispatcher.parse_args(
            [
                "--prefix",
                dispatcher.TARGET_PREFIX,
                "--lower",
                "0.75",
                "--upper",
                "0.775",
                "--force",
            ]
        )
    assert "automatic_retry_forbidden" in source
    assert "UNKNOWN_ACTIVE" in source


def test_only_canonical_ledger_cli_names_are_accepted() -> None:
    args = dispatcher.parse_args(
        [
            "--prefix",
            dispatcher.TARGET_PREFIX,
            "--lower",
            "0.75",
            "--upper",
            "0.775",
            "--claim-only-reconciliation-ledger",
            str(dispatcher.CLAIM_ONLY_RECONCILIATION),
            "--claim-only-reconciliation-ledger-sha256",
            dispatcher.CLAIM_ONLY_RECONCILIATION_SHA256,
        ]
    )
    assert args.claim_only_reconciliation_ledger == (
        dispatcher.CLAIM_ONLY_RECONCILIATION
    )
    with pytest.raises(SystemExit):
        dispatcher.parse_args(
            [
                "--prefix",
                dispatcher.TARGET_PREFIX,
                "--lower",
                "0.75",
                "--upper",
                "0.775",
                "--claim-only-reconciliation-json",
                str(dispatcher.CLAIM_ONLY_RECONCILIATION),
            ]
        )
