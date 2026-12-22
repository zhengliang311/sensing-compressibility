from __future__ import annotations

from pathlib import Path
import json
import math

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
STAGE_DIR = REPO_ROOT / "figures" / "revision" / "stage1_fullscale"
MI_DIR = REPO_ROOT / "figures" / "revision"
OUT_MAIN = REPO_ROOT / "manuscript" / "main_figures"
OUT_REV = REPO_ROOT / "figures" / "revision" / "stage1_fullscale"
OUT_MAIN.mkdir(parents=True, exist_ok=True)
OUT_REV.mkdir(parents=True, exist_ok=True)

EPS = [0.05, 0.10, 0.20, 0.50]
ORDER = [
    "tamu_load_N1125",
    "tamu_voltage_N2000",
    "tamu_voltage_N10000",
    "pems_d4_us101_L0",
    "pems_d4_all_mainline_L1",
    "pems_d4d7_mainline_L2",
    "epa_ca_2024_N103",
    "epa_us_2024_N807",
    "epa_us_multiyear_N689",
]
LABEL = {
    "tamu_load_N1125": "TAMU\nload\nN=1,125",
    "tamu_voltage_N2000": "TAMU\nV2k\nN=2,000",
    "tamu_voltage_N10000": "TAMU\nV10k\nN=10,000",
    "pems_d4_us101_L0": "PeMS\nL0\nN=673",
    "pems_d4_all_mainline_L1": "PeMS\nL1\nN=2,291",
    "pems_d4d7_mainline_L2": "PeMS\nL2\nN=5,295",
    "epa_ca_2024_N103": "EPA\nCA\nN=103",
    "epa_us_2024_N807": "EPA\nUS 2024\nN=807",
    "epa_us_multiyear_N689": "EPA\nUS multi\nN=689",
}
CLASS_COLOR = {"power": "#3B6EA8", "traffic": "#009E73", "air": "#D55E00"}

plt.rcParams.update({
    "font.family": "Arial",
    "font.size": 7,
    "axes.labelsize": 8,
    "axes.titlesize": 9,
    "xtick.labelsize": 6,
    "ytick.labelsize": 7,
    "legend.fontsize": 6,
    "axes.linewidth": 0.7,
    "lines.linewidth": 1.2,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def load_stage() -> pd.DataFrame:
    dfs = [
        pd.read_csv(STAGE_DIR / "stage1_fullscale_8scales_complete_best_summary.csv"),
        pd.read_csv(STAGE_DIR / "stage1_fullscale_v10k_best_summary.csv"),
    ]
    df = pd.concat(dfs, ignore_index=True)
    df["order"] = df["scale_id"].map({s: i for i, s in enumerate(ORDER)})
    return df.sort_values(["order", "epsilon"])


def load_mi() -> pd.DataFrame:
    rows = []
    for scale, rel in [
        ("PeMS L0", "screened_mi_validation_pems_l0_full/pems_l0/pems_l0_summary.json"),
        ("PeMS L1", "screened_mi_validation_pems_l1_full/pems_l1/pems_l1_summary.json"),
    ]:
        d = json.loads((MI_DIR / rel).read_text(encoding="utf-8"))
        d["label"] = scale
        rows.append(d)
    return pd.DataFrame(rows)


def panel_curves(ax, df):
    for sid in ORDER:
        sub = df[df.scale_id == sid].sort_values("epsilon")
        color = CLASS_COLOR[sub.iloc[0].system]
        ax.plot(sub.epsilon, sub.best_rho, marker="o", ms=3, color=color, alpha=0.92)
        ax.plot(sub.epsilon, sub.best_single_rho, marker="o", ms=2.5, ls="--", color=color, alpha=0.45)
    ax.set_xscale("log")
    ax.set_xticks(EPS)
    ax.set_xticklabels(["0.05", "0.10", "0.20", "0.50"])
    ax.set_ylim(0.15, 1.02)
    ax.set_xlabel(r"energy-loss tolerance $\varepsilon$")
    ax.set_ylabel(r"compressibility $\rho(\varepsilon)$")
    ax.set_title("a  Full-scale spectral-energy curves")
    ax.grid(alpha=0.25)
    handles = []
    for cls, color in CLASS_COLOR.items():
        handles.append(plt.Line2D([], [], color=color, marker="o", label=cls))
    handles.append(plt.Line2D([], [], color="0.35", ls="--", label="best single layer"))
    handles.append(plt.Line2D([], [], color="0.35", label="best multilayer/subset"))
    ax.legend(handles=handles, loc="lower right", frameon=False, ncol=1)


def panel_delta(ax, df):
    eps = 0.05
    sub = df[np.isclose(df.epsilon, eps)].copy().sort_values("order")
    x = np.arange(len(sub))
    colors = [CLASS_COLOR[s] for s in sub.system]
    vals = sub.delta_rho.to_numpy() * 100
    ax.bar(x, vals, color=colors, edgecolor="black", linewidth=0.35)
    ax.axhline(0, color="black", lw=0.7)
    ax.set_xticks(x)
    ax.set_xticklabels([LABEL[s] for s in sub.scale_id], rotation=25, ha="right")
    ax.set_ylabel(r"$\Delta\rho$ over best single layer (pp)")
    ax.set_title("b  Layer complementarity at strict tolerance")
    ax.grid(alpha=0.25, axis="y")
    for i, v in enumerate(vals):
        ax.text(i, v + 1.2, f"{v:.1f}", ha="center", va="bottom", fontsize=5.2)


def panel_scaling(ax, df):
    eps = 0.05
    sub = df[np.isclose(df.epsilon, eps)].copy().sort_values("N")
    colors = [CLASS_COLOR[s] for s in sub.system]
    ax.scatter(sub.N, sub.best_k_star, c=colors, s=38, edgecolor="black", linewidth=0.4, zorder=3)
    ax.scatter(sub.N, sub.N, c="none", edgecolor="0.75", s=18, marker="x", label="deployed N")
    # Reference slopes through median point, not fitted claims.
    xm = float(np.median(sub.N)); ym = float(np.median(sub.best_k_star))
    xs = np.array([sub.N.min()*0.8, sub.N.max()*1.2])
    ax.plot(xs, ym*(xs/xm), color="0.55", lw=0.8, ls=":", label="linear reference")
    ax.plot(xs, ym*(xs/xm)**0.5, color="0.35", lw=0.8, ls="--", label=r"$N^{1/2}$ reference")
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("network size N")
    ax.set_ylabel(r"per-sensor-equivalent $k^*(0.05)$")
    ax.set_title("c  Essential bandwidth remains far below N")
    ax.grid(alpha=0.25, which="both")
    ax.legend(frameon=False, loc="lower right")


def panel_mi(ax, mi):
    labels = mi.label.to_list()
    x = np.arange(len(labels))
    width = 0.18
    metrics = [
        ("candidate_fraction_mean", "candidate\nfraction", "#BBBBBB"),
        ("full_topk_candidate_recall_mean", "full top-8\nin candidates", "#56B4E9"),
        ("screened_topk_overlap_mean", "screened/full\ntop-8 overlap", "#009E73"),
        ("edge_jaccard", "graph edge\nJaccard", "#D55E00"),
    ]
    for j, (col, lab, color) in enumerate(metrics):
        vals = mi[col].to_numpy()
        ax.bar(x + (j-1.5)*width, vals, width, color=color, edgecolor="black", linewidth=0.35, label=lab)
        for i, v in enumerate(vals):
            ax.text(x[i] + (j-1.5)*width, v + 0.02, f"{v:.2f}", ha="center", va="bottom", fontsize=5.2, rotation=90)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{lab}\nN={int(n):,}" for lab, n in zip(labels, mi.N)])
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("neighbourhood-recovery metric")
    ax.set_title("d  Screened mutual information on PeMS L0/L1")
    ax.grid(alpha=0.25, axis="y")
    ax.legend(frameon=False, ncol=2, loc="lower center", bbox_to_anchor=(0.5, -0.58))


def main():
    stage = load_stage()
    mi = load_mi()
    fig, axes = plt.subplots(2, 2, figsize=(7.08, 5.35), dpi=300)
    panel_curves(axes[0, 0], stage)
    panel_delta(axes[0, 1], stage)
    panel_scaling(axes[1, 0], stage)
    panel_mi(axes[1, 1], mi)
    fig.tight_layout(w_pad=1.4, h_pad=2.0)
    for outdir in [OUT_MAIN, OUT_REV]:
        pdf = outdir / "Figure_3_compressibility.pdf"
        png = outdir / "Figure_3_compressibility.png"
        fig.savefig(pdf, dpi=300, bbox_inches="tight")
        fig.savefig(png, dpi=300, bbox_inches="tight")
        print(f"saved {pdf}")
        print(f"saved {png}")
    plt.close(fig)


if __name__ == "__main__":
    main()
