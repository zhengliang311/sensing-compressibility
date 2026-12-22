"""New synthetic checks for the chronological mechanism analysis only."""

from __future__ import annotations

import io
import json
import pickle
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import scipy.sparse as sp

from scripts.revision import stage2_roll_forward_mechanism as worker


def _operator(n: int = 5):
    rows = np.r_[np.arange(n - 1), np.arange(1, n)]
    cols = np.r_[np.arange(1, n), np.arange(n - 1)]
    adjacency = sp.csr_matrix((np.ones(rows.size), (rows, cols)), shape=(n, n))
    return worker.spectral.normalized_laplacian(adjacency, audit_dense_limit=n)


def test_held_data_never_reselects_fit_bandwidth():
    operator = _operator()
    _, vectors = np.linalg.eigh(operator.toarray())
    time = np.asarray([-2.0, -1.0, 1.0, 2.0])[:, None]
    fit = np.ascontiguousarray(time * vectors[:, 1] + 3.0)
    high = np.ascontiguousarray(time * vectors[:, -1] + 1000.0)
    low = np.ascontiguousarray(time * vectors[:, 1] - 45.0)
    adverse = worker.analyze_mechanism(operator, fit, high)
    stable = worker.analyze_mechanism(operator, fit, low)
    assert adverse["fit_K_op"] == stable["fit_K_op"] == 2
    assert adverse["held_captured_fraction_at_fit_K"] < 1e-20
    assert adverse["held_meets_energy_target_at_fit_K"] is False
    assert stable["held_captured_fraction_at_fit_K"] == pytest.approx(1.0)
    assert stable["held_meets_energy_target_at_fit_K"] is True
    assert adverse["fit_captured_energy_fraction"] == stable["fit_captured_energy_fraction"]
    assert adverse["validation_observations_read"] is False
    assert adverse["future_observations_read"] is False
    assert "held_K_op" not in adverse


def test_degenerate_eigenspace_is_not_split_and_zero_held_energy_rejected():
    operator = sp.csr_matrix((3, 3), dtype=np.float64)
    signal = np.asarray([[1.0, 2.0, 3.0], [3.0, 1.0, 4.0], [2.0, 4.0, 1.0]])
    result = worker.analyze_mechanism(operator, signal, signal[::-1])
    assert result["certified_block_ends"] == [3]
    assert result["fit_K_op"] == 3
    assert result["held_captured_fraction_at_fit_K"] == 1.0
    with pytest.raises(worker.MechanismError, match="zero or invalid centered energy"):
        worker.analyze_mechanism(operator, signal, np.ones((2, 3)))


def test_pems_adapter_reuses_earlier_imputation_and_four_formal_layers(monkeypatch):
    target = np.asarray([[1.0, 3.0], [3.0, 5.0], [999.0, 7.0], [7.0, 9.0]])
    mask = np.ones(target.shape, dtype=bool)
    mask[2, 0] = False
    fit_rows, held_rows = np.arange(2), np.arange(2, 4)
    fit, medians = worker.pems_graph._filled_log_signal(target, mask, fit_rows, fit_rows)
    held, _ = worker.pems_graph._filled_log_signal(target, mask, fit_rows, held_rows)
    boundary = SimpleNamespace(
        manifest_file_sha256="a" * 64,
        manifest_payload_sha256="b" * 64,
        arrays={
            "detector_ids.npy": np.asarray([11, 22]),
            "train_target_flow.npy": target,
            "train_observation_mask.npy": mask,
        },
    )
    keys = ["W_road", "W_corr", "W_mi", "W_gran"]
    artifact = {
        "detector_ids": np.asarray([11, 22]),
        "graph_fit_indices": fit_rows,
        "train_indices": held_rows,
        "X_raw": held,
        "meta": {
            "artifact_mode": "mechanism_w1_to_w2",
            "graph_fingerprint": "c" * 64,
            "training_graph_input_manifest_sha256": "a" * 64,
            "training_graph_input_manifest_payload_sha256": "b" * 64,
            "roll_forward": {"formal_mechanism_layer_keys": keys},
            "identity_payload": {"graph_fit_signal_sha256": worker.spectral.array_sha256(fit)},
        },
    }

    def collapse(_artifact, *, layer_keys, audit_dense_limit):
        assert list(layer_keys) == keys
        assert audit_dense_limit == 2
        return SimpleNamespace(operator=_operator(2))

    monkeypatch.setattr(worker.spectral, "collapsed_node_laplacian_from_artifact", collapse)
    inputs = worker.pems_inputs(artifact, boundary)
    assert inputs.provenance["training_manifest_identity_kind"] == "payload_sha256"
    assert inputs.provenance["training_manifest_identity_sha256"] == "b" * 64
    assert inputs.held_signal[0, 0] == medians[0]
    np.testing.assert_array_equal(inputs.fit_signal, fit)
    assert inputs.provenance["node_universe"] == "conditional_on_both_training_weeks_eligibility"
    artifact["meta"]["artifact_mode"] = "deployment_all_train"
    with pytest.raises(worker.MechanismError, match="mechanism graph"):
        worker.pems_inputs(artifact, boundary)


def test_simbench_adapter_checks_earlier_voltage_scale_and_held_reproduction(monkeypatch):
    voltage = np.asarray([[0.98, 1.0], [1.02, 1.04], [0.99, 1.03], [1.01, 1.02]])
    fit_rows, held_rows = np.arange(2), np.arange(2, 4)
    center, scale = voltage[:2].mean(axis=0), voltage[:2].std(axis=0)
    fit = np.ascontiguousarray((voltage[:2] - center) / scale)
    held = np.ascontiguousarray((voltage[2:] - center) / scale)
    timestamps = np.arange(4, dtype=np.int64) * 900_000_000
    training = SimpleNamespace(
        manifest={"manifest_sha256": "a" * 64},
        bus_ids=np.asarray([5, 7]),
        voltage_pu=voltage,
        timestamps_us=timestamps,
    )
    artifact = {
        "bus_ids": training.bus_ids,
        "graph_fit_indices": fit_rows,
        "analysis_indices": held_rows,
        "graph_fit_center_voltage_pu": center,
        "graph_fit_scale_voltage_pu": scale,
        "X_raw": held,
        "dates": timestamps[held_rows].astype("datetime64[us]"),
        "meta": {
            "artifact_mode": "mechanism_roll_forward",
            "graph_identity_sha256": "b" * 64,
            "training_graph_input_manifest_sha256": "a" * 64,
            "graph_fit_signal_sha256": worker.spectral.array_sha256(fit),
        },
    }
    monkeypatch.setattr(
        worker.sim_guidance,
        "_collapsed_normalized_laplacian",
        lambda _artifact: (SimpleNamespace(operator=_operator(2)), ()),
    )
    inputs = worker.simbench_inputs(artifact, training)
    np.testing.assert_array_equal(inputs.fit_signal, fit)
    np.testing.assert_array_equal(inputs.held_signal, held)
    artifact["graph_fit_scale_voltage_pu"] = voltage.std(axis=0)
    with pytest.raises(worker.MechanismError, match="earlier block"):
        worker.simbench_inputs(artifact, training)


def test_plan_does_not_read_inputs_or_create_output(tmp_path, monkeypatch, capsys):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("plan must not load a graph or scientific inputs")

    monkeypatch.setattr(worker, "load_bound_inputs", forbidden)
    monkeypatch.setattr(Path, "read_text", forbidden)
    output = tmp_path / "not_created"
    assert (
        worker.run(
            ["--binding-json", str(tmp_path / "missing.json"), "--output-directory", str(output)]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["action"] == "plan"
    assert not output.exists()


def test_exclusive_output_prevents_scheduler_replay(tmp_path, monkeypatch):
    binding = {
        "schema": worker.BINDING_SCHEMA,
        "scale_id": worker.sim_graph.SCALE_ID,
        "graph_artifact": str(tmp_path / "existing_graph.pkl"),
        "training_graph_input": str(tmp_path / "training_graph_input"),
        "graph_identity_sha256": "a" * 64,
        "training_manifest_identity_kind": "manifest_sha256",
        "training_manifest_identity_sha256": "b" * 64,
        "fit_rows": [0, 4],
        "held_rows": [4, 8],
        "epsilon": 0.05,
    }
    binding_path = tmp_path / "binding.json"
    binding_path.write_text(json.dumps(binding), encoding="utf-8")
    monkeypatch.setattr(worker.socket, "gethostname", lambda: "node002")
    monkeypatch.setattr(worker.os, "getuid", lambda: 1004, raising=False)
    monkeypatch.setattr(worker.os, "getgid", lambda: 1008, raising=False)
    operator = _operator(3)
    signal = np.asarray([[1.0, 2.0, 3.0], [3.0, 1.0, 4.0], [2.0, 4.0, 1.0]])
    loads = []

    def load(_binding):
        loads.append(1)
        return worker.MechanismInputs(operator, signal, signal[::-1], binding)

    monkeypatch.setattr(worker, "load_bound_inputs", load)
    output = tmp_path / "result"
    argv = ["--binding-json", str(binding_path), "--output-directory", str(output), "--run"]
    assert worker.run(argv) == 0
    first = (output / "result.json").read_bytes()
    with pytest.raises(FileExistsError):
        worker.run(argv)
    assert len(loads) == 1
    assert (output / "result.json").read_bytes() == first


def test_wrong_graph_binding_stops_before_training_arrays(monkeypatch):
    graph_path = Path.cwd() / "synthetic_graph.pkl"
    monkeypatch.setattr(
        Path,
        "open",
        lambda *_args, **_kwargs: io.BytesIO(
            pickle.dumps({"meta": {"graph_identity_sha256": "c" * 64}})
        ),
    )
    binding = {
        "schema": worker.BINDING_SCHEMA,
        "scale_id": worker.sim_graph.SCALE_ID,
        "graph_artifact": str(graph_path),
        "training_graph_input": str(Path.cwd() / "training_graph_input"),
        "graph_identity_sha256": "a" * 64,
        "training_manifest_identity_kind": "manifest_sha256",
        "training_manifest_identity_sha256": "b" * 64,
        "fit_rows": [0, 4],
        "held_rows": [4, 8],
        "epsilon": 0.05,
    }

    def forbidden(*_args, **_kwargs):
        raise AssertionError("a mismatched graph must not open training arrays")

    monkeypatch.setattr(worker.sim_graph, "load_training_input", forbidden)
    with pytest.raises(worker.MechanismError, match="graph identity differs"):
        worker.load_bound_inputs(binding)


def test_pems_filename_binding_does_not_invent_full_identity():
    prefix = "b9baf1dc66c32c7d"
    binding = {
        "schema": worker.BINDING_SCHEMA,
        "scale_id": worker.pems_graph.SCALE_ID,
        "graph_artifact": str(
            Path.cwd() / f"{worker.pems_graph.SCALE_ID}__mechanism_w1_to_w2__{prefix}.pkl"
        ),
        "training_graph_input": str(Path.cwd() / "training_graph_input"),
        "graph_identity_prefix": prefix,
        "training_manifest_identity_kind": "payload_sha256",
        "training_manifest_identity_sha256": "b" * 64,
        "fit_rows": [0, 2016],
        "held_rows": [2016, 4032],
        "epsilon": 0.05,
    }
    worker._validate_binding(binding)
    assert "graph_identity_sha256" not in binding
    binding["graph_identity_prefix"] = "a" * 16
    with pytest.raises(worker.MechanismError, match="exact observed mechanism filename"):
        worker._validate_binding(binding)
    binding["graph_identity_prefix"] = prefix
    binding["training_manifest_identity_kind"] = "manifest_sha256"
    with pytest.raises(worker.MechanismError, match="identity kind payload_sha256"):
        worker._validate_binding(binding)


def test_pems_payload_identity_retains_graph_wholefile_and_payload_join():
    boundary = SimpleNamespace(
        manifest_file_sha256="a" * 64,
        manifest_payload_sha256="b" * 64,
        arrays={"detector_ids.npy": np.asarray([11, 22])},
    )
    artifact = {
        "detector_ids": np.asarray([11, 22]),
        "meta": {
            "training_graph_input_manifest_sha256": "c" * 64,
            "training_graph_input_manifest_payload_sha256": "b" * 64,
        },
    }
    with pytest.raises(worker.pems_guidance.GuidanceError, match="different manifests"):
        worker.pems_guidance._training_signal_from_boundary(boundary, artifact)
    artifact["meta"]["training_graph_input_manifest_sha256"] = "a" * 64
    artifact["meta"]["training_graph_input_manifest_payload_sha256"] = "d" * 64
    with pytest.raises(worker.pems_guidance.GuidanceError, match="payload identities differ"):
        worker.pems_guidance._training_signal_from_boundary(boundary, artifact)
