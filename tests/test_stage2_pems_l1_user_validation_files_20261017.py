"""Only new ordinary-user file/context/merge contracts with synthetic inputs."""

from __future__ import annotations

from argparse import Namespace
import hashlib
import json
from pathlib import Path
import uuid

import numpy as np
import pytest

from scripts.revision import stage2_pems_l1_user_validation_files_20261017 as adapter
from scripts.revision import stage2_pems_l1_validation_resample_file_worker as files
from scripts.revision import stage2_validation_curve_resample_bundle as core
from scripts.revision import stage2_validation_curve_resample_shards as sharding
from tests.test_stage2_validation_curve_resample_shards import synthetic_context

REPOSITORY = Path(__file__).resolve().parents[1]
ORDER = REPOSITORY / "configs/stage2_pems_l1_ordinary_validation_20261017_r1.json"


@pytest.fixture
def tmp_path():
    # Avoid pytest's mode-0700 temporary parents on this Windows workspace.
    # Retain these tiny synthetic files; no cleanup touches existing evidence.
    directory = REPOSITORY / "output" / ("pems_user_file_contract_" + uuid.uuid4().hex)
    directory.mkdir(parents=True)
    return directory


def file_fixture(directory: Path, artifacts: list[dict], contract: dict):
    sources = []
    for index, artifact in enumerate(artifacts):
        metadata_path = directory / f"coordinate_{index}.metadata.json"
        payload_path = directory / f"coordinate_{index}.npz"
        raw = core.canonical_json_bytes(artifact["metadata"])
        metadata_path.write_bytes(raw)
        np.savez(payload_path, **{name: artifact[name] for name in files.PREDICTION_PAYLOAD_KEYS})
        sources.append(files.ArtifactSource(
            inventory_file_sha256=hashlib.sha256(b"fixed_fixture_inventory").hexdigest(),
            metadata=artifact["metadata"], metadata_file_sha256=hashlib.sha256(raw).hexdigest(),
            metadata_path=metadata_path, payload_file_sha256=files._file_sha256(payload_path), payload_path=payload_path))
    bound = dict(contract)
    expected = {source.coordinate: source.artifact_identity_sha256 for source in sources}
    receipts = core.seal_artifact_receipt_manifest([
        dict(k=source.coordinate[0], model_seed=source.coordinate[1],
             artifact_identity_sha256=source.artifact_identity_sha256,
             external_receipt_sha256=source.external_receipt_sha256) for source in sources
    ], verifier_identity_sha256=files.VERIFIER_IDENTITY_SHA256)
    bound.update(artifact_verifier=files._FileReceiptVerifier(sources), artifact_receipt_manifest=receipts,
        expected_artifact_identities=expected,
        expected_artifact_receipt_manifest_sha256=receipts["manifest_identity_sha256"],
        expected_artifact_verifier_identity_sha256=files.VERIFIER_IDENTITY_SHA256)
    points = core.formal_budget_grid(bound["ranking"], K_op=bound["K_op"], deployable_capacity=bound["deployable_capacity"])
    bound["expected_evaluation_identity_collection_sha256"] = core.evaluation_identity_collection_sha256([
        dict(k=point["k"], ordered_evaluation_identity_sha256s=[expected[(point["k"], seed)] for seed in bound["model_seeds"]])
        for point in points])
    return sources, bound


@pytest.mark.parametrize("stochasticity", [core.DETERMINISTIC_DECODER, core.STOCHASTIC_DECODER])
def test_file_roundtrip_and_original_package_schema(tmp_path, stochasticity):
    _truth, _mask, _reference, artifacts, contract = synthetic_context(stochasticity)
    sources, contract = file_fixture(tmp_path, artifacts, contract)
    original = core.build_validation_curve_resample_package(artifacts, **contract)
    records = []
    for start, stop in [(0, 113), (113, 639)]:
        shard, header = adapter.compute_file_shard(sources, contract, start=start, stop=stop)
        record = adapter.shard_record(shard, header, contract, task_id=f"t{start + 1}", node="node004")
        # Exercise actual JSON file representation, not only the in-memory core.
        decoded = json.loads(core.canonical_json_bytes(record))
        records.append(decoded)
    merged = sharding.merge_replicate_shards([adapter.load_shard_record(record) for record in records[::-1]])
    observed = adapter.package_from_merged(merged, contract, records[0]["header"])
    assert core.canonical_json_bytes(observed) == core.canonical_json_bytes(original)
    assert all(record["scientific_payloads_exported"] is False for record in records)


def test_different_common_truth_is_rejected_after_real_artifact_verification(tmp_path):
    _truth, _mask, _reference, artifacts, contract = synthetic_context(core.DETERMINISTIC_DECODER)
    old = artifacts[1]
    metadata = old["metadata"]
    changed = np.array(old["true_original"], copy=True)
    changed[0, 0] += 1
    artifacts[1] = core.make_validation_prediction_artifact(
        true_original=changed, prediction_original=old["prediction_original"],
        observation_mask=old["observation_mask"], training_reference_mean_original=old["training_reference_mean_original"],
        **{name: metadata[name] for name in ("scale_id", "placement_id", "decoder_id", "model_seed", "k", "prefix_sha256", *adapter.SHARED_EXPECTATIONS)})
    sources, contract = file_fixture(tmp_path, artifacts, contract)
    with pytest.raises(adapter.UserValidationError, match="common truth"):
        list(adapter.verified_coordinate_stream(sources, contract))


@pytest.mark.parametrize("task,node,environment", [
    ("t9", "node007", {"SCHEDULEURM_TASK_ID": "t9", "SCHEDULEURM_LAUNCH_TOKEN": "fixture"}),
    ("t9", "node004", {"SCHEDULEURM_TASK_ID": "t8", "SCHEDULEURM_LAUNCH_TOKEN": "fixture"}),
    ("t9", "node004", {"SCHEDULEURM_TASK_ID": "t9"}),
])
def test_context_rejects_wrong_real_task_or_node(task, node, environment):
    with pytest.raises(adapter.UserValidationError):
        adapter.assert_scheduleurm_context(task, hostname=node, uid=1004, gid=1008, environment=environment)


def test_context_and_candidate_plan_are_fixed_validation_only():
    assert adapter.assert_scheduleurm_context("t9", hostname="node006", uid=1004, gid=1008,
        environment={"SCHEDULEURM_TASK_ID": "t9", "SCHEDULEURM_LAUNCH_TOKEN": "fixture"}) == "node006"
    order, plan = adapter.load_work_order(ORDER, repository_root=REPOSITORY)
    prepared = adapter.preparation_plan(order, plan)
    assert len(prepared["candidate_shards"]) == 60
    assert sum(stop - start for start, stop in adapter.balanced_ranges(639, 12)) == 639
    assert prepared["actual_execution_authorized"] is False
    assert prepared["future_confirmation_authorized"] is False
    assert prepared["submission_implemented"] is False


def test_unauthorized_file_run_stops_before_context_or_input(monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("context or scientific inputs were reached")
    monkeypatch.setattr(adapter, "assert_scheduleurm_context", forbidden)
    monkeypatch.setattr(adapter, "_load_inputs", forbidden)
    with pytest.raises(adapter.UserValidationError, match="not released"):
        adapter.run_from_arguments(Namespace(ordinary_user_work_order=ORDER, run=True), repository_root=REPOSITORY)


def test_incomplete_original_completions_cannot_publish_final(tmp_path, monkeypatch):
    (tmp_path / "completion_records.json").write_bytes(core.canonical_json_bytes({"records": []}))
    def forbidden(*_args, **_kwargs):
        raise AssertionError("scientific inputs were reached before complete task exits")
    monkeypatch.setattr(adapter, "_load_inputs", forbidden)
    with pytest.raises(adapter.UserValidationError, match="incomplete"):
        adapter.execute_merge(dict(output_directory=str(tmp_path), candidate_shard_count=1), {},
                              task_id="t99", node="node004", repository_root=tmp_path)
    assert not (tmp_path / "final").exists()


def test_wrong_or_duplicate_scheduler_completion_is_rejected():
    coordinate = ("true_none", 0, 639)
    record = dict(decoder_id="true_none", start=0, stop=639, scheduler_task_id="t9",
                  node="node004", exit_code=0, scheduler_status="done", original_exit_identity_matches=True)
    assert adapter.validate_completion_records([record], [coordinate])[coordinate] == record
    with pytest.raises(adapter.UserValidationError):
        adapter.validate_completion_records([record, record], [coordinate])
    with pytest.raises(adapter.UserValidationError):
        adapter.validate_completion_records([{**record, "exit_code": 1}], [coordinate])


def test_same_sole_entry_prepares_without_session_and_submit_remains_held(monkeypatch, capsys):
    from scripts.revision import submit_stage2_pems_l1_validation_resample_hpc_20261001_via_gpu2 as entry
    def forbidden(*_args, **_kwargs):
        raise AssertionError("Session was opened")
    monkeypatch.setattr(entry, "Session", forbidden)
    assert entry.main(["--ordinary-user-work-order", str(ORDER)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["submission_implemented"] is False
    assert report["source_bundles_prepared_in_memory"] is True
    assert report["source_bundle_written_or_installed"] is False
    assert report["selector_dependency_reference"]["actual_approved_source_root"] is None
    assert report["selector_dependency_reference"]["approved_assets_copied_or_reinstalled"] is False
    assert entry.main(["--ordinary-user-work-order", str(ORDER), "--submit"]) == 2
    assert "no Session opened" in capsys.readouterr().out


def test_unique_merge_binds_actual_task_range_and_input_header(tmp_path):
    _truth, _mask, _reference, artifacts, contract = synthetic_context(core.DETERMINISTIC_DECODER)
    sources, contract = file_fixture(tmp_path, artifacts, contract)
    shard, header = adapter.compute_file_shard(sources, contract, start=0, stop=1)
    record = json.loads(core.canonical_json_bytes(adapter.shard_record(shard, header, contract, task_id="t9", node="node004")))
    receipt = dict(scheduler_task_id="t9", node="node004")
    assert adapter.validate_shard_binding(record, receipt, decoder=header["decoder_id"],
        start=0, stop=1, contract=contract, expected_header=header).start == 0
    with pytest.raises(adapter.UserValidationError, match="actual task coordinate"):
        adapter.validate_shard_binding(record, receipt, decoder=header["decoder_id"],
            start=1, stop=2, contract=contract, expected_header=header)
    with pytest.raises(adapter.UserValidationError, match="actual task coordinate"):
        adapter.validate_shard_binding(record, {**receipt, "scheduler_task_id": "t10"}, decoder=header["decoder_id"],
            start=0, stop=1, contract=contract, expected_header=header)


def test_selection_ordinary_task_uses_real_context_before_inputs(monkeypatch):
    from scripts.revision import stage2_pems_l1_minimum_deployment_file_worker_20261001 as selection
    class ReachedNewContext(Exception):
        pass
    def context(task_id):
        assert task_id == "t9"
        raise ReachedNewContext
    def old_context():
        raise AssertionError("the Slurm context was used")
    monkeypatch.setattr(adapter, "assert_scheduleurm_context", context)
    monkeypatch.setattr(selection, "assert_cpu_compute_context", old_context)
    with pytest.raises(ReachedNewContext):
        selection.execute(selector_snapshot=None, service_manifest=None, service_binding=None,
            scientific_requirements=None, prediction_directories=[], paired_directory=None,
            output_directory=None, scheduler_task_id="t9")
