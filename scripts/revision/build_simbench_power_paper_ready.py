
"""Build paper-ready SimBench German power three-scale tables and figures."""

from __future__ import annotations

import math
import shutil
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = REPO_ROOT / "figures" / "revision" / "paper_ready" / "simbench_power_3scale_dim8"
STAGE1_DIR = REPO_ROOT / "figures" / "revision" / "stage1_fullscale"
L5_DIR = REPO_ROOT / "figures" / "revision" / "stage1_l5_ablation"

SCALE_META = {
    "simbench_power_L0": ("L0", "HVMV mixed all", 1942, 35136, "1-HVMV-mixed-all-0-sw"),
    "simbench_power_L1": ("L1", "MVLV rural all", 5479, 35136, "1-MVLV-rural-all-0-sw"),
    "simbench_power_L2": ("L2", "MVLV urban all", 10458, 35136, "1-MVLV-urban-all-0-sw"),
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
PREFIX = "simbench_power_3scale_dim8"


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
                elif abs(float(val)) < 1e-3 and float(val) != 0:
                    values.append(f"{float(val):.2e}")
                else:
                    values.append(f"{float(val):.{digits}f}")
            else:
                values.append(str(val))
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines) + "\n"


def enrich(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["scale_label"] = out["scale_id"].map(lambda x: SCALE_META[x][0])
    out["scope"] = out["scale_id"].map(lambda x: SCALE_META[x][1])
    out["N"] = out["scale_id"].map(lambda x: SCALE_META[x][2])
    out["T"] = out["scale_id"].map(lambda x: SCALE_META[x][3])
    out["simbench_code"] = out["scale_id"].map(lambda x: SCALE_META[x][4])
    out["scale_order"] = out["scale_id"].map({s: i for i, s in enumerate(SCALE_ORDER)})
    out["method_order"] = out["method"].map({m: i for i, m in enumerate(METHOD_ORDER)})
    return out.sort_values(["scale_order", "method_order", "seed"]).drop(columns=["scale_order", "method_order"])


def load_summary() -> pd.DataFrame:
    parts = []
    for sid in SCALE_ORDER:
        label = SCALE_META[sid][0].lower()
        p = REPO_ROOT / "figures" / "revision" / f"stage2_metric_diagnostics_simbench_{label}" / "stage2_metric_distribution_summary.csv"
        if not p.exists():
            raise FileNotFoundError(p)
        parts.append(pd.read_csv(p))
    return enrich(pd.concat(parts, ignore_index=True))


def load_nodes() -> pd.DataFrame:
    parts = []
    for sid in SCALE_ORDER:
        label = SCALE_META[sid][0].lower()
        p = REPO_ROOT / "figures" / "revision" / f"stage2_metric_diagnostics_simbench_{label}" / "stage2_metric_distribution_nodes.csv"
        if not p.exists():
            raise FileNotFoundError(p)
        parts.append(pd.read_csv(p))
    return enrich(pd.concat(parts, ignore_index=True))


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
    grouped = summary.groupby(["scale_label", "scale_id", "scope", "simbench_code", "N", "T", "method"], sort=False)
    rows = []
    for keys, group in grouped:
        base = dict(zip(["scale_label", "scale_id", "scope", "simbench_code", "N", "T", "method"], keys))
        base["n_rows"] = int(len(group))
        base["n_seeds"] = int(group["seed"].nunique())
        base["k_mean"] = float(group["k"].mean())
        base["n_reconstructed_mean"] = float(group["n_reconstructed"].mean())
        for metric in metrics:
            base[f"{metric}_mean"] = float(group[metric].mean())
            base[f"{metric}_std"] = float(group[metric].std(ddof=0))
        rows.append(base)
    return pd.DataFrame(rows)


def best_by_eps(df: pd.DataFrame, eps: float) -> pd.Series:
    col = f"rho@{eps:g}"
    candidates = df.copy()
    candidates["_rank_subset"] = candidates["subset"].map(lambda s: 0 if "+L5" in str(s) or str(s).endswith("+L5") else 1)
    candidates = candidates.sort_values([col, "_rank_subset"], ascending=[False, True])
    return candidates.iloc[0]


def load_stage1_prior() -> pd.DataFrame:
    rows = []
    for sid in SCALE_ORDER:
        label = SCALE_META[sid][0]
        static_p = STAGE1_DIR / f"stage1_simbench_power_{label}_configs.csv"
        l5_p = L5_DIR / f"stage1_l5_simbench_power_{label}_stable_m800_configs.csv"
        if not static_p.exists():
            raise FileNotFoundError(static_p)
        if not l5_p.exists():
            raise FileNotFoundError(l5_p)
        static = pd.read_csv(static_p)
        l5 = pd.read_csv(l5_p)
        for eps in [0.05, 0.10, 0.20, 0.50]:
            b_static = best_by_eps(static, eps)
            b_l5 = best_by_eps(l5, eps)
            rows.append(
                {
                    "scale_label": SCALE_META[sid][0],
                    "scope": SCALE_META[sid][1],
                    "scale_id": sid,
                    "simbench_code": SCALE_META[sid][4],
                    "N": SCALE_META[sid][2],
                    "T": SCALE_META[sid][3],
                    "epsilon": eps,
                    "best_l1_l4_subset": b_static["subset"],
                    "best_l1_l4_omega": float(b_static["omega"]),
                    "best_l1_l4_rho": float(b_static[f"rho@{eps:g}"]),
                    "best_l1_l4_k_star": float(b_static[f"k_star@{eps:g}"]),
                    "best_stable_l5_subset": b_l5["subset"],
                    "best_stable_l5_omega": float(b_l5["omega"]),
                    "best_stable_l5_rho": float(b_l5[f"rho@{eps:g}"]),
                    "best_stable_l5_k_star": float(b_l5[f"k_star@{eps:g}"]),
                    "delta_rho_vs_l1_l4": float(b_l5[f"rho@{eps:g}"]) - float(b_static[f"rho@{eps:g}"]),
                    "delta_k_star_vs_l1_l4": float(b_l5[f"k_star@{eps:g}"]) - float(b_static[f"k_star@{eps:g}"]),
                    "l5_mean_edge_persistence": float(b_l5["l5_mean_edge_persistence"]),
                    "l5_adjacent_jaccard_mean": float(b_l5["l5_adjacent_jaccard_mean"]),
                }
            )
    return pd.DataFrame(rows)


def write_tables(summary: pd.DataFrame, stage1: pd.DataFrame) -> dict[str, Path]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    outputs: dict[str, Path] = {}
    seed_cols = [
        "scale_id", "scale_label", "scope", "simbench_code", "N", "T", "method", "seed", "k", "n_reconstructed",
        "r2_mean_per_node", "r2_median_node", "r2_pooled", "frac_r2_negative",
        "r2_signal_mean_per_node", "r2_signal_median_node", "r2_signal_pooled", "frac_r2_signal_negative",
        "r2_original_mean_per_node", "r2_original_median_node", "r2_original_pooled", "frac_r2_original_negative",
        "r2_q01", "r2_q05", "r2_q25", "r2_q75", "r2_q95", "r2_q99",
        "r2_original_q01", "r2_original_q05", "r2_original_q25", "r2_original_q75", "r2_original_q95", "r2_original_q99",
        "mae_signal", "rmse_signal", "mae_original", "rmse_original", "mape_original", "original_transform",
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
        "scale_label", "scope", "simbench_code", "N", "T", "method", "n_seeds", "k_mean", "n_reconstructed_mean",
        "r2_original_pooled_mean", "r2_original_median_node_mean", "r2_original_mean_per_node_mean", "frac_r2_original_negative_mean",
        "mae_original_mean", "rmse_original_mean", "mape_original_mean",
    ]
    compact = method_summary[compact_cols]
    path = OUT_DIR / f"{PREFIX}_compact_table.csv"
    compact.to_csv(path, index=False)
    outputs["compact_table_csv"] = path
    path = OUT_DIR / f"{PREFIX}_compact_table.md"
    path.write_text(markdown_table(compact.round(6), digits=3), encoding="utf-8")
    outputs["compact_table_md"] = path

    main = compact.rename(
        columns={
            "k_mean": "selected_buses_mean",
            "n_reconstructed_mean": "reconstructed_buses_mean",
            "r2_original_pooled_mean": "pooled_R2_original",
            "r2_original_median_node_mean": "median_node_R2_original",
            "r2_original_mean_per_node_mean": "mean_node_R2_original",
            "frac_r2_original_negative_mean": "frac_nodes_R2_original_lt0",
            "mae_original_mean": "MAE_pu",
            "rmse_original_mean": "RMSE_pu",
            "mape_original_mean": "MAPE",
        }
    )
    path = OUT_DIR / f"{PREFIX}_main_table.csv"
    main.to_csv(path, index=False)
    outputs["main_table_csv"] = path
    path = OUT_DIR / f"{PREFIX}_main_table.md"
    path.write_text(markdown_table(main.round(6), digits=3), encoding="utf-8")
    outputs["main_table_md"] = path

    r2_cols = ["scale_label", "scale_id", "scope", "simbench_code", "N", "T", "method", "n_seeds", "k_mean", "n_reconstructed_mean"]
    for prefix in [
        "r2_signal_mean_per_node", "r2_signal_median_node", "r2_signal_pooled", "frac_r2_signal_negative",
        "r2_original_mean_per_node", "r2_original_median_node", "r2_original_pooled", "frac_r2_original_negative",
        "r2_q01", "r2_q05", "r2_q25", "r2_q75", "r2_q95", "r2_q99",
        "r2_original_q01", "r2_original_q05", "r2_original_q25", "r2_original_q75", "r2_original_q95", "r2_original_q99",
        "mae_original", "rmse_original", "mape_original", "mae_signal", "rmse_signal",
    ]:
        r2_cols.extend([f"{prefix}_mean", f"{prefix}_std"])
    r2_full = method_summary[r2_cols]
    path = OUT_DIR / f"{PREFIX}_r2_profile_full.csv"
    r2_full.to_csv(path, index=False)
    outputs["r2_profile_full"] = path

    r2_compact_cols = [
        "scale_label", "scope", "method",
        "r2_signal_mean_per_node_mean", "r2_signal_median_node_mean", "r2_signal_pooled_mean",
        "r2_original_mean_per_node_mean", "r2_original_median_node_mean", "r2_original_pooled_mean",
        "mae_original_mean", "rmse_original_mean",
    ]
    r2_compact = method_summary[r2_compact_cols]
    path = OUT_DIR / f"{PREFIX}_r2_profile_compact.csv"
    r2_compact.to_csv(path, index=False)
    outputs["r2_profile_compact_csv"] = path
    path = OUT_DIR / f"{PREFIX}_r2_profile_compact.md"
    path.write_text(markdown_table(r2_compact.round(6), digits=3), encoding="utf-8")
    outputs["r2_profile_compact_md"] = path

    tail_cols = [
        "scale_label", "scope", "method", "frac_r2_signal_negative_mean", "r2_q01_mean", "r2_q05_mean", "r2_q25_mean",
        "frac_r2_original_negative_mean", "r2_original_q01_mean", "r2_original_q05_mean", "r2_original_q25_mean",
    ]
    tail = method_summary[tail_cols]
    path = OUT_DIR / f"{PREFIX}_r2_tail_profile.csv"
    tail.to_csv(path, index=False)
    outputs["r2_tail_csv"] = path
    path = OUT_DIR / f"{PREFIX}_r2_tail_profile.md"
    path.write_text(markdown_table(tail.round(6), digits=3), encoding="utf-8")
    outputs["r2_tail_md"] = path

    gains = []
    for sid in SCALE_ORDER:
        sub = method_summary[method_summary["scale_id"].eq(sid)].set_index("method")
        stage1_row = sub.loc["Transformer + Stage1 graph"]
        for baseline in ["Linear/BLUE", "Transformer true-none", "Transformer spectral-only"]:
            base = sub.loc[baseline]
            gains.append(
                {
                    "scale_label": SCALE_META[sid][0],
                    "scope": SCALE_META[sid][1],
                    "N": SCALE_META[sid][2],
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
    stage1_out = stage1_out[[
        "scale_label", "scope", "scale_id", "simbench_code", "N", "T", "epsilon",
        "best_l1_l4_subset", "best_l1_l4_omega", "best_l1_l4_rho", "best_l1_l4_k_star",
        "best_stable_l5_subset", "best_stable_l5_omega", "best_stable_l5_rho", "best_stable_l5_k_star",
        "delta_rho_vs_l1_l4", "delta_k_star_vs_l1_l4", "l5_mean_edge_persistence",
    ]]
    path = OUT_DIR / f"{PREFIX}_stage1_prior_summary.csv"
    stage1_out.to_csv(path, index=False)
    outputs["stage1_prior_csv"] = path
    path = OUT_DIR / f"{PREFIX}_stage1_prior_summary.md"
    path.write_text(markdown_table(stage1_out.round(6), digits=3), encoding="utf-8")
    outputs["stage1_prior_md"] = path

    path = OUT_DIR / f"{PREFIX}_stage1_prior_all_eps.csv"
    stage1.to_csv(path, index=False)
    outputs["stage1_prior_all_eps"] = path

    path = OUT_DIR / f"{PREFIX}_full_seed_audit.csv"
    seed.to_csv(path, index=False)
    outputs["full_seed_audit"] = path
    return outputs


def plot_grouped_bars(method_summary: pd.DataFrame, metric: str, ylabel: str, filename: str, ylim=None) -> Path:
    fig_dir = OUT_DIR / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    x = np.arange(len(SCALE_ORDER))
    width = 0.18
    fig, ax = plt.subplots(figsize=(7.2, 3.7), dpi=220)
    for idx, method in enumerate(METHOD_ORDER):
        vals = []
        for sid in SCALE_ORDER:
            row = method_summary[(method_summary["scale_id"] == sid) & (method_summary["method"] == method)]
            vals.append(float(row[f"{metric}_mean"].iloc[0]))
        offset = (idx - (len(METHOD_ORDER) - 1) / 2) * width
        ax.bar(x + offset, vals, width=width, color=METHOD_COLORS[method], label=method)
    ax.set_xticks(x, [SCALE_META[s][0] for s in SCALE_ORDER])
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
    ]
    vals_all = []
    for label, col, color, marker in series:
        vals = sub[col].to_numpy(float)
        vals_all.extend(vals.tolist())
        ax.plot(x, vals, marker=marker, linewidth=1.8, color=color, label=label)
    ax.set_xticks(x, [SCALE_META[s][0] for s in SCALE_ORDER])
    ax.set_ylabel("R2")
    ax.set_ylim(max(-2.2, min(vals_all) - 0.1), 1.03)
    ax.grid(axis="y", color="#d1d5db", linewidth=0.6, alpha=0.7)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(frameon=False, fontsize=7, loc="lower right")
    fig.tight_layout()
    path = fig_dir / "simbench_power_stage1_graph_r2_profile.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_cdf_panel(nodes: pd.DataFrame) -> Path:
    fig_dir = OUT_DIR / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.4), dpi=220, sharey=True)
    for ax, sid in zip(axes, SCALE_ORDER):
        data = nodes[nodes["scale_id"].eq(sid)]
        for method in METHOD_ORDER:
            vals = np.sort(data[data["method"].eq(method)]["r2_original_node"].to_numpy(float))
            if len(vals) == 0:
                continue
            y = np.linspace(0, 1, len(vals), endpoint=True)
            ax.plot(vals, y, color=METHOD_COLORS[method], linewidth=1.5, label=method)
        ax.set_title(f"{SCALE_META[sid][0]}: {SCALE_META[sid][1]}", fontsize=8)
        ax.set_xlim(-1.0, 1.01)
        ax.set_xlabel("Per-bus original-space R2")
        ax.grid(axis="both", color="#e5e7eb", linewidth=0.5)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
    axes[0].set_ylabel("Cumulative probability")
    handles, labels = axes[-1].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, fontsize=7, ncol=4, loc="lower center", bbox_to_anchor=(0.5, -0.02))
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    path = fig_dir / "simbench_power_original_r2_cdf_panel.png"
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def copy_audit_plots() -> list[Path]:
    dest = OUT_DIR / "audit_plots"
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    copied = []
    for sid in SCALE_ORDER:
        label = SCALE_META[sid][0].lower()
        source = REPO_ROOT / "figures" / "revision" / f"stage2_metric_diagnostics_simbench_{label}" / "plots"
        for path in sorted(source.glob("*.png")):
            target = dest / f"{label}_{path.name}"
            shutil.copy2(path, target)
            copied.append(target)
    return copied


def write_analysis(method_summary: pd.DataFrame, stage1: pd.DataFrame, outputs: dict[str, Path], figures: list[Path]) -> Path:
    graph = method_summary[method_summary["method"].eq("Transformer + Stage1 graph")].set_index("scale_id").loc[SCALE_ORDER]
    compact = graph[[
        "scale_label", "scope", "N", "r2_original_pooled_mean", "r2_original_median_node_mean",
        "r2_original_mean_per_node_mean", "frac_r2_original_negative_mean", "mae_original_mean", "rmse_original_mean",
    ]].rename(
        columns={
            "r2_original_pooled_mean": "Original pooled R2",
            "r2_original_median_node_mean": "Original median node R2",
            "r2_original_mean_per_node_mean": "Original mean node R2",
            "frac_r2_original_negative_mean": "Original frac R2<0",
            "mae_original_mean": "MAE p.u.",
            "rmse_original_mean": "RMSE p.u.",
        }
    )
    prior = stage1[stage1["epsilon"].eq(0.05)][[
        "scale_label", "scope", "best_stable_l5_subset", "best_stable_l5_rho", "best_stable_l5_k_star", "delta_rho_vs_l1_l4"
    ]]
    text = [
        "# SimBench German power three-scale analysis",
        "",
        "## Status",
        "",
        "This directory is rebuilt from the full-year 15-min SimBench voltage caches and the checkpoint-contract Stage 2 metric audits for L0/L1/L2. SimBench is a Germany-based benchmark power-grid branch with simulated AC power-flow voltage magnitudes, not a real measured sensor network.",
        "",
        "## Metric definitions",
        "",
        "- `mean per-node R2`: arithmetic mean over reconstructed buses; sensitive to low-variance bus tails.",
        "- `median node R2`: typical reconstructed bus performance.",
        "- `pooled R2`: system-level energy-weighted reconstruction quality.",
        "- `frac R2<0`: fraction of reconstructed buses worse than the train-mean baseline.",
        "- SimBench uses `identity_signal`, so signal-space and original-space metrics are identical after undoing train-only standardization.",
        "- MAE/RMSE are reported in per-unit voltage magnitude p.u.",
        "",
        "## Stage 1 prior at epsilon=0.05",
        "",
        markdown_table(prior.reset_index(drop=True).round(6), digits=3),
        "## Stage 2 graph-guided result",
        "",
        markdown_table(compact.reset_index(drop=True).round(6), digits=3),
        "## Interpretation",
        "",
        "The three SimBench scales form a strong physical-structure positive control. Stage 1 finds highly compressible voltage fields across all scales, with stable-L5 generally preserving or improving the L1-L4 spectral prior and becoming the Stage 2 graph prior.",
        "",
        "Linear/BLUE is nearly saturated at all scales, which is expected for smooth voltage fields governed by network physics and covariance structure. The Stage1 graph transformer is the only neural variant that approaches or exceeds this ceiling: it is far stronger than true-none and spectral-only controls at L0/L1 and becomes the strongest method at L2 by pooled R2 and p.u. error.",
        "",
        "The branch should be written as a non-US/German power benchmark and boundary case. It does not prove that nonlinear decoding is always needed; instead, it shows that the same Stage1-to-Stage2 graph contract identifies when a classical linear decoder is near-optimal and when the Stage1 graph prior is essential for a neural masked decoder.",
        "",
        "## Paper-ready outputs",
        "",
    ]
    for path in outputs.values():
        text.append(f"- `{path.name}`")
    text.extend(["", "## Figures", ""])
    for path in figures:
        text.append(f"- `{path.relative_to(OUT_DIR).as_posix()}`")
    text.append("- `audit_plots/*.png` contains the full signal/original histogram and CDF audit plots.")
    analysis = OUT_DIR / f"{PREFIX}_analysis.md"
    analysis.write_text("\n".join(text) + "\n", encoding="utf-8")
    return analysis


def write_notes(method_summary: pd.DataFrame) -> Path:
    graph = method_summary[method_summary["method"].eq("Transformer + Stage1 graph")].set_index("scale_id").loc[SCALE_ORDER]
    best = graph[["scale_label", "scope", "N", "T", "r2_original_pooled_mean", "r2_original_median_node_mean", "frac_r2_original_negative_mean", "mae_original_mean", "rmse_original_mean"]].rename(
        columns={
            "r2_original_pooled_mean": "pooled R2",
            "r2_original_median_node_mean": "median node R2",
            "frac_r2_original_negative_mean": "frac nodes R2<0",
            "mae_original_mean": "MAE p.u.",
            "rmse_original_mean": "RMSE p.u.",
        }
    )
    text = [
        "# SimBench power paper-ready notes",
        "",
        "## Recommended use",
        "",
        "Use SimBench as the European/German power benchmark branch and physical-structure positive control. It is simulated benchmark-grid voltage data from pandapower AC power flow, not real deployed PMU data.",
        "",
        "For main-text or supplementary reporting, use original-space pooled R2, median node R2, negative-node fraction, MAE and RMSE. Signal-space and original-space values coincide for SimBench voltage p.u.",
        "",
        "## Main numerical statement for Stage1 graph method",
        "",
        markdown_table(best.reset_index(drop=True).round(6), digits=3),
        "## Figure plan",
        "",
        "- Main/supplement panel A: `figures/simbench_power_original_pooled_r2.png`.",
        "- Main/supplement panel B: `figures/simbench_power_original_rmse.png`.",
        "- Supplementary tail panel: `figures/simbench_power_original_negative_fraction.png`.",
        "- Supplementary R2 profile: `figures/simbench_power_stage1_graph_r2_profile.png`.",
        "- Supplementary node-distribution audit: `figures/simbench_power_original_r2_cdf_panel.png` plus `audit_plots/*.png`.",
        "",
    ]
    notes = OUT_DIR / f"{PREFIX}_paper_ready_notes.md"
    notes.write_text("\n".join(text), encoding="utf-8")
    return notes


def main() -> None:
    summary = load_summary()
    nodes = load_nodes()
    stage1 = load_stage1_prior()
    outputs = write_tables(summary, stage1)
    method_summary = pd.read_csv(outputs["method_summary"])
    figures = [
        plot_grouped_bars(method_summary, "r2_original_pooled", "Original pooled R2", "simbench_power_original_pooled_r2.png", ylim=(-0.05, 1.03)),
        plot_grouped_bars(method_summary, "rmse_original", "RMSE (voltage p.u.)", "simbench_power_original_rmse.png"),
        plot_grouped_bars(method_summary, "frac_r2_original_negative", "Fraction of reconstructed buses with R2 < 0", "simbench_power_original_negative_fraction.png", ylim=(0, 0.08)),
        plot_stage1_profile(method_summary),
        plot_cdf_panel(nodes),
    ]
    copied = copy_audit_plots()
    manifest = pd.DataFrame(
        [{"kind": "summary_figure", "path": p.relative_to(OUT_DIR).as_posix()} for p in figures]
        + [{"kind": "audit_plot", "path": p.relative_to(OUT_DIR).as_posix()} for p in copied]
    )
    manifest_path = OUT_DIR / f"{PREFIX}_plot_manifest.csv"
    manifest.to_csv(manifest_path, index=False)
    outputs["plot_manifest"] = manifest_path
    analysis = write_analysis(method_summary, stage1, outputs, figures)
    notes = write_notes(method_summary)
    print(f"wrote {OUT_DIR}")
    print(f"tables={len(outputs)} figures={len(figures)} audit_plots={len(copied)} analysis={analysis.name} notes={notes.name}")


if __name__ == "__main__":
    main()
