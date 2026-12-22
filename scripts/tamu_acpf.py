"""TAMU ACTIVSg2000 AC power-flow run -> N=2000 voltage time series.

Per 立项书 §10.2 line 444 the proposal-aligned PMU sensor signal is the bus
voltage magnitude |V|. The TAMU public CSV gives loads (1125 buses) but not
voltages; voltages must be solved via AC power flow at every timestep.

We use pypower's runpf directly (skipping pandapower's MATPOWER converter
which has read-only-array + pandas-2.3-dtype bugs in v3.4). pypower runs an
8784-hour full-year sim in ~7-15 minutes thanks to vectorised Newton-Raphson.

PPC format note: loads are encoded directly in bus[:, 2] (Pd MW) and
bus[:, 3] (Qd MVAR), aggregated per bus. Multiple individual loads on the
same bus must be summed before injection.

Pipeline:
  1. Load case_ACTIVSg2000.m via matpowercaseframes -> writable ppc dict
  2. Read bus-aggregated MW + MVAR time series
  3. Match CSV bus_ids to ppc bus row indices
  4. For each hour: set ppc['bus'][i, 2/3], runpf, record V_m
  5. Add ~0.5% Gaussian noise (PMU IEEE C37.118-2011 precision)
  6. Save (T, 2000) voltage matrix as data/tamu/voltage_2016_N2000.npy
"""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
TAMU_DIR  = REPO_ROOT / "data" / "tamu"
CASE_M    = TAMU_DIR / "case_ACTIVSg2000.m"
TS_MW_CSV   = TAMU_DIR / "Time Series" / "ACTIVISg2000_load_time_series_MW.csv"
TS_MVAR_CSV = TAMU_DIR / "Time Series" / "ACTIVISg2000_load_time_series_MVAR.csv"
OUT_NPY      = TAMU_DIR / "voltage_2016_N2000.npy"
OUT_BUS_NPY  = TAMU_DIR / "voltage_2016_N2000_bus_ids.npy"
OUT_DATES_PKL = TAMU_DIR / "voltage_2016_N2000_dates.pkl"

PMU_NOISE_REL = 0.005     # 0.5% relative noise (IEEE C37.118-2011 typical TVE)


def main() -> None:
    print("=== TAMU ACTIVSg2000 AC power-flow run (N=2000 voltage) ===", flush=True)
    t0 = time.time()

    # 0) numpy.in1d alias (pypower 5.1.19 hasn't been updated for numpy 2.x)
    np.in1d = np.isin

    # 1) Load case via matpowercaseframes -> writable ppc dict
    from matpowercaseframes import CaseFrames
    print(f"  loading case from {CASE_M.name} ...", flush=True)
    mpc = CaseFrames(str(CASE_M))
    ppc = {
        "version": "2",
        "baseMVA": float(mpc.baseMVA),
        "bus":    np.array(mpc.bus.values,    dtype=np.float64, copy=True),
        "branch": np.array(mpc.branch.values, dtype=np.float64, copy=True),
        "gen":    np.array(mpc.gen.values,    dtype=np.float64, copy=True),
    }
    bus_ids = ppc["bus"][:, 0].astype(int)        # column 0 = BUS_I
    N_bus = len(bus_ids)
    bus_id_to_row = {int(b): i for i, b in enumerate(bus_ids)}
    print(f"    bus={ppc['bus'].shape}, branch={ppc['branch'].shape}, "
          f"gen={ppc['gen'].shape}, baseMVA={ppc['baseMVA']:.0f}", flush=True)

    # 2) Read bus-aggregated time series (sum multiple loads on same bus)
    from sensingcompress.data.loaders import load_tamu_loads_mw
    print(f"  reading bus-aggregated MW + MVAR time series ...", flush=True)
    p_ts = load_tamu_loads_mw(TS_MW_CSV,   aggregate_by_bus=True)   # (T, n_bus_csv)
    q_ts = load_tamu_loads_mw(TS_MVAR_CSV, aggregate_by_bus=True)
    assert p_ts.shape == q_ts.shape and (p_ts.columns == q_ts.columns).all()
    T, n_bus_csv = p_ts.shape
    print(f"    P shape = {p_ts.shape}; "
          f"window {p_ts.index[0]} -> {p_ts.index[-1]}", flush=True)

    # 3) CSV bus -> ppc bus-row mapping
    csv_buses = [int(b) for b in p_ts.columns]
    ppc_rows = np.array([bus_id_to_row.get(b, -1) for b in csv_buses], dtype=int)
    matched = (ppc_rows >= 0).sum()
    print(f"    matched {matched}/{n_bus_csv} CSV buses to ppc rows", flush=True)
    if matched < n_bus_csv:
        unmatched = [csv_buses[i] for i in range(n_bus_csv) if ppc_rows[i] < 0]
        print(f"    WARNING: unmatched CSV buses: {unmatched[:10]}{'...' if len(unmatched)>10 else ''}", flush=True)

    valid_mask = ppc_rows >= 0

    # Snapshot: case static load vs CSV t=0
    p_static = ppc["bus"][:, 2].copy()
    q_static = ppc["bus"][:, 3].copy()
    g_static = ppc["gen"][:, 1].copy()         # baseline generator dispatch (Pg)
    case_total_pd = float(p_static.sum())
    case_total_pg = float(g_static.sum())
    print(f"    case baseline: total Pd={case_total_pd:.0f} MW, "
          f"total Pg={case_total_pg:.0f} MW", flush=True)
    print(f"    CSV t=0 total: P={p_ts.iloc[0].to_numpy()[valid_mask].sum():.0f} MW, "
          f"Q={q_ts.iloc[0].to_numpy()[valid_mask].sum():.0f} MVAR", flush=True)
    print(f"    -> proportional dispatch: gen Pg scaled by Pd_hour/Pd_case each step", flush=True)

    # 4) AC PF loop
    from pypower.api import ppoption, runpf
    ppopt = ppoption(VERBOSE=0, OUT_ALL=0, PF_DC=0, PF_MAX_IT=30)

    V = np.full((T, N_bus), np.nan, dtype=np.float64)
    converged = np.zeros(T, dtype=bool)
    print(f"\n  starting AC PF on {T} hours ...", flush=True)
    t1 = time.time()
    last_V = None
    valid_csv_idx = np.where(valid_mask)[0]
    valid_ppc_rows = ppc_rows[valid_mask]

    for t in range(T):
        # Reset to case defaults, then write CSV values for matched buses
        ppc["bus"][:, 2] = p_static
        ppc["bus"][:, 3] = q_static
        ppc["bus"][valid_ppc_rows, 2] = p_ts.iloc[t].to_numpy()[valid_csv_idx]
        ppc["bus"][valid_ppc_rows, 3] = q_ts.iloc[t].to_numpy()[valid_csv_idx]
        # Proportional generation scaling: ramp all gens by load_hour / load_case
        # to keep AC power balance approximately closed (slack absorbs residual)
        load_factor = ppc["bus"][:, 2].sum() / case_total_pd
        ppc["gen"][:, 1] = g_static * load_factor

        try:
            res, success = runpf(ppc, ppopt)
            if success:
                V[t, :] = res["bus"][:, 7]            # column 7 = Vm (p.u.)
                converged[t] = True
                last_V = V[t, :].copy()
            else:
                if last_V is not None:
                    V[t, :] = last_V
                else:
                    V[t, :] = 1.0
        except Exception as e:
            if last_V is not None:
                V[t, :] = last_V
            else:
                V[t, :] = 1.0
            if t < 10 or (t % 500 == 0 and t > 0):
                print(f"    [t={t}] runpf exception: {type(e).__name__}: {e}", flush=True)

        if (t + 1) % 500 == 0:
            elapsed = time.time() - t1
            rate = (t + 1) / elapsed
            eta = (T - t - 1) / rate
            print(f"    [{t+1:>5d}/{T}] hours done; converged {converged[:t+1].sum()}/{t+1}  "
                  f"({rate:.1f}/s, ETA {eta/60:.1f} min)", flush=True)

    n_conv = int(converged.sum())
    print(f"\n  AC PF complete: {n_conv}/{T} hours converged ({n_conv/T:.1%}); "
          f"wall {(time.time()-t1)/60:.1f} min", flush=True)

    # 5) Add PMU noise
    rng = np.random.default_rng(42)
    V_noisy = V + rng.normal(0, PMU_NOISE_REL * V.mean(), V.shape)
    print(f"  added {PMU_NOISE_REL*100:.1f}% Gaussian noise (PMU IEEE C37.118-2011)")
    print(f"  V stats noisy: min={V_noisy.min():.3f}, max={V_noisy.max():.3f}, "
          f"mean={V_noisy.mean():.3f}, std={V_noisy.std():.4f}")

    # 6) Save
    np.save(OUT_NPY, V_noisy)
    np.save(OUT_BUS_NPY, bus_ids)
    p_ts.index.to_series().to_pickle(OUT_DATES_PKL)
    print(f"  saved voltage matrix: {OUT_NPY} ({OUT_NPY.stat().st_size/1024/1024:.1f} MB)")
    print(f"  saved bus IDs:         {OUT_BUS_NPY}")
    print(f"  saved dates:           {OUT_DATES_PKL}")
    print(f"  total wall time: {(time.time()-t0)/60:.1f} min")


if __name__ == "__main__":
    main()
