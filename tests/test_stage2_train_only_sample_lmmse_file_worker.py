from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from scripts.revision import stage2_actionable_node_bandwidth as actionable
from scripts.revision import stage2_stage1_guided_complete_ranking as ranking_core
from scripts.revision import stage2_train_only_sample_lmmse_file_worker as file_worker
from scripts.revision import stage2_train_only_sample_lmmse_validation as lmmse
from scripts.revision import stage2_validation_curve_resample_bundle as bundle_core


def digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def canonical_write(path: Path, value: dict[str, object]) -> bytes:
    # The raw-boundary materializer and guidance publisher both terminate their
    # canonical JSON with one newline.
    raw = ranking_core.canonical_json_bytes(value)
    path.write_bytes(raw)
    return raw


def seal_manifest(body: dict[str, object]) -> dict[str, object]:
    return {**body, "manifest_payload_sha256": ranking_core.canonical_sha256(body)}


def array_record(path: Path, value: np.ndarray, *, directory: str) -> dict[str, object]:
    np.save(path, value, allow_pickle=False)
    raw = path.read_bytes()
    return {
        "path": f"{directory}/{path.name}",
        "bytes": len(raw),
        "file_sha256": hashlib.sha256(raw).hexdigest(),
        "semantic_sha256": bundle_core.array_sha256(
            value,
            domain=f"{file_worker.RAW_BOUNDARY_CONTRACT}:{path.name}",
        ),
    }


def transformed_inputs(
    target: np.ndarray,
    mask: np.ndarray,
    impute: np.ndarray,
    center: np.ndarray,
    scale: np.ndarray,
) -> np.ndarray:
    transformed = np.empty_like(target)
    transformed[mask] = np.log1p(target[mask])
    transformed[~mask] = np.broadcast_to(impute, target.shape)[~mask]
    return np.ascontiguousarray((transformed - center[None, :]) / scale[None, :])


def make_case(root: Path, *, overlap_time: bool = False) -> dict[str, Path]:
    training_directory = root / "training_graph_input"
    validation_directory = root / "validation_visible"
    guidance_directory = root / "guidance"
    training_directory.mkdir()
    validation_directory.mkdir()
    guidance_directory.mkdir()

    generator = np.random.default_rng(4417)
    n_nodes = 6
    node_ids = np.arange(400_001, 400_001 + n_nodes, dtype=np.int64)
    train_target = generator.uniform(4.0, 40.0, size=(12, n_nodes)).astype(np.float64)
    train_mask = np.ones(train_target.shape, dtype=np.bool_)
    train_mask[0, 0] = False
    train_mask[2, 3] = False
    train_target[~train_mask] = np.nan
    train_log = np.where(train_mask, np.log1p(train_target), np.nan)
    impute = np.nanmedian(train_log, axis=0).astype(np.float64)
    center = np.nanmean(train_log, axis=0).astype(np.float64)
    scale = np.nanstd(train_log, axis=0).astype(np.float64)
    train_z = transformed_inputs(train_target, train_mask, impute, center, scale)

    validation_target = generator.uniform(5.0, 35.0, size=(4, n_nodes)).astype(np.float64)
    validation_mask = np.ones(validation_target.shape, dtype=np.bool_)
    validation_mask[1, [0, 2]] = False
    validation_mask[2, :] = False
    validation_target[~validation_mask] = np.nan
    validation_z = transformed_inputs(
        validation_target,
        validation_mask,
        impute,
        center,
        scale,
    )
    step = 300_000_000
    train_time = np.arange(12, dtype=np.int64) * step
    validation_start = 11 if overlap_time else 12
    validation_time = np.arange(validation_start, validation_start + 4, dtype=np.int64) * step

    training_values = {
        "detector_ids.npy": node_ids,
        "train_timestamps_us.npy": train_time,
        "train_target_flow.npy": train_target,
        "train_observation_mask.npy": train_mask,
        "train_model_input_z.npy": train_z,
        "train_impute_log1p.npy": impute,
        "train_center_log1p.npy": center,
        "train_scale_log1p.npy": scale,
    }
    validation_values = {
        "validation_timestamps_us.npy": validation_time,
        "validation_target_flow.npy": validation_target,
        "validation_observation_mask.npy": validation_mask,
        "validation_model_input_z.npy": validation_z,
    }
    training_records = {
        name: array_record(training_directory / name, value, directory="training_graph_input")
        for name, value in training_values.items()
    }
    validation_records = {
        name: array_record(validation_directory / name, value, directory="validation_visible")
        for name, value in validation_values.items()
    }
    scale_id = "synthetic_pems_l1"
    materialized_node_order_identity = bundle_core.array_sha256(
        node_ids,
        domain="stage2_pems_l1_training_selected_detector_ids_v1",
    )
    guidance_node_order_identity = actionable.array_sha256(node_ids)
    policy = {"sampling_seconds": 300, "split": "synthetic_chronological"}
    split = {
        "policy": policy,
        "policy_sha256": bundle_core.canonical_sha256(policy),
    }
    preprocessing = {"modeling_transform": "log1p(total_flow)", "training_only": True}
    detector_contract = {
        "count": n_nodes,
        "detector_ids_semantic_sha256": materialized_node_order_identity,
    }
    training_body: dict[str, object] = {
        "schema": file_worker.TRAINING_MANIFEST_SCHEMA,
        "scale_id": scale_id,
        "detector_contract": detector_contract,
        "preprocessing_contract": preprocessing,
        "split_commitment": split,
        "artifacts": training_records,
    }
    training_manifest = seal_manifest(training_body)
    training_manifest_raw = canonical_write(training_directory / "manifest.json", training_manifest)
    validation_body: dict[str, object] = {
        "schema": file_worker.VALIDATION_MANIFEST_SCHEMA,
        "scale_id": scale_id,
        "training_graph_input_manifest": {
            "file_sha256": hashlib.sha256(training_manifest_raw).hexdigest()
        },
        "training_artifacts": training_records,
        "validation_artifacts": validation_records,
        "detector_contract": detector_contract,
        "preprocessing_contract": preprocessing,
        "split_commitment": split,
    }
    canonical_write(validation_directory / "manifest.json", seal_manifest(validation_body))

    basis = np.zeros((n_nodes, 2), dtype=np.float64)
    basis[0, 0] = 1.0
    basis[1, 1] = 1.0
    identities = ranking_core.TrainingBasisIdentities(
        scale_id=scale_id,
        basis_content_sha256=ranking_core.basis_content_sha256(basis),
        training_partition_sha256=digest("training-partition"),
        node_order_sha256=guidance_node_order_identity,
        graph_sha256=digest("training-graph"),
        actionable_bandwidth_sha256=digest("actionable-bandwidth"),
    )
    ranking = ranking_core.build_stage1_guided_complete_ranking(basis, identities=identities)
    capacity = n_nodes - 1
    guidance_manifest: dict[str, object] = {
        "schema": file_worker.GUIDANCE_SCHEMA,
        "scale_id": scale_id,
        "graph_artifact": {
            "training_graph_input_manifest_sha256": hashlib.sha256(
                training_manifest_raw
            ).hexdigest()
        },
        "actionable_bandwidth": {
            "K_op": 2,
            "identity_sha256": identities.actionable_bandwidth_sha256,
        },
        "detector_placement": {
            "deployable_capacity": capacity,
            "ranking_manifest": {
                **ranking.manifest,
                "node_policy": {
                    **ranking.manifest["node_policy"],
                    "deployable_count": capacity,
                    "reserved_nodes": [n_nodes - 1],
                },
            },
        },
    }
    # Rebuild the ranking with the reserved node so the manifest identity and
    # deployable capacity describe the same guidance object.
    ranking = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=identities,
        reserved_nodes=[n_nodes - 1],
    )
    guidance_manifest["detector_placement"] = {
        "deployable_capacity": capacity,
        "ranking_manifest": ranking.manifest,
    }
    np.savez_compressed(
        guidance_directory / "guidance.npz",
        node_ids=node_ids,
        low_frequency_basis=basis,
        complete_ranking=ranking.ranking,
        ranked_node_ids=node_ids[ranking.ranking],
        K_op=np.asarray(2, dtype=np.int64),
        deployable_capacity=np.asarray(capacity, dtype=np.int64),
    )
    canonical_write(guidance_directory / "manifest.json", guidance_manifest)

    service = {
        "schema": file_worker.SERVICE_BINDING_SCHEMA,
        "placement_id": "stage1_guided_primary",
        "service_manifest_identity_sha256": digest("service-manifest"),
        "service_plan_identity_sha256": digest("service-plan"),
        "sealed_holdout_index_sha256": digest("sealed-index"),
    }
    canonical_write(root / "service_binding.json", service)
    return {
        "training_graph_input": training_directory,
        "validation_visible": validation_directory,
        "guidance_npz": guidance_directory / "guidance.npz",
        "guidance_manifest": guidance_directory / "manifest.json",
        "service_binding": root / "service_binding.json",
        "output_directory": root / "predictions",
    }


def test_default_cli_is_zero_io_plan(capsys: pytest.CaptureFixture[str]) -> None:
    assert file_worker.main([]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["mode"] == "plan"
    assert plan["scientific_execution"] is False
    assert plan["inputs"]["training_graph_input"] is None


def test_direct_file_help_resolves_repository_package() -> None:
    root = Path(__file__).resolve().parents[1]
    completed = subprocess.run(
        [
            sys.executable,
            "-B",
            str(root / "scripts/revision/stage2_train_only_sample_lmmse_file_worker.py"),
            "--help",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr


def test_runs_all_formal_budgets_and_writes_bundle_ready_artifacts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = make_case(tmp_path)
    monkeypatch.setattr(file_worker.socket, "gethostname", lambda: "node003")
    inventory = file_worker.run_file_worker(**case)
    expected = bundle_core.formal_budget_grid(
        inventory["ranking"],
        K_op=inventory["K_op"],
        deployable_capacity=inventory["deployable_capacity"],
    )
    assert [record["k"] for record in inventory["artifacts"]] == [point["k"] for point in expected]
    assert inventory["decoder_id"] == lmmse.DECODER_ID
    assert inventory["model_seeds"] == [0]
    assert (case["output_directory"] / "inventory.json").is_file()
    for record in inventory["artifacts"]:
        metadata = json.loads(
            (case["output_directory"] / record["metadata_path"]).read_text(encoding="utf-8")
        )
        assert metadata["artifact_identity_sha256"] == record["artifact_identity_sha256"]
        assert metadata["decoder_id"] == lmmse.DECODER_ID
        assert metadata["model_seed"] == 0
        with np.load(case["output_directory"] / record["payload_path"], allow_pickle=False) as data:
            assert set(data.files) == {
                "observation_mask",
                "prediction_original",
                "training_reference_mean_original",
                "true_original",
            }
            assert data["prediction_original"].shape == data["true_original"].shape
            assert np.all(np.isfinite(data["prediction_original"]))


def test_scientific_run_requires_compute_node_before_reading_inputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(file_worker.socket, "gethostname", lambda: "workstation")
    missing = tmp_path / "missing"
    with pytest.raises(file_worker.FileWorkerError, match="node001 through node007"):
        file_worker.run_file_worker(
            training_graph_input=missing,
            validation_visible=missing,
            guidance_npz=missing,
            guidance_manifest=missing,
            service_binding=missing,
            output_directory=tmp_path / "output",
        )


def test_existing_output_stops_before_scientific_inputs_are_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = tmp_path / "output"
    output.mkdir()
    monkeypatch.setattr(file_worker.socket, "gethostname", lambda: "node001")
    missing = tmp_path / "missing"
    with pytest.raises(file_worker.FileWorkerError, match="already exists"):
        file_worker.run_file_worker(
            training_graph_input=missing,
            validation_visible=missing,
            guidance_npz=missing,
            guidance_manifest=missing,
            service_binding=missing,
            output_directory=output,
        )


def test_guidance_node_order_must_match_materialized_detector_axis(
    tmp_path: Path,
) -> None:
    case = make_case(tmp_path)
    with np.load(case["guidance_npz"], allow_pickle=False) as archive:
        arrays = {name: archive[name] for name in archive.files}
    arrays["node_ids"] = arrays["node_ids"][::-1]
    np.savez_compressed(case["guidance_npz"], **arrays)
    with pytest.raises(file_worker.FileWorkerError, match="node order"):
        file_worker.load_inputs(
            case["training_graph_input"],
            case["validation_visible"],
            case["guidance_npz"],
            case["guidance_manifest"],
        )


def test_manifest_bound_array_change_is_rejected(tmp_path: Path) -> None:
    case = make_case(tmp_path)
    path = case["validation_visible"] / "validation_model_input_z.npy"
    value = np.load(path, allow_pickle=False)
    value[0, 0] += 1.0
    np.save(path, value, allow_pickle=False)
    with pytest.raises(file_worker.FileWorkerError, match="artifact content differs"):
        file_worker.load_inputs(
            case["training_graph_input"],
            case["validation_visible"],
            case["guidance_npz"],
            case["guidance_manifest"],
        )


def test_training_validation_time_overlap_is_rejected(tmp_path: Path) -> None:
    case = make_case(tmp_path, overlap_time=True)
    with pytest.raises(file_worker.FileWorkerError, match="chronological split"):
        file_worker.load_inputs(
            case["training_graph_input"],
            case["validation_visible"],
            case["guidance_npz"],
            case["guidance_manifest"],
        )
