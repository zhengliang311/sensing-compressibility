from __future__ import annotations

import copy
import gc
import json
import shutil
import uuid
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse as sp

from scripts.revision import stage2_simbench_power_l0_boundary_adapter as adapter
from scripts.revision import stage2_simbench_power_l0_multilayer_graph as graph

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def work_path():
    path = REPO_ROOT / "output" / f"test_simbench_graph_{uuid.uuid4().hex}"
    path.mkdir(parents=True)
    try:
        yield path
    finally:
        gc.collect()
        shutil.rmtree(path)


@pytest.fixture()
def small_spec():
    rows = 60
    last = np.datetime64("2016-01-01T00:00:00", "us") + np.timedelta64((rows - 1) * 15, "m")
    return adapter.BoundarySpec(
        scale_id=graph.SCALE_ID,
        simbench_code="1-HVMV-mixed-all-0-sw",
        row_count=rows,
        bus_count=6,
        train_rows=48,
        validation_rows=4,
        future_rows=8,
        sampling_seconds=900,
        first_timestamp="2016-01-01T00:00:00",
        last_timestamp=str(last),
    )


@pytest.fixture()
def cache(small_spec):
    rng = np.random.default_rng(7241)
    innovations = rng.normal(0.0, 1.0, size=(small_spec.row_count, 3))
    latent = np.empty_like(innovations)
    latent[0] = innovations[0]
    for row in range(1, small_spec.row_count):
        latent[row] = 0.72 * latent[row - 1] + innovations[row]
    mixing = np.array(
        [
            [1.0, 0.1, 0.0, 0.8, 0.2, 0.1],
            [0.0, 1.0, 0.2, 0.1, 0.7, 0.2],
            [0.2, 0.0, 1.0, 0.1, 0.2, 0.8],
        ]
    )
    raw = np.ascontiguousarray(1.0 + 0.004 * (latent @ mixing), dtype=np.float64)
    bus_ids = np.arange(500, 506, dtype=np.int64)
    rows = np.arange(6, dtype=np.int64)
    cols = (rows + 1) % 6
    topology = sp.coo_matrix(
        (
            np.ones(12, dtype=np.float64),
            (np.concatenate((rows, cols)), np.concatenate((cols, rows))),
        ),
        shape=(6, 6),
    ).tocsr()
    first = np.datetime64(small_spec.first_timestamp, "us").astype(np.int64)
    dates = (
        first
        + np.arange(small_spec.row_count, dtype=np.int64) * small_spec.sampling_seconds * 1_000_000
    ).astype("datetime64[us]")
    return {
        "X_raw": raw,
        "X": np.ascontiguousarray(raw - raw.mean(axis=0, keepdims=True)),
        "dates": dates,
        "coords": {"bus_id": bus_ids.copy()},
        "bus_ids": bus_ids,
        "W_dist": topology.copy(),
        "W_road": topology.copy(),
        "W_corr": topology.copy(),
        "W_mi": topology.copy(),
        "W_gran": topology.copy(),
        "W_layer5": [topology.copy()],
        "meta": {
            "system": "simbench",
            "scale_id": small_spec.scale_id,
            "simbench_code": small_spec.simbench_code,
            "signal": "voltage_vm_pu",
            "N": small_spec.bus_count,
            "T": small_spec.row_count,
            "sampling": "15min",
            "failed_powerflows": 0,
        },
    }


@pytest.fixture()
def policy():
    return graph.GraphPolicy(
        layer_k=2,
        pearson_screen_k=3,
        mi_neighbors=2,
        granger_lag=1,
        granger_alpha=0.2,
        temporal_min_samples=8,
        roll_forward_block_steps=12,
        shard_count=2,
    )


def _prepared(cache, small_spec, work_path):
    return adapter.prepare_boundary(
        cache,
        source_path=work_path / adapter.SOURCE_RELATIVE_PATH.name,
        spec=small_spec,
    )


def _direct_training(prepared, small_spec, work_path):
    manifest, _validation, _future = adapter.build_manifests(prepared, spec=small_spec)
    return graph.TrainingInput(
        directory=work_path / "unpublished_training_graph_input",
        manifest=manifest,
        bus_ids=prepared.bus_ids,
        center_voltage_pu=prepared.train_center_voltage_pu,
        scale_voltage_pu=prepared.train_scale_voltage_pu,
        voltage_pu=prepared.train_voltage_pu,
        model_input_z=prepared.train_model_input_z,
        timestamps_us=prepared.timestamps_us[: small_spec.train_rows],
        electrical_topology=prepared.physical_topology,
    )


def test_loader_accepts_only_adapter_training_view(cache, small_spec, work_path):
    prepared = _prepared(cache, small_spec, work_path)
    boundary_root = work_path / "boundary"
    adapter.publish_boundary(prepared, output=boundary_root, spec=small_spec)
    training = graph.load_training_input(
        boundary_root / "training_graph_input",
        expected_bus_count=small_spec.bus_count,
        expected_train_rows=small_spec.train_rows,
    )

    np.testing.assert_array_equal(training.model_input_z, prepared.train_model_input_z)
    assert training.manifest["future_observation_identity_included"] is False
    (boundary_root / "training_graph_input/unregistered.npy").write_bytes(b"not admitted")
    with pytest.raises(graph.GraphError, match="inventory"):
        graph.load_training_input(
            boundary_root / "training_graph_input",
            expected_bus_count=small_spec.bus_count,
            expected_train_rows=small_spec.train_rows,
        )


def test_artifacts_use_voltage_semantics_and_publish_inventory_last(
    cache, small_spec, policy, work_path
):
    prepared = _prepared(cache, small_spec, work_path)
    training = _direct_training(prepared, small_spec, work_path)
    deployment = graph.build_graph_artifact(
        training, mode="deployment_all_train", policy=policy, workers=1
    )
    mechanism = graph.build_graph_artifact(
        training, mode="mechanism_roll_forward", policy=policy, workers=1
    )

    np.testing.assert_array_equal(deployment["X_raw"], prepared.train_model_input_z)
    np.testing.assert_array_equal(deployment["graph_fit_indices"], np.arange(48))
    np.testing.assert_array_equal(mechanism["graph_fit_indices"], np.arange(24))
    np.testing.assert_array_equal(mechanism["analysis_indices"], np.arange(24, 48))
    assert set(deployment["meta"]["layer_sha256"]) == {
        "W_electrical",
        "W_corr",
        "W_mi",
        "W_gran",
        "W_layer5",
    }
    scientific_text = json.dumps(
        {
            "signal": deployment["meta"]["signal_preprocessing"],
            "policy": deployment["meta"]["graph_policy"],
        },
        sort_keys=True,
    )
    assert "voltage" in scientific_text
    assert "log1p" not in scientific_text
    assert "traffic" not in scientific_text

    output = work_path / "graphs"
    inventory = graph.publish_graph_bundle(output, [deployment, mechanism])
    assert inventory["expected_artifact_count"] == 2
    assert inventory["completed_artifact_count"] == 2
    assert inventory["failed_modes"] == []
    assert inventory["missing_modes"] == []
    assert (output / "inventory.json").is_file()
    for record in inventory["artifacts"]:
        assert (output / record["path"]).is_file()
    with pytest.raises(graph.GraphError, match="already exists"):
        graph.publish_graph_bundle(output, [deployment, mechanism])


def test_roll_forward_graph_is_independent_of_later_training_values(
    cache, small_spec, policy, work_path
):
    first = _prepared(cache, small_spec, work_path)
    changed_cache = copy.deepcopy(cache)
    changed_cache["X_raw"][24:48] += np.linspace(0.002, 0.018, 24)[:, None]
    changed_cache["X"] = np.ascontiguousarray(
        changed_cache["X_raw"] - changed_cache["X_raw"].mean(axis=0, keepdims=True)
    )
    changed = _prepared(changed_cache, small_spec, work_path)
    original_artifact = graph.build_graph_artifact(
        _direct_training(first, small_spec, work_path),
        mode="mechanism_roll_forward",
        policy=policy,
        workers=1,
    )
    changed_artifact = graph.build_graph_artifact(
        _direct_training(changed, small_spec, work_path),
        mode="mechanism_roll_forward",
        policy=policy,
        workers=1,
    )

    assert (
        original_artifact["meta"]["graph_fit_signal_sha256"]
        == changed_artifact["meta"]["graph_fit_signal_sha256"]
    )
    assert original_artifact["meta"]["layer_sha256"] == changed_artifact["meta"]["layer_sha256"]
    assert not np.array_equal(original_artifact["X_raw"], changed_artifact["X_raw"])
    assert (
        original_artifact["meta"]["graph_identity_sha256"]
        != changed_artifact["meta"]["graph_identity_sha256"]
    )


def test_parallel_dependence_is_identical_to_serial(cache, small_spec, policy, work_path):
    prepared = _prepared(cache, small_spec, work_path)
    training = _direct_training(prepared, small_spec, work_path)
    serial = graph.build_graph_artifact(
        training, mode="deployment_all_train", policy=policy, workers=1
    )
    parallel = graph.build_graph_artifact(
        training, mode="deployment_all_train", policy=policy, workers=2
    )
    assert serial["meta"]["layer_sha256"] == parallel["meta"]["layer_sha256"]
    assert (
        serial["meta"]["graph_identity_sha256"]
        == parallel["meta"]["graph_identity_sha256"]
    )


def test_default_cli_validates_but_does_not_build_or_publish(
    cache,
    small_spec,
    work_path,
    monkeypatch,
    capsys,
):
    prepared = _prepared(cache, small_spec, work_path)
    training = _direct_training(prepared, small_spec, work_path)
    monkeypatch.setattr(graph, "load_training_input", lambda _path: training)

    def forbidden(*_args, **_kwargs):
        raise AssertionError("the default CLI must not build a graph")

    monkeypatch.setattr(graph, "build_graph_artifact", forbidden)
    output = work_path / "must_not_exist"
    assert graph.main(["--training-graph-input", str(training.directory)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["read_only"] is True
    assert result["scientific_computation_performed"] is False
    assert result["write_performed"] is False
    assert not output.exists()
