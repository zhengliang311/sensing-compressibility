"""Build SimBench 15-min power-flow caches for the European power branch.

This script is the SimBench counterpart of the TAMU voltage and EEA/WebTRIS
cache builders.  It intentionally imports simbench/pandapower lazily so that the
file can be checked and committed before the compute environment is prepared.

The output cache contract is:

    X_raw, X, dates, coords, W_dist, W_road, W_corr, W_mi, W_gran, W_layer5, meta

`X_raw` is bus-voltage magnitude in p.u. from pandapower AC power-flow results.
`X` is the mean-centered voltage signal used for spectral analysis.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import pickle
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import scipy.sparse as sp
from tqdm.auto import tqdm

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sensingcompress.graphs import correlation_pearson, granger_causality, mutual_information
from scripts.revision.webtris_12week_cache import (
    checkpointed_screened_granger,
    checkpointed_screened_mutual_information,
)

CACHE_DIR = REPO_ROOT / "data" / "path_b_cache_external"
CHECKPOINT_DIR = REPO_ROOT / "data" / "simbench" / "checkpoints"
REGISTRY = REPO_ROOT / "configs" / "fullscale_systems_registry.csv"


def safe_checkpoint_tag(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", text)


@dataclass(frozen=True)
class ScaleSpec:
    scale_id: str
    scope_label: str
    default_code: str
    code_tokens: tuple[str, ...]
    spatial_scope: str


SCALES = {
    "L0": ScaleSpec(
        "simbench_power_L0",
        "simbench_power_L0",
        "1-HVMV-mixed-all-0-sw",
        ("HVMV", "mixed", "all"),
        "SimBench mid-scale HV/MV mixed benchmark candidate",
    ),
    "L1": ScaleSpec(
        "simbench_power_L1",
        "simbench_power_L1",
        "1-MVLV-rural-all-0-sw",
        ("MVLV", "rural", "all"),
        "SimBench aggregate rural MV/LV benchmark candidate",
    ),
    "L2": ScaleSpec(
        "simbench_power_L2",
        "simbench_power_L2",
        "1-MVLV-urban-all-0-sw",
        ("MVLV", "urban", "all"),
        "SimBench aggregate urban MV/LV benchmark candidate",
    ),
}


def require_module(name: str) -> None:
    if importlib.util.find_spec(name) is None:
        raise SystemExit(
            f"Missing required package `{name}`. Install the SimBench power "
            "environment first, e.g. `pip install simbench pandapower` in the "
            "dedicated experiment environment."
        )


def load_power_modules() -> tuple[Any, Any]:
    require_module("simbench")
    require_module("pandapower")
    import simbench  # type: ignore
    import pandapower as pp  # type: ignore

    return simbench, pp


def parse_scale_code(values: list[str] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in values or []:
        if "=" not in item:
            raise SystemExit(f"--scale-code must look like L0=simbench_code, got {item!r}")
        key, value = item.split("=", 1)
        key = key.strip().upper()
        if key not in SCALES:
            raise SystemExit(f"unknown scale key {key!r}; expected one of {sorted(SCALES)}")
        out[key] = value.strip()
    return out


def available_codes(simbench: Any) -> list[str]:
    if hasattr(simbench, "get_available_simbench_codes"):
        codes = simbench.get_available_simbench_codes()
        return sorted(map(str, codes))
    if hasattr(simbench, "collect_all_simbench_codes"):
        codes = simbench.collect_all_simbench_codes()
        return sorted(map(str, codes))
    raise SystemExit(
        "Installed simbench package does not expose a known code-listing API "
        "(get_available_simbench_codes or collect_all_simbench_codes)."
    )


def choose_code(simbench: Any, spec: ScaleSpec, explicit: str | None) -> str:
    if explicit:
        return explicit
    try:
        codes = available_codes(simbench)
    except SystemExit:
        return spec.default_code
    if spec.default_code in codes:
        return spec.default_code
    for code in codes:
        if any(token.lower() in code.lower() for token in spec.code_tokens):
            return code
    raise SystemExit(
        f"Could not choose a SimBench code for {spec.scale_id}. Run with "
        "`--list-codes` and pass `--scale-code Lx=<code>` explicitly."
    )


def list_codes() -> None:
    simbench, _ = load_power_modules()
    codes = available_codes(simbench)
    for code in codes:
        print(code)


def get_abs_profile(abs_values: Any, element: str, variable: str) -> pd.DataFrame | None:
    """Return a profile dataframe from several SimBench API shapes."""
    keys = [
        (element, variable),
        f"{element}.{variable}",
        f"{element}_{variable}",
        variable,
    ]
    if isinstance(abs_values, dict):
        for key in keys:
            if key in abs_values and isinstance(abs_values[key], pd.DataFrame):
                return abs_values[key].copy()
        nested = abs_values.get(element)
        if isinstance(nested, dict) and variable in nested and isinstance(nested[variable], pd.DataFrame):
            return nested[variable].copy()
    return None


def absolute_profiles(simbench: Any, net: Any) -> Any:
    if not hasattr(simbench, "get_absolute_values"):
        raise SystemExit(
            "Installed simbench package does not expose get_absolute_values(); "
            "cannot build 15-min power-flow profiles."
        )
    try:
        return simbench.get_absolute_values(net, profiles_instead_of_study_cases=True)
    except TypeError:
        return simbench.get_absolute_values(net)


def profile_length(abs_values: Any) -> int:
    if isinstance(abs_values, dict):
        for value in abs_values.values():
            if isinstance(value, pd.DataFrame):
                return int(value.shape[0])
            if isinstance(value, dict):
                for nested in value.values():
                    if isinstance(nested, pd.DataFrame):
                        return int(nested.shape[0])
    raise SystemExit("Could not infer SimBench profile length from get_absolute_values().")


def align_profile_columns(df: pd.DataFrame, index: pd.Index) -> pd.Series:
    cols = pd.Index(df.columns)
    common = cols.intersection(index)
    if len(common) == 0:
        common = pd.Index([c for c in cols if str(c).isdigit() and int(c) in set(map(int, index))])
    return common


def apply_time_step_profiles(net: Any, abs_values: Any, t: int) -> None:
    for element, variables in {
        "load": ("p_mw", "q_mvar"),
        "sgen": ("p_mw", "q_mvar"),
        "gen": ("p_mw", "vm_pu"),
        "storage": ("p_mw", "q_mvar"),
    }.items():
        if not hasattr(net, element):
            continue
        table = getattr(net, element)
        if not isinstance(table, pd.DataFrame) or table.empty:
            continue
        for variable in variables:
            if variable not in table.columns:
                continue
            profile = get_abs_profile(abs_values, element, variable)
            if profile is None or profile.empty:
                continue
            common = align_profile_columns(profile, table.index)
            if len(common) == 0:
                continue
            table.loc[common.astype(table.index.dtype, copy=False), variable] = profile.loc[profile.index[t], common].to_numpy(float)


def parse_geo_point(value: Any) -> tuple[float, float]:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return np.nan, np.nan
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return np.nan, np.nan
    if isinstance(value, dict):
        coords = value.get("coordinates")
        if isinstance(coords, (list, tuple)) and len(coords) >= 2:
            try:
                return float(coords[0]), float(coords[1])
            except (TypeError, ValueError):
                return np.nan, np.nan
    return np.nan, np.nan


def bus_coordinate_frame(net: Any, bus_ids: list[int]) -> pd.DataFrame:
    bus_meta = net.bus.loc[bus_ids].copy()
    keep_cols = [c for c in ["vn_kv", "zone", "in_service", "voltLvl", "substation", "subnet"] if c in bus_meta.columns]
    coords = bus_meta[keep_cols].copy()
    coords["bus_id"] = bus_ids
    if "geo" in bus_meta.columns:
        lon_lat = [parse_geo_point(value) for value in bus_meta["geo"].tolist()]
        coords["lon"] = [xy[0] for xy in lon_lat]
        coords["lat"] = [xy[1] for xy in lon_lat]
        coords["geo_source"] = "simbench_bus_geo"
    return coords


def branch_weight(row: pd.Series) -> float:
    r = float(row.get("r_ohm_per_km", 0.0) or 0.0)
    x = float(row.get("x_ohm_per_km", 0.0) or 0.0)
    length = float(row.get("length_km", 1.0) or 1.0)
    z = float(np.hypot(r, x) * max(length, 1e-6))
    return z if z > 0 else 1.0


def electrical_distance_graph(net: Any, bus_ids: list[int], *, k: int) -> sp.csr_matrix:
    import networkx as nx

    graph = nx.Graph()
    graph.add_nodes_from(bus_ids)
    bus_set = set(bus_ids)
    if hasattr(net, "line") and isinstance(net.line, pd.DataFrame):
        for _, row in net.line.iterrows():
            if not bool(row.get("in_service", True)):
                continue
            u = int(row["from_bus"])
            v = int(row["to_bus"])
            if u in bus_set and v in bus_set:
                graph.add_edge(u, v, weight=branch_weight(row))
    if hasattr(net, "trafo") and isinstance(net.trafo, pd.DataFrame):
        for _, row in net.trafo.iterrows():
            if not bool(row.get("in_service", True)):
                continue
            u = int(row["hv_bus"])
            v = int(row["lv_bus"])
            if u in bus_set and v in bus_set:
                graph.add_edge(u, v, weight=1.0)

    pos = {bus_id: i for i, bus_id in enumerate(bus_ids)}
    rows: list[int] = []
    cols: list[int] = []
    data: list[float] = []
    for bus_id in bus_ids:
        i = pos[bus_id]
        try:
            lengths = nx.single_source_dijkstra_path_length(graph, bus_id, weight="weight")
        except Exception:
            lengths = {}
        neighbours = [(other, dist) for other, dist in lengths.items() if other != bus_id and other in pos and np.isfinite(dist)]
        neighbours.sort(key=lambda item: item[1])
        for other, dist in neighbours[:k]:
            j = pos[other]
            rows.append(i)
            cols.append(j)
            data.append(float(np.exp(-float(dist) / max(float(np.median([d for _, d in neighbours[:k]]) if neighbours else 1.0), 1e-9))))
    W = sp.csr_matrix((data, (rows, cols)), shape=(len(bus_ids), len(bus_ids)))
    W = W.maximum(W.T)
    W.setdiag(0.0)
    W.eliminate_zeros()
    return W.tocsr()


def run_powerflow_timeseries(
    net: Any,
    pp: Any,
    abs_values: Any,
    *,
    max_steps: int | None,
    continue_on_fail: bool,
    checkpoint_dir: Path | None,
    checkpoint_name: str,
    checkpoint_every: int,
) -> tuple[np.ndarray, pd.DatetimeIndex, list[int], dict[str, int]]:
    n_steps = profile_length(abs_values)
    if max_steps is not None:
        n_steps = min(n_steps, int(max_steps))
    bus_ids = list(map(int, net.bus.index))
    stats = {"failed_powerflows": 0}
    done = np.zeros(n_steps, dtype=bool)
    if checkpoint_dir is None:
        X = np.full((n_steps, len(bus_ids)), np.nan, dtype=np.float64)
        data_path = done_path = stats_path = None
    else:
        checkpoint_dir.mkdir(parents=True, exist_ok=True)
        data_path = checkpoint_dir / f"{checkpoint_name}_powerflow_X.npy"
        done_path = checkpoint_dir / f"{checkpoint_name}_powerflow_done.npy"
        stats_path = checkpoint_dir / f"{checkpoint_name}_powerflow_stats.json"
        if data_path.exists():
            X = np.lib.format.open_memmap(data_path, mode="r+")
            if X.shape != (n_steps, len(bus_ids)):
                raise RuntimeError(f"Power-flow checkpoint shape mismatch: {X.shape} vs {(n_steps, len(bus_ids))}")
            if done_path.exists():
                done = np.load(done_path).astype(bool)
                if done.shape != (n_steps,):
                    raise RuntimeError(f"Power-flow done checkpoint shape mismatch: {done.shape} vs {(n_steps,)}")
            if stats_path.exists():
                with open(stats_path, encoding="utf-8") as f:
                    stats.update(json.load(f))
            print(f"  resume power-flow checkpoint: {int(done.sum())}/{n_steps} steps done", flush=True)
        else:
            X = np.lib.format.open_memmap(data_path, mode="w+", dtype=np.float64, shape=(n_steps, len(bus_ids)))
            X[:] = np.nan
            X.flush()

    has_previous_solution = False
    iterator = tqdm(range(n_steps), desc=f"SimBench power-flow {checkpoint_name}", unit="step")
    for t in iterator:
        if bool(done[t]):
            continue
        apply_time_step_profiles(net, abs_values, t)
        try:
            pp.runpp(net, init="results" if has_previous_solution else "auto", calculate_voltage_angles=True)
            X[t, :] = net.res_bus.loc[bus_ids, "vm_pu"].to_numpy(dtype=np.float64)
            has_previous_solution = True
        except Exception:
            stats["failed_powerflows"] += 1
            if not continue_on_fail:
                if done_path is not None and stats_path is not None:
                    np.save(done_path, done)
                    with open(stats_path, "w", encoding="utf-8") as f:
                        json.dump(stats, f, indent=2)
                raise
        done[t] = True
        if checkpoint_every > 0 and (int(done.sum()) % int(checkpoint_every) == 0):
            if hasattr(X, "flush"):
                X.flush()
            if done_path is not None and stats_path is not None:
                np.save(done_path, done)
                with open(stats_path, "w", encoding="utf-8") as f:
                    json.dump(stats, f, indent=2)
        iterator.set_postfix(done=int(done.sum()), failed=int(stats["failed_powerflows"]))
    if hasattr(X, "flush"):
        X.flush()
    if done_path is not None and stats_path is not None:
        np.save(done_path, done)
        with open(stats_path, "w", encoding="utf-8") as f:
            json.dump(stats, f, indent=2)
    dates = pd.date_range("2016-01-01", periods=n_steps, freq="15min")
    return np.asarray(X), dates, bus_ids, stats


def finite_filter(X_raw: np.ndarray, bus_ids: list[int], min_completeness: float) -> tuple[np.ndarray, list[int], np.ndarray]:
    finite = np.isfinite(X_raw)
    completeness = finite.mean(axis=0)
    keep = completeness >= float(min_completeness)
    X = X_raw[:, keep].copy()
    kept_ids = [bus_id for bus_id, ok in zip(bus_ids, keep) if bool(ok)]
    for j in range(X.shape[1]):
        s = pd.Series(X[:, j])
        X[:, j] = s.interpolate(limit_direction="both").to_numpy(dtype=np.float64)
    if not np.isfinite(X).all():
        raise RuntimeError("Non-finite values remain after SimBench interpolation.")
    return X, kept_ids, completeness[keep]


def build_layer5(X: np.ndarray, *, slices: int, k: int) -> list[sp.csr_matrix]:
    out: list[sp.csr_matrix] = []
    edges = np.linspace(0, X.shape[0], slices + 1, dtype=int)
    for lo, hi in zip(edges[:-1], edges[1:]):
        if hi - lo < 24:
            continue
        out.append(correlation_pearson(X[lo:hi], k=k))
    return out


def update_registry_row(spec: ScaleSpec, cache_path: Path, X: np.ndarray, *, code: str) -> None:
    rows: list[dict[str, str]] = []
    if REGISTRY.exists():
        with open(REGISTRY, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    fieldnames = [
        "system",
        "scale_id",
        "role",
        "cache_status",
        "cache_path",
        "T",
        "N",
        "sampling",
        "spatial_scope",
        "temporal_scope",
        "notes",
    ]
    row = {
        "system": "power",
        "scale_id": spec.scale_id,
        "role": "main_or_ed",
        "cache_status": "local",
        "cache_path": str(cache_path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "T": str(X.shape[0]),
        "N": str(X.shape[1]),
        "sampling": "15min",
        "spatial_scope": spec.spatial_scope,
        "temporal_scope": "SimBench full-year 15-min profile horizon",
        "notes": f"European power candidate; simbench_code={code}; signal=vm_pu",
    }
    replaced = False
    for idx, old in enumerate(rows):
        if old.get("scale_id") == spec.scale_id:
            rows[idx] = row
            replaced = True
            break
    if not replaced:
        rows.append(row)
    with open(REGISTRY, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_cache(scale_key: str, args: argparse.Namespace) -> Path:
    t0 = time.time()
    simbench, pp = load_power_modules()
    scale_codes = parse_scale_code(args.scale_code)
    spec = SCALES[scale_key]
    code = choose_code(simbench, spec, scale_codes.get(scale_key))
    print(f"=== SimBench {scale_key}: {spec.scale_id} code={code} ===", flush=True)
    run_tag = safe_checkpoint_tag(f"{code}_T{args.max_steps or 'full'}")
    ckpt_dir = CHECKPOINT_DIR / spec.scale_id / run_tag
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    net = simbench.get_simbench_net(code)
    abs_values = absolute_profiles(simbench, net)
    X_pf, dates, bus_ids_all, stats = run_powerflow_timeseries(
        net,
        pp,
        abs_values,
        max_steps=args.max_steps,
        continue_on_fail=args.continue_on_fail,
        checkpoint_dir=None if args.no_powerflow_checkpoint else ckpt_dir,
        checkpoint_name=f"{spec.scale_id}_{run_tag}",
        checkpoint_every=args.powerflow_checkpoint_every,
    )
    X_raw, bus_ids, completeness = finite_filter(X_pf, bus_ids_all, args.min_completeness)
    X = X_raw - X_raw.mean(axis=0, keepdims=True)
    print(f"  retained voltage buses: N={X.shape[1]} of {len(bus_ids_all)}, T={X.shape[0]}", flush=True)
    if X.shape[1] < 8:
        raise RuntimeError("Too few buses retained for graph analysis.")

    W_elec = electrical_distance_graph(net, bus_ids, k=args.layer_k)
    W_corr = correlation_pearson(X, k=args.layer_k)
    mi_knn = int(min(args.mi_knn, max(1, X.shape[0] - 1)))
    if mi_knn != int(args.mi_knn):
        print(f"  adjusted MI k_neighbors for short smoke run: {args.mi_knn} -> {mi_knn}", flush=True)
    if args.mi_mode == "full":
        W_mi = mutual_information(X, k_neighbors=mi_knn, k=args.layer_k)
        Wg_dir = granger_causality(X, max_lag=args.granger_lag, alpha=args.granger_alpha)
        W_gran = Wg_dir.maximum(Wg_dir.T)
    else:
        W_mi = checkpointed_screened_mutual_information(
            X,
            ckpt_dir,
            [W_elec],
            pearson_screen_k=args.pearson_screen_k,
            k_neighbors=mi_knn,
            k=args.layer_k,
            n_jobs=args.n_jobs,
            batch_size=args.batch_size,
        )
        W_gran = checkpointed_screened_granger(
            X,
            ckpt_dir,
            [W_elec],
            pearson_screen_k=args.pearson_screen_k,
            max_lag=args.granger_lag,
            alpha=args.granger_alpha,
            n_jobs=args.n_jobs,
            batch_size=args.batch_size,
        )
    W_layer5 = build_layer5(X, slices=args.layer5_slices, k=args.layer_k)

    coords = bus_coordinate_frame(net, bus_ids)
    cache = {
        "X": X,
        "X_raw": X_raw,
        "dates": dates,
        "coords": coords,
        "bus_ids": bus_ids,
        "W_dist": W_elec,
        "W_road": W_elec,
        "W_corr": W_corr,
        "W_mi": W_mi,
        "W_gran": W_gran,
        "W_layer5": W_layer5,
        "meta": {
            "system": "simbench",
            "scale_id": spec.scale_id,
            "simbench_code": code,
            "signal": "voltage_vm_pu",
            "source": "SimBench + pandapower AC power flow",
            "N": int(X.shape[1]),
            "T": int(X.shape[0]),
            "sampling": "15min",
            "min_completeness": float(args.min_completeness),
            "failed_powerflows": int(stats["failed_powerflows"]),
            "mi_mode": args.mi_mode,
            "geo_source": "simbench_bus_geo" if {"lon", "lat"}.issubset(coords.columns) else "not_available",
            "checkpoint_tag": run_tag,
        },
    }
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    out = CACHE_DIR / f"{spec.scale_id}_15min_vm_pu_N{X.shape[1]}_T{X.shape[0]}.pkl"
    with open(out, "wb") as f:
        pickle.dump(cache, f, protocol=pickle.HIGHEST_PROTOCOL)
    if args.update_registry:
        update_registry_row(spec, out, X, code=code)
    print(f"  cached {out} ({out.stat().st_size / 1024 / 1024:.1f} MB) in {time.time() - t0:.1f}s", flush=True)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale", choices=[*SCALES.keys(), "all"], default="all")
    parser.add_argument("--scale-code", action="append", help="Override SimBench code, e.g. L0=1-LV-rural1--0-sw")
    parser.add_argument("--list-codes", action="store_true")
    parser.add_argument("--max-steps", type=int, default=None, help="Limit profile steps for smoke tests.")
    parser.add_argument("--min-completeness", type=float, default=0.95)
    parser.add_argument("--layer-k", type=int, default=8)
    parser.add_argument("--mi-mode", choices=["screened", "full"], default="screened")
    parser.add_argument("--mi-knn", type=int, default=5)
    parser.add_argument("--pearson-screen-k", type=int, default=32)
    parser.add_argument("--granger-lag", type=int, default=3)
    parser.add_argument("--granger-alpha", type=float, default=0.05)
    parser.add_argument("--layer5-slices", type=int, default=12)
    parser.add_argument("--n-jobs", type=int, default=-1)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--continue-on-fail", action="store_true")
    parser.add_argument("--no-powerflow-checkpoint", action="store_true")
    parser.add_argument("--powerflow-checkpoint-every", type=int, default=256)
    parser.add_argument("--update-registry", action="store_true")
    args = parser.parse_args()

    if args.list_codes:
        list_codes()
        return

    scale_keys = list(SCALES) if args.scale == "all" else [args.scale]
    for key in scale_keys:
        build_cache(key, args)


if __name__ == "__main__":
    main()
