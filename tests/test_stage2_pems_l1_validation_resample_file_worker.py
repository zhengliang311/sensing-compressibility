from __future__ import annotations

import hashlib
import io
import json
import shutil
import uuid
from pathlib import Path

import numpy as np
import pytest

from scripts.revision import stage2_pems_l1_validation_resample_file_worker as worker
from scripts.revision import stage2_retention_service_validation as service
from scripts.revision import stage2_stage1_guided_complete_ranking as ranking_core
from scripts.revision import stage2_validation_curve_resample_bundle as resample

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def workspace_tmp() -> Path:
    directory = ROOT / "output" / f"pytest_pems_l1_resample_{uuid.uuid4().hex}"
    directory.mkdir(parents=True)
    try:
        yield directory
    finally:
        shutil.rmtree(directory)


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _write_json(path: Path, value: dict[str, object]) -> bytes:
    payload = resample.canonical_json_bytes(value)
    path.write_bytes(payload)
    return payload


def _write_service_json(path: Path, value: dict[str, object]) -> bytes:
    payload = service.canonical_json_bytes(value)
    path.write_bytes(payload)
    return payload


def _service_files(root: Path) -> tuple[Path, Path, dict[str, object]]:
    n_nodes = 4
    basis = np.asarray([[1.0, 0.0], [0.0, 1.0], [0.0, 0.0], [0.0, 0.0]], dtype=np.float64)
    train_indices = np.arange(6, dtype=np.int64)
    identities = ranking_core.TrainingBasisIdentities(
        scale_id="pems_toy_l1",
        basis_content_sha256=ranking_core.basis_content_sha256(basis),
        training_partition_sha256=service.index_sha256(train_indices, domain="training_indices_v2"),
        node_order_sha256=_digest("node-order"),
        graph_sha256=_digest("training-graph"),
        actionable_bandwidth_sha256=_digest("actionable-bandwidth"),
    )
    reserved = (n_nodes - 1,)
    ranking = ranking_core.build_stage1_guided_complete_ranking(
        basis, identities=identities, reserved_nodes=reserved
    )
    split = service.ValidationSplitContract(
        source_row_count=18,
        policy_id="toy_chronological_split",
        policy_sha256=_digest("split-policy"),
        train_indices=train_indices,
        validation_indices=np.arange(6, 12, dtype=np.int64),
        future_holdout_indices=np.arange(12, 18, dtype=np.int64),
    )
    manifest = service.build_validation_manifest(
        scale_id="pems_toy_l1",
        ranking=ranking.ranking,
        placement_method="stage1_guided_primary",
        ranking_seed=None,
        split=split,
        source_identity_sha256=_digest("validation-visible-source"),
        stage1_guided_result=ranking,
        stage1_guided_basis=basis,
        expected_node_order_sha256=identities.node_order_sha256,
        expected_actionable_bandwidth_sha256=identities.actionable_bandwidth_sha256,
        budget_design=service.FORMAL_BUDGET_DESIGN,
        decoder_ids=tuple(service.DECODER_CONTRACTS),
        sentinel=service.SentinelInterface(reserved),
        train_graph_identity_sha256=identities.graph_sha256,
        train_spectral_feature_identity_sha256=_digest("spectral-feature"),
    )
    service_directory = root / "service"
    service_directory.mkdir()
    manifest_path = service_directory / "service_manifest.json"
    binding_path = service_directory / "service_binding.json"
    _write_service_json(manifest_path, manifest)
    _write_service_json(
        binding_path,
        {
            "schema": worker.SERVICE_BINDING_SCHEMA,
            "placement_id": "stage1_guided_primary",
            "service_manifest_identity_sha256": manifest["manifest_identity_sha256"],
            "service_plan_identity_sha256": manifest["plan_identity_sha256"],
            "sealed_holdout_index_sha256": manifest["split"]["sealed_holdout_index_sha256"],
        },
    )
    return manifest_path, binding_path, manifest


def _payload_bytes(artifact: dict[str, object]) -> bytes:
    stream = io.BytesIO()
    np.savez_compressed(
        stream,
        observation_mask=artifact["observation_mask"],
        prediction_original=artifact["prediction_original"],
        training_reference_mean_original=artifact["training_reference_mean_original"],
        true_original=artifact["true_original"],
    )
    return stream.getvalue()


def _prediction_directory(
    root: Path,
    *,
    manifest: dict[str, object],
    decoder_id: str,
    seeds: tuple[int, ...],
    time_axis: dict[str, object],
) -> Path:
    directory = root / decoder_id
    directory.mkdir()
    placement = manifest["placement"]
    budget = manifest["budget_design"]
    split = manifest["split"]
    assert isinstance(placement, dict) and isinstance(budget, dict) and isinstance(split, dict)
    ranking = placement["ranking"]
    points = resample.formal_budget_grid(
        ranking,
        K_op=budget["reference_K_op"],
        deployable_capacity=budget["deployable_capacity"],
    )
    true = np.asarray(
        [
            [1.0, 2.0, 4.0, 8.0],
            [2.0, 3.0, 5.0, 9.0],
            [3.0, 5.0, 7.0, 10.0],
            [4.0, 7.0, 9.0, 12.0],
            [6.0, 8.0, 12.0, 14.0],
            [7.0, 10.0, 13.0, 16.0],
        ],
        dtype=np.float64,
    )
    mask = np.ones_like(true, dtype=np.bool_)
    mask[1, 3] = False
    reference = np.asarray([2.5, 4.0, 6.0, 9.0], dtype=np.float64)
    records: list[dict[str, object]] = []
    for point in points:
        for seed in seeds:
            error = 0.1 * (4 - point["k"]) + 0.02 * seed
            prediction = true + error * np.asarray([1.0, -1.0, 1.5, -0.5])[None, :]
            artifact = resample.make_validation_prediction_artifact(
                true_original=true,
                prediction_original=prediction,
                observation_mask=mask,
                training_reference_mean_original=reference,
                scale_id=manifest["scale_id"],
                placement_id="stage1_guided_primary",
                decoder_id=decoder_id,
                model_seed=seed,
                k=point["k"],
                prefix_sha256=point["prefix_sha256"],
                service_manifest_identity_sha256=manifest["manifest_identity_sha256"],
                service_plan_identity_sha256=manifest["plan_identity_sha256"],
                stage1_guidance_identity_sha256=_digest("guidance-bundle"),
                ranking_sha256=placement["ranking_sha256"],
                split_identity_sha256=_digest("materialized-split"),
                source_identity_sha256=manifest["source_identity_sha256"],
                sealed_holdout_index_sha256=split["sealed_holdout_index_sha256"],
                validation_time_axis_sha256=time_axis["identity_sha256"],
            )
            stem = f"{decoder_id}_k{point['k']:05d}_seed{seed}"
            metadata_name = f"{stem}.metadata.json"
            payload_name = f"{stem}.payload.npz"
            metadata_raw = _write_json(directory / metadata_name, artifact["metadata"])
            payload_raw = _payload_bytes(artifact)
            (directory / payload_name).write_bytes(payload_raw)
            record = {
                "artifact_identity_sha256": artifact["metadata"]["artifact_identity_sha256"],
                "k": point["k"],
                "metadata_file_sha256": hashlib.sha256(metadata_raw).hexdigest(),
                "metadata_path": metadata_name,
                "model_seed": seed,
                "payload_file_sha256": hashlib.sha256(payload_raw).hexdigest(),
                "payload_path": payload_name,
            }
            if decoder_id == "graph_transformer":
                record["checkpoint_path"] = f"{stem}.checkpoint.pt"
                record["training_history"] = []
            records.append(record)
    _write_json(
        directory / "inventory.json",
        {
            "schema": worker.PREDICTION_INVENTORY_SCHEMA,
            "artifacts": records,
        },
    )
    return directory


def _case(root: Path) -> dict[str, object]:
    manifest_path, binding_path, manifest = _service_files(root)
    ticks = (np.arange(6, dtype=np.int64) * 300_000_000).tolist()
    time_axis = resample.make_validation_time_axis_structure(ticks, nominal_step=300_000_000)
    deterministic = _prediction_directory(
        root,
        manifest=manifest,
        decoder_id="sample_lmmse",
        seeds=(0,),
        time_axis=time_axis,
    )
    stochastic = _prediction_directory(
        root,
        manifest=manifest,
        decoder_id="graph_transformer",
        seeds=(3, 7),
        time_axis=time_axis,
    )
    requirements_path = root / "scientific_requirements.json"
    _write_json(
        requirements_path,
        {
            "schema": worker.REQUIREMENTS_SCHEMA,
            "scale_id": manifest["scale_id"],
            "service_manifest_identity_sha256": manifest["manifest_identity_sha256"],
            "service_plan_identity_sha256": manifest["plan_identity_sha256"],
            "decoder_bundles": [
                {
                    "decoder_id": "sample_lmmse",
                    "decoder_stochasticity": resample.DETERMINISTIC_DECODER,
                    "model_seeds": [0],
                },
                {
                    "decoder_id": "graph_transformer",
                    "decoder_stochasticity": resample.STOCHASTIC_DECODER,
                    "model_seeds": [3, 7],
                },
            ],
            "service_requirements": [
                {"direction": "at_least", "metric": "r2_pooled", "threshold": -10.0}
            ],
            "resampling": {
                "scheme": worker.SPATIOTEMPORAL_SCHEME,
                "replicate_count": 59,
                "root_seed": 20260912,
                "time_block_length": 2,
                "spatial_cluster_labels": [0, 0, 1, 1],
                "validation_time_axis_structure": time_axis,
            },
        },
    )
    return {
        "service_manifest": manifest_path,
        "service_binding": binding_path,
        "scientific_requirements": requirements_path,
        "prediction_directories": [deterministic, stochastic],
        "output_directory": root / "resample_output",
    }


def test_plan_mode_is_zero_io(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        worker,
        "execute",
        lambda **_kwargs: (_ for _ in ()).throw(AssertionError("plan read inputs")),
    )
    assert worker.run([]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["action"] == "plan"
    assert plan["input_read"] is False
    assert plan["required_nodes"] == "node001-node006"


def test_file_sha256_supports_remote_python_without_file_digest(
    workspace_tmp: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = workspace_tmp / "payload.bin"
    payload.write_bytes(b"remote-python-3.10")
    monkeypatch.delattr(hashlib, "file_digest", raising=False)
    assert worker._file_sha256(payload) == hashlib.sha256(payload.read_bytes()).hexdigest()


def test_builds_all_decoder_packages_with_one_paired_schedule_and_inventory_last(
    workspace_tmp: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = _case(workspace_tmp)
    monkeypatch.setattr(worker.socket, "gethostname", lambda: "node004")
    writes: list[str] = []
    real_write = worker._write_exclusive

    def recording_write(path: Path, payload: bytes) -> str:
        writes.append(path.name)
        return real_write(path, payload)

    monkeypatch.setattr(worker, "_write_exclusive", recording_write)
    inventory = worker.execute(**case)
    output = case["output_directory"]
    assert isinstance(output, Path)
    assert writes[-1] == "inventory.json"
    assert inventory["status"] == "complete"
    assert inventory["expected_package_count"] == 2
    assert inventory["completed_package_count"] == 2
    assert inventory["missing_decoder_ids"] == []
    assert inventory["failed_decoder_ids"] == []
    packages = [
        json.loads((output / record["path"]).read_bytes()) for record in inventory["packages"]
    ]
    assert {package["bundle"]["decoder_id"] for package in packages} == {
        "sample_lmmse",
        "graph_transformer",
    }
    assert (
        len({package["bundle"]["resampling"]["replicate_ids_sha256"] for package in packages}) == 1
    )
    assert json.loads((output / "inventory.json").read_bytes()) == inventory


def test_missing_expected_decoder_stops_before_output(
    workspace_tmp: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = _case(workspace_tmp)
    case["prediction_directories"] = case["prediction_directories"][:1]
    monkeypatch.setattr(worker.socket, "gethostname", lambda: "node001")
    with pytest.raises(worker.ResampleWorkerError, match="missing expected decoder"):
        worker.execute(**case)
    assert not case["output_directory"].exists()


def test_changed_prediction_payload_is_rejected_before_output(
    workspace_tmp: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = _case(workspace_tmp)
    prediction_directory = case["prediction_directories"][0]
    inventory = json.loads((prediction_directory / "inventory.json").read_bytes())
    payload = prediction_directory / inventory["artifacts"][0]["payload_path"]
    payload.write_bytes(payload.read_bytes() + b"changed")
    monkeypatch.setattr(worker.socket, "gethostname", lambda: "node003")
    with pytest.raises(worker.ResampleWorkerError, match="payload differs"):
        worker.execute(**case)
    assert not case["output_directory"].exists()


def test_prediction_directory_order_does_not_change_packages(
    workspace_tmp: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = _case(workspace_tmp)
    monkeypatch.setattr(worker.socket, "gethostname", lambda: "node006")
    first = worker.execute(**case)
    case["prediction_directories"] = list(reversed(case["prediction_directories"]))
    case["output_directory"] = workspace_tmp / "resample_output_reordered"
    second = worker.execute(**case)
    assert first == second


def test_run_is_restricted_to_cpu_nodes_before_input_reads(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(worker.socket, "gethostname", lambda: "node007")
    monkeypatch.setattr(worker, "_apply_process_memory_limit", lambda _value: None)
    missing = workspace_tmp / "missing"
    assert (
        worker.main(
            [
                "--service-manifest",
                str(missing),
                "--service-binding",
                str(missing),
                "--scientific-requirements",
                str(missing),
                "--prediction-directory",
                str(missing),
                "--output-directory",
                str(workspace_tmp / "output"),
                "--run",
            ]
        )
        == 2
    )
    assert "node001 through node006" in capsys.readouterr().err
