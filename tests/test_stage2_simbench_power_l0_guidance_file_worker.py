from __future__ import annotations

import copy
import hashlib
import pickle
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse as sp

from scripts.revision import stage2_actionable_node_bandwidth as actionable
from scripts.revision import stage2_retention_service_validation as service_contract
from scripts.revision import stage2_simbench_power_l0_guidance_file_worker as worker
from scripts.revision import stage2_simbench_power_l0_multilayer_graph as graph
from scripts.revision import stage2_train_only_guidance_file_worker as pems_worker

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_direct_file_cli_help_imports_from_repo_root() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            str(REPO_ROOT / "scripts/revision/stage2_simbench_power_l0_guidance_file_worker.py"),
            "--help",
        ],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "usage:" in result.stdout


@pytest.fixture()
def work_path():
    path = REPO_ROOT / "output" / f"test_simbench_guidance_{uuid.uuid4().hex}"
    path.mkdir(parents=True)
    try:
        yield path
    finally:
        shutil.rmtree(path)


@pytest.fixture(scope="module")
def synthetic_inputs():
    rng = np.random.default_rng(2037)
    row_count = 48
    node_count = 6
    innovations = rng.normal(size=(row_count, 3))
    latent = np.empty_like(innovations)
    latent[0] = innovations[0]
    for row in range(1, row_count):
        latent[row] = 0.65 * latent[row - 1] + innovations[row]
    mixing = np.asarray(
        [
            [1.0, 0.2, 0.0, 0.7, 0.1, 0.3],
            [0.0, 1.0, 0.2, 0.1, 0.8, 0.2],
            [0.2, 0.0, 1.0, 0.3, 0.1, 0.8],
        ],
        dtype=np.float64,
    )
    voltage = np.ascontiguousarray(1.0 + 0.004 * (latent @ mixing))
    center = voltage.mean(axis=0)
    scale = np.maximum(voltage.std(axis=0, ddof=0), 1e-6)
    model_input = np.ascontiguousarray((voltage - center[None, :]) / scale[None, :])
    bus_ids = np.arange(700, 700 + node_count, dtype=np.int64)
    rows = np.arange(node_count, dtype=np.int64)
    cols = (rows + 1) % node_count
    topology = sp.coo_matrix(
        (
            np.ones(2 * node_count, dtype=np.float64),
            (np.r_[rows, cols], np.r_[cols, rows]),
        ),
        shape=(node_count, node_count),
    ).tocsr()
    first = np.datetime64("2016-01-01T00:00:00", "us").astype(np.int64)
    timestamps = (first + np.arange(row_count, dtype=np.int64) * 900_000_000).astype(np.int64)
    training = graph.TrainingInput(
        directory=Path("training_graph_input"),
        manifest={"manifest_sha256": hashlib.sha256(b"synthetic-training-input").hexdigest()},
        bus_ids=bus_ids,
        center_voltage_pu=np.ascontiguousarray(center),
        scale_voltage_pu=np.ascontiguousarray(scale),
        voltage_pu=voltage,
        model_input_z=model_input,
        timestamps_us=timestamps,
        electrical_topology=topology,
    )
    policy = graph.GraphPolicy(
        layer_k=2,
        pearson_screen_k=3,
        mi_neighbors=2,
        granger_lag=1,
        granger_alpha=0.2,
        temporal_min_samples=8,
        roll_forward_block_steps=12,
        shard_count=2,
    )
    return training, policy


@pytest.fixture(scope="module")
def deployment_artifact(synthetic_inputs):
    training, policy = synthetic_inputs
    return graph.build_graph_artifact(
        training,
        mode=worker.DEPLOYMENT_MODE,
        policy=policy,
        workers=1,
    )


@pytest.fixture(scope="module")
def mechanism_artifact(synthetic_inputs):
    training, policy = synthetic_inputs
    return graph.build_graph_artifact(
        training,
        mode=worker.MECHANISM_MODE,
        policy=policy,
        workers=1,
    )


def test_default_command_is_no_write_plan(deployment_artifact, work_path, monkeypatch, capsys):
    graph_path = work_path / "graph.pkl"
    output = work_path / "not_created"

    def forbidden(*_args, **_kwargs):
        raise AssertionError("plan mode must not read or compute")

    monkeypatch.setattr(worker, "load_published_graph_artifact", forbidden)
    monkeypatch.setattr(worker, "build_deployment_guidance", forbidden)
    assert (
        worker.run(
            [
                "--graph-artifact",
                str(graph_path),
                "--output-directory",
                str(output),
            ]
        )
        == 0
    )
    plan = worker.json.loads(capsys.readouterr().out)
    assert plan["action"] == "plan"
    assert plan["eigensolver"] == "complete_dense_symmetric"
    assert not output.exists()


def test_specialized_loader_accepts_simbench_that_pems_loader_rejects(
    deployment_artifact, work_path
):
    path = work_path / "simbench_deployment.pkl"
    path.write_bytes(pickle.dumps(deployment_artifact, protocol=pickle.HIGHEST_PROTOCOL))

    loaded = worker.load_published_graph_artifact(path)
    assert (
        loaded["meta"]["graph_identity_sha256"]
        == deployment_artifact["meta"]["graph_identity_sha256"]
    )
    with pytest.raises(pems_worker.GuidanceError, match="scientific contract"):
        pems_worker.load_published_graph_artifact(path)


def test_dense_limit_reaches_every_psd_and_spectral_audit(deployment_artifact, monkeypatch):
    node_count = len(deployment_artifact["bus_ids"])
    observed: dict[str, list[object]] = {
        "normalized": [],
        "collapse": [],
        "basis": [],
        "curve": [],
    }
    original_normalized = actionable.normalized_laplacian
    original_collapse = actionable.collapse_node_laplacians
    original_basis = actionable.compute_low_frequency_basis
    original_curve = actionable.spectral_energy_curve

    def normalized(*args, **kwargs):
        observed["normalized"].append(kwargs["audit_dense_limit"])
        return original_normalized(*args, **kwargs)

    def collapse(*args, **kwargs):
        observed["collapse"].append(kwargs["audit_dense_limit"])
        return original_collapse(*args, **kwargs)

    def basis(*args, **kwargs):
        observed["basis"].append((kwargs["solver"], kwargs["dense_limit"]))
        return original_basis(*args, **kwargs)

    def curve(*args, **kwargs):
        observed["curve"].append(kwargs["audit_dense_limit"])
        return original_curve(*args, **kwargs)

    monkeypatch.setattr(worker.actionable, "normalized_laplacian", normalized)
    monkeypatch.setattr(worker.actionable, "collapse_node_laplacians", collapse)
    monkeypatch.setattr(worker.actionable, "compute_low_frequency_basis", basis)
    monkeypatch.setattr(worker.actionable, "spectral_energy_curve", curve)
    bundle = worker.build_deployment_guidance(deployment_artifact)

    assert observed["normalized"] == [node_count] * len(worker.LAYER_KEYS)
    assert observed["collapse"] == [node_count]
    assert observed["basis"] == [("dense", node_count)]
    assert observed["curve"] == [node_count]
    assert bundle.eigenvalues.shape == (node_count,)
    assert bundle.K_op >= 1
    identities = bundle.manifest["detector_placement"]["ranking_manifest"]["identities"]
    assert identities["training_partition_sha256"] == service_contract.index_sha256(
        deployment_artifact["analysis_indices"],
        domain="training_indices_v2",
    )


def test_guidance_is_training_only_and_rejects_added_protected_payload(
    deployment_artifact, work_path
):
    bundle = worker.build_deployment_guidance(deployment_artifact)

    def keys(value):
        if isinstance(value, dict):
            for key, item in value.items():
                yield str(key).casefold()
                yield from keys(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                yield from keys(item)

    assert not any(
        token in key
        for key in keys(bundle.manifest)
        for token in ("future", "validation", "holdout", "test")
    )
    leaked = copy.deepcopy(deployment_artifact)
    leaked["future_voltage_pu"] = np.ones((2, len(leaked["bus_ids"])))
    path = work_path / "leaked.pkl"
    path.write_bytes(pickle.dumps(leaked, protocol=pickle.HIGHEST_PROTOCOL))
    with pytest.raises(worker.GuidanceError, match="scientific contract"):
        worker.load_published_graph_artifact(path)


def test_publish_is_complete_and_non_overwriting(deployment_artifact, work_path):
    bundle = worker.build_deployment_guidance(deployment_artifact)
    output = work_path / "guidance"
    published = worker.publish_guidance_exclusive(output, bundle)

    assert published.manifest.name == worker.MANIFEST_FILENAME
    assert {child.name for child in output.iterdir()} == {
        worker.GUIDANCE_FILENAME,
        worker.RANKING_FILENAME,
        worker.NORMALIZED_LAPLACIAN_FILENAME,
        worker.MANIFEST_FILENAME,
    }
    with np.load(published.guidance, allow_pickle=False) as payload:
        assert payload["bus_ids"].dtype == np.int64
        assert payload["low_frequency_basis"].shape == (
            len(bundle.bus_ids),
            bundle.K_op,
        )
        assert np.array_equal(payload["complete_ranking"], bundle.complete_ranking)
    assert np.array_equal(np.load(published.ranking, allow_pickle=False), bundle.complete_ranking)
    assert (
        actionable.sparse_matrix_sha256(sp.load_npz(published.normalized_laplacian))
        == (bundle.manifest["spectral_analysis"]["operator_sha256"])
    )
    with pytest.raises(worker.GuidanceError, match="already exists"):
        worker.publish_guidance_exclusive(output, bundle)


def test_mechanism_graph_is_spectral_only(mechanism_artifact):
    analysis = worker.analyze_simbench_spectrum(mechanism_artifact)
    assert analysis.basis.spectrum_complete is True
    with pytest.raises(worker.GuidanceError, match="deployment_all_train"):
        worker.build_deployment_guidance(mechanism_artifact)
