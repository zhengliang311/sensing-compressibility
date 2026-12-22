"""BattLeDIM (water network) loader.

Per 立项书 §10.3 line 446-449: BattLeDIM is a public dataset hosted by
KIOS, University of Cyprus. The L-Town network has 800 nodes and 1000 pipes;
33 pressure sensors and 3 flow sensors record at 5-minute intervals across
2018 (historical) and 2019 (evaluation) years. Mirror: Zenodo DOI
10.5281/zenodo.4017659.

Data files (under data/battledim/):
  L-TOWN.inp           EPANET network description (junctions + coordinates + pipes)
  2019_SCADA_Pressures.csv   33 cols × 105120 rows; meters; semicolon-separated;
                             column names = node IDs ('n1', 'n4', ...).
  2019_SCADA_Flows.csv       3 cols × 105120 rows; m^3/h; semicolon-separated.
  README.txt           Format reference.

Decimal separator: comma (','). Field separator: semicolon (';').
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd


def load_pressure_csv(path: str | Path) -> pd.DataFrame:
    """Read 2019_SCADA_Pressures.csv -> (T, N) DataFrame.

    Returns a DataFrame indexed by timestamp, columns = sensor node IDs.
    """
    df = pd.read_csv(
        Path(path),
        sep=";",
        decimal=",",
        parse_dates=["Timestamp"],
        date_format="%Y-%m-%d %H:%M:%S",
    )
    df = df.set_index("Timestamp").sort_index()
    return df


def load_node_coordinates(inp_path: str | Path) -> pd.DataFrame:
    """Parse the [COORDINATES] section of an EPANET INP file.

    Returns DataFrame indexed by node ID with columns 'X', 'Y'.
    """
    rows: list[tuple[str, float, float]] = []
    in_block = False
    for line in Path(inp_path).read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            in_block = (s.upper() == "[COORDINATES]")
            continue
        if not in_block:
            continue
        if not s or s.startswith(";"):
            continue
        parts = s.split()
        if len(parts) < 3:
            continue
        try:
            rows.append((parts[0], float(parts[1]), float(parts[2])))
        except ValueError:
            continue
    return pd.DataFrame(rows, columns=["NodeID", "X", "Y"]).set_index("NodeID")


def load_pipe_edges(inp_path: str | Path) -> pd.DataFrame:
    """Parse the [PIPES] section of an EPANET INP file.

    Returns DataFrame with columns 'PipeID', 'Node1', 'Node2', 'Length'.
    """
    rows = []
    in_block = False
    for line in Path(inp_path).read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            in_block = (s.upper() == "[PIPES]")
            continue
        if not in_block or not s or s.startswith(";"):
            continue
        parts = s.split()
        if len(parts) < 4:
            continue
        try:
            length = float(parts[3])
        except ValueError:
            length = float("nan")
        rows.append((parts[0], parts[1], parts[2], length))
    return pd.DataFrame(rows, columns=["PipeID", "Node1", "Node2", "Length"])
