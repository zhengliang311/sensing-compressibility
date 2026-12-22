from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse as sp

from scripts.revision import stage2_actionable_node_bandwidth as actionable
from scripts.revision import stage2_stage1_guided_complete_ranking as ranking_core
from scripts.revision import stage2_train_only_graph_signal_file_worker as worker
from scripts.revision import stage2_train_only_multilayer_v2 as multilayer
from scripts.revision import stage2_validation_curve_resample_bundle as bundle_core

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def workspace_tmp() -> Path:
    directory = ROOT / "output" / f"pytest_graph_signal_file_{uuid.uuid4().hex}"
    directory.mkdir(parents=True)
    try:
        yield directory
    finally:
        shutil.rmtree(directory)


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _write_npy(path: Path, value: np.ndarray) -> dict[str, object]:
    stream = io.BytesIO()
    np.save(stream, value, allow_pickle=False)
    payload = stream.getvalue()
    path.write_bytes(payload)
    return {
        "path": f"validation_visible/{path.name}",
        "bytes": len(payload),
        "file_sha256": hashlib.sha256(payload).hexdigest(),
        "semantic_sha256": _digest(f"semantic:{path.name}"),
    }


def _normalized_path_laplacian(n_nodes: int) -> sp.csr_matrix:
    adjacency = np.zeros((n_nodes, n_nodes), dtype=np.float64)
    rows = np.arange(n_nodes - 1)
    adjacency[rows, rows + 1] = 1.0
    adjacency[rows + 1, rows] = 1.0
    degree_inverse_root = np.diag(1.0 / np.sqrt(adjacency.sum(axis=1)))
    value = np.eye(n_nodes) - degree_inverse_root @ adjacency @ degree_inverse_root
    return sp.csr_matrix(value, dtype=np.float64)


def _assets(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, Path]:
    n_nodes = 6
    n_train = 8
    n_validation = 4
    node_ids = np.asarray([101, 103, 107, 109, 113, 127], dtype=np.int64)
    laplacian = _normalized_path_laplacian(n_nodes)
    eigenvalues, eigenvectors = np.linalg.eigh(laplacian.toarray())
    basis = np.ascontiguousarray(eigenvectors[:, :2], dtype=np.float64)
    actionable_identity = _digest("actionable-bandwidth")
    ranking_result = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=ranking_core.TrainingBasisIdentities(
            scale_id="toy_scale",
            basis_content_sha256=ranking_core.basis_content_sha256(basis),
            training_partition_sha256=_digest("training-partition"),
            node_order_sha256=actionable.array_sha256(node_ids),
            graph_sha256=_digest("collapsed-graph"),
            actionable_bandwidth_sha256=actionable_identity,
        ),
        reserved_nodes=[3],
    )
    ranking = ranking_result.ranking

    train_axis = np.arange(n_train, dtype=np.int64) * 300_000_000
    validation_axis = (np.arange(n_validation, dtype=np.int64) + n_train) * 300_000_000
    train_coefficients = np.column_stack(
        (
            np.linspace(-0.6, 0.6, n_train),
            np.sin(np.linspace(0.0, np.pi, n_train)),
        )
    )
    validation_coefficients = np.column_stack(
        (
            np.linspace(-0.4, 0.5, n_validation),
            np.cos(np.linspace(0.0, np.pi, n_validation)),
        )
    )
    train_z = np.ascontiguousarray(train_coefficients @ basis.T, dtype=np.float64)
    validation_z = np.ascontiguousarray(validation_coefficients @ basis.T, dtype=np.float64)
    center = np.full(n_nodes, 2.0, dtype=np.float64)
    scale = np.full(n_nodes, 0.2, dtype=np.float64)
    train_target = np.expm1(center[None, :] + scale[None, :] * train_z)
    validation_target = np.expm1(center[None, :] + scale[None, :] * validation_z)
    train_mask = np.ones_like(train_target, dtype=np.bool_)
    validation_mask = np.ones_like(validation_target, dtype=np.bool_)

    split = {
        "policy": {"sampling_seconds": 300},
        "policy_sha256": _digest("split-policy"),
    }
    detector_contract = {"schema": "toy_detector_contract"}
    preprocessing = {"schema": "toy_log1p_standardization"}
    training_file_sha = _digest("training-manifest-file")
    training_payload_sha = _digest("training-manifest-payload")
    training_manifest = {
        "scale_id": "toy_scale",
        "artifacts": {},
        "detector_contract": detector_contract,
        "preprocessing_contract": preprocessing,
        "split_commitment": split,
    }
    boundary = multilayer.TrainingBoundary(
        directory=root / "training_graph_input",
        manifest=training_manifest,
        manifest_file_sha256=training_file_sha,
        manifest_payload_sha256=training_payload_sha,
        arrays={
            "detector_ids.npy": node_ids,
            "train_timestamps_us.npy": train_axis,
            "train_target_flow.npy": train_target,
            "train_observation_mask.npy": train_mask,
            "train_model_input_z.npy": train_z,
            "train_center_log1p.npy": center,
            "train_scale_log1p.npy": scale,
        },
    )
    monkeypatch.setattr(worker.multilayer, "load_training_boundary", lambda _path: boundary)

    validation_directory = root / "validation_visible"
    validation_directory.mkdir()
    records = {
        "validation_timestamps_us.npy": _write_npy(
            validation_directory / "validation_timestamps_us.npy", validation_axis
        ),
        "validation_target_flow.npy": _write_npy(
            validation_directory / "validation_target_flow.npy", validation_target
        ),
        "validation_observation_mask.npy": _write_npy(
            validation_directory / "validation_observation_mask.npy", validation_mask
        ),
        "validation_model_input_z.npy": _write_npy(
            validation_directory / "validation_model_input_z.npy", validation_z
        ),
        "validation_percent_observed.npy": _write_npy(
            validation_directory / "validation_percent_observed.npy",
            np.full_like(validation_target, 100.0),
        ),
    }
    validation_manifest = {
        "schema": worker.VALIDATION_SCHEMA,
        "scale_id": "toy_scale",
        "training_graph_input_manifest": {"file_sha256": training_file_sha},
        "training_artifacts": {},
        "validation_artifacts": records,
        "detector_contract": detector_contract,
        "preprocessing_contract": preprocessing,
        "split_commitment": split,
    }
    validation_manifest["manifest_payload_sha256"] = multilayer.canonical_sha256(
        validation_manifest
    )
    (validation_directory / "manifest.json").write_bytes(
        multilayer.canonical_json_bytes(validation_manifest)
    )

    guidance_directory = root / "guidance"
    guidance_directory.mkdir()
    np.savez_compressed(
        guidance_directory / "guidance.npz",
        node_ids=node_ids,
        low_frequency_basis=basis,
        complete_ranking=ranking,
        ranked_node_ids=node_ids[ranking],
        K_op=np.asarray(2, dtype=np.int64),
        deployable_capacity=np.asarray(5, dtype=np.int64),
    )
    sp.save_npz(guidance_directory / worker.NORMALIZED_LAPLACIAN_FILENAME, laplacian)
    operator_sha = actionable.sparse_matrix_sha256(laplacian)
    guidance_manifest = {
        "schema": worker.GUIDANCE_SCHEMA,
        "scale_id": "toy_scale",
        "graph_artifact": {
            "graph_fingerprint": _digest("training-graph"),
            "training_graph_input_manifest_sha256": training_file_sha,
        },
        "actionable_bandwidth": {
            "K_op": 2,
            "identity_sha256": actionable_identity,
            "operator_sha256": operator_sha,
            "spectral_boundary_evidence": {
                "low_frequency_mode_count": 2,
                "cutoff_eigenvalue": float(eigenvalues[1]),
                "next_eigenvalue": float(eigenvalues[2]),
                "count_method": "complete_symmetric_eigensolve",
                "spectrum_complete": True,
                "low_frequency_prefix_certified": True,
                "operator_sha256": operator_sha,
            },
        },
        "detector_placement": {
            "deployable_capacity": 5,
            "ranking_manifest": ranking_result.manifest,
        },
        "artifacts": {
            worker.NORMALIZED_LAPLACIAN_FILENAME: {
                "operator_sha256": operator_sha,
            }
        },
    }
    (guidance_directory / "manifest.json").write_bytes(
        ranking_core.canonical_json_bytes(guidance_manifest)
    )
    service_binding = {
        "schema": worker.SERVICE_BINDING_SCHEMA,
        "placement_id": "toy_stage1_guided_prefix",
        "service_manifest_identity_sha256": _digest("service-manifest"),
        "service_plan_identity_sha256": _digest("service-plan"),
        "sealed_holdout_index_sha256": _digest("sealed-index"),
    }
    service_path = root / "service_binding.json"
    service_path.write_bytes(bundle_core.canonical_json_bytes(service_binding))
    return {
        "training": root / "training_graph_input",
        "validation": validation_directory,
        "guidance_npz": guidance_directory / "guidance.npz",
        "guidance_manifest": guidance_directory / "manifest.json",
        "service": service_path,
    }


def test_execute_publishes_bundle_ready_predictions_and_explicit_unavailability(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    paths = _assets(workspace_tmp, monkeypatch)
    output = workspace_tmp / "predictions"
    inventory = worker.execute(
        training_graph_input=paths["training"],
        validation_visible=paths["validation"],
        guidance_npz=paths["guidance_npz"],
        guidance_manifest=paths["guidance_manifest"],
        service_binding=paths["service"],
        output_directory=output,
    )
    assert inventory["schema"] == worker.INVENTORY_SCHEMA
    assert inventory["inventory_published_last"] is True
    assert inventory["laplacian_type"] == worker.core.COLLAPSED_NORMALIZED_LAPLACIAN_TYPE
    budget_count = len(inventory["budget_grid"])
    tikhonov_records = [
        record
        for record in inventory["artifacts"]
        if record["metadata_path"].startswith("train_only_laplacian_tikhonov_")
    ]
    assert len(tikhonov_records) == budget_count
    unavailable_ks = {record["k"] for record in inventory["strict_unavailable"]}
    assert 1 in unavailable_ks
    assert not (output / "strict_graph_bandlimited_least_squares_k00001_seed0.payload.npz").exists()
    with np.load(output / tikhonov_records[0]["payload_path"], allow_pickle=False) as payload:
        assert set(payload.files) == {
            "observation_mask",
            "prediction_original",
            "training_reference_mean_original",
            "true_original",
        }
        assert payload["prediction_original"].shape == (4, 6)
    metadata = json.loads((output / tikhonov_records[0]["metadata_path"]).read_bytes())
    assert metadata["scientific_result"] is True
    assert metadata["model_seed"] == 0
    assert json.loads((output / "inventory.json").read_bytes()) == inventory


def test_default_plan_reads_nothing(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        worker,
        "execute",
        lambda **_kwargs: (_ for _ in ()).throw(AssertionError("plan executed inputs")),
    )
    assert worker.run([]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["action"] == "plan"
    assert plan["input_read"] is False
    assert plan["output_directory"] is None


def test_direct_file_help_resolves_repository_package() -> None:
    completed = subprocess.run(
        [
            sys.executable,
            "-B",
            str(ROOT / "scripts/revision/stage2_train_only_graph_signal_file_worker.py"),
            "--help",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr


def test_run_is_rejected_off_the_execution_nodes_before_input_reads(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(worker.socket, "gethostname", lambda: "analysis-workstation")
    monkeypatch.setattr(
        worker,
        "execute",
        lambda **_kwargs: (_ for _ in ()).throw(AssertionError("off-node run read inputs")),
    )
    common = workspace_tmp / "missing"
    assert (
        worker.main(
            [
                "--training-graph-input",
                str(common / "training_graph_input"),
                "--validation-visible",
                str(common / "validation_visible"),
                "--guidance-npz",
                str(common / "guidance" / "guidance.npz"),
                "--guidance-manifest",
                str(common / "guidance" / "manifest.json"),
                "--service-binding",
                str(common / "service_binding.json"),
                "--output-directory",
                str(workspace_tmp / "output"),
                "--run",
            ]
        )
        == 2
    )
    assert "restricted to node001--node007" in capsys.readouterr().err


def test_laplacian_must_match_guidance_operator(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    paths = _assets(workspace_tmp, monkeypatch)
    guidance = worker.load_guidance(paths["guidance_npz"], paths["guidance_manifest"])
    wrong = sp.eye(6, format="csr", dtype=np.float64)
    wrong_path = workspace_tmp / "wrong.npz"
    sp.save_npz(wrong_path, wrong)
    with pytest.raises(worker.WorkerError, match="differs from the guidance operator"):
        worker.load_normalized_laplacian(wrong_path, guidance=guidance)


def test_guidance_arrays_remain_bound_to_complete_ranking_manifest(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    paths = _assets(workspace_tmp, monkeypatch)
    with np.load(paths["guidance_npz"], allow_pickle=False) as archive:
        arrays = {name: np.array(archive[name], copy=True) for name in archive.files}
    arrays["complete_ranking"][[0, 1]] = arrays["complete_ranking"][[1, 0]]
    arrays["ranked_node_ids"] = arrays["node_ids"][arrays["complete_ranking"]]
    np.savez_compressed(paths["guidance_npz"], **arrays)
    with pytest.raises(worker.WorkerError, match="differs from its manifest"):
        worker.load_guidance(paths["guidance_npz"], paths["guidance_manifest"])


def test_existing_output_is_not_replaced(workspace_tmp: Path) -> None:
    output = workspace_tmp / "already-there"
    output.mkdir()
    sentinel = output / "sentinel.txt"
    sentinel.write_text("keep", encoding="utf-8")
    with pytest.raises(worker.WorkerError, match="already exists"):
        worker.execute(
            training_graph_input=workspace_tmp / "training_graph_input",
            validation_visible=workspace_tmp / "validation_visible",
            guidance_npz=workspace_tmp / "guidance" / "guidance.npz",
            guidance_manifest=workspace_tmp / "guidance" / "manifest.json",
            service_binding=workspace_tmp / "service_binding.json",
            output_directory=output,
        )
    assert sentinel.read_text(encoding="utf-8") == "keep"
