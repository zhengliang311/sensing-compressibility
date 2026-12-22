from __future__ import annotations

import base64
import importlib.util
import json
import sys
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
MODULE_PATH = ROOT / "scripts" / "revision" / "reconcile_stage1_v10k_claim_only_v1.py"
SPEC = importlib.util.spec_from_file_location("claim_only_reconciler_under_test", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


NOW = datetime(2026, 9, 8, 8, 0, tzinfo=UTC)


def file_info(path: str, *, exists: bool = False) -> dict[str, object]:
    return {
        "path": path,
        "realpath": path,
        "exists": exists,
        "is_file": exists,
        "is_dir": False,
        "is_symlink": False,
        "size": 17 if exists else None,
        "mtime_ns": 1 if exists else None,
        "sha256": MODULE.CLAIM_SHA256 if exists else None,
        "json": None,
        "json_error": None,
        "raw_base64": None,
    }


def valid_claim() -> dict[str, object]:
    paths = MODULE.expected_remote_paths()
    return {
        "state": "TRANSITION_CLAIMED",
        "claimed_at_utc": "2026-09-01T15:33:21Z",
        "transition_id": MODULE.TRANSITION_ID,
        "transition_evidence_sha256": MODULE.TRANSITION_EVIDENCE_SHA256,
        "transition_generation": MODULE.TRANSITION_GENERATION,
        "batch_id": MODULE.BATCH_ID,
        "approved_batch_sha256": MODULE.BATCH_SHA256,
        "prefix": MODULE.PREFIX,
        "interval": list(MODULE.INTERVAL),
        "run_id": MODULE.RUN_ID,
        "node": MODULE.NODE,
        "cpu_set": list(MODULE.CPU_SET),
        "maximum_concurrent_executions": 3,
        "execution_protocol": "parallel_v3",
        "execution_policy": "bounded_parallel_v3_one_v10k_per_node",
        "resource_lock_protocol": "one_v10k_per_node_plus_12_cpu_locks_v1",
        "transition_claim_path": paths["transition_claim"],
        "transition_claim_prefix_index_path": paths["prefix_index"],
        "transition_facts_sha256": "a" * 64,
        "automatic_retry_forbidden": True,
    }


def valid_snapshot() -> dict[str, object]:
    paths = MODULE.expected_remote_paths()
    remote_paths = {key: file_info(value) for key, value in paths.items()}
    payload = valid_claim()
    raw = (json.dumps(payload, sort_keys=True) + "\n").encode()
    encoded = base64.b64encode(raw).decode()
    for label in ("transition_claim", "prefix_index"):
        remote_paths[label].update(
            {
                "exists": True,
                "is_file": True,
                "size": len(raw),
                "mtime_ns": 1,
                "sha256": MODULE.CLAIM_SHA256,
                "json": deepcopy(payload),
                "raw_base64": encoded,
            }
        )
    lock_values = [
        {
            "path": path,
            "realpath": path,
            "exists": True,
            "is_file": True,
            "is_symlink": False,
            "device_major": 0,
            "device_minor": 1,
            "inode": index + 1,
            "holders": [],
            "target_identity_holders": [],
        }
        for index, path in enumerate(MODULE.target_lock_paths())
    ]
    samples = []
    for index, sampled_at in enumerate(
        (NOW - timedelta(seconds=3), NOW - timedelta(seconds=1))
    ):
        samples.append(
            {
                "sample_index": index,
                "sampled_at_utc": MODULE.utc_text(sampled_at),
                "nodes": {
                    node: {
                        "node": node,
                        "sampled_at_utc": MODULE.utc_text(sampled_at),
                        "identifiers": [MODULE.PREFIX, MODULE.RUN_ID, MODULE.TRANSITION_ID],
                        "target_matches": [],
                        "broad_v10k_matches": [],
                        "locks": deepcopy(lock_values),
                    }
                    for node in MODULE.ALL_NODES
                },
            }
        )
    return {
        "schema": MODULE.SNAPSHOT_SCHEMA,
        "collected_at_utc": MODULE.utc_text(NOW),
        "remote_read_only": True,
        "remote_mutation_performed": False,
        "login": {
            "remote_root_realpath": MODULE.REMOTE_ROOT,
            "result_dir_realpath": MODULE.RESULT_DIR,
            "paths": remote_paths,
            "unexpected_result_paths": [],
            "identity_related_paths": [
                deepcopy(remote_paths["transition_claim"]),
                deepcopy(remote_paths["prefix_index"]),
            ],
        },
        "process_samples": samples,
        "sample_separation_seconds": 1.0,
        "queue": [],
        "node_queues": {node: [] for node in MODULE.ALL_NODES},
        "target_queue_matches": [],
        "transport_host_key_sha256": {
            "gateway": "257b961fc4fe419da51800831827dd024f529c5ecb2e91f6537bfaee5bbaa2e5",
            "hpc": "9c461d38cbaa1213f500ae78f504e236942eec6fa6af7663d4538526370d4a01",
        },
        "transport_host_key_type": "ssh-ed25519",
        "pins_verified_by_connection_policy": True,
    }


def test_valid_snapshot_builds_non_scientific_consumed_ledger():
    ledger = MODULE.build_ledger(valid_snapshot(), {"reconciler": {}}, now=NOW)
    assert ledger["reconciliation_conclusion"] == (
        "pre_intent_claim_consumed_no_scientific_run"
    )
    assert ledger["scientific_run_started"] is False
    assert ledger["scientific_result_published"] is False
    assert ledger["original_prefix_reusable"] is False
    assert ledger["automatic_retry_forbidden"] is True
    assert len(ledger["ledger_payload_sha256"]) == 64


def test_claim_and_prefix_index_byte_mismatch_is_rejected():
    snapshot = valid_snapshot()
    snapshot["login"]["paths"]["prefix_index"]["raw_base64"] = "different"
    with pytest.raises(MODULE.ReconciliationError, match="bytes differ"):
        MODULE.validate_snapshot(snapshot, now=NOW)


def test_existing_launch_intent_is_rejected():
    snapshot = valid_snapshot()
    intent = snapshot["login"]["paths"]["launch_intent"]
    intent.update(
        {
            "exists": True,
            "is_file": True,
            "size": 10,
            "mtime_ns": 2,
            "sha256": "b" * 64,
        }
    )
    with pytest.raises(MODULE.ReconciliationError, match="existence mismatch"):
        MODULE.validate_snapshot(snapshot, now=NOW)


def test_target_process_match_on_any_node_is_rejected():
    snapshot = valid_snapshot()
    snapshot["process_samples"][1]["nodes"]["node006"]["target_matches"] = [
        {"pid": 42, "matched_identifiers": [MODULE.PREFIX]}
    ]
    with pytest.raises(MODULE.ReconciliationError, match="target process exists"):
        MODULE.validate_snapshot(snapshot, now=NOW)


def test_missing_seventh_node_is_rejected():
    snapshot = valid_snapshot()
    del snapshot["process_samples"][0]["nodes"]["node007"]
    with pytest.raises(MODULE.ReconciliationError, match="all seven"):
        MODULE.validate_snapshot(snapshot, now=NOW)


def test_claim_sha_change_is_rejected():
    snapshot = valid_snapshot()
    snapshot["login"]["paths"]["transition_claim"]["sha256"] = "f" * 64
    with pytest.raises(MODULE.ReconciliationError, match="SHA-256 differs"):
        MODULE.validate_snapshot(snapshot, now=NOW)


def test_claim_symlink_is_rejected():
    snapshot = valid_snapshot()
    snapshot["login"]["paths"]["transition_claim"]["is_symlink"] = True
    with pytest.raises(MODULE.ReconciliationError, match="regular non-symlink"):
        MODULE.validate_snapshot(snapshot, now=NOW)


def test_target_result_path_is_rejected():
    snapshot = valid_snapshot()
    snapshot["login"]["unexpected_result_paths"] = [
        file_info(MODULE.expected_remote_paths()["canonical_json"], exists=True)
    ]
    with pytest.raises(MODULE.ReconciliationError, match="result path is present"):
        MODULE.validate_snapshot(snapshot, now=NOW)


def test_target_queue_match_is_rejected():
    snapshot = valid_snapshot()
    snapshot["target_queue_matches"] = [MODULE.PREFIX]
    with pytest.raises(MODULE.ReconciliationError, match="queue match"):
        MODULE.validate_snapshot(snapshot, now=NOW)


def test_target_lock_holder_is_rejected():
    snapshot = valid_snapshot()
    snapshot["process_samples"][0]["nodes"]["node003"]["locks"][0][
        "target_identity_holders"
    ] = [{"pid": 42, "process": {"matched_identifiers": [MODULE.RUN_ID]}}]
    with pytest.raises(MODULE.ReconciliationError, match="holds a protected lock"):
        MODULE.validate_snapshot(snapshot, now=NOW)


def test_stale_snapshot_is_rejected():
    snapshot = valid_snapshot()
    later = NOW + MODULE.SNAPSHOT_MAX_AGE + timedelta(seconds=1)
    with pytest.raises(MODULE.ReconciliationError, match="snapshot is stale"):
        MODULE.validate_snapshot(snapshot, now=later)


def test_o_excl_write_never_overwrites():
    output = MODULE.TRANSITION_EVIDENCE_PATH
    before = output.read_bytes()
    with pytest.raises(MODULE.ReconciliationError, match="already exists"):
        MODULE.write_o_excl_json(output, {"schema": MODULE.SCHEMA})
    assert output.read_bytes() == before
