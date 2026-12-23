"""Read-only HPC metadata, physical-gauge alias, harmonization, and cutoff audit.

Strictly inspects static station registries, variable/unit metadata, and timestamp
bounds across existing HPC caches WITHOUT reading or summarizing any post-cutoff
sealed measurement values. Also runs a bounded future-row perturbation invariance
check on developmental PeMS raw files when present.
"""

from __future__ import annotations

import argparse
import gc
import gzip
import json
import pickle
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sensingcompress.v2 import exposure_ledger as el
from sensingcompress.v2 import receipts


CACHE_SPECS = [
    # F1: US Traffic (PeMS)
    ("F1_pems_L0", "F1", "pems", "L0", "sensing-compressibility-node007/data/path_b_cache_fullscale/pems_d4_fwy101_L0_20260413_20260510_N673.pkl"),
    ("F1_pems_L1", "F1", "pems", "L1", "sensing-compressibility-node007/data/path_b_cache_fullscale/pems_d4_all_mainline_L1_20260413_20260510_N2291.pkl"),
    ("F1_pems_L2", "F1", "pems", "L2", "sensing-compressibility-node007/data/path_b_cache_fullscale/pems_04050607_mainline_20260413_20260510_N5295.pkl"),
    # F2: EU Traffic (WebTRIS UK)
    ("F2_webtris_L0", "F2", "webtris", "L0", "sensing-compressibility-webtris/data/path_b_cache_external/webtris_m25_L0_20240101_20240324.pkl"),
    ("F2_webtris_L1", "F2", "webtris", "L1", "sensing-compressibility-webtris/data/path_b_cache_external/webtris_major_motorways_L1_20240101_20240324.pkl"),
    ("F2_webtris_L2", "F2", "webtris", "L2", "sensing-compressibility-webtris/data/path_b_cache_external/webtris_all_active_L2_20240101_20240324.pkl"),
    # F3: US Air Quality (EPA PM2.5) + historical Round 2 / legacy caches
    ("F3_epa_L0", "F3", "epa", "L0", "sensing-compressibility-node007/data/path_b_cache_external/epa_hourly_pm25_california_L0_site_mean_c050_gap720_gmt_20180101_20241231.pkl"),
    ("F3_epa_L1", "F3", "epa", "L1", "sensing-compressibility-node007/data/path_b_cache_external/epa_hourly_pm25_west_us_L1_site_mean_c050_gap720_gmt_20180101_20241231.pkl"),
    ("F3_epa_L2", "F3", "epa", "L2", "sensing-compressibility-node007/data/path_b_cache_external/epa_hourly_pm25_us_L2_site_mean_c050_gap720_gmt_20180101_20241231.pkl"),
    ("F3_epa_hist_multiyear_N689", "F3", "epa_hist", "HIST", "sensing-compressibility-node007/data/path_b_cache/epa_us_multiyear_N689.pkl"),
    ("F3_epa_hist_2024_N807", "F3", "epa_hist", "HIST", "sensing-compressibility-node007/data/path_b_cache/epa_us_2024_N807.pkl"),
    ("F3_epa_hist_ca_2024_N103", "F3", "epa_hist", "HIST", "sensing-compressibility-node007/data/path_b_cache/epa_ca_2024_N103.pkl"),
    # F4: EU Air Quality (EEA PM2.5)
    ("F4_eea_L0", "F4", "eea", "L0", "sensing-compressibility-webtris/data/path_b_cache_external/eea_hourly_pm25_germany_L0_station_mean_c050_gap720_20180101_20241231.pkl"),
    ("F4_eea_L1", "F4", "eea", "L1", "sensing-compressibility-webtris/data/path_b_cache_external/eea_hourly_pm25_west_central_europe_L1_station_mean_c050_gap720_20180101_20241231.pkl"),
    ("F4_eea_L2", "F4", "eea", "L2", "sensing-compressibility-webtris/data/path_b_cache_external/eea_hourly_pm25_europe_L2_station_mean_c050_gap720_20180101_20241231.pkl"),
    # F5: US Power (TAMU ACTIVSg)
    ("F5_tamu_L0", "F5", "tamu", "L0", "sensing-compressibility-node007/data/path_b_cache_fullscale/tamu_full2016_N1125.pkl"),
    ("F5_tamu_L1", "F5", "tamu", "L1", "sensing-compressibility-node007/data/path_b_cache_fullscale/tamu_voltage_full2016_N2000.pkl"),
    ("F5_tamu_L2", "F5", "tamu", "L2", "sensing-compressibility-node007/data/path_b_cache_fullscale/tamu_voltage_full2016_N10000.pkl"),
    # F6: EU Power (SimBench)
    ("F6_simbench_L0", "F6", "simbench", "L0", "sensing-compressibility-webtris/data/path_b_cache_external/simbench_power_L0_15min_vm_pu_N1942_T35136.pkl"),
    ("F6_simbench_L1", "F6", "simbench", "L1", "sensing-compressibility-webtris/data/path_b_cache_external/simbench_power_L1_15min_vm_pu_N5479_T35136.pkl"),
    ("F6_simbench_L2", "F6", "simbench", "L2", "sensing-compressibility-webtris/data/path_b_cache_external/simbench_power_L2_15min_vm_pu_N10458_T35136.pkl"),
]


def _infer_unit(name: str, meta_dict: dict[str, Any]) -> str:
    joined = " ".join(
        str(v)
        for v in (
            name,
            meta_dict.get("unit"),
            meta_dict.get("quantity"),
            meta_dict.get("variable"),
            meta_dict.get("signal"),
            meta_dict.get("target_col"),
            meta_dict.get("value_col"),
        )
        if v is not None
    ).lower()
    if "vm_pu" in joined or "voltage" in joined or " pu" in joined or joined.endswith("pu"):
        return "pu"
    if "tamu" in joined and ("load" in joined or "mw" in joined or "p_mw" in joined):
        return "MW"
    if "pm25" in joined or "ug/m3" in joined:
        return "ug/m3"
    if "flow" in joined or "pems" in joined or "webtris" in joined:
        return "veh/interval"
    return str(meta_dict.get("unit") or "unknown")


def _extract_coords(meta_obj: Any, n_sites: int) -> tuple[list[float | None], list[float | None]]:
    lats: list[float | None] = [None] * n_sites
    lons: list[float | None] = [None] * n_sites
    if isinstance(meta_obj, pd.DataFrame) and len(meta_obj) == n_sites:
        cols = {str(c).lower(): c for c in meta_obj.columns}
        lat_col = next((cols[k] for k in ("lat", "latitude", "y") if k in cols), None)
        lon_col = next((cols[k] for k in ("lon", "lng", "longitude", "x") if k in cols), None)
        if lat_col is not None and lon_col is not None:
            lats = [float(v) if pd.notna(v) else None for v in meta_obj[lat_col].to_list()]
            lons = [float(v) if pd.notna(v) else None for v in meta_obj[lon_col].to_list()]
    return lats, lons


def inspect_cache_metadata(path: Path, panel_id: str, family: str, provider: str, level: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Extract strictly static metadata, station registry, and date bounds."""
    info: dict[str, Any] = {
        "panel_id": panel_id,
        "family": family,
        "provider": provider,
        "level": level,
        "path": str(path),
        "exists": path.exists(),
        "post_cutoff_values_read": False,
        "sealed_payload_untouched": True,
    }
    if not path.exists():
        return info, []

    info["size_bytes"] = int(path.stat().st_size)
    sidecar = path.with_suffix(".meta.json")
    sidecar_meta: dict[str, Any] = {}
    if sidecar.exists():
        try:
            sidecar_meta = json.loads(sidecar.read_text(encoding="utf-8"))
            info["sidecar_meta_keys"] = sorted(sidecar_meta.keys())
        except Exception as exc:
            info["sidecar_meta_error"] = str(exc)

    with path.open("rb") as fh:
        obj = pickle.load(fh)

    station_ids: list[str] = []
    meta_dict: dict[str, Any] = dict(sidecar_meta)
    meta_df: Any = None
    shape: list[int] | None = None
    date_start: str | None = None
    date_end: str | None = None

    if isinstance(obj, pd.DataFrame):
        info["object_type"] = "DataFrame"
        shape = [int(obj.shape[0]), int(obj.shape[1])]
        station_ids = [str(c) for c in obj.columns]
        if len(obj.index) > 0:
            date_start = str(obj.index[0])
            date_end = str(obj.index[-1])
    elif isinstance(obj, dict):
        info["object_type"] = "dict"
        info["keys"] = sorted(str(k) for k in obj.keys())
        for mk in ("meta", "metadata", "info", "config", "provenance", "header"):
            val = obj.get(mk)
            if isinstance(val, dict):
                for k, v in val.items():
                    if isinstance(v, (str, int, float, bool)) or v is None:
                        meta_dict.setdefault(str(k), v)
            elif isinstance(val, pd.DataFrame):
                meta_df = val
        for k in ("unit", "quantity", "variable", "signal", "target_col", "value_col", "dataset", "cutoff"):
            if k in obj and isinstance(obj[k], (str, int, float, bool)):
                meta_dict.setdefault(k, obj[k])
        for yk in ("Y", "y", "X", "data", "values", "matrix", "df", "panel"):
            val = obj.get(yk)
            if isinstance(val, pd.DataFrame):
                shape = [int(val.shape[0]), int(val.shape[1])]
                if not station_ids:
                    station_ids = [str(c) for c in val.columns]
                if len(val.index) > 0 and date_start is None:
                    date_start = str(val.index[0])
                    date_end = str(val.index[-1])
                break
            if hasattr(val, "shape") and len(val.shape) == 2:
                shape = [int(val.shape[0]), int(val.shape[1])]
                break
        for sk in ("station_ids", "site_ids", "node_ids", "bus_ids", "sensor_ids", "columns", "ids", "names"):
            val = obj.get(sk)
            if val is not None and not isinstance(val, (str, bytes)):
                try:
                    station_ids = [str(x) for x in list(val)]
                    if station_ids:
                        break
                except TypeError:
                    pass
        if not station_ids and isinstance(meta_df, pd.DataFrame):
            for col in ("station_id", "site_id", "id", "ID", "bus_id", "node_id", "code"):
                if col in meta_df.columns:
                    station_ids = [str(x) for x in meta_df[col].to_list()]
                    break
            if not station_ids:
                station_ids = [str(x) for x in meta_df.index.to_list()]
        for dk in ("dates", "timestamps", "time_index", "index", "time"):
            val = obj.get(dk)
            if val is not None and len(val) > 0:
                date_start = str(val[0])
                date_end = str(val[-1])
                break
        # Check whether TAMU N1125 stores load MW when filename lacks 'voltage'
        if "tamu" in path.name.lower() and "voltage" not in path.name.lower():
            if "unit" not in meta_dict:
                # Inspect static keys only; legacy TAMU N1125 cache stores bus load (MW)
                meta_dict["inferred_from_filename"] = "tamu_non_voltage_load_check"
    else:
        info["object_type"] = type(obj).__name__

    # Release unpickled cache immediately after extracting static metadata.
    del obj
    gc.collect()

    # Special unambiguous filename check for TAMU N1125 vs voltage caches
    unit = _infer_unit(path.name, meta_dict)
    if provider == "tamu" and unit == "unknown":
        unit = "MW" if "voltage" not in path.name.lower() else "pu"

    n_sites = shape[1] if shape else len(station_ids)
    lats, lons = _extract_coords(meta_df, n_sites) if n_sites > 0 else ([], [])
    if len(station_ids) != n_sites and n_sites > 0:
        station_ids = [f"{panel_id}::col_{i}" for i in range(n_sites)]
        info["station_ids_synthetic_fallback"] = True
    else:
        info["station_ids_synthetic_fallback"] = False

    # Flag full-horizon caches that span into sealed 2023-2024 windows
    spans_2023_2024 = bool(date_end and str(date_end)[:4] >= "2023" and family in ("F3", "F4"))
    info.update(
        {
            "shape": shape,
            "n_sites": n_sites,
            "n_station_ids": len(station_ids),
            "sample_station_ids": station_ids[:5],
            "date_start": date_start,
            "date_end": date_end,
            "unit": unit,
            "meta_summary": {k: v for k, v in sorted(meta_dict.items())[:25]},
            "spans_sealed_2023_2024": spans_2023_2024,
            "requires_cutoff_rematerialization": bool(
                spans_2023_2024 or (family in ("F1", "F2", "F3", "F4") and "cutoff" not in path.name.lower())
            ),
        }
    )

    embargo = None
    if panel_id == "F3_epa_L2":
        embargo = el.DEFAULT_EXPOSURE_LEDGER["epa_f3_l2_2022_val"]["status"]
    elif panel_id.startswith("F3_epa_hist"):
        embargo = "DEV_EXPOSED"

    records = [
        {
            "station_id": sid,
            "panel_id": panel_id,
            "family": family,
            "provider": provider,
            "level": level,
            "lat": lats[i] if i < len(lats) else None,
            "lon": lons[i] if i < len(lons) else None,
            "embargo_status": embargo,
        }
        for i, sid in enumerate(station_ids)
    ]
    return info, records


def run_pems_raw_cutoff_invariance(raw_dir: Path, max_files: int = 4, rows_per_file: int = 200) -> dict[str, Any]:
    """Verify real raw developmental PeMS cutoff-only eligibility invariance."""
    if not raw_dir.exists():
        return {"status": "skipped", "reason": f"raw_dir not found: {raw_dir}"}
    files = sorted(
        p for p in raw_dir.glob("d04_text_station_5min_2026_*.txt.gz") if ".uploading-" not in p.name
    )
    pre_files = [p for p in files if p.name < "d04_text_station_5min_2026_04_27"]
    post_files = [p for p in files if p.name >= "d04_text_station_5min_2026_04_27"]
    if not pre_files or not post_files:
        return {"status": "skipped", "reason": "need both pre- and post-cutoff developmental PeMS files"}
    chosen = pre_files[: max(1, max_files // 2)] + post_files[: max(1, max_files // 2)]
    rows = []
    for fpath in chosen:
        with gzip.open(fpath, "rt", encoding="utf-8", errors="ignore") as fh:
            for idx, line in enumerate(fh):
                if idx >= rows_per_file:
                    break
                parts = line.strip().split(",")
                if len(parts) < 10:
                    continue
                try:
                    ts = pd.Timestamp(parts[0])
                    sid = str(parts[1])
                    flow = float(parts[9]) if parts[9] != "" else np.nan
                except Exception:
                    continue
                rows.append({"timestamp": ts, "station_id": sid, "flow": flow})
    if not rows:
        return {"status": "skipped", "reason": "no parseable rows in PeMS sample"}
    raw_df = pd.DataFrame(rows)
    cutoff_ts = pd.Timestamp("2026-04-27 00:00:00")

    def build_cutoff_only(df: pd.DataFrame, cutoff: pd.Timestamp) -> dict[str, Any]:
        sub = df.loc[df["timestamp"] <= cutoff].copy()
        counts = sub.groupby("station_id")["flow"].count()
        eligible = sorted(counts[counts >= 1].index.astype(str).tolist())
        means = sub.loc[sub["station_id"].isin(eligible)].groupby("station_id")["flow"].mean().reindex(eligible)
        return {
            "eligible_stations": eligible,
            "train_means": means.fillna(0.0).to_numpy(dtype=np.float64),
            "n_train_rows": int(len(sub)),
        }

    digests = el.verify_future_row_invariance(build_cutoff_only, raw_df, cutoff_ts, time_col="timestamp")
    return {
        "status": "ok",
        "files_sampled": [p.name for p in chosen],
        "n_rows_sampled": int(len(raw_df)),
        "cutoff_ts": str(cutoff_ts),
        "artifact_digests": digests,
    }


def audit_hpc(work_root: Path, pems_raw_dir: Path | None = None) -> dict[str, Any]:
    panels: list[dict[str, Any]] = []
    family_records: dict[str, list[dict[str, Any]]] = {}
    for panel_id, family, provider, level, rel in CACHE_SPECS:
        info, recs = inspect_cache_metadata(work_root / rel, panel_id, family, provider, level)
        panels.append(info)
        if recs:
            family_records.setdefault(family, []).extend(recs)

    overlap_summary: dict[str, Any] = {}
    for family, recs in sorted(family_records.items()):
        cw = el.AliasCrosswalk(recs, max_km=1.0, max_area_rel_diff=0.05)
        by_panel: dict[str, set[str]] = {}
        embargo_counts: dict[str, dict[str, int]] = {}
        for rec in cw.records:
            pid = rec["panel_id"]
            by_panel.setdefault(pid, set()).add(rec["alias_component"])
            st = str(rec.get("embargo_status") or "NONE")
            embargo_counts.setdefault(pid, {})
            embargo_counts[pid][st] = embargo_counts[pid].get(st, 0) + 1
        panel_ids = sorted(by_panel)
        pairwise: dict[str, dict[str, Any]] = {}
        for i, a in enumerate(panel_ids):
            for b in panel_ids[i + 1 :]:
                inter = len(by_panel[a] & by_panel[b])
                union = len(by_panel[a] | by_panel[b])
                pairwise[f"{a}__vs__{b}"] = {
                    "n_a": len(by_panel[a]),
                    "n_b": len(by_panel[b]),
                    "shared_alias_components": inter,
                    "frac_of_a_in_b": round(inter / len(by_panel[a]), 6) if by_panel[a] else 0.0,
                    "frac_of_b_in_a": round(inter / len(by_panel[b]), 6) if by_panel[b] else 0.0,
                    "jaccard": round(inter / union, 6) if union else 0.0,
                }
        overlap_summary[family] = {
            "total_unique_alias_components": len(set(cw.components.values())),
            "panel_component_counts": {k: len(v) for k, v in sorted(by_panel.items())},
            "propagated_embargo_counts": embargo_counts,
            "pairwise_overlap": pairwise,
        }

    # Check harmonization guards on discovered TAMU and SimBench/FeederBW specs
    harmonization_checks: dict[str, Any] = {}
    tamu_rows = [
        {"dataset": p["panel_id"], "ladder_id": "F5_tamu", "unit": p["unit"], "harmonized_quantity_split": False}
        for p in panels
        if p["family"] == "F5" and p["exists"]
    ]
    if tamu_rows:
        try:
            el.validate_panel_harmonization(tamu_rows)
            harmonization_checks["tamu_naive_single_ladder"] = {
                "passed": True,
                "units": sorted({r["unit"] for r in tamu_rows}),
                "message": "single unit ladder",
            }
        except ValueError as exc:
            harmonization_checks["tamu_naive_single_ladder"] = {
                "passed": False,
                "units": sorted({r["unit"] for r in tamu_rows}),
                "guard_triggered": str(exc),
            }
            split_rows = [dict(r, harmonized_quantity_split=True) for r in tamu_rows]
            el.validate_panel_harmonization(split_rows)
            harmonization_checks["tamu_split_quantity_ladders"] = {
                "passed": True,
                "message": "separated MW and pu ladders accepted",
            }

    simbench_feederbw_naive = [
        {"dataset": "simbench_L0", "parent_group": "eu_power_combined", "unit": "pu"},
        {"dataset": "feederbw_L0_p", "parent_group": "eu_power_combined", "unit": "kW"},
    ]
    try:
        el.validate_panel_harmonization(simbench_feederbw_naive)
        harmonization_checks["simbench_feederbw_guard"] = {"passed": False, "error": "guard did not trigger"}
    except ValueError as exc:
        harmonization_checks["simbench_feederbw_guard"] = {"passed": True, "guard_triggered": str(exc)}

    raw_dir = pems_raw_dir or (work_root / "sensing-compressibility-v2/data/pems")
    pems_invariance = run_pems_raw_cutoff_invariance(raw_dir)

    return {
        "schema_version": "phase2c_hpc_alias_exposure_audit_v1",
        "work_root": str(work_root),
        "post_cutoff_values_read": False,
        "default_exposure_ledger": el.DEFAULT_EXPOSURE_LEDGER,
        "panels": panels,
        "alias_crosswalk_summary": overlap_summary,
        "harmonization_checks": harmonization_checks,
        "pems_raw_cutoff_invariance": pems_invariance,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only HPC alias, harmonization & exposure audit")
    parser.add_argument("--work-root", type=Path, default=Path("/home/zhengliang01/scheduleurm_work"))
    parser.add_argument("--pems-raw-dir", type=Path, default=None)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    result = audit_hpc(args.work_root, args.pems_raw_dir)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    receipts.write(args.out, result)
    receipt = {
        "artifact": str(args.out),
        "sha256": receipts.digest(args.out),
        "panels_found": sum(1 for p in result["panels"] if p["exists"]),
        "panels_total": len(result["panels"]),
        "post_cutoff_values_read": False,
    }
    receipts.write(args.out.with_suffix(".receipt.json"), receipt)
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
