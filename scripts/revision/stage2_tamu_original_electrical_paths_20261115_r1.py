"""Original TAMU BR_X paths for a new training-only placement control.

The caller supplies the accepted target BUS_I order, the complete bus table,
and original-order (F_BUS, T_BUS, BR_X) rows. No file or scheduler access occurs.
This preserves the graph assembly used by the accepted TAMU electrical kNN
producer, but returns its full distances before kNN sparsification/affinity.
"""
from __future__ import annotations

import numpy as np


def original_electrical_path_distances(target_bus_ids, all_bus_ids, branches):
    """Return a float64 matrix in exactly the supplied target physical-ID order.

    All original buses remain available as intermediate vertices. Nonfinite or
    nonpositive BR_X uses the original0.001 fallback; parallel edges use the
    original parallel-impedance reduction. An unreachable target pair raises
    ValueError rather than supplying an artificial distance to a placement rule.
    The production caller must bind the original2000-bus files and target axis.
    """
    import networkx as nx

    targets, buses = np.asarray(target_bus_ids), np.asarray(all_bus_ids)
    if (targets.ndim != 1 or buses.ndim != 1
            or targets.dtype.kind not in "iu" or buses.dtype.kind not in "iu"
            or not len(targets) or len(np.unique(targets)) != len(targets)
            or len(np.unique(buses)) != len(buses)
            or not set(targets.tolist()).issubset(buses.tolist())):
        raise ValueError("TAMU electrical target/full-topology physical axes differ")

    graph = nx.Graph()
    graph.add_nodes_from(map(int, buses))
    for u, v, reactance in branches:
        u, v, z = int(u), int(v), float(reactance)
        if u not in graph or v not in graph:
            raise ValueError("branch endpoint absent from complete bus topology")
        if not np.isfinite(z) or z <= 0:
            z = 1e-3
        if graph.has_edge(u, v):
            z = 1.0 / (1.0 / graph[u][v]["weight"] + 1.0 / z)
        graph.add_edge(u, v, weight=z)

    distances = np.empty((len(targets), len(targets)), dtype=np.float64)
    for i, source in enumerate(targets):
        lengths = nx.single_source_dijkstra_path_length(graph, int(source), weight="weight")
        for j, destination in enumerate(targets):
            if int(destination) not in lengths:
                raise ValueError(
                    f"unreachable TAMU target pair: BUS_I {int(source)} -> {int(destination)}"
                )
            distances[i, j] = lengths[int(destination)]
    return distances
