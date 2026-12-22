from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from scripts.revision import stage2_actionable_node_bandwidth as actionable
from scripts.revision import stage2_pems_l1_stage1_guided_service_publisher as publisher
from scripts.revision import stage2_retention_service_validation as service
from scripts.revision import stage2_stage1_guided_complete_ranking as ranking_core
from scripts.revision import stage2_validation_curve_resample_bundle as bundle_core


def digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def canonical_write(path: Path, value: dict[str, object]) -> bytes:
    raw = service.canonical_json_bytes(value)
    path.write_bytes(raw)
    return raw


def seal_manifest(body: dict[str, object]) -> dict[str, object]:
    return {**body, "manifest_payload_sha256": service.canonical_sha256(body)}


def fixed_timestamps(date_range: list[str]) -> np.ndarray:
    start = int(np.datetime64(date_range[0], "D").astype("datetime64[us]").astype(np.int64))
    stop = int(
        (np.datetime64(date_range[1], "D") + np.timedelta64(1, "D"))
        .astype("datetime64[us]")
        .astype(np.int64)
    )
    return np.arange(start, stop, 300_000_000, dtype=np.int64)


def array_record(
    path: Path,
    value: np.ndarray,
    *,
    directory: str,
) -> dict[str, object]:
    np.save(path, value, allow_pickle=False)
    raw = path.read_bytes()
    return {
        "path": f"{directory}/{path.name}",
        "bytes": len(raw),
        "file_sha256": hashlib.sha256(raw).hexdigest(),
        "semantic_sha256": bundle_core.array_sha256(
            value,
            domain=f"{publisher.RAW_BOUNDARY_CONTRACT}:{path.name}",
        ),
    }


def make_case(
    root: Path,
    *,
    legacy_training_partition_identity: bool = False,
) -> dict[str, Path]:
    training_directory = root / "training_graph_input"
    validation_directory = root / "validation_visible"
    guidance_directory = root / "guidance"
    training_directory.mkdir()
    validation_directory.mkdir()
    guidance_directory.mkdir()

    node_ids = np.asarray([101, 103, 107, 109, 113, 127, 131, 137], dtype=np.int64)
    policy = dict(publisher.EXPECTED_SPLIT_POLICY)
    train_timestamps = fixed_timestamps(policy["train_dates_inclusive"])
    validation_timestamps = fixed_timestamps(policy["validation_dates_inclusive"])
    split = {
        "policy": policy,
        "policy_sha256": service.canonical_sha256(policy),
        "train_timestamp_semantic_sha256": bundle_core.array_sha256(
            train_timestamps,
            domain="stage2_pems_l1_train_timestamps_us_v1",
        ),
        "validation_index_commitment": {
            "row_count": len(validation_timestamps),
            "start": policy["validation_dates_inclusive"][0],
            "end": policy["validation_dates_inclusive"][1],
        },
        "future_index_commitment": {
            "row_count": policy["future_rows"],
            "start": policy["future_dates_inclusive"][0],
            "end": policy["future_dates_inclusive"][1],
        },
    }
    training_records = {
        "detector_ids.npy": array_record(
            training_directory / "detector_ids.npy",
            node_ids,
            directory="training_graph_input",
        ),
        "train_timestamps_us.npy": array_record(
            training_directory / "train_timestamps_us.npy",
            train_timestamps,
            directory="training_graph_input",
        ),
    }
    validation_records = {
        "validation_timestamps_us.npy": array_record(
            validation_directory / "validation_timestamps_us.npy",
            validation_timestamps,
            directory="validation_visible",
        )
    }
    detector_contract = {
        "count": len(node_ids),
        "ordering": "ascending_numeric_detector_id",
        "detector_ids_semantic_sha256": bundle_core.array_sha256(
            node_ids,
            domain="stage2_pems_l1_training_selected_detector_ids_v1",
        ),
    }
    training_body: dict[str, object] = {
        "schema": publisher.TRAINING_MANIFEST_SCHEMA,
        "scale_id": publisher.SCALE_ID,
        "detector_contract": detector_contract,
        "split_commitment": split,
        "artifacts": training_records,
    }
    training_manifest = seal_manifest(training_body)
    training_raw = canonical_write(training_directory / "manifest.json", training_manifest)
    validation_body: dict[str, object] = {
        "schema": publisher.VALIDATION_MANIFEST_SCHEMA,
        "scale_id": publisher.SCALE_ID,
        "training_graph_input_manifest": {"file_sha256": hashlib.sha256(training_raw).hexdigest()},
        "training_artifacts": training_records,
        "validation_artifacts": validation_records,
        "detector_contract": detector_contract,
        "split_commitment": split,
    }
    canonical_write(validation_directory / "manifest.json", seal_manifest(validation_body))

    basis = np.zeros((len(node_ids), 2), dtype=np.float64)
    basis[0, 0] = 1.0
    basis[1, 1] = 1.0
    train_indices = np.arange(len(train_timestamps), dtype=np.int64)
    training_partition_identity = (
        actionable.array_sha256(train_indices)
        if legacy_training_partition_identity
        else service.index_sha256(train_indices, domain="training_indices_v2")
    )
    identities = ranking_core.TrainingBasisIdentities(
        scale_id=publisher.SCALE_ID,
        basis_content_sha256=ranking_core.basis_content_sha256(basis),
        training_partition_sha256=training_partition_identity,
        node_order_sha256=actionable.array_sha256(node_ids),
        graph_sha256=digest("training graph"),
        actionable_bandwidth_sha256=digest("actionable bandwidth"),
    )
    reserved = np.asarray([len(node_ids) - 1], dtype=np.int64)
    ranking = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=identities,
        reserved_nodes=reserved,
    )
    deployable_capacity = len(node_ids) - len(reserved)
    guidance_manifest: dict[str, object] = {
        "schema": publisher.GUIDANCE_SCHEMA,
        "scale_id": publisher.SCALE_ID,
        "graph_artifact": {
            "training_graph_input_manifest_sha256": hashlib.sha256(training_raw).hexdigest()
        },
        "actionable_bandwidth": {
            "K_op": basis.shape[1],
            "identity_sha256": identities.actionable_bandwidth_sha256,
        },
        "detector_placement": {
            "coordinate_system": "zero_based_row_index_into_node_ids",
            "deployable_capacity": deployable_capacity,
            "mandatory_detector_ids": [],
            "reserved_detector_ids": node_ids[reserved].tolist(),
            "ranking_manifest": ranking.manifest,
        },
    }
    np.savez_compressed(
        guidance_directory / "guidance.npz",
        node_ids=node_ids,
        low_frequency_basis=basis,
        complete_ranking=ranking.ranking,
        ranked_node_ids=node_ids[ranking.ranking],
        K_op=np.asarray(basis.shape[1], dtype=np.int64),
        deployable_capacity=np.asarray(deployable_capacity, dtype=np.int64),
    )
    canonical_write(guidance_directory / "manifest.json", guidance_manifest)
    return {
        "training_graph_input": training_directory,
        "validation_visible": validation_directory,
        "guidance_npz": guidance_directory / "guidance.npz",
        "guidance_manifest": guidance_directory / "manifest.json",
        "output_directory": root / "service",
    }


def test_default_cli_is_a_zero_io_plan(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("plan mode must not read or publish")

    monkeypatch.setattr(publisher, "load_service_inputs", forbidden)
    monkeypatch.setattr(publisher, "publish_service_package", forbidden)
    assert publisher.main([]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["mode"] == "plan"
    assert plan["scientific_execution"] is False
    assert plan["budget_design"] == service.FORMAL_BUDGET_DESIGN


def test_publishes_formal_service_manifest_and_decoder_binding_without_future_values(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = make_case(tmp_path)
    monkeypatch.setattr(publisher.socket, "gethostname", lambda: "node004")
    loaded_paths: list[str] = []
    real_load = publisher.np.load

    def recording_load(path: object, *args: object, **kwargs: object) -> object:
        loaded_paths.append(Path(path).name)
        return real_load(path, *args, **kwargs)

    monkeypatch.setattr(publisher.np, "load", recording_load)
    summary = publisher.publish_service_package(**case)
    assert set(loaded_paths) == {
        "detector_ids.npy",
        "train_timestamps_us.npy",
        "validation_timestamps_us.npy",
        "guidance.npz",
    }
    service_path = case["output_directory"] / publisher.SERVICE_MANIFEST_FILENAME
    binding_path = case["output_directory"] / publisher.SERVICE_BINDING_FILENAME
    assert service_path.read_bytes().endswith(b"\n")
    manifest = json.loads(service_path.read_text(encoding="utf-8"))
    binding = json.loads(binding_path.read_text(encoding="utf-8"))
    assert manifest["phase"] == "validation_only"
    assert manifest["budget_design"]["mode"] == service.FORMAL_BUDGET_DESIGN
    assert manifest["placement"]["method"] == publisher.PLACEMENT_ID
    assert manifest["split"]["train_count"] == 4032
    assert manifest["split"]["validation_count"] == 2016
    assert "future_holdout_indices" not in manifest["split"]
    assert binding == {
        "schema": publisher.SERVICE_BINDING_SCHEMA,
        "placement_id": publisher.PLACEMENT_ID,
        "service_manifest_identity_sha256": manifest["manifest_identity_sha256"],
        "service_plan_identity_sha256": manifest["plan_identity_sha256"],
        "sealed_holdout_index_sha256": manifest["split"]["sealed_holdout_index_sha256"],
    }
    assert summary["formal_budget_count"] == len(manifest["retention_grid"])


def test_legacy_guidance_training_identity_is_rejected(tmp_path: Path) -> None:
    case = make_case(tmp_path, legacy_training_partition_identity=True)
    with pytest.raises(publisher.PublisherError, match="training-partition identity"):
        publisher.load_service_inputs(
            case["training_graph_input"],
            case["validation_visible"],
            case["guidance_npz"],
            case["guidance_manifest"],
        )


def test_scientific_publication_requires_compute_node_before_input_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(publisher.socket, "gethostname", lambda: "workstation")
    missing = tmp_path / "missing"
    with pytest.raises(publisher.PublisherError, match="node001 through node007"):
        publisher.publish_service_package(
            training_graph_input=missing,
            validation_visible=missing,
            guidance_npz=missing,
            guidance_manifest=missing,
            output_directory=tmp_path / "service",
        )


def test_existing_service_output_stops_before_input_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "service"
    output.mkdir()
    (output / publisher.SERVICE_MANIFEST_FILENAME).write_text("existing", encoding="utf-8")
    monkeypatch.setattr(publisher.socket, "gethostname", lambda: "node001")
    missing = tmp_path / "missing"
    with pytest.raises(publisher.PublisherError, match="already exists"):
        publisher.publish_service_package(
            training_graph_input=missing,
            validation_visible=missing,
            guidance_npz=missing,
            guidance_manifest=missing,
            output_directory=output,
        )
