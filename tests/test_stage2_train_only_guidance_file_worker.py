from __future__ import annotations

import hashlib
import json
import pickle
import shutil
import uuid
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse as sp

from scripts.revision import stage2_actionable_node_bandwidth as actionable
from scripts.revision import stage2_retention_service_validation as service_contract
from scripts.revision import stage2_train_only_guidance_file_worker as worker
from scripts.revision import stage2_train_only_multilayer_v2 as multilayer

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def workspace_tmp() -> Path:
    directory = ROOT / "output" / f"pytest_guidance_worker_{uuid.uuid4().hex}"
    directory.mkdir(parents=True)
    try:
        yield directory
    finally:
        shutil.rmtree(directory)


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _path_adjacency(n_nodes: int) -> sp.csr_matrix:
    rows = np.r_[np.arange(n_nodes - 1), np.arange(1, n_nodes)]
    cols = np.r_[np.arange(1, n_nodes), np.arange(n_nodes - 1)]
    return sp.csr_matrix((np.ones(len(rows)), (rows, cols)), shape=(n_nodes, n_nodes))


def _toy_inputs() -> tuple[dict[str, object], multilayer.TrainingBoundary]:
    node_ids = np.asarray([101, 103, 107, 109], dtype=np.int64)
    target = np.asarray(
        [
            [11.0, 8.0, 5.0, 4.0],
            [12.0, 8.5, 5.3, 4.1],
            [14.0, 9.0, 5.1, 4.4],
            [13.0, 9.2, 5.7, 4.3],
            [15.0, 10.0, 6.0, 4.8],
            [16.0, 10.4, 6.2, 5.0],
            [14.5, 9.8, 5.9, 4.7],
            [13.8, 9.5, 5.6, 4.5],
        ],
        dtype=np.float64,
    )
    mask = np.ones(target.shape, dtype=np.bool_)
    raw = np.log1p(target)
    centered = raw - raw.mean(axis=0, keepdims=True)
    indices = np.arange(len(target), dtype=np.int64)
    location = raw.mean(axis=0, keepdims=True)
    scale = np.ones((1, len(node_ids)), dtype=np.float64)
    graph = _path_adjacency(len(node_ids))
    manifest_file_sha = _digest("training-manifest-file")
    manifest_payload_sha = _digest("training-manifest-payload")
    graph_fingerprint = _digest("toy-deployment-graph")
    artifact: dict[str, object] = {
        "detector_ids": node_ids,
        "X_raw": raw,
        "X": centered,
        "dates": np.arange(len(target)).astype("datetime64[h]"),
        "graph_fit_indices": indices,
        "train_indices": indices,
        "W_road": graph,
        "W_corr": graph.copy(),
        "meta": {
            "graph_contract": actionable.TRAIN_GRAPH_CONTRACT,
            "graph_fingerprint": graph_fingerprint,
            "graph_fit_scope": "training_partition_only",
            "scale_id": "toy_scale",
            "artifact_mode": worker.DEPLOYMENT_ARTIFACT_MODE,
            "detector_ids_sha256": actionable.array_sha256(node_ids),
            "train_index_sha256": actionable.array_sha256(indices),
            "train_signal_sha256": actionable.array_sha256(centered),
            "training_graph_input_manifest_contract": (
                actionable.TRAINING_GRAPH_INPUT_MANIFEST_CONTRACT
            ),
            "training_graph_input_manifest_sha256": manifest_file_sha,
            "training_graph_input_manifest_payload_sha256": manifest_payload_sha,
            "graph_policy": {
                "layer_k": 2,
                "pearson_screen_k": 4,
                "mi_neighbors": 2,
                "granger_lag": 1,
                "granger_alpha": 0.05,
                "layer5_period": "week",
                "layer5_min_samples": 2,
            },
            "observation_preprocessing": {
                "contract": actionable.TRAIN_OBSERVATION_PREPROCESSING_CONTRACT,
                "training_observations_future_independent": True,
                "detector_universe_fit_scope": "training_partition_only",
                "imputation_fit_scope": "training_partition_only",
                "imputation_method": "training_partition_observed_median_log1p",
                "detector_eligibility_policy": {"minimum_training_completeness": 0.7},
                "output_train_model_signal_sha256": actionable.array_sha256(raw),
            },
            "signal_preprocessing": {
                "contract": actionable.TRAIN_SIGNAL_PREPROCESSING_CONTRACT,
                "fit_scope": "training_partition_only",
                "source_signal_key": "X_raw",
                "centering": "subtract_per_node_training_mean",
                "normalization": "none",
                "input_train_signal_sha256": actionable.array_sha256(raw),
                "location_sha256": actionable.array_sha256(location),
                "scale_sha256": actionable.array_sha256(scale),
                "output_train_signal_sha256": actionable.array_sha256(centered),
            },
            "roll_forward": {
                "formal_mechanism_layer_keys": ["W_road", "W_corr"],
            },
        },
    }
    boundary = multilayer.TrainingBoundary(
        directory=Path("training_graph_input"),
        manifest={},
        manifest_file_sha256=manifest_file_sha,
        manifest_payload_sha256=manifest_payload_sha,
        arrays={
            "detector_ids.npy": node_ids,
            "train_target_flow.npy": target,
            "train_observation_mask.npy": mask,
        },
    )
    return artifact, boundary


def test_default_cli_is_a_plan_and_does_not_read_or_compute(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("default plan must not load or compute")

    monkeypatch.setattr(worker, "load_published_graph_artifact", forbidden)
    monkeypatch.setattr(worker.multilayer, "load_training_boundary", forbidden)
    monkeypatch.setattr(worker, "build_train_only_guidance", forbidden)
    output = workspace_tmp / "not_created"
    assert (
        worker.run(
            [
                "--graph-artifact",
                str(workspace_tmp / "graph.pkl"),
                "--training-graph-input",
                str(workspace_tmp / "training_graph_input"),
                "--output-directory",
                str(output),
            ]
        )
        == 0
    )
    plan = json.loads(capsys.readouterr().out)
    assert plan["action"] == "plan"
    assert plan["eigensolver"] == "dense_symmetric"
    assert not output.exists()


def test_published_graph_loader_uses_existing_validator_and_requires_deployment_mode(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    artifact_path = workspace_tmp / "graph.pkl"
    artifact = {"meta": {"artifact_mode": worker.DEPLOYMENT_ARTIFACT_MODE}}
    artifact_path.write_bytes(pickle.dumps(artifact))
    observed: list[object] = []
    monkeypatch.setattr(
        worker.multilayer,
        "validate_graph_artifact",
        lambda value: observed.append(value),
    )
    assert worker.load_published_graph_artifact(artifact_path) == artifact
    assert observed == [artifact]

    artifact_path.unlink()
    artifact_path.write_bytes(pickle.dumps({"meta": {"artifact_mode": "mechanism_w1_to_w2"}}))
    with pytest.raises(worker.GuidanceError, match="deployment_all_train"):
        worker.load_published_graph_artifact(artifact_path)


def test_build_and_publish_compact_decoder_ready_guidance(
    workspace_tmp: Path,
) -> None:
    artifact, boundary = _toy_inputs()
    bundle = worker.build_train_only_guidance(
        artifact,
        boundary,
        epsilon=0.20,
        mandatory_detector_ids=[101],
    )
    assert bundle.low_frequency_basis.shape == (4, bundle.K_op)
    assert bundle.low_frequency_basis.dtype == np.float64
    assert bundle.complete_ranking.dtype == np.int64
    assert bundle.complete_ranking[0] == 0
    assert np.array_equal(bundle.ranked_node_ids, bundle.node_ids[bundle.complete_ranking])
    assert bundle.deployable_capacity == 4
    identities = bundle.manifest["detector_placement"]["ranking_manifest"]["identities"]
    assert identities["node_order_sha256"] == artifact["meta"]["detector_ids_sha256"]
    assert identities["training_partition_sha256"] == service_contract.index_sha256(
        np.arange(8, dtype=np.int64), domain="training_indices_v2"
    )
    assert (
        identities["actionable_bandwidth_sha256"]
        == bundle.manifest["actionable_bandwidth"]["identity_sha256"]
    )
    evidence = bundle.manifest["actionable_bandwidth"]["spectral_boundary_evidence"]
    assert evidence["low_frequency_mode_count"] == bundle.K_op
    assert evidence["count_method"] == "complete_symmetric_eigensolve"
    assert evidence["spectrum_complete"] is True
    assert evidence["low_frequency_prefix_certified"] is True
    assert evidence["cutoff_eigenvalue"] >= 0.0
    if bundle.K_op < len(bundle.node_ids):
        assert evidence["next_eigenvalue"] >= evidence["cutoff_eigenvalue"]

    output = workspace_tmp / "guidance_output"
    published = worker.publish_guidance_exclusive(output, bundle)
    assert published.guidance.name == worker.GUIDANCE_FILENAME
    assert published.ranking.name == worker.RANKING_FILENAME
    assert published.normalized_laplacian.name == worker.NORMALIZED_LAPLACIAN_FILENAME
    assert published.manifest.name == worker.MANIFEST_FILENAME
    with np.load(published.guidance, allow_pickle=False) as saved:
        assert set(saved.files) == {
            "node_ids",
            "low_frequency_basis",
            "complete_ranking",
            "ranked_node_ids",
            "K_op",
            "deployable_capacity",
        }
        assert saved["node_ids"].dtype == np.int64
        assert saved["low_frequency_basis"].dtype == np.float64
        assert saved["complete_ranking"].dtype == np.int64
        assert saved["K_op"].shape == ()
        assert int(saved["K_op"]) == bundle.K_op
        assert int(saved["deployable_capacity"]) == bundle.deployable_capacity
        assert np.array_equal(saved["complete_ranking"], bundle.complete_ranking)
    assert np.array_equal(np.load(published.ranking, allow_pickle=False), bundle.complete_ranking)
    saved_laplacian = sp.load_npz(published.normalized_laplacian)
    assert np.array_equal(saved_laplacian.toarray(), bundle.normalized_laplacian.toarray())
    assert (
        actionable.sparse_matrix_sha256(saved_laplacian)
        == bundle.manifest["actionable_bandwidth"]["operator_sha256"]
    )
    loaded_manifest = json.loads(published.manifest.read_text(encoding="utf-8"))
    assert loaded_manifest == bundle.manifest

    with pytest.raises(worker.GuidanceError, match="already exists"):
        worker.publish_guidance_exclusive(output, bundle)


def test_complete_guidance_uses_dense_psd_audit_for_the_full_node_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    artifact, boundary = _toy_inputs()
    original_analysis = actionable.analyze_actionable_node_bandwidth
    original_audit = actionable.audit_node_laplacian
    observed: list[tuple[str, int]] = []
    observed_audit_limits: list[int] = []

    def capture(*args: object, **kwargs: object) -> actionable.ActionableBandwidthResult:
        observed.append((str(kwargs["solver"]), int(kwargs["dense_limit"])))
        return original_analysis(*args, **kwargs)

    def capture_audit(operator: object, **kwargs: object) -> actionable.OperatorAudit:
        observed_audit_limits.append(int(kwargs.get("dense_limit", 512)))
        return original_audit(operator, **kwargs)

    monkeypatch.setattr(worker.actionable, "analyze_actionable_node_bandwidth", capture)
    monkeypatch.setattr(worker.actionable, "audit_node_laplacian", capture_audit)
    worker.build_train_only_guidance(artifact, boundary, epsilon=0.20)
    assert observed == [("dense", len(artifact["detector_ids"]))]
    assert observed_audit_limits
    assert set(observed_audit_limits) == {len(artifact["detector_ids"])}


def test_detector_policy_is_expressed_in_real_detector_ids() -> None:
    artifact, boundary = _toy_inputs()
    bundle = worker.build_train_only_guidance(
        artifact,
        boundary,
        epsilon=0.50,
        reserved_detector_ids=[109],
    )
    assert bundle.complete_ranking[-1] == 3
    assert bundle.ranked_node_ids[-1] == 109
    assert bundle.deployable_capacity == 3
    with pytest.raises(worker.GuidanceError, match="outside the graph node set"):
        worker.build_train_only_guidance(
            artifact,
            boundary,
            epsilon=0.50,
            reserved_detector_ids=[999],
        )


def test_bundle_rejects_inconsistent_decoder_coordinates() -> None:
    with pytest.raises(worker.GuidanceError, match="ranked_node_ids"):
        worker.GuidanceBundle(
            node_ids=np.asarray([101, 103], dtype=np.int64),
            low_frequency_basis=np.asarray([[1.0], [0.0]], dtype=np.float64),
            complete_ranking=np.asarray([1, 0], dtype=np.int64),
            ranked_node_ids=np.asarray([101, 103], dtype=np.int64),
            K_op=1,
            deployable_capacity=2,
            normalized_laplacian=sp.eye(2, format="csr", dtype=np.float64),
            manifest={"schema": worker.SCHEMA},
        )
