from __future__ import annotations

import copy
import hashlib
import io
import json
import os
import stat
import zipfile
from pathlib import Path

import numpy as np
import pytest

from scripts.revision import stage2_validation_curve_resample_bundle as producer
from scripts.revision import stage2_validation_curve_resample_bundle_file_driver as driver


def digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


VERIFIER_SOURCE = b"""import hashlib
import json


def _canonical(value):
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def verify_artifact(metadata, payloads, expected_receipt, *, verifier_identity_sha256):
    if set(payloads) != {
        "observation_mask",
        "prediction_original",
        "training_reference_mean_original",
        "true_original",
    }:
        raise ValueError("payload schema differs")
    if any(value.flags.writeable for value in payloads.values()):
        raise ValueError("payload is writable")
    external = hashlib.sha256(
        _canonical(
            {
                "artifact_identity_sha256": metadata["artifact_identity_sha256"],
                "domain": "file_driver_fixture_external_receipt_v1",
            }
        )
    ).hexdigest()
    if expected_receipt["external_receipt_sha256"] != external:
        raise ValueError("external receipt differs")
    return {
        "artifact_identity_sha256": metadata["artifact_identity_sha256"],
        "external_receipt_sha256": external,
        "schema": "stage2_validation_artifact_verifier_receipt_v1",
        "verifier_identity_sha256": verifier_identity_sha256,
    }
"""


def canonical_write(path: Path, value: dict[str, object]) -> str:
    raw = driver.canonical_json_bytes(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_time_plan(*, replicate_count: int = 59) -> dict[str, object]:
    axis = producer.make_validation_time_axis_structure(list(range(6)), nominal_step=1)
    starts = list(range(5))
    block: dict[str, object] = {
        "definition_source_partition": "training",
        "n_nodes": 4,
        "resampling_unit": "continuous_time_blocks",
        "schema": producer.BLOCK_DEFINITION_SCHEMA,
        "scheme": "paired_moving_time_block_bootstrap",
        "spatial_base_draw_count": None,
        "spatial_cluster_expansion_order": None,
        "spatial_cluster_labels": None,
        "spatial_repeated_node_weighting": None,
        "time_block_construction": producer.TIME_BLOCK_CONSTRUCTION,
        "time_block_length": 2,
        "training_partition_identity_sha256": digest("training-partition"),
        "validation_time_axis_sha256": axis["identity_sha256"],
        "validation_time_axis_structure": axis,
        "validation_observation_count": 6,
        "valid_time_block_starts": starts,
        "valid_time_block_starts_sha256": producer.index_sha256(
            starts,
            domain="stage2_validation_valid_time_block_starts_v1",
        ),
        "valid_time_block_starts_source": producer.VALID_TIME_STARTS_SOURCE,
    }
    return producer.seal_resample_plan(
        {
            "block_definition": block,
            "block_definition_sha256": producer.canonical_sha256(block),
            "generator": producer.GENERATOR,
            "paired_across_all_budgets": True,
            "paired_across_bundles": True,
            "partition": "validation",
            "replicate_count": replicate_count,
            "root_seed": 20260911,
            "schema": producer.RESAMPLE_PLAN_SCHEMA,
        }
    )


def external_receipt(artifact_identity: str) -> str:
    return producer.canonical_sha256(
        {
            "artifact_identity_sha256": artifact_identity,
            "domain": "file_driver_fixture_external_receipt_v1",
        }
    )


def write_npz(path: Path, artifact: dict[str, object]) -> str:
    np.savez(
        path,
        observation_mask=artifact["observation_mask"],
        prediction_original=artifact["prediction_original"],
        training_reference_mean_original=artifact["training_reference_mean_original"],
        true_original=artifact["true_original"],
    )
    return file_sha(path)


def make_case(
    root: Path,
    *,
    coordinate_batch_size: int = 2,
    output_name: str = "output/package.json",
) -> dict[str, object]:
    (root / "inputs").mkdir(parents=True)
    (root / "output").mkdir(parents=True)
    verifier_path = root / "inputs/verifier.py"
    verifier_path.write_bytes(VERIFIER_SOURCE)
    verifier_source_sha = file_sha(verifier_path)
    verifier_identity = driver.verifier_implementation_identity(verifier_source_sha)

    ranking = [0, 1, 2, 3]
    K_op = 2
    capacity = 3
    seeds = [3, 7]
    points = producer.formal_budget_grid(ranking, K_op=K_op, deployable_capacity=capacity)
    true = np.asarray(
        [
            [1.0, 2.0, 4.0, 8.0],
            [2.0, 3.0, 5.0, 9.0],
            [3.0, 5.0, 7.0, 10.0],
            [4.0, 7.0, 9.0, 12.0],
            [6.0, 8.0, 12.0, 14.0],
            [7.0, 10.0, 13.0, 16.0],
        ],
        dtype="<f8",
    )
    mask = np.ones_like(true, dtype=np.bool_)
    mask[1, 3] = False
    reference = np.asarray([2.5, 4.0, 6.0, 9.0], dtype="<f8")
    plan = make_time_plan()
    ranking_sha = producer.index_sha256(ranking, domain=producer.COMPLETE_RANKING_DOMAIN)
    identities = {
        "service_manifest_identity_sha256": digest("service-manifest"),
        "service_plan_identity_sha256": digest("service-plan"),
        "stage1_guidance_identity_sha256": digest("stage1-guidance"),
        "ranking_sha256": ranking_sha,
        "split_identity_sha256": digest("split"),
        "source_identity_sha256": digest("source"),
        "sealed_holdout_index_sha256": digest("sealed-holdout"),
        "validation_time_axis_sha256": plan["block_definition"]["validation_time_axis_sha256"],
    }
    artifacts: list[dict[str, object]] = []
    records: list[dict[str, object]] = []
    receipt_records: list[dict[str, object]] = []
    evaluation_by_budget: dict[int, list[str]] = {}
    for point in points:
        for seed in seeds:
            error = 0.16 * (4 - point["k"]) + 0.03 * (seed == 7)
            prediction = true + error * np.asarray([1.0, -1.0, 1.5, -0.5])[None, :]
            artifact = producer.make_validation_prediction_artifact(
                true_original=true,
                prediction_original=np.asarray(prediction, dtype="<f8"),
                observation_mask=mask,
                training_reference_mean_original=reference,
                scale_id="synthetic_scale",
                placement_id="stage1_guided_primary",
                decoder_id="graph_transformer",
                model_seed=seed,
                k=point["k"],
                prefix_sha256=point["prefix_sha256"],
                **identities,
            )
            metadata = artifact["metadata"]
            assert isinstance(metadata, dict)
            identity = metadata["artifact_identity_sha256"]
            assert isinstance(identity, str)
            stem = f"k{point['k']}_seed{seed}"
            metadata_rel = f"inputs/{stem}.json"
            payload_rel = f"inputs/{stem}.npz"
            metadata_sha = canonical_write(root / metadata_rel, metadata)
            payload_sha = write_npz(root / payload_rel, artifact)
            records.append(
                {
                    "artifact_identity_sha256": identity,
                    "k": point["k"],
                    "metadata_file_sha256": metadata_sha,
                    "metadata_path": metadata_rel,
                    "model_seed": seed,
                    "payload_file_sha256": payload_sha,
                    "payload_path": payload_rel,
                }
            )
            receipt_records.append(
                {
                    "artifact_identity_sha256": identity,
                    "external_receipt_sha256": external_receipt(identity),
                    "k": point["k"],
                    "model_seed": seed,
                }
            )
            evaluation_by_budget.setdefault(point["k"], []).append(identity)
            artifacts.append(artifact)
    receipt_manifest = producer.seal_artifact_receipt_manifest(
        receipt_records,
        verifier_identity_sha256=verifier_identity,
    )
    receipt_file_sha = canonical_write(root / "inputs/receipts.json", receipt_manifest)
    plan_file_sha = canonical_write(root / "inputs/resample_plan.json", plan)
    producer_arguments: dict[str, object] = {
        "K_op": K_op,
        "decoder_stochasticity": producer.STOCHASTIC_DECODER,
        "deployable_capacity": capacity,
        "expected_evaluation_identity_collection_sha256": (
            producer.evaluation_identity_collection_sha256(
                [
                    {
                        "k": k,
                        "ordered_evaluation_identity_sha256s": values,
                    }
                    for k, values in sorted(evaluation_by_budget.items())
                ]
            )
        ),
        "expected_ranking_sha256": ranking_sha,
        "expected_sealed_holdout_index_sha256": identities["sealed_holdout_index_sha256"],
        "expected_service_manifest_identity_sha256": identities["service_manifest_identity_sha256"],
        "expected_service_plan_identity_sha256": identities["service_plan_identity_sha256"],
        "expected_source_identity_sha256": identities["source_identity_sha256"],
        "expected_split_identity_sha256": identities["split_identity_sha256"],
        "expected_stage1_guidance_identity_sha256": identities["stage1_guidance_identity_sha256"],
        "model_seeds": seeds,
        "ranking": ranking,
        "requirements": [{"direction": "at_least", "metric": "r2_pooled", "threshold": 0.0}],
    }
    verifier = driver._load_verifier(
        VERIFIER_SOURCE,
        expected_identity_sha256=verifier_identity,
    )
    expected_artifact_identities = {
        (record["k"], record["model_seed"]): record["artifact_identity_sha256"]
        for record in records
    }
    expected_package = producer.build_validation_curve_resample_package(
        artifacts,
        **producer_arguments,
        artifact_receipt_manifest=receipt_manifest,
        artifact_verifier=verifier,
        expected_artifact_identities=expected_artifact_identities,
        expected_artifact_receipt_manifest_sha256=receipt_manifest["manifest_identity_sha256"],
        expected_artifact_verifier_identity_sha256=verifier_identity,
        expected_block_definition_sha256=plan["block_definition_sha256"],
        expected_cross_bundle_scope_sha256=plan["cross_bundle_scope_sha256"],
        expected_resample_plan_sha256=plan["resample_plan_sha256"],
        expected_validation_time_axis_sha256=identities["validation_time_axis_sha256"],
        resample_plan=plan,
    )
    expected_package_raw = producer.canonical_json_bytes(expected_package)
    body: dict[str, object] = {
        "artifact_receipt_manifest": {
            "file_sha256": receipt_file_sha,
            "manifest_identity_sha256": receipt_manifest["manifest_identity_sha256"],
            "path": "inputs/receipts.json",
        },
        "artifact_verifier": {
            "abi": driver.VERIFIER_ABI,
            "entrypoint": "verify_artifact",
            "implementation_identity_sha256": verifier_identity,
            "source_file_sha256": verifier_source_sha,
            "source_path": "inputs/verifier.py",
        },
        "artifacts": records,
        "batching": {
            "coordinate_load_batch_size": coordinate_batch_size,
            "identity_policy": driver.BATCH_IDENTITY_POLICY,
            "replicate_batch_size": plan["replicate_count"],
        },
        "expected_package": {
            "bundle_identity_sha256": expected_package["bundle"]["bundle_identity_sha256"],
            "construction_evidence_identity_sha256": expected_package["construction_evidence"][
                "evidence_identity_sha256"
            ],
            "package_file_bytes": len(expected_package_raw),
            "package_file_sha256": hashlib.sha256(expected_package_raw).hexdigest(),
        },
        "memory_contract": {
            "estimator": driver.MEMORY_ESTIMATOR,
            "maximum_estimated_working_set_bytes": driver.MAX_ESTIMATED_WORKING_SET_BYTES,
        },
        "network_access": False,
        "partition": "validation",
        "producer_arguments": producer_arguments,
        "publication": {
            "canonical_package_is_last_publish": True,
            "format": driver.PUBLICATION_FORMAT,
            "no_overwrite": True,
            "package_path": output_name,
        },
        "reviewed_dependencies": driver._reviewed_dependency_contract(),
        "resample_plan": {
            "block_definition_sha256": plan["block_definition_sha256"],
            "cross_bundle_scope_sha256": plan["cross_bundle_scope_sha256"],
            "file_sha256": plan_file_sha,
            "path": "inputs/resample_plan.json",
            "resample_plan_sha256": plan["resample_plan_sha256"],
            "validation_time_axis_sha256": identities["validation_time_axis_sha256"],
        },
        "schema": driver.FILE_CONTRACT_SCHEMA,
        "scientific_operation": ("construct_resample_package_from_existing_validation_predictions"),
    }
    contract = driver.seal_file_contract(body)
    contract_file_sha = canonical_write(root / "contract.json", contract)
    return {
        "artifacts": artifacts,
        "contract": contract,
        "contract_file_sha256": contract_file_sha,
        "contract_identity_sha256": contract["contract_identity_sha256"],
        "root": root,
    }


def execute(case: dict[str, object]) -> dict[str, object]:
    contract = case["contract"]
    assert isinstance(contract, dict)
    return driver._execute_pinned_file_contract_review_core(
        case["root"],
        "contract.json",
        expected_contract_file_sha256=case["contract_file_sha256"],
        expected_contract_identity_sha256=case["contract_identity_sha256"],
        expected_publication_relative_path=contract["publication"]["package_path"],
        _allow_unanchored_windows_review=os.name == "nt",
    )


def rewrite_contract(case: dict[str, object], contract: dict[str, object]) -> None:
    body = copy.deepcopy(contract)
    body.pop("contract_identity_sha256", None)
    sealed = driver.seal_file_contract(body)
    root = case["root"]
    assert isinstance(root, Path)
    case["contract"] = sealed
    case["contract_identity_sha256"] = sealed["contract_identity_sha256"]
    case["contract_file_sha256"] = canonical_write(root / "contract.json", sealed)


def test_happy_path_builds_verifies_and_publishes_one_canonical_package(tmp_path: Path) -> None:
    case = make_case(tmp_path)
    result = execute(case)
    package_path = tmp_path / "output/package.json"
    package = driver.load_canonical_json_bytes(package_path.read_bytes(), label="published package")

    assert result["schema"] == driver.FILE_DRIVER_RESULT_SCHEMA
    assert result["package_file_sha256"] == file_sha(package_path)
    assert package["schema"] == producer.PACKAGE_SCHEMA
    assert result["bundle_identity_sha256"] == package["bundle"]["bundle_identity_sha256"]
    assert (
        result["construction_evidence_identity_sha256"]
        == package["construction_evidence"]["evidence_identity_sha256"]
    )
    assert list((tmp_path / "output").iterdir()) == [package_path]
    assert result["network_access"] is False
    assert result["publication"]["status"] == "COMMITTED"
    assert result["publication"]["cleanup_pending"] is False


def test_outer_contract_identity_is_independent_and_not_self_bootstrapped(tmp_path: Path) -> None:
    case = make_case(tmp_path)
    with pytest.raises(driver.FileDriverError, match="independent expectation"):
        driver._execute_pinned_file_contract_review_core(
            tmp_path,
            "contract.json",
            expected_contract_file_sha256=case["contract_file_sha256"],
            expected_contract_identity_sha256=digest("attacker-selected-contract"),
            expected_publication_relative_path="output/package.json",
            _allow_unanchored_windows_review=os.name == "nt",
        )


def test_artifact_identity_cannot_be_refreshed_from_loaded_metadata(tmp_path: Path) -> None:
    case = make_case(tmp_path)
    metadata_path = tmp_path / "inputs/k1_seed3.json"
    metadata = driver.load_canonical_json_bytes(metadata_path.read_bytes(), label="metadata")
    metadata["artifact_identity_sha256"] = digest("substituted-artifact")
    metadata_sha = canonical_write(metadata_path, metadata)
    contract = copy.deepcopy(case["contract"])
    contract["artifacts"][0]["metadata_file_sha256"] = metadata_sha
    rewrite_contract(case, contract)
    with pytest.raises(driver.FileDriverError, match="independent coordinate/identity"):
        execute(case)


def test_output_package_identity_is_precommitted_not_read_back_from_result(tmp_path: Path) -> None:
    case = make_case(tmp_path)
    contract = copy.deepcopy(case["contract"])
    contract["expected_package"]["bundle_identity_sha256"] = digest("forged-output")
    rewrite_contract(case, contract)
    with pytest.raises(driver.FileDriverError, match="precommitted identities"):
        execute(case)
    assert not (tmp_path / "output/package.json").exists()


def test_verifier_source_and_identity_are_jointly_bound(tmp_path: Path) -> None:
    case = make_case(tmp_path)
    verifier_path = tmp_path / "inputs/verifier.py"
    verifier_path.write_bytes(VERIFIER_SOURCE + b"\n# changed\n")
    changed_sha = file_sha(verifier_path)
    contract = copy.deepcopy(case["contract"])
    contract["artifact_verifier"]["source_file_sha256"] = changed_sha
    rewrite_contract(case, contract)
    with pytest.raises(driver.FileDriverError, match="not bound to source"):
        execute(case)


def test_external_receipt_manifest_is_a_separate_pinned_file(tmp_path: Path) -> None:
    case = make_case(tmp_path)
    receipt_path = tmp_path / "inputs/receipts.json"
    receipt = driver.load_canonical_json_bytes(receipt_path.read_bytes(), label="receipt")
    receipt["ordered_receipts"][0]["external_receipt_sha256"] = digest("forged-receipt")
    receipt_file_sha = canonical_write(receipt_path, receipt)
    contract = copy.deepcopy(case["contract"])
    contract["artifact_receipt_manifest"]["file_sha256"] = receipt_file_sha
    rewrite_contract(case, contract)
    with pytest.raises(driver.FileDriverError, match="manifest identity"):
        execute(case)


def test_existing_package_is_never_overwritten(tmp_path: Path) -> None:
    case = make_case(tmp_path)
    execute(case)
    before = (tmp_path / "output/package.json").read_bytes()
    with pytest.raises(FileExistsError, match="overwrite"):
        execute(case)
    assert (tmp_path / "output/package.json").read_bytes() == before


def test_failed_final_hard_link_leaves_no_canonical_or_staging_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = make_case(tmp_path)

    def fail_link(*_args: object, **_kwargs: object) -> None:
        raise OSError("injected hard-link failure")

    monkeypatch.setattr(driver.os, "link", fail_link)
    with pytest.raises(driver.PublicationStateError, match="state is unknown") as caught:
        execute(case)
    assert caught.value.publication_status == "UNKNOWN_COMMIT"
    assert caught.value.cleanup_pending is False
    assert not (tmp_path / "output/package.json").exists()
    assert list((tmp_path / "output").iterdir()) == []


def test_link_exception_after_install_is_reported_as_committed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = make_case(tmp_path)
    original = driver._link_child_no_replace

    def install_then_interrupt(*args: object, **kwargs: object) -> None:
        original(*args, **kwargs)
        raise KeyboardInterrupt("injected after successful link")

    monkeypatch.setattr(driver, "_link_child_no_replace", install_then_interrupt)
    result = execute(case)
    package_path = tmp_path / "output/package.json"
    assert package_path.exists()
    assert result["publication"] == {
        "canonical_path_verified": True,
        "cleanup_pending": False,
        "directory_anchor_mode": "review_only_unanchored_windows"
        if os.name == "nt"
        else "posix_full_chain_dirfds",
        "link_exception_observed": True,
        "status": "COMMITTED",
        "threat_model": driver.PUBLICATION_THREAT_MODEL,
    }


def test_postcommit_cleanup_failure_is_not_reported_as_retryable_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = make_case(tmp_path)
    original_link = driver._link_child_no_replace
    committed = False

    def observe_link(*args: object, **kwargs: object) -> None:
        nonlocal committed
        original_link(*args, **kwargs)
        committed = True

    original_unlink = driver._child_unlink

    def fail_cleanup(*args: object, **kwargs: object) -> None:
        if committed:
            raise OSError("injected postcommit cleanup failure")
        original_unlink(*args, **kwargs)

    monkeypatch.setattr(driver, "_link_child_no_replace", observe_link)
    monkeypatch.setattr(driver, "_child_unlink", fail_cleanup)
    result = execute(case)
    package_path = tmp_path / "output/package.json"
    assert result["package_file_sha256"] == file_sha(package_path)
    assert package_path.exists()
    assert result["publication"]["status"] == "COMMITTED"
    assert result["publication"]["cleanup_pending"] is True


def test_publication_parent_rejection_occurs_before_staging(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = make_case(tmp_path)

    def reject_parent(
        _chain: object, *, allow_unanchored_windows_review: bool
    ) -> tuple[tuple[int, ...], tuple[os.stat_result, ...]]:
        assert isinstance(allow_unanchored_windows_review, bool)
        raise driver.FileDriverError("publication chain must be owner-only writable")

    monkeypatch.setattr(driver, "_publication_directory_descriptors", reject_parent)
    with pytest.raises(driver.FileDriverError, match="owner-only writable"):
        execute(case)
    assert list((tmp_path / "output").iterdir()) == []


def test_post_link_canonical_replacement_is_unknown_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = make_case(tmp_path)
    original = driver._link_child_no_replace

    def install_then_replace(
        parent: Path,
        parent_descriptor: int | None,
        source_name: str,
        destination_name: str,
    ) -> None:
        original(parent, parent_descriptor, source_name, destination_name)
        driver._child_unlink(parent, parent_descriptor, destination_name)
        replacement = driver._open_child_exclusive(
            parent,
            parent_descriptor,
            destination_name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0),
        )
        try:
            os.write(replacement, b"replacement")
        finally:
            os.close(replacement)

    monkeypatch.setattr(driver, "_link_child_no_replace", install_then_replace)
    with pytest.raises(driver.PublicationStateError, match="commit state is unknown") as caught:
        execute(case)
    assert caught.value.publication_status == "UNKNOWN_COMMIT"
    assert caught.value.cleanup_pending is False
    assert (tmp_path / "output/package.json").read_bytes() == b"replacement"
    assert not any(path.name.endswith(".staging") for path in (tmp_path / "output").iterdir())


def test_post_link_directory_sync_ambiguity_is_unknown_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = make_case(tmp_path)

    def fail_directory_sync(_anchor: object) -> None:
        raise OSError("injected post-link directory sync ambiguity")

    monkeypatch.setattr(driver, "_fsync_publication_directories", fail_directory_sync)
    with pytest.raises(driver.PublicationStateError, match="commit state is unknown") as caught:
        execute(case)
    assert caught.value.publication_status == "UNKNOWN_COMMIT"
    assert (tmp_path / "output/package.json").exists()
    assert not any(path.name.endswith(".staging") for path in (tmp_path / "output").iterdir())


@pytest.mark.skipif(os.name == "nt", reason="POSIX directory-descriptor replacement check")
def test_post_link_publication_ancestor_swap_is_unknown_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = make_case(tmp_path)
    original = driver._link_child_no_replace

    def install_then_swap(*args: object, **kwargs: object) -> None:
        original(*args, **kwargs)
        output = tmp_path / "output"
        output.rename(tmp_path / "detached-output")
        output.mkdir(mode=0o700)

    monkeypatch.setattr(driver, "_link_child_no_replace", install_then_swap)
    with pytest.raises(driver.PublicationStateError, match="commit state is unknown") as caught:
        execute(case)
    assert caught.value.publication_status == "UNKNOWN_COMMIT"
    assert not (tmp_path / "output/package.json").exists()
    assert (tmp_path / "detached-output/package.json").exists()
    assert not any(
        path.name.endswith(".staging") for path in (tmp_path / "detached-output").iterdir()
    )


@pytest.mark.skipif(os.name == "nt", reason="POSIX owner/mode publication boundary")
def test_group_writable_publication_ancestor_is_rejected_before_staging(tmp_path: Path) -> None:
    case = make_case(tmp_path)
    original_mode = stat.S_IMODE(tmp_path.stat().st_mode)
    tmp_path.chmod(original_mode | stat.S_IWGRP)
    try:
        with pytest.raises(driver.FileDriverError, match="group/world writable"):
            execute(case)
    finally:
        tmp_path.chmod(original_mode)
    assert list((tmp_path / "output").iterdir()) == []


def test_publication_is_preflighted_before_contract_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = make_case(tmp_path)
    stable_reads = 0

    def reject_publication(*_args: object, **_kwargs: object) -> None:
        raise driver.FileDriverError("injected early publication rejection")

    original_stable_read = driver._stable_read

    def observe_read(*args: object, **kwargs: object) -> bytes:
        nonlocal stable_reads
        stable_reads += 1
        return original_stable_read(*args, **kwargs)

    monkeypatch.setattr(driver, "_prepare_publication", reject_publication)
    monkeypatch.setattr(driver, "_stable_read", observe_read)
    with pytest.raises(driver.FileDriverError, match="early publication rejection"):
        execute(case)
    assert stable_reads == 0
    assert list((tmp_path / "output").iterdir()) == []


@pytest.mark.skipif(os.name != "nt", reason="Windows-specific fail-closed boundary")
def test_windows_publication_requires_explicit_review_only_backend(tmp_path: Path) -> None:
    case = make_case(tmp_path)
    with pytest.raises(driver.FileDriverError, match="requires descriptor-relative POSIX"):
        driver._execute_pinned_file_contract_review_core(
            tmp_path,
            "contract.json",
            expected_contract_file_sha256=case["contract_file_sha256"],
            expected_contract_identity_sha256=case["contract_identity_sha256"],
            expected_publication_relative_path="output/package.json",
        )
    assert list((tmp_path / "output").iterdir()) == []


def test_precommit_cleanup_failure_has_explicit_noncommitted_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = make_case(tmp_path)

    def fail_write(_descriptor: int, _payload: bytes) -> None:
        raise OSError("injected staging write failure")

    def fail_unlink(*_args: object, **_kwargs: object) -> None:
        raise OSError("injected staging cleanup failure")

    monkeypatch.setattr(driver, "_write_all", fail_write)
    monkeypatch.setattr(driver, "_child_unlink", fail_unlink)
    with pytest.raises(driver.PublicationStateError, match="cleanup is incomplete") as caught:
        execute(case)
    assert caught.value.publication_status == "PRECOMMIT_CLEANUP_FAILED"
    assert caught.value.cleanup_pending is True
    assert not (tmp_path / "output/package.json").exists()
    assert any(path.name.endswith(".staging") for path in (tmp_path / "output").iterdir())


def test_publication_anchor_detects_parent_change_during_construction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = make_case(tmp_path)
    original = driver._load_artifact
    touched = False

    def touch_parent(*args: object, **kwargs: object) -> dict[str, object]:
        nonlocal touched
        if not touched:
            (tmp_path / "output/concurrent-entry").write_bytes(b"changed")
            touched = True
        return original(*args, **kwargs)

    monkeypatch.setattr(driver, "_load_artifact", touch_parent)
    with pytest.raises(driver.FileDriverError, match="directory path changed"):
        execute(case)
    assert not (tmp_path / "output/package.json").exists()


def test_coordinate_ingest_batching_preserves_package_identity(tmp_path: Path) -> None:
    first = make_case(tmp_path / "one", coordinate_batch_size=1)
    second = make_case(tmp_path / "two", coordinate_batch_size=5)
    first_result = execute(first)
    second_result = execute(second)
    assert first_result["bundle_identity_sha256"] == second_result["bundle_identity_sha256"]
    assert (
        first_result["construction_evidence_identity_sha256"]
        == second_result["construction_evidence_identity_sha256"]
    )


def test_artifact_load_consumes_captured_bytes_without_reopening_payload_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = make_case(tmp_path)
    original = driver._load_artifact
    mutated = False

    def mutate_after_snapshot(record: dict[str, object], *, snapshot: object) -> dict[str, object]:
        nonlocal mutated
        if not mutated:
            (tmp_path / record["payload_path"]).write_bytes(b"not-the-captured-npz")
            mutated = True
        return original(record, snapshot=snapshot)

    monkeypatch.setattr(driver, "_load_artifact", mutate_after_snapshot)
    result = execute(case)
    assert mutated is True
    assert result["publication"]["status"] == "COMMITTED"


def test_replicate_batching_is_rejected_until_monolithic_identity_is_preserved(
    tmp_path: Path,
) -> None:
    case = make_case(tmp_path)
    contract = copy.deepcopy(case["contract"])
    contract["batching"]["replicate_batch_size"] = 20
    rewrite_contract(case, contract)
    with pytest.raises(driver.FileDriverError, match="replicate batching is disabled"):
        execute(case)
    assert not (tmp_path / "output/package.json").exists()


def test_fixed_memory_budget_rejects_large_estimate_before_builder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = make_case(tmp_path)
    artifact_loads = 0
    original_load = driver._load_artifact

    def observe_load(*args: object, **kwargs: object) -> dict[str, object]:
        nonlocal artifact_loads
        artifact_loads += 1
        return original_load(*args, **kwargs)

    monkeypatch.setattr(driver, "_load_artifact", observe_load)
    contract = copy.deepcopy(case["contract"])
    contract["memory_contract"]["maximum_estimated_working_set_bytes"] = 1024
    rewrite_contract(case, contract)
    monkeypatch.setattr(driver, "MAX_ESTIMATED_WORKING_SET_BYTES", 1024)
    with pytest.raises(driver.FileDriverError, match="memory budget"):
        execute(case)
    assert artifact_loads == 0


def test_snapshot_capture_bound_rejects_before_payload_snapshot_allocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = make_case(tmp_path)
    captures = 0

    def excessive_peak(_sizes: object, *, retained_small_input_bytes: int) -> int:
        assert retained_small_input_bytes > 0
        return driver.MAX_ESTIMATED_WORKING_SET_BYTES + 1

    original_capture = driver._capture_artifact_snapshot

    def observe_capture(*args: object, **kwargs: object) -> object:
        nonlocal captures
        captures += 1
        return original_capture(*args, **kwargs)

    monkeypatch.setattr(driver, "_snapshot_capture_peak_bytes", excessive_peak)
    monkeypatch.setattr(driver, "_capture_artifact_snapshot", observe_capture)
    with pytest.raises(driver.FileDriverError, match="snapshots exceed"):
        execute(case)
    assert captures == 0


def npy_bytes(value: np.ndarray, *, allow_pickle: bool = True) -> bytes:
    stream = io.BytesIO()
    np.save(stream, value, allow_pickle=allow_pickle)
    return stream.getvalue()


def exact_npz_bytes(overrides: dict[str, np.ndarray] | None = None) -> bytes:
    arrays: dict[str, np.ndarray] = {
        "observation_mask": np.ones((2, 2), dtype=np.bool_),
        "prediction_original": np.ones((2, 2), dtype="<f8"),
        "training_reference_mean_original": np.ones(2, dtype="<f8"),
        "true_original": np.ones((2, 2), dtype="<f8"),
    }
    arrays.update({} if overrides is None else overrides)
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, value in arrays.items():
            archive.writestr(f"{name}.npy", npy_bytes(value))
    return stream.getvalue()


def test_npz_rejects_extra_member_and_path_escape() -> None:
    for extra_name in ("extra.npy", "../true_original.npy"):
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, "w") as archive:
            for name in driver.EXPECTED_ARRAY_KEYS:
                archive.writestr(f"{name}.npy", npy_bytes(np.ones((1,), dtype="<f8")))
            archive.writestr(extra_name, npy_bytes(np.ones((1,), dtype="<f8")))
        with pytest.raises(driver.FileDriverError):
            driver.load_prediction_npz_bytes(raw.getvalue())


def test_npz_rejects_duplicate_members() -> None:
    raw = io.BytesIO()
    with pytest.warns(UserWarning, match="Duplicate name"):
        with zipfile.ZipFile(raw, "w") as archive:
            for name in driver.EXPECTED_ARRAY_KEYS:
                dtype = np.bool_ if name == "observation_mask" else "<f8"
                shape = (2,) if name == "training_reference_mean_original" else (2, 2)
                archive.writestr(f"{name}.npy", npy_bytes(np.ones(shape, dtype=dtype)))
            archive.writestr("true_original.npy", npy_bytes(np.ones((2, 2), dtype="<f8")))
    with pytest.raises(driver.FileDriverError, match="duplicate"):
        driver.load_prediction_npz_bytes(raw.getvalue())


def test_npz_member_count_is_bounded_before_zipfile_catalog_allocation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", compression=zipfile.ZIP_STORED) as archive:
        for name in driver.EXPECTED_ARRAY_KEYS:
            dtype = np.bool_ if name == "observation_mask" else "<f8"
            shape = (2,) if name == "training_reference_mean_original" else (2, 2)
            archive.writestr(f"{name}.npy", npy_bytes(np.ones(shape, dtype=dtype)))
        archive.writestr("extra.npy", npy_bytes(np.ones((1,), dtype="<f8")))

    def fail_zipfile(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("ZipFile must not be constructed for an excessive member count")

    monkeypatch.setattr(driver.zipfile, "ZipFile", fail_zipfile)
    with pytest.raises(driver.FileDriverError, match="duplicate, extra, or missing"):
        driver.load_prediction_npz_bytes(raw.getvalue())


def test_npy_header_limit_is_checked_before_numpy_array_load(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", compression=zipfile.ZIP_STORED) as archive:
        for name in driver.EXPECTED_ARRAY_KEYS:
            dtype = np.bool_ if name == "observation_mask" else "<f8"
            shape = (2,) if name == "training_reference_mean_original" else (2, 2)
            payload = npy_bytes(np.ones(shape, dtype=dtype))
            if name == "prediction_original":
                payload = (
                    b"\x93NUMPY"
                    + bytes((2, 0))
                    + (driver.MAX_NPY_HEADER_BYTES + 1).to_bytes(4, "little")
                )
            archive.writestr(f"{name}.npy", payload)

    def fail_numpy_load(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("NumPy array load must not occur before header preflight")

    monkeypatch.setattr(driver.np, "load", fail_numpy_load)
    with pytest.raises(driver.FileDriverError, match="header exceeds"):
        driver.load_prediction_npz_bytes(raw.getvalue())


def test_npz_rejects_archive_symlink_member() -> None:
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as archive:
        for name in driver.EXPECTED_ARRAY_KEYS:
            dtype = np.bool_ if name == "observation_mask" else "<f8"
            shape = (2,) if name == "training_reference_mean_original" else (2, 2)
            payload = npy_bytes(np.ones(shape, dtype=dtype))
            if name == "prediction_original":
                info = zipfile.ZipInfo(f"{name}.npy")
                info.create_system = 3
                info.external_attr = (0o120777 << 16) | 0x20
                archive.writestr(info, payload)
            else:
                archive.writestr(f"{name}.npy", payload)
    with pytest.raises(driver.FileDriverError, match="non-regular"):
        driver.load_prediction_npz_bytes(raw.getvalue())


def test_npz_rejects_object_pickle_and_noncanonical_numeric_dtype() -> None:
    with pytest.raises(driver.FileDriverError, match="object or structured"):
        driver.load_prediction_npz_bytes(
            exact_npz_bytes({"prediction_original": np.asarray([[object()]], dtype=object)})
        )
    with pytest.raises(driver.FileDriverError, match="non-canonical dtype"):
        driver.load_prediction_npz_bytes(
            exact_npz_bytes({"prediction_original": np.ones((2, 2), dtype="<f4")})
        )


def test_npz_rejects_trailing_npy_bytes_and_shape_mismatch() -> None:
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as archive:
        for name in driver.EXPECTED_ARRAY_KEYS:
            dtype = np.bool_ if name == "observation_mask" else "<f8"
            shape = (2,) if name == "training_reference_mean_original" else (2, 2)
            payload = npy_bytes(np.ones(shape, dtype=dtype))
            if name == "prediction_original":
                payload += b"trailing"
            archive.writestr(f"{name}.npy", payload)
    with pytest.raises(driver.FileDriverError, match="size differs"):
        driver.load_prediction_npz_bytes(raw.getvalue())

    with pytest.raises(driver.FileDriverError, match="dimensions differ"):
        driver.load_prediction_npz_bytes(
            exact_npz_bytes({"prediction_original": np.ones((3, 2), dtype="<f8")})
        )


def test_stable_reader_rejects_descriptor_toctou(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "value.json"
    path.write_bytes(b"{}")
    expected = file_sha(path)
    original = driver.os.fstat
    calls = 0

    def changing_fstat(descriptor: int) -> os.stat_result:
        nonlocal calls
        calls += 1
        observed = original(descriptor)
        if calls == 2:
            values = list(observed)
            values[6] += 1
            return os.stat_result(values)
        return observed

    monkeypatch.setattr(driver.os, "fstat", changing_fstat)
    with pytest.raises(driver.FileDriverError, match="changed during descriptor read"):
        driver._stable_read(
            tmp_path,
            "value.json",
            expected_sha256=expected,
            maximum_bytes=100,
            label="value",
        )


def test_stable_reader_rejects_path_stat_toctou(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "value.json"
    path.write_bytes(b"{}")
    expected = file_sha(path)
    original = driver.os.stat
    target_calls = 0

    def changing_stat(value: object, *args: object, **kwargs: object) -> os.stat_result:
        nonlocal target_calls
        observed = original(value, *args, **kwargs)
        if Path(value) == path:
            target_calls += 1
            if target_calls == 2:
                values = list(observed)
                values[1] += 1
                return os.stat_result(values)
        return observed

    monkeypatch.setattr(driver.os, "stat", changing_stat)
    with pytest.raises(driver.FileDriverError, match="pathname changed"):
        driver._stable_read(
            tmp_path,
            "value.json",
            expected_sha256=expected,
            maximum_bytes=100,
            label="value",
        )


def test_stable_reader_compares_ctime_only_within_each_stat_api(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "value.json"
    path.write_bytes(b"{}")
    expected = file_sha(path)
    original_stat = driver.os.stat
    original_fstat = driver.os.fstat

    def path_ctime(value: object, *args: object, **kwargs: object) -> os.stat_result:
        observed = original_stat(value, *args, **kwargs)
        if Path(value) == path:
            fields = list(observed)
            fields[9] += 10.0
            return os.stat_result(fields)
        return observed

    def descriptor_ctime(descriptor: int) -> os.stat_result:
        observed = original_fstat(descriptor)
        fields = list(observed)
        fields[9] += 20.0
        return os.stat_result(fields)

    monkeypatch.setattr(driver.os, "stat", path_ctime)
    monkeypatch.setattr(driver.os, "fstat", descriptor_ctime)
    assert (
        driver._stable_read(
            tmp_path,
            "value.json",
            expected_sha256=expected,
            maximum_bytes=100,
            label="value",
        )
        == b"{}"
    )


def test_stable_reader_rejects_symlink(tmp_path: Path) -> None:
    target = tmp_path / "target.json"
    link = tmp_path / "link.json"
    target.write_bytes(b"{}")
    try:
        link.symlink_to(target)
    except OSError as exc:
        pytest.skip(f"symlinks unavailable: {exc}")
    with pytest.raises(driver.FileDriverError, match="link or reparse"):
        driver._stable_read(
            tmp_path,
            "link.json",
            expected_sha256=file_sha(target),
            maximum_bytes=100,
            label="linked value",
        )


@pytest.mark.parametrize(
    "path",
    ["../escape.json", "/absolute.json", "C:/escape.json", "a\\b.json", "a/./b.json"],
)
def test_relative_paths_cannot_escape_or_alias_root(path: str) -> None:
    with pytest.raises(driver.FileDriverError):
        driver._relative_parts(path, label="attacked path")


@pytest.mark.parametrize(
    "raw",
    [b'{"a":1,"a":2}', b'{"a":NaN}', b'{ "a": 1 }', b'{"a":1}\n', b"{}{}"],
)
def test_canonical_json_loader_rejects_ambiguous_bytes(raw: bytes) -> None:
    with pytest.raises(driver.FileDriverError):
        driver.load_canonical_json_bytes(raw, label="attacked JSON")


def test_default_cli_is_zero_action_and_production_entry_is_disabled(
    capsys: pytest.CaptureFixture[str],
) -> None:
    driver.main([])
    observed = json.loads(capsys.readouterr().out)
    assert observed == driver.default_local_plan()
    assert observed["files_read"] is False
    assert observed["writes_performed"] is False
    assert observed["network_access"] is False
    assert observed["scientific_computation_started"] is False
    with pytest.raises(driver.FileDriverError, match="production execution is disabled"):
        driver.execute_production_file_contract()


def test_driver_has_no_network_process_training_or_remote_import() -> None:
    source = Path(driver.__file__).read_text(encoding="utf-8")
    code = compile(source, driver.__file__, "exec", dont_inherit=True)
    names = set(code.co_names)
    assert "socket" not in names
    assert "subprocess" not in names
    assert "requests" not in names
    assert "paramiko" not in names
    assert "torch" not in names
    assert "ssh" not in names
    assert "eigsh" not in names
