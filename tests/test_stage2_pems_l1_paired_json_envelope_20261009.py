"""New unused in-memory projection only; no binding review, Session or science."""

import ast
from copy import deepcopy
import json
from pathlib import Path

import pytest

from scripts.revision import submit_stage2_pems_l1_validation_resample_hpc_20261001_via_gpu2 as entry


def held_contract():
    binding_hash = "b" * 64  # Synthetic existing binding identity, not a new digest.
    launcher = entry.REMOTE_ROOT + "/code_snapshots/stage2_pems_l1_validation_resample_isolated_hpc_20261006/scripts/revision/launch_stage2_pems_l1_validation_resample_isolated_hpc_20261006.sh"
    return dict(state="PREPARATION_ONLY", admission_state="HELD_ROOT_AUTHORITY_AND_NAMED_ENTRY_ADAPTATION",
        manifest=dict(binding_sha256=binding_hash, allocation_root_bootstrap_provided=False,
                      named_entry_adaptation_complete=False),
        plan=dict(resampling=dict(replicate_count=639, root_seed=20260912)),
        files={"snapshot/configs/paired_isolation_binding.json": binding_hash}, launcher=launcher,
        launcher_environment={"S2_PEMS_PAIRED_BINDING_SHA256": binding_hash},
        sbatch_argv=["sbatch", "--parsable", "--export=ALL,S2_PEMS_PAIRED_BINDING_SHA256=" + binding_hash, launcher],
        install_members=(dict(remote_relative_path="snapshot/control.py", body=b"mock-control", sha256="c" * 64, mode=0o644),),
        original_manifest_bytes=b'{"mock-original":true}', allocation_root_bootstrap_provided=False,
        named_entry_adaptation_complete=False, actual_execution_authorized=False,
        write_performed=False, scientific_computation_performed=False)


def test_local_byte_members_are_not_projected_and_fixed_argv_survives_json_roundtrip(monkeypatch):
    monkeypatch.setattr(entry, "Session", lambda: pytest.fail("projection tried a connection"))
    contract = held_contract()
    original = deepcopy(contract)
    envelope = entry.isolated_remote_envelope(contract)
    decoded = json.loads(json.dumps(envelope))
    assert decoded == envelope
    assert decoded["sbatch_argv"] == contract["sbatch_argv"]
    assert decoded["launcher_environment"] == contract["launcher_environment"]
    assert "install_members" not in envelope and "original_manifest_bytes" not in envelope
    assert contract == original and type(contract["install_members"][0]["body"]) is bytes
    assert all(envelope[name] is False for name in ("allocation_root_bootstrap_provided",
        "named_entry_adaptation_complete", "actual_execution_authorized", "write_performed", "scientific_computation_performed"))
    envelope["manifest"]["binding_sha256"] = "changed-local-copy"
    envelope["sbatch_argv"].append("changed-local-copy")
    assert contract == original


@pytest.mark.parametrize("change", ["lost_export", "changed_binding", "extra_sbatch_argument"])
def test_changed_binding_export_or_fixed_submit_arguments_are_rejected(change):
    contract = held_contract()
    if change == "lost_export":
        contract["launcher_environment"] = {}
    elif change == "changed_binding":
        contract["manifest"]["binding_sha256"] = "d" * 64
    else:
        contract["sbatch_argv"].append("--requeue")
    with pytest.raises(entry.SubmissionError, match="binding export and sbatch argv"):
        entry.isolated_remote_envelope(contract)


@pytest.mark.parametrize("field", ["allocation_root_bootstrap_provided", "scientific_computation_performed"])
def test_projection_cannot_promote_held_preparation_or_supply_authority(field):
    contract = held_contract()
    contract[field] = True
    with pytest.raises(entry.SubmissionError, match="held preparation contract"):
        entry.isolated_remote_envelope(contract)


def test_existing_main_cli_remote_sources_and_install_execution_are_unchanged():
    root = Path(__file__).resolve().parents[1]
    relative = Path("scripts/revision/submit_stage2_pems_l1_validation_resample_hpc_20261001_via_gpu2.py")
    before = root / "code_snapshots/stage2_pems_l1_paired_entry_before_json_envelope_20261009" / relative
    original = ast.parse(before.read_text(encoding="utf-8"))
    current = ast.parse((root / relative).read_text(encoding="utf-8"))
    current.body = [node for node in current.body if not (
        isinstance(node, ast.FunctionDef) and node.name == "isolated_remote_envelope") and not (
        isinstance(node, ast.ImportFrom) and node.module == "copy" and [item.name for item in node.names] == ["deepcopy"])]
    assert ast.dump(current, include_attributes=False) == ast.dump(original, include_attributes=False)
