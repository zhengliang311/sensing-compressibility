"""Construct fixed-row preparation metadata in memory, with no execution API.

Odd rows consume only the settled three-pilot release. Even rows describe the
actual missing first-child acceptance and shared-boundary requirements; this
entry cannot manufacture or accept a future dependency record.
"""

from __future__ import annotations

from copy import deepcopy
import csv
import hashlib
import io

try:
    from . import build_stage1_v10k_post_pilot_release_20261006 as release_reader
except ImportError:
    import build_stage1_v10k_post_pilot_release_20261006 as release_reader

CONFIG_REL = "configs/stage1_v10k_remaining_children_binding_20261006.json"
PILOT_RELEASE_REL = release_reader.OUTPUT_REL
SEQUENCES = tuple(range(9,21))
ODD_SEQUENCES = (9,11,13,15,17,19)
SETTINGS = dict(allocated_logical_cpus=24,scientific_physical_cores=12,memory_gib=64,
    minimum_live_available_memory_gib=96,walltime_seconds=86400,watchdog_seconds=82800,
    heartbeat_seconds=300,tol=1e-9,residual_gate=1e-7,max_parallel_jobs=6,max_jobs_per_node=1)


class PreparationError(ValueError):
    pass


def _frozen_rows(batch_bytes):
    # Reuse the required frozen batch identity, not a new preparation digest.
    if hashlib.sha256(batch_bytes).hexdigest()!=release_reader.BATCH_SHA256:
        raise PreparationError("frozen twenty-row batch bytes differ")
    rows={int(row["sequence"]):row for row in csv.DictReader(io.StringIO(batch_bytes.decode("utf-8-sig")))}
    return rows


def _configuration(configuration,rows):
    if (configuration.get("schema")!="stage1_v10k_remaining_children_preparation_v1"
            or configuration.get("batch_id")!="stage1_v10k_parallel_v3_20260901"
            or configuration.get("batch_relative_path")!=release_reader.BATCH_REL
            or configuration.get("pilot_release_relative_path")!=PILOT_RELEASE_REL
            or any(configuration.get(key)!=value for key,value in SETTINGS.items())
            or [task.get("sequence") for task in configuration.get("tasks",[])]!=list(SEQUENCES)):
        raise PreparationError("fixed remaining-child configuration differs")
    for task in configuration["tasks"]:
        sequence=task["sequence"]
        row=rows[sequence]
        odd=sequence in ODD_SEQUENCES
        expected=dict(sequence=sequence,phase=row["phase"],prefix=row["proposed_prefix"],
            interval=[float(row["lower"]),float(row["upper"])],parent_prefix=row["parent_prefix"],
            child_index=int(row["child_index"]),execution_role=row["execution_role"],
            dependency_sequence=None if odd else sequence-1,
            dependency_prefix=None if odd else rows[sequence-1]["proposed_prefix"])
        if task!=expected:
            raise PreparationError("target differs from frozen row "+str(sequence))
        expected_dependency=("parallel_v3_three_way_pilot_terminal_pass" if odd else
            rows[sequence-1]["proposed_prefix"]+":child_pass_and_boundary_review")
        if (row["depends_on"]!=expected_dependency or row["execution_role"]!=
                ("parallel_v3_regular" if odd else "parallel_v3_sibling")):
            raise PreparationError("frozen child role/dependency differs")


def _missing_even_dependency(task,rows):
    prior=rows[task["sequence"]-1]
    parent=rows[task["sequence"]]
    return dict(
        dependency_sequence=task["sequence"]-1,
        original_prefix=prior["proposed_prefix"],
        interval=[float(prior["lower"]),float(prior["upper"])],
        parent_prefix=parent["parent_prefix"],
        shared_boundary=float(parent["lower"]),
        required_evidence=[
            "unambiguous scheduler and scientific terminal acceptance of the first child",
            "published JSON/NPZ/time and complete terminal/claim records for its accepted identity",
            "fixed matrix, interval, Parseval energy, tolerance and residual requirements",
            "accepted first-child leaves cover its original interval without gaps or overlap",
            "shared-boundary review confirms no truncated complete eigenspace block",
            "historical-parent spectrum/modal diagnostics explained under the existing boundary rules",
            "non-overwriting small evidence collection and original-to-replacement mapping if needed"
        ],
        historical_parent_diagnostics=[f"{release_reader.PARENT_REL}/{parent['parent_prefix']}{suffix}"
                                       for suffix in (".json",".npz")],
        acceptance_record=None,
        shared_boundary_record=None,
        execution_binding_available=False,
    )


def build_bindings(configuration,batch_bytes,pilot_release):
    """Return readiness for later focused integration; perform no file I/O."""
    rows=_frozen_rows(batch_bytes)
    _configuration(configuration,rows)
    # This consumes stored acceptance/lineage metadata only. The producer,
    # accepted NPZs and boundary reconstruction are never called or read.
    release_reader.verify_release_record(pilot_release)
    pilot_binding=dict(
        source_relative_path=PILOT_RELEASE_REL,
        original_release_target=deepcopy(pilot_release["target"]),
        accepted_pilot_relationships=deepcopy(pilot_release["pilot_release"]),
        scientific_contract=deepcopy(pilot_release["scientific_contract"]),
    )
    targets=[]
    for configured in configuration["tasks"]:
        task=deepcopy(configured)
        sequence=task["sequence"]
        row=rows[sequence]
        task.update(parent_interval=[float(row["parent_lower"]),float(row["parent_upper"])],
            existing_parent_json_sha256=row["parent_json_sha256"],
            frozen_dependency=row["depends_on"],
            settings=deepcopy(SETTINGS),
            scientific_execution_authorized=False)
        if sequence in ODD_SEQUENCES:
            task.update(state="READY_FOR_FOCUSED_EXECUTION_INTEGRATION",pilot_binding=deepcopy(pilot_binding),
                integration_requirements=[
                    "reviewed target-aware compute worker and launcher in a new immutable source bundle",
                    "same named scheduler controls with fresh per-node and account-capacity admission",
                    "exclusive target identity, existing once-only intent/receipt family and unknown-state hold"
                ])
        else:
            task.update(state="HELD_FIRST_CHILD_ACCEPTANCE_AND_SHARED_BOUNDARY",
                pilot_binding=deepcopy(pilot_binding),missing_dependency=_missing_even_dependency(task,rows))
        targets.append(task)
    return dict(schema="stage1_v10k_remaining_children_preparation_v1",state="PREPARATION_ONLY",
        source_configuration=CONFIG_REL,batch_id=configuration["batch_id"],
        batch_relative_path=release_reader.BATCH_REL,
        existing_batch_sha256=release_reader.BATCH_SHA256,
        ordered_sequences=list(SEQUENCES),ready_for_focused_integration=list(ODD_SEQUENCES),
        held_for_future_dependency=[sequence for sequence in SEQUENCES if sequence not in ODD_SEQUENCES],
        selection_policy="first eligible frozen CSV row; skip dependency-held rows, retain P1/P2 priority",
        scientific_computation_performed=False,snapshot_installed=False,targets=targets)


def target_binding(preparation,sequence):
    if sequence not in SEQUENCES or preparation.get("state")!="PREPARATION_ONLY":
        raise PreparationError("fixed preparation target absent")
    return deepcopy(next(task for task in preparation["targets"] if task["sequence"]==sequence))
