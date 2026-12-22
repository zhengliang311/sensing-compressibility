"""Synthetic graph generators standing in for the five infrastructure systems.

Each generator returns a connected adjacency matrix. These are placeholders:
once real PeMS / PMU / BattLeDIM / EPA / NEON graphs are in the HDF5 store,
the downstream pipeline (spectrum, selection, reconstruction) stays unchanged.

The topology-to-system mapping:
  SBM (community structure)  -> transportation (districts with sparse inter-links)
  Watts-Strogatz small-world -> air-quality functional network
  Barabasi-Albert scale-free -> power-grid PMU hub-and-spoke
  2-D grid                   -> water distribution network / BattLeDIM
"""

from __future__ import annotations

import networkx as nx
import numpy as np


def _giant_connected(G: nx.Graph) -> nx.Graph:
    giant = max(nx.connected_components(G), key=len)
    return G.subgraph(giant).copy()


def stochastic_block_model(
    n_per_block: int = 70,
    n_blocks: int = 4,
    p_in: float = 0.18,
    p_out: float = 0.005,
    seed: int = 0,
) -> np.ndarray:
    sizes = [n_per_block] * n_blocks
    P = np.full((n_blocks, n_blocks), p_out)
    np.fill_diagonal(P, p_in)
    G = nx.stochastic_block_model(sizes, P, seed=seed)
    return nx.to_numpy_array(_giant_connected(G))


def watts_strogatz_graph(
    n: int = 280, k: int = 6, p: float = 0.08, seed: int = 0
) -> np.ndarray:
    G = nx.watts_strogatz_graph(n, k, p, seed=seed)
    return nx.to_numpy_array(_giant_connected(G))


def barabasi_albert_graph(n: int = 280, m: int = 3, seed: int = 0) -> np.ndarray:
    G = nx.barabasi_albert_graph(n, m, seed=seed)
    return nx.to_numpy_array(_giant_connected(G))


def grid_2d_graph(rows: int = 17, cols: int = 17) -> np.ndarray:
    G = nx.grid_2d_graph(rows, cols)
    G = nx.convert_node_labels_to_integers(G)
    return nx.to_numpy_array(_giant_connected(G))
