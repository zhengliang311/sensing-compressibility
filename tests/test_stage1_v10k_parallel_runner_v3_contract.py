from __future__ import annotations

import hashlib
import inspect
import json
from argparse import Namespace
from pathlib import Path

import pytest

from scripts.revision import stage1_v10k_direct_runner as original_runner
from scripts.revision import stage1_v10k_parallel_runner_v3 as runner

ORIGINAL_RUNNER_SHA256 = "cc8db424a00bc58d0f3e0901172bcd9bdebf3a73da25cbf09789ebcf2a8b6cf4"


def test_original_runner_remains_byte_identical() -> None:
    root = Path(__file__).resolve().parents[1]
    original = root / "scripts/revision/stage1_v10k_direct_runner.py"
    assert hashlib.sha256(original.read_bytes()).hexdigest() == ORIGINAL_RUNNER_SHA256


def test_parallel_v3_lock_set_is_one_node_lock_plus_twelve_cpu_locks(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(runner, "CANONICAL_ROOT", tmp_path)
    cpus = tuple(range(12))

    paths = runner.resource_lock_paths("node003", cpus)

    resource_root = tmp_path / ".direct_locks/resources"
    assert len(paths) == 13
    assert len(set(paths)) == 13
    assert paths[0] == resource_root / "node003.v10k.lock"
    assert paths[1:] == tuple(
        resource_root / f"node003.cpu{cpu:03d}.lock" for cpu in cpus
    )
    assert all("node003" in path.name for path in paths)
    assert not any(path.name == "stage1_v10k.lock" for path in paths)


@pytest.mark.parametrize(
    ("node", "cpus"),
    [
        ("node008", tuple(range(12))),
        ("node001", tuple(range(11))),
        ("node001", tuple(range(11)) + (10,)),
        ("node001", tuple(range(-1, 11))),
    ],
)
def test_parallel_v3_lock_set_rejects_invalid_resources(
    node: str,
    cpus: tuple[int, ...],
) -> None:
    with pytest.raises(runner.DirectRunError):
        runner.resource_lock_paths(node, cpus)


def test_parallel_orphan_markers_are_isolated_by_run_id(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(runner, "CANONICAL_ROOT", tmp_path)
    first = runner.parallel_orphan_marker_path("run_a")
    second = runner.parallel_orphan_marker_path("run_b")

    expected_dir = tmp_path / ".direct_locks/stage1_v10k_orphans"
    assert first == expected_dir / "run_a.json"
    assert second == expected_dir / "run_b.json"
    assert first != second
    assert runner.unresolved_parallel_orphan_markers() == ()

    first.write_text("{}\n", encoding="utf-8")
    assert runner.unresolved_parallel_orphan_markers() == (first,)


@pytest.mark.parametrize("run_id", ["", "../escape", "bad/run", " bad"])
def test_parallel_orphan_marker_rejects_unsafe_run_ids(run_id: str) -> None:
    with pytest.raises(runner.DirectRunError):
        runner.parallel_orphan_marker_path(run_id)


def test_parallel_protocol_parameter_is_fail_closed() -> None:
    with pytest.raises(runner.DirectRunError, match="execution protocol"):
        runner.validate_contract(Namespace(execution_protocol="not_parallel_v3"))


def test_transition_claim_is_bound_to_exact_run_node_cpu_and_payload_hash(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(runner, "CANONICAL_ROOT", tmp_path)
    transition_id = "c" * 64
    claim_path = (
        tmp_path / ".direct_transition_claims/stage1_v10k" / f"{transition_id}.json"
    )
    claim_path.parent.mkdir(parents=True)
    payload = {
        "state": "TRANSITION_CLAIMED",
        "transition_id": transition_id,
        "transition_evidence_sha256": "d" * 64,
        "transition_generation": 7,
        "batch_id": runner.BATCH_ID,
        "prefix": "all4_w10_10500000_10531250_recert_r2",
        "interval": [1.05, 1.053125],
        "run_id": "pv3_10500000_10531250_20260901T020000Z_deadbeef",
        "node": "node003",
        "cpu_set": list(range(12)),
        "maximum_concurrent_executions": 3,
        "execution_protocol": runner.EXECUTION_PROTOCOL,
        "resource_lock_protocol": runner.RESOURCE_LOCK_PROTOCOL,
        "automatic_retry_forbidden": True,
    }
    claim_path.write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")
    args = Namespace(
        batch_id=runner.BATCH_ID,
        transition_id=transition_id,
        transition_evidence_sha256="d" * 64,
        transition_claim_payload_sha256=runner.sha256_file(claim_path),
        transition_generation=7,
        max_concurrent_executions=3,
        transition_claim_path=str(claim_path),
        prefix=payload["prefix"],
        lower=1.05,
        upper=1.053125,
        run_id=payload["run_id"],
        expected_node="node003",
    )
    identity = runner.validate_transition_claim(args, tuple(range(12)))
    assert identity["transition_claim_payload_sha256"] == runner.sha256_file(claim_path)

    args.expected_node = "node004"
    with pytest.raises(runner.DirectRunError, match="claim identity differs"):
        runner.validate_transition_claim(args, tuple(range(12)))


def test_parallel_protocol_is_explicit_in_receipt_heartbeat_and_orphan_evidence() -> None:
    source = Path(runner.__file__).read_text(encoding="utf-8")
    main_source = inspect.getsource(runner.main)
    heartbeat_source = inspect.getsource(runner.heartbeat)

    assert runner.EXECUTION_PROTOCOL == "parallel_v3"
    assert runner.RESOURCE_LOCK_PROTOCOL == "one_v10k_per_node_plus_12_cpu_locks_v1"
    assert 'parser.add_argument("--execution-protocol"' in main_source
    assert '"execution_protocol": EXECUTION_PROTOCOL' in main_source
    assert '"resource_lock_protocol": RESOURCE_LOCK_PROTOCOL' in main_source
    assert "execution_protocol=EXECUTION_PROTOCOL" in heartbeat_source
    assert "resource_lock_protocol=RESOURCE_LOCK_PROTOCOL" in heartbeat_source
    assert "parallel_orphan_marker_path(args.run_id)" in main_source
    assert "atomic_json_no_replace(" in main_source
    assert "parallel_orphan_marker_path(args.run_id)," in main_source
    assert 'CANONICAL_ROOT / ".direct_locks/stage1_v10k.lock"' not in source


def test_same_node_process_guard_and_scientific_contract_remain_unchanged() -> None:
    main_source = inspect.getsource(runner.main)
    publish_source = inspect.getsource(runner.publish_no_replace)

    assert "fail_on_v10k_process_conflict()" in main_source
    assert runner.HEARTBEAT_SECONDS == 300
    assert runner.WATCHDOG_SECONDS == 82800
    assert runner.EXPECTED_PARSEVAL_TOTAL_ENERGY == 15915.344416774478
    assert '"--tol"' in main_source and '"1e-9"' in main_source
    assert '"--max-relative-residual"' in main_source and '"1e-7"' in main_source
    assert publish_source.index('staged["npz"]') < publish_source.index('staged["time"]')
    assert publish_source.index('staged["time"]') < publish_source.index('staged["json"]')

UNCHANGED_SAFETY_FUNCTIONS = (
    "atomic_json_no_replace",
    "fail_on_scheduler_conflict",
    "fail_on_v10k_process_conflict",
    "publish_no_replace",
    "resource_snapshot",
    "terminate_process_group",
    "validate_compute_chain",
    "validate_staged_result",
    "verify_dependency_hashes",
)


@pytest.mark.parametrize("function_name", UNCHANGED_SAFETY_FUNCTIONS)
def test_non_parallel_safety_functions_are_byte_for_byte_unchanged(
    function_name: str,
) -> None:
    assert inspect.getsource(getattr(runner, function_name)) == inspect.getsource(
        getattr(original_runner, function_name)
    )


def test_numerical_and_watchdog_constants_are_unchanged() -> None:
    constant_names = (
        "EXPECTED_SOLVER_SHA256",
        "EXPECTED_PARSEVAL_TOTAL_ENERGY",
        "EXPECTED_MATRIX_SHA256",
        "SPECTRAL_CONTRACT",
        "BACKEND",
        "HEARTBEAT_SECONDS",
        "WATCHDOG_SECONDS",
        "SCHEDULER_POLL_SECONDS",
        "TERMINATION_GRACE_SECONDS",
        "MIN_AVAILABLE_KIB",
        "MIN_FREE_DISK_KIB",
        "MAX_LOAD_FRACTION",
    )
    for name in constant_names:
        assert getattr(runner, name) == getattr(original_runner, name)
