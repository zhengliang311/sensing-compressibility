"""Only tiny synthetic byte-conversion contracts, never scientific data or fitting."""

import ast
import io
import json
from pathlib import Path

import numpy as np
import pytest

from scripts.revision import stage2_sample_lmmse_fitted_state_20261008 as converter
from scripts.revision import stage2_train_only_sample_lmmse_validation as core


def synthetic_fit(**changes):
    fields = {
        "mean_z": np.array([0.125, -0.25], dtype=np.float64),
        "covariance": np.array([[1.0, 0.125], [0.125, 2.0]], dtype=np.float64),
        "shrinkage_alpha": 0.25,
        "spherical_variance": 1.5,
        "dimensionless_delta": 0.125,
        "dimensionless_beta": 0.03125,
        "covariance_rcond_lower_bound": 1.0 / 7.0,
    }
    fields.update(changes)
    return core.ShrinkageCovarianceFit(**fields)


def payload(**arrays):
    stream = io.BytesIO()
    np.savez(stream, **arrays)
    return stream.getvalue()


def changed_metadata(state, **changes):
    metadata = json.loads(state.metadata_bytes)
    metadata.update(changes)
    return converter.FittedStateBytes(
        core.canonical_json_bytes(metadata), state.array_payload_bytes
    )


def forbid(*args, **kwargs):
    pytest.fail("the converter must not fit, predict, tune or hash arrays")


def test_exact_roundtrip_without_fitting_or_prediction(monkeypatch):
    monkeypatch.setattr(core, "fit_train_only_shrinkage_covariance", forbid)
    monkeypatch.setattr(core, "run_formal_validation", forbid)
    monkeypatch.setattr(core, "_predict_budget", forbid)
    monkeypatch.setattr(core, "array_sha256", forbid)
    fit = synthetic_fit()
    state = converter.export_fitted_state(fit)
    restored = converter.restore_fitted_state(state)
    for name in converter.ARRAY_FIELDS:
        original, copy = getattr(fit, name), getattr(restored, name)
        assert copy.dtype == original.dtype
        assert copy.shape == original.shape
        assert copy.tobytes() == original.tobytes()
        assert not copy.flags.writeable
        assert not np.shares_memory(copy, original)
    for name in converter.SCALAR_FIELDS:
        assert getattr(restored, name) == getattr(fit, name)
    assert fit.mean_z.tobytes() == np.array([0.125, -0.25], dtype=np.float64).tobytes()


def test_export_payload_and_metadata_contain_only_original_fit():
    state = converter.export_fitted_state(synthetic_fit())
    with np.load(io.BytesIO(state.array_payload_bytes), allow_pickle=False) as archive:
        assert tuple(archive.files) == converter.ARRAY_FIELDS
    metadata = json.loads(state.metadata_bytes)
    assert set(metadata["fit_scalars"]) == set(converter.SCALAR_FIELDS)
    assert not set(metadata).intersection({"accepted", "reviewed", "prediction", "training"})


def test_prediction_inventory_cannot_supply_a_fit():
    with pytest.raises(converter.FittedStateError, match="existing Shrinkage"):
        converter.export_fitted_state({"decoder_id": core.DECODER_ID, "artifacts": []})


@pytest.mark.parametrize("changes", [
    {"mean_z": np.array([0.0, np.nan])},
    {"covariance": np.ones((2, 3))},
    {"shrinkage_alpha": -0.1},
    {"spherical_variance": 0.0},
    {"dimensionless_delta": -1.0},
    {"dimensionless_beta": float("inf")},
    {"covariance_rcond_lower_bound": core.COVARIANCE_RCOND_LOWER_BOUND_MIN / 2.0},
])
def test_invalid_fit_fields_hold(changes):
    with pytest.raises(converter.FittedStateError):
        converter.export_fitted_state(synthetic_fit(**changes))


@pytest.mark.parametrize("changes", [
    {"precision": "float32"},
    {"shrinkage_policy": "different"},
    {"node_count": 3},
    {"fit_scalars": {}},
    {"reviewed": True},
])
def test_changed_metadata_holds(changes):
    state = converter.export_fitted_state(synthetic_fit())
    with pytest.raises(converter.FittedStateError):
        converter.restore_fitted_state(changed_metadata(state, **changes))


@pytest.mark.parametrize("arrays", [
    {"mean_z": np.zeros(2)},
    {"mean_z": np.zeros(2), "covariance": np.eye(2, dtype=np.float32)},
    {"mean_z": np.zeros(2), "covariance": np.eye(2), "prediction": np.zeros((2, 2))},
    {"mean_z": np.array([None, None], dtype=object), "covariance": np.eye(2)},
])
def test_changed_array_payload_holds(arrays):
    state = converter.export_fitted_state(synthetic_fit())
    altered = converter.FittedStateBytes(state.metadata_bytes, payload(**arrays))
    with pytest.raises(converter.FittedStateError):
        converter.restore_fitted_state(altered)


def test_incomplete_bytes_hold():
    state = converter.export_fitted_state(synthetic_fit())
    with pytest.raises(converter.FittedStateError):
        converter.restore_fitted_state(converter.FittedStateBytes(b"{}", state.array_payload_bytes))
    with pytest.raises(converter.FittedStateError):
        converter.restore_fitted_state(converter.FittedStateBytes(state.metadata_bytes, b""))
    with pytest.raises(converter.FittedStateError):
        converter.restore_fitted_state(converter.FittedStateBytes(bytearray(state.metadata_bytes), b""))


def test_preparation_module_has_no_numerical_import_or_execution_entry():
    tree = ast.parse(Path(converter.__file__).read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            module = node.module if isinstance(node, ast.ImportFrom) else node.names[0].name
            assert module not in {"numpy", "scipy", "torch", "subprocess"}
    assert not hasattr(converter, "main")
    assert not hasattr(converter, "run")
