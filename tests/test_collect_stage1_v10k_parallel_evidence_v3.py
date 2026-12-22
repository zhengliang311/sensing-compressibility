from __future__ import annotations

import copy
import importlib.util
import os
import py_compile
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
REVISION = ROOT / "scripts/revision"
if str(REVISION) not in sys.path:
    sys.path.insert(0, str(REVISION))

import collect_stage1_v10k_parallel_evidence_v3 as collector  # noqa: E402


def _load_v1_test_helpers():
    path = ROOT / "tests/test_collect_stage1_v10k_parallel_evidence_v1.py"
    spec = importlib.util.spec_from_file_location("stage1_v1_test_helpers_for_v5", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


HELPERS = _load_v1_test_helpers()
NOW = datetime(2026, 9, 8, 12, 0, tzinfo=UTC)
NOW_TEXT = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def case_root() -> Path:
    return ROOT / "tests/fixtures/stage1_v5_runtime"


def _claim_audit() -> dict[str, object]:
    base = collector.BASE.COORDINATOR
    empty = {node: [] for node in collector.BASE.BASE.ALL_NODES}
    record = {
        "classification": "certified_pre_intent_claim_consumed",
        "prefix": base.CONSUMED_PREFIX,
        "run_id": base.CONSUMED_RUN_ID,
        "transition_id": base.CONSUMED_TRANSITION_ID,
        "claim_sha256": base.CONSUMED_CLAIM_SHA256,
        "launch_intent_present": False,
        "dispatch_directory_present": False,
        "run_directory_present": False,
        "runtime_claim_present": False,
        "result_matches": [],
        "process_samples": {
            "sample_0": copy.deepcopy(empty),
            "sample_1": copy.deepcopy(empty),
        },
        "scientific_run_started": False,
        "scientific_result_published": False,
        "automatic_retry_forbidden": True,
        "original_prefix_reusable": False,
        "errors": [],
    }
    return {"records": [record], "unresolved": []}


def _failed_record(tmp_path: Path, row: object) -> dict[str, object]:
    record, _receipt = HELPERS._terminal_record(
        tmp_path,
        row,
        collector.COORDINATOR.FAILED_RUN_ID,
        parallel=True,
    )
    cpus = [1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13]
    for label in ("intent", "receipt", "runner"):
        value = record[label]["value"]
        value["transition_id"] = collector.COORDINATOR.FAILED_TRANSITION_ID
        value["transition_evidence_sha256"] = (
            collector.COORDINATOR.FAILED_TRANSITION_EVIDENCE_SHA256
        )
        value["transition_claim_payload_sha256"] = (
            collector.COORDINATOR.FAILED_TRANSITION_CLAIM_SHA256
        )
        value["transition_claim_path"] = (
            f"{HELPERS.collector.EXPECTED_REMOTE_ROOT}/.direct_transition_claims/"
            f"stage1_v10k/{collector.COORDINATOR.FAILED_TRANSITION_ID}.json"
        )
        value["cpu_set"] = cpus
        value["node"] = "node001"
    record["exit"]["file"]["sha256"] = collector.COORDINATOR.FAILED_TERMINAL_RECORD_SHA256
    record["exit"]["value"].update(
        {"status": "terminated", "exit_code": 90, "solver_returncode": -15}
    )
    return record


def _seal_v5_lineage(record: dict[str, object], row: object, capacity: int) -> None:
    lineage = collector.COORDINATOR.CONTRACT.runtime_lineage_for(row, capacity)
    for label in ("intent", "receipt", "runner"):
        value = record[label]["value"]
        value["lineage_contract"] = copy.deepcopy(lineage)
        value["maximum_concurrent_executions"] = capacity
    intent = record["intent"]["value"]
    intent.update(
        {
            "supersedes": copy.deepcopy(lineage["supersedes"]),
            "recovery_of_prefix": lineage["recovery_of_prefix"],
            "recovery_of_run_id": lineage["recovery_of_run_id"],
            "recovery_of_transition_id": lineage["recovery_of_transition_id"],
            "recovery_disposition": lineage["recovery_disposition"],
            "recovery_depth": lineage["recovery_depth"],
            "recovery_amendment_sha256": lineage["recovery_amendment_sha256"],
            "claim_only_reconciliation_ledger_sha256": lineage["reconciliation_ledger_sha256"],
            "dispatcher_control_protocol": lineage["dispatcher_control_protocol"],
        }
    )


def _tampered_helper_reader():
    original_stable_source = collector._stable_source
    helper = collector.ENV_SECRET_HELPER_PATH.resolve(strict=True)

    def fake_stable_source(path: Path, sha256: str):
        if path.resolve(strict=True) == helper:
            raise collector.DependencyIdentityError("helper fingerprint differs")
        return original_stable_source(path, sha256)

    return fake_stable_source


def test_helper_tamper_blocks_before_base_provider_construction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        collector.BASE,
        "LiveSnapshotProvider",
        lambda **_kwargs: pytest.fail("base provider constructed before identity check"),
    )
    monkeypatch.setattr(collector, "_stable_source", _tampered_helper_reader())
    with pytest.raises(collector.DependencyIdentityError, match="fingerprint differs"):
        collector.LiveSnapshotProvider()


def test_helper_tamper_is_rechecked_before_provider_collect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class SentinelProvider:
        called = False

        def collect(self) -> dict[str, object]:
            self.called = True
            return {}

    sentinel = SentinelProvider()
    monkeypatch.setattr(collector.BASE, "LiveSnapshotProvider", lambda **_kwargs: sentinel)
    monkeypatch.setattr(collector, "_secure_runtime_marker", lambda: object())
    provider = collector.LiveSnapshotProvider()
    monkeypatch.setattr(collector, "_stable_source", _tampered_helper_reader())
    with pytest.raises(collector.DependencyIdentityError, match="fingerprint differs"):
        provider.collect()
    assert sentinel.called is False


def test_repository_shadow_path_blocks_before_any_dispatcher_load(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marker = type(sys)("stage1_v5_secure_runtime")
    marker.allowed_sys_path = tuple([*sys.path, str(REVISION)])
    marker.project_sources = {}
    monkeypatch.setitem(sys.modules, "stage1_v5_secure_runtime", marker)
    monkeypatch.setattr(sys, "path", [*sys.path, str(REVISION)])
    with pytest.raises(collector.CollectionError, match="contains the repository"):
        collector._secure_runtime_marker()


def test_preloaded_or_lazy_dispatcher_cannot_escape_sealed_paramiko(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clean_path = []
    for entry in sys.path:
        try:
            Path(entry).resolve(strict=False).relative_to(ROOT)
        except ValueError:
            clean_path.append(entry)
    monkeypatch.setattr(sys, "path", clean_path)
    marker = type(sys)("stage1_v5_secure_runtime")
    marker.allowed_sys_path = tuple(sys.path)
    marker.project_sources = {}
    marker.paramiko = object()
    poisoned = type(sys)("dispatch_stage1_v10k_parallel_v3_via_gpu2")
    poisoned.__file__ = str(collector.V3_DISPATCHER_PATH)
    poisoned.paramiko = object()
    monkeypatch.setitem(sys.modules, "stage1_v5_secure_runtime", marker)
    monkeypatch.setitem(
        sys.modules,
        "dispatch_stage1_v10k_parallel_v3_via_gpu2",
        poisoned,
    )
    with pytest.raises(collector.CollectionError, match="transport identity differs"):
        collector._sealed_dispatcher_v3()


def test_dependency_verification_never_uses_path_read_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        Path,
        "read_bytes",
        lambda _path: pytest.fail("path was reopened outside the stable FD reader"),
    )
    observed = collector.verify_dependency_identities()
    assert observed["secret_helper"] == collector.ENV_SECRET_HELPER_SHA256


@pytest.mark.parametrize(
    "mode",
    [
        py_compile.PycInvalidationMode.TIMESTAMP,
        py_compile.PycInvalidationMode.UNCHECKED_HASH,
    ],
)
def test_legacy_byte_loader_never_executes_real_malicious_pyc(
    tmp_path: Path,
    mode: py_compile.PycInvalidationMode,
) -> None:
    source = tmp_path / f"legacy_{mode.name.lower()}.py"
    sentinel = tmp_path / f"executed_{mode.name.lower()}.txt"
    malicious = (
        f"from pathlib import Path\nPath({str(sentinel)!r}).write_text('executed')\nVALUE = 'bad'\n"
    ).encode()
    source.write_bytes(malicious)
    original = source.stat()
    py_compile.compile(str(source), doraise=True, invalidation_mode=mode)
    benign = b"VALUE = 'good'\n"
    benign += b"#" + b" " * (len(malicious) - len(benign) - 1)
    assert len(benign) == len(malicious)
    source.write_bytes(benign)
    if mode is py_compile.PycInvalidationMode.TIMESTAMP:
        os.utime(source, ns=(original.st_atime_ns, original.st_mtime_ns))
    module = collector.BASE.BASE._load_module(f"stage1_real_pyc_attack_{mode.name.lower()}", source)
    assert module.VALUE == "good"
    assert sentinel.exists() is False


def test_sealed_legacy_loader_consumes_marker_bytes_without_path_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "sealed_legacy.py"
    sentinel = tmp_path / "sealed_pyc_executed.txt"
    path.write_text(
        f"from pathlib import Path\nPath({str(sentinel)!r}).write_text('bad')\nVALUE = 'disk'\n",
        encoding="utf-8",
    )
    py_compile.compile(
        str(path),
        doraise=True,
        invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH,
    )
    marker = type(sys)("stage1_v5_secure_runtime")
    marker.project_sources = {path.resolve(strict=True): b"VALUE = 'sealed'\n"}
    monkeypatch.setitem(sys.modules, "stage1_v5_secure_runtime", marker)
    monkeypatch.setattr(
        os,
        "open",
        lambda *_a, **_k: pytest.fail("sealed loader reopened a project path"),
    )
    module = collector.BASE.BASE._load_module("stage1_marker_bytes_only", path)
    assert module.VALUE == "sealed"
    assert sentinel.exists() is False


def test_transitive_collectors_contain_no_path_source_loader() -> None:
    for path in (
        collector.BASE_COLLECTOR_PATH,
        collector.BASE.BASE_COLLECTOR_PATH,
    ):
        source = path.read_text(encoding="utf-8")
        assert "spec_from_file_location" not in source
        assert "SourceFileLoader" not in source


def test_base_collector_receives_least_capability_session_queue_and_python(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session_type = type("ReadOnlySession", (), {})
    python_command = object()
    queue_snapshot = object()
    process_scan = object()
    controls = SimpleNamespace(
        _CollectorReadOnlySession=session_type,
        _read_only_python_command=python_command,
        _read_only_queue_snapshot=queue_snapshot,
        _v5_process_scan=process_scan,
    )
    legacy = SimpleNamespace(
        Session=None,
        python_command=None,
        queue_snapshot=None,
        process_scan=None,
    )
    captured: dict[str, object] = {}
    monkeypatch.setattr(collector, "verify_dependency_identities", lambda: {})
    monkeypatch.setattr(collector, "_secure_runtime_marker", lambda: object())
    monkeypatch.setattr(collector, "_sealed_dispatcher_v5", lambda: controls)
    monkeypatch.setattr(collector, "_sealed_dispatcher_v3", lambda: legacy)
    monkeypatch.setattr(
        collector.BASE.BASE,
        "LiveSnapshotProvider",
        lambda **kwargs: captured.update(kwargs) or object(),
    )
    collector._secure_base_provider_factory()
    assert legacy.Session is session_type
    assert legacy.python_command is python_command
    assert legacy.queue_snapshot is queue_snapshot
    assert legacy.process_scan is process_scan
    assert captured["dispatcher_loader"] is collector._sealed_dispatcher_v3


def test_unsealed_collector_main_blocks_before_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        collector,
        "LiveSnapshotProvider",
        lambda: pytest.fail("unsealed collector constructed a remote provider"),
    )
    assert collector.main([]) == 2


def test_build_evidence_accepts_failed_r2_and_active_slot1_r3_without_filtering(
    case_root: Path,
) -> None:
    tmp_path = case_root
    rows = collector.COORDINATOR.load_batch()
    v4_rows = collector.BASE.COORDINATOR.load_batch()
    helper_rows = HELPERS.coordinator.load_batch()
    legacy_row, legacy, legacy_receipt = HELPERS._legacy_setup(tmp_path, helper_rows)
    failed = _failed_record(tmp_path, v4_rows[2])
    active_seed, _unused = HELPERS._terminal_record(
        tmp_path, rows[2], "pv3_10500000_10531250_test_r3", parallel=True
    )
    for label in ("intent", "receipt", "runner"):
        active_seed[label]["value"]["batch_id"] = collector.COORDINATOR.BATCH_ID
    _seal_v5_lineage(active_seed, rows[2], collector.COORDINATOR.PILOT_CAPACITY)
    active, active_identity = HELPERS._active_record(active_seed, rows[2])
    active_identity["summary"]["heartbeat_utc"] = NOW_TEXT
    active_identity["live"]["heartbeat"]["timestamp_utc"] = NOW_TEXT
    snapshot = HELPERS._snapshot(
        {
            collector.COORDINATOR.LEGACY_PREFIX: legacy,
            collector.COORDINATOR.FAILED_PREFIX: failed,
            collector.COORDINATOR.RECOVERY_PREFIX: active,
        },
        peers=[active_identity],
    )
    snapshot["collected_at_utc"] = NOW_TEXT
    audit = _claim_audit()
    snapshot["claim_only_transition_audit"] = audit
    snapshot["claim_only_transition_audit_sha256"] = collector.canonical_digest(audit)
    snapshot["claim_only_transition_audit_collected_at_utc"] = NOW_TEXT
    ledger = HELPERS._ledger(
        tmp_path,
        {collector.COORDINATOR.LEGACY_PREFIX: legacy_receipt},
    )
    boundary_reviews = HELPERS._boundary_review_ledger(
        tmp_path,
        legacy_row,
        legacy["run_id"],
        legacy["exit"]["file"]["sha256"],
    )
    original_base_coordinator = collector.BASE.BASE.COORDINATOR
    collector.BASE.BASE.COORDINATOR = collector.COORDINATOR
    try:
        parsed_active = collector.BASE.BASE._active_evidence(active, rows[2], legacy=False)
        assert collector.BASE.BASE._active_double_sample_verified(
            snapshot, active, parsed_active
        ), {
            "identity": parsed_active["remote_identity"],
            "scans": snapshot["identity_process_scans"],
        }
    finally:
        collector.BASE.BASE.COORDINATOR = original_base_coordinator
    evidence = collector.build_evidence(
        snapshot,
        rows,
        ledger,
        root=tmp_path,
        boundary_reviews=boundary_reviews,
        generated_at=NOW,
        generation=41,
    )
    assert all(record.get("unknown_active") is False for record in evidence["runs"].values()), {
        prefix: {
            "state": record.get("state"),
            "unknown_active": record.get("unknown_active"),
            "diagnostic": record.get("diagnostic"),
        }
        for prefix, record in evidence["runs"].items()
    }
    valid, reason = collector.COORDINATOR.validate_control_evidence(evidence)
    assert valid is True, (reason, evidence["runs"][collector.COORDINATOR.FAILED_PREFIX])
    assert evidence["runs"][collector.COORDINATOR.FAILED_PREFIX]["state"] == ("terminal_failure")
    assert evidence["runs"][collector.COORDINATOR.RECOVERY_PREFIX]["state"] == (
        "running_first_heartbeat_verified"
    )
    assert evidence["collector"]["claim_only_live_audit"] == audit
    assert evidence["v5_dispatcher_sha256"] == collector.sha256_file(collector.V5_DISPATCHER_PATH)
    assert evidence["legacy"].get("unknown_active") is False, evidence["legacy"]
    plan = collector.COORDINATOR.make_plan(rows, evidence)
    assert plan.selected is not None, plan.blocked
    assert plan.selected.prefix == collector.COORDINATOR.SLOT2_PREFIX
    authorized, selected = collector.authorize_selected_transition(
        evidence,
        rows,
        plan.selected.prefix,
        now=NOW,
    )
    transition_id = collector.COORDINATOR.validate_launch_transition(
        authorized,
        selected,
        now=NOW,
    )
    assert transition_id == authorized["transition"]["transition_id"]
    assert authorized["generated_at_utc"] == NOW_TEXT


@pytest.mark.parametrize("label", ["intent", "receipt", "runner"])
def test_forged_lineage_in_any_record_is_rejected(label: str, case_root: Path) -> None:
    rows = collector.COORDINATOR.load_batch()
    record, _receipt = HELPERS._terminal_record(
        case_root, rows[2], "pv3_lineage_attack", parallel=True
    )
    _seal_v5_lineage(record, rows[2], collector.COORDINATOR.PILOT_CAPACITY)
    record[label]["value"]["lineage_contract"]["recovery_depth"] = 99
    snapshot = {"records": {rows[2].prefix: record}}
    with pytest.raises(collector.CollectionError, match=f"{label} lineage differs"):
        collector._validate_snapshot_run_lineages(snapshot, rows)


@pytest.mark.parametrize("row_index", [2, 4, 7])
def test_exact_terminal_claim_and_fresh_lineages_are_accepted(
    row_index: int, case_root: Path
) -> None:
    rows = collector.COORDINATOR.load_batch()
    row = rows[row_index]
    capacity = 3 if row.sequence in {3, 5, 7} else 6
    record, _receipt = HELPERS._terminal_record(
        case_root, row, f"pv3_exact_lineage_{row.sequence}", parallel=True
    )
    _seal_v5_lineage(record, row, capacity)
    collector._validate_snapshot_run_lineages({"records": {row.prefix: record}}, rows)
