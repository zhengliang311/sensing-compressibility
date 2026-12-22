import json

import numpy as np
import pytest

from scripts.revision.merge_stage1_slepc_slices import merge_slices
from scripts.revision.stage1_fullscale_sweep import SPECTRAL_CONTRACT


def write_slice(
    prefix,
    interval,
    eigenvalues,
    modal_energy,
    *,
    relative_residual=None,
    metadata_updates=None,
):
    eigenvalues = np.asarray(eigenvalues, dtype=float)
    modal_energy = np.asarray(modal_energy, dtype=float)
    if relative_residual is None:
        relative_residual = np.full(len(eigenvalues), 1e-10)
    relative_residual = np.asarray(relative_residual, dtype=float)
    metadata = {
        "backend": "slepc-test-backend",
        "environment_digest": "test-environment-v1",
        "status": "complete",
        "scale_id": "synthetic",
        "subset": "L1+L2",
        "layer_count": 2,
        "omega": 10.0,
        "interval": list(interval),
        "matrix_shape": [10, 10],
        "matrix_sha256": "abc",
        "n_eigenpairs": len(eigenvalues),
        "relative_residual_max": 1e-10,
        "max_relative_residual_allowed": 1e-7,
        "parseval_total_energy": 10.0,
        "solve_time_s": 1.0,
        "spectral_contract": SPECTRAL_CONTRACT,
        "tol": 1e-9,
    }
    metadata.update(metadata_updates or {})
    prefix.with_suffix(".json").write_text(json.dumps(metadata), encoding="utf-8")
    np.savez(
        prefix.with_suffix(".npz"),
        eigenvalues=eigenvalues,
        modal_energy=modal_energy,
        relative_residual=relative_residual,
    )


def test_merge_contiguous_slices_resolves_before_truncated_tail(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    write_slice(first, (-1e-8, 0.5), [0.1, 0.2], [6.0, 2.0])
    write_slice(second, (0.5, 1.0), [0.7, 0.9], [1.5, 0.5])

    summary, arrays = merge_slices([second, first])

    assert summary["n_eigenpairs"] == 4
    assert summary["captured_energy_fraction"] == pytest.approx(1.0)
    assert summary["metrics"]["0.05"]["r_super"] == 3
    assert summary["metrics"]["0.05"]["rho"] == pytest.approx(0.7)
    assert summary["metrics"]["0.05"]["resolved"] is True
    assert summary["tol"] == 1e-9
    assert summary["max_relative_residual_allowed"] == 1e-7
    assert summary["backend"] == "slepc-test-backend"
    assert summary["environment_digest"] == "test-environment-v1"
    assert arrays["eigenvalues"].tolist() == [0.1, 0.2, 0.7, 0.9]


def test_merge_rejects_boundary_that_intersects_eigenspace(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    write_slice(first, (-1e-8, 0.5), [0.1], [4.0])
    write_slice(second, (0.5, 1.0), [0.5, 0.9], [3.0, 2.0])

    with pytest.raises(ValueError, match="intersects an eigenspace"):
        merge_slices([first, second])


@pytest.mark.parametrize(
    ("key", "different"),
    [
        ("tol", 1e-8),
        ("max_relative_residual_allowed", 1e-6),
        ("backend", "different-backend"),
        ("environment_digest", "different-environment"),
    ],
)
def test_merge_rejects_numerical_or_environment_identity_mismatch(
    tmp_path, key, different
):
    first = tmp_path / "first"
    second = tmp_path / "second"
    write_slice(first, (0.0, 0.5), [0.1], [4.0])
    write_slice(
        second,
        (0.5, 1.0),
        [0.7],
        [3.0],
        metadata_updates={key: different},
    )

    with pytest.raises(ValueError, match=f"slice identity mismatch for {key}"):
        merge_slices([second, first])


@pytest.mark.parametrize(
    ("array_name", "values"),
    [
        ("eigenvalues", [np.nan]),
        ("modal_energy", [np.inf]),
        ("relative_residual", [np.nan]),
    ],
)
def test_merge_rejects_nonfinite_arrays(tmp_path, array_name, values):
    prefix = tmp_path / "slice"
    kwargs = {
        "eigenvalues": [0.1],
        "modal_energy": [4.0],
        "relative_residual": [1e-10],
    }
    kwargs[array_name] = values
    write_slice(prefix, (0.0, 0.5), **kwargs)

    with pytest.raises(ValueError, match=f"non-finite values in {array_name}"):
        merge_slices([prefix])


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("tol", np.inf, "metadata tol must be positive finite"),
        ("parseval_total_energy", np.nan, "metadata parseval_total_energy must be"),
        ("solve_time_s", np.inf, "metadata solve_time_s must be finite"),
        ("interval", [0.0, np.inf], "invalid slice interval"),
    ],
)
def test_merge_rejects_nonfinite_metadata(tmp_path, key, value, message):
    prefix = tmp_path / "slice"
    write_slice(
        prefix,
        (0.0, 0.5),
        [0.1],
        [4.0],
        metadata_updates={key: value},
    )

    with pytest.raises(ValueError, match=message):
        merge_slices([prefix])


def test_merge_accepts_legacy_slices_without_new_identity_fields(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    write_slice(first, (0.0, 0.5), [0.1], [4.0])
    write_slice(second, (0.5, 1.0), [0.7], [3.0])
    for prefix in (first, second):
        metadata_path = prefix.with_suffix(".json")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        for key in (
            "tol",
            "max_relative_residual_allowed",
            "backend",
            "environment_digest",
        ):
            metadata.pop(key)
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

    summary, _ = merge_slices([second, first])

    assert summary["n_eigenpairs"] == 2
    assert summary["max_relative_residual_allowed"] == 1e-7
