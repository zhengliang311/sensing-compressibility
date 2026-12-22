"""Causal graph-temporal Transformer used by the formal Stage 2 worker.

The model predicts every node in normalized signal space.  It never copies a
retained measurement into its output.  Retained measurements, their effective
availability, and the fixed deployment mask are separate input channels.
"""

from __future__ import annotations

import torch
from torch import nn

DECODER_IDS = ("true_none", "spectral_only", "train_only_graph_support")


def sparse_graph_mm(support: torch.Tensor, values: torch.Tensor) -> torch.Tensor:
    """Apply an ``N x N`` support independently at every batch/time slice."""

    if values.ndim != 4:
        raise ValueError("graph values must have shape [batch,time,node,feature]")
    batch, steps, nodes, width = values.shape
    if tuple(support.shape) != (nodes, nodes):
        raise ValueError("graph support and node dimension differ")
    flattened = values.permute(2, 0, 1, 3).reshape(nodes, batch * steps * width)
    if support.is_sparse:
        propagated = torch.bmm(support.unsqueeze(0).coalesce(), flattened.unsqueeze(0)).squeeze(0)
    else:
        propagated = support @ flattened
    return propagated.reshape(nodes, batch, steps, width).permute(1, 2, 0, 3).contiguous()


class CausalGraphTemporalBlock(nn.Module):
    """Same-tick graph propagation followed by strictly causal time attention."""

    def __init__(
        self,
        *,
        d_model: int,
        n_heads: int,
        dim_feedforward: int,
        dropout: float,
        graph_messages: bool,
    ) -> None:
        super().__init__()
        self.graph_messages = bool(graph_messages)
        if self.graph_messages:
            self.graph_projection = nn.Sequential(
                nn.Linear(d_model, d_model),
                nn.GELU(),
                nn.Linear(d_model, d_model),
            )
            self.graph_gate = nn.Parameter(torch.tensor(0.1, dtype=torch.float32))
            self.graph_norm = nn.LayerNorm(d_model)
        layer = nn.TransformerEncoderLayer(
            d_model=d_model,
            nhead=n_heads,
            dim_feedforward=dim_feedforward,
            dropout=dropout,
            activation="gelu",
            batch_first=True,
            norm_first=True,
        )
        self.temporal = nn.TransformerEncoder(layer, num_layers=1)
        self.temporal_norm = nn.LayerNorm(d_model)

    def forward(
        self,
        hidden: torch.Tensor,
        graph_support: torch.Tensor | None,
    ) -> torch.Tensor:
        if self.graph_messages:
            if graph_support is None:
                raise ValueError("graph-support decoder requires a graph support")
            message = sparse_graph_mm(graph_support, hidden)
            hidden = self.graph_norm(hidden + self.graph_gate * self.graph_projection(message))
        batch, steps, nodes, width = hidden.shape
        sequence = hidden.permute(0, 2, 1, 3).reshape(batch * nodes, steps, width)
        # True entries prevent attention to later ticks.  Same-tick retained
        # measurements remain available for concurrent reconstruction.
        causal_mask = torch.triu(
            torch.ones((steps, steps), dtype=torch.bool, device=hidden.device),
            diagonal=1,
        )
        encoded = self.temporal(sequence, mask=causal_mask)
        encoded = encoded.reshape(batch, nodes, steps, width).permute(0, 2, 1, 3).contiguous()
        return self.temporal_norm(hidden + encoded)


class CausalGraphTemporalTransformer(nn.Module):
    """Predict an all-node sequence without retained-truth substitution."""

    def __init__(
        self,
        *,
        decoder_id: str,
        time_feature_dim: int,
        spectral_feature_dim: int,
        d_model: int,
        n_heads: int,
        n_layers: int,
        dim_feedforward: int,
        dropout: float,
    ) -> None:
        super().__init__()
        if decoder_id not in DECODER_IDS:
            raise ValueError(f"unsupported decoder: {decoder_id}")
        if decoder_id == "true_none" and spectral_feature_dim != 0:
            raise ValueError("true-none decoder cannot receive spectral node features")
        if decoder_id != "true_none" and spectral_feature_dim <= 0:
            raise ValueError("Stage 1-guided decoders require spectral node features")
        if d_model <= 0 or n_heads <= 0 or n_layers <= 0 or dim_feedforward <= 0:
            raise ValueError("architecture widths and depth must be positive")
        if d_model % n_heads:
            raise ValueError("d_model must be divisible by n_heads")
        if not 0.0 <= dropout < 1.0:
            raise ValueError("dropout must be in [0,1)")
        self.decoder_id = decoder_id
        self.graph_messages = decoder_id == "train_only_graph_support"
        input_width = 3 + int(time_feature_dim) + int(spectral_feature_dim)
        self.input_projection = nn.Sequential(
            nn.Linear(input_width, d_model),
            nn.GELU(),
            nn.Linear(d_model, d_model),
        )
        self.blocks = nn.ModuleList(
            CausalGraphTemporalBlock(
                d_model=d_model,
                n_heads=n_heads,
                dim_feedforward=dim_feedforward,
                dropout=dropout,
                graph_messages=self.graph_messages,
            )
            for _ in range(n_layers)
        )
        self.output_head = nn.Sequential(
            nn.LayerNorm(d_model),
            nn.Linear(d_model, d_model),
            nn.GELU(),
            nn.Linear(d_model, 1),
        )

    def forward(
        self,
        measurement_z: torch.Tensor,
        input_availability_mask: torch.Tensor,
        deployment_mask: torch.Tensor,
        time_features: torch.Tensor,
        spectral_node_features: torch.Tensor,
        graph_support: torch.Tensor | None,
    ) -> torch.Tensor:
        """Return ``[batch,time,node]`` predictions in normalized space.

        ``measurement_z`` must already be zero wherever the effective input
        availability mask is false.  The returned tensor is always the raw
        decoder output; no observed measurement is copied into it.
        """

        if measurement_z.ndim != 3:
            raise ValueError("measurement input must have shape [batch,time,node]")
        if input_availability_mask.shape != measurement_z.shape:
            raise ValueError("input availability mask shape differs")
        batch, steps, nodes = measurement_z.shape
        if deployment_mask.shape != (nodes,):
            raise ValueError("deployment mask must have one entry per node")
        if time_features.shape[:2] != (batch, steps):
            raise ValueError("time feature axes differ from measurement input")
        if spectral_node_features.ndim != 2 or spectral_node_features.shape[0] != nodes:
            raise ValueError("spectral node features differ from the node axis")
        if self.decoder_id == "true_none" and spectral_node_features.shape[1] != 0:
            raise ValueError("true-none decoder received spectral features")
        if self.decoder_id != "true_none" and spectral_node_features.shape[1] == 0:
            raise ValueError("Stage 1-guided decoder lacks spectral features")
        availability = input_availability_mask.to(dtype=measurement_z.dtype)
        deployed = deployment_mask.to(dtype=measurement_z.dtype)
        deployed = deployed.view(1, 1, nodes).expand(batch, steps, nodes)
        time_expanded = time_features[:, :, None, :].expand(batch, steps, nodes, -1)
        spectral_expanded = spectral_node_features[None, None, :, :].expand(batch, steps, nodes, -1)
        inputs = torch.cat(
            (
                measurement_z.unsqueeze(-1),
                availability.unsqueeze(-1),
                deployed.unsqueeze(-1),
                time_expanded,
                spectral_expanded,
            ),
            dim=-1,
        )
        hidden = self.input_projection(inputs)
        for block in self.blocks:
            hidden = block(hidden, graph_support)
        return self.output_head(hidden).squeeze(-1)


__all__ = [
    "CausalGraphTemporalBlock",
    "CausalGraphTemporalTransformer",
    "DECODER_IDS",
    "sparse_graph_mm",
]
