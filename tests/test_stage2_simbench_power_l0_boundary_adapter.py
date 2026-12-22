from __future__ import annotations

import copy
import importlib.util
import json
import pickle
import shutil
import sys
import uuid
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse as sp

MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "scripts/revision/stage2_simbench_power_l0_boundary_adapter.py"
)
SPEC = importlib.util.spec_from_file_location("stage2_simbench_l0_boundary_test", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
adapter = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = adapter
SPEC.loader.exec_module(adapter)


@pytest.fixture()
def work_path():
    path = MODULE_PATH.parents[2] / "output" / f"test_simbench_boundary_{uuid.uuid4().hex}"
    path.mkdir(parents=True)
    try:
        yield path
    finally:
        shutil.rmtree(path)


@pytest.fixture()
def small_spec():
    return adapter.BoundarySpec(
        scale_id="simbench_power_L0",
        simbench_code="1-HVMV-mixed-all-0-sw",
        row_count=10,
        bus_count=4,
        train_rows=6,
        validation_rows=1,
        future_rows=3,
        sampling_seconds=900,
        first_timestamp="2016-01-01T00:00:00",
        last_timestamp="2016-01-01T02:15:00",
    )


@pytest.fixture()
def cache(small_spec):
    rows = np.arange(small_spec.row_count, dtype=np.float64)[:, None]
    columns = np.arange(small_spec.bus_count, dtype=np.float64)[None, :]
    raw = np.ascontiguousarray(0.98 + rows * 0.001 + columns * 0.0001)
    bus_ids = np.arange(100, 100 + small_spec.bus_count, dtype=np.int64)
    edges = np.array(
        [
            [0.0, 1.0, 0.0, 1.0],
            [1.0, 0.0, 1.0, 0.0],
            [0.0, 1.0, 0.0, 1.0],
            [1.0, 0.0, 1.0, 0.0],
        ],
        dtype=np.float64,
    )
    topology = sp.csr_matrix(edges)
    dates = np.arange(
        np.datetime64(small_spec.first_timestamp, "us").astype(np.int64),
        np.datetime64(small_spec.last_timestamp, "us").astype(np.int64) + 1,
        small_spec.sampling_seconds * 1_000_000,
        dtype=np.int64,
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


def _prepare(cache, small_spec, work_path):
    source = work_path / adapter.SOURCE_RELATIVE_PATH.name
    return adapter.prepare_boundary(cache, source_path=source, spec=small_spec)


def test_prepare_uses_fixed_chronology_and_training_only_statistics(cache, small_spec, work_path):
    prepared = _prepare(cache, small_spec, work_path)
    expected_train = cache["X_raw"][: small_spec.train_rows]
    expected_center = expected_train.mean(axis=0)
    expected_scale = np.maximum(expected_train.std(axis=0, ddof=0), 1e-6)

    assert prepared.train_voltage_pu.shape == (6, 4)
    assert prepared.validation_voltage_pu.shape == (1, 4)
    assert prepared.future_voltage_pu.shape == (3, 4)
    np.testing.assert_array_equal(prepared.train_center_voltage_pu, expected_center)
    np.testing.assert_array_equal(prepared.train_scale_voltage_pu, expected_scale)
    np.testing.assert_allclose(
        prepared.validation_model_input_z,
        (cache["X_raw"][6:7] - expected_center) / expected_scale,
    )


def test_future_values_cannot_change_training_or_validation_manifest(cache, small_spec, work_path):
    prepared = _prepare(cache, small_spec, work_path)
    training, validation, future = adapter.build_manifests(prepared, spec=small_spec)

    changed = copy.deepcopy(cache)
    changed["X_raw"][small_spec.validation_stop :] += 0.25
    changed["X"] = np.ascontiguousarray(
        changed["X_raw"] - changed["X_raw"].mean(axis=0, keepdims=True)
    )
    changed_prepared = _prepare(changed, small_spec, work_path)
    changed_training, changed_validation, changed_future = adapter.build_manifests(
        changed_prepared, spec=small_spec
    )

    assert changed_training == training
    assert changed_validation == validation
    assert changed_future["manifest_sha256"] != future["manifest_sha256"]


@pytest.mark.parametrize("failure", ["failed_powerflow", "nonfinite_voltage"])
def test_invalid_formal_cache_is_rejected(cache, small_spec, work_path, failure):
    if failure == "failed_powerflow":
        cache["meta"]["failed_powerflows"] = 1
    else:
        cache["X_raw"][0, 0] = np.nan

    with pytest.raises(adapter.BoundaryError):
        _prepare(cache, small_spec, work_path)


def test_registered_pickle_loader_checks_filename_and_schema(cache, small_spec, work_path):
    source = work_path / adapter.SOURCE_RELATIVE_PATH.name
    with source.open("wb") as handle:
        pickle.dump(cache, handle, protocol=pickle.HIGHEST_PROTOCOL)

    prepared = adapter.load_boundary(source, spec=small_spec)
    assert prepared.bus_ids.tolist() == [100, 101, 102, 103]

    wrong_name = work_path / "copy.pkl"
    wrong_name.write_bytes(source.read_bytes())
    with pytest.raises(adapter.BoundaryError, match="filename"):
        adapter.load_boundary(wrong_name, spec=small_spec)


def test_publication_is_non_overwriting_and_complete_is_last_marker(cache, small_spec, work_path):
    prepared = _prepare(cache, small_spec, work_path)
    output = work_path / "formal_boundary"
    complete = adapter.publish_boundary(prepared, output=output, spec=small_spec)

    assert complete["complete_manifest_published_last"] is True
    assert (output / "complete.json").is_file()
    training = json.loads((output / "training_graph_input/manifest.json").read_text())
    validation = json.loads((output / "validation_visible/manifest.json").read_text())
    future = json.loads((output / "sealed_future_preparatory/manifest.json").read_text())
    assert training["full_window_centered_X_used"] is False
    assert training["full_window_data_driven_graph_layers_used"] == []
    assert validation["training_graph_input_manifest_sha256"] == training["manifest_sha256"]
    assert future["training_graph_input_manifest_sha256"] == training["manifest_sha256"]
    np.testing.assert_array_equal(
        np.load(output / "validation_visible/validation_voltage_pu.npy"),
        prepared.validation_voltage_pu,
    )
    assert sp.load_npz(output / "training_graph_input/physical_topology.npz").shape == (
        4,
        4,
    )

    with pytest.raises(adapter.BoundaryError, match="already exists"):
        adapter.publish_boundary(prepared, output=output, spec=small_spec)
