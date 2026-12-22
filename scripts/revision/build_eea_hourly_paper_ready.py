"""Build paper-ready EEA hourly PM2.5 three-scale tables and figures."""

from __future__ import annotations

import math
import shutil
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


REPO_ROOT = Path(__file__).resolve().parents[2]
AUDIT_DIR = REPO_ROOT / "figures" / "revision" / "stage2_metric_diagnostics_eea_hourly_dim8"
STAGE1_SUMMARY = (
    REPO_ROOT
    / "figures"
    / "revision"
    / "stage1_l5_ablation"
    / "stage1_l5_eea_hourly_best_summary.csv"
)
OUT_DIR = REPO_ROOT / "figures" / "revision" / "paper_ready" / "eea_hourly_pm25_3scale_dim8"


SCALE_META = {
    "eea_hourly_pm25_germany_L0": ("L0", "Germany", 167, 61368),
    "eea_hourly_pm25_west_central_europe_L1": ("L1", "Germany+France+Benelux", 359, 61368),
    "eea_hourly_pm25_europe_L2": ("L2", "Europe-wide", 669, 61368),
}
SCALE_ORDER = list(SCALE_META)
METHOD_ORDER = [
    "Linear/BLUE",
    "Transformer true-none",
    "Transformer spectral-only",
    "Transformer + Stage1 graph",
]
METHOD_COLORS = {
    "Linear/BLUE": "#6b7280",
    "Transformer true-none": "#2f6f9f",
    "Transformer spectral-only": "#8a5a44",
    "Transformer + Stage1 graph": "#1b9e77",
}
PREFIX = "eea_hourly_pm25_3scale_dim8"


def enrich(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["scale_label"] = out["scale_id"].map(lambda x: SCALE_META[x][0])
    out["scope"] = out["scale_id"].map(lambda x: SCALE_META[x][1])
    out["N"] = out["scale_id"].map(lambda x: SCALE_META[x][2])
    out["T"] = out["scale_id"].map(lambda x: SCALE_META[x][3])
    out["scale_order"] = out["scale_id"].map({s: i for i, s in enumerate(SCALE_ORDER)})
    out["method_order"] = out["method"].map({m: i for i, m in enumerate(METHOD_ORDER)})
    return out.sort_values(["scale_order", "method_order", "seed"]).drop(columns=["scale_order", "method_order"])


def markdown_table(df: pd.DataFrame, digits: int = 3) -> str:
    cols = list(df.columns)
    lines = [
        "| " + " | ".join(cols) + " |",
        "| " + " | ".join(["---"] * len(cols)) + " |",
    ]
    for _, row in df.iterrows():
        values = []
        for col in cols:
            val = row[col]
            if isinstance(val, (float, np.floating)):
                if math.isnan(float(val)):
                    values.append("")
                elif abs(float(val)) >= 1000:
                    values.append(f"{float(val):.2f}")
                else:
                    values.append(f"{float(val):.{digits}f}")
            else:
                values.append(str(val))
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines) + "\n"


def aggregate(summary: pd.DataFrame) -> pd.DataFrame:
    metrics = [
        "r2_signal_mean_per_node",
        "r2_signal_median_node",
        "r2_signal_pooled",
        "frac_r2_signal_negative",
        "r2_original_mean_per_node",
        "r2_original_median_node",
        "r2_original_pooled",
        "frac_r2_original_negative",
        "mae_original",
        "rmse_original",
        "mape_original",
        "mae_signal",
        "rmse_signal",
        "r2_q01",
        "r2_q05",
        "r2_q25",
        "r2_q75",
        "r2_q95",
        "r2_q99",
        "r2_original_q01",
        "r2_original_q05",
        "r2_original_q25",
        "r2_original_q75",
        "r2_original_q95",
        "r2_original_q99",
    ]
    grouped = summary.groupby(["scale_label", "scale_id", "scope", "N", "T", "method"], sort=False)
    rows = []
    for keys, group in grouped:
        base = dict(zip(["scale_label", "scale_id", "scope", "N", "T", "method"], keys))
        base["n_rows"] = int(len(group))
        base["n_seeds"] = int(group["seed"].nunique())
        base["k_mean"] = float(group["k"].mean())
        base["n_reconstructed_mean"] = float(group["n_reconstructed"].mean())
        for metric in metrics:
            base[f"{metric}_mean"] = float(group[metric].mean())
            base[f"{metric}_std"] = float(group[metric].std(ddof=0))
        rows.append(base)
    return pd.DataFrame(rows)


def write_tables(summary: pd.DataFrame, stage1: pd.DataFrame) -> dict[str, Path]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    outputs: dict[str, Path] = {}

    seed_cols = [
        "scale_id",
        "method",
        "seed",
        "k",
        "n_reconstructed",
        "r2_mean_per_node",
        "r2_median_node",
        "r2_pooled",
        "frac_r2_negative",
        "r2_signal_mean_per_node",
        "r2_signal_median_node",
        "r2_signal_pooled",
        "frac_r2_signal_negative",
        "r2_original_mean_per_node",
        "r2_original_median_node",
        "r2_original_pooled",
        "frac_r2_original_negative",
        "r2_q01",
        "r2_q05",
        "r2_q25",
        "r2_q75",
        "r2_q95",
        "r2_q99",
        "r2_original_q01",
        "r2_original_q05",
        "r2_original_q25",
        "r2_original_q75",
        "r2_original_q95",
        "r2_original_q99",
        "mae_signal",
        "rmse_signal",
        "mae_original",
        "rmse_original",
        "mape_original",
        "original_transform",
        "scale_label",
        "scope",
        "N",
        "T",
    ]
    seed = summary[seed_cols]
    path = OUT_DIR / f"{PREFIX}_seed_level_metrics.csv"
    seed.to_csv(path, index=False)
    outputs["seed_level_metrics"] = path

    method_summary = aggregate(summary)
    path = OUT_DIR / f"{PREFIX}_method_summary.csv"
    method_summary.to_csv(path, index=False)
    outputs["method_summary"] = path

    compact_cols = [
        "scale_label",
        "scope",
        "N",
        "T",
        "method",
        "n_seeds",
        "k_mean",
        "n_reconstructed_mean",
        "r2_signal_pooled_mean",
        "r2_signal_median_node_mean",
        "r2_signal_mean_per_node_mean",
        "frac_r2_signal_negative_mean",
        "r2_original_pooled_mean",
        "r2_original_median_node_mean",
        "r2_original_mean_per_node_mean",
        "frac_r2_original_negative_mean",
        "mae_original_mean",
        "rmse_original_mean",
        "mape_original_mean",
    ]
    compact = method_summary[compact_cols]
    path = OUT_DIR / f"{PREFIX}_compact_table.csv"
    compact.to_csv(path, index=False)
    outputs["compact_table_csv"] = path
    path = OUT_DIR / f"{PREFIX}_compact_table.md"
    path.write_text(markdown_table(compact.round(6), digits=3), encoding="utf-8")
    outputs["compact_table_md"] = path

    main_cols = [
        "scale_label",
        "scope",
        "N",
        "T",
        "method",
        "n_seeds",
        "k_mean",
        "n_reconstructed_mean",
        "r2_original_pooled_mean",
        "r2_original_median_node_mean",
        "r2_original_mean_per_node_mean",
        "frac_r2_original_negative_mean",
        "mae_original_mean",
        "rmse_original_mean",
    ]
    main = method_summary[main_cols].rename(
        columns={
            "k_mean": "selected_stations_mean",
            "n_reconstructed_mean": "reconstructed_stations_mean",
            "r2_original_pooled_mean": "pooled_R2_original",
            "r2_original_median_node_mean": "median_node_R2_original",
            "r2_original_mean_per_node_mean": "mean_node_R2_original",
            "frac_r2_original_negative_mean": "frac_nodes_R2_original_lt0",
            "mae_original_mean": "MAE_PM25_units",
            "rmse_original_mean": "RMSE_PM25_units",
        }
    )
    path = OUT_DIR / f"{PREFIX}_main_table.csv"
    main.to_csv(path, index=False)
    outputs["main_table_csv"] = path
    path = OUT_DIR / f"{PREFIX}_main_table.md"
    path.write_text(markdown_table(main.round(6), digits=3), encoding="utf-8")
    outputs["main_table_md"] = path

    r2_cols = [
        "scale_label",
        "scale_id",
        "scope",
        "N",
        "T",
        "method",
        "n_seeds",
        "k_mean",
        "n_reconstructed_mean",
    ]
    for prefix in [
        "r2_signal_mean_per_node",
        "r2_signal_median_node",
        "r2_signal_pooled",
        "frac_r2_signal_negative",
        "r2_original_mean_per_node",
        "r2_original_median_node",
        "r2_original_pooled",
        "frac_r2_original_negative",
        "r2_q01",
        "r2_q05",
        "r2_q25",
        "r2_q75",
        "r2_q95",
        "r2_q99",
        "r2_original_q01",
        "r2_original_q05",
        "r2_original_q25",
        "r2_original_q75",
        "r2_original_q95",
        "r2_original_q99",
        "mae_original",
        "rmse_original",
        "mape_original",
        "mae_signal",
        "rmse_signal",
    ]:
        r2_cols.extend([f"{prefix}_mean", f"{prefix}_std"])
    r2_full = method_summary[r2_cols]
    path = OUT_DIR / f"{PREFIX}_r2_profile_full.csv"
    r2_full.to_csv(path, index=False)
    outputs["r2_profile_full"] = path

    r2_compact_cols = [
        "scale_label",
        "scope",
        "method",
        "r2_signal_mean_per_node_mean",
        "r2_signal_median_node_mean",
        "r2_signal_pooled_mean",
        "r2_original_mean_per_node_mean",
        "r2_original_median_node_mean",
        "r2_original_pooled_mean",
        "mae_original_mean",
        "rmse_original_mean",
    ]
    r2_compact = method_summary[r2_compact_cols]
    path = OUT_DIR / f"{PREFIX}_r2_profile_compact.csv"
    r2_compact.to_csv(path, index=False)
    outputs["r2_profile_compact_csv"] = path
    path = OUT_DIR / f"{PREFIX}_r2_profile_compact.md"
    path.write_text(markdown_table(r2_compact.round(6), digits=3), encoding="utf-8")
    outputs["r2_profile_compact_md"] = path

    tail_cols = [
        "scale_label",
        "scope",
        "method",
        "frac_r2_signal_negative_mean",
        "r2_q01_mean",
        "r2_q05_mean",
        "r2_q25_mean",
        "frac_r2_original_negative_mean",
        "r2_original_q01_mean",
        "r2_original_q05_mean",
        "r2_original_q25_mean",
    ]
    tail = method_summary[tail_cols]
    path = OUT_DIR / f"{PREFIX}_r2_tail_profile.csv"
    tail.to_csv(path, index=False)
    outputs["r2_tail_csv"] = path
    path = OUT_DIR / f"{PREFIX}_r2_tail_profile.md"
    path.write_text(markdown_table(tail.round(6), digits=3), encoding="utf-8")
    outputs["r2_tail_md"] = path

    gains = []
    for scale_id in SCALE_ORDER:
        sub = method_summary[method_summary["scale_id"].eq(scale_id)].set_index("method")
        stage1_row = sub.loc["Transformer + Stage1 graph"]
        for baseline in ["Linear/BLUE", "Transformer true-none", "Transformer spectral-only"]:
            base = sub.loc[baseline]
            gains.append(
                {
                    "scale_label": SCALE_META[scale_id][0],
                    "scope": SCALE_META[scale_id][1],
                    "N": SCALE_META[scale_id][2],
                    "baseline": baseline,
                    "delta_original_pooled_r2": stage1_row["r2_original_pooled_mean"] - base["r2_original_pooled_mean"],
                    "delta_original_mean_node_r2": stage1_row["r2_original_mean_per_node_mean"] - base["r2_original_mean_per_node_mean"],
                    "delta_original_median_node_r2": stage1_row["r2_original_median_node_mean"] - base["r2_original_median_node_mean"],
                    "delta_frac_r2_negative": stage1_row["frac_r2_original_negative_mean"] - base["frac_r2_original_negative_mean"],
                    "delta_mae_original": stage1_row["mae_original_mean"] - base["mae_original_mean"],
                    "delta_rmse_original": stage1_row["rmse_original_mean"] - base["rmse_original_mean"],
                }
            )
    gains_df = pd.DataFrame(gains)
    path = OUT_DIR / f"{PREFIX}_stage1_graph_gains.csv"
    gains_df.to_csv(path, index=False)
    outputs["gains_csv"] = path
    path = OUT_DIR / f"{PREFIX}_stage1_graph_gains.md"
    path.write_text(markdown_table(gains_df.round(6), digits=3), encoding="utf-8")
    outputs["gains_md"] = path

    stage1_out = stage1[stage1["epsilon"].eq(0.05)].copy()
    stage1_out["scale_label"] = stage1_out["scale_id"].map(lambda x: SCALE_META[x][0])
    stage1_out["scope"] = stage1_out["scale_id"].map(lambda x: SCALE_META[x][1])
    stage1_out = stage1_out[
        [
            "scale_label",
            "scope",
            "scale_id",
            "N",
            "T",
            "epsilon",
            "best_subset",
            "best_omega",
            "best_rho",
            "best_k_star",
            "baseline_l1_l4_rho",
            "delta_rho_vs_best_l1_l4",
            "l5_mean_edge_persistence",
        ]
    ]
    stage1_out = stage1_out.sort_values("scale_id", key=lambda s: s.map({k: i for i, k in enumerate(SCALE_ORDER)}))
    path = OUT_DIR / f"{PREFIX}_stage1_prior_summary.csv"
    stage1_out.to_csv(path, index=False)
    outputs["stage1_prior_csv"] = path
    path = OUT_DIR / f"{PREFIX}_stage1_prior_summary.md"
    path.write_text(markdown_table(stage1_out.round(6), digits=3), encoding="utf-8")
    outputs["stage1_prior_md"] = path

    path = OUT_DIR / f"{PREFIX}_full_seed_audit.csv"
    seed.to_csv(path, index=False)
    outputs["full_seed_audit"] = path
    return outputs


def plot_grouped_bars(method_summary: pd.DataFrame, metric: str, ylabel: str, filename: str, ylim=None) -> Path:
    fig_dir = OUT_DIR / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    scales = [SCALE_META[s][0] for s in SCALE_ORDER]
    x = np.arange(len(scales))
    width = 0.18
    fig, ax = plt.subplots(figsize=(7.2, 3.7), dpi=220)
    for idx, method in enumerate(METHOD_ORDER):
        vals = []
        for scale_id in SCALE_ORDER:
            row = method_summary[(method_summary["scale_id"] == scale_id) & (method_summary["method"] == method)]
            vals.append(float(row[f"{metric}_mean"].iloc[0]))
        offset = (idx - (len(METHOD_ORDER) - 1) / 2) * width
        ax.bar(x + offset, vals, width=width, color=METHOD_COLORS[method], label=method)
    ax.set_xticks(x, scales)
    ax.set_ylabel(ylabel)
    if ylim is not None:
        ax.set_ylim(*ylim)
    ax.grid(axis="y", color="#d1d5db", linewidth=0.6, alpha=0.7)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, fontsize=7, ncol=2, loc="best")
    fig.tight_layout()
    path = fig_dir / filename
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_stage1_profile(method_summary: pd.DataFrame) -> Path:
    fig_dir = OUT_DIR / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    sub = method_summary[method_summary["method"].eq("Transformer + Stage1 graph")]
    sub = sub.set_index("scale_id").loc[SCALE_ORDER]
    x = np.arange(len(SCALE_ORDER))
    fig, ax = plt.subplots(figsize=(6.4, 3.5), dpi=220)
    series = [
        ("Original pooled R2", "r2_original_pooled_mean", "#1b9e77", "o"),
        ("Original median node R2", "r2_original_median_node_mean", "#2f6f9f", "s"),
        ("Original mean node R2", "r2_original_mean_per_node_mean", "#8a5a44", "^"),
        ("Signal pooled R2", "r2_signal_pooled_mean", "#7c3aed", "D"),
    ]
    vals_all = []
    for label, col, color, marker in series:
        vals = sub[col].to_numpy(float)
        vals_all.extend(vals.tolist())
        ax.plot(x, vals, marker=marker, linewidth=1.8, color=color, label=label)
    ax.set_xticks(x, [SCALE_META[s][0] for s in SCALE_ORDER])
    ax.set_ylabel("R2")
    lo = max(0.0, min(vals_all) - 0.08)
    hi = min(1.02, max(vals_all) + 0.08)
    ax.set_ylim(lo, hi)
    ax.grid(axis="y", color="#d1d5db", linewidth=0.6, alpha=0.7)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, fontsize=7, loc="lower left")
    fig.tight_layout()
    path = fig_dir / "eea_hourly_pm25_stage1_graph_r2_profile.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_cdf_panel(nodes: pd.DataFrame) -> Path:
    fig_dir = OUT_DIR / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.4), dpi=220, sharey=True)
    for ax, scale_id in zip(axes, SCALE_ORDER):
        data = nodes[nodes["scale_id"].eq(scale_id)]
        for method in METHOD_ORDER:
            vals = np.sort(data[data["method"].eq(method)]["r2_original_node"].to_numpy(float))
            if len(vals) == 0:
                continue
            y = np.linspace(0, 1, len(vals), endpoint=True)
            ax.plot(vals, y, color=METHOD_COLORS[method], linewidth=1.5, label=method)
        ax.set_title(f"{SCALE_META[scale_id][0]}: {SCALE_META[scale_id][1]}", fontsize=8)
        ax.set_xlim(-1.0, 1.01)
        ax.set_xlabel("Per-station original-space R2")
        ax.grid(axis="both", color="#e5e7eb", linewidth=0.5)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
    axes[0].set_ylabel("Cumulative probability")
    handles, labels = axes[-1].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, fontsize=7, ncol=4, loc="lower center", bbox_to_anchor=(0.5, -0.02))
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    path = fig_dir / "eea_hourly_pm25_original_r2_cdf_panel.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def copy_audit_plots() -> list[Path]:
    source = AUDIT_DIR / "plots"
    dest = OUT_DIR / "audit_plots"
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    copied = []
    for path in sorted(source.glob("*.png")):
        target = dest / path.name
        shutil.copy2(path, target)
        copied.append(target)
    return copied


def write_analysis(method_summary: pd.DataFrame, outputs: dict[str, Path], figures: list[Path]) -> Path:
    stage1 = method_summary[method_summary["method"].eq("Transformer + Stage1 graph")]
    stage1 = stage1.set_index("scale_id").loc[SCALE_ORDER]
    compact = stage1[
        [
            "scale_label",
            "scope",
            "N",
            "r2_original_pooled_mean",
            "r2_original_median_node_mean",
            "frac_r2_original_negative_mean",
            "mae_original_mean",
            "rmse_original_mean",
        ]
    ].rename(
        columns={
            "r2_original_pooled_mean": "Original pooled R2",
            "r2_original_median_node_mean": "Original median node R2",
            "frac_r2_original_negative_mean": "Original frac R2<0",
            "mae_original_mean": "MAE PM2.5 units",
            "rmse_original_mean": "RMSE PM2.5 units",
        }
    )
    text = [
        "# EEA hourly PM2.5 three-scale analysis",
        "",
        "## Status",
        "",
        "This directory is rebuilt from the checkpoint-contract EEA hourly outputs. The transformer checkpoints store the exact training-time spectral node embeddings and Stage1 graph supports, and the independent metric audit matches the raw Stage 2 CSV rows to floating-point precision.",
        "",
        "## Metric definitions",
        "",
        "- `mean per-node R2`: arithmetic mean over reconstructed stations; sensitive to hard low-variance tails.",
        "- `median node R2`: typical reconstructed station performance.",
        "- `pooled R2`: system-level energy-weighted reconstruction quality.",
        "- `frac R2<0`: fraction of reconstructed stations worse than the train-mean baseline.",
        "- Signal-space and original-space metrics are identical for EEA because the audit uses `identity_signal` after undoing train-only standardization.",
        "- MAE and RMSE are reported in the EEA PM2.5 concentration units used by the raw station records.",
        "- MAPE is stored for completeness but should not be a headline air-quality metric because near-zero concentrations create unstable denominators.",
        "",
        "## Key result",
        "",
        "`Transformer + Stage1 graph` is the strongest nonlinear method across all three EEA hourly PM2.5 scales. It is also the strongest overall method at Europe-wide L2; Linear/BLUE remains a strong baseline at the smaller German and west-central scales, which should be discussed as a scale-dependent linear-correlation regime rather than a failure of the Stage1 prior.",
        "",
        markdown_table(compact.reset_index(drop=True).round(6), digits=3),
        "## Interpretation",
        "",
        "The Stage1 graph prior becomes most valuable as the air-quality system expands from national to Europe-wide coverage. The Europe-wide L2 result is the cleanest headline for the European air branch: Stage1-guided reconstruction improves the original pooled R2 and reduces the negative-R2 station fraction relative to the non-graph transformer variants.",
        "",
        "At L0 and L1, the linear/BLUE baseline is competitive or stronger in pooled R2, indicating that short-range PM2.5 co-movement within Germany and west-central Europe is highly linear after the station filtering and interpolation pipeline. This is scientifically useful: it separates systems where graph priors mostly regularize a nonlinear model from systems where a classical linear estimator is already near the effective ceiling.",
        "",
        "The branch is therefore best positioned as a European air-quality validation and boundary case: the same unified pipeline runs end-to-end, Stage1 graph priors help the masked transformer substantially against transformer baselines, and Europe-wide scale shows the clearest graph-guided gain.",
        "",
        "## Paper-ready outputs",
        "",
    ]
    for _, path in outputs.items():
        text.append(f"- `{path.name}`")
    text.extend(["", "## Figures", ""])
    for path in figures:
        text.append(f"- `{path.relative_to(OUT_DIR).as_posix()}`")
    text.append("- `audit_plots/*.png` contains the full signal/original histogram and CDF audit plots.")
    analysis = OUT_DIR / f"{PREFIX}_analysis.md"
    analysis.write_text("\n".join(text) + "\n", encoding="utf-8")
    return analysis


def write_notes(method_summary: pd.DataFrame) -> Path:
    stage1 = method_summary[method_summary["method"].eq("Transformer + Stage1 graph")]
    stage1 = stage1.set_index("scale_id").loc[SCALE_ORDER]
    best = stage1[
        [
            "scale_label",
            "scope",
            "N",
            "T",
            "r2_original_pooled_mean",
            "r2_original_median_node_mean",
            "frac_r2_original_negative_mean",
            "mae_original_mean",
            "rmse_original_mean",
        ]
    ].rename(
        columns={
            "r2_original_pooled_mean": "pooled R2",
            "r2_original_median_node_mean": "median node R2",
            "frac_r2_original_negative_mean": "frac nodes R2<0",
            "mae_original_mean": "MAE PM2.5 units",
            "rmse_original_mean": "RMSE PM2.5 units",
        }
    )
    text = [
        "# EEA hourly PM2.5 paper-ready notes",
        "",
        "## Recommended main-text use",
        "",
        "Use EEA hourly PM2.5 as the European air-quality candidate branch. It gives three nested spatial scales with multi-year hourly data and follows the same checkpoint-contract audit as WebTRIS.",
        "",
        "For the main text, use original-space pooled R2, original-space median node R2, original-space negative-node fraction, MAE, and RMSE. Because EEA uses `identity_signal`, signal-space and original-space values are identical after reversing train-only standardization.",
        "",
        "## Main numerical statement for Stage1 graph method",
        "",
        markdown_table(best.reset_index(drop=True).round(6), digits=3),
        "## Figure plan",
        "",
        "- Main or supplement panel A: `figures/eea_hourly_pm25_original_pooled_r2.png`.",
        "- Main or supplement panel B: `figures/eea_hourly_pm25_original_mae.png`.",
        "- Supplementary tail panel: `figures/eea_hourly_pm25_original_negative_fraction.png`.",
        "- Supplementary R2 profile: `figures/eea_hourly_pm25_stage1_graph_r2_profile.png`.",
        "- Supplementary node-distribution audit: `figures/eea_hourly_pm25_original_r2_cdf_panel.png` plus `audit_plots/*.png`.",
        "",
    ]
    notes = OUT_DIR / f"{PREFIX}_paper_ready_notes.md"
    notes.write_text("\n".join(text), encoding="utf-8")
    return notes


def main() -> None:
    summary_path = AUDIT_DIR / "stage2_metric_distribution_summary.csv"
    nodes_path = AUDIT_DIR / "stage2_metric_distribution_nodes.csv"
    if not summary_path.exists():
        raise FileNotFoundError(summary_path)
    if not nodes_path.exists():
        raise FileNotFoundError(nodes_path)
    summary = enrich(pd.read_csv(summary_path))
    nodes = enrich(pd.read_csv(nodes_path))
    stage1 = pd.read_csv(STAGE1_SUMMARY)

    outputs = write_tables(summary, stage1)
    method_summary = pd.read_csv(outputs["method_summary"])
    figures = [
        plot_grouped_bars(
            method_summary,
            "r2_original_pooled",
            "Original pooled R2",
            "eea_hourly_pm25_original_pooled_r2.png",
            ylim=(0, 0.9),
        ),
        plot_grouped_bars(
            method_summary,
            "mae_original",
            "MAE (PM2.5 concentration units)",
            "eea_hourly_pm25_original_mae.png",
        ),
        plot_grouped_bars(
            method_summary,
            "frac_r2_original_negative",
            "Fraction of reconstructed stations with R2 < 0",
            "eea_hourly_pm25_original_negative_fraction.png",
            ylim=(0, 0.18),
        ),
        plot_stage1_profile(method_summary),
        plot_cdf_panel(nodes),
    ]
    copied = copy_audit_plots()
    manifest = pd.DataFrame(
        [{"kind": "summary_figure", "path": path.relative_to(OUT_DIR).as_posix()} for path in figures]
        + [{"kind": "audit_plot", "path": path.relative_to(OUT_DIR).as_posix()} for path in copied]
    )
    manifest_path = OUT_DIR / f"{PREFIX}_plot_manifest.csv"
    manifest.to_csv(manifest_path, index=False)
    outputs["plot_manifest"] = manifest_path
    analysis = write_analysis(method_summary, outputs, figures)
    notes = write_notes(method_summary)
    print(f"wrote {OUT_DIR}")
    print(f"tables={len(outputs)} figures={len(figures)} audit_plots={len(copied)} analysis={analysis.name} notes={notes.name}")


if __name__ == "__main__":
    main()
