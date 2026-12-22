"""Build paper-ready synthesis tables and figures for the US/EU revision."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "figures" / "revision" / "paper_ready" / "us_eu_synthesis"


SCALE_META = {
    "tamu_load_N1125": ("US", "Power", "TAMU load", "Load field", "MW"),
    "tamu_voltage_N2000": ("US", "Power", "TAMU V2k", "Voltage field", "p.u."),
    "tamu_voltage_N10000": ("US", "Power", "TAMU V10k", "Voltage field", "p.u."),
    "pems_d4_us101_L0": ("US", "Traffic", "PeMS L0", "D4 US-101 mainline", "veh/5 min"),
    "pems_d4_all_mainline_L1": ("US", "Traffic", "PeMS L1", "D4 mainline", "veh/5 min"),
    "pems_d4d7_mainline_L2": ("US", "Traffic", "PeMS L2", "D4-D7 mainline", "veh/5 min"),
    "epa_hourly_pm25_california_L0": ("US", "Air", "EPA L0", "California PM2.5", "PM2.5"),
    "epa_hourly_pm25_west_us_L1": ("US", "Air", "EPA L1", "Western US PM2.5", "PM2.5"),
    "epa_hourly_pm25_us_L2": ("US", "Air", "EPA L2", "United States PM2.5", "PM2.5"),
    "webtris_m25_L0": ("Europe", "Traffic", "WebTRIS L0", "M25", "veh/15 min"),
    "webtris_major_motorways_L1": ("Europe", "Traffic", "WebTRIS L1", "Major motorways", "veh/15 min"),
    "webtris_all_active_L2": ("Europe", "Traffic", "WebTRIS L2", "All active sites", "veh/15 min"),
    "eea_hourly_pm25_germany_L0": ("Europe", "Air", "EEA L0", "Germany PM2.5", "PM2.5"),
    "eea_hourly_pm25_west_central_europe_L1": ("Europe", "Air", "EEA L1", "Germany-France-Benelux PM2.5", "PM2.5"),
    "eea_hourly_pm25_europe_L2": ("Europe", "Air", "EEA L2", "Europe PM2.5", "PM2.5"),
    "simbench_power_L0": ("Europe", "Power", "SimBench L0", "HVMV mixed grid", "p.u."),
    "simbench_power_L1": ("Europe", "Power", "SimBench L1", "MVLV rural grid", "p.u."),
    "simbench_power_L2": ("Europe", "Power", "SimBench L2", "MVLV urban grid", "p.u."),
}


ORDER = list(SCALE_META)


def read_stage1() -> pd.DataFrame:
    files = [
        ROOT / "figures/revision/stage1_l5_ablation/stage1_l5_ablation_9scales_best_summary.csv",
        ROOT / "figures/revision/stage1_l5_ablation/stage1_l5_epa_hourly_best_summary.csv",
        ROOT / "figures/revision/stage1_l5_ablation/stage1_l5_webtris_traffic_3scale_best_summary.csv",
        ROOT / "figures/revision/stage1_l5_ablation/stage1_l5_eea_hourly_best_summary.csv",
        ROOT / "figures/revision/stage1_l5_ablation/stage1_l5_simbench_power_best_summary.csv",
    ]
    rows = []
    for path in files:
        df = pd.read_csv(path)
        df = df[df["epsilon"].eq(0.05)].copy()
        rows.append(df)
    out = pd.concat(rows, ignore_index=True)
    out = out[out["scale_id"].isin(SCALE_META)].copy()
    out["panel"], out["class"], out["scale_label"], out["scope"], out["unit"] = zip(
        *out["scale_id"].map(SCALE_META)
    )
    out["delta_rho_pp"] = 100.0 * out["delta_rho_vs_best_l1_l4"]
    out["scale_id"] = pd.Categorical(out["scale_id"], ORDER, ordered=True)
    return out.sort_values("scale_id")


def read_us_stage2() -> pd.DataFrame:
    path = (
        ROOT
        / "figures/revision/paper_ready/us_tamu_pems_dim8_refresh_quick_check/"
        / "us_tamu_pems_dim8_refresh_compact_all_methods.csv"
    )
    df = pd.read_csv(path)
    df["scale_id"] = df["scale_id"].astype(str)
    df["N"] = np.nan
    df["T"] = np.nan
    return df


def read_compact(path: str, id_map: dict[str, str]) -> pd.DataFrame:
    df = pd.read_csv(ROOT / path)
    df["scale_id"] = df["scale_label"].map(id_map)
    return df


def read_stage2(stage1: pd.DataFrame) -> pd.DataFrame:
    webtris = read_compact(
        "figures/revision/paper_ready/webtris_traffic_3scale_dim8_reprofix/"
        "webtris_traffic_3scale_dim8_reprofix_compact_table.csv",
        {
            "L0": "webtris_m25_L0",
            "L1": "webtris_major_motorways_L1",
            "L2": "webtris_all_active_L2",
        },
    )
    eea = read_compact(
        "figures/revision/paper_ready/eea_hourly_pm25_3scale_dim8/"
        "eea_hourly_pm25_3scale_dim8_compact_table.csv",
        {
            "L0": "eea_hourly_pm25_germany_L0",
            "L1": "eea_hourly_pm25_west_central_europe_L1",
            "L2": "eea_hourly_pm25_europe_L2",
        },
    )
    epa = read_compact(
        "figures/revision/paper_ready/epa_hourly_pm25_3scale_dim8/"
        "epa_hourly_pm25_3scale_dim8_compact_table.csv",
        {
            "L0": "epa_hourly_pm25_california_L0",
            "L1": "epa_hourly_pm25_west_us_L1",
            "L2": "epa_hourly_pm25_us_L2",
        },
    )
    simbench = read_compact(
        "figures/revision/paper_ready/simbench_power_3scale_dim8/"
        "simbench_power_3scale_dim8_compact_table.csv",
        {
            "L0": "simbench_power_L0",
            "L1": "simbench_power_L1",
            "L2": "simbench_power_L2",
        },
    )
    us = read_us_stage2()
    out = pd.concat([us, epa, webtris, eea, simbench], ignore_index=True, sort=False)
    out = out[out["scale_id"].isin(SCALE_META)].copy()
    out["panel"], out["class"], out["scale_label"], out["scope"], out["unit"] = zip(
        *out["scale_id"].map(SCALE_META)
    )
    nt = stage1[["scale_id", "N", "T"]].copy()
    nt["scale_id"] = nt["scale_id"].astype(str)
    out["scale_id_str"] = out["scale_id"].astype(str)
    out = out.merge(
        nt.rename(columns={"scale_id": "scale_id_str", "N": "N_stage1", "T": "T_stage1"}),
        on="scale_id_str",
        how="left",
    )
    out["N"] = out["N"].fillna(out["N_stage1"])
    out["T"] = out["T"].fillna(out["T_stage1"])
    out = out.drop(columns=["scale_id_str", "N_stage1", "T_stage1"])
    out["scale_id"] = pd.Categorical(out["scale_id"], ORDER, ordered=True)
    return out.sort_values(["scale_id", "method"])


def choose_stage1_graph(df: pd.DataFrame) -> pd.DataFrame:
    stage = df[df["method"].eq("Transformer + Stage1 graph")].copy()
    stage["scale_id"] = pd.Categorical(stage["scale_id"], ORDER, ordered=True)
    return stage.sort_values("scale_id")


def write_md_table(df: pd.DataFrame, path: Path, digits: int = 3) -> None:
    data = df.copy()
    for col in data.columns:
        if pd.api.types.is_numeric_dtype(data[col]):
            data[col] = data[col].map(lambda x: "" if pd.isna(x) else f"{x:.{digits}f}")
        else:
            data[col] = data[col].astype(str)
    lines = ["| " + " | ".join(data.columns) + " |"]
    lines.append("| " + " | ".join(["---"] * len(data.columns)) + " |")
    for _, row in data.iterrows():
        lines.append("| " + " | ".join(str(row[col]) for col in data.columns) + " |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def plot_stage1(stage1: pd.DataFrame) -> None:
    colors = {"US": "#4c78a8", "Europe": "#f58518"}
    fig, (ax1, ax2) = plt.subplots(
        2,
        1,
        figsize=(8.2, 6.8),
        dpi=220,
        gridspec_kw={"height_ratios": [2.2, 1.0], "hspace": 0.34},
    )
    x = np.arange(len(stage1))
    c = [colors[p] for p in stage1["panel"]]
    ax1.bar(x, stage1["best_rho"], color=c, width=0.72)
    ax1.set_ylim(0.55, 1.02)
    ax1.set_ylabel(r"Compressibility $\rho(0.05)$")
    ax1.axhline(0.8, color="#777777", lw=0.8, ls="--")
    ax1.grid(axis="y", alpha=0.25, lw=0.5)
    ax1.set_xticks(x)
    ax1.set_xticklabels(stage1["scale_label"], rotation=55, ha="right", fontsize=7)
    for i, row in enumerate(stage1.itertuples()):
        ax1.text(i, row.best_rho + 0.01, f"{row.best_k_star:.0f}", ha="center", va="bottom", fontsize=6)
    ax1.text(
        0.01,
        0.98,
        r"Numbers above bars: $k^\ast(0.05)$",
        transform=ax1.transAxes,
        ha="left",
        va="top",
        fontsize=7,
    )

    ax2.bar(x, stage1["delta_rho_pp"], color=c, width=0.72)
    ax2.axhline(0, color="#333333", lw=0.8)
    ax2.set_ylabel("Gain over L1-L4\npercentage points")
    ax2.set_xticks(x)
    ax2.set_xticklabels(stage1["scale_label"], rotation=55, ha="right", fontsize=7)
    ax2.grid(axis="y", alpha=0.25, lw=0.5)
    fig.text(0.01, 0.99, "a", fontsize=12, fontweight="bold", va="top")
    fig.text(0.01, 0.365, "b", fontsize=12, fontweight="bold", va="top")
    fig.tight_layout()
    fig.savefig(OUT / "fig_us_eu_stage1_compressibility.png")
    fig.savefig(OUT / "fig_us_eu_stage1_compressibility.pdf")
    plt.close(fig)


def plot_stage2(stage2: pd.DataFrame) -> None:
    stage = choose_stage1_graph(stage2)
    colors = {
        "Traffic": "#4c78a8",
        "Power": "#54a24b",
        "Air": "#b279a2",
    }
    fig, axes = plt.subplots(1, 3, figsize=(11.4, 3.8), dpi=220, constrained_layout=True)
    x = np.arange(len(stage))
    c = [colors[p] for p in stage["class"]]
    axes[0].bar(x, stage["r2_original_pooled_mean"], color=c, width=0.72)
    axes[0].set_ylim(-0.05, 1.05)
    axes[0].set_ylabel(r"Original-space pooled $R^2$")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(stage["scale_label"], rotation=65, ha="right", fontsize=7)
    axes[0].grid(axis="y", alpha=0.25, lw=0.5)

    axes[1].bar(x, stage["r2_original_median_node_mean"], color=c, width=0.72)
    axes[1].set_ylim(-0.05, 1.05)
    axes[1].set_ylabel(r"Median node $R^2$")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(stage["scale_label"], rotation=65, ha="right", fontsize=7)
    axes[1].grid(axis="y", alpha=0.25, lw=0.5)

    axes[2].bar(x, 100 * stage["frac_r2_original_negative_mean"], color=c, width=0.72)
    axes[2].set_ylabel(r"Nodes with $R^2<0$ (%)")
    axes[2].set_xticks(x)
    axes[2].set_xticklabels(stage["scale_label"], rotation=65, ha="right", fontsize=7)
    axes[2].grid(axis="y", alpha=0.25, lw=0.5)
    for label, ax in zip(("a", "b", "c"), axes):
        ax.text(-0.08, 1.04, label, transform=ax.transAxes, fontsize=12, fontweight="bold")
    fig.savefig(OUT / "fig_us_eu_stage2_reconstruction.png")
    fig.savefig(OUT / "fig_us_eu_stage2_reconstruction.pdf")
    plt.close(fig)


def plot_method_comparison(stage2: pd.DataFrame) -> None:
    keep = stage2[
        stage2["method"].isin(
            ["Linear/BLUE", "Transformer true-none", "Transformer spectral-only", "Transformer + Stage1 graph"]
        )
    ].copy()
    method_order = [
        "Linear/BLUE",
        "Transformer true-none",
        "Transformer spectral-only",
        "Transformer + Stage1 graph",
    ]
    keep["method"] = pd.Categorical(keep["method"], method_order, ordered=True)
    pivot = keep.pivot_table(
        index="scale_label",
        columns="method",
        values="r2_original_pooled_mean",
        observed=True,
    )
    labels = [SCALE_META[s][2] for s in ORDER if SCALE_META[s][2] in pivot.index]
    pivot = pivot.reindex(labels)
    fig, ax = plt.subplots(figsize=(9.8, 5.8), dpi=220)
    im = ax.imshow(pivot.to_numpy(), aspect="auto", cmap="viridis", vmin=0, vmax=1)
    ax.set_yticks(np.arange(len(pivot.index)))
    ax.set_yticklabels(pivot.index, fontsize=7)
    ax.set_xticks(np.arange(len(pivot.columns)))
    ax.set_xticklabels(pivot.columns, rotation=25, ha="right", fontsize=8)
    for i in range(pivot.shape[0]):
        for j in range(pivot.shape[1]):
            val = pivot.iloc[i, j]
            if np.isfinite(val):
                ax.text(j, i, f"{val:.2f}", ha="center", va="center", fontsize=6, color="white" if val < 0.55 else "black")
    cbar = fig.colorbar(im, ax=ax, fraction=0.028, pad=0.02)
    cbar.set_label(r"Original-space pooled $R^2$")
    fig.tight_layout()
    fig.savefig(OUT / "fig_us_eu_method_comparison_heatmap.png")
    fig.savefig(OUT / "fig_us_eu_method_comparison_heatmap.pdf")
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    stage1 = read_stage1()
    stage2 = read_stage2(stage1)
    stage1.to_csv(OUT / "us_eu_stage1_18scale_summary.csv", index=False)
    stage2.to_csv(OUT / "us_eu_stage2_18scale_all_methods.csv", index=False)

    stage2_graph = choose_stage1_graph(stage2)
    stage2_graph.to_csv(OUT / "us_eu_stage2_stage1_graph_summary.csv", index=False)

    main_stage1 = stage1[
        ["panel", "class", "scale_label", "scope", "N", "T", "best_subset", "best_omega", "best_rho", "best_k_star", "delta_rho_pp"]
    ].copy()
    main_stage1.to_csv(OUT / "table_stage1_us_eu_18scale.csv", index=False)
    write_md_table(main_stage1, OUT / "table_stage1_us_eu_18scale.md")

    main_stage2 = stage2_graph[
        [
            "panel",
            "class",
            "scale_label",
            "scope",
            "N",
            "T",
            "unit",
            "k_mean",
            "r2_original_mean_per_node_mean",
            "r2_original_median_node_mean",
            "r2_original_pooled_mean",
            "frac_r2_original_negative_mean",
            "mae_original_mean",
            "rmse_original_mean",
        ]
    ].copy()
    main_stage2.to_csv(OUT / "table_stage2_us_eu_stage1_graph.csv", index=False)
    write_md_table(main_stage2, OUT / "table_stage2_us_eu_stage1_graph.md")

    plot_stage1(stage1)
    plot_stage2(stage2)
    plot_method_comparison(stage2)

    notes = [
        "# US-Europe synthesis",
        "",
        "This directory contains the manuscript-facing synthesis of the completed US and European results.",
        "",
        "- `table_stage1_us_eu_18scale.*`: spectral compressibility at epsilon 0.05.",
        "- `table_stage2_us_eu_stage1_graph.*`: reconstruction metrics for the graph-guided transformer.",
        "- `fig_us_eu_stage1_compressibility.*`: compressibility and temporal-layer gain.",
        "- `fig_us_eu_stage2_reconstruction.*`: reconstruction quality and node-level tail fraction.",
        "- `fig_us_eu_method_comparison_heatmap.*`: comparison against linear, true-none and spectral-only variants.",
    ]
    (OUT / "README.md").write_text("\n".join(notes) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
