from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import sys
import uuid
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from scripts.revision import stage2_pems_l1_scientific_requirements_publisher as publisher
from scripts.revision import stage2_pems_l1_validation_resample_file_worker as consumer
from scripts.revision import stage2_retention_service_validation as service_core
from scripts.revision import stage2_train_only_multilayer_v2 as multilayer
from scripts.revision import stage2_validation_curve_resample_bundle as resample_core

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/revision/stage2_pems_l1_scientific_requirements_publisher.py"


@pytest.fixture
def workspace_tmp() -> Path:
    directory = ROOT / "output" / f"pytest_scientific_requirements_{uuid.uuid4().hex}"
    directory.mkdir(parents=True)
    try:
        yield directory
    finally:
        shutil.rmtree(directory)


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _npy_bytes(value: np.ndarray) -> bytes:
    stream = io.BytesIO()
    np.save(stream, value, allow_pickle=False)
    return stream.getvalue()


def _case(root: Path) -> tuple[multilayer.TrainingBoundary, consumer.ServiceInputs, Path]:
    n_nodes = 935
    training_directory = root / "training_graph_input"
    validation_directory = root / "validation_visible"
    training_directory.mkdir()
    validation_directory.mkdir()
    training_artifacts: dict[str, object] = {}
    detector_contract = {"count": n_nodes, "ordering": "ascending_numeric_detector_id"}
    preprocessing_contract = {"modeling_transform": "log1p(total_flow)"}
    split_commitment = {"policy": multilayer.SPLIT_POLICY}
    training_manifest = {
        "scale_id": multilayer.SCALE_ID,
        "detector_contract": detector_contract,
        "preprocessing_contract": preprocessing_contract,
        "split_commitment": split_commitment,
        "artifacts": training_artifacts,
    }
    training_manifest_sha = _digest("training-manifest")
    boundary = multilayer.TrainingBoundary(
        directory=training_directory,
        manifest=training_manifest,
        manifest_file_sha256=training_manifest_sha,
        manifest_payload_sha256=_digest("training-manifest-payload"),
        arrays={
            "detector_ids.npy": np.arange(10_000, 10_000 + n_nodes, dtype=np.int64),
            "detector_freeway.npy": np.where(np.arange(n_nodes) % 2 == 0, 80, 101).astype(np.int64),
            "detector_direction.npy": np.where(np.arange(n_nodes) % 2 == 0, "N", "S").astype("<U1"),
        },
    )

    start = int(np.datetime64("2026-04-27T00:00:00", "us").astype(np.int64))
    timestamps = start + np.arange(multilayer.WEEK_ROWS, dtype=np.int64) * publisher.NOMINAL_STEP_US
    timestamp_raw = _npy_bytes(timestamps)
    (validation_directory / publisher.VALIDATION_TIMESTAMP_FILENAME).write_bytes(timestamp_raw)
    records: dict[str, dict[str, object]] = {}
    for name in publisher.VALIDATION_ARTIFACT_NAMES:
        if name == publisher.VALIDATION_TIMESTAMP_FILENAME:
            records[name] = {
                "path": f"validation_visible/{name}",
                "bytes": len(timestamp_raw),
                "file_sha256": hashlib.sha256(timestamp_raw).hexdigest(),
                "semantic_sha256": multilayer.raw_semantic_array_sha256(timestamps, name=name),
            }
        else:
            # Deliberately do not create these files.  Successful publication
            # demonstrates that validation responses were not opened.
            records[name] = {
                "path": f"validation_visible/{name}",
                "bytes": 1,
                "file_sha256": _digest(f"file:{name}"),
                "semantic_sha256": _digest(f"semantic:{name}"),
            }
    validation_manifest: dict[str, object] = {
        "schema": publisher.VALIDATION_MANIFEST_SCHEMA,
        "scale_id": multilayer.SCALE_ID,
        "future_observation_identity_included": False,
        "future_evaluation_permitted": False,
        "detector_contract": detector_contract,
        "preprocessing_contract": preprocessing_contract,
        "split_commitment": split_commitment,
        "training_artifacts": training_artifacts,
        "training_graph_input_manifest": {
            "path": "training_graph_input/manifest.json",
            "bytes": 1,
            "file_sha256": training_manifest_sha,
            "semantic_sha256": training_manifest_sha,
        },
        "validation_artifacts": records,
    }
    validation_manifest["manifest_payload_sha256"] = multilayer.canonical_sha256(
        validation_manifest
    )
    (validation_directory / "manifest.json").write_bytes(
        multilayer.canonical_json_bytes(validation_manifest)
    )
    service = consumer.ServiceInputs(
        scale_id=multilayer.SCALE_ID,
        placement_id="stage1_guided_primary",
        ranking=tuple(range(n_nodes)),
        K_op=145,
        deployable_capacity=n_nodes,
        service_manifest_identity_sha256=_digest("service-manifest"),
        service_plan_identity_sha256=_digest("service-plan"),
        source_identity_sha256=validation_manifest["manifest_payload_sha256"],
        sealed_holdout_index_sha256=_digest("sealed"),
        training_partition_identity_sha256=service_core.index_sha256(
            np.arange(multilayer.TRAINING_ROWS, dtype=np.int64),
            domain="training_indices_v2",
        ),
        service_requirements=(),
    )
    return boundary, service, validation_directory


def test_plan_mode_is_zero_io(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        publisher,
        "publish_requirements",
        lambda **_kwargs: (_ for _ in ()).throw(AssertionError("plan read inputs")),
    )
    assert publisher.run([]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["mode"] == "plan"
    assert plan["scientific_execution"] is False
    assert plan["required_nodes"] == "node001-node006"
    assert plan["replicate_count"] == 639


def test_direct_and_module_entrypoints_support_help_and_plan() -> None:
    commands = (
        [sys.executable, "-B", str(SCRIPT), "--help"],
        [
            sys.executable,
            "-B",
            "-m",
            "scripts.revision.stage2_pems_l1_scientific_requirements_publisher",
        ],
    )
    for command in commands:
        completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
        assert completed.returncode == 0, completed.stderr
    assert (
        "usage:"
        in subprocess.run(commands[0], cwd=ROOT, capture_output=True, text=True, check=False).stdout
    )


def test_stable_clusters_use_sorted_freeway_direction_pairs(workspace_tmp: Path) -> None:
    boundary, _service, _validation = _case(workspace_tmp)
    toy = replace(
        boundary,
        arrays={
            "detector_ids.npy": np.asarray([11, 22, 33, 44], dtype=np.int64),
            "detector_freeway.npy": np.asarray([80, 101, 80, 80], dtype=np.int64),
            "detector_direction.npy": np.asarray(["N", "S", "S", "N"], dtype="<U1"),
        },
    )
    assert publisher.stable_spatial_cluster_labels(toy) == [0, 2, 1, 0]


def test_publication_is_consumer_ready_without_reading_validation_responses(
    workspace_tmp: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    boundary, service, validation = _case(workspace_tmp)
    monkeypatch.setattr(publisher.socket, "gethostname", lambda: "node004")
    monkeypatch.setattr(multilayer, "load_training_boundary", lambda _path: boundary)
    monkeypatch.setattr(consumer, "load_service_inputs", lambda _manifest, _binding: service)
    output = workspace_tmp / publisher.OUTPUT_FILENAME
    summary = publisher.publish_requirements(
        training_graph_input=boundary.directory,
        validation_visible=validation,
        service_manifest=workspace_tmp / "service_manifest.json",
        service_binding=workspace_tmp / "service_binding.json",
        output_file=output,
    )
    raw = output.read_bytes()
    value = json.loads(raw)
    assert raw == resample_core.canonical_json_bytes(value)
    assert summary["validation_target_read"] is False
    assert summary["prediction_read"] is False
    assert summary["future_read"] is False
    assert value["service_requirements"] == [
        {"direction": "at_least", "metric": "r2_pooled", "threshold": 0.9},
        {"direction": "at_most", "metric": "negative_r2_fraction", "threshold": 0.1},
    ]
    assert [record["decoder_id"] for record in value["decoder_bundles"]] == [
        "train_only_sample_lmmse",
        "train_only_laplacian_tikhonov",
        "true_none",
        "spectral_only",
        "train_only_graph_support",
    ]
    assert "strict_graph_bandlimited_least_squares" not in {
        record["decoder_id"] for record in value["decoder_bundles"]
    }
    assert value["resampling"]["replicate_count"] == 639
    assert value["resampling"]["time_block_length"] == 288
    loaded = consumer.load_scientific_requirements(output, service=service)
    assert len(loaded.decoder_bundles) == 5
    assert loaded.resample_plan["replicate_count"] == 639


def test_existing_output_and_wrong_node_stop_before_input_reads(
    workspace_tmp: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    boundary, _service, validation = _case(workspace_tmp)

    def sentinel(_path: Path) -> multilayer.TrainingBoundary:
        raise AssertionError("input was read")

    monkeypatch.setattr(multilayer, "load_training_boundary", sentinel)
    monkeypatch.setattr(consumer, "load_service_inputs", lambda *_args: sentinel(Path("unused")))
    arguments = {
        "training_graph_input": boundary.directory,
        "validation_visible": validation,
        "service_manifest": workspace_tmp / "service_manifest.json",
        "service_binding": workspace_tmp / "service_binding.json",
        "output_file": workspace_tmp / publisher.OUTPUT_FILENAME,
    }
    monkeypatch.setattr(publisher.socket, "gethostname", lambda: "node007")
    with pytest.raises(publisher.RequirementsPublisherError, match="node001 through node006"):
        publisher.publish_requirements(**arguments)
    monkeypatch.setattr(publisher.socket, "gethostname", lambda: "node001")
    arguments["output_file"] = workspace_tmp / "wrong_name.json"
    with pytest.raises(publisher.RequirementsPublisherError, match="must be named"):
        publisher.publish_requirements(**arguments)
    arguments["output_file"] = workspace_tmp / publisher.OUTPUT_FILENAME
    arguments["output_file"].write_text("existing", encoding="utf-8")
    with pytest.raises(publisher.RequirementsPublisherError, match="already exists"):
        publisher.publish_requirements(**arguments)


def test_changed_timestamp_semantic_identity_is_rejected(workspace_tmp: Path) -> None:
    boundary, service, validation = _case(workspace_tmp)
    manifest_path = validation / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    manifest["validation_artifacts"][publisher.VALIDATION_TIMESTAMP_FILENAME]["semantic_sha256"] = (
        _digest("wrong")
    )
    manifest.pop("manifest_payload_sha256")
    manifest["manifest_payload_sha256"] = multilayer.canonical_sha256(manifest)
    manifest_path.write_bytes(multilayer.canonical_json_bytes(manifest))
    service = replace(
        service,
        source_identity_sha256=manifest["manifest_payload_sha256"],
    )
    with pytest.raises(publisher.RequirementsPublisherError, match="semantic identity differs"):
        publisher.load_validation_timestamps(validation, boundary=boundary, service=service)
