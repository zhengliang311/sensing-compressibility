"""Minimal Stage1-guided masked spatio-temporal graph transformer.

The module is intentionally compact. It is a controlled local implementation
for Stage 2 diagnostics, not a wholesale import of an external imputation
repository.
"""

from __future__ import annotations

import torch
from torch import nn


def sparse_graph_mm(adj: torch.Tensor, h: torch.Tensor) -> torch.Tensor:
    """Apply an N x N graph support to a B x W x N x D tensor."""
    b, w, n, d = h.shape
    x = h.permute(2, 0, 1, 3).reshape(n, b * w * d)
    if adj.is_sparse:
        y = torch.sparse.mm(adj, x)
    else:
        y = adj @ x
    return y.reshape(n, b, w, d).permute(1, 2, 0, 3).contiguous()


class GraphTemporalBlock(nn.Module):
    """Temporal self-attention with optional Stage 1 graph message passing."""

    def __init__(
        self,
        d_model: int,
        n_heads: int,
        d_ff: int,
        dropout: float,
        *,
        use_graph: bool,
    ) -> None:
        super().__init__()
        self.use_graph = bool(use_graph)
        if self.use_graph:
            self.graph_proj = nn.Sequential(
                nn.Linear(d_model, d_model),
                nn.GELU(),
                nn.Dropout(dropout),
                nn.Linear(d_model, d_model),
            )
            self.graph_gate = nn.Parameter(torch.tensor(0.1))
            self.graph_norm = nn.LayerNorm(d_model)

        layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=n_heads,
            dim_feedforward=d_ff,
            dropout=dropout,
            activation="gelu",
            batch_first=True,
            norm_first=True,
        )
        self.temporal = nn.TransformerEncoder(layer, num_layers=1)
        self.temporal_norm = nn.LayerNorm(d_model)

    def forward(self, h: torch.Tensor, adj: torch.Tensor | None) -> torch.Tensor:
        if self.use_graph:
            if adj is None:
                raise ValueError("graph block requires a graph support tensor")
            msg = sparse_graph_mm(adj, h)
            h = self.graph_norm(h + self.graph_gate * self.graph_proj(msg))

        b, w, n, d = h.shape
        z = h.permute(0, 2, 1, 3).reshape(b * n, w, d)
        z = self.temporal(z)
        z = z.reshape(b, n, w, d).permute(0, 2, 1, 3).contiguous()
        return self.temporal_norm(h + z)


class Stage1MaskedSTTransformer(nn.Module):
    """A small masked spatio-temporal transformer for fixed sensor sets.

    Parameters
    ----------
    time_dim:
        Number of time features supplied per time step.
    node_dim:
        Number of Stage 1 spectral/node features supplied per node.
    use_graph:
        If true, every block receives the Stage 1 graph support as a message
        passing prior.
    """

    def __init__(
        self,
        *,
        time_dim: int,
        node_dim: int,
        d_model: int = 64,
        n_heads: int = 4,
        n_layers: int = 2,
        d_ff: int = 128,
        dropout: float = 0.1,
        use_graph: bool = True,
    ) -> None:
        super().__init__()
        self.use_graph = bool(use_graph)
        in_dim = 2 + int(time_dim) + int(node_dim)
        self.input_proj = nn.Sequential(
            nn.Linear(in_dim, d_model),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(d_model, d_model),
        )
        self.blocks = nn.ModuleList(
            GraphTemporalBlock(
                d_model=d_model,
                n_heads=n_heads,
                d_ff=d_ff,
                dropout=dropout,
                use_graph=self.use_graph,
            )
            for _ in range(n_layers)
        )
        self.head = nn.Sequential(
            nn.LayerNorm(d_model),
            nn.Linear(d_model, d_model),
            nn.GELU(),
            nn.Linear(d_model, 1),
        )

    def forward(
        self,
        x_obs: torch.Tensor,
        obs_mask: torch.Tensor,
        time_feat: torch.Tensor,
        node_feat: torch.Tensor,
        graph_support: torch.Tensor | None,
    ) -> torch.Tensor:
        """Return a complete imputed tensor with observed entries preserved.

        Shapes:
        - x_obs: B x W x N x 1
        - obs_mask: B x W x N x 1, where 1 means observed
        - time_feat: B x W x Tdim
        - node_feat: N x Ndim
        """
        b, w, n, _ = x_obs.shape
        time_expand = time_feat[:, :, None, :].expand(b, w, n, time_feat.shape[-1])
        node_expand = node_feat[None, None, :, :].expand(b, w, n, node_feat.shape[-1])
        h = torch.cat([x_obs, obs_mask, time_expand, node_expand], dim=-1)
        h = self.input_proj(h)
        for block in self.blocks:
            h = block(h, graph_support)
        pred = self.head(h)
        return obs_mask * x_obs + (1.0 - obs_mask) * pred

