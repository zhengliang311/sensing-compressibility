"""Fail closed when Stage 1 or Stage 2 evidence is not publication eligible."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


STAGE1_CONTRACT = "parseval_full_lifted_projector_v2"
STAGE2_CONTRACT = "stage2_train_only_multilayer_v1"
FINAL_SCALE_IDS = {
    "tamu_load_N1125", "tamu_voltage_N2000", "tamu_voltage_N10000",
    "pems_d4_us101_L0", "pems_d4_all_mainline_L1", "pems_d4d7_mainline_L2",
    "epa_hourly_pm25_california_L0", "epa_hourly_pm25_west_us_L1",
    "epa_hourly_pm25_us_L2", "webtris_m25_L0",
    "webtris_major_motorways_L1", "webtris_all_active_L2",
    "eea_hourly_pm25_germany_L0", "eea_hourly_pm25_west_central_europe_L1",
    "eea_hourly_pm25_europe_L2", "simbench_power_L0", "simbench_power_L1",
    "simbench_power_L2",
}


def truthy(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip().str.lower().isin({"true", "1"})


def read_many(paths: list[Path]) -> pd.DataFrame:
    return pd.concat([pd.read_csv(path) for path in paths], ignore_index=True)


def validate_stage1(paths: list[Path], allow_partial: bool) -> None:
    df = read_many(paths)
    required = {
        "scale_id", "epsilon", "best_rho", "best_k_star", "spectral_contract",
        "resolved", "best_certified",
    }
    missing = required.difference(df.columns)
    if missing:
        raise ValueError(f"Stage 1 summary missing columns: {sorted(missing)}")
    df = df[np.isclose(df["epsilon"].astype(float), 0.05)].copy()
    found = set(df["scale_id"].astype(str))
    unexpected = found.difference(FINAL_SCALE_IDS)
    absent = FINAL_SCALE_IDS.difference(found)
    if unexpected:
        raise ValueError(f"unexpected Stage 1 scales: {sorted(unexpected)}")
    if absent and not allow_partial:
        raise ValueError(f"missing Stage 1 scales: {sorted(absent)}")
    if df["scale_id"].duplicated().any():
        raise ValueError("duplicate Stage 1 epsilon=0.05 scale rows")
    if set(df["spectral_contract"].astype(str)) != {STAGE1_CONTRACT}:
        raise ValueError("Stage 1 includes a non-Parseval-v2 result")
    if not truthy(df["resolved"]).all() or not truthy(df["best_certified"]).all():
        raise ValueError("Stage 1 includes unresolved or uncertified results")
    if not np.isfinite(df[["best_rho", "best_k_star"]].to_numpy(dtype=float)).all():
        raise ValueError("Stage 1 includes non-finite headline metrics")
    print(f"Stage 1 eligible scales: {len(df)}")


def validate_stage2(paths: list[Path], allow_partial: bool) -> None:
    df = read_many(paths)
    required = {
        "scale_id", "selection_method", "seed", "k", "graph_mode", "node_embedding_dim",
        "graph_prior_contract", "graph_fingerprint",
        "selection_fingerprint",
        "test_r2_original_nonlinear_pooled_unsel", "test_mae_original_unsel",
        "test_rmse_original_unsel",
    }
    missing = required.difference(df.columns)
    if missing:
        raise ValueError(f"Stage 2 result missing columns: {sorted(missing)}")
    found = set(df["scale_id"].astype(str))
    unexpected = found.difference(FINAL_SCALE_IDS)
    absent = FINAL_SCALE_IDS.difference(found)
    if unexpected:
        raise ValueError(f"unexpected Stage 2 scales: {sorted(unexpected)}")
    if absent and not allow_partial:
        raise ValueError(f"missing Stage 2 scales: {sorted(absent)}")
    if set(df["graph_prior_contract"].astype(str)) != {STAGE2_CONTRACT}:
        raise ValueError("Stage 2 includes a full-window graph prior")
    if (df["graph_fingerprint"].astype(str).str.len() != 64).any():
        raise ValueError("Stage 2 includes an invalid graph fingerprint")
    if (df["selection_fingerprint"].astype(str).str.len() != 64).any():
        raise ValueError("Stage 2 includes an invalid selection fingerprint")
    if set(df["selection_method"].astype(str)) != {"stage1_guided_gsp_qr"}:
        raise ValueError("headline Stage 2 rows must use Stage1-guided GSP-QR selection")
    metric_cols = [
        "test_r2_original_nonlinear_pooled_unsel", "test_mae_original_unsel",
        "test_rmse_original_unsel",
    ]
    if not np.isfinite(df[metric_cols].to_numpy(dtype=float)).all():
        raise ValueError("Stage 2 includes non-finite headline metrics")
    key = [
        "scale_id", "seed", "k", "graph_mode", "node_embedding_dim",
        "graph_fingerprint", "selection_fingerprint",
    ]
    if df.duplicated(key).any():
        raise ValueError("duplicate Stage 2 experiment keys")
    expected_seeds = {0, 1, 2, 3, 4}
    for (scale_id, k), group in df.groupby(["scale_id", "k"]):
        if group["graph_fingerprint"].nunique() != 1:
            raise ValueError(f"{scale_id} k={k} mixes training graph fingerprints")
        if group["selection_fingerprint"].nunique() != 1:
            raise ValueError(f"{scale_id} k={k} compares decoders on different sensor sets")
        variants = set(zip(group["graph_mode"], group["node_embedding_dim"].astype(int)))
        needed = {("none", 0), ("none", 8), ("stage1", 8)}
        if not needed.issubset(variants):
            raise ValueError(f"{scale_id} missing transformer variants: {sorted(needed - variants)}")
        for variant in needed:
            rows = group[
                (group["graph_mode"] == variant[0])
                & (group["node_embedding_dim"].astype(int) == variant[1])
            ]
            seeds = set(rows["seed"].astype(int))
            if seeds != expected_seeds:
                raise ValueError(
                    f"{scale_id} k={k} variant={variant} has seeds {sorted(seeds)}, "
                    f"expected {sorted(expected_seeds)}"
                )
    print(f"Stage 2 eligible scales: {len(found)}; rows: {len(df)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage1-summary", action="append", type=Path, default=[])
    parser.add_argument("--stage2-results", action="append", type=Path, default=[])
    parser.add_argument("--allow-partial", action="store_true")
    args = parser.parse_args()
    if not args.stage1_summary and not args.stage2_results:
        parser.error("provide --stage1-summary and/or --stage2-results")
    if args.stage1_summary:
        validate_stage1(args.stage1_summary, args.allow_partial)
    if args.stage2_results:
        validate_stage2(args.stage2_results, args.allow_partial)


if __name__ == "__main__":
    main()
