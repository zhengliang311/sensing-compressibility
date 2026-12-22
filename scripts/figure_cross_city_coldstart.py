"""Fig X5: cold-start transfer (19 static features) vs full (23 features)
vs native mi_greedy — across 4 PeMS districts.

Reveals that the 4 traffic-statistical features add only ~0.9pp on average,
demonstrating that cold-start deployment (no flow data required) is viable.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR   = REPO_ROOT / "figures" / "cross_city"

DIST_LABEL = {
    "d04": "D4 Bay Area",
    "d05": "D5 Central Coast",
    "d06": "D6 Central Valley",
    "d07": "D7 Los Angeles",
}


def main() -> None:
    df = pd.read_csv(OUT_DIR / "transfer_coldstart_summary.csv")
    fig, ax = plt.subplots(figsize=(10, 5.5))
    x = np.arange(len(df))
    w = 0.22

    ax.bar(x - 1.5*w, df["r2_native_mi_greedy"], w,
           color="#0072B2", label="native mi_greedy",
           edgecolor="black", linewidth=0.4)
    ax.bar(x - 0.5*w, df["r2_full_23feat_rule"], w,
           color="#009E73", label="full 23-feat rule",
           edgecolor="black", linewidth=0.4)
    ax.bar(x + 0.5*w, df["r2_coldstart_19feat_rule"], w,
           color="#F0E442", label="cold-start 19-feat rule\n(no flow data)",
           edgecolor="black", linewidth=0.4)
    ax.bar(x + 1.5*w, df["r2_random_3seed"], w,
           color="#7f7f7f", label="random (3 seeds)",
           edgecolor="black", linewidth=0.4)

    # Annotations: degradation per district for cold-start
    for i, row in df.iterrows():
        ax.text(i + 0.5*w, row["r2_coldstart_19feat_rule"] + 0.015,
                f"{row['degradation_coldstart_pct']:+.1f}%",
                ha="center", fontsize=8, color="#7a6a00")

    ax.set_xticks(x); ax.set_xticklabels([DIST_LABEL[d] for d in df["held_out_district"]],
                                          fontsize=9)
    ax.set_ylabel(r"$R^2_{\rm unsel}$", fontsize=10)
    ax.set_title("Fig X5.  Cold-start transfer  —  19 static features (no flow data) "
                 "vs full 23-feature rule\n"
                 "Mean degradation: full = 0.73%, cold-start = 1.62%  →  "
                 "cold-start viable for fresh-city deployment",
                 fontsize=11, fontweight="bold")
    ax.axhline(0.95, color="black", ls=":", lw=0.6, alpha=0.5)
    ax.set_ylim(0.85, 1.05)
    ax.grid(alpha=0.3, axis="y")
    ax.legend(loc="lower center", fontsize=9, ncol=2)
    fig.tight_layout()
    out = OUT_DIR / "figure_X5_coldstart_transfer.pdf"
    fig.savefig(out); fig.savefig(out.with_suffix(".png"), dpi=180)
    plt.close(fig)
    print(f"saved: {out} (+ .png)")


if __name__ == "__main__":
    main()
