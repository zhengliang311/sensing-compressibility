from .multilayer import (
    correlation_pearson,
    freeway_topology,
    granger_causality,
    mutual_information,
    physical_distance_knn,
    temporal_slices,
    wind_correlation,
)
from .synthetic import (
    barabasi_albert_graph,
    grid_2d_graph,
    stochastic_block_model,
    watts_strogatz_graph,
)

__all__ = [
    # synthetic graphs (existing, used by proto_fig1)
    "barabasi_albert_graph",
    "grid_2d_graph",
    "stochastic_block_model",
    "watts_strogatz_graph",
    # multilayer real-data layer constructors (proposal §5.1)
    "physical_distance_knn",
    "freeway_topology",
    "correlation_pearson",
    "mutual_information",
    "granger_causality",
    "temporal_slices",
    "wind_correlation",
]
