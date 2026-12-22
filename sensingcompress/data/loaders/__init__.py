"""Real-world dataset loaders.

Each loader pulls raw observations from a public API into a pandas DataFrame.
Authentication credentials are read from environment variables (see .env.example).
"""

from .battledim import (
    load_node_coordinates as load_battledim_coords,
)
from .battledim import (
    load_pipe_edges as load_battledim_pipes,
)
from .battledim import (
    load_pressure_csv as load_battledim_pressures,
)
from .epa_aqs import EPAAQSLoader
from .neon import NEONLoader
from .pems import load_station_5min_day as load_pems_5min_day
from .pems import load_station_5min_range as load_pems_5min_range
from .pems import load_station_metadata as load_pems_metadata
from .pems import mainline_stations as pems_mainline_stations
from .tamu import (
    build_electrical_graph as load_tamu_electrical_graph,
)
from .tamu import (
    load_bus_coordinates_from_aux as load_tamu_bus_coords,
)
from .tamu import (
    load_load_time_series_mw as load_tamu_loads_mw,
)
from .tamu import (
    load_topology as load_tamu_topology,
)

__all__ = [
    "EPAAQSLoader",
    "NEONLoader",
    "load_pems_metadata",
    "pems_mainline_stations",
    "load_pems_5min_day",
    "load_pems_5min_range",
    "load_battledim_pressures",
    "load_battledim_coords",
    "load_battledim_pipes",
    "load_tamu_topology",
    "load_tamu_loads_mw",
    "load_tamu_electrical_graph",
]
