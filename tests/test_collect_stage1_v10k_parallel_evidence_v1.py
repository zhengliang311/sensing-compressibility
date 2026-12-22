from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "revision" / "collect_stage1_v10k_parallel_evidence_v1.py"
SPEC = importlib.util.spec_from_file_location(
    "collect_stage1_v10k_parallel_evidence_v1",
    MODULE_PATH,
)
assert SPEC is not None and SPEC.loader is not None
collector = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = collector
SPEC.loader.exec_module(collector)

coordinator = collector.COORDINATOR
NOW = datetime(2026, 9, 1, 3, 0, tzinfo=UTC)
NOW_TEXT = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()


@pytest.fixture(scope="module")
def rows():
    return coordinator.load_batch(ROOT / "configs" / "stage1_v10k_parallel_batch_20260901.csv")


def _json_observation(value: dict[str, object], marker: str = "d") -> dict[str, object]:
    return {
        "file": {
            "path": "/remote/evidence.json",
            "exists": True,
            "is_file": True,
            "is_symlink": False,
            "size": 100,
            "mtime_ns": 1,
            "sha256": marker * 64,
        },
        "value": value,
        "error": None,
    }


def _file_observation(path: str, payload: bytes) -> dict[str, object]:
    return {
        "path": path,
        "realpath": path,
        "exists": True,
        "is_file": True,
        "is_symlink": False,
        "size": len(payload),
        "mtime_ns": 1,
        "sha256": hashlib.sha256(payload).hexdigest(),
    }


def _remote_path_observation(
    path: str,
    *,
    exists: bool,
    is_file: bool = False,
    is_dir: bool = False,
    size: int | None = None,
    sha256: str | None = None,
) -> dict[str, object]:
    return {
        "path": path,
        "realpath": path,
        "exists": exists,
        "is_file": is_file,
        "is_dir": is_dir,
        "is_symlink": False,
        "size": size,
        "mtime_ns": 1 if exists else None,
        "sha256": sha256,
    }


def _reconciled_pre_science_attempt() -> dict[str, object]:
    paths = collector.RECONCILED_PRE_SCIENCE_PATHS
    return {
        "prefix": collector.RECONCILED_PRE_SCIENCE_PREFIX,
        "run_id": collector.RECONCILED_PRE_SCIENCE_RUN_ID,
        "state": "reconciled_pre_science_attempt",
        "nonprocess_reconciliation_verified": True,
        "diagnostics": [],
        "intent": {
            "file": _remote_path_observation(
                paths["intent"],
                exists=True,
                is_file=True,
                size=collector.RECONCILED_PRE_SCIENCE_INTENT_SIZE,
                sha256=collector.RECONCILED_PRE_SCIENCE_INTENT_SHA256,
            ),
            "value": {
                "prefix": collector.RECONCILED_PRE_SCIENCE_PREFIX,
                "run_id": collector.RECONCILED_PRE_SCIENCE_RUN_ID,
            },
            "error": None,
        },
        "dispatch_dir": _remote_path_observation(paths["dispatch_dir"], exists=True, is_dir=True),
        "supervisor_stdout": _remote_path_observation(
            paths["supervisor_stdout"],
            exists=True,
            is_file=True,
            size=1114,
            sha256=collector.RECONCILED_PRE_SCIENCE_STDOUT_SHA256,
        ),
        "supervisor_stderr": _remote_path_observation(
            paths["supervisor_stderr"],
            exists=True,
            is_file=True,
            size=0,
            sha256=collector.RECONCILED_PRE_SCIENCE_STDERR_SHA256,
        ),
        "run_dir": _remote_path_observation(paths["run_dir"], exists=False),
        "claim_dir": _remote_path_observation(paths["claim_dir"], exists=False),
        "result_dir": _remote_path_observation(paths["result_dir"], exists=True, is_dir=True),
        "canonical_files": {
            label: _remote_path_observation(paths[label], exists=False)
            for label in ("json", "npz", "time")
        },
        "unexpected_result_paths": [],
        "seven_node_double_sample_process_absence_verified": True,
    }


def _local_artifacts(root: Path, row) -> tuple[dict[str, Path], dict[str, bytes]]:
    result_dir = (
        root
        / "figures"
        / "revision"
        / "stage1_parseval_v2"
        / "tamu_resolution_20260714"
        / "v10k_slepc_slices_r2"
    )
    result_dir.mkdir(parents=True, exist_ok=True)
    log_dir = root / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "json": result_dir / f"{row.prefix}.json",
        "npz": result_dir / f"{row.prefix}.npz",
        "time": result_dir / f"{row.prefix}.time.txt",
        "log": log_dir / f"{row.prefix}.supervisor.stdout.log",
    }
    lower, upper = float(row.lower), float(row.upper)
    eigenvalues = np.asarray([lower + (upper - lower) / 3, lower + 2 * (upper - lower) / 3])
    residual = np.asarray([1.0e-9, 2.0e-9])
    metadata = {
        "status": "complete",
        "interval": [lower, upper],
        "tol": 1.0e-9,
        "max_relative_residual_allowed": 1.0e-7,
        "relative_residual_max": float(residual.max()),
        "n_eigenpairs": 2,
    }
    paths["json"].write_text(json.dumps(metadata), encoding="utf-8")
    np.savez(
        paths["npz"],
        eigenvalues=eigenvalues,
        modal_energy=np.asarray([2.0, 1.0]),
        relative_residual=residual,
    )
    paths["time"].write_text("Exit status: 0\n", encoding="utf-8")
    paths["log"].write_bytes(b"supervisor terminal log\n")
    payloads = {label: path.read_bytes() for label, path in paths.items()}
    return paths, payloads


def _terminal_record(root: Path, row, run_id: str, *, parallel: bool = False):
    paths, payloads = _local_artifacts(root, row)
    canonical = f"{collector.EXPECTED_RESULT_DIR}/{row.prefix}"
    dispatch = f"{collector.EXPECTED_REMOTE_ROOT}/.direct_dispatches/stage1_v10k/{run_id}"
    remote_paths = {
        "json": f"{canonical}.json",
        "npz": f"{canonical}.npz",
        "time": f"{canonical}.time.txt",
        "log": f"{dispatch}/supervisor.stdout.log",
    }
    cpu_set = list(range(12))
    transition = {
        "batch_id": coordinator.BATCH_ID,
        "transition_id": "1" * 64,
        "transition_evidence_sha256": "2" * 64,
        "transition_generation": 11,
        "transition_claim_path": (
            f"{collector.EXPECTED_REMOTE_ROOT}/.direct_transition_claims/"
            f"stage1_v10k/{'1' * 64}.json"
        ),
        "transition_claim_payload_sha256": "3" * 64,
        "maximum_concurrent_executions": 3,
        "execution_protocol": "parallel_v3",
        "resource_lock_protocol": "one_v10k_per_node_plus_12_cpu_locks_v1",
        "automatic_retry_forbidden": True,
    }
    receipt: dict[str, object] = {
        "run_id": run_id,
        "node": "node001" if parallel else "node007",
        "lower": float(row.lower),
        "upper": float(row.upper),
        "canonical_prefix": canonical,
    }
    runner: dict[str, object] = {"run_id": run_id}
    intent_observation = None
    if parallel:
        interval = [float(row.lower), float(row.upper)]
        shared = {
            **transition,
            "prefix": row.prefix,
            "interval": interval,
            "node": "node001",
            "cpu_set": cpu_set,
        }
        intent = {
            **shared,
            "state": "LAUNCH_INTENT",
            "run_id": run_id,
            "execution_policy": "bounded_parallel_v3_one_v10k_per_node",
        }
        receipt.update(shared)
        runner.update(shared)
        intent_observation = _json_observation(intent, "a")
    hashes = {label: hashlib.sha256(payload).hexdigest() for label, payload in payloads.items()}
    record = {
        "prefix": row.prefix,
        "run_id": run_id,
        "intent": intent_observation,
        "receipt": _json_observation(receipt, "b"),
        "runner": _json_observation(runner, "c"),
        "exit": _json_observation(
            {
                "run_id": run_id,
                "status": "complete",
                "exit_code": 0,
                "solver_returncode": 0,
                "finished_at": NOW_TEXT,
            },
            "4",
        ),
        "published": _json_observation(
            {
                "run_id": run_id,
                "json_published_last": True,
                "sha256": {label: hashes[label] for label in ("json", "npz", "time")},
            },
            "5",
        ),
        "complete": _json_observation(
            {"run_id": run_id, "state": "COMPLETED"},
            "6",
        ),
        "remote_paths": remote_paths,
        "remote_files": {
            label: _file_observation(remote_paths[label], payloads[label])
            for label in collector.ARTIFACTS
        },
        "log_components": {
            "solver_stdout": _file_observation(
                f"{collector.EXPECTED_REMOTE_ROOT}/.direct_runs/stage1_v10k/"
                f"{run_id}/solver.stdout.log",
                b"solver output\n",
            ),
            "solver_stderr": _file_observation(
                f"{collector.EXPECTED_REMOTE_ROOT}/.direct_runs/stage1_v10k/"
                f"{run_id}/solver.stderr.log",
                b"",
            ),
            "supervisor_stderr": _file_observation(
                f"{dispatch}/supervisor.stderr.log",
                b"",
            ),
        },
        "process_absence_verified": True,
        "active_identity": None,
    }
    ledger_record = {
        "run_id": run_id,
        "destination_creation_mode": "O_CREAT|O_EXCL",
        "overwrite_performed": False,
        "artifacts": {
            label: {
                "remote_path": remote_paths[label],
                "local_path": str(paths[label].resolve()),
                "remote_sha256": hashes[label],
                "local_sha256": hashes[label],
                "remote_size": len(payloads[label]),
                "local_size": len(payloads[label]),
            }
            for label in collector.ARTIFACTS
        },
    }
    return record, ledger_record


def _ledger(root: Path, records: dict[str, object]):
    path = root / "collection-ledger.json"
    path.write_text(
        json.dumps(
            {
                "schema": collector.COLLECTION_LEDGER_SCHEMA,
                "batch_id": coordinator.BATCH_ID,
                "batch_csv_sha256": coordinator.BATCH_CSV_SHA256,
                "generated_at_utc": NOW_TEXT,
                "generation": 1,
                "collection_method": "remote_to_local_o_excl_v1",
                "overwrite_allowed": False,
                "records": records,
            }
        ),
        encoding="utf-8",
    )
    return collector.load_collection_ledger(path, root=root)


def _boundary_review_ledger(
    root: Path,
    row,
    run_id: str,
    terminal_record_sha256: str,
    *,
    passed: bool = True,
    recorded_run_id: str | None = None,
    recorded_terminal_sha256: str | None = None,
):
    evidence_path = root / f"{row.prefix}.boundary-review-evidence.json"
    evidence_path.write_text(
        json.dumps(
            {
                "dependency_child_prefix": row.prefix,
                "run_id": run_id,
                "terminal_record_sha256": terminal_record_sha256,
                "decision": collector.BOUNDARY_REVIEW_CONCLUSIONS[passed],
            },
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    evidence_sha256 = hashlib.sha256(evidence_path.read_bytes()).hexdigest()
    path = root / "boundary-review-ledger.json"
    path.write_text(
        json.dumps(
            {
                "schema": collector.BOUNDARY_REVIEW_LEDGER_SCHEMA,
                "batch_id": coordinator.BATCH_ID,
                "batch_csv_sha256": coordinator.BATCH_CSV_SHA256,
                "generated_at_utc": NOW_TEXT,
                "generation": 1,
                "review_method": collector.BOUNDARY_REVIEW_METHOD,
                "creation_mode": "O_CREAT|O_EXCL",
                "overwrite_performed": False,
                "records": {
                    row.prefix: {
                        "dependency_child_prefix": row.prefix,
                        "run_id": recorded_run_id or run_id,
                        "terminal_record_sha256": (
                            recorded_terminal_sha256 or terminal_record_sha256
                        ),
                        "reviewed_at_utc": NOW_TEXT,
                        "boundary_review_passed": passed,
                        "review_conclusion": collector.BOUNDARY_REVIEW_CONCLUSIONS[passed],
                        "review_evidence_path": str(evidence_path.resolve()),
                        "review_evidence_sha256": evidence_sha256,
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    return collector.load_boundary_review_ledger(path, root=root)


def _snapshot(records: dict[str, object], *, peers=None):
    nodes = collector.ALL_NODES
    lock_path = f"{collector.EXPECTED_REMOTE_ROOT}/.direct_locks/stage1_v10k.lock"
    identifiers = sorted(
        {
            collector.RECONCILED_PRE_SCIENCE_PREFIX,
            collector.RECONCILED_PRE_SCIENCE_RUN_ID,
        }
        | {
            str(value)
            for record in records.values()
            if isinstance(record, dict)
            for value in (record.get("prefix"), record.get("run_id"))
            if isinstance(value, str) and value
        }
    )
    matches_by_node = {node: [] for node in nodes}
    for record in records.values():
        if not isinstance(record, dict) or not isinstance(record.get("active_identity"), dict):
            continue
        summary = record["active_identity"]["summary"]
        live = record["active_identity"]["live"]
        for label in ("supervisor", "time_wrapper", "python_solver"):
            process = live[label]
            matches_by_node[summary["node"]].append(
                {
                    "pid": process["pid"],
                    "start_ticks": process["start_ticks"],
                    "affinity": process["affinity"],
                    "argv": process["argv"],
                    "matched_identifiers": [record["prefix"], record["run_id"]],
                }
            )
    return {
        "schema": collector.REMOTE_SNAPSHOT_SCHEMA,
        "collected_at_utc": NOW_TEXT,
        "queue": [],
        "node_queues": {node: [] for node in nodes},
        "v10k_queue": [],
        "process_scans": {node: [] for node in nodes},
        "identity_process_scans": {
            phase: {
                node: {
                    "identifiers": identifiers,
                    "matches": copy.deepcopy(matches_by_node[node]),
                }
                for node in nodes
            }
            for phase in ("before_terminal_stability", "after_terminal_stability")
        },
        "peers": peers or [],
        "records": records,
        "reconciled_pre_science_attempt": _reconciled_pre_science_attempt(),
        "orphan_markers": [],
        "lock_holders": {
            node: {
                "targets": {
                    lock_path: {
                        "exists": True,
                        "device": 1,
                        "inode": 2,
                        "holders": [],
                    }
                }
            }
            for node in nodes
        },
        "remote_root_realpath": collector.EXPECTED_REMOTE_ROOT,
        "result_dir_realpath": collector.EXPECTED_RESULT_DIR,
        "transport_host_key_sha256": dict(collector.EXPECTED_TRANSPORT_HOST_KEY_SHA256),
    }


def _active_record(record: dict[str, object], row, *, legacy: bool = False):
    active = copy.deepcopy(record)
    active["process_absence_verified"] = False
    receipt = active["receipt"]["value"]
    runner = active["runner"]["value"]
    cpus = receipt.get("cpu_set", list(range(12)))
    receipt["cpu_set"] = cpus
    runner["cpu_set"] = cpus
    node = "node007" if legacy else "node001"
    receipt["node"] = node
    runner["node"] = node
    summary = {
        "node": node,
        "run_id": active["run_id"],
        "prefix": row.prefix,
        "cpu_set": cpus,
        "legacy": legacy,
        "supervisor_pid": 101,
        "supervisor_start_ticks": 1001,
        "time_wrapper_pid": 102,
        "time_wrapper_start_ticks": 1002,
        "python_solver_pid": 103,
        "python_solver_start_ticks": 1003,
        "boot_id": "boot-id",
        "heartbeat_utc": NOW_TEXT,
        "lower": float(row.lower),
        "upper": float(row.upper),
        "transition_id": receipt.get("transition_id"),
        "transition_evidence_sha256": receipt.get("transition_evidence_sha256"),
        "transition_generation": receipt.get("transition_generation"),
        "transition_claim_path": receipt.get("transition_claim_path"),
        "transition_claim_payload_sha256": receipt.get("transition_claim_payload_sha256"),
        "maximum_concurrent_executions": (
            None if legacy else receipt["maximum_concurrent_executions"]
        ),
        "heartbeat_age_seconds": 1.0,
    }
    locks = [
        {
            "fd": number,
            "path": f"/lock/{number}",
            "matches": True,
            "path_matches": True,
        }
        for number in range(13)
    ]

    def process(label: str, pid: int, ticks: int):
        return {
            "alive": True,
            "pid": pid,
            "start_ticks": ticks,
            "affinity": cpus,
            "argv": [label],
            "lock_fds": copy.deepcopy(locks),
        }

    heartbeat = {
        "event": "heartbeat",
        "timestamp_utc": NOW_TEXT,
        "run_id": active["run_id"],
    }
    live = {
        "boot_id": "boot-id",
        "receipt": receipt,
        "runner": runner,
        "supervisor": process("supervisor", 101, 1001),
        "time_wrapper": process("time", 102, 1002),
        "python_solver": process("solver", 103, 1003),
        "heartbeat": heartbeat,
    }
    active_identity = {"summary": summary, "live": live}
    active["active_identity"] = active_identity
    return active, active_identity


def _legacy_setup(root: Path, rows):
    row = next(item for item in rows if item.prefix == coordinator.LEGACY_PREFIX)
    record, receipt = _terminal_record(root, row, coordinator.LEGACY_RUN_ID)
    return row, record, receipt


def test_verified_legacy_selects_and_authorizes_only_first_pilot(tmp_path, rows):
    _row, record, receipt = _legacy_setup(tmp_path, rows)
    ledger = _ledger(tmp_path, {coordinator.LEGACY_PREFIX: receipt})
    evidence = collector.build_evidence(
        _snapshot({coordinator.LEGACY_PREFIX: record}),
        rows,
        ledger,
        root=tmp_path,
        generated_at=NOW,
        generation=7,
    )
    plan = coordinator.make_plan(rows, evidence)
    assert evidence["legacy"]["terminal_state"] == "success"
    assert plan.selected.prefix == coordinator.PILOT_PREFIXES[0]
    authorized, selected = collector.authorize_selected_transition(
        evidence,
        rows,
        coordinator.PILOT_PREFIXES[0],
        now=NOW,
    )
    assert selected.prefix == coordinator.PILOT_PREFIXES[0]
    assert authorized["transition"]["single_use"] is True
    with pytest.raises(collector.CollectionError, match="is not plan.selected"):
        collector.authorize_selected_transition(
            evidence,
            rows,
            coordinator.PILOT_PREFIXES[1],
            now=NOW,
        )


def test_missing_collection_ledger_never_releases_legacy(tmp_path, rows):
    _row, record, _receipt = _legacy_setup(tmp_path, rows)
    evidence = collector.build_evidence(
        _snapshot({coordinator.LEGACY_PREFIX: record}),
        rows,
        None,
        root=tmp_path,
        generated_at=NOW,
        generation=8,
    )
    assert evidence["legacy"]["terminal_state"] == "success_pending_verified_collection"
    assert evidence["legacy"]["nonoverwriting_local_collection"] is False
    assert coordinator.make_plan(rows, evidence).selected is None


def test_exact_active_legacy_coexistence_is_derived_from_live_observations(
    tmp_path,
    rows,
):
    legacy_row, legacy_terminal, _receipt = _legacy_setup(tmp_path, rows)
    active, active_identity = _active_record(
        legacy_terminal,
        legacy_row,
        legacy=True,
    )
    snapshot = _snapshot(
        {coordinator.LEGACY_PREFIX: active},
        peers=[active_identity],
    )
    evidence = collector.build_evidence(
        snapshot,
        rows,
        None,
        root=tmp_path,
        generated_at=NOW,
    )
    legacy = evidence["legacy"]
    assert legacy["terminal_state"] == "running_first_heartbeat_verified"
    assert legacy["coexistence_verified"] is True
    assert legacy["active_identity"]["node"] == "node007"
    plan = coordinator.make_plan(rows, evidence)
    assert plan.state.legacy_coexistence_verified is True
    assert plan.state.active_count == 0
    assert plan.selected.prefix == coordinator.PILOT_PREFIXES[0]
    authorized, selected = collector.authorize_selected_transition(
        evidence,
        rows,
        coordinator.PILOT_PREFIXES[0],
        now=NOW,
    )
    assert selected.prefix == coordinator.PILOT_PREFIXES[0]
    assert authorized["transition"]["unknown_active"] is False

    after = snapshot["identity_process_scans"]["after_terminal_stability"]["node007"]
    after["matches"] = after["matches"][:-1]
    blocked = collector.build_evidence(
        snapshot,
        rows,
        None,
        root=tmp_path,
        generated_at=NOW,
    )
    assert blocked["legacy"]["unknown_active"] is True
    assert coordinator.make_plan(rows, blocked).selected is None


def test_built_in_host_key_pins_are_exact_and_mismatch_blocks(tmp_path, rows):
    _row, record, receipt = _legacy_setup(tmp_path, rows)
    ledger = _ledger(tmp_path, {coordinator.LEGACY_PREFIX: receipt})
    snapshot = _snapshot({coordinator.LEGACY_PREFIX: record})
    snapshot["transport_host_key_sha256"]["hpc"] = "f" * 64
    evidence = collector.build_evidence(
        snapshot,
        rows,
        ledger,
        root=tmp_path,
        generated_at=NOW,
    )
    assert "transport_host_key_pin_mismatch" in evidence["collector"]["global_unknown_reasons"]
    assert evidence["legacy"]["unknown_active"] is True
    assert coordinator.make_plan(rows, evidence).selected is None


def test_active_v3_identity_is_flat_and_releases_next_pilot(tmp_path, rows):
    _legacy_row, legacy, legacy_receipt = _legacy_setup(tmp_path, rows)
    first = next(item for item in rows if item.prefix == coordinator.PILOT_PREFIXES[0])
    terminal, _unused_receipt = _terminal_record(tmp_path, first, "parallel_run_1", parallel=True)
    active, active_identity = _active_record(terminal, first)
    ledger = _ledger(tmp_path, {coordinator.LEGACY_PREFIX: legacy_receipt})
    evidence = collector.build_evidence(
        _snapshot(
            {coordinator.LEGACY_PREFIX: legacy, first.prefix: active},
            peers=[active_identity],
        ),
        rows,
        ledger,
        root=tmp_path,
        generated_at=NOW,
    )
    identity = evidence["runs"][first.prefix]["remote_identity"]
    assert set(identity) == {
        "run_id",
        "node",
        "cpu_set",
        "supervisor_pid",
        "supervisor_start_ticks",
        "time_wrapper_pid",
        "time_wrapper_start_ticks",
        "python_solver_pid",
        "python_solver_start_ticks",
        "boot_id",
        "heartbeat_utc",
        "transition_id",
        "transition_evidence_sha256",
        "transition_generation",
        "transition_claim_path",
        "transition_claim_payload_sha256",
        "maximum_concurrent_executions",
    }
    assert evidence["runs"][first.prefix]["state"] == "running_first_heartbeat_verified"
    assert coordinator.make_plan(rows, evidence).selected.prefix == coordinator.PILOT_PREFIXES[1]


def test_parallel_intent_interval_must_match_receipt_runner_and_csv(tmp_path, rows):
    _legacy_row, legacy, legacy_receipt = _legacy_setup(tmp_path, rows)
    first = next(item for item in rows if item.prefix == coordinator.PILOT_PREFIXES[0])
    terminal, _receipt = _terminal_record(tmp_path, first, "parallel_run_2", parallel=True)
    active, active_identity = _active_record(terminal, first)
    active["intent"]["value"]["interval"] = [0.0, 1.0]
    ledger = _ledger(tmp_path, {coordinator.LEGACY_PREFIX: legacy_receipt})
    evidence = collector.build_evidence(
        _snapshot(
            {coordinator.LEGACY_PREFIX: legacy, first.prefix: active},
            peers=[active_identity],
        ),
        rows,
        ledger,
        root=tmp_path,
        generated_at=NOW,
    )
    assert evidence["runs"][first.prefix]["state"] == "unknown_active"
    assert coordinator.make_plan(rows, evidence).selected is None


def test_terminal_v3_requires_collection_and_zero_stderr(tmp_path, rows):
    _legacy_row, legacy, legacy_receipt = _legacy_setup(tmp_path, rows)
    first = next(item for item in rows if item.prefix == coordinator.PILOT_PREFIXES[0])
    terminal, terminal_receipt = _terminal_record(
        tmp_path,
        first,
        "parallel_run_3",
        parallel=True,
    )
    ledger = _ledger(
        tmp_path,
        {
            coordinator.LEGACY_PREFIX: legacy_receipt,
            first.prefix: terminal_receipt,
        },
    )
    evidence = collector.build_evidence(
        _snapshot({coordinator.LEGACY_PREFIX: legacy, first.prefix: terminal}),
        rows,
        ledger,
        root=tmp_path,
        generated_at=NOW,
    )
    run = evidence["runs"][first.prefix]
    assert run["state"] == "terminal_success"
    assert run["boundary_review_passed"] is False
    assert run["boundary_review"]["status"] == "boundary_review_ledger_missing"
    assert set(run["remote_paths"]) == set(collector.ARTIFACTS)
    assert run["remote_sha256"] == run["local_sha256"]
    assert coordinator.make_plan(rows, evidence).selected.prefix == coordinator.PILOT_PREFIXES[1]

    terminal["log_components"]["solver_stderr"] = _file_observation(
        "/remote/solver.stderr.log",
        b"error\n",
    )
    blocked = collector.build_evidence(
        _snapshot({coordinator.LEGACY_PREFIX: legacy, first.prefix: terminal}),
        rows,
        ledger,
        root=tmp_path,
        generated_at=NOW,
    )
    assert blocked["runs"][first.prefix]["state"] == "unknown_active"
    assert coordinator.make_plan(rows, blocked).selected is None


def test_exact_boundary_review_releases_dependency_and_mismatch_stays_false(
    tmp_path,
    rows,
):
    _legacy_row, legacy, legacy_receipt = _legacy_setup(tmp_path, rows)
    first = next(item for item in rows if item.prefix == coordinator.PILOT_PREFIXES[0])
    terminal, terminal_receipt = _terminal_record(
        tmp_path,
        first,
        "parallel_run_boundary_1",
        parallel=True,
    )
    collection = _ledger(
        tmp_path,
        {
            coordinator.LEGACY_PREFIX: legacy_receipt,
            first.prefix: terminal_receipt,
        },
    )
    terminal_sha256 = terminal["exit"]["file"]["sha256"]
    review = _boundary_review_ledger(
        tmp_path,
        first,
        terminal["run_id"],
        terminal_sha256,
    )
    evidence = collector.build_evidence(
        _snapshot({coordinator.LEGACY_PREFIX: legacy, first.prefix: terminal}),
        rows,
        collection,
        boundary_reviews=review,
        root=tmp_path,
        generated_at=NOW,
    )
    record = evidence["runs"][first.prefix]
    assert record["boundary_review_passed"] is True
    assert record["boundary_review"]["status"] == "boundary_review_verified"
    assert record["boundary_review_ledger_sha256"] == review.sha256
    rows_by_prefix = {row.prefix: row for row in rows}
    state = coordinator.build_state(rows, evidence)
    assert coordinator._dependency_record_complete(first.prefix, rows_by_prefix, state)

    mismatch = _boundary_review_ledger(
        tmp_path,
        first,
        terminal["run_id"],
        terminal_sha256,
        recorded_run_id="different_run_id",
    )
    mismatched_evidence = collector.build_evidence(
        _snapshot({coordinator.LEGACY_PREFIX: legacy, first.prefix: terminal}),
        rows,
        collection,
        boundary_reviews=mismatch,
        root=tmp_path,
        generated_at=NOW,
    )
    mismatched = mismatched_evidence["runs"][first.prefix]
    assert mismatched["state"] == "terminal_success"
    assert mismatched["boundary_review_passed"] is False
    assert mismatched["boundary_review"]["status"] == "boundary_review_terminal_identity_mismatch"
    # The review mismatch does not invalidate the terminal science or block the
    # remaining first-child pilot schedule.
    assert (
        coordinator.make_plan(rows, mismatched_evidence).selected.prefix
        == coordinator.PILOT_PREFIXES[1]
    )


def test_boundary_review_ledger_rejects_changed_review_evidence(tmp_path, rows):
    first = next(item for item in rows if item.prefix == coordinator.PILOT_PREFIXES[0])
    review = _boundary_review_ledger(
        tmp_path,
        first,
        "parallel_run_boundary_2",
        "4" * 64,
    )
    record = review.value["records"][first.prefix]
    Path(record["review_evidence_path"]).write_text("changed\n", encoding="utf-8")
    decision = collector.boundary_review_for_terminal(
        first,
        "parallel_run_boundary_2",
        "4" * 64,
        review,
        root=tmp_path,
    )
    assert decision["boundary_review_passed"] is False
    assert decision["status"] == "boundary_review_evidence_changed"


def test_exact_legacy_boundary_review_releases_legacy_sibling_dependency(
    tmp_path,
    rows,
):
    legacy_row, legacy, legacy_receipt = _legacy_setup(tmp_path, rows)
    collection = _ledger(tmp_path, {coordinator.LEGACY_PREFIX: legacy_receipt})
    review = _boundary_review_ledger(
        tmp_path,
        legacy_row,
        coordinator.LEGACY_RUN_ID,
        legacy["exit"]["file"]["sha256"],
    )
    evidence = collector.build_evidence(
        _snapshot({coordinator.LEGACY_PREFIX: legacy}),
        rows,
        collection,
        boundary_reviews=review,
        root=tmp_path,
        generated_at=NOW,
    )
    assert evidence["legacy"]["boundary_review_passed"] is True
    assert evidence["legacy"]["boundary_review"]["status"] == "boundary_review_verified"
    state = coordinator.build_state(rows, evidence)
    rows_by_prefix = {row.prefix: row for row in rows}
    assert coordinator._dependency_record_complete(
        coordinator.LEGACY_PREFIX,
        rows_by_prefix,
        state,
    )


def test_foreign_intent_and_bad_legacy_identity_block_globally(tmp_path, rows):
    _row, record, receipt = _legacy_setup(tmp_path, rows)
    ledger = _ledger(tmp_path, {coordinator.LEGACY_PREFIX: receipt})
    foreign = copy.deepcopy(record)
    foreign["prefix"] = "all4_w10_11000000_11031250_recert_r9"
    snapshot = _snapshot(
        {
            coordinator.LEGACY_PREFIX: record,
            foreign["prefix"]: foreign,
        }
    )
    evidence = collector.build_evidence(
        snapshot,
        rows,
        ledger,
        root=tmp_path,
        generated_at=NOW,
    )
    assert any(
        reason.startswith("remote_intent_not_in_pinned_batch")
        for reason in evidence["collector"]["global_unknown_reasons"]
    )
    assert evidence["legacy"]["unknown_active"] is True

    record["run_id"] = "wrong-legacy-run"
    evidence = collector.build_evidence(
        _snapshot({coordinator.LEGACY_PREFIX: record}),
        rows,
        ledger,
        root=tmp_path,
        generated_at=NOW,
    )
    assert evidence["legacy"]["unknown_active"] is True
    assert coordinator.make_plan(rows, evidence).selected is None


def test_exact_pre_science_r1_reconciliation_is_audited_and_not_a_batch_run(
    tmp_path,
    rows,
):
    _row, record, receipt = _legacy_setup(tmp_path, rows)
    ledger = _ledger(tmp_path, {coordinator.LEGACY_PREFIX: receipt})
    evidence = collector.build_evidence(
        _snapshot({coordinator.LEGACY_PREFIX: record}),
        rows,
        ledger,
        root=tmp_path,
        generated_at=NOW,
    )
    audit = evidence["collector"]["reconciled_pre_science_attempt"]
    assert audit["state"] == "reconciled_pre_science_attempt"
    assert audit["prefix"] == collector.RECONCILED_PRE_SCIENCE_PREFIX
    assert audit["run_id"] == collector.RECONCILED_PRE_SCIENCE_RUN_ID
    assert audit["intent_sha256"] == collector.RECONCILED_PRE_SCIENCE_INTENT_SHA256
    assert audit["seven_node_double_sample_process_absence_verified"] is True
    assert (
        "reconciled_pre_science_attempt_evidence_mismatch"
        not in evidence["collector"]["global_unknown_reasons"]
    )
    assert collector.RECONCILED_PRE_SCIENCE_PREFIX not in evidence["runs"]


@pytest.mark.parametrize(
    "case",
    (
        "intent_path",
        "intent_parent_realpath",
        "intent_hash",
        "intent_identity",
        "stdout_hash",
        "stderr_hash",
        "run_dir_present",
        "claim_dir_present",
        "canonical_present",
        "unexpected_result_path",
        "process_match",
        "missing_second_sample_node",
    ),
)
def test_any_pre_science_r1_reconciliation_difference_is_global_unknown(
    tmp_path,
    rows,
    case,
):
    _row, record, receipt = _legacy_setup(tmp_path, rows)
    ledger = _ledger(tmp_path, {coordinator.LEGACY_PREFIX: receipt})
    snapshot = _snapshot({coordinator.LEGACY_PREFIX: record})
    attempt = snapshot["reconciled_pre_science_attempt"]
    if case == "intent_path":
        attempt["intent"]["file"]["path"] += ".other"
    elif case == "intent_parent_realpath":
        attempt["intent"]["file"]["realpath"] = "/redirected/intent.json"
    elif case == "intent_hash":
        attempt["intent"]["file"]["sha256"] = "0" * 64
    elif case == "intent_identity":
        attempt["intent"]["value"]["run_id"] = "different-run"
    elif case == "stdout_hash":
        attempt["supervisor_stdout"]["sha256"] = "0" * 64
    elif case == "stderr_hash":
        attempt["supervisor_stderr"]["sha256"] = "0" * 64
    elif case == "run_dir_present":
        attempt["run_dir"] = _remote_path_observation(
            collector.RECONCILED_PRE_SCIENCE_PATHS["run_dir"],
            exists=True,
            is_dir=True,
        )
    elif case == "claim_dir_present":
        attempt["claim_dir"] = _remote_path_observation(
            collector.RECONCILED_PRE_SCIENCE_PATHS["claim_dir"],
            exists=True,
            is_dir=True,
        )
    elif case == "canonical_present":
        attempt["canonical_files"]["npz"] = _remote_path_observation(
            collector.RECONCILED_PRE_SCIENCE_PATHS["npz"],
            exists=True,
            is_file=True,
            size=1,
            sha256="0" * 64,
        )
    elif case == "unexpected_result_path":
        attempt["unexpected_result_paths"] = [
            _remote_path_observation(
                collector.RECONCILED_PRE_SCIENCE_PATHS["json"] + ".tmp",
                exists=True,
                is_file=True,
                size=1,
                sha256="0" * 64,
            )
        ]
    elif case == "process_match":
        snapshot["identity_process_scans"]["before_terminal_stability"]["node003"][
            "matches"
        ].append(
            {
                "pid": 999,
                "start_ticks": 123,
                "affinity": [0],
                "argv": ["python"],
                "matched_identifiers": [collector.RECONCILED_PRE_SCIENCE_RUN_ID],
            }
        )
    elif case == "missing_second_sample_node":
        del snapshot["identity_process_scans"]["after_terminal_stability"]["node006"]
    else:  # pragma: no cover - the parametrization is closed above
        raise AssertionError(case)
    evidence = collector.build_evidence(
        snapshot,
        rows,
        ledger,
        root=tmp_path,
        generated_at=NOW,
    )
    assert (
        "reconciled_pre_science_attempt_evidence_mismatch"
        in evidence["collector"]["global_unknown_reasons"]
    )
    assert evidence["collector"]["reconciled_pre_science_attempt"]["state"] == "unknown"
    assert evidence["legacy"]["unknown_active"] is True
    assert coordinator.make_plan(rows, evidence).selected is None


def test_terminal_probe_recognizes_only_the_exact_pre_science_attempt(tmp_path):
    remote_root = tmp_path / "remote"
    result_dir = remote_root / "results"
    intent_root = remote_root / ".direct_launch_intents" / "stage1_v10k"
    dispatch_dir = (
        remote_root / ".direct_dispatches" / "stage1_v10k" / collector.RECONCILED_PRE_SCIENCE_RUN_ID
    )
    result_dir.mkdir(parents=True)
    intent_root.mkdir(parents=True)
    dispatch_dir.mkdir(parents=True)
    intent_bytes = json.dumps(
        {
            "prefix": collector.RECONCILED_PRE_SCIENCE_PREFIX,
            "run_id": collector.RECONCILED_PRE_SCIENCE_RUN_ID,
        },
        sort_keys=True,
    ).encode()
    intent_bytes += b" " * (collector.RECONCILED_PRE_SCIENCE_INTENT_SIZE - len(intent_bytes))
    intent_path = intent_root / f"{collector.RECONCILED_PRE_SCIENCE_PREFIX}.json"
    intent_path.write_bytes(intent_bytes)
    stdout_bytes = b"x" * 1114
    (dispatch_dir / "supervisor.stdout.log").write_bytes(stdout_bytes)
    (dispatch_dir / "supervisor.stderr.log").write_bytes(b"")

    def probe():
        completed = subprocess.run(
            [
                sys.executable,
                "-c",
                collector.TERMINAL_PROBE,
                str(remote_root),
                str(result_dir),
                coordinator.LEGACY_PREFIX,
                coordinator.LEGACY_RUN_ID,
                collector.RECONCILED_PRE_SCIENCE_PREFIX,
                collector.RECONCILED_PRE_SCIENCE_RUN_ID,
                hashlib.sha256(intent_bytes).hexdigest(),
                hashlib.sha256(stdout_bytes).hexdigest(),
                EMPTY_SHA256,
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        return json.loads(completed.stdout)

    exact = probe()
    attempt = exact["reconciled_pre_science_attempt"]
    assert attempt["state"] == "nonprocess_evidence_verified"
    assert attempt["nonprocess_reconciliation_verified"] is True
    assert collector.RECONCILED_PRE_SCIENCE_PREFIX not in exact["records"]

    (result_dir / f"{collector.RECONCILED_PRE_SCIENCE_PREFIX}.npz").write_bytes(b"x")
    changed = probe()["reconciled_pre_science_attempt"]
    assert changed["state"] == "nonprocess_evidence_mismatch"
    assert "canonical_npz_present_or_mismatched" in changed["diagnostics"]

    duplicate = intent_root / "other-intent.json"
    duplicate.write_bytes(intent_bytes)
    duplicated = probe()["reconciled_pre_science_attempt"]
    assert duplicated["state"] == "missing_or_duplicate"
    assert duplicated["candidate_count"] == 2


def test_ledger_and_optional_pin_file_are_strict(tmp_path):
    bad_ledger = tmp_path / "bad-ledger.json"
    bad_ledger.write_text(
        json.dumps(
            {
                "schema": collector.COLLECTION_LEDGER_SCHEMA,
                "batch_id": coordinator.BATCH_ID,
                "batch_csv_sha256": coordinator.BATCH_CSV_SHA256,
                "generated_at_utc": NOW_TEXT,
                "generation": 1,
                "collection_method": "remote_to_local_o_excl_v1",
                "overwrite_allowed": True,
                "records": {},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(collector.CollectionError, match="forbid overwrite"):
        collector.load_collection_ledger(bad_ledger, root=tmp_path)

    pins_path = tmp_path / "pins.json"
    hosts = {
        label: {
            **identity,
            "server_public_key_sha256": collector.EXPECTED_TRANSPORT_HOST_KEY_SHA256[label],
        }
        for label, identity in collector.TRANSPORT_HOST_IDENTITIES.items()
    }
    pins_path.write_text(
        json.dumps(
            {
                "schema": collector.HOST_KEY_PINS_SCHEMA,
                "batch_id": coordinator.BATCH_ID,
                "hosts": hosts,
            }
        ),
        encoding="utf-8",
    )
    pins = collector.load_host_key_pins(pins_path, root=tmp_path)
    assert pins is not None
    assert pins.values == collector.EXPECTED_TRANSPORT_HOST_KEY_SHA256


def test_o_excl_output_never_overwrites_and_cli_has_no_launch(tmp_path):
    output = tmp_path / "transition.json"
    written, digest = collector.write_o_excl_json(
        output,
        {"safe": True},
        root=tmp_path,
    )
    original = written.read_bytes()
    assert digest == hashlib.sha256(original).hexdigest()
    with pytest.raises(collector.CollectionError, match="already exists"):
        collector.write_o_excl_json(output, {"safe": False}, root=tmp_path)
    assert written.read_bytes() == original
    with pytest.raises(SystemExit):
        collector.parse_args(["--launch"])
    parsed = collector.parse_args(["--boundary-review-ledger", str(tmp_path / "review.json")])
    assert parsed.boundary_review_ledger == tmp_path / "review.json"
