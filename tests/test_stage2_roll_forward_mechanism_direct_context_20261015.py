"""First pure checks for the new direct resource context, not r1 science."""

from __future__ import annotations

import copy
import json
import sys
from types import SimpleNamespace

import pytest

from scripts.revision import stage2_roll_forward_mechanism_direct_context_20261015 as context


def _case():
    admission = {
        "schema": context.SCHEMA,
        "system": "pems",
        "node": "node004",
        "scientific_snapshot": context.SCIENTIFIC_SNAPSHOT.as_posix(),
        "captured_at_epoch": 1000.0,
        "node_evidence_reference": "logs/synthetic_target_node_only.json",
        "reserved_batch_logical_cpus": 4,
        "logical_cpu_pair": [2, 98],
        "occupied_logical_cpus": [0, 1, 96, 97],
        "memory_bytes": context.MEMORY_BYTES,
        "mem_available_kib": 16 * 1024**2,
    }
    actual = {
        "hostname": "node004",
        "uid": 1004,
        "gid": 1008,
        "environment": {
            "SCHEDULEURM_TASK_ID": "t0999",
            "SCHEDULEURM_LAUNCH_TOKEN": "synthetic_launch",
        },
        "allowed": (0, 1, 2, 3, 96, 97, 98, 99),
        "topology": {2: (0, 2), 98: (0, 2), 3: (0, 3)},
        "live_mem_available_kib": 16 * 1024**2,
        "now": 1010.0,
    }
    return admission, actual


def test_two_tasks_reserve_four_logical_cpus_and_one_disjoint_core_each():
    admission, actual = _case()
    assert context.validate_context(admission, "pems", "t0999", **actual) == (2, 98)


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("captured_at_epoch", 800.0, "older than 120"),
        ("occupied_logical_cpus", [98], "unoccupied"),
        ("logical_cpu_pair", [2, 3], "physical core"),
        ("memory_bytes", 7 * 1024**3, "8-GiB"),
    ],
)
def test_missing_resource_condition_holds_before_scientific_import(field, value, reason):
    admission, actual = _case()
    admission[field] = value
    with pytest.raises(context.ContextError, match=reason):
        context.validate_context(admission, "pems", "t0999", **actual)


def test_scheduler_launch_and_live_memory_are_required():
    admission, actual = _case()
    actual["environment"] = {"SCHEDULEURM_TASK_ID": "t0999"}
    with pytest.raises(context.ContextError, match="matching scheduleurm"):
        context.validate_context(admission, "pems", "t0999", **actual)
    admission, actual = _case()
    actual["live_mem_available_kib"] = 7 * 1024**2
    with pytest.raises(context.ContextError, match="8-GiB"):
        context.validate_context(admission, "pems", "t0999", **actual)


def test_ready_is_exact_source_inventory_not_scientific_acceptance():
    ready = {
        "snapshot": context.SCIENTIFIC_SNAPSHOT.as_posix(),
        "entrypoint": context.WORKER_REL,
        "files": [
            {"path": path} for path in (*context.SOURCE_RELATIVES, *context.BINDINGS.values())
        ],
    }
    assert context.validate_ready(ready) is None
    incomplete = copy.deepcopy(ready)
    incomplete["files"].pop()
    with pytest.raises(context.ContextError, match="source-only READY"):
        context.validate_ready(incomplete)


def test_fallback_to_live_repository_module_stops_before_array_reads(monkeypatch):
    relative = context.SOURCE_RELATIVES[0]
    name = relative.removesuffix(".py").replace("/", ".")
    monkeypatch.setitem(sys.modules, name, SimpleNamespace(__file__="uninstalled_live_source.py"))
    monkeypatch.setattr(context.importlib, "import_module", lambda _name: SimpleNamespace())
    monkeypatch.setattr(context.sys, "path", list(sys.path))
    with pytest.raises(context.ContextError, match="installed r1 snapshot"):
        context.load_scientific_worker()


def test_plan_reads_no_admission_or_scientific_input(monkeypatch, capsys):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("plan must not read or import actual scientific inputs")

    monkeypatch.setattr(context, "_read_json_small", forbidden)
    monkeypatch.setattr(context, "load_scientific_worker", forbidden)
    assert (
        context.run(
            ["--system", "pems", "--admission-json", "missing.json", "--scheduler-task-id", "t0999"]
        )
        == 0
    )
    plan = json.loads(capsys.readouterr().out)
    assert plan["scientific_execution"] is False
    assert plan["reserved_batch_logical_cpus"] == 4
    assert plan["scientific_snapshot"].startswith("/home/")


def test_failed_actual_context_clears_four_temporary_password_variables(monkeypatch):
    def fail(*_args, **_kwargs):
        raise context.ContextError("synthetic resource hold")

    monkeypatch.setattr(context, "run", fail)
    for name in context.PASSWORD_ENVIRONMENTS:
        monkeypatch.setenv(name, "synthetic_not_printed")
    with pytest.raises(context.ContextError, match="resource hold"):
        context.main([])
    assert all(name not in context.os.environ for name in context.PASSWORD_ENVIRONMENTS)


def test_r2_context_uses_target_capacity_without_inherited_global_cpu_cap():
    admission, actual = _case()
    # Historical global quota fields are no longer admission criteria.
    admission["account_external_logical_cpu_upper_bound"] = 128
    assert context.validate_context(admission, "pems", "t0999", **actual) == (2, 98)
    assert context.CONTROL_SNAPSHOT.as_posix().endswith("direct_context_20261015_r2")
    assert context.SCIENTIFIC_SNAPSHOT.as_posix().endswith("mechanism_20261015_r1")
