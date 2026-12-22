"""Only the new view/layer/signal connection; original graph mathematics is mocked."""
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest
import scipy.sparse as sp

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import stage1b_pems_l0_training_graph_adapter_20261018 as adapter
import run_stage1b_pems_l0_training_graph_20261018 as worker


@pytest.mark.parametrize("view,expected_layers", [
    ("full_training", ["W_road", "W_corr", "W_mi", "W_gran", "W_layer5"]),
    ("train1w_hold1w", ["W_road", "W_corr", "W_mi", "W_gran"]),
])
def test_new_pems_view_uses_own_axis_primary_layers_and_unscaled_log_signal(view, expected_layers):
    rows, nodes = adapter.VIEWS[view]
    target = np.ones((rows, nodes), dtype=np.float64)
    mask = np.ones(target.shape, dtype=np.bool_)
    ticks = np.datetime64("2026-04-13", "us").astype(np.int64) + np.arange(rows, dtype=np.int64) * 300000000
    metadata = {name: np.zeros(nodes, dtype=np.float64) for name in adapter.METADATA}
    metadata.update({"detector_ids.npy": np.arange(1000, 1000 + nodes, dtype=np.int64),
        "detector_freeway.npy": np.full(nodes, 101, dtype=np.int64),
        "detector_direction.npy": np.full(nodes, "N"),
        "detector_district.npy": np.full(nodes, 4, dtype=np.int64)})
    adapter.validate_fitting_axes(target, mask, ticks, metadata, view)
    wrong_axis = dict(metadata, **{"detector_ids.npy": metadata["detector_ids.npy"][:-1]})
    with pytest.raises(ValueError, match="own physical cohort axes"):
        adapter.validate_fitting_axes(target, mask, ticks, wrong_axis, view)
    # Deliberately unequal per-node scales catch accidental z-domain substitution.
    signal = np.arange(1, nodes + 1)[None, :] * np.asarray([1., 2., 5., 8.])[:, None]
    impute = np.arange(nodes, dtype=np.float64) + .25
    a = sp.csr_matrix((nodes, nodes))
    layers = {name: a for name in ("W_road", "W_dist", "W_corr", "W_mi", "W_gran")}
    layers["W_layer5"] = [a] * (rows // 2016)
    collapsed = SimpleNamespace(operator=a, weights=[1.] * len(expected_layers), construction_record={})
    basis = SimpleNamespace(eigenvalues=np.zeros(nodes), eigenvectors=np.eye(nodes), relative_residuals=np.zeros(nodes),
        spectrum_complete=True, solver="mock", maximum_residual=0., orthogonality_error=0.)
    curve = SimpleNamespace(modal_energy=np.ones(nodes), cumulative_energy=np.arange(1, nodes + 1),
        tail_energy=np.zeros(nodes), energy_total=1., K_op=nodes, resolved=True, certified_block_ends=[nodes])
    with patch.object(adapter.node_math, "_collapse_layer5_adjacencies", return_value=(a, {})) as temporal, \
         patch.object(adapter.node_math, "normalized_laplacian", return_value=a), \
         patch.object(adapter.node_math, "collapse_node_laplacians", return_value=collapsed) as collapse, \
         patch.object(adapter.node_math, "compute_low_frequency_basis", return_value=basis), \
         patch.object(adapter.node_math, "spectral_energy_curve", return_value=curve) as energy:
        _, arrays, summary = adapter.construct_node_structure(layers, signal, impute, view)
    assert list(collapse.call_args.kwargs["names"]) == expected_layers
    assert temporal.call_count == int(view == "full_training")
    assert "W_dist" not in expected_layers
    np.testing.assert_array_equal(energy.call_args.args[0], signal - signal.mean(axis=0))
    np.testing.assert_array_equal(arrays["analysis_center_log1p.npy"], signal.mean(axis=0))
    np.testing.assert_array_equal(arrays["analysis_scale_log1p.npy"], np.ones(nodes))
    assert arrays["fitting_impute_log1p.npy"] is impute
    assert summary["energy_signal"] == adapter.ENERGY_SIGNAL
    assert summary["primary_layer_names"] == expected_layers
    assert worker.VIEWS == adapter.VIEWS
    assert {"train_target_flow.npy", "train_observed.npy"}.issubset(worker.INPUTS)
    assert not any("held" in name or "input_z" in name for name in worker.INPUTS)
