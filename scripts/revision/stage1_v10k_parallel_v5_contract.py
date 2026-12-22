"""Pure, one-way identity contract for Stage 1 parallel-v5 control records.

The module performs no I/O and imports no project module.  It is therefore a
leaf dependency shared by the v5 coordinator, dispatcher, collector, and
runner wrapper without creating a hash or import cycle.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

CONTRACT_SCHEMA = "stage1_v10k_parallel_v5_contract_v1"
CONTROL_PROTOCOL = "parallel_v5_terminal_and_claim_recovery"
BASE_BATCH_ID = "stage1_v10k_parallel_v3_20260901"
BATCH_ID = BASE_BATCH_ID
BASE_BATCH_SHA256 = "42787f0051b204355e8fc87db6c4bdf0fe8831222031f3b58a331656256ae632"
V5_AMENDMENT_SHA256 = "2d296cafedced54adbf7a58d6d687d6f88ee9ff5b7e890cb6768a1cbc4bba5d6"
TERMINAL_LEDGER_SHA256 = "c76ef64131bd7b6a704962ebc5dfa141785d2cdf191783d23b5b3ea21abd7713"
CLAIM_LEDGER_SHA256 = "bc77eced7d85ea22ad12e02adefd3e9178a8ca4f21e0b7c11094926413b1d33e"
PILOT_CAPACITY = 3
POST_PILOT_CAPACITY = 6

FAILED_PREFIX = "all4_w10_10500000_10531250_recert_r2"
RECOVERY_PREFIX = "all4_w10_10500000_10531250_recert_r3"
FAILED_RUN_ID = "pv3_10500000_10531250_20260901T130244Z_9f946a31"
FAILED_TRANSITION_ID = "e9277bcbc64ddf82e661d58a285a5ba347b89dac125911fe7af09cc2191887b7"
FAILED_TRANSITION_EVIDENCE_SHA256 = (
    "8bd3355bb8c25ea4042c31a343cf3605092d3fe35b1108c3a73ae0aee45fc328"
)
FAILED_TRANSITION_CLAIM_SHA256 = "4c8cf966755845cbbc4079d26d4181ea38c2c1709dfdcdbe142b490d3c19b558"
FAILED_TERMINAL_RECORD_SHA256 = "67a8642f7d252486f41e0d7516272d63042b66261d351efc87340c844ae76c68"
FAILED_DISPOSITION = "terminal_scheduler_conflict_no_scientific_publication"

CONSUMED_PREFIX = "all4_w10_07500000_07750000_recert_r2"
SLOT2_PREFIX = "all4_w10_07500000_07750000_recert_r3"
CONSUMED_RUN_ID = "pv3_07500000_07750000_20260901T152801Z_1e962d78"
CONSUMED_TRANSITION_ID = "11583e40e4b1796629df96661df8ba1738714885c5c251f0e22f081099281a01"
CONSUMED_TRANSITION_EVIDENCE_SHA256 = (
    "12a725c2a83ac13423c42d2215df7d66c0efc25ce12b145cfa15b51cbbfde621"
)
CONSUMED_CLAIM_SHA256 = "c5658c876e3f8197b69ad557196d796ea9498071d0262a2dc12c98033cd03208"
CONSUMED_DISPOSITION = "pre_intent_claim_consumed_no_scientific_run"


class ContractError(RuntimeError):
    """A value differs from the immutable v5 control contract."""


# sequence, prefix, lower, upper, parent prefix, parent JSON SHA256, child index
ROW_IDENTITIES = (
    (
        1,
        "all4_w10_10437500_10468750_recert_r2",
        "1.04375",
        "1.046875",
        "all4_w10_104375_105000",
        "fc5e00ae7996c82ff18f7eb1728bfeb31bd47c1bfb8855f6c5ab9823f2fd5e69",
        1,
    ),
    (
        2,
        "all4_w10_10468750_10500000_recert_r2",
        "1.046875",
        "1.05",
        "all4_w10_104375_105000",
        "fc5e00ae7996c82ff18f7eb1728bfeb31bd47c1bfb8855f6c5ab9823f2fd5e69",
        2,
    ),
    (
        3,
        RECOVERY_PREFIX,
        "1.05",
        "1.053125",
        "all4_w10_105000_105625",
        "ed1249ca742fe150ad97f116d6e7ad94b2e6008a2e235f10cc9582fd1038ffa8",
        1,
    ),
    (
        4,
        "all4_w10_10531250_10562500_recert_r2",
        "1.053125",
        "1.05625",
        "all4_w10_105000_105625",
        "ed1249ca742fe150ad97f116d6e7ad94b2e6008a2e235f10cc9582fd1038ffa8",
        2,
    ),
    (
        5,
        SLOT2_PREFIX,
        "0.75",
        "0.775",
        "all4_w10_075_080",
        "9bf4c9f9a48e16eba513bb7a93c124dafbc475fb38ddaee2c63bb8d2b6d1cbdc",
        1,
    ),
    (
        6,
        "all4_w10_07750000_08000000_recert_r2",
        "0.775",
        "0.8",
        "all4_w10_075_080",
        "9bf4c9f9a48e16eba513bb7a93c124dafbc475fb38ddaee2c63bb8d2b6d1cbdc",
        2,
    ),
    (
        7,
        "all4_w10_09750000_09875000_recert_r2",
        "0.975",
        "0.9875",
        "all4_w10_0975_1000",
        "55e4b01adae5cd6cdce48abdf56251ea9eb8e6c08f83102e67b193dac85c51d4",
        1,
    ),
    (
        8,
        "all4_w10_09875000_10000000_recert_r2",
        "0.9875",
        "1.0",
        "all4_w10_0975_1000",
        "55e4b01adae5cd6cdce48abdf56251ea9eb8e6c08f83102e67b193dac85c51d4",
        2,
    ),
    (
        9,
        "all4_w10_10125000_10187500_recert_r2",
        "1.0125",
        "1.01875",
        "all4_w10_10125_10250",
        "45bfaba6dfa0bb7775b837a5cf104a67b0d73ed4eaee17aefabb7ff2948a74b6",
        1,
    ),
    (
        10,
        "all4_w10_10187500_10250000_recert_r2",
        "1.01875",
        "1.025",
        "all4_w10_10125_10250",
        "45bfaba6dfa0bb7775b837a5cf104a67b0d73ed4eaee17aefabb7ff2948a74b6",
        2,
    ),
    (
        11,
        "all4_w10_10250000_10312500_recert_r2",
        "1.025",
        "1.03125",
        "all4_w10_10250_10375",
        "318f8ab56afa3117001647341ae7608c6224b11f43304d14e3efe724c78e6bd0",
        1,
    ),
    (
        12,
        "all4_w10_10312500_10375000_recert_r2",
        "1.03125",
        "1.0375",
        "all4_w10_10250_10375",
        "318f8ab56afa3117001647341ae7608c6224b11f43304d14e3efe724c78e6bd0",
        2,
    ),
    (
        13,
        "all4_w10_09000000_09125000_recert_r2",
        "0.9",
        "0.9125",
        "all4_w10_0900_0925",
        "e15cb730f2e4899a6f9129b7a10cc65e47e5d1d7bb44a7f18701e59076c6d644",
        1,
    ),
    (
        14,
        "all4_w10_09125000_09250000_recert_r2",
        "0.9125",
        "0.925",
        "all4_w10_0900_0925",
        "e15cb730f2e4899a6f9129b7a10cc65e47e5d1d7bb44a7f18701e59076c6d644",
        2,
    ),
    (
        15,
        "all4_w10_08000000_08125000_recert_r2",
        "0.8",
        "0.8125",
        "all4_w10_080_0825",
        "95a93d243396dee4db66b891b71002c49e796ea2bd308703c8da39add9d6f126",
        1,
    ),
    (
        16,
        "all4_w10_08125000_08250000_recert_r2",
        "0.8125",
        "0.825",
        "all4_w10_080_0825",
        "95a93d243396dee4db66b891b71002c49e796ea2bd308703c8da39add9d6f126",
        2,
    ),
    (
        17,
        "all4_w10_09500000_09625000_recert_r2",
        "0.95",
        "0.9625",
        "all4_w10_0950_0975",
        "8d7b50301ad8f0467a12fbd72acdb784e0a986a58e2e68f6342e2753868e2c8a",
        1,
    ),
    (
        18,
        "all4_w10_09625000_09750000_recert_r2",
        "0.9625",
        "0.975",
        "all4_w10_0950_0975",
        "8d7b50301ad8f0467a12fbd72acdb784e0a986a58e2e68f6342e2753868e2c8a",
        2,
    ),
    (
        19,
        "all4_w10_10000000_10062500_recert_r2",
        "1.0",
        "1.00625",
        "all4_w10_10000_10125",
        "266088a887f4623c654e725362c5bc45d95e8f762ea7aed3e450630e9bbc52b5",
        1,
    ),
    (
        20,
        "all4_w10_10062500_10125000_recert_r2",
        "1.00625",
        "1.0125",
        "all4_w10_10000_10125",
        "266088a887f4623c654e725362c5bc45d95e8f762ea7aed3e450630e9bbc52b5",
        2,
    ),
)


def canonical_bytes(value: Any) -> bytes:
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ContractError("value is not canonical-JSON serializable") from exc


def canonical_digest(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def _field(row: Any, name: str) -> Any:
    if isinstance(row, Mapping):
        return row.get(name)
    return getattr(row, name, None)


def row_identity(row: Any) -> dict[str, Any]:
    try:
        lower = Decimal(str(_field(row, "lower")))
        upper = Decimal(str(_field(row, "upper")))
    except InvalidOperation as exc:
        raise ContractError("row interval is invalid") from exc
    return {
        "sequence": _field(row, "sequence"),
        "prefix": _field(row, "prefix"),
        "lower": str(lower),
        "upper": str(upper),
        "parent_prefix": _field(row, "parent_prefix"),
        "parent_json_sha256": _field(row, "parent_json_sha256"),
        "child_index": _field(row, "child_index"),
    }


def exact_row(row: Any) -> dict[str, Any]:
    identity = row_identity(row)
    candidates = [
        item
        for item in ROW_IDENTITIES
        if item[0] == identity["sequence"] and item[1] == identity["prefix"]
    ]
    if len(candidates) != 1:
        raise ContractError("row is absent from the exact v5 graph")
    sequence, prefix, lower, upper, parent, parent_sha, child = candidates[0]
    expected = {
        "sequence": sequence,
        "prefix": prefix,
        "lower": str(Decimal(lower)),
        "upper": str(Decimal(upper)),
        "parent_prefix": parent,
        "parent_json_sha256": parent_sha,
        "child_index": child,
    }
    if identity != expected:
        raise ContractError("row identity differs from the exact v5 graph")
    return expected


def expected_terminal_supersedes() -> dict[str, Any]:
    return {
        "prefix": FAILED_PREFIX,
        "run_id": FAILED_RUN_ID,
        "transition_id": FAILED_TRANSITION_ID,
        "transition_evidence_sha256": FAILED_TRANSITION_EVIDENCE_SHA256,
        "transition_claim_sha256": FAILED_TRANSITION_CLAIM_SHA256,
        "terminal_record_sha256": FAILED_TERMINAL_RECORD_SHA256,
        "disposition": FAILED_DISPOSITION,
        "scientific_run_started": True,
        "scientific_result_published": False,
        "scientific_dependency_eligible": False,
        "recovery_depth": 1,
        "reconciliation_ledger_sha256": TERMINAL_LEDGER_SHA256,
        "recovery_amendment_sha256": V5_AMENDMENT_SHA256,
    }


def expected_claim_supersedes() -> dict[str, Any]:
    return {
        "prefix": CONSUMED_PREFIX,
        "run_id": CONSUMED_RUN_ID,
        "transition_id": CONSUMED_TRANSITION_ID,
        "transition_evidence_sha256": CONSUMED_TRANSITION_EVIDENCE_SHA256,
        "transition_claim_sha256": CONSUMED_CLAIM_SHA256,
        "disposition": CONSUMED_DISPOSITION,
        "scientific_run_started": False,
        "scientific_result_published": False,
        "recovery_depth": 1,
        "reconciliation_ledger_sha256": CLAIM_LEDGER_SHA256,
        "recovery_amendment_sha256": V5_AMENDMENT_SHA256,
    }


def expected_fresh_child_lineage(row: Any) -> dict[str, Any]:
    identity = exact_row(row)
    if identity["sequence"] in {1, 3, 5}:
        raise ContractError("fresh-child lineage is undefined for this row")
    return {
        "kind": "fresh_base_child",
        "base_batch_id": BASE_BATCH_ID,
        "base_batch_sha256": BASE_BATCH_SHA256,
        "logical_sequence": identity["sequence"],
        "parent_prefix": identity["parent_prefix"],
        "parent_json_sha256": identity["parent_json_sha256"],
        "recovery_depth": 0,
        "recovery_amendment_sha256": V5_AMENDMENT_SHA256,
    }


def expected_lineage_for(row: Any) -> dict[str, Any]:
    identity = exact_row(row)
    if identity["sequence"] == 3 and identity["prefix"] == RECOVERY_PREFIX:
        return expected_terminal_supersedes()
    if identity["sequence"] == 5 and identity["prefix"] == SLOT2_PREFIX:
        return expected_claim_supersedes()
    if identity["sequence"] != 1:
        return expected_fresh_child_lineage(row)
    raise ContractError("lineage is undefined for the legacy row")


def runtime_lineage_for(row: Any, capacity: int) -> dict[str, Any]:
    identity = exact_row(row)
    if type(capacity) is not int or capacity not in {
        PILOT_CAPACITY,
        POST_PILOT_CAPACITY,
    }:
        raise ContractError("runtime capacity is outside the v5 contract")
    sequence = identity["sequence"]
    if sequence == 3:
        recovery = (
            FAILED_PREFIX,
            FAILED_RUN_ID,
            FAILED_TRANSITION_ID,
            FAILED_DISPOSITION,
            1,
            TERMINAL_LEDGER_SHA256,
        )
    elif sequence == 5:
        recovery = (
            CONSUMED_PREFIX,
            CONSUMED_RUN_ID,
            CONSUMED_TRANSITION_ID,
            CONSUMED_DISPOSITION,
            1,
            CLAIM_LEDGER_SHA256,
        )
    elif sequence != 1:
        recovery = (
            f"fresh_parent:{identity['parent_prefix']}",
            "not_applicable_fresh_child",
            "not_applicable_fresh_child",
            "fresh_base_child",
            0,
            None,
        )
    else:
        raise ContractError("runtime lineage is undefined for the legacy row")
    return {
        "supersedes": expected_lineage_for(row),
        "recovery_of_prefix": recovery[0],
        "recovery_of_run_id": recovery[1],
        "recovery_of_transition_id": recovery[2],
        "recovery_disposition": recovery[3],
        "recovery_depth": recovery[4],
        "recovery_amendment_sha256": V5_AMENDMENT_SHA256,
        "reconciliation_ledger_sha256": recovery[5],
        "dispatcher_control_protocol": CONTROL_PROTOCOL,
        "maximum_concurrent_executions": capacity,
    }


def transition_derivation(
    *,
    snapshot_sha256: str,
    generation: int,
    row: Any,
) -> dict[str, Any]:
    identity = exact_row(row)
    return {
        "schema": "stage1_v10k_parallel_v5_transition_derivation_v1",
        "snapshot_sha256": snapshot_sha256,
        "generation": generation,
        "prefix": identity["prefix"],
        "interval": [identity["lower"], identity["upper"]],
        "batch_id": BATCH_ID,
        "base_batch_id": BASE_BATCH_ID,
        "batch_csv_sha256": BASE_BATCH_SHA256,
        "v5_recovery_amendment_sha256": V5_AMENDMENT_SHA256,
        "terminal_reconciliation_ledger_sha256": TERMINAL_LEDGER_SHA256,
        "supersedes": expected_lineage_for(row),
    }


def transition_id_for(derivation: Mapping[str, Any]) -> str:
    return canonical_digest(dict(derivation))
