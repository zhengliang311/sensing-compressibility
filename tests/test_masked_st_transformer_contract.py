from __future__ import annotations

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from sensingcompress.nn.masked_st_transformer import Stage1MaskedSTTransformer
from scripts.revision.stage2_graph_regularized_reconstruction import selection_fingerprint
from scripts.revision.stage2_masked_st_transformer import append_rows, masked_loss


def test_graph_model_preserves_observed_entries() -> None:
    torch.manual_seed(7)
    model = Stage1MaskedSTTransformer(
        time_dim=6,
        node_dim=3,
        d_model=16,
        n_heads=4,
        n_layers=1,
        d_ff=32,
        dropout=0.0,
        use_graph=True,
    ).eval()
    x_obs = torch.randn(2, 5, 6, 1)
    obs = torch.zeros_like(x_obs)
    obs[:, :, [0, 3], :] = 1.0
    x_obs = x_obs * obs
    time_feat = torch.randn(2, 5, 6)
    node_feat = torch.randn(6, 3)
    support = torch.eye(6)

    with torch.no_grad():
        pred = model(x_obs, obs, time_feat, node_feat, support)

    assert pred.shape == x_obs.shape
    assert torch.isfinite(pred).all()
    assert torch.equal(pred[obs.bool()], x_obs[obs.bool()])


def test_true_none_runs_without_graph_or_node_embedding() -> None:
    torch.manual_seed(11)
    model = Stage1MaskedSTTransformer(
        time_dim=4,
        node_dim=0,
        d_model=8,
        n_heads=2,
        n_layers=1,
        d_ff=16,
        dropout=0.0,
        use_graph=False,
    ).eval()
    x_obs = torch.randn(1, 4, 5, 1)
    obs = torch.zeros_like(x_obs)
    obs[:, :, :2, :] = 1.0
    x_obs = x_obs * obs

    with torch.no_grad():
        pred = model(
            x_obs,
            obs,
            torch.randn(1, 4, 4),
            torch.zeros(5, 0),
            None,
        )

    assert pred.shape == x_obs.shape
    assert torch.isfinite(pred).all()
    assert torch.equal(pred[obs.bool()], x_obs[obs.bool()])


def test_masked_loss_ignores_observed_nodes() -> None:
    target = torch.zeros(1, 2, 3)
    obs = torch.tensor([[[[1.0], [0.0], [0.0]], [[1.0], [0.0], [0.0]]]])
    pred = torch.zeros(1, 2, 3, 1)
    pred[:, :, 0, 0] = 100.0
    assert masked_loss(pred, target, obs).item() == pytest.approx(0.0)

    pred[:, :, 1:, 0] = 2.0
    assert masked_loss(pred, target, obs).item() == pytest.approx(4.0)


def test_selection_fingerprint_is_order_invariant_and_set_sensitive() -> None:
    first = selection_fingerprint(np.array([7, 2, 11]))
    reordered = selection_fingerprint(np.array([11, 7, 2]))
    different = selection_fingerprint(np.array([7, 2, 12]))
    assert first == reordered
    assert first != different


def test_result_writer_rejects_legacy_schema(tmp_path) -> None:
    path = tmp_path / "results.csv"
    path.write_text("scale_id,seed\nlegacy,0\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="refusing to mix"):
        append_rows(path, [{"scale_id": "current", "seed": 0}])
