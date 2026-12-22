"""TAMU ACTIVSg2000 synthetic Texas grid loader.

Per 立项书 §10.2 line 441: TAMU/UIUC publish the ACTIVSg2000 synthetic 2000-bus
Texas grid (free for academic + commercial use). Topology mirrored at GitHub
caseformat/ACTIVSg2000 as MATPOWER-style CSVs. Annual-hourly load time series
published per Li et al. 2021 IEEE Trans. Power Syst. 36(2): 961-969.

Files expected under data/tamu/:
  bus.csv      MATPOWER bus matrix (BUS_I, BUS_TYPE, PD, QD, ..., BASE_KV, ZONE, VMAX, VMIN)
  branch.csv   MATPOWER branch matrix (F_BUS, T_BUS, BR_R, BR_X, BR_B, RATE_A, ...)
  gen.csv      MATPOWER gen matrix (GEN_BUS, PG, QG, PMAX, ...)
  Time Series/ACTIVISg2000_load_time_series_MW.csv     1-year hourly active-power load
  Time Series/ACTIVISg2000_load_time_series_MVAR.csv   1-year hourly reactive-power load (optional)

Citations:
  Birchfield et al. 2017 IEEE Trans. Power Syst. 32(4): 3258-3265 (topology)
  Li et al. 2021       IEEE Trans. Power Syst. 36(2): 961-969    (time series)
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd


def load_topology(data_dir: str | Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Read ACTIVSg2000 topology from the MATPOWER-style CSV mirror.

    Returns
    -------
    bus, branch, gen : pandas DataFrames
        bus is indexed by BUS_I (the integer bus ID).
        branch has F_BUS / T_BUS as the endpoint IDs.
        gen has GEN_BUS as the bus ID hosting that generator.
    """
    data_dir = Path(data_dir)
    bus    = pd.read_csv(data_dir / "bus.csv").set_index("BUS_I")
    branch = pd.read_csv(data_dir / "branch.csv")
    gen    = pd.read_csv(data_dir / "gen.csv")
    return bus, branch, gen


def load_load_time_series_mw(
    csv_path: str | Path, *, aggregate_by_bus: bool = True
) -> pd.DataFrame:
    """Parse ACTIVISg2000_load_time_series_{MW,MVAR}.csv.

    The raw CSV has a two-row header:
      Row 0 : "PWOPFTimePoint" placeholder and "Unnamed: k" (pandas-assigned)
      Row 1 : actual labels  ["Date", "Time", "Num Load", "Total MW Load",
                              "Total Mvar Load", "Bus 1001 #1 MW", "Bus 1002 #1 MW", ...]
              (the suffix may be MW or MVAR depending on the file)

    aggregate_by_bus = True  (default) : sum multiple loads on the same bus,
                                          columns = unique BUS_I integers.
    aggregate_by_bus = False : keep each individual load column;
                                columns = (bus_id, load_id) tuples — needed
                                for AC power-flow injection at the per-load
                                granularity that pandapower expects.
    """
    csv_path = Path(csv_path)
    # header=1 makes pandas use the second row as labels
    df = pd.read_csv(csv_path, header=1)

    if "Date" not in df.columns or "Time" not in df.columns:
        raise ValueError(
            f"unexpected header in {csv_path.name}; "
            f"got columns {list(df.columns[:6])}"
        )

    # Build datetime index from "1/1/2016", "12:00:00 AM"
    dt = pd.to_datetime(df["Date"].astype(str) + " " + df["Time"].astype(str),
                        format="%m/%d/%Y %I:%M:%S %p")

    # Match every "Bus NNNN #L {MW,MVAR}" load column
    pat = re.compile(r"^Bus\s+(\d+)\s+#(\d+)\s+(MW|MVAR)$")
    matches = []
    for c in df.columns:
        if not isinstance(c, str):
            continue
        m = pat.match(c)
        if m is not None:
            matches.append((c, int(m.group(1)), int(m.group(2))))
    if not matches:
        raise ValueError(f"no per-bus 'Bus N #L MW/MVAR' columns found in {csv_path.name}")

    raw = df[[c for c, *_ in matches]].apply(pd.to_numeric, errors="coerce")
    raw.index = dt

    if aggregate_by_bus:
        # Sum multiple individual loads per bus
        col_to_bus = {c: bid for c, bid, _ in matches}
        bus_series = pd.Index([col_to_bus[c] for c in raw.columns])
        out = raw.T.groupby(bus_series).sum().T
        out.columns.name = "BUS_I"
        return out

    # Keep per-load granularity: columns = MultiIndex (bus_id, load_id)
    raw.columns = pd.MultiIndex.from_tuples(
        [(bid, lid) for _, bid, lid in matches], names=["BUS_I", "LOAD_I"]
    )
    return raw


def load_bus_coordinates_from_aux(aux_path: str | Path) -> pd.DataFrame:
    """Parse PowerWorld AUX for bus -> (latitude, longitude) mapping.

    The AUX file has two relevant blocks:
        Substation : SubNum, SubName, SubID, Latitude, Longitude, ...
        Bus        : BusNum, ..., SubNum, ...
    We join Bus.SubNum -> Substation.(Latitude, Longitude) and return a
    DataFrame indexed by BusNum with columns Latitude / Longitude.
    """
    import re
    text = Path(aux_path).read_text(encoding="utf-8", errors="replace")

    def _extract_block(block_name: str) -> tuple[list[str], list[str]]:
        m = re.search(rf"DATA \({block_name},\s*\[(.*?)\]\)\s*\{{(.*?)\}}",
                      text, flags=re.DOTALL)
        if m is None:
            raise ValueError(f"AUX missing block {block_name}")
        cols = [c.strip() for c in m.group(1).replace("\n", " ").split(",")]
        body_lines = [ln.strip() for ln in m.group(2).strip().splitlines()
                      if ln.strip() and not ln.strip().startswith("//")]
        return cols, body_lines

    # PowerWorld AUX uses whitespace-separated values with quoted strings;
    # we approximate parsing by treating each row as space-separated tokens
    # while keeping quoted substrings together.
    def _tokens(line: str) -> list[str]:
        out, buf, in_quote = [], [], False
        for ch in line:
            if ch == '"':
                in_quote = not in_quote
                buf.append(ch)
            elif ch.isspace() and not in_quote:
                if buf:
                    out.append("".join(buf))
                    buf = []
            else:
                buf.append(ch)
        if buf:
            out.append("".join(buf))
        return out

    sub_cols, sub_rows = _extract_block("Substation")
    sub_data: dict[int, tuple[float, float]] = {}
    for ln in sub_rows:
        toks = _tokens(ln)
        if len(toks) < 5:
            continue
        try:
            sn = int(toks[0])
            lat = float(toks[3])
            lon = float(toks[4])
            sub_data[sn] = (lat, lon)
        except (ValueError, IndexError):
            continue

    bus_cols, bus_rows = _extract_block("Bus")
    sub_idx = bus_cols.index("SubNum") if "SubNum" in bus_cols else None
    if sub_idx is None:
        raise ValueError("Bus block missing SubNum column")

    rows: list[tuple[int, float, float]] = []
    for ln in bus_rows:
        toks = _tokens(ln)
        if len(toks) <= sub_idx:
            continue
        try:
            bus_num = int(toks[0])
            sub_num = int(toks[sub_idx])
        except (ValueError, IndexError):
            continue
        if sub_num in sub_data:
            lat, lon = sub_data[sub_num]
            rows.append((bus_num, lat, lon))
    return (pd.DataFrame(rows, columns=["BusNum", "Latitude", "Longitude"])
              .set_index("BusNum"))


def build_electrical_graph(branch: pd.DataFrame, weight: str = "BR_X"):
    """Networkx graph over buses; edge weight = chosen branch impedance column.

    BR_X (reactance, p.u.) is the standard "electrical distance" metric in
    transmission analysis (Cotilla-Sanchez 2012). BR_R (resistance) is also a
    valid alternative for radial systems. The graph is undirected; parallel
    branches between the same pair of buses are reduced via parallel-impedance:
    z_eff = 1 / (sum 1/z_i).
    """
    import networkx as nx

    if weight not in branch.columns:
        raise ValueError(f"branch.csv lacks '{weight}'; have {list(branch.columns)[:6]}")

    G = nx.Graph()
    for _, row in branch.iterrows():
        u, v = int(row["F_BUS"]), int(row["T_BUS"])
        z = float(row[weight])
        if not np.isfinite(z) or z <= 0:
            z = 1e-3  # near-zero impedance buses (transformers etc.)
        if G.has_edge(u, v):
            # parallel impedances
            z_old = G[u][v]["weight"]
            z_par = 1.0 / (1.0 / z_old + 1.0 / z)
            G[u][v]["weight"] = z_par
        else:
            G.add_edge(u, v, weight=z)
    return G
