"""Focused CPU checks for the formal sparse graph operator."""

from __future__ import annotations

import torch

from sensingcompress.nn.causal_graph_temporal_transformer import (
    CausalGraphTemporalTransformer,
    sparse_graph_mm,
)


def _support() -> torch.Tensor:
    return torch.tensor(
        [[1.0, 0.5, 0.0], [0.0, 1.0, 0.5], [0.25, 0.0, 1.0]],
        dtype=torch.float32,
    )


def test_sparse_bmm_shape_values_dense_path_and_input_gradient(monkeypatch) -> None:
    dense = _support()
    sparse = dense.to_sparse().coalesce()
    values = (torch.arange(2 * 3 * 3 * 2, dtype=torch.float32) / 8).reshape(2, 3, 3, 2)
    values.requires_grad_(True)
    calls: list[tuple[torch.layout, tuple[int, ...], bool]] = []
    original_bmm = torch.bmm

    def record_bmm(left, right):
        calls.append((left.layout, tuple(left.shape), left.is_coalesced()))
        return original_bmm(left, right)

    def reject_sparse_mm(*_args, **_kwargs):
        raise AssertionError("formal sparse path used 2-D sparse.mm")

    with monkeypatch.context() as scoped:
        scoped.setattr(torch, "bmm", record_bmm)
        scoped.setattr(torch.sparse, "mm", reject_sparse_mm)
        sparse_output = sparse_graph_mm(sparse, values)

    dense_output = sparse_graph_mm(dense, values)
    expected = torch.einsum("nm,btmf->btnf", dense, values)
    assert calls == [(torch.sparse_coo, (1, 3, 3), True)]
    assert sparse_output.shape == values.shape
    assert torch.equal(sparse_output, expected)
    assert torch.equal(dense_output, expected)

    sparse_gradient = torch.autograd.grad(sparse_output.sum(), values)[0]
    dense_gradient = torch.autograd.grad(dense_output.sum(), values)[0]
    assert torch.isfinite(sparse_gradient).all()
    assert torch.equal(sparse_gradient, dense_gradient)


def test_graph_transformer_sparse_forward_backward_has_finite_gradients(monkeypatch) -> None:
    model = CausalGraphTemporalTransformer(
        decoder_id="train_only_graph_support", time_feature_dim=4,
        spectral_feature_dim=2, d_model=8, n_heads=2, n_layers=1,
        dim_feedforward=16, dropout=0.0,
    )
    measurement = torch.arange(2 * 3 * 3, dtype=torch.float32).reshape(2, 3, 3) / 8
    measurement.requires_grad_(True)

    def reject_sparse_mm(*_args, **_kwargs):
        raise AssertionError("2-D sparse.mm ran")

    monkeypatch.setattr(torch.sparse, "mm", reject_sparse_mm)

    output = model(
        measurement, torch.ones_like(measurement, dtype=torch.bool),
        torch.tensor([True, True, False]), torch.zeros(2, 3, 4),
        torch.zeros(3, 2), _support().to_sparse().coalesce(),
    )
    output.square().mean().backward()

    assert output.shape == measurement.shape
    assert torch.isfinite(output).all()
    assert measurement.grad is not None and torch.isfinite(measurement.grad).all()
    assert all(parameter.grad is not None and torch.isfinite(parameter.grad).all()
               for parameter in model.parameters())
